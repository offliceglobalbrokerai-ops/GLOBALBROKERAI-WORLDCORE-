# Czech e-Sbírka Text Harvester X

This component fetches one document through the existing authenticated, read-only
e-Sbírka connector and archives the exact returned JSON bytes in the local
content-addressed raw archive.

## Safety and evidence rules

- The source connector remains GET-only and requires the registered source and API key.
- The response bytes are preserved unchanged and hashed by the raw archive.
- Rights status is always `unknown`; no reuse permission is inferred from public access.
- This module does not create an ingest receipt or temporal legal-text version.
- API metadata is preserved as notes, not treated as verified legal text.
- A later reviewed process must establish rights, identify the exact text artifact
  (for example the authoritative PDF or structured text), and verify its dates and
  content before legal-version registration.

## Usage

Construct `CzechESbirkaTextHarvester(connector, archive)` and call
`harvest(stale_url, api_key=...)`. The API key is supplied at runtime and is not
persisted by this module.

## Status

Offline tests are authored. They have not yet been executed. No live e-Sbírka
request or real legal document import is claimed.
