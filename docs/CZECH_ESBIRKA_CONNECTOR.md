# Czech e-Sbírka REST Connector X

## Official interface

The adapter targets the official read-only REST API at
`https://api.e-sbirka.gov.cz`. The documented document lookup is
`GET /dokumenty-sbirky/{staleUrl}`; the stale path is percent-encoded as one
path parameter. Authentication is supplied at runtime using the
`esel-api-access-key` header. The API requires client registration and an
issued key. No key is stored in this repository or database.

Official documentation: https://e-sbirka.gov.cz/restful-api

## Safety gates

- The source must already exist in `LegalSourceRegistry` as active, official,
  jurisdiction CZ, access method api, and authentication required.
- The API key is supplied by the caller for each request.
- Only HTTPS requests to the fixed official API host are made.
- Only GET is used.
- Response size, content type, UTF-8 JSON, required fields and optional stale URL
  consistency are checked.
- The connector returns original response bytes for subsequent content-addressed
  archiving. It does not mark the source or legal content verified.

## Current limitations

This connector retrieves a single document metadata response. It does not yet
enumerate all documents, page through registries, download asynchronous binary
files, or reconstruct full historical wording. It must be integrated with the
archive and ingest pipeline only after source rights and archive hashes are
verified. Tests use a mocked transport and have not been executed in this commit.
