# Historical Case Register X

## Purpose

A case-level register that connects a historical court, the archival description,
the docket/case identifier, parties, procedural events, decisions, and documentary
evidence. It is an index and provenance layer, not a substitute for the original
archival item or a legal assessment.

## Fields

- Stable internal case ID; original docket mark is preserved separately.
- Jurisdiction and versioned court ID; original court name is preserved verbatim.
- Archive repository, fonds, inventory and exact shelf/folio locator.
- Case type, title, date range and date precision.
- Parties with their recorded role, exact name as written, identity confidence,
  source and access classification.
- Chronological procedural events, each with a separate source reference.
- Evidence items with type, inspection status, source/transcription hashes,
  rights status and rights basis.
- Linked legal acts, provisions, other cases and historical court institutions.

## Seed research leads (not imported case records)

1. Prague ecclesiastical court books of the vicars general: preserved records
   are reported for 1373–1387, 1392–1393, 1394, 1396–1398, 1401–1404,
   1406–1408 and 1420–1424.
2. Prague officiality books: an *acta obligatoria* volume for 1393–1400 survives,
   with a partial copy of the preceding 1387–1393 book and a paper fragment from
   1384.
3. Moravian land captain Václav of Ludanice's register: lawsuits over honour in
   the Olomouc province, 1541–1556.
4. The 1284 mandate is described in scholarship as the only surviving provincial
   court document from the late Přemyslid period; it is a document, not a complete
   case file archive.
5. The AHISTO portal provides editions and regesta, including *Acta judiciaria*,
   land and court books and diplomatic editions. A regest is not the same as the
   full original record.

## Privacy and access

Historical age does not automatically make all personal data freely reusable.
The importer must retain archive access restrictions, source rights, and the
legal basis for processing. Party identities are stored as recorded in the source;
modern identity matching remains a separate, unverified task. No public release
of restricted case parties is allowed by this module's policy.

## Status

- Schema and SQLite register: implemented.
- Synthetic tests: authored, not run.
- Real cases imported: 0.
- Real source images inspected by this module: 0.
- Completeness and legal authority: not certified.
