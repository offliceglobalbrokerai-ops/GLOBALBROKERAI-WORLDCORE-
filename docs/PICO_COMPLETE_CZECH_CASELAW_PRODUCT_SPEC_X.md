# PICO — Complete Czech Case-Law Archive and Legal Intelligence Specification

**Project:** GLOBALBROKERAI – WORLD CORE X / PICO  
**Jurisdiction baseline:** Czech Republic (CZ)  
**Document type:** Target-state product and data specification  
**Status:** Architecture specification; not evidence that the underlying judgments have been downloaded or imported.

## 1. What the completed system will be

PICO Case Law will be a searchable, historically aware archive of Czech court decisions, connected to legislation, individual provisions, amendments and other decisions. It is intended to let a user move from a legal question or statutory provision to the decisions that interpret it, inspect the court's actual reasoning and operative result, follow later decisions that cite or distinguish it, and see which wording of the law applied at the relevant time.

The product is not merely a folder of PDF files or a list of case numbers. Each decision will have a structured record, a preserved source document, traceable extraction evidence, legal relationships, temporal context, rights metadata and a verification state.

The archive will distinguish:
- the original court document;
- source metadata supplied by the publishing court or dataset;
- machine-extracted text and fields;
- human-verified legal summaries and operative parts;
- relationships inferred from explicit citations;
- unresolved or ambiguous information.

No inferred field may silently replace the source text.

## 2. Scope of the decision archive

### 2.1 Court families and institutions

The target source register includes, subject to availability and lawful reuse:

1. Constitutional Court — NALUS and official publication sources.
2. Supreme Court.
3. Supreme Administrative Court.
4. District courts.
5. Regional courts.
6. High courts.
7. Other Czech courts whose decisions are publicly accessible and legally reusable.
8. Historical courts and archival judicial collections, where digitized or otherwise accessible.
9. Court of Justice of the European Union — CURIA, as a linked EU-law corpus.
10. European Court of Human Rights — HUDOC, as a linked international human-rights corpus.

The product must preserve the issuing court and court level exactly as stated by the source. It must not merge Czech, EU and international decisions into one jurisdiction without a jurisdiction label.

### 2.2 Time coverage

The archive is intended to cover:
- currently published decisions;
- available decisions from the post-1993 Czech Republic;
- earlier Czechoslovak and historical decisions where source collections survive;
- decisions from historical courts and archival registers where the underlying records can be accessed.

Coverage will be measured by source, court, year and available publication series. A year is not complete merely because one dataset has been imported. Missing years, months, courts, series and unavailable archival materials must remain visible as coverage gaps.

### 2.3 Types of judicial output

Where published and available:
- judgments;
- resolutions;
- orders;
- decisions on remedies and procedural matters;
- constitutional findings and resolutions;
- administrative-court judgments and resolutions;
- opinions, unifying positions and collections of legal sentences;
- dissenting and concurring opinions;
- historical court records and registers.

The source's own document type and terminology must be preserved.

## 3. What each decision record will contain

Every decision receives a stable internal PICO identifier and a source identity. The record schema is designed to contain the following groups.

### 3.1 Identity and court metadata
- internal PICO decision ID;
- source record ID and source URI;
- ECLI, if assigned;
- file/case number (spisová značka) exactly as published;
- normalized case number for searching, without discarding the original form;
- court name, court level, chamber/senate and judge or reporting judge where lawfully published;
- decision type;
- date of decision;
- date of publication and source update date, if available;
- language and jurisdiction;
- procedural stage and type of proceeding, if explicitly available.

### 3.2 Document and text
- original HTML, PDF, XML, JSON or other source representation;
- preserved original file and cryptographic checksum;
- extracted full text;
- page/paragraph/section anchors where possible;
- source text encoding and extraction method;
- document version and retrieval timestamp;
- OCR confidence and correction status for scanned historical material.

### 3.3 Legal content
- legal sentence / headnote (právní věta), when published;
- abstract or official summary;
- legal questions addressed;
- facts and procedural history, when present;
- claims and arguments of parties, where present;
- court's legal assessment and reasoning;
- operative part / výrok;
- outcome and remedy;
- dissenting or concurring opinion;
- legal provisions applied, interpreted or mentioned;
- explicit distinction between court-authored text and PICO-generated summary.

### 3.4 Temporal and procedural context
- law version applicable on the decision date;
- law version applicable to the facts, if determinable;
- effective-date and transitional-provision context;
- prior and subsequent procedural decisions;
- appeal, cassation, constitutional complaint or other review links;
- finality or legal-force information only where supported by source evidence.

### 3.5 Provenance, verification and rights
- source institution and source family;
- original source URL and retrieval time;
- source checksum and document checksum;
- dataset and snapshot identifier;
- source licence and permitted uses;
- parser/extractor version;
- field-level extraction confidence;
- verification state and reviewer evidence;
- corrections and audit history;
- personal-data handling and redaction state;
- redistribution and commercial-use eligibility.

## 4. What users will be able to do

### 4.1 Search by case number and identifiers
Search exact or partial spisová značka, ECLI, court, date, chamber, decision type, parties where lawfully published, and source identifier. Search will retain original diacritics and formatting while supporting normalized variants.

### 4.2 Search the complete text
Search legal phrases, paragraphs, statutory citations, procedural concepts and exact quotations. Results will show matched passages in context and open the relevant location in the original decision where technically possible.

### 4.3 Search by legal issue
Search by a legal question or topic, then filter by court, period, decision type, legal area, outcome, applicable law version and verification state. AI-generated classifications and summaries will be visibly distinguished from official legal sentences.

### 4.4 Inspect the judgment
A decision view will present:
- case identity and court;
- official source and original document;
- legal sentence and summary, if available;
- operative part;
- reasoning;
- provisions and decisions cited;
- later decisions citing it;
- temporal law context;
- source, licence and verification details.

### 4.5 Follow citation relationships
Users will be able to navigate:
- decision A cites decision B;
- decision A applies, interprets, distinguishes or rejects a legal position from decision B, when verified;
- later decision follows or departs from an earlier line of authority;
- decisions cite the same provision or legal issue;
- decisions refer to the same case through appellate or procedural history.

A raw citation is not automatically a binding precedent, endorsement or agreement. Relationship types must be evidence-based and separately classified.

### 4.6 Connect decisions to legislation
Each explicit statutory reference will link to:
- the act and provision;
- the historical wording relevant to the decision date;
- amendments and transitional provisions;
- later wording;
- other decisions interpreting the same provision.

If the relevant wording cannot be determined, the interface will say so rather than silently showing today's text as if it applied historically.

### 4.7 Compare decisions
Compare selected decisions by legal issue, court, outcome, cited provisions, reasoning passages and chronology. AI may prepare a comparison, but each proposition must link to source passages and must not be presented as an official court conclusion.

### 4.8 Legal research dossiers
Generate an exportable research dossier containing:
- research question and search scope;
- selected decisions and full citations;
- relevant legal sentences;
- operative parts and reasoning excerpts;
- statutory versions;
- citation graph;
- conflicting or differing lines of decisions;
- source links, dates and licence notes;
- unresolved issues and verification status.

The dossier is a research aid, not an automatic legal opinion or a guarantee of litigation outcome.

## 5. Main analytical engines

The completed PICO system is intended to contain the following separable services:

1. **Decision Identity Resolver** — deduplicates the same decision across official sites and datasets while preserving all source identities.
2. **Case Number Normalizer** — indexes variants of file numbers without changing the source value.
3. **Document Preservation Service** — stores immutable source copies, hashes and retrieval evidence.
4. **Text Extraction Service** — extracts text from HTML, PDF, XML and scanned documents; records OCR confidence.
5. **Operative-Part Extractor** — identifies the court's operative part and its boundaries; uncertain results are flagged for review.
6. **Legal Sentence Extractor** — records official legal sentences separately from machine-generated summaries.
7. **Reasoning Segmenter** — separates procedural history, facts, arguments, legal assessment and conclusions where the document structure supports it.
8. **Provision Linker** — connects explicit legal references to acts, sections and paragraphs.
9. **Temporal Law Resolver** — selects the potentially applicable historical wording and explains the basis and uncertainty.
10. **Citation Graph Builder** — resolves cited decisions and stores the exact citation passage.
11. **Relationship Classifier** — distinguishes citation, application, agreement, distinction, departure, overruling or procedural relationship only where evidence supports the classification.
12. **Court Line Analyzer** — detects recurring and differing legal positions across time and court levels; outputs evidence-linked analysis, not a declaration of binding force.
13. **Search and Retrieval Engine** — exact, full-text, metadata, semantic and hybrid search.
14. **Research Assistant** — prepares sourced comparisons and research dossiers with passage-level citations.
15. **Quality, Rights and Audit Engine** — checks provenance, duplicate rates, missing fields, licensing, redactions and extraction quality.

## 6. Source inventory and known candidate volumes

The following numbers are previously catalogued source counts, not confirmed unique imported judgments:

| Candidate source | Catalogued records | Important qualification |
|---|---:|---|
| Hugging Face `justice` subset | 539,622 | Reported CC BY 4.0; lower-instance court decisions, 2020–2026 |
| Hugging Face `czcdc` subset | 331,549 | Reported CC BY-NC-SA 4.0; Supreme Court, Supreme Administrative Court and Constitutional Court material, 1993–2023 |
| Combined candidate dataset | 871,171 | Must be checked for duplicates, missing records and source identity |
| Justice.cz yearly catalogue, 2020–2026 | 622,514 | May overlap with the dataset above; must not be added as unique decisions without reconciliation |
| Court-citation dataset | 1,127,573 links | Citation relationships, not 1,127,573 full-text decisions |

The candidate Hugging Face dataset is reported as approximately 2.05 GB of Parquet data. Its record count is a catalogue declaration and must be reconciled against actual downloaded files and unique decision identities.

The `czcdc` subset's CC BY-NC-SA 4.0 licence restricts commercial reuse. It must be isolated by rights class and must not be included in a commercial PICO product, redistribution package or commercial AI training corpus without a suitable additional permission or another lawful basis. The reported CC BY 4.0 status of the `justice` subset must also be verified against the actual source and dataset terms before commercial distribution.

A separately structured `operative_part` field was not identified in the candidate dataset schema. The operative part therefore requires extraction from full text and validation; it must not be counted as an already structured field.

## 7. Historical and supplementary collections

The source register must continue beyond the modern bulk dataset. Candidate historical and supplementary collections include:
- Vážný collection;
- Bohuslav collection;
- historical Supreme Administrative Court and other court collections;
- historical judicial registers and archival court books;
- Prague ecclesiastical court books of general vicars, for surviving periods 1373–1424;
- Prague official books;
- Moravian register of Václav of Ludanice, 1541–1556;
- older legal and judicial materials where catalogues and digitized records are available;
- CURIA and HUDOC as separately labelled linked corpora.

Each collection requires its own catalogue, period coverage, source institution, digitization status, access conditions, rights statement and record-level provenance. A historical register entry must not be described as a complete modern judgment if it is only a register note or archival summary.

## 8. Data model and relationship graph

The central graph will connect these entities:

- Court
- Decision
- Case / proceeding
- Chamber / judge (only where source-published and lawful)
- Legal sentence
- Operative part
- Reasoning segment
- Legal issue
- Legal act
- Legal provision
- Historical provision version
- Amendment / transitional provision
- Cited decision
- Source document
- Dataset snapshot
- Archive collection
- Licence / rights record
- Verification event

Every edge must have a relationship type, source evidence, extraction method, confidence, creation time and verification state. The original source and the derived graph must remain independently auditable.

## 9. Deduplication and completeness controls

Deduplication will use multiple signals:
- ECLI;
- normalized and original case number;
- court and decision date;
- source identifiers;
- normalized text fingerprints;
- source-document hashes;
- cross-source citation references.

A matching case number alone is not sufficient to merge records. Different procedural decisions within one case must remain separate decisions. Multiple source copies of the same decision should be represented as one resolved decision with multiple preserved source records.

Coverage dashboards will report by court, source family, year and document type:
- catalogue records discovered;
- files downloaded;
- files with verified checksums;
- source records parsed;
- unique decisions resolved;
- duplicates;
- rejected or malformed records;
- records with full text;
- records with operative part;
- records with legal sentence;
- records with provision links;
- records with citation links;
- records with verified rights;
- records requiring human review.

A source or year may only be marked complete against a defined and documented source boundary. No claim of “all Czech case law” is permitted while source coverage, historical availability or rights remain incomplete.

## 10. Legal and commercial safeguards

- Keep source text, extracted text, AI summaries and human-verified fields distinguishable.
- Preserve source licences at record and dataset level.
- Isolate non-commercial datasets from commercial indexes, exports, training and product features unless permission is obtained.
- Do not infer that public accessibility means unrestricted commercial reuse.
- Apply personal-data minimization and applicable legal requirements to names and sensitive case information.
- Maintain correction, deletion, redaction and source-update audit trails.
- Do not represent an AI summary as a court's legal sentence.
- Do not describe a citation as binding precedent unless its legal status is independently established.
- Present uncertainty and conflicting case law explicitly.
- Require source passages for substantive claims in generated research outputs.

## 11. Intended deliverables

When implemented and populated, the complete product will provide:

1. A searchable national decision catalogue.
2. A preserved document archive with source checksums.
3. A structured case-number and ECLI register.
4. A separate index of legal sentences.
5. Verified operative parts and structured outcomes where extractable.
6. Searchable reasoning and legal-question segments.
7. A decision-to-decision citation graph.
8. A decision-to-provision and historical-law graph.
9. Chronological views of court positions and legal interpretation.
10. Comparisons of decisions and potentially conflicting lines of authority.
11. Historical archive collections with explicit gaps.
12. Source-level and field-level provenance, rights and verification dashboards.
13. Exportable research dossiers with citations and source passages.
14. An auditable update pipeline for new decisions and corrected source records.

## 12. Current implementation state — do not overstate

At the time this specification is written:
- source registries and planning documents exist in the repository;
- a bulk downloader for the candidate court-decision dataset has been prepared;
- the downloader has not been run as part of this work;
- no court-decision records from the candidate 871,171 dataset are confirmed imported into PICO;
- the Justice.cz yearly counts are catalogue figures and are not confirmed unique imported decisions;
- historical collection entries are source leads, not confirmed imports;
- the citation dataset is a relationship source and not a substitute for full decision texts;
- extraction of operative parts, legal sentences and reasoning has not been run against the full corpus;
- tests and import receipts must be executed and captured before any completion claim.

**Confirmed imported court decisions in this workstream: 0.**  
**Confirmed downloaded full-text court decisions in this workstream: 0.**

## 13. Definition of completion

The PICO Czech Case-Law Archive can only be described as complete within a stated source boundary when:
- every included source has a documented scope and rights basis;
- source catalogues have been reconciled with downloaded objects;
- every downloaded object has a checksum and import receipt;
- unique decisions have been deduplicated without losing source copies;
- court, date, case number and document type are populated or explicitly marked unavailable;
- full text and operative-part extraction quality are measured;
- legal references and citation edges are validated;
- historical and temporal links are traceable;
- missing years, courts, collections and restricted datasets are disclosed;
- automated tests, sampling and human review have been completed.

Even then, the claim must state the exact courts, collections, periods and source releases covered. “Complete Czech case law” without this boundary is not an acceptable status label.


## 14. Separate register of spisové značky and decision identifiers

The dedicated implementation specification is `docs/PICO_CASE_NUMBERS_DECISION_IDENTIFIERS_AND_DOCKET_EVENTS_X.md`; its machine-readable record contract is `schemas/pico_case_identifier_record.schema.json`.

PICO stores the proceeding, the individual decision, the case number, the document number (číslo jednací), ECLI, source-native IDs and archival signatures as separate linked records. This is necessary because one proceeding may produce multiple decisions and each decision may be represented by several source identifiers. The exact original spelling is immutable; normalized values are search-only.

The register supports court-specific case-number formats, register codes, senate/sequence/year components, appellate relationships, source evidence and field-level verification. It explicitly avoids treating InfoSoud event information as a full-text judgment archive or assuming that public decision records expose every court file.
