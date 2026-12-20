# Historical Justice Record Registry X

## Purpose
A local-first append-only registry for historical court and justice records,
including original docket labels, archival fonds and physical locators. It also
supports sentence-level transcription units tied to a parent record.

## Record identity and provenance
Each record has a stable caller-supplied ID, jurisdiction, repository, archive
reference, optional fonds/inventory/physical locator, raw docket number, court
metadata, record type, date interval and precision, language, source URL,
optional original SHA-256, access status, rights status and metadata.

Raw historical docket labels are preserved separately from optional normalized
search keys. The registry does not rewrite or infer a historical file number.

## Text and sentence units
Transcription units preserve exact supplied text, sequence, page/folio, source
locator, language, transcription method, SHA-256 and verification status.
Machine OCR is distinguished from human transcription. "Verified against
original" requires reviewer identity and review timestamp.

Text units can only be stored when the parent record is explicitly marked
public. This is a conservative local gate, not a substitute for archival access
terms, privacy review, copyright analysis or a legal basis for publication.

## Integrity and limits
Records and text units are append-only. The module does not download archives,
authenticate a repository, parse scans, establish the truth of a transcription,
or certify historical coverage. It stores metadata and text supplied by an
authorized upstream process. Empty coverage is reported as incomplete, never
as complete.

## Test status
The test suite contains synthetic offline fixtures. It must be run in the target
environment before the module is treated as verified.
