# HISTORICAL ARCHIVE LOCATION & IMAGE X

## Purpose
Record where a historical item is physically held, where its catalogue entry or
digital copy can be viewed, and which image files represent the original.
The module stores references and provenance. It does not imply permission to
download, reproduce, publish, or train AI on an image.

## Required identification chain
Historical case/document -> archival item -> fond/collection -> institution ->
repository location -> inventory/book/carton/folio -> catalogue record ->
digital reference -> image asset(s).

## Physical location fields
Institution and repository code, city/country, fond or collection, subfond,
inventory number, carton, book/volume, folio/page, call number, shelfmark,
evidence URL, and evidence status. Unknown values remain null; never fabricate
a shelfmark or infer a physical location from a portal name.

## Digital reference fields
Portal, stable record URL, access status (open, login, onsite, request, restricted,
unknown), image sequence/count, download permission, terms URL, verification date,
and evidence status. A catalogue description is not itself proof that an image
is available.

## Image asset fields
Stable asset ID, archival item ID, source image URL or managed storage URI,
sequence, role, original/derivative status, dimensions, SHA-256, digitizer,
digitization date, source credit, rights status/evidence, and linked OCR asset.
Preserve the received source file unchanged. Cropped, enhanced, compressed,
deskewed, and OCR-derived outputs are separate derivatives with parent links.

## Evidence and rights rules
- Distinguish verified facts from catalogue claims, secondary descriptions, and
  unverified leads.
- Keep physical custody, digital hosting, copyright, database rights, and
  permission to redistribute as separate fields.
- Never assume that public viewing permits bulk download, republication, or AI
  training.
- Preserve exact source citations and the date on which availability was checked.
- If the original is lost, record that fact only with a cited archival or scholarly
  source. If the location is unknown, mark it unknown rather than guessing.

## Initial Czech discovery portals
- Národní digitální badatelna: https://na.gov.cz/verejnost/ndb
- Národní archiv – archivní soubory online: https://na.gov.cz/verejnost/studium-v-narodnim-archivu/archivni-soubory-on-line
- Zemský archiv v Opavě – Digitální badatelna: https://www.archives.cz/web/digitalni_badatelna/
- Moravský zemský archiv – ARchiv ONline: https://www.mza.cz/aron/
- Porta fontium: https://portafontium.eu/
- Monasterium: https://www.monasterium.net/

These portals are discovery routes, not evidence that every relevant item is
digitized or that its images may be reused commercially. Check the individual
record, archive terms, and applicable rights before ingest or licensing.

## Initial implementation boundary
This is a metadata model and validation layer. It does not yet contain a complete
inventory of Czech archival holdings, real image files, verified shelfmarks, or
rights-cleared image collections. Unit tests are authored but must be run in the
project environment before the module is treated as tested.
