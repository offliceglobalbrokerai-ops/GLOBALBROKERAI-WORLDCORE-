# Czech e-Sbírka Version Downloader X

Downloads a dated stable-URL representation in PDF, XML, JSON, DOCX, or ZIP and
stores the exact bytes in the local content-addressed raw archive.

## Important legal distinction

The official stable-URL documentation describes these format downloads as
informative representations. This module therefore labels every artifact
`informative_not_binding`, sets rights to `unknown`, and does not create a
legally verified temporal version. The legally binding promulgated counterpart
must be separately identified and archived from the official download workflow.

## Safety

- HTTPS host is fixed to e-sbirka.gov.cz.
- Only documented dated path shapes and formats are accepted.
- The API key is runtime-only and is not written to the archive.
- Download size is bounded; HTML login/error pages and contradictory MIME types fail closed.
- Raw bytes are SHA-256 hashed and archived unchanged.

## Tests

Offline transport tests cover PDF storage, exact hashes, path validation, MIME
mismatch, HTML response, and HTTP errors. Tests have been authored but not executed.
