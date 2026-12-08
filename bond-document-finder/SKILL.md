---
name: "bond-document-finder"
description: "Find a bond's base prospectus (version in force at issue, with supplements) and its final terms from an ISIN, CUSIP, company name or bond row; one bond or a list."
disable-model-invocation: true
model: claude-sonnet-5-5
argument-hint: "What would you like to find?"

---

# Bond Document & Prospectus Finder

If invoked with no ISIN, CUSIP, company name or bond row, reply only:
"Bond Document & Prospectus Finder skill active. Please provide an ISIN or a Company Name."

## Goal: the base document in force at the issue date

For every bond, find its **base document: the version in force on the issue date, plus its supplements dated on or before that date.** A later version is a different document, often with different terms. Final terms / pricing supplements are secondary: take them when they are on a page you already read or cost one extra search, never while the base is still missing.

| Situation | Base document |
|---|---|
| Programme drawdown (EMTN, MTN, covered bond, pandbrieven) | Base prospectus / offering circular / base information memorandum in force at the issue date + its supplements dated ≤ issue date |
| Standalone issue (no programme) | The standalone prospectus / information memorandum / offering circular itself |
| US SEC-registered | Base shelf prospectus (S-3/F-3) + the prospectus supplement (424B2/424B5) |
| Tap of an existing line | The base in force at the **original** issue, plus the one in force at the tap if different |
| Sovereign (e.g. Belgian OLOs) | No prospectus by design; the issuance procedure / framework law is the closest equivalent |

Don't search the web for an ISIN: base documents rarely contain drawdown ISINs and exchange pages are JavaScript. **Identify the issuer and issue date first, then read the issuer's own document page and archive.** Web search finds *where* an issuer keeps documents, not the documents.

`scripts/` and `references/` sit next to this file. Run scripts with `python3 <skill-dir>/scripts/<name>.py`. For more than a handful of ISINs, follow `references/batch-runs.md` (work folder, spreadsheet, accuracy log).

**The registry holds what earlier runs found** (`registry/` next to this file, plus the user's own `~/.bond-finder/registry/`). **Never open, read, list or grep those files**: they grow large. Use only `scripts/registry_lookup.py`, which prints one line per ISIN asked about, and `scripts/registry_add.py`, which records a run.

## Workflow

### 1. Validate (one command for the whole input)
`python3 scripts/validate_ids.py ID1 ID2 …` → drop INVALID ones and list them as `Invalid ISIN.` / `Invalid CUSIP.` in the output. If every identifier is invalid, reply only with that line and stop. Never compute check digits mentally.

### 1b. Check the registry (one command, before any lookup or search)
`python3 scripts/registry_lookup.py ID1 ID2 …` (batch runs: `--workdir <dir>` after step 2's FIRDS / OpenFIGI files exist, which also matches issuers and writes `manual_registry.json` for `base_picker.py`). Per ISIN:
- `KNOWN` with a confirmed status (`Named in final terms`, `Named in a sibling's…`, `Standalone`, `By date, programme fits`) or a not-public reason: **done**; use its line as the answer and skip steps 2–6 for it. `KNOWN … unconfirmed`: treat its base as the candidate and run check 1 or 2.
- `ISSUER`: the issuer's base versions on file and a date-rule candidate. Start step 4 from them, and look on the issuer page only for what the line says may be missing (newer versions, supplements, a second programme).
- `NEW`: the full workflow.

### 2. Identify the issuer and the issue date (before any document search)
- **European batches: start with FIRDS.** `python3 scripts/firds_lookup.py --json firds.json - < isins.txt` → issuer, currency, amount, maturity, coupon, venues (listing venue marked `*`: where documents probably live) and a trading start date, which is an upper bound on the issue date. Not in FIRDS: SIX, UK-only venues, unlisted 144A, Samurai, bonds priced in the last few days. Send only its NOT_FOUND ISINs on.
- Euronext candidates (BE, FR, NL, PT, IE, NO, IT, many XS): `python3 scripts/euronext_lookup.py ISIN1 …`. SIX (CH ISINs, or bonds the user says are on SIX): `python3 scripts/six_lookup.py ISIN1 …`, which also gives the payment (issue) date. Unsure? Run both.
- US ISIN/CUSIP, or XS notes of an SEC registrant → follow `references/edgar.md`.
- XS and other ISINs with no venue data → `python3 scripts/openfigi_lookup.py --json figi.json - < isins.txt` → issuer, ticker and a PRESCREEN flag (step 3).
- LuxSE holds documents for many XS bonds, even ones not shown as LuxSE-listed. Security pages: `luxse.com/security/{ISIN}/{id}?tab=DOCUMENTS`. `scripts/luxse_batch.py --out luxse.json - < isins.txt` pulls all at once but is automated use of LuxSE's site: **ask the user at the start of every batch run, before any searching** (one question, with the ISIN count), and run it on their yes; otherwise read pages one at a time.
- Anything still unidentified → one web search on the quoted ISIN.
- **Get the issue date for every ISIN.** Cheapest first: issuer's own bond list, Euronext "New listing" notice date, aggregator pages (cbonds, easybourse, finanzen.net, boerse-frankfurt: dates and identification only, never a document source). For taps, the original issue date counts. With no public date, `base_picker.py` estimates one from the ISIN sequence and flags `issue date estimated` / `near a version change`: confirm those first.
- Decode truncated Euronext issuer names with the table at the end of `references/issuer-playbook.md`.

### 3. Group and classify
Group the ISINs by issuer **and programme**: one find usually covers every bond of that programme year. Classify each issuer with `references/issuer-playbook.md`; the type says what base to expect and where it lives.

**Mark not-public bonds before searching**: OpenFIGI flags `144A/Reg S` (high-yield offering memorandum) and `LGFV?` (Chinese local-government vehicle); also exchange-offer notes and announced private placements. Record them as missed with the reason, take at most one look at the listing venue, no searches.

### 4. Find the base document in force at each issue date
1. Known issuer in `references/issuer-playbook.md`? Go straight to its page and archive.
2. Otherwise one search: `"<issuer>" (EMTN OR "base prospectus" OR "offering circular" OR "information memorandum") investor relations debt`.
3. Read the page and pull **all** document links at once (WebFetch or `curl -sL` for plain HTML; a browser tool for JavaScript, bot-blocked or gated pages). List every base version and supplement with its date.
   - **Disclaimer gate? Never bypass it; ask the user first** and follow `references/disclaimer-gates.md`.
4. For each ISIN, pick the **latest base version dated on or before the issue date** and its supplements ≤ issue date. **This is only a candidate**: date-only picks are wrong for about 1 issuer in 3. Confirm with step 5 or 6.
   - LuxSE dates mislead (supranationals, re-filings): see the LuxSE traps in `references/venues.md`.
   - An issuer can run several programmes (RBC, CBA, Barclays, Crédit Agricole): date alone can't choose between them.
5. **Check 1, the final terms name their base.** Their opening paragraph says which base and supplements they belong to. `python3 scripts/pdf_text.py FT.pdf "Base Prospectus dated" "supplement" "<ISIN>"` settles the version and confirms the ISIN.
6. **Check 2, the programme fits the bond** (no final terms): `scripts/pdf_text.py` on the candidate base with `"minimum denomination" "Switzerland" "admitted to trading"` (and the listing venue). A EUR 100,000-minimum programme can't have issued a CHF 5,000 bond. If it fails, report `Standalone (not under programme)` and look for its own prospectus.
7. Only the current version on the issuer page? Look for older ones in order: issuer archive / older paths on the same site; the regulator's prospectus database (FSMA, CSSF via luxse.com, CBI via Euronext Dublin, AMF, AFM, FCA NSM); the listing venue for exempt programmes (LuxSE Euro MTF, Euronext Dublin GEM); the Wayback Machine.
8. Clear file-naming pattern and a version missing? Test the built URL with a HEAD request; a hit is `Pattern URL (unverified)`.

### 5. Then, cheaply, the issue-level documents
Take final terms / pricing supplements / FWPs / 424Bs from pages already read. Match by ISIN in the link or file name, else maturity + amount + currency. They must be dated within 30 days of the issue date (`validate_csv.py` fails others); this limit does not apply to base prospectuses or supplements. At most **one** extra search per issuer, only after its bases are settled.

### 6. Budget and stop rules
- Per **issuer + programme**: 1 search for the document page, up to 4 more for base versions, then at most 1 for issue-level docs. Prefer page reads over searches.
- Stop for an ISIN once its base in force at issue and its supplements are found **and confirmed by check 1 or 2**, or the issuer type says none exists. Leave `By date only (unconfirmed)` only when neither check is possible (no final terms public and the base PDF can't be opened), and say why.
- Only a later or earlier version found? Report it as `Later base (not in force at issue)` / `Earlier base` and say which version is missing.
- Never repeat an identical query (CUSIP vs ISIN, issuer vs guarantor count as new).
- Venue fallbacks: `references/venues.md`. MTF / Growth listings: issuer + venue only, no regulator.
- PDF behind a disclaimer or paywall → give the landing page, mark `Gated`.
- **Checks 1–2 are required, not optional**: run one for every issuer + programme year that has a base (one final terms usually confirms all its bonds). Open PDFs only for these checks or when the user asks for certainty, and read only the lines around the search terms.

### 7. Status labels
Base `Status`, strongest first: `Named in final terms` → `By date, programme fits` → `By date only (unconfirmed)` → `By date, version list incomplete` → `Standalone (not under programme)` → `Later base (not in force at issue)` / `Earlier base` → `Pattern URL (unverified)` → `Gated` → `Link failed (not retrieved)`. `programme fits` needs the base's terms actually compared with the bond (`validate_csv.py` downgrades it otherwise). Never present `By date only` as confirmed; say how many bases are unconfirmed.

Issue-level `Match`: `Exact (ISIN in doc)` → `ISIN in filename/link` → `Issuer list confirms ISIN` → `Matched by maturity` → `Pattern URL (unverified)`. Flag paired 144A/Reg S or temporary ISINs. If the user gave banks and they differ from the managers in the doc, append `Banks mismatch`.

## Company-name mode
Find the issuing entities (finance subsidiaries, guarantors) and list **every base version of each programme with its supplements**, newest first, plus the 5 most recent issue-level documents if on the same pages.

## Optional: thorough / dual mode
Only if the user says "thorough" or "dual": after your pass, launch one subagent (cheaper model) with this skill and the ISINs whose base is still missing or not in force at issue, starting from the regulator's database, and merge what it finds.

## Output

No preamble. Two tables, base documents first.

**Always also save a CSV** (a new file per run, `bond-documents-YYYY-MM-DD-HHMM.csv` with the current date and time, in the working directory unless the user names a file; never overwrite an earlier run's CSV): one row per document, columns `DEAL_PK,ISIN,Date,Document Type,Link,Status`, dates YYYY-MM-DD. DEAL_PK is the deal ID from the user's input (batch runs: write `deal_pk.tsv`, ISIN<TAB>DEAL_PK, in the work folder); leave it blank when the input has none. Status: base and supplement rows carry the base status (step 7), issue-level rows their Match label, bonds with no base get a `No base document found` row with the reason as Status and an empty link. Batch runs: `python3 scripts/build_xlsx.py <workdir> bond-documents-$(date +%Y-%m-%d-%H%M).csv`. Small runs: write it directly with Python's `csv` module. **Then validate it** (required, every run): `python3 scripts/validate_csv.py <csv> <workdir>` downloads every link and checks that it opens, the issuer and date are in the document, bases and supplements fall in the issue-date window, and issue-level documents carry the ISIN and name the base. It corrects labels the documents don't support and writes `<csv>-validated.csv` with `Check` and `Detail` columns; hand the user that file, quote its summary as the run's accuracy, and fix or explain every FAIL. Small runs without a work folder: save `firds.json` / `figi.json` there first, or pass an empty folder (no window or currency checks). **Then record it** (required, every run): `python3 scripts/registry_add.py <csv>-validated.csv <workdir>` adds the run to the user's local registry, so the next run finds these bonds as `KNOWN`. Give the file path in the closing lines. For Excel, use the spreadsheet format in `references/batch-runs.md`.

**Base documents**

| ISIN(s) | Bond | Issue date | Base document | Programme | Base date | Supplements (≤ issue date) | Status | Source | URL |

- One row per base version, listing every ISIN it covers. Supplements in the same row as `No. 1 (YYYY-MM-DD), No. 2 (…)` with links, or `None published`.
- No base found: one row, `No base document found` + one reason: No prospectus (sovereign) · Exempt, not published · Private placement · 144A-only · Unlisted · Recently priced – not yet published · Blocked (site refused access) · Unknown.

**Issue-level documents** (omit if none)

| ISIN | Document type | Title | Date | Source | Match | URL |

- Dates YYYY-MM-DD; newest first within each issuer. No news, press releases or aggregator pages as document sources.
- Finish with at most 3 short lines: which base versions are still missing and where a person could get them (dealer, listing agent, regulator request), and any new issuer page or file-naming pattern, worded for the known-issuers table in `references/issuer-playbook.md`.
