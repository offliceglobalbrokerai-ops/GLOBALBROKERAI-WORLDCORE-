# Local e-Sbírka dataset registry

The registry tracks the 43 datasets documented by e-Sbírka separately from actual acquisition and processing. Listing a dataset is not evidence that data has been downloaded or imported.

## Safety
- No network client or downloader is included.
- No GitHub Actions, workflow, scheduled task, cloud job, or automatic package install.
- The developer supplies a locally downloaded file and its exact official HTTPS URL.
- Only opendata.eselpoint.gov.cz and api.e-sbirka.gov.cz are accepted as source hosts.
- SHA-256 and byte length are computed from exact local file bytes.
- Store the registry database outside the Git repository.
- A snapshot cannot be marked reconciled unless it was first marked imported.

## State model
catalogued -> downloaded/registered -> imported -> identifier-reconciled

A failed import remains failed. Each snapshot is identified by dataset number and SHA-256. Successful import does not imply identifier reconciliation. The aggregate complete flag requires all 43 datasets to have a registered snapshot, successful import, and verified reconciliation.

## API
Use load_catalog() and register_catalog() to load the 43-entry catalog. Use register_download() for an already downloaded local file. Call mark_import_result() only after the importer completes successfully. Call mark_reconciliation() only after exact official identifiers are compared.

No distribution URLs or filenames are inferred for datasets whose official location has not been verified. This module records provenance; it does not fetch files.