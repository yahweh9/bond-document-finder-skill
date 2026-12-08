#!/usr/bin/env python3
"""Identify bonds listed on SIX Swiss Exchange from their ISINs, in one batch.

Uses SIX's public delayed-data endpoint (the one behind its Bond Explorer):
    https://www.six-group.com/fqs/snap.json?select=...&where=ISIN=<ISIN>
This is not a documented API, so field names may change; if a query fails with
"Invalid name '<field>' in select parameter", drop that field from FIELDS.

Usage:
    python3 six_lookup.py CH1512676896 USH42097FP77 ...
    python3 six_lookup.py - < isins.txt

Output: tab-separated rows
    ISIN  STATUS  SHORT_NAME  ISSUER  COUPON  MATURITY  CCY  FIRST_TRADING  PAYMENT_DATE  PRODUCT_LINE
Dates are YYYY-MM-DD. PAYMENT_DATE is the settlement (issue) date: use it to pick
the base document in force. PRODUCT_LINE codes seen so far: DB = domestic (Swiss)
issuer, FB = foreign issuer in CHF, EB = bond in another currency (EUR/USD) listed on SIX.
STATUS is OK, NOT_FOUND or ERROR:<reason>. Standard library only (curl fallback for
Pythons without CA certificates); 8 requests in parallel.
"""
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (compatible; bond-document-finder)"
FIELDS = ["ISIN", "ShortName", "IssuerNameFull", "CouponRate", "MaturityDate",
          "TradingBaseCurrency", "FirstTradingDate", "PaymentDate", "ProductLine"]
URL = "https://www.six-group.com/fqs/snap.json?select={f}&where=ISIN={isin}&pagesize=5"


def fetch(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
            raise
    out = subprocess.run(["curl", "-sSfL", "-m", "25", "-A", UA, url],
                         capture_output=True, check=True)
    return out.stdout.decode("utf-8", "ignore")


def ymd(v):
    s = str(v or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else s


def lookup(isin: str):
    isin = isin.strip().upper()
    try:
        data = json.loads(fetch(URL.format(f=",".join(FIELDS), isin=isin)))
    except Exception as e:
        return [isin, f"ERROR:{type(e).__name__}"] + [""] * 8
    rows = data.get("rowData") or []
    if not rows:
        return [isin, "NOT_FOUND"] + [""] * 8
    rec = dict(zip(data.get("colNames", FIELDS), rows[0]))
    return [isin, "OK", str(rec.get("ShortName", "")), " ".join(str(rec.get("IssuerNameFull", "")).split()),
            str(rec.get("CouponRate", "")), ymd(rec.get("MaturityDate")), str(rec.get("TradingBaseCurrency", "")),
            ymd(rec.get("FirstTradingDate")), ymd(rec.get("PaymentDate")), str(rec.get("ProductLine", ""))]


def main(argv):
    ids = argv[1:]
    if ids == ["-"] or not ids:
        ids = sys.stdin.read().split()
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(lookup, ids))
    print("\t".join(["ISIN", "STATUS", "SHORT_NAME", "ISSUER", "COUPON", "MATURITY", "CCY",
                     "FIRST_TRADING", "PAYMENT_DATE", "PRODUCT_LINE"]))
    for row in rows:
        print("\t".join(row))


if __name__ == "__main__":
    main(sys.argv)
