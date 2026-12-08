#!/usr/bin/env python3
"""Pull the LuxSE document history (base prospectuses, supplements, final terms,
standalone prospectuses) for many ISINs at once.

ASK THE USER FIRST. This queries the data service behind luxse.com's security
pages (https://www.luxse.com/api/luxse-graphql) for every ISIN, which is
automated use of LuxSE's site. Run it only after the user has said yes for this
run; otherwise read luxse.com/security/{ISIN}/{id}?tab=DOCUMENTS pages one at a time.

Usage:
    python3 luxse_batch.py --out luxse.json - < isins.txt
    python3 luxse_batch.py --out luxse.json XS2872164160 XS2951388664

Output: luxse.json maps ISIN -> {"id", "name", "docs": [{name, publishDate,
documentPublicTypeCode, downloadUrl}]} for every ISIN found on LuxSE, and a
tab-separated summary on stdout:
    ISIN  NAME  N_FINAL_TERMS  N_BASE  N_SUPPLEMENTS  PAGE
Download links are https://dl.luxse.com/dl?v=<downloadUrl>.

Document type codes seen so far:
    D060 base prospectus (but see the warnings below)   D090 final terms / pricing supplement
    D130 supplement      D010 prospectus / offering memorandum for this bond (standalone)
    D005 registration document   D006 securities note   D004 supplement to registration document
    EXOF exchange offer notice   INIF / ERCS / PRER / NMCH notices (not documents to report)

Warnings learned in Run 4 (the date rule alone gets these wrong):
  - Supranationals (IBRD, ADB): the yearly files filed as D060 are information
    statements, not the prospectus. The final terms name the real base
    (IBRD: Prospectus 24 Sep 2021; ADB: Prospectus 9 Dec 2020).
  - publishDate is LuxSE's upload date, not the document date. EBRD re-files its
    3 July 2012 offering circular every April; IFC re-filed its 3 Oct 2023
    prospectus on 2024-10-09.
  - LuxSE often links only the next year's base to a bond: take the version in
    force from a sibling bond of the same issuer (base_picker.py does this).
  - A D010 published more than a year after the issue date is a later document,
    not the one in force (IDA's 2026 file on a 2024 bond).
  - Split base prospectuses (Deutsche Bank X-markets) come as D006 securities note +
    D005 registration document, not D060.

Standard library only (calls curl, which LuxSE accepts with a browser user agent).
Sequential with a short pause; about 3-5 s per ISIN, so 190 ISINs take ~10 minutes.
"""
import json
import subprocess
import sys
import time

API = "https://www.luxse.com/api/luxse-graphql"
UA = "Mozilla/5.0"
Q_ID = "query($isin:String!){s:securityNotFungibleByIsin(isin:$isin){id instrumentName}}"
Q_DOCS = ('query($id:String!){r:luxseDocumentsSearch(securityId:$id,searchTerm:"",size:80,page:0,'
          'sort:"publishDate,desc"){documents{name publishDate documentPublicTypeCode downloadUrl}}}')


def gql(query, variables):
    body = json.dumps({"query": query, "variables": variables})
    for attempt in range(4):
        r = subprocess.run(["curl", "-s", "-m", "30", "-X", "POST", API, "-H", "content-type: application/json",
                            "-A", UA, "--data-binary", "@-"], input=body, capture_output=True, text=True)
        try:
            return json.loads(r.stdout)
        except ValueError:
            time.sleep(3 * (attempt + 1))  # throttled or HTML error page
    return {}


def fetch(isin):
    s = (gql(Q_ID, {"isin": isin}).get("data") or {}).get("s")
    if not s:
        return None
    d = gql(Q_DOCS, {"id": s["id"]})
    docs = ((d.get("data") or {}).get("r") or {}).get("documents") or []
    return {"id": s["id"], "name": s["instrumentName"], "docs": docs}


def main(argv):
    args = argv[1:]
    out_path = "luxse.json"
    if "--out" in args:
        i = args.index("--out")
        out_path = args[i + 1]
        del args[i:i + 2]
    ids = args
    if ids == ["-"] or not ids:
        ids = sys.stdin.read().split()
    ids = [x.strip().upper() for x in ids if x.strip()]
    out = {}
    print("\t".join(["ISIN", "NAME", "N_FINAL_TERMS", "N_BASE", "N_SUPPLEMENTS", "PAGE"]))
    for n, isin in enumerate(ids, 1):
        v = fetch(isin)
        if v:
            out[isin] = v
            c = lambda code: sum(1 for x in v["docs"] if x["documentPublicTypeCode"] == code)
            print("\t".join([isin, v["name"], str(c("D090")), str(c("D060")), str(c("D130")),
                             f"https://www.luxse.com/security/{isin}/{v['id']}?tab=DOCUMENTS"]), flush=True)
        else:
            print("\t".join([isin, "NOT_ON_LUXSE", "", "", "", ""]), flush=True)
        if n % 20 == 0:
            print(f"# {n}/{len(ids)} done, {len(out)} on LuxSE", file=sys.stderr, flush=True)
        time.sleep(0.5)
    with open(out_path, "w") as f:
        json.dump(out, f)
    print(f"# {len(out)} of {len(ids)} on LuxSE; "
          f"{sum(1 for v in out.values() if any(d['documentPublicTypeCode'] == 'D090' for d in v['docs']))} "
          f"with final terms; saved {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)
