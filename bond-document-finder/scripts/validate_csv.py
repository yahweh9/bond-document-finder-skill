#!/usr/bin/env python3
"""Re-check a bond-documents CSV against the documents it links to.

Usage:
    python3 validate_csv.py bond-documents-YYYY-MM-DD-HHMM.csv <workdir> [--cache DIR]

<workdir> is the run's work folder: firds.json / figi.json give each ISIN's issue
date (FIRDS first trade or listing, an upper bound), currency, denomination and
issuer. Every link is downloaded once (to <workdir>/validate_cache unless --cache)
and read with pdf_text.py; HTML pages are stripped of tags.

Per row:
  link     opens; a .pdf link really returns a PDF
  issuer   a distinctive word of the issuer's name is in the document
           (skipped for non-Latin names, e.g. FIRDS names in Japanese)
  date     base and supplement rows: the row's date appears in the document
  window   base dated on or before the issue date, unless an issue document names
           it (a tap's later base); supplements between the first base and the issue date
  near     issue-level rows: dated within 30 days of the issue date, and that date is in the document
  check 1  issue-level rows: ISIN inside, and the "... Prospectus/Circular dated X"
           they name is matched against the ISIN's base rows
  check 2  rows labelled "By date, programme fits": the currency is mentioned and the
           base's "minimum denomination" is not above the bond's FIRDS denomination.
           Weak: most programmes allow any currency.

Statuses the documents do not support are changed: a base an issue document names
becomes "Named in final terms"; unsupported "Named in final terms" and "programme
fits" become "By date only (unconfirmed)"; dead links become "Link failed (not
retrieved)"; supplements take the status of the base they belong to.
Register pages (type contains "register") get the link and issuer checks only.

Writes <csv>-validated.csv (columns Check and Detail added), prints a summary that
is the run's accuracy report, and exits 1 if any row FAILs.
"""
import csv
import datetime
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pdf_text import streams, text_of  # noqa: E402

MONTHS = [
    "january janvier januari gennaio januar",
    "february février fevrier februari febbraio februar",
    "march mars marzo märz marz maart",
    "april avril aprile",
    "may mai maj maggio mei",
    "june juin juni giugno",
    "july juillet juli luglio",
    "august août aout augusti agosto augustus",
    "september septembre settembre",
    "october octobre oktober ottobre",
    "november novembre",
    "december décembre decembre dicembre dezember desember",
]
MON = {w: i for i, ws in enumerate(MONTHS, 1) for w in ws.split()}
ALT = "|".join(sorted(MON, key=len, reverse=True))
# Text is lower-cased with all whitespace removed: "13 April 2026" -> "13april2026".
DATE_RE = re.compile(
    rf"(\d{{1,2}})(?:st|nd|rd|th|er)?\.?({ALT}),?(\d{{4}})"
    rf"|({ALT})(\d{{1,2}})(?:st|nd|rd|th)?,?(\d{{4}})"
    r"|(\d{4})-(\d{2})-(\d{2})")
NAMED_RE = re.compile(r"(?:prospectus|circular|memorandum)(?:\([^)]{0,40}\))?dated(?:asof)?")
DATE_ONLY = "By date only (unconfirmed)"
GENERIC = set("""bank banca banco group groupe limited ltd corporation corp holdings holding
company international development europe societa per azioni the and for del des der van
aktiebolag publ asa plc inc llc kommun sverige finance financial ministerium finanzen
landes republic republica oriental""".split())
CCY = {"EUR": "eur", "USD": "usd u.s.$ us$ dollar", "GBP": "gbp sterling", "CHF": "chf swissfranc",
       "SEK": "sek swedishkron", "NOK": "nok norwegiankron", "AUD": "aud australiandollar",
       "CNY": "cny renminbi rmb cnh", "JPY": "jpy yen", "HKD": "hkd hongkongdollar"}
RANK = ["Named in final terms", "Standalone (not under programme)", "By date, programme fits", DATE_ONLY,
        "By date, version list incomplete", "Earlier base", "Later base (not in force at issue)",
        "Link failed (not retrieved)"]


def norm(t):
    return re.sub(r"[\s​­]+", "", t.lower())


def readable(t):
    """False for empty text and for PDFs with custom font encodings, whose text is noise."""
    return bool(t) and len(t) >= 500 and sum(t.count(w) for w in ("the", "and", "och", "und", "des", "les", "pour", "della", "dated")) * 2000 >= len(t)


def dates_in(s):
    out = []
    for m in DATE_RE.finditer(s):
        g = m.groups()
        if g[0]:
            d, mo, y = int(g[0]), MON[g[1]], g[2]
        elif g[3]:
            d, mo, y = int(g[4]), MON[g[3]], g[5]
        else:
            d, mo, y = int(g[8]), int(g[7]), g[6]
        if 1 <= d <= 31 and 1 <= mo <= 12 and "1990" < y < "2100":
            out.append((f"{y}-{mo:02d}-{d:02d}", m.start()))
    return out


def named_base(s):
    """Date of the first 'Prospectus/Circular/Memorandum dated X' in an issue document."""
    m = NAMED_RE.search(s)
    if m:
        d = dates_in(s[m.end():m.end() + 40])
        if d and d[0][1] == 0:
            return d[0][0]
    return None


def issuer_words(name):
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return [w for w in re.findall(r"[a-z0-9]+", n) if len(w) >= 3 and w not in GENERIC]


def denom_problem(s, denom):
    m = re.search("minimumdenomination", s)
    if m:
        nums = [int(x.replace(",", "")) for x in re.findall(r"\d{1,3}(?:,\d{3})+", s[m.end():m.end() + 150])]
        if nums and min(nums) > denom:
            return f"base's minimum denomination {min(nums):,} is above the bond's {denom:,}"
    return None


def kind(t):
    t = t.lower()
    if t == "no base document found":
        return "none"
    if re.search(r"final terms|pricing supplement|prospectus supplement", t):
        return "issue"
    if "register" in t:
        return "register"
    return "supp" if t.startswith("supplement") else "base"


def validate(rows, info, docs):
    """rows: CSV dicts (changed in place); info: ISIN -> FIRDS-style dict;
    docs: url -> (link_ok, why, normalized text)."""
    by = {}
    for r in rows:
        by.setdefault(r["ISIN"], []).append(r)
    for isin, rs in by.items():
        inf = info.get(isin, {})
        issue = inf.get("issue_date", "")
        words = issuer_words(inf.get("issuer", ""))
        named = set()
        for r in rs:
            r["_k"], r["_n"], r["_fail"], r["_t"], r["_isin"] = kind(r["Document Type"]), [], False, None, False

        def note(r, msg, fail=False):
            r["_n"].append(msg)
            r["_fail"] |= fail

        for r in rs:
            if not r["Link"] or r["_k"] == "none":
                continue
            ok, why, t = docs[r["Link"]]
            if not ok:
                note(r, f"link failed ({why})", True)
                continue
            r["_t"] = t
            if not readable(t):
                note(r, "no readable text")
                continue
            if words:
                hit = any(w in t for w in words)
                note(r, "issuer found" if hit else f"issuer not found ({', '.join(words[:3])})", not hit)
            if r["_k"] == "register":
                note(r, "register page, not the document")
            elif r["_k"] == "issue":
                inside = isin.lower() in t or (isin[:2] == "US" and isin[2:11].lower() in t)
                if inside:
                    note(r, "ISIN (or CUSIP) in document")
                    r["Status"] = "Exact (ISIN in doc)"
                else:
                    note(r, "ISIN not in document")
                    if r["Status"].startswith("Exact"):
                        r["Status"] = "Not verified (ISIN not in document)"
                nb = named_base(t)
                if nb and (inside or isin.lower() in r["Link"].lower()):
                    named.add(nb)
                    note(r, f"names base dated {nb}")
                elif nb:
                    note(r, f"names base dated {nb}, not counted: ISIN not in document or link")
                if r["Date"] and r["Date"] not in {d for d, _ in dates_in(t)}:
                    note(r, f"date {r['Date']} not in document", True)
            elif r["Date"]:
                found = r["Date"] in {d for d, _ in dates_in(t)}
                note(r, "date in document" if found else f"date {r['Date']} not in document", not found)
                if r["Status"].startswith("Standalone"):
                    r["_isin"] = isin.lower() in t
                    if not r["_isin"]:
                        note(r, "ISIN not in standalone document", True)

        # shortcut: a tap's final terms fail here, since only the original issue date is known.
        for r in rs:
            if r["_k"] == "issue" and issue:
                if not r["Date"]:
                    note(r, "undated: issue-date window not checked")
                elif abs((datetime.date.fromisoformat(r["Date"]) - datetime.date.fromisoformat(issue[:10])).days) > 30:
                    note(r, f"dated more than 30 days from the issue date {issue}", True)

        bases = sorted(((r["Date"], r) for r in rs if r["_k"] in ("base", "register") and r["Date"]), key=lambda x: x[0])
        for r in rs:
            if r["_k"] not in ("base", "register"):
                continue
            s, t = r["Status"], r["_t"]
            if r["Date"] in named:
                r["Status"] = "Named in final terms"
                note(r, "named by an issue document")
            elif named and not named & {d for d, _ in bases}:
                note(r, f"issue document names a base dated {', '.join(sorted(named))}, not in this CSV", True)
            elif s.startswith("Named"):
                r["Status"] = DATE_ONLY
                note(r, "no issue document names it: downgraded")
            elif s == "By date, programme fits":
                why = None if readable(t) else "no readable text"
                ccy = inf.get("ccy", "")
                if not why and ccy and "anycurrency" not in t and not any(x in t for x in CCY.get(ccy, ccy.lower()).split()):
                    why = f"{ccy} not mentioned"
                if not why and inf.get("denomination") and ccy in ("EUR", "USD", "GBP", "CHF"):
                    why = denom_problem(t, int(float(inf["denomination"])))
                if why:
                    r["Status"] = DATE_ONLY
                    note(r, f"programme fit not shown ({why}): downgraded")
                else:
                    note(r, "programme fit: currency and denomination consistent (weak check)")
            if issue and r["Date"] > issue and r["Date"] not in named:
                note(r, f"dated after the issue date {issue}", True)
                r["Status"] = "Later base (not in force at issue)"
        for r in rs:
            if r["_k"] == "supp" and r["Date"]:
                if issue and not (bases and bases[0][0] <= r["Date"] <= issue):
                    note(r, f"outside the base-to-issue window (issue {issue})", True)
                owner = [b for d, b in bases if d <= r["Date"]]
                if owner:
                    r["Status"] = owner[-1]["Status"]
            if r["_k"] in ("base", "register", "supp") and any(n.startswith("link failed") for n in r["_n"]):
                r["Status"] = "Link failed (not retrieved)"
    return rows


def fetch(url, cache):
    p = os.path.join(cache, hashlib.sha1(url.encode()).hexdigest()[:16])
    if not os.path.exists(p):
        ua = "Research client research@example.com" if "sec.gov" in url else "Mozilla/5.0"
        code = subprocess.run(["curl", "-sL", "-m", "120", "-A", ua, "-o", p + ".part", "-w", "%{http_code}", url],
                              capture_output=True, text=True).stdout
        if code != "200":
            if os.path.exists(p + ".part"):
                os.remove(p + ".part")
            return False, f"HTTP {code or 'no answer'}", ""
        os.rename(p + ".part", p)
    data = open(p, "rb").read()
    if data.startswith(b"%PDF"):
        return True, "", norm(" ".join(text_of(c) for c in streams(data)))
    if ".pdf" in url.lower():
        return False, "not a PDF", ""
    t = re.sub(r"(?is)<(script|style).*?</\1>|<[^>]+>", " ", data.decode("utf-8", "ignore"))
    return True, "", norm(html.unescape(t))


def load_info(d):
    info = {}
    f, g = os.path.join(d, "firds.json"), os.path.join(d, "figi.json")
    if os.path.exists(f):
        info = {i: v for i, v in json.load(open(f)).items() if v.get("status") == "OK"}
    if os.path.exists(g):
        for i, v in json.load(open(g)).items():
            info.setdefault(i, {"issuer": v[0]})
    return info


def confirmed(rows):
    """ISINs whose base a document was actually read to support."""
    return {r["ISIN"] for r in rows if r["_k"] in ("base", "register")
            and (r["Status"] == RANK[0] or (r["Status"] == RANK[1] and r["_isin"]))}


def summary(rows):
    def rank(s):
        return RANK.index(s) if s in RANK else len(RANK)
    best = {}
    for r in rows:
        if r["ISIN"]:
            s = r["Status"] if r["_k"] in ("base", "register") else "No base document found" if r["_k"] == "none" else "No base row"
            best[r["ISIN"]] = min(best.get(r["ISIN"], s), s, key=rank)
    n = len(best)
    print(f"\n{n} ISINs. Best base status per ISIN:")
    for s in RANK + ["No base document found", "No base row"]:
        c = sum(v == s for v in best.values())
        if c:
            print(f"  {c:3d}  {s}")
    conf = len(confirmed(rows) - {""})
    print(f"Confirmed by a document (named in an issue document, or standalone with the ISIN inside): {conf} of {n}")
    fails = [r for r in rows if r["_fail"]]
    print(f"\n{len(fails)} rows FAIL:")
    for r in fails:
        print(f"  {r['ISIN']}  {r['Document Type']}  {r['Date']}: {'; '.join(r['_n'])}")


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    path, work = argv[1], argv[2]
    cache = argv[argv.index("--cache") + 1] if "--cache" in argv else os.path.join(work, "validate_cache")
    os.makedirs(cache, exist_ok=True)
    rows = list(csv.DictReader(open(path, newline="")))
    docs = {u: fetch(u, cache) for u in {r["Link"] for r in rows if r["Link"]}}
    validate(rows, load_info(work), docs)
    out = path[:-4] + "-validated.csv"
    with open(out, "x", newline="") as f:
        w = csv.writer(f)
        w.writerow(["DEAL_PK", "ISIN", "Date", "Document Type", "Link", "Status", "Check", "Detail"])
        for r in rows:
            check = "-" if r["_k"] == "none" else "FAIL" if r["_fail"] else "PASS" if readable(r["_t"]) else "N/A"
            w.writerow([r["DEAL_PK"], r["ISIN"], r["Date"], r["Document Type"], r["Link"], r["Status"], check, "; ".join(r["_n"])])
    print(f"Wrote {out}")
    summary(rows)
    return 1 if any(r["_fail"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
