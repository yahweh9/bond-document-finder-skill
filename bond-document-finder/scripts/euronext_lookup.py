#!/usr/bin/env python3
"""Identify bonds listed on any Euronext market from their ISINs, in one batch.

Reads the public product page live.euronext.com/en/product/bonds/{ISIN}-{MIC}
and parses its <meta name="description">, which carries the long bond name
(usually issuer + coupon + maturity), the instrument type, the MIC and the
market name. The page resolves to the right market whichever MIC is in the URL,
so one request per ISIN is enough.

Usage:
    python3 euronext_lookup.py BE0002922038 BE0390370428 ...
    python3 euronext_lookup.py - < isins.txt

Output: tab-separated rows
    ISIN  STATUS  BOND_NAME  INSTRUMENT_TYPE  MIC  MARKET  URL
STATUS is OK, NOT_FOUND (not on Euronext) or ERROR:<reason>.
Standard library only; requests run in parallel (8 at a time).
"""
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (compatible; bond-document-finder)"
URL = "https://live.euronext.com/en/product/bonds/{isin}-XBRU"
META = re.compile(r'<meta name="description" content="Bond (.*?) Live Euronext quotes', re.S)
# "<NAME> <TYPE> <ISIN> <MIC> <MARKET>"
# The instrument type is the run of words with lowercase letters just before the ISIN
# ("Bonds", "Municipal bonds", "Medium-term notes"); the name (all caps, with flags such as
# SUB, CALL, COVERED and the currency) comes before it.
TAIL = re.compile(r"^(?P<name>.*?) (?P<type>[A-Z][a-z][A-Za-z-]*(?: [a-z][A-Za-z-]*)*) "
                  r"(?P<isin>[A-Z]{2}[A-Z0-9]{9}\d) (?P<mic>[A-Z]{4}) (?P<market>.+)$")


def fetch(url: str) -> str:
    """urllib first; fall back to curl (system cert store) if Python lacks CA certs."""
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


def lookup(isin: str):
    isin = isin.strip().upper()
    url = URL.format(isin=isin)
    try:
        html = fetch(url)
    except Exception as e:  # network error, 404, etc.
        return [isin, f"ERROR:{type(e).__name__}", "", "", "", "", url]
    m = META.search(html)
    if not m:
        return [isin, "NOT_FOUND", "", "", "", "", url]
    desc = " ".join(m.group(1).split())
    t = TAIL.match(desc)
    if not t:
        return [isin, "OK", desc, "", "", "", url]
    page = f"https://live.euronext.com/en/product/bonds/{isin}-{t['mic']}"
    return [isin, "OK", t["name"], t["type"], t["mic"], t["market"], page]


def main(argv):
    ids = argv[1:]
    if ids == ["-"] or not ids:
        ids = sys.stdin.read().split()
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(lookup, ids))
    print("\t".join(["ISIN", "STATUS", "BOND_NAME", "INSTRUMENT_TYPE", "MIC", "MARKET", "URL"]))
    for row in rows:
        print("\t".join(row))


if __name__ == "__main__":
    main(sys.argv)
