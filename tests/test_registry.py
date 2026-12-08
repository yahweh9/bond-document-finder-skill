#!/usr/bin/env python3
"""Offline check of registry_add.py / registry_lookup.py: python3 tests/test_registry.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bond-document-finder", "scripts"))
import registry_add as ra
import registry_lookup as rl

info = {"XS0000000001": {"lei": "LEI1", "names": ["Acme Bank plc", "ACME BK"], "issue_date": "2026-06-01", "issue_src": "FIRDS"},
        "XS0000000002": {"lei": "LEI1", "names": ["Acme Bank plc"], "issue_date": "2026-07-01", "issue_src": "FIRDS"},
        "XS0000000003": {"lei": "", "names": ["Dragon LGFV"], "issue_date": "", "issue_src": ""}}


def row(isin, t, date, link, status, check="PASS"):
    return {"ISIN": isin, "Date": date, "Document Type": t, "Link": link, "Status": status, "Check": check}


rows = [row("XS0000000001", "Base prospectus", "2026-04-13", "u/base26", "Named in final terms"),
        row("XS0000000001", "Supplement", "2026-05-01", "u/supp1", "Named in final terms"),
        row("XS0000000001", "Final terms", "2026-05-28", "u/ft1", "Exact (ISIN in doc)"),
        row("XS0000000001", "Supplement", "2026-05-20", "u/bad", "Named in final terms", "FAIL"),
        row("XS0000000002", "Base prospectus", "2026-04-13", "u/base26", "By date only (unconfirmed)"),
        row("XS0000000003", "No base document found", "", "", "Private placement / Chinese LGFV - not public", "-")]

with tempfile.TemporaryDirectory() as d:
    shared, local = Path(d, "shared"), Path(d, "local")
    for shr, dest in ((True, shared), (False, local)):
        new, skipped = ra.entries(rows, info, "Test run", shr)
        dest.mkdir()
        for k, e in new.items():
            if e["bonds"]:
                ra.target(dest, k, e).write_text(json.dumps(rl.merge({}, e)))
    # shared keeps the confirmed bond and the not-public one, drops the date-only pick, never the FAIL row
    s = json.loads((shared / "LEI1.json").read_text())
    assert set(s["bonds"]) == {"XS0000000001"}
    assert s["bonds"]["XS0000000001"]["supps"] == ["u/supp1"]
    assert "ACME BK" in s["names"]
    assert json.loads((shared / "name-dragonlgfv.json").read_text())["bonds"]["XS0000000003"]["reason"].startswith("Private")

    reg = rl.load((shared, local))
    idx = rl.index(reg)
    assert rl.describe("XS0000000001", reg, idx, {})[0] == "KNOWN"
    k, line = rl.describe("XS0000000002", reg, idx, {})
    assert k == "KNOWN" and "unconfirmed" in line, line          # local overlay adds the date-only bond
    k, line = rl.describe("XS0000000009", reg, idx, {"names": ["ACME BK"], "issue_date": "2027-09-01"})
    assert k == "ISSUER" and "candidate for issue 2027-09-01: 2026-04-13" in line and "over 12 months" in line, line
    assert rl.describe("XS0000000010", reg, idx, {})[0] == "NEW"

    m = rl.manual_entry(reg, ["XS0000000001", "XS0000000003", "XS0000000010"])
    assert m["bases"][0]["url"] == "u/base26" and m["bases"][0]["supps"] == [["2026-05-01", "u/supp1", "Supplement"]]
    assert m["ft"][0][3] == "u/ft1" and m["none"][0][0] == "XS0000000003"

# issuers named only in CJK script, or with different LEIs, are never merged
assert rl.norm_name("中国农业发展银行") and rl.norm_name("中国农业发展银行") != rl.norm_name("オリックス株式会社")
with tempfile.TemporaryDirectory() as d:
    p = Path(d)
    (p / "LEI_A.json").write_text(json.dumps({"lei": "LEI_A", "names": ["オリックス株式会社", "ORIX CORP"]}))
    assert ra.target(p, "LEI_B", {"lei": "LEI_B", "names": ["中国农业发展银行"]}).name == "LEI_B.json"
    assert ra.target(p, "LEI_C", {"lei": "LEI_C", "names": ["ORIX CORP"]}).name == "LEI_C.json"
    assert ra.target(p, "name-orixcorp", {"lei": "", "names": ["ORIX CORP"]}).name == "LEI_A.json"
assert rl.merge({"lei": "A", "issuer": "X"}, {"lei": "B", "issuer": "Y"})["lei"] == "A"

# a better status wins on merge, whichever side it is on
a = {"bonds": {"X": {"status": "Named in final terms"}}, "documents": []}
assert rl.merge(a, {"bonds": {"X": {"status": "By date only (unconfirmed)"}}})["bonds"]["X"]["status"] == "Named in final terms"
assert rl.rank("Named in a sibling's final terms (same programme), issue date estimated") == 1
print("ok")
