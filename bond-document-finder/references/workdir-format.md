# Run work folder: file formats

A batch run keeps everything in one work folder (the scratchpad, or `runs/runN/data/` in the user's repo), so `base_picker.py` and `build_xlsx.py` can be re-run at any point and the run can be reproduced or scored later. Run 4's folder (`runs/run4/data/` in the repo) is a complete example.

| File | Written by | Content |
|---|---|---|
| `isins.txt` | you | One ISIN per line, in the user's order. (Or `input.txt`: a FIRDS-style export with the ISIN in column 2.) |
| `deal_pk.tsv` | you, if the input has deal IDs | `ISIN<TAB>DEAL_PK` per line; `build_xlsx.py` puts it in the CSV's DEAL_PK column (blank for ISINs not listed) |
| `figi.json` | `openfigi_lookup.py --json figi.json` | ISIN → `[issuer, ticker, security type, prescreen]` |
| `luxse.json` | `luxse_batch.py --out luxse.json` (user's OK first) | ISIN → `{id, name, docs}` |
| `checks.json` | you, after check 1 | issuer name (as in `figi.json`) → what the opened final terms say (below) |
| `manual_<issuer>.json` | you, per issuer researched by hand | bases, version lists, final terms, and bonds with nothing found (below) |
| `manual_registry.json` | `registry_lookup.py --workdir` | bonds already in the registry, as fixed bases (same format as `manual_<issuer>.json`); don't edit, re-run the lookup |
| `rows.json` | `base_picker.py` | rows + per-ISIN status, input to `build_xlsx.py` |

## manual_<issuer>.json

```json
{
  "issuer": "HSBC Bank plc",
  "source": "hsbc.com issuance programmes",
  "isins": ["XS2810190582", "XS2775016194"],

  "versions": [
    {"date": "2023-05-18", "name": "... Base Prospectus dated 18 May 2023", "url": "https://...",
     "status": "By date only (unconfirmed)",
     "note": "how it was found",
     "supps": [["2024-02-26", "https://...", "Supplement February 2024"]]}
  ],

  "bases": [
    {"isins": ["XS2858194157"], "date": "2024-07-16", "name": "...", "url": "https://...",
     "status": "Named in final terms", "note": "...", "type": "Base prospectus (in force at issue)",
     "supps": [["2024-09-02", "https://...", "1st supplement"]]}
  ],

  "ft": [["XS2858194157", "2024-10-08", "Pricing Supplement ...", "https://...", "Exact (ISIN in doc)"]],

  "issue_dates": {"XS2810190582": "2024-04-30"},

  "none": [["XS2848942947", "Programme not identified", "", "why"]]
}
```

- **versions**: the issuer's version list. `base_picker.py` picks the latest dated on or before each bond's issue date, and attaches the supplements dated on or before it. Use it when you have the list but haven't checked each bond.
- **bases**: a base fixed for specific ISINs (after check 1 or 2, a standalone document, an SEC shelf). Overrides `versions`. Leave `url` empty for a base identified but not retrieved: it then counts as missed.
- **ft**: issue-level documents: `[ISIN, date, title, url, match]`, optional 6th field = document type (e.g. "424B5 prospectus supplement"). Their dates also serve as issue dates.
- **none**: `[ISIN, reason, url, note]`. Reasons: No prospectus (sovereign) · Exempt, not published · Private placement · 144A-only · Unlisted · Recently priced – not yet published · Blocked · Gated · Unknown.
- **status** values: Named in final terms · Named in a sibling's final terms (same programme) · By date, programme fits · By date only (unconfirmed) · By date, version list incomplete · Standalone (not under programme) · Base identified but not retrieved.

## checks.json (check 1 on LuxSE issuers)

One entry per issuer whose final terms you opened. Keys:

```json
{
  "INTL BK RECON & DEVELOP": {"force": "IBRD_Prospectus_2021_FINAL", "date": "2021-09-24", "supps": [],
     "note": "Final terms of XS2872164160 (opened) name the Prospectus dated September 24, 2021. ..."},
  "INTL FINANCE CORP": {"date": "2023-10-03", "name_has": "IFC_2023", "note": "Final terms of XS2924052868 (opened) name ..."},
  "KOMMUNALBANKEN AS": {"pub": "2024-03-21", "note": "Final terms of XS2920501868 (opened) name ..."}
}
```

- `force`: the LuxSE document name to use whatever its upload date (the date rule picked the wrong file).
- `pub` or `name_has`: identify the named version by LuxSE upload date or by a piece of its name. Bonds whose date-rule pick is that version get "Named"; earlier bonds keep the date rule.
- `date`: the document's own date, when LuxSE's upload date differs.
- `supps`: LuxSE supplement names to attach, instead of the date rule.
- `note`: must contain the ISIN whose final terms you opened. That bond gets "Named in final terms", and its siblings get "Named in a sibling's final terms".
