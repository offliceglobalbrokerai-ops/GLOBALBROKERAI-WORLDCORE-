# PICO e-Sbírka identity normalization

## Scope

This stage maps the official e-Sbírka distribution `002PravniAkt.jsonld.gz` into PICO's normalized legal-act record schema. The mapping follows the documented Czech JSON-LD field names:

- `iri` — source act IRI
- `typ` — source entity type
- `akt-číslo-předpisu` — act number
- `akt-rok-předpisu` — collection year
- `akt-sbírka-kód` — collection code
- `akt-citace` — official citation
- `akt-název-vyhlášený` — promulgated title

Official structural examples are documented in the e-Sbírka OpenData manual, data set 2 (Právní akt). The actual live distribution must still be downloaded and checked before production use.

## Run

After the raw source dataset has been downloaded and imported into SQLite:

```bash
python scripts/normalize_esbirka_acts.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output /storage/07AF-07ED/PICO/normalized/cz_esbirka_acts.jsonl
```

The command creates a JSONL file and a companion `.report.json` report.

## Non-inference rules

This identity-only adapter deliberately leaves promulgation, validity, effectiveness and repeal dates unknown. It does not manufacture time versions, provisions, amendment relationships, legal-domain tags, or case-law links. Those fields must be enriched from the corresponding official distributions and validated source relationships.

The adapter fails closed when the source dataset has not been imported, its receipt status is not `imported`, or a source object lacks a source IRI, official title, or type. Warnings are preserved in the report.

## Status

- Code and tests: committed to the project branch.
- Live source file downloaded: not established by this code change.
- Real records normalized: 0 until the local import database contains the official source distribution.
- Schema validation against live e-Sbírka records: pending actual download.
- Rights review: required before redistribution or commercial use.


## Temporal versions from distribution 001

The separate adapter `scripts/normalize_esbirka_versions.py` extracts version records from `001PravniAktZneni.jsonld.gz`. It maps only documented source properties, including:

- `iri` and `akt-iri` — version and parent-act identifiers
- `znění-id`, `znění-kód`, `znění-eli`
- `znění-datum-účinnosti-od` and `znění-datum-účinnosti-do`
- `znění-ročník`
- `cis-esb-typ-znění-položka`
- `cis-esb-stav-vyhlášení-aktu-položka`
- `právní-akt-znění-fragment` references

Run it after importing dataset 001:

```bash
python scripts/normalize_esbirka_versions.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output /storage/07AF-07ED/PICO/normalized/cz_esbirka_versions.jsonl
```

The adapter recognizes the documented `KONSOL` code as a consolidated version. Other codes are retained verbatim and mapped to the neutral `other` category until their meaning is confirmed from the official code list. Invalid dates become null and are reported; they are never silently repaired. Missing parent-act IRIs are reported and prevent reliable joining.

The version export is a separate evidence layer. It does not claim that every version has been linked to an act or that the normalized act records are complete.


## Correction from the official OpenData manual

The official dataset 001 example uses `cis-esb-typ-znění` as a reference object and `cis-esb-typ-znění-položka` as its code. The adapter now preserves both. It also retains publication status, document and package identifiers, base-version ID, issue metadata, digital-replica references, related-document references, act relationships and textual-effect metadata. The known type codes `KONSOL` and `VYHLZNE` are mapped to neutral internal labels; the original codes and source IRIs are always retained.

## Version-fragment and text-fragment join

The adapter `scripts/normalize_esbirka_fragments.py` joins:

- `003PravniAktZneniFragment.jsonld.gz`: structure of a fragment within a particular version, parent hierarchy, citation, node label, hierarchy path, differing effective date and references to the base fragment;
- `004PravniAktFragment.jsonld.gz`: stable fragment identity, fragment text, fragment type and binary-file references.

Run it after importing both source datasets:

```bash
python scripts/normalize_esbirka_fragments.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output /storage/07AF-07ED/PICO/normalized/cz_esbirka_version_fragments.jsonl
```

The join uses the explicit `právní-akt-fragment.iri` reference from dataset 003 to the `iri` of dataset 004. Unmatched records are retained as unresolved records with a report warning; they are not discarded or silently attached to a guessed paragraph. The output preserves parent-fragment references, citations, hierarchy, text, type codes, legal links, commentary references and binary-file references.

## Dataset scope limitation

The official manual says OpenData exposes only objects with the publication-state codes `DEPUBLIK`, `PUBLIKOV`, `STORNO`, `PREDOPRAV` or `DALSINOV`. The PICO import ledger must therefore not describe the 43 documented datasets or 45 locally catalogued distributions as an unrestricted dump of every internal e-Sbírka object. Coverage must be measured from the actual downloaded distributions and their receipts.


## Auxiliary graph export: datasets 005–011

The exporter `scripts/export_esbirka_auxiliary_graph.py` now handles the next seven source distributions:

- 005 commentary fragments;
- 006 legal-act metadata;
- 007 consolidation relationships;
- 008 legal references;
- 009 related documents;
- 010 binary-file records;
- 011 collection-year records.

It deliberately does not assign legal meaning to undocumented predicates. It preserves each imported source payload as a provenance-wrapped raw JSONL record and separately emits edges only where a nested JSON-LD object explicitly contains `iri` or `@id`. Each edge is marked `unclassified_jsonld_reference`; the original predicate path, source and target IRIs, dataset SHA-256 and parser version are retained. This creates a queryable evidence graph without pretending that every JSON-LD reference is an amendment, repeal or citation.

Run after importing the selected source datasets:

```bash
python scripts/export_esbirka_auxiliary_graph.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output-dir /storage/07AF-07ED/PICO/normalized/auxiliary-graph
```

To export only a batch, use `--only` followed by exact dataset filenames. Missing or non-imported source receipts stop the export. Outputs are raw JSONL, explicit-reference edge JSONL and a report. The output is not a substitute for the original gzip distributions.

Tests: `tests/test_esbirka_auxiliary_graph.py`. They cover explicit-IRI-only edge extraction, raw payload preservation, provenance and fail-closed behavior. Tests have been added but have not yet been executed in the user's Termux/Ubuntu environment.


## Reference code lists and CzechVOC (datasets 012–045)

The exporter `scripts/export_esbirka_reference_vocabulary.py` processes the 34 catalogued distributions numbered 012–045, including collection/type/status code lists and CzechVOC concepts, terms, definitions, hierarchy links and related-term links.

It preserves source payloads and emits explicit JSON-LD IRI references as unclassified edges. It does not translate code values into legal meanings or infer that a vocabulary relationship is a legal amendment. Every dataset not yet imported is explicitly listed as `not_imported`; the report therefore doubles as a machine-readable coverage gap list.

Run:

```bash
python scripts/export_esbirka_reference_vocabulary.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --inventory data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json \
  --output-dir /storage/07AF-07ED/PICO/normalized/reference-vocabulary
```

The exporter returns a non-zero status while any listed dataset remains unimported. This is intentional: a partial vocabulary export must not be reported as a complete code-list/CzechVOC archive.

Tests: `tests/test_esbirka_reference_vocabulary.py`. They cover explicit JSON-LD references, raw payload preservation and visible unimported datasets. Tests are committed but not yet executed on the user's device.
