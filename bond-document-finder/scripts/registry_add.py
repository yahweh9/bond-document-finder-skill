#!/usr/bin/env python3
"""Add a finished run to the document registry (read it back with registry_lookup.py).

Usage:
    python3 registry_add.py <csv> <workdir> [--run LABEL] [--shared]

<csv>      the run's CSV, ideally the -validated.csv (rows with Check FAIL are left out)
<workdir>  the run's work folder: firds.json / figi.json / rows.json give each ISIN's issuer, LEI and issue date
--run      label stored with each bond (default: the CSV's file name)
--shared   write to the skill's registry/ (what ships to every user), keeping only bonds whose base a
           document confirmed (Named in final terms, sibling's final terms, Standalone, programme fits)
           and bonds not public by design. Default: the user's local registry, everything.
"""
import csv
import datetime
import json
import re
import sys
from pathlib import Path

from registry_lookup import BY_DESIGN, CONFIRMED, LOCAL, NO_BASE, RANK, SHARED, merge, norm_name, rank, workdir_info
from validate_csv import kind


def base_status(s):
    """The status without suffixes such as ', issue date estimated'."""
    n = rank(s)
    return RANK[n] if n < len(RANK) else s


def entries(rows, info, run, shared):
    """Issuer entries (keyed by LEI or name) built from CSV rows."""
    today = datetime.date.today().isoformat()
    by_isin = {}
    for r in rows:
        if r.get("ISIN") and r.get("Check") != "FAIL":
            by_isin.setdefault(r["ISIN"].strip().upper(), []).append(r)
    out, skipped = {}, []
    for isin, rs in by_isin.items():
        inf = info.get(isin, {})
        if not inf.get("lei") and not inf.get("names"):
            skipped.append(f"{isin}: issuer unknown (not in firds.json / figi.json / rows.json)")
            continue
        none = [r for r in rs if kind(r["Document Type"]) == "none"]
        docs = [r for r in rs if kind(r["Document Type"]) != "none" and r.get("Link")]
        bases = [r for r in docs if kind(r["Document Type"]) in ("base", "register")]
        b = {"issue_date": inf.get("issue_date", ""), "issue_date_source": inf.get("issue_src", ""), "run": run, "added": today}
        if bases:
            b["status"] = base_status(min((r["Status"] for r in bases), key=rank))
        elif none:
            b.update(status=NO_BASE, reason=none[0]["Status"])
        else:
            skipped.append(f"{isin}: no base row")
            continue
        key = inf.get("lei") or "name-" + norm_name(inf["names"][0]).lower()
        e = out.setdefault(key, {"issuer": inf["names"][0] if inf.get("names") else "", "lei": inf.get("lei", ""),
                                 "names": [], "documents": [], "bonds": {}, "updated": ""})
        # the issuer's names and LEI are kept even when the bond is left out, so later lookups match it
        e["names"] = sorted(set(e["names"]) | set(inf.get("names", [])))
        if shared and not (b["status"] in CONFIRMED or (b["status"] == NO_BASE and BY_DESIGN.match(b["reason"]))):
            continue
        for k, field in (("base", "bases"), ("supp", "supps"), ("issue", "issue_docs")):
            b[field] = [r["Link"] for r in docs if kind(r["Document Type"]) == k or (k == "base" and kind(r["Document Type"]) == "register")]
        e["bonds"][isin] = b
        e["updated"] = today
        for r in docs:
            k = kind(r["Document Type"])
            e["documents"].append({"url": r["Link"], "date": r["Date"], "type": r["Document Type"], "kind": k,
                                   "status": r["Status"] or (b["status"] if k != "issue" else ""),
                                   "check": r.get("Check", ""), "isins": [isin]})
    return out, skipped


def target(dest, key, e):
    """Existing file for this issuer (by LEI, then by any name), else a new one."""
    if (dest / f"{key}.json").exists():
        return dest / f"{key}.json"
    names = {norm_name(n) for n in e["names"]} - {""}
    for f in dest.glob("*.json"):
        old = json.loads(f.read_text())
        if e["lei"] and old.get("lei") and old["lei"] != e["lei"]:
            continue  # different LEIs are different issuers, whatever their names
        if (e["lei"] and old.get("lei") == e["lei"]) or names & {norm_name(n) for n in old.get("names", [])}:
            return f
    return dest / f"{key}.json"


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    path, w = argv[1], argv[2]
    run = argv[argv.index("--run") + 1] if "--run" in argv else Path(path).name
    shared = "--shared" in argv
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8-sig")))
    new, skipped = entries(rows, workdir_info(w), run, shared)
    dest = SHARED if shared else LOCAL
    dest.mkdir(parents=True, exist_ok=True)
    for key, e in new.items():
        f = target(dest, key, e)
        if not e["bonds"] and not f.exists():
            continue  # names alone only enrich an issuer already on file
        old = json.loads(f.read_text()) if f.exists() else {}
        f.write_text(json.dumps(merge(old, e), indent=1, ensure_ascii=False) + "\n")
    print(f"{sum(len(e['bonds']) for e in new.values())} bonds from {sum(bool(e['bonds']) for e in new.values())} issuers written to {dest}")
    for s in skipped:
        print("  skipped " + s)


if __name__ == "__main__":
    main(sys.argv)
