#!/usr/bin/env python3
"""Identify bonds from their ISINs with OpenFIGI's free mapping API, in one batch,
and pre-screen the ones whose documents are probably not public.

OpenFIGI (api.openfigi.com/v3/mapping) needs no key: 10 ISINs per request and
about 25 requests a minute, so the script paces itself (~2.6 s per request).
It sends the ISINs and nothing else. In testing it identified most XS bonds
missing from FIRDS (Run 3: 18 of 20; Run 4: 182 of 190).

Usage:
    python3 openfigi_lookup.py XS2900296869 XS2872164160 ...
    python3 openfigi_lookup.py - < isins.txt
    python3 openfigi_lookup.py --json figi.json - < isins.txt   # also save JSON

Output: tab-separated rows
    ISIN  STATUS  ISSUER  TICKER  SECURITY_TYPE  PRESCREEN
STATUS is OK, NOT_FOUND or ERROR:<reason>.
PRESCREEN flags bonds to record as not public before spending any search:
    144A/Reg S       ticker marks a 144A or Reg S tranche with a coupon of 4% or more:
                     a high-yield style deal whose offering memorandum is not public by
                     design. Check the venue once: some list full listing particulars
                     (e.g. LuxSE Euro MTF for Lorca/MasOrange).
    LGFV?            issuer name looks like a Chinese local-government financing
                     vehicle (offering circular rarely public; check HKEX/MOX once)
It is a hint, not a verdict: confirm with one look at the listing venue.
The JSON file maps ISIN -> [issuer, ticker, security type, prescreen].
Standard library only (curl fallback if Python lacks CA certificates).
"""
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.openfigi.com/v3/mapping"
BATCH = 10
PAUSE = 2.6

LGFV = re.compile(
    r"\b(INVEST\w*|INV|CONS(TRUCTION)?|URBAN|CITY|DEVELOP(MENT)?|HOLDING GROUP|"
    r"STATE[- ]OWNED|ASSET MANAGEMENT|INDUSTRIAL INVESTMENT|COMMUNICATIONS INVESTMENT)\b")
CHINA_HINT = re.compile(
    r"\b(SHANDONG|HENAN|HUNAN|HUBEI|JIANGSU|ZHEJIANG|SICHUAN|CHONGQING|GUANGXI|YUNNAN|GUIZHOU|"
    r"SHAANXI|SHANXI|ANHUI|JIANGXI|FUJIAN|HEBEI|LIAONING|JILIN|TIANJIN|XINJIANG|INNER MONGOLIA|"
    r"WEIFANG|WEISHI|ZIYANG|LINYI|TAIZHOU|ZOUCHENG|CHOUZHOU|HN |QINGDAO|NANJING|WUHAN|"
    r"CHENGDU|XIAN|KUNMING|ZHENGZHOU|CHANGSHA|HEFEI|JINAN|YANCHENG|ZIBO|YANTAI)")


def post(body: bytes) -> list:
    """urllib first; fall back to curl (system cert store) if Python lacks CA certs."""
    try:
        req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read())
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
            raise
    out = subprocess.run(["curl", "-sSf", "-m", "40", "-X", "POST", API,
                          "-H", "Content-Type: application/json", "--data-binary", "@-"],
                         input=body, capture_output=True, check=True)
    return json.loads(out.stdout)


def prescreen(name: str, ticker: str) -> str:
    t = (ticker or "").upper()
    if re.search(r"\b(144A|REGS)\b", t):
        # ticker like "ASSEMB 6.25 07/01/30 144A": high-yield style only from a 4% coupon
        # (IDA, OMERS and other high-grade Reg S tranches are not flagged)
        m = re.search(r"\s(\d+(?:\.\d+)?)\s", t)
        if m and float(m.group(1)) >= 4:
            return "144A/Reg S"
    n = (name or "").upper()
    if CHINA_HINT.search(n) and LGFV.search(n):
        return "LGFV?"
    return ""


def lookup(isins):
    out = {}
    for k in range(0, len(isins), BATCH):
        chunk = isins[k:k + BATCH]
        body = json.dumps([{"idType": "ID_ISIN", "idValue": x} for x in chunk]).encode()
        res, err = None, ""
        for attempt in range(4):
            try:
                res = post(body)
                break
            except urllib.error.HTTPError as e:
                err = f"HTTP{e.code}"
                time.sleep(15 if e.code == 429 else 5)  # 429 = rate limited
            except Exception as e:
                err = type(e).__name__
                time.sleep(5)
        for i, x in enumerate(chunk):
            if res is None:
                out[x] = ["ERROR:" + err, None, None, None, ""]
                continue
            item = res[i] if i < len(res) else {}
            d = (item.get("data") or [None])[0]
            if not d:
                out[x] = ["NOT_FOUND", None, None, None, ""]
            else:
                name, tick = d.get("name"), d.get("ticker")
                out[x] = ["OK", name, tick, d.get("securityType2") or d.get("securityType"),
                          prescreen(name, tick)]
        if k + BATCH < len(isins):
            time.sleep(PAUSE)
    return out


def main(argv):
    args = argv[1:]
    json_path = None
    if "--json" in args:
        i = args.index("--json")
        json_path = args[i + 1]
        del args[i:i + 2]
    ids = args
    if ids == ["-"] or not ids:
        ids = sys.stdin.read().split()
    ids = [x.strip().upper() for x in ids if x.strip()]
    res = lookup(ids)
    print("\t".join(["ISIN", "STATUS", "ISSUER", "TICKER", "SECURITY_TYPE", "PRESCREEN"]))
    for x in ids:
        st, name, tick, typ, pre = res[x]
        print("\t".join([x, st, name or "", tick or "", typ or "", pre]))
    if json_path:
        with open(json_path, "w") as f:
            json.dump({x: [res[x][1], res[x][2], res[x][3], res[x][4]] for x in ids}, f, indent=0)
    n_ok = sum(1 for v in res.values() if v[0] == "OK")
    print(f"# {n_ok} of {len(ids)} identified; "
          f"{sum(1 for v in res.values() if v[4])} pre-screened as probably not public", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)
