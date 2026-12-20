# CZ Legal Source Snapshot Manifest X

## Purpose
The manifest binds a Czech legal source archive object to a stable provenance record:
source identity and URL, retrieval timestamp, raw SHA-256 and byte length, artifact
identity/type, transformation schema, importer, temporal-version and human-review
references, plus separately tracked usage-rights assessments.

## Files
- `worldcore/czech_legal_source_snapshot_manifest.py`
- `tests/test_czech_legal_source_snapshot_manifest.py`

## Rights model
The immutable archive's original `archive_rights_status` is recorded separately
from the manifest's reviewed `rights_status`, and both are kept separate from:
- `commercial_use_status`
- `ai_training_use_status`
- `redistribution_status`

Each usage status is one of `unknown`, `permitted`, `restricted`, or
`prohibited`. A general permission does not imply permission for AI training or
redistribution. Any non-unknown usage permission requires a stated basis, assessor
and assessment timestamp. A non-unknown general rights status requires a recorded basis;
assessor identity and timestamp are stored together when supplied.

The manifest records an assessment supplied by the caller. It does not independently
interpret terms, grant rights, authenticate a source, or provide a legal opinion.

## Integrity and persistence
- Append-only SQLite table; deterministic SHA-256 manifest ID over canonical metadata.
- Duplicate identical creation is idempotent.
- Raw bytes are re-read from `LegalRawArchive` and checked against SHA-256 and length.
- Verification recomputes both the raw archive digest and canonical manifest ID.
- Optional normalized content hash and transformation schema identify derived output.
- Optional importer, temporal version and artifact-review IDs preserve pipeline links.

## Deliberate limitations
- No network access, API calls, scraping, licence inference, or credential storage.
- No automatic source authenticity or legal-effect certification.
- No assertion that a dataset is complete or suitable for model training.
- A verified manifest proves consistency of recorded metadata and archived bytes,
  not the truth of the rights assessment or the legal authority of the source.
- Production signing, external audit anchoring, retention policy and rights-review
  workflow remain separate work.

## Test status
Tests are authored but have not been executed in this commit.
