# e-Sbírka record mapper

This adapter maps documented e-Sbírka JSON-LD record families into canonical intermediate
records while retaining the complete original payload.

Supported source types:
- `právní-akt` and `právní-akt-metadata`
- `právní-akt-znění`
- `právní-akt-znění-fragment`
- `právní-akt-fragment`
- `právní-akt-vazba-konsolidační`

The mapping follows the official OpenData manual's documented field names, including
effective-from/effective-to values on act versions, fragment hierarchy and citations,
fragment text, and consolidation relationship endpoints.

The mapper does not turn a version's effective dates into a legal conclusion for every
individual provision. If a fragment declares a distinct effective date, it is retained
separately. Unknown record types remain marked as `unmapped`; the original payload is
never discarded.

Reference documentation: https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.htm
