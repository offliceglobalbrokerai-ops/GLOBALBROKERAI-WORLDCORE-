# Czech Legal Temporal Version Registration X

## Purpose
This is a fail-closed gate in front of `LegalTemporalVersionEngine.add_version`.
It prevents a Czech temporal-version record from being registered unless its exact
archived artifact has a human-reviewed `promulgated_binding_pdf` classification,
matching official identifier, intact SHA-256 bytes, and `rights_status=permitted`.

## Required checks
1. Jurisdiction is `CZ`.
2. The archive record exists and is Czech.
3. Rights status is explicitly `permitted`; unknown/restricted/prohibited fail closed.
4. A human review exists for the exact archive ID.
5. Classification is exactly `promulgated_binding_pdf`.
6. The supplied official identifier matches the review record.
7. Re-read bytes match both archive and review SHA-256 and stored byte length.
8. The underlying temporal engine applies its own date, interval, and archive checks.

## Non-claims
Passing this gate does not establish that the text is complete, legally correct, or
effective on the supplied date. The result always reports
`legal_content_verified=false` and `legal_validity_verified=false`. The reviewer
attestation and classification remain human-supplied evidence. No live e-Sbírka records
are created by unit tests.

## Important operational constraint
The e-Sbírka API is read-only and requires registration/API credentials. Its official
documentation describes current, future, and historical effective versions in metadata.
Do not start production API polling before reviewing current API restrictions and
the official recommendation to defer production integrations until after 15 January 2027.
