# Batch runs, spreadsheet output and the accuracy log

## Work folder (more than a handful of ISINs)
Keep everything in one work folder (formats: `workdir-format.md`) and let the scripts do the bookkeeping:
1. `isins.txt` → `validate_ids.py` → `firds_lookup.py --json firds.json` → `openfigi_lookup.py --json figi.json` (the FIRDS misses, or all when you want the pre-screen flags) (+ `euronext_lookup.py` / `six_lookup.py` where relevant) → `luxse_batch.py --out luxse.json` (ask the user at the start of the run; run it on their yes) → `registry_lookup.py --workdir <dir>`: confirmed `KNOWN` bonds are done (it writes them to `manual_registry.json`).
2. Research the `ISSUER` and `NEW` bonds by hand, biggest groups first; record each in a `manual_<issuer>.json` (version lists, fixed bases, final terms, bonds with nothing found). After opening one final terms per LuxSE issuer, record what it names in `checks.json`.
3. `python3 scripts/base_picker.py <workdir>` after each issuer: it picks the version in force for every bond, pools LuxSE documents across sibling bonds, estimates missing issue dates, applies the pre-screen, and prints what is still missing.
4. `python3 scripts/build_xlsx.py <workdir> bond-documents-$(date +%Y-%m-%d-%H%M).csv` for the CSV (always) (columns DEAL_PK, ISIN, Date, Document Type, Link, Status), and `… out.xlsx --title "Run N, date"` for the spreadsheet when asked (needs openpyxl).
5. `python3 scripts/validate_csv.py <csv> <workdir>` on the CSV (always): its summary is the accuracy report and its `-validated.csv` is the file to hand over.
6. `python3 scripts/registry_add.py <csv>-validated.csv <workdir>` (always): records the run in the user's local registry. To add confirmed entries to the registry that ships with the skill (maintainer only), add `--shared`.

Keep the work folder with the run (the user's repo keeps `runs/runN/data/`), so the run can be rebuilt or scored later (`tests/score.py` in the repo).

## Spreadsheet output (when the user asks for Excel; `build_xlsx.py` produces exactly this)
One row per document with columns `ISIN | DATE | DOCUMENT TYPE | NAME | LINKS` (then ISSUER, NOTES), links clickable. At the bottom, after two blank rows, a **MISSED BONDS** list: every ISIN with no base document retrieved, with ISSUER, REASON (not found, not public by design, gated, version not confirmed, base identified but not retrieved) and whether an issue-level document was found. Report the missed count in the closing lines too.

## Accuracy log (after every run, not after a single-ISIN question unless asked)
1. Find `bond-search-accuracy.md` in the working directory or the user's bond-document-finder repo. If none exists, offer to start one.
2. Add one overview row and one run section using `accuracy-scorecard.md`: scorecard first, then results by issuer, then method notes and errors.
3. If this run's checks changed an earlier run's answer, update that earlier run's scorecard and overview row too, and say what changed.
4. If the log is in a git repository, commit it; push only when the user has asked for the log to be kept on GitHub (they have for their own repo).
