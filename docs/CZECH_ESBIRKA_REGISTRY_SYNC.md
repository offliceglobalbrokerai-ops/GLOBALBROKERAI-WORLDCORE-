# Czech e-Sbírka Registry Sync X

## Officially documented behavior

The e-Sbírka REST manual documents the registry operation `vypisRejstrik`
with three registry types:
- `UCINNE_PRAVNI_AKTY` — currently effective acts;
- `VYHLASENE_PRAVNI_AKTY` — promulgated acts;
- `ZRUSENE_PRAVNI_AKTY` — repealed acts.

The common paging contract uses `start` (zero-based offset) and `pocet`
(number of returned items). Registry pages are sorted by the registry's date
semantics. The public registry view is a recent-activity list, not a complete
historical corpus. Therefore this synchronizer must not be used alone as a
complete act inventory.

Official API manual:
https://opendata.eselpoint.cz/dokumentace/Prirucka_REST_API_e-Sbirka.pdf

## Endpoint route configuration

The manual describes service operations and paging fields but this implementation
does not guess a concrete HTTP route. Deployment must supply the verified
`registry_endpoint_path` and response array key after checking the current API
contract or approved OpenAPI description. The connector uses the official fixed
host only, sends GET with the runtime API key, and never persists credentials.

## Behavior

- Supports the three documented registry types.
- Fetches bounded pages (1..1,000 records).
- Stages records with stable stale-URL-derived IDs and payload hashes.
- Detects repeated pages and conflicting payloads for a stable URL.
- Replays unchanged pages idempotently.
- Persists run cursor and completion state.
- Stores metadata only; no legal full text is downloaded or interpreted.

## Important limits

A short page indicates the configured registry endpoint returned fewer than the
requested page size. It does not certify complete historical coverage. The
registry types are current-status views; the complete corpus requires the
chronological registry and/or official Open Data datasets. The module does not
create 1,000-record checkpoints yet; it stages pages in SQLite and the next
integration stage will connect verified full-document bytes to the immutable
legal archive and META batch engine.

No live e-Sbírka requests were made in tests. Tests use an injected mock transport.
