#!/usr/bin/env python3
"""Build the run spreadsheet from base_picker.py output.

Usage:
    python3 build_xlsx.py <workdir> <out.xlsx> [--title "Run 5, 2027-01-15"]
    python3 build_xlsx.py <workdir> <out.csv>   CSV instead: DEAL_PK | ISIN | Date | Document Type | Link | Status (no openpyxl needed);
                                                DEAL_PK from <workdir>/deal_pk.tsv (ISIN<TAB>DEAL_PK), blank if absent

Reads <workdir>/rows.json (and isins.txt or input.txt for the ISIN order).
Sheets:
    Documents  one row per document: ISIN | DATE | DOCUMENT TYPE | NAME | LINKS | ISSUER | NOTES,
               links clickable; base rows start NOTES with their [status]. After two blank
               rows, MISSED BONDS: every ISIN with no base document retrieved, with the reason.
    By ISIN    one row per bond: issuer, issue date and its source, base found, status.
    Read me    how to read the statuses.
Needs openpyxl (pip install openpyxl).
"""
import csv, json, os, re, sys

W, OUT = sys.argv[1], sys.argv[2]
TITLE = sys.argv[sys.argv.index("--title") + 1] if "--title" in sys.argv else "Bond documents"
R = json.load(open(f"{W}/rows.json"))
rows, status, ISSUER = R["rows"], R["status"], R["issuer"]
if os.path.exists(f"{W}/isins.txt"):
    ALL = [l.strip().upper() for l in open(f"{W}/isins.txt") if l.strip()]
else:
    ALL = [p[1].strip() for p in (l.rstrip("\n").split("\t") for l in open(f"{W}/input.txt"))
           if len(p) > 1 and re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", p[1].strip())]
order = {i: n for n, i in enumerate(ALL)}

TYPE_RANK = {"Fina": 0, "424B": 0, "Pros": 1, "List": 1, "Base": 2, "Supp": 3, "No b": 4}
rows.sort(key=lambda r: (order[r["isin"]], TYPE_RANK.get(r["type"][:4], 5), r["date"] or "9999"))

if OUT.lower().endswith(".csv"):
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads accents
        w = csv.writer(f)
        MATCH = ("Exact (ISIN in doc)", "ISIN in filename/link", "Issuer list confirms ISIN", "Matched by maturity", "Pattern URL (unverified)")
        def st(r):
            if r["type"].startswith(("Base", "Supplement")):
                return status[r["isin"]]["status"]
            if r["type"] == "No base document found":
                return r["name"]  # the reason
            return next((m for m in MATCH if r["note"].startswith(m)), "")
        pk = {}
        if os.path.exists(f"{W}/deal_pk.tsv"):
            for l in open(f"{W}/deal_pk.tsv"):
                p = l.rstrip("\n").split("\t")
                if len(p) > 1:
                    pk[p[0].strip().upper()] = p[1].strip()
        w.writerow(["DEAL_PK", "ISIN", "Date", "Document Type", "Link", "Status"])
        w.writerows([pk.get(r["isin"], ""), r["isin"], r["date"], r["type"], r["url"], st(r)] for r in rows)
    print("saved", OUT, "rows", len(rows))
    sys.exit()

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

F = Font(name="Arial", size=10)
HF = Font(name="Arial", size=10, bold=True, color="FFFFFF")
LINK = Font(name="Arial", size=10, color="0563C1", underline="single")
def header(ws, cols, color):
    ws.append(cols)
    for c in ws[ws.max_row][:len(cols)]:
        c.font = HF
        c.fill = PatternFill("solid", fgColor=color)
        c.alignment = Alignment(vertical="center")


wb = Workbook()
ws = wb.active
ws.title = "Documents"
header(ws, ["ISIN", "DATE", "DOCUMENT TYPE", "NAME", "LINKS", "ISSUER", "NOTES"], "1F3864")
for r in rows:
    note = r["note"]
    if r["type"].startswith("Base prospectus (in force"):
        st = status[r["isin"]]["status"]
        if st and not note.startswith(st):
            note = f"[{st}] " + note
    ws.append([r["isin"], r["date"], r["type"], r["name"], r["url"], r["issuer"], note])
    n = ws.max_row
    for c in ws[n]:
        c.font = F
        c.alignment = Alignment(vertical="top", wrap_text=c.column in (4, 7))
    if r["url"]:
        cell = ws.cell(n, 5)
        cell.value = "Open"
        cell.hyperlink = r["url"]
        cell.font = LINK
last_doc_row = ws.max_row

# ---------- missed bonds ----------
missed = []
for i in ALL:
    s = status[i]
    if s["base"]:
        continue
    rs = [r for r in rows if r["isin"] == i]
    nb = next((r for r in rs if r["type"] == "No base document found"), None)
    other = next((r for r in rs if r["type"].startswith(("Base", "Prospectus (later"))), None)
    if nb:
        reason = nb["name"]
        note = nb["note"]
    elif other and not other["url"]:
        reason = "Base identified but not retrieved"
        note = other["name"] + ". " + other["note"]
    elif other:
        reason = other["type"]
        note = other["name"]
    else:
        reason = "Not found"
        note = ""
    missed.append((i, ISSUER[i], reason, "Yes" if s["ft"] else "No", note))

ws.append([])
ws.append([])
r0 = ws.max_row + 1
ws.cell(r0, 1, f"MISSED BONDS: no base document retrieved ({len(missed)} of {len(ALL)})").font = Font(name="Arial", size=11, bold=True)
header(ws, ["ISIN", "ISSUER", "REASON", "ISSUE-LEVEL DOC FOUND?", "NOTES"], "C00000")
for m in missed:
    ws.append(list(m))
    for c in ws[ws.max_row][:5]:
        c.font = F
        c.alignment = Alignment(vertical="top", wrap_text=c.column in (3, 5))
for col, w in zip("ABCDEFG", [15, 12, 34, 62, 8, 34, 70]):
    ws.column_dimensions[col].width = w
ws.freeze_panes = "A2"
ws.auto_filter.ref = f"A1:G{last_doc_row}"

# ---------- per-ISIN summary ----------
MISSED_REASON = {m[0]: m[2] for m in missed}
sm = wb.create_sheet("By ISIN")
header(sm, ["ISIN", "ISSUER", "ISSUE DATE", "ISSUE DATE SOURCE", "BASE FOUND", "BASE STATUS", "ISSUE-LEVEL DOC"], "1F3864")
for i in ALL:
    s = status[i]
    sm.append([i, ISSUER[i], s.get("issue") or "", s.get("issue_src", ""), "Yes" if s["base"] else "No", s["status"] or "Missed: " + MISSED_REASON.get(i, ""), "Yes" if s["ft"] else "No"])
    for c in sm[sm.max_row]:
        c.font = F
for col, w in zip("ABCDEFG", [15, 34, 12, 30, 11, 60, 15]):
    sm.column_dimensions[col].width = w
sm.freeze_panes = "A2"
sm.auto_filter.ref = f"A1:G{sm.max_row}"

note = wb.create_sheet("Read me")
for line in [
    f"{TITLE}: documents for {len(ALL)} bonds.",
    "Documents: one row per document, an ISIN can have several rows. 'Open' in LINKS is a clickable link; dl.luxse.com links are direct downloads.",
    "Base status in NOTES: [Named in final terms] = the bond's own final terms name this base (check 1). [Named in a sibling's final terms] = another bond of the same issuer and programme period names it. [Programme fits] = check 2 passed.",
    "[By date only] = latest version dated on or before the issue date: a candidate, not confirmed. 'Issue date estimated' = no public final terms, so the issue date was estimated from the ISIN sequence. 'Near a version change' = that estimate is within 30 days of the next version, so the pick may be off by one version.",
    "By ISIN: one row per bond with its base status. MISSED BONDS (bottom of Documents): bonds with no base document retrieved and why; rates in the accuracy log count them as not found.",
]:
    note.append([line])
    note.cell(note.max_row, 1).font = F
note.column_dimensions["A"].width = 140
wb.save(OUT)
print("saved", OUT, "rows", len(rows), "missed", len(missed))
