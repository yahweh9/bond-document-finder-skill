# Changelog: how the skill changed across runs

This is the story of the Bond Document Finder skill, run by run: what each run did, what went wrong or was learned, and what changed afterwards. The numbers are in [bond-search-accuracy.md](bond-search-accuracy.md), which has the full scorecard, per-bond results and method notes for every run.

All rates below use each run's full ISIN count. Bonds whose documents are not public by design (sovereigns, 144A/Reg S offering memoranda, private placements) count as not found.

## At a glance

| Run | Date | Input | Skill version | ISINs | Base found | Confirmed | Issue-level doc | Errors found when checked |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-11-30 | Euronext Brussels | v1, then manual | 18 | 7 (39%) | 0 | 5 (28%) | not checked |
| 2 | 2026-11-30 | SIX Swiss Exchange | v2 | 14 | 3 (21%) | 2 | 7 (50%) | 2 of 2 checked |
| 3 | 2026-12-01 | Mixed XS | v2 + LuxSE + OpenFIGI | 65 | 46 (71%) | 1 | 43 (66%) | not checked |
| 4 | 2026-12-01 | Mixed XS | v3 | 190 | 152 (80%) | 65 | 48 (25%) | 3 of 14 issuers checked |
| 6 | 2026-12-04 | Mixed new issues (XS, US, SE, NO, DE, CH, JP) | v4.1 | 22 | 11 (50%) | 4 | 5 (23%) | 2 found by FIRDS cross-check |

"Confirmed" means the base was checked against the bond: the final terms name it (check 1), or the programme's terms fit the bond (check 2). Everything else was picked by date and is a candidate.

---

## v1: the original skill (before Run 1)

**How it worked:** two web-search agents ran in parallel from the ISIN, each with a 10-query budget, then their results were merged. The goal was any document mentioning the ISIN: final terms first, base prospectus as an extra.

## Run 1: Euronext Brussels, 18 ISINs (2026-11-30)

**What happened:** v1 was tried on the first ISIN (a Walloon Region bond). One searcher found nothing, and the other failed on a network error. The issuer's documents were on its own website, so "nothing found" was wrong. The rest of the batch was done by hand: Euronext's pages identified every issuer, and the documents came from issuers' own pages.

**What was learned:**
- Searching the web for an ISIN rarely finds offering documents. A base prospectus doesn't list the ISINs of later drawdowns, and exchange pages are built with JavaScript.
- The exchange is good for identifying the bond (issuer, coupon, maturity), not for documents. Euronext hosts no prospectuses.
- An issuer's own document page has the highest yield per action, and one page answers every bond of that issuer.
- Versions matter. The Walloon Region's current offering circular is from 2024, but a 2023 bond was issued under the 2022 version, which isn't public. "A base prospectus" is not the same as "the base prospectus in force at issue".
- Search-engine summaries were wrong or stale twice, and aggregators such as Cbonds disagree with each other. They are fine for identifying a bond, never as a source.

**Result:** 7 of 18 bases (39%), none confirmed. 3 Belgian OLOs have no prospectus by design.

## v2: base document first, issuer first (2026-11-30)

The skill was rewritten around what Run 1 showed:
- **The base document is the main deliverable,** in the version in force on the issue date plus its supplements. Final terms are secondary.
- **Identify before searching:** validate check digits with a script, then get issuer and issue date from exchange data (`euronext_lookup.py`, then `six_lookup.py`).
- **Group bonds by issuer and programme,** so one issuer page covers many bonds.
- **Issuer pages before web search.** Web search is for finding where an issuer keeps its documents.
- **Disclaimer rule:** never get around a legal gate. Ask the user, and batch gated issuers to the end.
- Added an issuer playbook (where each issuer type keeps its documents) and a venue reference.

## Run 2: SIX Swiss Exchange, 14 ISINs (2026-11-30)

**What happened:** SIX's data endpoint identified all 14 bonds, with issue dates, in about 2 seconds. Half the list was UBS, which doesn't publish offering memoranda, so coverage was low by nature. UBS gated every page separately and needed four disclaimer acceptances.

**What went wrong (found on 2026-12-01 when you asked how the bases were known to be right):** both bases picked by date alone were wrong.
- **Vonovia:** the programme picked had a EUR 100,000 minimum denomination and excluded Swiss trading venues, so it couldn't have issued a CHF 5,000 bond listed on SIX. The bond was a standalone Swiss issue.
- **Crédit Agricole:** it runs two programmes approved by the AMF weeks apart, and the date pick chose the wrong one. Its final terms named the right base on their first page.

**Result:** 3 of 14 bases (21%), 2 confirmed after the follow-up check. 2 of 2 date-only picks were wrong.

## Run 3: mixed XS ISINs, 65 bonds (2026-12-01)

**What happened:** two new methods handled XS bonds, which have no home exchange:
- **OpenFIGI's mapping API** identified 18 of the 20 bonds missing from FIRDS.
- **LuxSE's site data service,** queried in one batch with your permission, returned the full base/supplement/final-terms history for 30 bonds at once.

A follow-up pass covered the bonds the first pass skipped. NIB's disclaimer was accepted at your request.

**What was learned:**
- LuxSE holds documents for bonds that other data doesn't show as LuxSE-listed (JBIC, JICA).
- LuxSE often links only the next year's base to a bond. The version in force has to be taken from a sibling bond on the same programme.
- Chinese local-government bonds (LGFVs) are the weakest category: nothing public beyond HKEX notices.

**Result:** 46 of 65 bases (71%), but only 1 confirmed. Coverage was high, but almost everything was picked by date. HSBC was later corrected from found to missed (only a supplement had been retrieved).

## v3: confirm, don't trust dates (2026-12-01)

Driven by Run 2's two wrong answers and Run 3's lack of confirmation:
- **Check 1:** read the final terms' "read in conjunction with the Base Prospectus dated…" line. It settles the base version and its supplements. New script: `pdf_text.py` (PDF text extraction, standard library only).
- **Check 2:** when there are no final terms, compare the programme's minimum denomination and selling restrictions with the bond.
- **Status levels:** every base is labelled named in final terms / programme fits / by date only / and so on. A date-only pick is never presented as confirmed.
- **XS identification:** OpenFIGI and LuxSE became part of the workflow, and LuxSE batching needs the user's OK.
- **Separate consent** for "where are you" gates and for accepting terms such as liability waivers.
- **Accuracy log step:** every run adds a standard scorecard, and earlier runs are corrected in place when a later check changes them.
- **Spreadsheet output** ends with a MISSED BONDS list giving a reason for each.

## Run 4: mixed XS ISINs, 190 bonds (2026-12-01)

**What happened:** the largest run, mostly 2024 issues and 113 not in FIRDS. OpenFIGI and LuxSE identified 184 issuers, but only about 37 bonds had documents on LuxSE, so most issuers needed their own pages. New this run:
- **Issue dates estimated from the ISIN number** when no final terms are public. XS ISINs are handed out in time order, and 41 known dates formed a steady Feb–Dec 2024 curve. 41 bases rely on such an estimate and are flagged in the spreadsheet.
- **Check 1 at issuer level:** one final terms per issuer (14 opened) confirmed 65 bases at once, either directly or through a sibling bond.
- **Missing versions found by file-name pattern** (HSBC's 2023 base, Mercedes-Benz's 2024 base) and on the Wayback Machine (NIB's 2022 information memorandum).
- **Gates:** NIB, and OeKB in a follow-up, both accepted at your request.

**What went wrong (caught by check 1):**
- **IBRD and ADB:** LuxSE files these issuers' yearly information statements under the "base prospectus" type, so the date rule picked the wrong file. The final terms name the Prospectus of 24 Sep 2021 (IBRD) and 9 Dec 2020 (ADB).
- **RBC:** a CNH note was issued under RBC's Structured Securities programme, not the Notes programme that date alone would pick.
- **EBRD and IFC:** the right document, but LuxSE's upload date isn't the document's date.
- **`pdf_text.py` crashed** on some PDFs (HSBC, HKEX). Fixed.
- These findings cast doubt on Run 3's ADB picks. A dated note was added to Run 3 in the log, but its counts are unchanged until its own final terms are read.

**Result:** 152 of 190 bases (80%), 65 confirmed (64 at first; Mercedes-Benz was added when the run was rebuilt with v4). 3 of the 14 issuers checked had a wrong date-only pick. 38 missed: 21 not public by design, 6 with no identifiable issuer, 11 not found.

## v3.1 (2026-12-01)

- `pdf_text.py`: octal escapes limited to digits 0–7, which fixes the crash.
- Accuracy scorecard: rates always use the full ISIN count. The secondary rate that excluded not-public bonds was removed from every run, and the template says never to report it.

## v4: Run 4's working code becomes part of the skill (2026-12-01)

Most of Run 4's time went on writing code the next run would need again. That code is now in the skill's `scripts/`:
- **`openfigi_lookup.py`:** identifies issuers via OpenFIGI. It also **pre-screens likely not-public bonds** before any search: 144A/Reg S tranches with a coupon of 4% or more, and Chinese local-government (LGFV) names. On Run 4 it caught 12 of 12 high-yield and 5 of 5 LGFV bonds; its only other flags were Lorca's two tranches, which really are high-yield.
- **`luxse_batch.py`:** pulls LuxSE document histories in one batch (after the user's OK). Its docstring lists the document type codes and the LuxSE traps.
- **`base_picker.py`:** picks the version in force for every bond from a run's work folder: version lists, fixed bases, LuxSE documents pooled across sibling bonds, and check-1 results in `checks.json`. It estimates missing issue dates by interpolating along the ISIN sequence, flags estimates within 30 days of a version change, warns on supranational LuxSE picks, and records pre-screened bonds as missed. It reproduces Run 4's results exactly from `runs/run4/data/`.
- **`build_xlsx.py`:** builds the spreadsheet (Documents with MISSED BONDS, By ISIN, Read me).

Rules and playbook:
- `SKILL.md` gains the LuxSE traps, a warning that one issuer can run several programmes (RBC, CBA, Barclays, Crédit Agricole), a "mark the not-public bonds first" step, and a batch-run section. `references/workdir-format.md` documents the work-folder files.
- The issuer playbook gains about 20 issuers from Run 4: HSBC, Barclays GEM, RBC, Westpac, CBA, OeKB, HKMC, Toyota, Mercedes-Benz, KDB, Mitsubishi HC, Deutsche Bank X-markets, American Honda, JBIC, Akademiska Hus, Kuntarahoitus, Fingrid, FAB, Lorca. It also corrects NIB, IBRD, ADB, EBRD and IFC.

Testing:
- **Answer key** (`tests/answer_key.json`): 67 bonds whose base was confirmed by reading documents (65 from Run 4, 2 from Run 2).
- **Scorer** (`tests/score.py`): scores a run's picks against the key. On Run 4's data, the date rule alone gets 51% right, 12% right document with the wrong date, and 37% wrong document (all IBRD and ADB). With check-1 results it gets 100%, which is the regression test after any script change.
- `runs/run4/data/` keeps Run 4's inputs, so the run can be rebuilt and scored at any time. The one-off `runs/run4_engine.py` and `runs/build_xlsx_run4.py` are replaced by the skill scripts.

## v4.1: manual start only (2026-12-02)

- `disable-model-invocation: true` in `SKILL.md`: the skill runs only when you type `/bond-document-finder`, and its description no longer sits in every conversation's context. Pasting ISINs without the command no longer starts it. Applies to Claude Code; the Claude app may still start its installed copy on its own.

## Run 6: mixed new issues, 22 ISINs (2026-12-04)

**What happened:** a pasted list of bonds priced in the last weeks of Nov–Dec 2026 across eight markets, including six BPCE Samurai tranches. OpenFIGI identified all 22. US shelf issuers resolved fully on EDGAR, and Becton Dickinson's euro notes were found there too. Most other bonds had priced days earlier, so their final terms weren't published yet and their bases stand by date only. Claude in Chrome wasn't connected, so the built-in browser handled the JavaScript pages and the disclaimer gates (BMW, pbb), with the user's OK.

**What was learned:**
- **EDGAR is the cheapest confirmation**, but only when it is kept narrow. One CUSIP search found each pricing supplement, and its first lines named the base. An unfiltered list of an issuer's filings cost more tokens than everything else on EDGAR.
- **Taps can sit on a newer shelf:** SEK's December tap names its November 2026 prospectus, while the original June issue was under the 2023 one.
- **Danske Mortgage Bank has its own programme page,** separate from Danske Bank's group covered bond programme.
- **Some issuers refuse scripted downloads** (BMW: connection refused; Skandia: 403), so their PDFs can't be read with `pdf_text.py`.
- **Japanese EDINET filings** use fonts that `pdf_text.py` cannot read, so the BPCE Samurai shelf registration was identified but not retrieved.
- Recently priced bonds (Julius Baer AT1, Iberdrola hybrid, Landshypotek 2031) have no final terms yet; searching for them is wasted effort.

**Result:** 11 of 22 bases (50%), 4 confirmed (Becton Dickinson, Deutsche Bank, SEK, Landshypotek), 1 not public by design (Kazakhstan 144A/Reg S). Spreadsheet: `bond-documents-run6.xlsx`.

## v4.2: narrow EDGAR recipe (2026-12-04)

- **EDGAR in four steps** (step 2 of `SKILL.md`): one full-text search on the CUSIP (or the ISIN for SEC registrants' XS notes); read only the opening lines of the newest 424B2 or FWP, which name the base and the settlement date; one targeted search for that base within a few days of its date; never print an issuer's whole filing list. Taps may name a newer shelf: report both bases.
- `argument-hint` added to `SKILL.md`.
- **Run work folders are no longer on GitHub:** `runs/` is in `.gitignore` and stays on the user's computer only. `tests/score.py` still expects `runs/run4/data/` locally. Older commits still contain those files.

## v4.3: FIRDS first for European bonds (2026-12-04)

- **`firds_lookup.py`:** one batched query to ESMA's FIRDS register returns, for every bond on an EU venue, the issuer (LEI legal name from GLEIF), currency, amount, maturity, coupon, seniority, venues (listing venue marked) and trading start date. It runs before OpenFIGI; only its misses go to OpenFIGI. Standard library only, with the same curl fallback as the OpenFIGI script.
- **`base_picker.py` reads `firds.json`:** the FIRDS date is treated as an upper bound on the issue date (a bond trades on or after pricing). It caps the ISIN-sequence estimate but never feeds the interpolation, because old bonds can be admitted to a venue long after issue (one Run 4 bond showed 2026). On Run 4's data it sharpens 11 dates and the answer-key regression stays at 100%.
- **Run 6 corrected by it:** the Skandia base (estimate said May 2023, FIRDS listing says Jan 2025, so the 28 Nov 2024 base) and SEK's original issue (Nov 2025, not June 2026). It also caught two currencies the run had wrong (Julius Baer AT1 is USD, BMW 5.875% is GBP).
- `tests/test_firds.py`: offline check of the FIRDS parser.

---

## What still needs work

- **Date-only picks are still wrong about one issuer in four when checked** (5 of 16 across Runs 2 and 4). 78 of Run 4's 152 bases are still date-only. Making check 1 a required step per issuer and programme period (not yet done) would address this.
- **`bond-document-finder.skill` is still the v4.1 package:** rebuild it to include v4.2–v4.3.
- **The Claude app still has v1 installed.** Reinstall `bond-document-finder.skill` there. Claude Code has v4 in `~/.claude/skills/`.
- **A fresh re-run against the answer key:** the scorer so far measures the scripts on saved data. Re-running the skill on a sample of Run 4's ISINs from scratch would measure the whole workflow.

## v4.4: every CSV is validated (2026-12-07)

- **`validate_csv.py`:** re-checks a finished CSV against the documents it links to: link opens (and a `.pdf` is a PDF), issuer and date are in the document, bases dated on or before the issue date (unless an issue document names them, as for a tap) and supplements inside the base-to-issue window, issue-level documents carry the ISIN (or CUSIP) and name the base. Labels the documents don't support are changed (unsupported `Named in final terms` / `programme fits` → `By date only`; a base an issue document names → `Named in final terms`; dead links → `Link failed (not retrieved)`). Writes `<csv>-validated.csv` and prints the run's accuracy summary. Garbled PDF text (custom fonts) counts as unreadable, not as a mismatch. `tests/test_validate_csv.py`: offline checks.
- **Run 7 corrected by it:** the two ADBC circulars carried their LuxSE upload date (2 Dec) instead of their own date (24 Nov 2026); the Uruguay pricing supplement was upgraded to ISIN-in-document; Specialfastigheter's base fell to date-only (its PDF can't be read); QIIB's dead link is now labelled.
- **LuxSE batch:** the skill asks for it at the start of every batch run instead of leaving it unasked.
