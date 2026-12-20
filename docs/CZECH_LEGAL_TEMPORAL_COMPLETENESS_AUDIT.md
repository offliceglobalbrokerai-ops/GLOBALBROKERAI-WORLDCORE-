# CZ Legal Temporal Completeness Auditor X

## Purpose
Offline audit of expected Czech e-Sbírka temporal-version metadata against locally registered
legal text version metadata. The caller supplies a source snapshot; this module performs no
network access, no API-key handling, no downloads, and no registration.

## Expected record contract
Each item in `expected_versions` contains:
- `version_id`: stable source version identifier;
- `effective_from`: inclusive ISO date;
- `effective_until`: exclusive ISO date or null for an open interval;
- `published_on`: ISO publication date;
- `source_reference`: source URI/reference;
- `metadata_verified`: boolean review flag (defaults false);
- optional `kind`.

The caller must retain the original e-Sbírka response and its provenance separately. A source
snapshot can be marked verified only after an independent source/provenance review.

## Report
The report identifies missing/extra versions, interval and publication-date mismatches,
expected/local gaps and overlaps, unverified metadata, archive rights and hash failures, and
missing or mismatched human-reviewed promulgated-PDF classifications.

Future-effective versions are compared exactly like past/current versions. Intervals use
`[effective_from, effective_until)`.

## Safety boundaries
- Does not infer dates or create expected records.
- Does not fetch or authenticate e-Sbírka responses.
- Does not create or alter temporal versions.
- Does not reconstruct legal wording or interpret amendments.
- A clean report means only that local metadata matches the supplied snapshot and configured
  artifact checks. It is not proof of full legal coverage, legal content correctness, legal
  validity, or redistribution rights.
- `legal_database_complete`, `legal_content_verified`, and `legal_validity_verified`
  remain false.

## Integration note
The official e-Sbírka REST API is registered, read-only and requires an access key. The Ministry
of the Interior recommends postponing production integrations using REST API/Open Data until
after 15 January 2027 because structures and fragment identifiers may change before then.
This auditor is deliberately offline and accepts source metadata through an adapter.
