# CZ Legal AI Training Rights Gate X

## Purpose
Fail-closed eligibility screening for Czech legal source manifests before a record
can be considered for an AI training dataset. The gate records a decision; it does
not export source content or create a dataset.

## Required checks
- Manifest and archived source bytes pass the manifest's integrity verification.
- Jurisdiction is CZ and artifact kind is on the supported allowlist.
- AI training permission is explicitly `permitted`.
- Commercial use is explicitly `permitted` for commercial training.
- Redistribution is explicitly `permitted` when the caller intends to distribute
  the resulting dataset.
- General rights status is `permitted` and an assessment basis, assessor and
  timestamp are present.
- A configured external policy verifier must return an explicit positive result.

The external verifier is a required legal-policy boundary. It should inspect the
actual source terms, lawful-access basis, applicable copyright/database rights,
machine-readable or other rights reservations, intended use and relevant national
law. A string in `rights_basis` is provenance only, not proof by itself.

## Decisions
Each decision is stored in an append-only SQLite ledger with a deterministic
decision ID, purpose, reason codes, integrity status, verifier status and timestamp.
Batch evaluation deduplicates manifest IDs and returns only eligible manifest IDs.

## Deliberate limitations
- No legal interpretation, licence inference, rights grant, network access or scraping.
- No dataset bytes are exported; `dataset_exported` is always false.
- Eligibility is a technical gate result, not legal certification or a legal opinion.
- The verifier implementation and evidence must be independently reviewed.
- A passed record is only a candidate for a later dataset build and release review.

## Legal design reference
Directive (EU) 2019/790, Article 4, provides a text-and-data-mining exception for
lawfully accessible subject matter subject to conditions, including no express
rights reservation in an appropriate manner. Article 3 is a distinct regime for
research organisations and cultural heritage institutions. Applicability must be
assessed for the specific source, user, purpose and national implementation.

The e-Sbírka REST API requires registration and an access key; API access is not
itself a blanket redistribution or AI-training licence. The Ministry of the Interior
also states that API/Open Data structures and fragment identifiers may change up
to 15 January 2027, and recommends deferring production integration until then.

## Test status
Tests are authored but have not been executed.
