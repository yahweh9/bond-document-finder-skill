# Venues → where documents live

Match venue names case-insensitively; ignore "(Regulated Market)", "Regulated", "Listing"; fix mojibake (BÃ¸rs = Børs).
Format: venue → first place to look → fallback (regulator applies to regulated markets only; MTFs are exchange/issuer only).

## UK / Ireland
- LSE | Main Market | Sustainable Bond Market → londonstockexchange.com RNS → FCA NSM
- ISM → LSE RNS only
- Euronext Dublin | Irish SE | GEM | Global Exchange Market → Euronext Dublin → CBI (regulated only)
- TISE → tisegroup.com

## Luxembourg
- LuxSE | Euro MTF | LGX → luxse.com. Security pages are `luxse.com/security/{ISIN}/{id}?tab=DOCUMENTS` (the bare `/security/{ISIN}` 404s; find the id via site search). The Documents tab lists base, supplements and pricing supplement with dates. A batch query of the site's data service covers many ISINs at once but needs the user's OK first (automated use of the site).

**LuxSE traps** (Run 4): for supranationals (IBRD, ADB, IDA, IFC, AfDB, EBRD) LuxSE files yearly information statements under the base-prospectus type, so the date rule picks the wrong file; the final terms name the real prospectus (IBRD 24 Sep 2021; ADB 9 Dec 2020). A LuxSE upload date is not the document date (EBRD re-files its 3 July 2012 OC every April; IFC re-filed its 3 Oct 2023 prospectus a year later). A standalone prospectus uploaded more than a year after the issue is a later document. Split bases (Deutsche Bank X-markets) come as securities note + registration document.

## Euronext (identify first with `scripts/euronext_lookup.py`)
- Brussels / Growth Brussels (XBRU / ALXB) → issuer IR → FSMA prospectus database (fsma.be)
- Paris (XPAR) → AMF · Amsterdam (XAMS) → AFM · Lisbon (XLIS) → CMVM · Access Milan
- Oslo | Oslo Børs | Nordic ABM → stamdata.no → live.euronext.com → Finanstilsynet (regulated)
- Euronext pages carry quotes, characteristics and notices only, not prospectuses; notices open via the paid connect2.euronext.com cart. Use Euronext to identify, never as the document source.
- "Euronext" with no city → city by currency/region, else Paris → Amsterdam → Brussels → Lisbon

## Germany / Austria
- Frankfurt | Open Market → boerse-frankfurt.de · Berlin, Düsseldorf, Hamburg, Hannover, Munich, Stuttgart → own boerse site
- Vienna → wienerborse.at → FMA
- German venues rarely host documents: go to issuer IR, then the approving regulator (often CSSF or CBI).

## Southern / Eastern Europe
- Borsa Italiana / MOT → CONSOB · AIAF | Bilbao → bolsasymercados.es → CNMV · Athens → athexgroup.gr → HCMC
- Bratislava bsse.sk · Ljubljana ljse.si · Warsaw / Catalyst gpw.pl → KNF

## Nordic / Baltic (Nasdaq Nordic/Baltic site)
- Stockholm | OMX Stockholm | Sustainable Bond List → FI · Copenhagen → Danish FSA · Helsinki → FIN-FSA · Tallinn → Estonian FSA
- "Nasdaq" with no city → SEK Stockholm, DKK Copenhagen, EUR Helsinki, USD EDGAR

## Switzerland / Middle East
- SIX → identify with `scripts/six_lookup.py` (issuer, dates, product line). SIX hosts no prospectuses: go to issuer IR. Foreign issuers in CHF (product line FB) post a **Swiss listing prospectus** on their IR site, alongside their home programme base. Prospectus office: SIX Exchange Regulation (ser-ag.com) keeps no public list.
- ADX adx.ae · Nasdaq Dubai · TASE maya.tase.co.il

## Asia-Pacific
- HKEX | HKSE | SEHK → hkexnews.hk · SGX → sgx.com (OCs often not public)
- Bursa → bursamalaysia.com → bixmalaysia.com · LFX → issuer IR
- CIBM → chinamoney.com.cn → chinabond.com.cn · MOX | Chongwa → issuer IR
- TPEx tpex.org.tw · Tokyo Pro-Bond jpx.co.jp · ASX asx.com.au · NZX
- India INX indiainx.com · NSE IFSC nseix.com

## Central Asia
- AIX aix.kz · KASE kase.kz

## United States
- NYSE | Nasdaq Global Select → EDGAR by CUSIP (CUSIP = ISIN chars 3–11; look for 424B2/424B5/FWP + base shelf)

## Not venues
- BGC, BrokerTec, MTS BondVision → general route
- Not Listed → issuer IR → EDGAR only under the Legal/EDGAR rules → else `Unlisted`
- "Regulated Market" alone / "All domestic Exchanges" → issuer's home exchange + regulator
