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
