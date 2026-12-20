# PICO Legal Spider Map X

**Repository:** `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`  
**Branch:** `feature/asia-world-core-x`  
**Purpose:** Map the legal-source families, their relationships, and the verified ingestion state.

> This is a source and architecture map, not a claim that the listed corpora have already been downloaded or imported. Catalogue counts are source-declared unless explicitly marked as imported and verified.

## 1. Spider map

```mermaid
flowchart TD
    PICO["PICO — unified legal archive"]

    PICO --> N["A. Normative acts / legislation"]
    PICO --> J["B. Court decisions / case law"]
    PICO --> H["C. Historical law and justice"]
    PICO --> X["D. Cross-source legal graph"]

    N --> ES["Czech e-Sbírka inventory"]
    N --> V["Acts and time versions"]
    N --> AM["Amendments and amendment points"]
    N --> REF["Legal references / citations"]
    ES --> V
    V --> AM
    AM --> REF

    J --> JUST["Justice.cz annual catalogue"]
    J --> HFJ["Hugging Face: justice config"]
    J --> HFC["Hugging Face: czcdc config"]
    J --> NS["Supreme Court"]
    J --> NSS["Supreme Administrative Court"]
    J --> US["Constitutional Court / NALUS"]
    J --> EU["CURIA / CJEU"]
    J --> ECHR["HUDOC / ECtHR"]
    J --> CIT["Court-citation CSV dataset"]
    HFJ --> FULL["Full decision text"]
    HFC --> FULL
    FULL --> OP["Operative part / judgment result — extract and verify"]
    FULL --> REAS["Reasoning"]
    FULL --> META["Case number, court, date, ECLI, judge, subject"]

    H --> PRE["Pre-1918 legal sources"]
    H --> CS["Czechoslovak and Czech historical collections"]
    H --> MED["Medieval court and land books"]
    H --> ANCIENT["Ancient legal traditions — future source discovery"]
    MED --> M1284["1284 mandate — research lead only"]
    MED --> LAND["Bohemian and Moravian land tables"]
    MED --> CHURCH["Prague ecclesiastical court books"]
    MED --> AH["AHISTO editions and regesta"]

    X --> ACT["Act ↔ version ↔ amendment"]
    X --> DEC["Decision ↔ cited act / provision"]
    X --> CASE["Decision ↔ related case / citation"]
    X --> TIME["Jurisdiction ↔ historical period"]
    X --> EVID["Source ↔ archival locator ↔ evidence status"]
    OP --> DEC
    REAS --> DEC
    META --> CASE
    REF --> DEC
    DEC --> ACT
    CASE --> TIME
```

## 2. Catalogue counts found

| Source / collection | Declared count | Meaning and limitation |
|---|---:|---|
| e-Sbírka inventory figures previously recorded in project research | 47,671 acts | Catalogue figure; not imported into PICO |
| e-Sbírka temporal versions | 121,890 | Version count; not unique acts |
| e-Sbírka amendment points | 778,154 | Change-point count; not complete-text count |
| e-Sbírka legal references | approx. 14.4 million | Relationship/reference count |
| Hugging Face `justice` config | 539,622 | Declared decision records; CC BY 4.0 per config |
| Hugging Face `czcdc` config | 331,549 | Declared decision records; CC BY-NC-SA 4.0 per config |
| Hugging Face combined | 871,171 | Sum of config declarations; not independently verified unique imports |
| Justice.cz yearly catalogue, 2020–2026 | 622,514 | Annual catalogue sum; scope is not all Czech courts |
| Medieval Czech source catalogue | 7 seed leads | Bibliographic/archive leads, not imported case records |
| Historical case register | 0 real cases imported | Schema and research leads only |

**Do not add these rows together.** Some counts describe different layers, overlapping periods, versions, references, or sources. The Justice.cz annual catalogue may overlap with the `justice` dataset.

## 3. Decision record structure

Each decision should retain, where available:

- stable internal ID, ECLI, original case number and source identifier;
- jurisdiction, court, chamber and judge metadata;
- decision date, publication date and source URL;
- decision type and procedural stage;
- complete original text and language;
- operative part (výrok), reasoning (odůvodnění), legal sentences and cited provisions as separately extracted fields;
- extraction method, exact text offsets/page references and confidence;
- verification state, duplicate-resolution record and source hash;
- rights, access, privacy and reuse status.

The operative part is not guaranteed to exist as a separate field in the discovered dataset schema. It must be extracted from the full text and checked; do not mark it verified merely because a decision text exists.

## 4. Current verified project state

- GitHub contains source registries, catalogues, schemas, importer modules, tests and downloader code.
- The bulk downloader for `overthelex/cz-court-decisions` is prepared in `scripts/download_czech_court_decisions.py`.
- The downloader has **not** been run as part of this project work.
- Real decision records imported from that bulk dataset: **0 confirmed**.
- Real historical case files imported by the historical register: **0**.
- The medieval catalogue documents research leads; original documents inspected by that module: **0**.
- The 500,000-record historical importer describes capacity, not collected records.
- GitHub Actions are not required for this workflow; bulk data should remain outside normal Git history and be stored in controlled local/USB storage.

## 5. Existing project references

- `docs/CZECH_COURT_DECISION_SOURCE_CATALOG_X.md`
- `docs/COURT_DECISION_SOURCE_REGISTRY_X.md`
- `docs/COURT_DECISION_INGESTION_500K_X.md`
- `docs/CZ_COURT_DECISIONS_BULK_DOWNLOAD_X.md`
- `docs/CZECH_ESBIRKA_CHRONOLOGICAL_REGISTRY.md`
- `data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json`
- `data/source_snapshots/justice_year_catalogue_2026-12-20.json`
- `docs/MEDIEVAL_CZECH_HISTORICAL_SOURCES_X.md`
- `docs/HISTORICAL_CASE_REGISTER_X.md`
- `docs/HISTORICAL_JUSTICE_RECORD_REGISTRY.md`
- `docs/HISTORICAL_BULK_IMPORT_500K_X.md`

## 6. Completion rule

A source is considered ingested only after a local import receipt records actual row count, unique IDs, duplicate/rejection counts, file hashes, source attribution, rights status and validation results. A catalogue number, schema, downloader, or test fixture is never counted as an imported legal record.
