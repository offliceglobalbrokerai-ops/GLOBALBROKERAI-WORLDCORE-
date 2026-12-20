# Justice.cz API source verification X

## Status
This document separates facts confirmed by the Ministry of Justice publication page from implementation assumptions that still require a live response capture. It does not certify the API schema, completeness, uniqueness, anonymization, or reuse rights.

## Confirmed from the official publication page
Source: https://rozhodnuti.justice.cz/opendata/

The Ministry describes a REST API with this publication-date hierarchy:
1. `/api/opendata` — available years, yearly counts, and links to month catalogues.
2. `/api/opendata/{year}` — available months, monthly counts, and links to day catalogues.
3. `/api/opendata/{year}/{month}` — available publication days, counts, and links to the decisions for each day.
4. `/api/opendata/{year}/{month}/{day}` — decisions published on that day, with links to detail information.

The official page states that decision listings are paginated in groups of 100 and that the first page is `page=0`.

The publication is described as anonymized court decisions. The stated coverage is district, regional, and high courts; this must not be presented as coverage of every Czech court.

## Rights and reuse gate
The official general open-data terms page says each dataset has a catalogue record containing its own terms of use, and that use must follow the terms in that particular catalogue record as well as the general conditions:
https://data.justice.cz/SitePages/Podm%C3%ADnky%20u%C5%BE%C3%ADv%C3%A1n%C3%AD.aspx

Therefore:
- Do not infer a CC BY licence for this decision API merely because the portal calls the data open data.
- Record the exact applicable catalogue record and terms for the decision dataset before commercial redistribution or AI training.
- Keep `legal_reuse_approved=false` until a documented rights review is completed.
- Treat anonymization as a provider description, not an independently verified guarantee.

## Implementation facts versus assumptions
The repository currently implements the year/month/day traversal, page URL construction, bounded HTTPS JSON transport, metadata receipts, and a local audit command.

The following remain unverified against a live response captured by this project:
- Exact JSON envelope and field names for each catalogue level.
- Exact day-page envelope and whether an empty page is the definitive pagination terminator.
- Whether generated page URLs match the supplied day-record `odkaz` for all dates.
- Stable identifiers and detail URL formats for individual decisions.
- Field semantics for court, case number, judge/author, ECLI, publication date, decision date, legal provisions, and document text.
- Completeness and stability of historical catalogue counts.

A community-maintained OpenAPI description exists, but it is a secondary specification and is not a substitute for validating actual official responses:
https://github.com/MSPotevrenadata/soudnirozhonduti_api

## Required live verification procedure
1. Fetch the official year catalogue and preserve the exact response bytes in a controlled local evidence store.
2. Select one available year, month, and day from the returned links rather than assuming a path.
3. Fetch the day listing with `page=0`; record status, headers, raw-byte SHA-256, response size, and retrieval time.
4. If 100 records are returned, request `page=1`; continue until the API's actual terminal condition is observed. Do not assume a terminal empty page without evidence.
5. Follow one detail link supplied by the official response and capture its actual response shape separately.
6. Compare page totals to the day catalogue's declared count. Report discrepancies; never silently repair them.
7. Save sanitized fixtures and schema tests. Do not commit full decision texts or raw source payloads to the public repository by default.
8. Complete a separate licence, privacy, anonymization, and AI-training rights review before persistence for reuse or model training.

## Current repository status
- Live API response captured by this project: no.
- Official hierarchy and 100-record pagination documented: yes.
- Local audit implementation: yes, not yet runtime-verified.
- Synthetic tests: written, execution not evidenced.
- Decision texts imported: 0.
- Legal reuse approved: no.
- AI-training rights approved: no.
