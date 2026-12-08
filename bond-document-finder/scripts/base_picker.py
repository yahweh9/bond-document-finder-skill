#!/usr/bin/env python3
"""Pick the base document in force at each bond's issue date, from everything a run
has gathered, and write one row per document plus a status per ISIN.

Usage:
    python3 base_picker.py <workdir> [--date-only]

<workdir> holds (see references/workdir-format.md for the exact formats):
    isins.txt        one ISIN per line (or input.txt: a FIRDS export, ISIN in column 2)
    firds.json       from firds_lookup.py --json               (optional; issuer, issue dates)
    figi.json        from openfigi_lookup.py --json            (optional)
    luxse.json       from luxse_batch.py                        (optional)
    checks.json      check 1 results per issuer: which base the final terms name (optional)
    manual_*.json    one file per issuer researched by hand: version lists, bases,
                     final terms, and bonds with no base document found
Writes <workdir>/rows.json ({rows, status, issuer}) for build_xlsx.py, and prints coverage.

--date-only ignores checks.json and named statuses: the plain date rule, used by
tests/score.py to measure how often the date rule alone is right.

How the base is chosen, in order:
  1. A manual base listed for the ISIN (with its own status), or a standalone LuxSE
     prospectus (D010) dated no later than a year after issue.
  2. A manual version list: the latest version dated on or before the issue date,
     with its supplements dated on or before the issue date.
  3. LuxSE documents pooled across all of the issuer's bonds (siblings): the latest
     D060 published on or before the issue date, unless checks.json forces a named
     document; supplements between the base and the issue date.
Issue date: the earliest LuxSE final terms, else a date given in a manual file, else an
estimate from the ISIN sequence (XS ISINs are allocated in time order): linear
interpolation between known neighbours, at most ~6 months beyond them, flagged
"issue date estimated", capped by the FIRDS trading date when firds.json has one (a bond
trades on or after pricing). Known dates that are taps (later tranches) bias it late.
Bonds pre-screened by openfigi_lookup.py (144A/Reg S, LGFV?) with no other result are
recorded as missed with that reason, so the run spends no search on them unless asked.
"""
import bisect
import collections
import glob
import json
import os
import re
import sys

DL = "https://dl.luxse.com/dl?v="
# Supranationals whose yearly LuxSE "D060" files are information statements, not the
# prospectus (Run 4). Without a checks.json entry their date-rule pick gets a warning.
LUXSE_SUPRA = re.compile(r"RECON & DEVELOP|ASIAN DEVELOPMENT|INTL DEVELOPMENT|INTL FINANCE CORP|"
                         r"AFRICAN DEVELOPMENT|INTER-AMERICAN|EUROPEAN BK RECON", re.I)


def load(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def read_isins(w):
    if os.path.exists(f"{w}/isins.txt"):
        return [l.strip().upper() for l in open(f"{w}/isins.txt") if l.strip()]
    out = []
    for l in open(f"{w}/input.txt"):
        parts = l.rstrip("\n").split("\t")
        if len(parts) > 1 and re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", parts[1].strip()):
            out.append(parts[1].strip())
    return out


def main(argv):
    W = argv[1]
    date_only = "--date-only" in argv
    ISINS = read_isins(W)
    FIGI = load(f"{W}/figi.json", {})
    FIRDS = load(f"{W}/firds.json", {})
    LUX = load(f"{W}/luxse.json", {})
    CHECK = {} if date_only else load(f"{W}/checks.json", {})

    def issuer_of(i):
        n = (FIGI.get(i) or [None])[0]
        if n:
            return n
        if FIRDS.get(i, {}).get("issuer"):
            return FIRDS[i]["issuer"]
        if i in LUX:
            return LUX[i]["name"].split()[0]
        return "UNKNOWN"
    ISSUER = {i: issuer_of(i) for i in ISINS}

    # ---------- manual research files ----------
    MAN = collections.defaultdict(list)
    for mf in sorted(glob.glob(f"{W}/manual_*.json")):
        m = json.load(open(mf))
        covered = set(m.get("isins", []))
        covered |= {r[0] for r in m.get("ft", [])}
        for b in m.get("bases", []):
            covered |= set(b.get("isins", []))
        if "base" in m:
            m["bases"] = [dict(m["base"], isins=sorted(covered))]
        covered |= {nf[0] for nf in m.get("none", [])}
        for b in m.get("bases", []):
            b.setdefault("isins", sorted(covered))
        for i in covered:
            MAN[i].append(m)
        for i in m.get("issuer_name_for", []):
            ISSUER[i] = m["issuer"]

    # ---------- issue dates ----------
    KNOWN = {}
    for i in ISINS:
        f = sorted(d["publishDate"][:10] for d in LUX.get(i, {}).get("docs", []) if d["documentPublicTypeCode"] == "D090")
        if f:
            KNOWN[i] = (f[0], "LuxSE final terms date")
    for ms in MAN.values():
        for m in ms:
            for r in m.get("ft", []):
                if r[1]:
                    KNOWN.setdefault(r[0], (r[1], "issuer final terms / list"))
            for i, d in m.get("issue_dates", {}).items():
                KNOWN[i] = (d, "issuer list / notice")
    pts = sorted((int(i[2:11]), d) for i, (d, _) in KNOWN.items() if re.fullmatch(r"XS\d{10}", i))
    if pts:  # drop points far from the run's main ISIN range (e.g. an old XS04... line issued in 2024)
        med = pts[len(pts) // 2][0]
        pts = [p for p in pts if abs(p[0] - med) < 50_000_000]
    xs = [p[0] for p in pts]

    import datetime as _dt
    ords = [(n, _dt.date.fromisoformat(d).toordinal()) for n, d in pts]

    def issue_date(i):
        """Known date, else the ISIN-sequence estimate capped by the FIRDS date (a bond trades
        on or after its pricing, so FIRDS is an upper bound: close to the issue date for new
        bonds, possibly months late for old ones admitted to a venue later)."""
        if i in KNOWN:
            return KNOWN[i]
        d, src = _estimate(i)
        f = FIRDS.get(i, {}).get("issue_date")
        if f and (d is None or f < d):
            return f, "FIRDS " + FIRDS[i].get("date_source", "") + ", issued on or before"
        return d, src

    def _estimate(i):
        """Known date, else linear interpolation on the ISIN number between the nearest
        known neighbours; extrapolation only ~6 months past either end, at the run's
        average allocation rate."""
        if i in KNOWN:
            return KNOWN[i]
        if len(ords) < 2 or not re.fullmatch(r"XS\d{10}", i):
            return None, "unknown"
        n = int(i[2:11])
        rate = (ords[-1][1] - ords[0][1]) / max(1, ords[-1][0] - ords[0][0])  # days per ISIN number
        if rate <= 0:
            return None, "unknown"
        k = bisect.bisect_left(xs, n)
        if 0 < k < len(ords):
            (n0, d0), (n1, d1) = ords[k - 1], ords[k]
            od = d0 + (d1 - d0) * (n - n0) / max(1, n1 - n0)
        else:
            nn, dd = ords[0] if k == 0 else ords[-1]
            od = dd + (n - nn) * rate
            if abs(od - dd) > 190:
                return None, "unknown"
        return _dt.date.fromordinal(int(round(od))).isoformat(), "estimated from ISIN sequence"

    def known_date(src):
        return not src.startswith("estimated")

    def near_change(d, chosen, all_dates, dsrc):
        """Estimated issue date within 30 days of the next version: the pick may be off by one."""
        if known_date(dsrc):
            return ""
        nxt = [x for x in all_dates if x > chosen]
        if not nxt:
            return ""
        import datetime as dt
        gap = abs((dt.date.fromisoformat(min(nxt)) - dt.date.fromisoformat(d)).days)
        return ", near a version change" if gap <= 30 else ""

    # ---------- LuxSE programme documents pooled by issuer ----------
    pool = collections.defaultdict(lambda: {"D060": {}, "D130": {}})
    for i, v in LUX.items():
        for d in v["docs"]:
            c = d["documentPublicTypeCode"]
            if c in ("D060", "D130"):
                pool[ISSUER.get(i, issuer_of(i))][c].setdefault((d["publishDate"][:10], d["name"]), (d, i))

    rows, status = [], {}

    def add(isin, date, typ, name, url, note, src):
        rows.append(dict(isin=isin, issuer=ISSUER[isin], date=date or "", type=typ, name=name,
                         url=url or "", note=note, source=src))

    for i in ISINS:
        d, dsrc = issue_date(i)
        est = "" if known_date(dsrc) else ", issue date estimated"
        has_ft, base_status, reason = False, None, ""
        ms = MAN.get(i, [])

        # LuxSE issue-level and standalone documents
        v = LUX.get(i)
        if v:
            page = f"https://www.luxse.com/security/{i}/{v['id']}?tab=DOCUMENTS"
            for x in sorted(v["docs"], key=lambda x: x["publishDate"]):
                c, pd = x["documentPublicTypeCode"], x["publishDate"][:10]
                if c == "D090":
                    add(i, pd, "Final terms / pricing supplement", x["name"], DL + x["downloadUrl"], "LuxSE; all docs: " + page, "LuxSE")
                    has_ft = True
                elif c == "D010":
                    if d and pd > str(int(d[:4]) + 1) + d[4:]:
                        add(i, pd, "Prospectus (later, not in force at issue)", x["name"], DL + x["downloadUrl"],
                            "LuxSE; published more than a year after the issue date. All docs: " + page, "LuxSE")
                    else:
                        add(i, pd, "Prospectus / offering memorandum (standalone)", x["name"], DL + x["downloadUrl"],
                            "LuxSE; standalone listing document for this bond. All docs: " + page, "LuxSE")
                        base_status = base_status or "Standalone (not under programme)"

        # 1. manual bases, final terms and 'none' entries
        manual_base = None
        for m in ms:
            src = m.get("source", "issuer site")
            for r in m.get("ft", []):
                if r[0] == i:
                    add(i, r[1], r[5] if len(r) > 5 else "Final terms / pricing supplement", r[2], r[3], r[4], src)
                    has_ft = True
            for b in m.get("bases", []):
                if i in b["isins"]:
                    st = b.get("status", "By date only (unconfirmed)")
                    if date_only and st.startswith("Named"):
                        st = "By date only (unconfirmed)"
                    add(i, b["date"], b.get("type", "Base prospectus (in force at issue)"), b["name"], b.get("url"),
                        (st + ". " + b.get("note", "")).strip(". "), b.get("source", src))
                    for s in b.get("supps", []):
                        add(i, s[0], "Supplement (in force at issue)", s[2] if len(s) > 2 else "Supplement", s[1],
                            s[3] if len(s) > 3 else "", b.get("source", src))
                    if b.get("url"):
                        manual_base = manual_base or st
            for nf in m.get("none", []):
                if nf[0] == i:
                    add(i, "", "No base document found", nf[1], nf[2] if len(nf) > 2 else "", nf[3] if len(nf) > 3 else "", src)
                    reason = nf[1]
        if manual_base:
            base_status = manual_base

        # 2. manual version lists
        for m in ms:
            vers = m.get("versions")
            if not vers or manual_base or not d:
                continue
            ok = sorted((x for x in vers if x["date"] <= d), key=lambda x: x["date"])
            if not ok:
                add(i, "", "Base prospectus (not found)", "No version dated on or before the issue date; earliest known "
                    + min(x["date"] for x in vers), "", "", m.get("source", "issuer site"))
                continue
            b = ok[-1]
            st = b.get("status", "By date only (unconfirmed)")
            if date_only and st.startswith("Named"):
                st = "By date only (unconfirmed)"
            st += est + near_change(d, b["date"], [x["date"] for x in vers], dsrc)
            add(i, b["date"], "Base prospectus (in force at issue)", b["name"], b.get("url"),
                (st + ". " + b.get("note", "")).strip(". ") + f". Issue date {d} ({dsrc})", m.get("source", "issuer site"))
            for s in b.get("supps", []):
                if s[0] <= d:
                    add(i, s[0], "Supplement (in force at issue)", s[2] if len(s) > 2 else "Supplement", s[1],
                        s[3] if len(s) > 3 else "", m.get("source", "issuer site"))
            if b.get("url"):
                base_status = st

        # 3. LuxSE pooled programme documents
        if base_status is None and not reason and ISSUER[i] in pool and d:
            P = pool[ISSUER[i]]
            ck = CHECK.get(ISSUER[i], {})
            if "force" in ck:
                bases = [k for k in P["D060"] if k[1] == ck["force"]][:1]
            else:
                bases = sorted((k for k in P["D060"] if k[0] <= d), key=lambda k: k[0])
            if bases:
                bk = bases[-1]
                bd, src_isin = P["D060"][bk]
                note = f"LuxSE (published {bk[0]}); issue date {d} ({dsrc})"
                if src_isin != i:
                    note += f"; taken from sibling bond {src_isin} on LuxSE"
                if ck:
                    note = ck["note"] + " " + note
                elif LUXSE_SUPRA.search(ISSUER[i]):
                    note += ". WARNING: for this supranational LuxSE's yearly files are usually information statements, not the prospectus; open one final terms (check 1)"
                add(i, ck.get("date", bk[0]), "Base prospectus (in force at issue)", bk[1], DL + bd["downloadUrl"], note, "LuxSE")
                if ck.get("supps") is not None:
                    for sk in sorted(P["D130"]):
                        if sk[1] in ck["supps"] and sk[0] <= d:
                            add(i, sk[0], "Supplement (in force at issue)", sk[1], DL + P["D130"][sk][0]["downloadUrl"],
                                "LuxSE; named in the issuer's final terms", "LuxSE")
                else:
                    for sk in sorted(P["D130"]):
                        yrs = [int(y) for y in re.findall(r"\b(20\d\d)\b", sk[1])]
                        if yrs and min(yrs) < int(bk[0][:4]):
                            continue  # an older supplement re-filed next to a newer base
                        if bk[0] <= sk[0] <= d:
                            add(i, sk[0], "Supplement (in force at issue)", sk[1], DL + P["D130"][sk][0]["downloadUrl"],
                                "LuxSE; supplement dated between base and issue", "LuxSE")
                named = ck and ("force" in ck or bk[0] == ck.get("pub") or (ck.get("name_has") and ck["name_has"] in bk[1]))
                if named:
                    base_status = ("Named in final terms" if i in ck["note"] else "Named in a sibling's final terms (same programme)") + est
                else:
                    if ck:
                        next(r for r in reversed(rows) if r["isin"] == i and r["type"].startswith("Base"))["note"] += (
                            " A sibling's final terms name a different (later) version; this bond predates it, so the earlier version is picked by date.")
                    base_status = "By date only (unconfirmed)" + est + (
                        "" if "force" in ck else near_change(d, bk[0], [k[0] for k in P["D060"]], dsrc))

        # pre-screened as probably not public, and nothing else found
        pre = (FIGI.get(i) or [None, None, None, None])
        pre = pre[3] if len(pre) > 3 and pre[3] in ("144A/Reg S", "LGFV?") else ""
        if not base_status and not reason and pre:
            reason = "144A-only" if pre == "144A/Reg S" else "Exempt, not published"
            add(i, "", "No base document found", reason, "",
                "Pre-screened as probably not public (" + pre + "); check the listing venue once before searching further", "")
        if not base_status and not reason and ISSUER[i] == "UNKNOWN":
            reason = "Unknown"
            add(i, "", "No base document found", "Unknown", "", "Issuer not identified (not in OpenFIGI or LuxSE)", "")

        status[i] = dict(base=bool(base_status), status=base_status or "", ft=has_ft, reason=reason, issue=d, issue_src=dsrc)

    json.dump(dict(rows=rows, status=status, issuer=ISSUER), open(f"{W}/rows.json", "w"), indent=0)
    c = collections.Counter(s["status"].split(",")[0] for s in status.values() if s["base"])
    print(f"ISINs {len(ISINS)} | base {sum(s['base'] for s in status.values())} | issue-level "
          f"{sum(s['ft'] for s in status.values())} | rows {len(rows)}" + (" | DATE-ONLY MODE" if date_only else ""))
    for k, n in c.most_common():
        print(f"  {n:4d}  {k}")
    miss = collections.Counter(ISSUER[i] for i, s in status.items() if not s["base"])
    if miss:
        print("  missing base by issuer:", ", ".join(f"{k} {n}" for k, n in miss.most_common()))


if __name__ == "__main__":
    main(sys.argv)
