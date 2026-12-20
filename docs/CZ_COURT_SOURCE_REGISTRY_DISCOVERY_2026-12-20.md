# Czech court decision source registry — discovery batch 2026-12-20

Status: source discovery only; no bulk download or record import is claimed.
Branch: feature/asia-world-core-x

## Registry rules

Each source is an independent adapter. Preserve source-specific identifiers, terms, retrieval receipts, raw bytes and hashes. Do not combine source counts or reuse permissions. Do not infer missing file numbers. A decision count is not a case count or a unique file-number count.

## Verified source entries

| Source ID | Court scope | Official entry point | Verified searchable fields / coverage | Acquisition state |
|---|---|---|---|---|
| CZ-MSP-JUSTICE | District, regional and high courts, as described by the Ministry portal | https://rozhodnuti.justice.cz/opendata/ | Publication-year → month → day → decision list; day list paginated 100 records/page, first page page=0; each list record links to detail | API hierarchy documented; year catalogue captured; month/day/detail payload schema not yet captured |
| CZ-NS | Supreme Court | https://www.nsoud.cz/Judikatura/ns_web.nsf/?lng=&opendatabase= | Ministry's official open-data page links to this Supreme Court decision collection; direct page fetch was unavailable during this discovery pass | Entry point verified from Ministry link; schema and terms not yet reviewed |
| CZ-NSS | Supreme Administrative Court | https://sbirka.nssoud.cz/ | Search form exposes full-text query, file number, collection number, relation to legislation, subject index, court, decision date range; archive by year/volume | Search fields and archive visible; record export/detail schema and terms not yet reviewed |
| CZ-US-NALUS | Constitutional Court | https://nalus.usoud.cz/Search/Search.aspx | Search form exposes ECLI, citation (sp. zn., Sb., SbNU), decision form, judge-rapporteur, dissenting judge, proceedings type, dates, challenged act, operative part, legislation and subject | Search fields and reuse notice visible; automated acquisition schema not yet reviewed |

## Source-specific constraints

### CZ-MSP-JUSTICE

The Ministry documents four API levels:
1. `/api/opendata` — years and source-declared annual counts.
2. `/api/opendata/{year}` — months and source-declared monthly counts.
3. `/api/opendata/{year}/{month}` — days and source-declared daily counts.
4. `/api/opendata/{year}/{month}/{day}?page=0` — decision list, 100 records per page, with detail links.

The year catalogue snapshot is stored at `data/source_snapshots/justice_year_catalogue_2026-12-20.json`. Its 622,514 figure is a sum of source-declared annual counts, not a verified number of unique decisions, cases or file numbers.

### CZ-NSS

Keep `spisová značka` separate from `sbírkové číslo`. The search page visibly exposes both as separate fields. Preserve exact values and source labels.

### CZ-US-NALUS

Keep ECLI separate from the citation field. NALUS explicitly states that online electronic versions are informational and that authentic versions are signed originals/copies. Its reuse notice requires source attribution, stating that access is free, and warning that electronic versions are not authentic. Store this condition with every NALUS-derived record.

## Mandatory next acquisition gate

For each source independently:
1. Capture one real search/list response and one detail record from the official site.
2. Save exact response bytes, retrieval timestamp, HTTP status and response headers; compute SHA-256.
3. Document the actual field names and identifier labels from the captured payload.
4. Review source terms and permitted reuse before storing documents or using data for AI training.
5. Build a versioned parser with sanitized fixtures and pagination tests.
6. Only then begin paginated harvesting; report retrieved, parsed, rejected, quarantined and rights-reviewed records separately.

## Current measured counters

- Annual Justice.cz catalogue entries: 7.
- Justice.cz source-declared annual total: 622,514.
- Monthly/day/list/detail payloads captured in this acquisition pass: 0.
- Supreme Court decision records imported in this pass: 0.
- Supreme Administrative Court decision records imported in this pass: 0.
- Constitutional Court decision records imported in this pass: 0.
- Exact file numbers extracted in this pass: 0.
- Rights-cleared records for reuse or AI training in this pass: 0.

## Official verification pages

- Ministry open-data documentation: https://rozhodnuti.justice.cz/opendata/
- Supreme Administrative Court decision collection: https://sbirka.nssoud.cz/
- Constitutional Court NALUS search: https://nalus.usoud.cz/Search/Search.aspx
- Supreme Court collection linked by the Ministry: https://www.nsoud.cz/Judikatura/ns_web.nsf/?lng=&opendatabase=


## Machine-readable source registry v1

The discovery inventory is now also represented in
`data/justice/cz_court_source_registry_v1.json`, with synthetic structural
checks in `tests/test_cz_court_source_registry.py`.

The four source adapters remain isolated: Ministry Justice.cz, Supreme Court,
Supreme Administrative Court, and Constitutional Court NALUS. Their source
scopes, official entry points, identifier labels, capture states, pagination
metadata where documented, rights-review states and explicit harvesting gates
are recorded separately.

This is a source registry, not a complete list of every individual court and
not a harvested decision corpus. The Ministry field `jednaciCislo` remains
unverified despite its declared label “Spisová značka”. NSS keeps its file
number and collection number separate. NALUS keeps ECLI separate from its
citation field.

The registry explicitly prohibits bulk harvesting until actual list/detail
responses, raw archive receipts, identifier semantics, parser fixtures and
reuse terms have been checked. Current counters remain unchanged: zero
captured list/detail payloads, zero imported decisions, zero extracted exact
file numbers and zero rights-cleared records. The 622,514 figure remains only
the sum of source-declared annual counts.


## Czech court identity inventory v1

Added:
- `schemas/cz_court_identity_registry_v1.schema.json`
- `data/justice/cz_court_identity_registry_v1.json`
- `tests/test_cz_court_identity_registry.py`

The initial inventory contains 13 institutional entries: the Supreme Court,
Supreme Administrative Court, Constitutional Court, two high courts and
eight regional-level courts (including the Municipal Court in Prague). This is
a deliberately partial inventory, not a complete list of all Czech courts.
District courts are not yet enumerated.

Every entry is marked `provisional`. Historical validity dates and
predecessor/successor links are left empty until verified against official
statutes, court histories or government records. The official entry-point
URLs are discovery references and do not by themselves prove the complete
identity history. No decision may be assigned to a date-valid court solely
from this provisional list.

The registry schema requires stable court IDs, court level, identity status,
temporal validity, predecessor/successor IDs and source evidence. Tests cover
schema conformance, provisional status, empty unsupported historical claims
and duplicate IDs. Tests have been committed but not run locally.


## Court identity registry runtime validator

`worldcore/court_registry_validator.py` adds Draft 2020-12 schema validation and cross-record checks for unique court IDs, ordered validity intervals and evidence-backed verified identity status. The v1 registry stores predecessor/successor references as bare IDs without evidence attached to each edge; the runtime validator therefore rejects non-empty relationship arrays until a versioned evidence-bearing relationship model is introduced. This is intentionally conservative.

Synthetic tests are in `tests/test_court_registry_validator.py`. They cover the current partial inventory, duplicate IDs, verified identity without a verified source, unsupported relationship edges, reversed validity intervals and the raising API. They have been committed but not executed. Validation is not legal or historical verification and does not authorize assigning decisions to a court.


## Evidence-bearing court relationships v2

Added `schemas/cz_court_relationship_v2.schema.json`, `data/justice/cz_court_relationships_v2.json`, `worldcore/court_relationship_validator.py` and `tests/test_court_relationship_validator.py`. Each relationship requires predecessor and successor court IDs, relationship type, effective interval, legal act citation, official source URI, source SHA-256, and separate legal-basis and edge verification states. The initial production dataset is intentionally empty: no historical succession is asserted without evidence.

The validator checks schema and formats, court ID references against the identity inventory, duplicate IDs, self-links, date ordering, consistency of legal effective date and verified evidence. Synthetic test edges use reserved example.org data and are not asserted as real legal history. Tests are committed but have not been executed. This model does not itself establish a legal succession; source documents must be independently reviewed.


## Source-backed court-system scope baseline

Added `schemas/cz_court_inventory_scope_v1.schema.json`, `data/justice/cz_court_inventory_scope_v1.json` and `tests/test_cz_court_inventory_scope.py`. The baseline records the source-stated institutional scope: 75 district courts, the Municipal Court in Brno exercising district-level jurisdiction, and 10 Prague district courts (86 first-instance units in this counting model); seven regional courts plus the Municipal Court in Prague at regional level; two high courts; two supreme courts; and the Constitutional Court. Source: Czech Ministry of Interior educational text (2025), which states these counts and roles. This is a scope baseline, not a list of 86 named institutions and not a historical catalogue. The evidence status remains `source_discovered`, not legally verified. Tests have been committed but not executed.


## Statutory district-court catalogue v1

Added:
- `data/justice/cz_district_court_catalogue_v1.json`
- `schemas/cz_district_court_catalogue_v1.schema.json`
- `tests/test_cz_district_court_catalogue.py`

The dataset enumerates 75 district courts from Annex 3, assigns them to the seven regional courts using Annex 2, separately models the ten Prague district courts (Annex 4) and the Municipal Court in Brno exercising district-level jurisdiction (§ 9(2), § 12(3)), and lists the three district-court branches from Annex 7. Source: consolidated text of Act No. 6/2002 Coll. at https://e-sbirka.gov.cz/sb/2002/6; cross-readable text at https://www.zakonyprolidi.cz/cs/2002-6. The current status is partial statutory extraction pending record-level review. Municipality-level boundaries have not yet been transcribed. No historical court identity or succession is inferred. Tests are committed but not executed.


## Municipality-level territorial scope: first court completed

The catalogue now contains a first municipality-level transcription for the Karviná district court:
- Statutory Annex 3 item 25 scope: 16 municipalities.
- The court's official website separately allocates 9 municipalities to the main court and 7 to the Havířov branch for its published general territorial allocation.
- The branch record explicitly models Havířov as an internal branch, not as a separate district court.
- Agenda-specific rules differ; the official page separately identifies an enforcement/execution allocation. This must not be collapsed into one universal jurisdiction list.

Sources:
- Act No. 6/2002 Coll., Annex 3 item 25: https://e-sbirka.gov.cz/sb/2002/6?odkazId=31808673
- Official Karviná court page, “Obvod působnosti okresního soudu a pobočky”: https://msp.gov.cz/en/web/okresni-soud-v-karvine/zakladni-informace/-/clanek/obvod-pusobnosti-okresniho-soudu-a-pobocky

For Orlová, the statutory list places the municipality in the Karviná district-court territorial scope; the court's official page allocates it operationally to the Havířov branch. The dataset stores both facts separately. The schema was extended to validate this nested territory structure. Tests were added but have not been executed.


## Municipality-level territorial scope: Frýdek-Místek district court

The catalogue now includes a transcription of the statutory municipality list for Okresní soud ve Frýdku-Místku:
- Act No. 6/2002 Coll., Annex 3, item 12: 75 municipalities.
- The court's official establishment/territorial-scope page independently reproduces the municipality list and confirms the court seat in Frýdek-Místek.
- Official contact page confirms the court address at Na Poříčí 3206, Frýdek-Místek.
- The reviewed official pages do not provide a municipality-by-municipality internal branch allocation. Operational allocation arrays are therefore empty and explicitly marked not published in the reviewed source; no branch assignment is inferred.
- The catalogue's official-name field was corrected from the ungrammatical form “Okresní soud v Frýdek-Místek” to “Okresní soud ve Frýdku-Místku”.

Sources:
- Act No. 6/2002 Coll., Annex 3 item 12: https://e-sbirka.gov.cz/sb/2002/6?odkazId=31808673
- Official court page with the municipality list: https://msp.gov.cz/en/web/okresni-soud-ve-frydku-mistku/zakladni-informace/-/clanek/duvod-a-zpusob-zalozeni-okresniho-soudu-ve-frydku-mistku
- Official court contact/seat page: https://msp.gov.cz/en/web/okresni-soud-ve-frydku-mistku/

The dataset status remains pending record-level review. The added test is committed but has not been executed.


## Municipality-level territorial scope: Ostrava district court

The catalogue now records the statutory scope of Okresní soud v Ostravě:
- Act No. 6/2002 Coll., Annex 3, item 42: the territory of the municipality of Ostrava.
- The record deliberately contains only the municipality “Ostrava”; it does not infer a list of city districts or substitute the wider administrative district.
- The reviewed official material did not establish a municipality-level internal branch allocation. Operational allocation is therefore left empty and marked not published in the reviewed source.

Sources:
- Act No. 6/2002 Coll., Annex 3, item 42: https://e-sbirka.gov.cz/sb/2002/6
- Official court portal, court network/contact information: https://msp.gov.cz/en/web/okresni-soud-v-ostrave/kontakty/-/clanek/okresni-soudy-v-nasi-pusobnosti

The dataset status remains pending record-level review. The added test is committed but has not been executed.


## Municipality-level territorial scope: Opava district court

The catalogue now records the statutory scope of Okresní soud v Opavě:
- Act No. 6/2002 Coll., Annex 3, item 41: 80 municipalities.
- The list was transcribed from the consolidated text; it includes municipalities whose administrative district label may differ from the court's territorial scope (for example Velká Polom).
- The official court portal confirms the main court building at Olomoucká 297/27 and a detached workplace at Tyršova 14 for the probate, deposits and amortization department.
- The detached workplace is represented as an organizational/workplace fact, not as a separate court branch or a territorial allocation. No municipality-by-municipality internal allocation was identified in the reviewed official source.

Sources:
- Act No. 6/2002 Coll., Annex 3 item 41: https://e-sbirka.gov.cz/sb/2002/6
- Official court contact page: https://msp.gov.cz/web/okresni-soud-v-opave/
- Official court contact persons and address details: https://msp.gov.cz/web/okresni-soud-v-opave/kontakty/-/clanek/kontaktni-osoby-okresniho-soudu-v-opave

The dataset status remains pending record-level review. The added test is committed but has not been executed.


## Municipality-level territorial scope: Nový Jičín district court

The catalogue now records the statutory scope of Okresní soud v Novém Jičíně:
- Act No. 6/2002 Coll., Annex 3, item 38: 57 municipalities.
- The current statutory list is transcribed from the consolidated text displayed as effective 1 November 2026.
- The Ministry's historical supplementary document describes local/former judicial districts (including separate areas associated with Frenštát, Fulnek, Nový Jičín and Odry). Those historical divisions are not used as a substitute for the current statutory territorial scope.
- The official court contact page confirms the court identity and contact point. A current municipality-by-municipality internal branch allocation was not established; it remains marked for separate review.

Sources:
- Act No. 6/2002 Coll., Annex 3 item 38: https://www.zakonyprolidi.cz/cs/2002-6
- Ministry of Justice historical supplementary document: https://msp.gov.cz/documents/d/okresni-soud-v-novem-jicine/doplnek-c-3-k-rp-2012#page=4
- Official court contact page: https://msp.gov.cz/en/web/okresni-soud-v-novem-jicine/kontakty/-/clanek/kontaktni-osoby

The dataset status remains pending record-level review. The added test is committed but has not been executed.


## Municipality-level territorial scope: Bruntál district court

The catalogue now records the statutory scope of Okresní soud v Bruntále:
- Act No. 6/2002 Coll., Annex 3, item 5: 71 municipalities.
- The statutory list is transcribed from the consolidated e-Sbírka text displayed as effective 1 November 2026.
- The Ministry's current court page provides a separate operational allocation to the Krnov branch: 23 municipalities; the remaining 48 municipalities are allocated to the Bruntál workplace for the ordinary agendas described on that page.
- The page expressly excludes criminal, probate, detention, ROD, enforcement and EXE agendas from that allocation; those matters are handled by the Bruntál workplace.
- The Ministry page records that Čaková, Sosnová and Zátor moved from the Krnov branch to the Bruntál workplace on 1 January 2012. This was retained as a historical operational note, not treated as a change to the statutory court district.
- The branch allocation is recorded under the existing branch registry entry, not forced into the catalogue's Karviná-specific branch_havirov field.

Sources:
- e-Sbírka Act No. 6/2002 Coll., Annex 3 item 5: https://e-sbirka.gov.cz/sb/2002/6?odkazId=31396863
- Ministry of Justice, court scope and operational allocation: https://msp.gov.cz/en/web/okresni-soud-v-bruntale/zakladni-informace-podrobnosti/-/clanek/duvod-a-zpusob-zalozeni-obvod-pusobnos-2
- Ministry of Justice, contacts and Krnov branch: https://msp.gov.cz/en/web/okresni-soud-v-bruntale

The dataset status remains pending record-level review. The added test is committed but has not been executed.


## Municipality-level territorial scope: Jeseník district court

The catalogue now records 23 statutory municipalities for Okresní soud v Jeseníku under Act No. 6/2002 Coll., Annex 3, item 20. The controlling e-Sbírka consolidated text includes Žulová.

A source discrepancy is explicitly flagged: the Ministry of Justice court page's displayed municipality list contains 22 names and omits Žulová. The catalogue retains the statutory text as the controlling legal source and marks the discrepancy for record-level review rather than silently dropping the municipality. No separate operational branch allocation was identified in the reviewed sources.

Sources:
- e-Sbírka Act No. 6/2002 Coll., Annex 3 item 20: https://e-sbirka.gov.cz/sb/2002/6?odkazId=31396863
- Ministry of Justice, Obvod působnosti Okresního soudu v Jeseníku: https://msp.gov.cz/en/web/okresni-soud-v-jeseniku/zakladni-informace/-/clanek/obvod-pusobnosti-okresniho-soudu-v-jeseni-1
- Ministry of Justice, court contacts: https://msp.gov.cz/web/Okresni-soud-v-Jeseniku/

The dataset status remains pending record-level review. The added test is committed but has not been executed.
