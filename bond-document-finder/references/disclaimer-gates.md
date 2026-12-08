# Disclaimer gates on issuer pages

Common at banks (UBS, KBC). These are legal gates, usually asking the reader to confirm they are not in the US or are a professional investor. Accepting is the user's representation, so it's the user's call.

- Never skip a gate by guessing the content URL, adding query parameters, or scripting around it.
- The first time a gate appears, ask the user once: *accept it yourself in the browser, or let me click "I agree" on this site for this session?* With their explicit yes for that site, click it each time it appears (issuers often gate every sub-page separately; UBS needed four).
- Ask for each kind of gate separately: a "where are you" statement (country selection, "not a US person") is different from accepting terms such as a liability waiver, and a yes to one does not cover the other (Crédit Agricole asks for both).
- If the user tells you their country, use it as given; never pick one for them.
- Batch the gated issuers to the end of the run, so the user is asked once rather than mid-way, and finish every ungated issuer first.
- A PDF link that is already public (found in search results or on an ungated page) is fine to use directly.
