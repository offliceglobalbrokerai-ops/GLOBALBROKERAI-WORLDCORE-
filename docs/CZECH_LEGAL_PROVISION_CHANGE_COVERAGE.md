# CZ Legal Provision Change Coverage X

## Purpose
Offline audit of expected provision-level temporal snapshots against the local reviewed
provision snapshot store. It checks inventory coverage and exact text/source hashes.

## Expected inventory item
- `provision_id`: stable provision identifier (paragraph/section/point identifier);
- `effective_from`, `effective_until`: ISO dates, end exclusive or null;
- `text_sha256`: SHA-256 of exact UTF-8 provision text;
- optional `source_sha256` and `source_archive_id`;
- `metadata_verified`: human-reviewed metadata flag.

## Checks
Missing/extra provision snapshots, effective interval mismatches, exact text hash mismatches,
source archive/hash integrity, unreviewed metadata, and gaps/overlaps in provision timelines.
Each provision is audited separately.

## Boundaries
This is a metadata and byte-integrity audit. It does not derive expected inventory from statutes,
parse PDFs, infer paragraph renumbering, determine amendment effects, or certify legal validity.
A clean report is limited to the caller-supplied inventory and never proves full-act completeness.
No data is fetched or modified.
