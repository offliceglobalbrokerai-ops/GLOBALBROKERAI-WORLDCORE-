# Czech Legal Artifact Verification X

## Purpose
This module records a human review of the type and provenance of an already archived
Czech e-Sbírka artifact. It is a metadata control, not a legal opinion or certification.

## Classifications
- `informative_representation`: a stable-URL representation explicitly marked as informative.
- `promulgated_binding_pdf`: a PDF manually checked against the official e-Sbírka download flow.
- `amendment_document`: an amendment instrument.
- `official_gazette_copy`: an official gazette copy.
- `other`: another reviewed artifact.

The classification is never inferred from a filename or URL. A binding-PDF classification
requires a reviewer attestation, official e-Sbírka source/evidence URLs, verified archived
bytes, PDF signature bytes, and PDF media metadata. A person must inspect the official
download context before attesting.

## Safety and legal boundaries
- The archive's SHA-256 and byte length are rechecked before review is stored.
- The reviewer, timestamp, evidence URL, evidence excerpt, identifier, and exact content hash
  are stored in an append-only SQLite table.
- An identical review is idempotent. A conflicting review for the same archive is rejected.
- `legal_content_verified` and `legal_validity_verified` always remain false.
- Rights status is independent. A classification does not grant redistribution rights and
  does not satisfy the ingest requirement for `rights_status=permitted`.
- This module does not create temporal legal versions, interpret legal effect, or infer
  effective dates.

## Official source notes
The e-Sbírka stable-URL guide describes its PDF/XML/JSON/DOCX/ZIP outputs as informative
representations. e-Sbírka separately describes the legally binding promulgated PDF as
available from the document's **Stáhnout** menu. The exact technical download route must be
captured from a reviewed official artifact; it is deliberately not guessed here.

## Example
```python
review = CzechLegalArtifactReview(
    archive_id="...",
    classification="promulgated_binding_pdf",
    official_identifier="89/2012-Sb",
    reviewed_by="reviewer-01",
    reviewed_at="2026-12-20T10:00:00+01:00",
    evidence_url="https://e-sbirka.gov.cz/sb/2012/89",
    evidence_excerpt="Human reviewer checked the official download context.",
    reviewer_attested_official_origin=True,
)
result = CzechLegalArtifactVerifier(archive).review(review)
```

This example records a review only; it does not assert that a real legal artifact has
already been downloaded or reviewed.
