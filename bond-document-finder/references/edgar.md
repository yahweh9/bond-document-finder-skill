# EDGAR recipe (US ISIN/CUSIP, or XS notes of an SEC registrant)

Keep it narrow: in Run 6 three bases were confirmed this way, but an unfiltered filing list cost more than the rest of the EDGAR work.

1. One full-text search on the CUSIP (ISIN chars 3–11), or on the ISIN for XS notes: `efts.sec.gov/LATEST/search-index?q="<CUSIP>"` with a date range. It returns only this bond's 424B2/FWP.
2. Read only the opening lines of the newest 424B2 (or FWP if no 424B2 yet). They name the base ("prospectus dated April 26, 2024", the registration number) and the settlement date: that is check 1 and the issue date in one read.
3. Find the named base with one search: same issuer, forms `F-3ASR,S-3ASR,F-3/A,POSASR,424B2,424B3`, a window of a few days around the named date. Never print an issuer's whole filing list; if you must use `data.sec.gov/submissions`, filter to the named date before printing.
4. Taps: the tap's FWP may name a newer shelf than the original issue (SEK, Dec 2026). Report both bases.

When to skip EDGAR: 144A unless the issuer is an SEC registrant (8-K) or there are registration rights (S-4/F-4); Reg S only.
