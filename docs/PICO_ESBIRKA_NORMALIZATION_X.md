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
