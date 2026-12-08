# Bond Document Finder

A Claude skill that finds the **base documents** behind a bond (the base prospectus, offering circular or information memorandum in force on the bond's issue date, plus its supplements) and, secondarily, its final terms or pricing supplement. Give it one ISIN, a pasted list of ISINs, a CUSIP, a company name or a deal row.

## Why it works the way it does

Searching the web for an ISIN rarely finds offering documents: base prospectuses don't contain the ISIN of each drawdown, exchange pages are rendered with JavaScript, and many issuers post PDFs that search engines barely index. The skill therefore:

1. **Validates** every identifier (check digits) in one command.
2. **Identifies** the issuer and issue date from the exchange's own data (Euronext, SIX) in a single parallel batch, before any search.
3. **Groups** bonds by issuer and programme, so one issuer page answers every bond from that issuer.
4. **Finds the base document in force at the issue date**: the latest version dated on or before it, plus its supplements, then **confirms it**, either from the final terms' own reference to their base or by checking the programme's denomination and selling restrictions fit the bond.
5. Collects final terms only cheaply, from pages it already read.

It reports how sure each match is (named in the final terms, in force by date, matched by maturity, pattern URL, gated) instead of presenting guesses as confirmed.

## How a run works

Editable source: [bond-document-finder-workflow.drawio](bond-document-finder-workflow.drawio) (open in draw.io or app.diagrams.net).

```mermaid
flowchart TD
    in(("Input: ISINs, CUSIPs,<br/>a company name or bond rows"))
    s1["1. Validate identifiers<br/>validate_ids.py"]
    bad["Invalid ISIN / CUSIP:<br/>listed in the output, not searched"]
    s1b["1b. Check the registry<br/>registry_lookup.py (one line per ISIN)"]
    reg[("Registry<br/>shared: skill/registry/<br/>local: ~/.bond-finder/registry/<br/>read by scripts only")]
    d1{"Registry result?"}
    known["KNOWN, confirmed<br/>answer taken from the registry,<br/>steps 2 to 5 skipped"]
    s2["2. Identify issuer and issue date<br/>FIRDS · Euronext · SIX · EDGAR · OpenFIGI<br/>LuxSE batch (user's OK first)"]
    s3["3. Group by issuer + programme<br/>mark bonds not public by design<br/>(144A, Chinese LGFV, private placement)"]
    nopub["No base document found<br/>reason recorded, no searching"]
    s4["4. Find the base in force at the issue date<br/>issuer page and archive → regulator database<br/>→ listing venue → Wayback Machine<br/>latest version ≤ issue date + its supplements"]
    gate["Disclaimer gate<br/>ask the user, never bypass"]
    d2{"Confirmed?<br/>check 1: final terms name the base<br/>check 2: programme fits the bond"}
    s5["5. Issue-level documents<br/>final terms · pricing supplement · 424B<br/>(dated within 30 days of issue)"]
    o1["Output: base and issue-level tables<br/>+ CSV (Excel when asked) · build_xlsx.py"]
    o2["validate_csv.py<br/>opens every link, checks issuer, dates, ISIN;<br/>corrects labels → -validated.csv"]
    o3["registry_add.py<br/>records the run (local copy;<br/>--shared adds confirmed bonds only)"]

    in --> s1
    s1 -->|invalid| bad
    s1 -->|valid| s1b
    reg -.->|"reads (costs no tokens)"| s1b
    s1b --> d1
    d1 -->|KNOWN| known
    d1 -->|"NEW, or ISSUER<br/>(versions on file become candidates)"| s2
    s2 --> s3
    s3 -->|not public| nopub
    s3 --> s4
    s4 -.-> gate
    s4 --> d2
    d2 -->|"no: try other versions or final terms<br/>(out of budget → By date only)"| s4
    d2 -->|"yes (or nothing left to try)"| s5
    s5 --> o1
    known --> o1
    nopub --> o1
    o1 --> o2
    o2 --> o3
    o3 -.->|"writes: next run finds these bonds as KNOWN"| reg

    classDef step fill:#dae8fc,stroke:#6c8ebf,color:#000
    classDef decision fill:#fff2cc,stroke:#d6b656,color:#000
    classDef registry fill:#d5e8d4,stroke:#82b366,color:#000
    classDef ask fill:#ffe6cc,stroke:#d79b00,color:#000
    classDef stop fill:#f8cecc,stroke:#b85450,color:#000
    classDef out fill:#e1d5e7,stroke:#9673a6,color:#000
    class s1,s1b,s2,s3,s4,s5 step
    class d1,d2 decision
    class reg,known registry
    class gate ask
    class bad,nopub stop
    class o1,o2,o3 out
```

## Contents

```
bond-document-finder/
├── SKILL.md                      # the instructions Claude follows
├── scripts/
│   ├── validate_ids.py           # ISIN / CUSIP check-digit validation (batch)
│   ├── euronext_lookup.py        # issuer, coupon, maturity, market for Euronext ISINs
│   ├── six_lookup.py             # issuer, coupon, maturity, issue date for SIX ISINs
│   ├── pdf_text.py               # text from a PDF around keywords (confirms base and ISIN)
│   ├── firds_lookup.py           # EU-venue bonds via ESMA FIRDS: issuer, venues, trading start (~issue date)
│   ├── openfigi_lookup.py        # issuer for any ISIN via OpenFIGI + not-public pre-screen
│   ├── luxse_batch.py            # LuxSE document histories in one batch (ask the user first)
│   ├── base_picker.py            # picks the base in force for every bond in a run's work folder
│   ├── build_xlsx.py             # the run spreadsheet (documents, missed bonds, by ISIN)
│   ├── validate_csv.py           # re-checks a run's CSV against the documents it links to
│   ├── registry_lookup.py        # what earlier runs found for these ISINs (one line each)
│   └── registry_add.py           # records a finished run in the registry
├── registry/                     # confirmed results from past runs, one JSON file per issuer
└── references/
    ├── issuer-playbook.md        # issuer types, where base documents live, known issuer pages
    ├── venues.md                 # exchanges → where documents live → regulator fallback
    ├── workdir-format.md         # files in a run's work folder (manual research, checks)
    └── accuracy-scorecard.md     # how each run is scored in the accuracy log
bond-document-finder.skill        # the packaged skill (a zip of the folder above)
CHANGELOG.md                      # how the skill changed run by run, and why
tests/answer_key.json, score.py   # 67 confirmed answers; scores a run's picks against them
tests/test_firds.py               # offline check of the FIRDS parser
```

## Install

**Claude Code** (stays up to date with `git pull`):

```bash
git clone https://github.com/yahweh9/bond-document-finder-skill.git ~/bond-document-finder-skill
```

```bash
mkdir -p ~/.claude/skills && ln -s ~/bond-document-finder-skill/bond-document-finder ~/.claude/skills/bond-document-finder
```

If you already have a `~/.claude/skills/bond-document-finder` folder, remove or rename it first. Update with `git -C ~/bond-document-finder-skill pull`.

**Claude app:** download `bond-document-finder.skill` from this repo and open it (or upload it under Skills).

## Usage

The skill runs only when you invoke it (`disable-model-invocation: true`): type `/bond-document-finder` followed by the identifiers or a file. Pasting ISINs without the command does not start it.

> /bond-document-finder Find the base prospectus for BE0002922038

> /bond-document-finder These are listed on SIX: CH1512676896 CH1512676821 USH42097FP77

The scripts also work on their own (Python 3, standard library only):

```bash
python3 bond-document-finder/scripts/validate_ids.py BE0002922038 037833100
python3 bond-document-finder/scripts/euronext_lookup.py BE0002922038 BE0390370428
python3 bond-document-finder/scripts/six_lookup.py CH1512676896 USH42097FP77
```

If Python can't verify SSL certificates (common with python.org installs on macOS), the lookup scripts fall back to `curl`; they never disable certificate checks.

## Disclaimers and gated pages

Some issuers (UBS, KBC and others) put their documents behind a legal disclaimer, usually asking the reader to confirm they aren't in the US or are a professional investor. Accepting is the user's own representation, so the skill never gets around a gate by guessing URLs or scripting. It asks once per site whether the user will accept it themselves or wants Claude to click *I agree* for that site, and leaves gated issuers to the end of a run.

## Limitations

- `six_lookup.py` uses SIX's undocumented public data endpoint; field names may change.
- Many offering documents are simply not public (Reg S/144A offering memoranda, some sub-sovereign pricing supplements, sovereign bonds). The skill says so and suggests who holds them (dealers, listing agents, paying agents).
- The issuer playbook reflects what was found in test runs on Belgian and Swiss listings in November 2026; extend it as you go.
