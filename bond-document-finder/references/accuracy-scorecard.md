# Accuracy scorecard (fill in after every run)

Append to the user's accuracy log (`bond-search-accuracy.md`): one row in the **Overview** table and one run section, newest last.

## Overview row

| Run | Date | Input | Skill version | ISINs | Issuer identified | Base found | of which confirmed | Issue-level doc found | Not public (by design) | Nothing found | ISIN verified in PDF | Errors found on checking |

## Run section

```markdown
## Run N: <market or source>, <n> ISINs

### Accuracy scorecard

| Measure | Result | Rate |
|---|---|---|
| Issuer identified | x / n | % |
| Base document found | x / n (k not public by design count as not found) | % |
| Base confirmed (check 1 or 2) | x / found (which issuers) | % |
| Issue-level document found | x / n | % |
| ISIN verified inside a PDF | x | — |
| Errors found when checked | x of y checked (which) / Not checked | % of checked |

**Accuracy verdict:** one sentence.

**Date:** YYYY-MM-DD
**Skill version:** vN (+ any methods used outside the skill)
**Input:** where the ISINs came from

### Results by issuer
| Issuer | ISINs | Base in force at issue | Status | Issue-level doc | Source |

### Method notes and errors
- What worked, what was blocked (gates, permissions), wrong answers found and corrected.
```

## Rules
- **Rates use the run's full ISIN count** as denominator, with bonds whose documents are not public by design counted as not found (never report a rate that excludes them), except "Base confirmed" (denominator = bases found) and "Errors found" (denominator = answers checked).
- **Count honestly:** a base picked by date alone is *found*, not *confirmed*; a gated or skipped bond is *not found* for this run.
- **When a later check changes an earlier run** (a correction, a newly confirmed base), update that run's scorecard and overview row in place and add a dated line under its method notes saying what changed.
