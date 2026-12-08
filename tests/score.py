#!/usr/bin/env python3
"""Score a run's base-document picks against the answer key.

The key (tests/answer_key.json) holds bonds whose base was confirmed by reading
the final terms (check 1) or the programme's terms (check 2): 67 bonds from Runs 2
and 4. A pick is right when its document date matches the key's (or both say
"standalone").

Usage:
    python3 tests/score.py <workdir-with-rows.json> [--run 4] [--show-wrong]

Typical regression test after changing the skill's scripts:
    cp -r runs/run4/data /tmp/r4
    python3 bond-document-finder/scripts/base_picker.py /tmp/r4 --date-only && python3 tests/score.py /tmp/r4 --run 4
    python3 bond-document-finder/scripts/base_picker.py /tmp/r4             && python3 tests/score.py /tmp/r4 --run 4
The first line measures the date rule alone (no check 1 results). The second should
stay at 100%: if it drops, a script change broke a confirmed answer.

To measure a fresh re-run of the skill: run it on runs/run4/data/isins (or a sample),
keep its work folder, and score that folder.
"""
import collections
import json
import os
import sys

KEY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "answer_key.json")


def picks(rows, isin):
    out = []
    for r in rows:
        if r["isin"] != isin:
            continue
        t = r["type"]
        if t.startswith("Base prospectus (in force"):
            out.append((r["date"], r["name"]))
        elif t.startswith(("Prospectus / offering memorandum (standalone)", "Listing particulars (standalone)")):
            out.append(("standalone", r["name"]))
    return out


def main(argv):
    W = argv[1]
    run = int(argv[argv.index("--run") + 1]) if "--run" in argv else None
    R = json.load(open(os.path.join(W, "rows.json")))
    key = [e for e in json.load(open(KEY))["entries"] if run is None or e["run"] == run]
    key = [e for e in key if e["isin"] in R["status"]]
    res = collections.Counter()
    by_issuer = collections.defaultdict(collections.Counter)
    wrong = []
    for e in key:
        got = picks(R["rows"], e["isin"])
        if not got:
            v = "missing"
        elif e["expected_base_date"] in [g[0] for g in got]:
            v = "right"
        elif e["expected_base_name"] in [g[1] for g in got]:
            v = "date"  # right document, but shown with LuxSE's upload date
        else:
            v = "wrong"
            wrong.append((e["isin"], e["issuer"], e["expected_base_date"], [g[0] for g in got]))
        res[v] += 1
        by_issuer[e["issuer"]][v] += 1
    n = len(key)
    if not n:
        print("No answer-key bonds in this work folder.")
        return
    print(f"Scored {n} bonds with a confirmed answer:")
    print(f"  right document and date        {res['right']:3d} ({res['right']/n:.0%})")
    print(f"  right document, wrong date     {res['date']:3d} ({res['date']/n:.0%})   (LuxSE upload date shown)")
    print(f"  wrong document                 {res['wrong']:3d} ({res['wrong']/n:.0%})")
    print(f"  no base found                  {res['missing']:3d} ({res['missing']/n:.0%})")
    print("By issuer (right / right doc wrong date / wrong / none):")
    for iss, c in sorted(by_issuer.items(), key=lambda x: -sum(x[1].values())):
        print(f"  {iss:34s} {c['right']:3d} / {c['date']:3d} / {c['wrong']:3d} / {c['missing']:3d}")
    print("Note: issuers researched by hand (manual_*.json) already carry what their final terms said, "
          "so --date-only mainly tests the LuxSE picks.")
    if "--show-wrong" in argv and wrong:
        print("Wrong picks (ISIN, issuer, expected, got):")
        for w in wrong:
            print("  ", *w)


if __name__ == "__main__":
    main(sys.argv)
