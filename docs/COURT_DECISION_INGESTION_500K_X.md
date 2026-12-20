# Court Decision Ingestion — 500,000 Record Target X

## Scope
One logical dataset target: 500,000 unique, source-grounded court decision records. The target covers Czech courts and explicitly scoped international courts whose decisions concern Czech jurisdiction. Historical periods and current courts are represented with dated institutional identities.

This is a target and importer capacity, not a claim that the corpus has been collected. The repository currently contains catalogues, schemas, registry code and synthetic tests; imported real decisions remain zero unless a batch receipt proves otherwise.

## Court coverage
1. District courts and Prague district courts.
2. Regional courts and the Municipal Court in Prague.
3. High Courts in Prague and Olomouc.
4. Supreme Court.
5. Supreme Administrative Court.
6. Constitutional Court.
7. Historical predecessor institutions, separately versioned by period and territory.
8. Court of Justice of the European Union and General Court, for defined Czech/EU jurisdiction relevance.
9. European Court of Human Rights, for cases against or concerning the Czech Republic.
10. Other international courts only where a documented jurisdictional link exists.

A court category is not a census of named courts. Every named court and each historical version needs a stable court ID, name variants, legal basis, competence, territorial scope, effective dates and sources.

## Decision record identity
Preserve source identifiers independently:
- ECLI;
- original spisová značka / docket number;
- original file number / číslo jednací;
- source database record ID;
- archive inventory or physical reference;
- internal decision_id.

Do not fabricate an ECLI or normalize away the original docket spelling. A decision without ECLI can still be registered if another stable source/archive identifier exists.

## Decision and case distinction
A case may contain multiple decisions. A decision may be published in multiple sources or formats. A corrected publication is a new source/version event, not an instruction to erase the prior snapshot. Case identity and decision identity must not be conflated.

## Required decision fields
- decision_id, jurisdiction_id, court_id, court_version_id;
- court_name_original, court_name_normalized;
- decision_type, decision_date, publication_date, legal_effect_date where known;
- docket_number_raw, docket_number_normalized, file_number_raw, ECLI;
- instance, department/panel;
- judges with role and source evidence;
- parties with procedural role and anonymization status;
- legal_area, subject, keywords;
- cited legal provisions and cited decisions;
- operative_part and reasoning where the source permits storage;
- source_trace object and document hashes;
- access, rights, privacy and verification status;
- related case/decision links and procedural outcome.

## Judicial personnel
Use role values: presiding_judge, rapporteur, panel_member, single_judge, lay_judge, clerk, other. Keep the name as published and do not infer missing panel membership. A clerk is not a judge. A judge's employment interval is not proof that the judge decided a specific case.

## Procedural relationships
Allowed relation types include: appealed_by, appeal_of, upheld_by, varied_by, reversed_by, quashed_by, remanded_to, reconsidered_by, constitutional_complaint_about, preliminary_reference_to, answered_by, cited_by, cites, joined_with, separated_from, related_to. Each link requires source evidence and confidence. Do not infer a procedural link from similar parties or legal issues alone.

## Source ingestion order
- Czech Ministry of Justice open decision data and its official decision portal.
- Supreme Court official database and historical collection.
- Supreme Administrative Court official database.
- Constitutional Court NALUS.
- Official ECLI/InfoCuria and CURIA sources.
- European Court of Human Rights HUDOC.
- National Archives, court archival fonds and official finding aids.
- Digitized historical collections, including Vážný and Bohuslav collections, with publication/collection/page locators.

InfoSoud is a procedural-status source, not a judgment-text source. Store it as a case-event source, never as the source of a judgment body.

## Licence and privacy
A public judgment is not automatically public-domain data and public availability does not grant AI-training rights. Record the licence/terms for each source and dataset configuration. Keep CC BY, CC BY-NC-SA, unknown and prohibited rights states separate. Anonymization must be preserved; no re-identification. Restricted archival material is metadata-only unless access and reuse rights are established.

## 500,000 target accounting
Count only unique decision entities, not language copies, PDF/HTML manifestations, OCR versions, cited decisions or case-event records. Report those as separate linked entity types. Target allocation by court is provisional and must be replaced with actual source counts. A total of 500,000 must be independently reconciled against the batch manifest before being declared achieved.

## GitHub and corpus storage
Commit code, schema, source catalogues, manifests, checksums, coverage reports, rights assessments, and test fixtures to GitHub. Do not commit the full 500,000-record corpus or restricted judgment texts to the source repository. Store corpus payloads in the configured controlled store and commit immutable object references and hashes. No GitHub Actions are required or to be triggered; run tests locally.

## Current status
- Importer capacity: up to 500,000 JSONL records per input file.
- Real court decision records imported by this task: 0.
- Source catalogue: partial.
- Named historical court census: incomplete.
- Dataset licence and AI-training rights: require per-source/per-configuration review.
- Importer tests: authored; execution status must be checked locally.
