#!/usr/bin/env python3
"""Identify bonds from ESMA's FIRDS register in one batch: issuer (via LEI), venues,
first trading date (~ issue date), maturity, amount, coupon and seniority.

FIRDS covers every instrument admitted to or traded on an EU trading venue (regulated
markets and MTFs such as LuxSE, Euronext, Nasdaq Nordic, Börse Frankfurt, Bloomberg MTF).
Not covered: SIX (use six_lookup.py), UK-only venues (FCA FIRDS), unlisted 144A, Samurai
bonds, and bonds priced so recently that no venue has reported them yet.
Run it first for European batches; send only its NOT_FOUND ISINs to openfigi_lookup.py.

Usage:
    python3 firds_lookup.py XS3586779327 SE0028000687 ...
    python3 firds_lookup.py - < isins.txt
    python3 firds_lookup.py --json firds.json - < isins.txt   # also save JSON (base_picker reads it)

Output: tab-separated rows
    ISIN STATUS ISSUER LEI NAME CCY AMOUNT MATURITY COUPON SENIORITY ISSUE_DATE DATE_SOURCE VENUES
ISSUE_DATE: the earliest trading start on a venue where the issuer requested admission
(that is the listing, usually the settlement date); if none, the earliest trading start
anywhere, which can be a few days before settlement (grey-market trading on an MTF).
DATE_SOURCE says which. A bond listed long after issue gives a late date, so treat it as
"issued on or before". VENUES lists MICs, listing venue(s) first, marked *.
ISSUER is the LEI's legal name from GLEIF (one batched call); the security name is NAME.
Sends only ISINs and LEIs. Standard library only.
"""
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

FIRDS = "https://registers.esma.europa.eu/solr/esma_registers_firds/select"
GLEIF = "https://api.gleif.org/api/v1/lei-records"
BATCH = 20


def get(url):
    """urllib first; curl (system cert store) if Python lacks CA certificates."""
    for attempt in range(3):
        try:
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    return json.loads(r.read())
            except urllib.error.URLError as e:
                if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
                    raise
            out = subprocess.run(["curl", "-sSf", "-m", "60", url], capture_output=True, check=True)
            return json.loads(out.stdout)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3)


def summarize(docs):
    """All FIRDS records of one ISIN (one per venue and version) -> one summary dict."""
    p = max(docs, key=lambda d: d.get("publication_date", ""))
    starts = [(d["mrkt_trdng_start_date"][:10], d.get("mrkt_issr_trdng_rqst_flag") == "Yes", d.get("mic", ""))
              for d in docs if d.get("mrkt_trdng_start_date")]
    listed = sorted(s for s in starts if s[1])
    anyv = sorted(starts)
    if listed:
        issue, src = listed[0][0], "listing (issuer-requested)"
    elif anyv:
        issue, src = anyv[0][0], "first trade (no listing request)"
    else:
        issue, src = "", ""
    mics = sorted({(not f, m) for _, f, m in starts})
    venues = ",".join(dict.fromkeys((m + "*") if not nf else m for nf, m in mics if m))
    mat = (p.get("bnd_maturity_date") or "")[:10]
    if p.get("bnd_fixed_rate"):
        cpn = p["bnd_fixed_rate"]
    elif p.get("bnd_fltng_rt_ndx_code"):
        cpn = f"{p['bnd_fltng_rt_ndx_code']}{p.get('bnd_fltng_rt_ndx_trm_value', '')}" \
              f"{(p.get('bnd_fltng_rt_ndx_trm_unit') or '')[:1]}+{p.get('bnd_fltng_rate_bs_pnt_sprd', '?')}bp"
    else:
        cpn = ""
    return {
        "name": p.get("gnr_full_name", ""), "lei": p.get("lei", ""), "cfi": p.get("gnr_cfi_code", ""),
        "ccy": p.get("bnd_nmnl_value_curr_code") or p.get("gnr_notional_curr_code", ""),
        "amount": p.get("bnd_nmnl_value_total", ""), "denomination": p.get("bnd_nmnl_value_unit", ""),
        "maturity": "PERP" if mat.startswith("9999") else mat, "coupon": cpn,
        "seniority": p.get("bnd_seniority", ""), "issue_date": issue, "date_source": src, "venues": venues,
    }


def lookup(isins):
    out = {}
    for k in range(0, len(isins), BATCH):
        chunk = isins[k:k + BATCH]
        q = urllib.parse.urlencode({"q": "isin:(" + " OR ".join(chunk) + ")", "wt": "json", "rows": 2000,
                                    "fq": "type_s:parent"})
        try:
            docs = get(f"{FIRDS}?{q}")["response"]["docs"]
        except Exception as e:
            for x in chunk:
                out[x] = {"status": "ERROR:" + type(e).__name__}
            continue
        by = {}
        for d in docs:
            by.setdefault(d.get("isin"), []).append(d)
        for x in chunk:
            out[x] = dict(summarize(by[x]), status="OK") if x in by else {"status": "NOT_FOUND"}
    leis = sorted({v["lei"] for v in out.values() if v.get("lei")})
    names = {}
    for k in range(0, len(leis), 100):
        q = urllib.parse.urlencode({"filter[lei]": ",".join(leis[k:k + 100]), "page[size]": 100})
        try:
            for r in get(f"{GLEIF}?{q}")["data"]:
                names[r["id"]] = r["attributes"]["entity"]["legalName"]["name"]
        except Exception:
            pass  # issuer names are a convenience; the LEI is still reported
    for v in out.values():
        if v.get("lei"):
            v["issuer"] = names.get(v["lei"], "")
    return out


COLS = ["issuer", "lei", "name", "ccy", "amount", "maturity", "coupon", "seniority", "issue_date", "date_source", "venues"]


def main(argv):
    args = argv[1:]
    json_path = None
    if "--json" in args:
        i = args.index("--json")
        json_path = args[i + 1]
        del args[i:i + 2]
    ids = args if args and args != ["-"] else sys.stdin.read().split()
    ids = [x.strip().upper() for x in ids if x.strip()]
    res = lookup(ids)
    print("\t".join(["ISIN", "STATUS"] + [c.upper() for c in COLS]))
    for x in ids:
        print("\t".join([x, res[x]["status"]] + [str(res[x].get(c, "")) for c in COLS]))
    if json_path:
        with open(json_path, "w") as f:
            json.dump({x: v for x, v in res.items() if v["status"] == "OK"}, f, indent=0, ensure_ascii=False)
    n = sum(1 for v in res.values() if v["status"] == "OK")
    print(f"# {n} of {len(ids)} found in FIRDS; send the rest to openfigi_lookup.py", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)
