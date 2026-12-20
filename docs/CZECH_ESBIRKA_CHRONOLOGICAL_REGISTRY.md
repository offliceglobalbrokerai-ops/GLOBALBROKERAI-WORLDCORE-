# Czech e-Sbírka Chronological Registry X

## Official contract

The e-Sbírka REST manual describes `ChronologickyRejstrikSluzba` with:
- `vypisRoky`: years from 1918 through the current year, depending on filters;
- `vypisDokumentySbírkyPoMesicich`: acts grouped by month, with up to 12 month entries;
- month groups include the month and collection/document groupings;
- all acts found for a month are returned without pagination.

The manual describes the chronological registry date as the promulgation date. It also documents that the three current-status registries only cover recent activity (last seven days, at least the last 30 acts); they are not an historical corpus.

Source manual:
https://opendata.eselpoint.cz/dokumentace/Prirucka_REST_API_e-Sbirka.pdf

## Endpoint and schema safety

Operation names are known from the official manual, but concrete deployed HTTP paths and parameter serialization are not inferred by this module. The caller must provide verified endpoint paths, the year query parameter name, and response list key from the current official OpenAPI definition. The source host is fixed to `https://api.e-sbirka.gov.cz`.

## Implementation

- Fetches years and month groups through injected, read-only transport.
- Requires an active official Czech e-Sbírka source registry entry.
- Uses the runtime API key only; never persists credentials.
- Recursively extracts nested acts using `staleUrl`, official identifier, title and month context.
- Deduplicates by stable URL and rejects changed metadata for manual review.
- Stages records in SQLite with canonical payload hashes.
- Creates hash-chained checkpoints every 1,000 unique acts.
- Stores progress separately for each year and month; a year is marked complete only after all 12 months are explicitly marked complete, including empty months.
- Provides checkpoint integrity verification.

## Limits

This module stores registry metadata only. It does not fetch complete legal text, reconstruct historical versions, infer legal effect, or certify corpus completeness. The default first year is configurable; the API manual itself describes 1918 as the default starting year. The 10,000-record test uses synthetic fixtures and has not been run. No live API request has been made.
