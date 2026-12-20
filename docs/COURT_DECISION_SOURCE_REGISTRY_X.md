# Court Decision Source Registry X

## Scope
This registry identifies official or archival discovery points for Czech, European Union, and Council of Europe court decisions. A listed portal is a discovery source, not proof that its entire corpus is downloadable, complete, reusable, or licensed for commercial AI training.

## Registry rules
- Preserve the exact source URL and retrieval timestamp for every snapshot.
- Record the actual API/feed/export URL only after inspecting the source documentation.
- Keep source availability, authentication, rate limits, licence, database rights, privacy rules, and AI-training permission as separate fields.
- Never infer a licence or training permission from public accessibility.
- Record each decision separately from the case, procedural event, PDF/HTML manifestation, OCR, translation, and dataset row.
- A source count copied from a catalogue is not an independently verified unique-decision count.
- Historical institutions require time-bounded institution IDs; similarly named predecessor and successor courts must not be merged automatically.

## Initial source inventory

| Source ID | Institution / collection | Official discovery URL | Intended coverage | Initial status |
|---|---|---|---|---|
| CZ-MOJ-JUSTICE | Ministry of Justice public decision portal | https://rozhodnuti.justice.cz/ | Published Czech court decisions | Portal identified; API/export, completeness, current terms and per-record rights require verification |
| CZ-NS | Supreme Court | https://www.nsoud.cz/ | Civil and criminal Supreme Court decisions; published collections | Official portal identified; bulk interface and reuse terms require verification |
| CZ-NSS | Supreme Administrative Court | https://www.nssoud.cz/ | Administrative court decisions | Official portal identified; bulk interface and reuse terms require verification |
| CZ-USTAVNI | Constitutional Court / NALUS | https://nalus.usoud.cz/ | Constitutional Court decisions | Official database identified; export and reuse conditions require verification |
| EU-CURIA | Court of Justice of the European Union / CURIA | https://curia.europa.eu/ | CJEU and General Court decisions and case materials | Official portal identified; API/bulk access and reuse terms require verification |
| COE-HUDOC | European Court of Human Rights / HUDOC | https://hudoc.echr.coe.int/ | ECHR judgments, decisions and related documents | Official database identified; API/export and reuse conditions require verification |
| CZ-HIST-VAZNY | Vážný collection | https://www.digila.cz/ | Historical published case law | Secondary digital discovery point; archival provenance, rights and coverage require item-level verification |
| CZ-HIST-BOHUSLAV | Bohuslav collection | https://www.digila.cz/ | Historical administrative case law | Secondary digital discovery point; edition, provenance, rights and coverage require item-level verification |

## Import gate
No source enters production ingestion until its exact interface, terms, legal basis, privacy handling, retrieval method, and deduplication strategy have been reviewed. The importer must retain a source snapshot manifest and per-record provenance. Where redistribution is not authorized, store only permitted metadata, hashes, and controlled references.

## Current status
- Registry entries: 8 initial discovery sources.
- Official portals: identified for the contemporary Czech, EU and ECHR sources.
- Historical collection discovery: identified, not independently validated at item level.
- API endpoints, quotas, bulk export availability, licence and AI-training rights: not certified by this registry.
- Real decision records imported by this registry change: 0.
- Completeness of Czech or international court coverage: not established.
- GitHub Actions: not used.
