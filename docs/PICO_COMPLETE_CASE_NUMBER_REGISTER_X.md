# PICO — Complete Case Number and Court File Register X

**Repository:** offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-  
**Branch:** feature/asia-world-core-x

## Objective

PICO must collect and index every lawfully accessible court case identifier (spisová značka), decision identifier, docket reference and related proceeding event across the covered jurisdictions and historical periods. A case number is not the same thing as a published decision: one proceeding may have multiple decisions, and one decision may cite many other cases.

## Required coverage

1. All publicly accessible Czech decisions and case identifiers from district, municipal, regional, high, Supreme, Supreme Administrative and Constitutional Courts.
2. Administrative-court decisions and lower administrative courts where source data is available.
3. Historical court records, registers, archival finding aids, land tables, court books and published collections.
4. European and international courts, including CJEU/CURIA and ECtHR/HUDOC, plus other jurisdictions added through source registry.
5. Every related identifier: original case number, appeal/review case number, ECLI, collection citation, archive reference, docket/event number and source-native ID.

Coverage is source-dependent. Do not claim all case numbers exist in public datasets: some case files and identifiers are not publicly disclosed, are not digitized, or are subject to access restrictions.

## Case identity model

Each case/proceeding record must retain:

- `case_id`: stable PICO internal ID;
- `jurisdiction_id`, `country_code`, historical territory/state and validity period;
- `court_id`, court name as published, court level, chamber/senate where published;
- `case_number_original`: exact original spelling, punctuation, spaces, diacritics and year;
- `case_number_normalized`: search-only normalized form; never replace the original;
- `register_code`: e.g. T, C, P, Nc, Cdo, Tdo, A, Ad, Az, Cm, INS, NSCR, Ncu where applicable;
- `senate_number`, `sequence_number`, `case_year` when separable;
- `ecli`, `decision_id`, `publication_id`, `archive_reference`, source-native identifiers;
- `proceeding_parent_id`, `appeal_from_case_id`, `related_case_ids`, `cited_case_ids`;
- `decision_type`, `procedural_stage`, `decision_date`, `publication_date`;
- `source_id`, `source_url`, retrieval timestamp, source file hash and exact locator;
- `record_status`, `verification_status`, duplicate cluster, extraction method and confidence;
- privacy/anonymization status, access restrictions, rights and permitted reuse.

## Decision and document model

Store each document separately and link it to its proceeding:

- judgment / rozsudek;
- order / usnesení;
- resolution or procedural ruling;
- opinion / stanovisko;
- dissenting or separate opinion where published;
- operative part / výrok;
- reasoning / odůvodnění;
- legal sentence / právní věta;
- hearing and procedural event metadata where lawfully available;
- attachments and archival references where accessible.

Do not infer that a case file or all documents in it are available merely because one decision is published. InfoSoud explicitly states it does not contain decisions or participant data; its event information is informational only. Do not scrape or expose non-public participant data.

## Source registry — initial official sources

- Ministry of Justice public decision database: https://rozhodnuti.justice.cz/
  - Supports search by court and case-number components (senate, register, sequence number and year).
- InfoSoud: https://infojednani.gov.cz/InfoSoud
  - Procedural-event information; not a decision-text repository and not a complete public case-file archive.
- Supreme Administrative Court open data: https://www.nssoud.cz/informace-pro-verejnost/otevrena-data-o-soudni-cinnosti
  - Published open data from 2003, spreadsheet format according to source page.
- Supreme Court decision collection: https://sbirka.nsoud.cz/
  - Search by full or partial case number, year, court, decision type and other criteria.
- Constitutional Court NALUS: https://nalus.usoud.cz/
- ECLI information and national court codes: European e-Justice Portal.
- CURIA / CJEU and HUDOC / ECtHR for European and international decisions.

The existence of a public search form does not prove a bulk export/API or permission for automated harvesting. Verify access method, terms, database rights, privacy and reuse before collection.

## Czech case-number parsing

For formats that support it, parse the components into separate fields but preserve the exact source string. The common Czech structure can include senate number, register designation, sequence number and year (example format: `2 T 86/2016`). Register codes vary by court level and jurisdiction. Do not enforce one universal regex across every historical court or court system.

ECLI is a separate stable decision identifier and must not replace the case number. Retain both. ECLI formatting may encode court, year, case number and an ordinal suffix.

## Relationship graph

- proceeding → one or more decisions/documents;
- proceeding → earlier/later instance and appeal;
- decision → cited decision(s);
- decision → cited act and provision/version;
- case number → court and jurisdiction in the relevant historical period;
- historical court → successor/predecessor institution;
- archive reference → repository, fond, inventory, box, file and page/folio where supplied.

## Ingestion and quality rules

- Import source metadata and full text separately; preserve raw source snapshots.
- Deduplicate by source-native ID, ECLI and carefully scoped court + original case number + decision date. Never merge solely on normalized case number.
- Support multiple decisions under one proceeding and multiple proceedings with similar case numbers in different courts/years.
- Validate parser output against source text and retain evidence offsets.
- Record missing fields as unknown, not fabricated.
- Record source coverage dates, known exclusions and retrieval completeness.
- Maintain per-source import receipts: downloaded files, hashes, row counts, unique case IDs, duplicate counts, rejected rows, rights state and validation report.
- Distinguish catalogued, downloaded, parsed, verified and publicly accessible records.

## Known source facts from source pages

- The Ministry public decision database provides a case-number search with senate, register, sequence number and year components.
- InfoSoud describes a four-part case number and lists register types used at different court levels; it also states that it does not contain decisions or participant data.
- The Supreme Administrative Court provides open data on court activity from 2003.
- The Supreme Court collection supports full or partial case-number search.
- ECLI is a separate identifier used by the Czech Supreme Court, Supreme Administrative Court and Constitutional Court; implementation at lower court levels has been ongoing.

## Current implementation status

This document defines the required coverage and data model. It does **not** mean all case numbers have been harvested. The existing bulk judgment downloader has not been run, and the project's confirmed imported decision count from that dataset remains zero until a local import receipt proves otherwise.

## Acceptance criteria

PICO may claim a source collection is ingested only when the import receipt and coverage report exist. PICO may claim “complete” only with a defined jurisdiction, court set, period, record types, source coverage and documented exclusions. The product should otherwise say “all records available from the registered sources,” not “all cases ever filed.”
