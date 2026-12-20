# Justice Open Data API Adapter X

## Confirmed API structure
The Ministry of Justice documents a public REST API for anonymized decisions:
1. GET https://rozhodnuti.justice.cz/api/opendata — years.
2. GET /{year} — months for a year.
3. GET /{year}/{month} — days for a month.
4. GET /{year}/{month}/{day} — decisions published on that day, paginated with page starting at 0; official documentation states 100 decisions per page.
5. The daily listing supplies basic decision data and a detail link for each decision.

Official documentation: https://rozhodnuti.justice.cz/opendata/

## Implemented client primitives
- URL builders for the documented calendar hierarchy and daily page parameter.
- Injectable JSON transport; no network access at import time.
- Conservative page extraction supporting a top-level list or common list envelopes.
- Fail-closed handling for unknown payload shapes.
- Iteration stops at the first empty page and raises if the configured page cap is reached.
- Detail URLs are returned as untrusted data; callers must validate host and scheme before fetching.

## Deliberate limitations
- Calendar traversal, detail fetching and production schema mapping are not implemented.
- No undocumented detail endpoint shape is assumed.
- The API is not claimed to cover Supreme Court, NSS or Constitutional Court collections.
- No licence for redistribution or AI training is inferred.
- No records are imported into the production corpus.

## Test command
python -m pytest tests/test_justice_opendata_client.py -q

## Current status
- Client code and synthetic tests: committed.
- Test execution in this GitHub operation: not performed.
- Real decision records fetched/imported: 0.
- Production API integration: incomplete.
- GitHub Actions: not used.
