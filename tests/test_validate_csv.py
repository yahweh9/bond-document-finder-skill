#!/usr/bin/env python3
"""Offline check of validate_csv.py: python3 tests/test_validate_csv.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bond-document-finder", "scripts"))
from validate_csv import confirmed, dates_in, named_base, norm, validate

# Dates in the forms prospectuses use, after whitespace is stripped (spaced-out digits too).
assert [d for d, _ in dates_in(norm("dated 13 April 2026, 2 avril 202 6, February 18, 2025, 17th July, 2026, 2026-03-17"))] == \
    ["2026-04-13", "2026-04-02", "2025-02-18", "2026-07-17", "2026-03-17"]
assert named_base(norm("PROSPECTUS SUPPLEMENT (To Prospectus dated February 18, 2025) €4,250,000,000")) == "2025-02-18"
assert named_base(norm("the Conditions set forth in the Base Prospectus dated 13 April 2026 and the supplements")) == "2026-04-13"
assert named_base(norm("no base named here, dated 1 May 2026")) is None

FILL = " the filler" * 100
FT = norm("Acme Bank Final Terms XS0000000001 Base Prospectus dated 13 April 2026, 27 November 2026" + FILL)
BASE = norm("Acme Bank base prospectus. The date of this Base Prospectus is 13 April 2026. Any currency." + FILL)
OLD = norm("Acme Bank base prospectus dated 10 April 2025" + FILL)
info = {"XS0000000001": {"issue_date": "2026-12-01", "issuer": "Acme Bank plc", "ccy": "EUR"}}


def row(t, date, link, status):
    return {"DEAL_PK": "", "ISIN": "XS0000000001", "Date": date, "Document Type": t, "Link": link, "Status": status}


# Final terms name the base: the date-only label is upgraded, the supplement follows it.
rs = validate([row("Base prospectus", "2026-04-13", "b", "By date only (unconfirmed)"),
               row("Supplement", "2026-09-03", "", "By date only (unconfirmed)"),
               row("Final terms", "2026-11-27", "f", "ISIN in filename/link")],
              info, {"b": (True, "", BASE), "f": (True, "", FT)})
assert [r["Status"] for r in rs] == ["Named in final terms", "Named in final terms", "Exact (ISIN in doc)"], rs
assert not any(r["_fail"] for r in rs)

# A "Named" label with no issue document is downgraded; a dead link is reported.
rs = validate([row("Base prospectus", "2026-04-13", "b", "Named in final terms"),
               row("Supplement", "2026-12-05", "x", "Named in final terms")],
              info, {"b": (True, "", BASE), "x": (False, "HTTP 403", "")})
assert rs[0]["Status"] == "By date only (unconfirmed)" and rs[1]["Status"] == "Link failed (not retrieved)"
assert rs[1]["_fail"] and any("window" in n for n in rs[1]["_n"])

# Final terms name a base the CSV doesn't have: the picked base fails.
rs = validate([row("Base prospectus", "2025-04-10", "o", "By date only (unconfirmed)"),
               row("Final terms", "2026-11-27", "f", "")], info, {"o": (True, "", OLD), "f": (True, "", FT)})
assert rs[0]["_fail"] and "2026-04-13" in "; ".join(rs[0]["_n"])

# A base dated after the issue date is a later base, unless an issue document names it (tap).
rs = validate([row("Base prospectus", "2026-04-13", "b", "By date only (unconfirmed)")],
              {"XS0000000001": dict(info["XS0000000001"], issue_date="2026-01-01")}, {"b": (True, "", BASE)})
assert rs[0]["Status"] == "Later base (not in force at issue)" and rs[0]["_fail"]
# Garbled text (custom font encodings) is unreadable, not evidence against the document.
rs = validate([row("Final terms", "2026-11-27", "g", "Issuer list confirms ISIN")], info, {"g": (True, "", norm("#&5%,ÿì0±a?" * 100))})
assert not rs[0]["_fail"] and rs[0]["_n"] == ["no readable text"], rs[0]["_n"]
# Final terms for another bond don't confirm a base.
other = norm("Acme Bank Final Terms XS9999999999 Base Prospectus dated 13 April 2026" + FILL)
rs = validate([row("Base prospectus", "2026-04-13", "b", "Named in final terms"),
               row("Final terms", "2026-11-27", "w", "Matched by maturity")], info, {"b": (True, "", BASE), "w": (True, "", other)})
assert rs[0]["Status"] == "By date only (unconfirmed)" and not confirmed(rs), rs

# A standalone prospectus counts as confirmed only if the ISIN was read inside it.
for text, want in ((FT, {"XS0000000001"}), ("", set())):
    rs = validate([row("Standalone prospectus", "2026-04-13", "s", "Standalone (not under programme)")], info, {"s": (True, "", text)})
    assert confirmed(rs) == want, rs
# Final terms must be dated within 30 days of the issue date, whatever the year.
for date, bad in (("2026-11-27", False), ("2026-04-13", True), ("", False)):
    rs = validate([row("Final terms", date, "f", "")], info, {"f": (True, "", FT)})
    assert rs[0]["_fail"] == bad, (date, rs[0]["_n"])
print("ok")
