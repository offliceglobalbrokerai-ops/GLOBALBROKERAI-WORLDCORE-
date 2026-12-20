# e-Sbírka record mapper

## Official source basis
The mapper follows the published e-Sbírka OpenData manual and its example JSON-LD
structures. The OpenData catalogue currently documents 43 datasets. The source exports
use Czech property names such as `položky`, `typ`, `iri`, `znění-datum-účinnosti-od`,
and `fragment-text`.

Official manual:
https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.htm

## Supported record families
- `právní-akt`: citation, publication number/year, collection code, act IRI and
  first/last version references.
- `právní-akt-znění`: version identifiers, document ID, validity dates, version type,
  publication status, fragment references and related-version records.
- `právní-akt-metadata`: title, citation title, short title, approval date, effectivity,
  validity, repeal date, ELI and classification references.
- `právní-akt-znění-fragment`: fragment hierarchy, citation labels, optional distinct
  effective date, document ID, text-fragment references, links and comments.
- `právní-akt-fragment`: text, fragment/base identifiers, fragment type and binary-file
  references.
- `právní-akt-vazba-konsolidační`: consolidation instruction, effective date and
  amendment/source/target fragment IRIs.
- `právní-akt-odkaz` and `právní-akt-související-dokument`: document and fragment links.

## Preservation and uncertainty
Every mapped object retains the complete original `source_payload`. Unknown fields are
listed in `unmapped_fields`; unknown record types remain `record_family=unmapped`.
Nested relationship records are traversed to collect their linked IRIs.

The mapper does not infer a legal rule from metadata. In particular, a version's
effective interval and a fragment's distinct effective date are preserved separately.
A later projection into the temporal provision database must validate these facts and
their scope against the authoritative source.

## Important limits
A mapped JSON-LD record is not proof that all official datasets were downloaded or that
all provision texts are present. Completeness requires the source reconciliation audit,
dataset-by-dataset counts and identifier inventories, and real-data validation.
