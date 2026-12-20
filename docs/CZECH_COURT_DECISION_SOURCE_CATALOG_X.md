# Czech Court Decision Source Catalog X

## Purpose

This catalogue separates court institutions, dataset configurations, source counts,
licence terms, and AI-training permissions. It does not download the corpus or
grant rights over underlying judgments.

## Court levels represented

- District courts (okresní soudy)
- Regional courts (krajské soudy)
- High courts (vrchní soudy)
- Supreme Court (Nejvyšší soud)
- Supreme Administrative Court (Nejvyšší správní soud)
- Constitutional Court (Ústavní soud)

These are normalized court categories, not a complete list of named courts or
historical institutional versions. Each named court must later receive its own
court ID, jurisdiction interval, official source, and verified succession links.

## Dataset snapshot

The Hugging Face card for `overthelex/cz-court-decisions` documents two
separate configurations:

| Configuration | Records | Court coverage | Period | Licence |
|---|---:|---|---|---|
| `justice` | 539,622 | District, regional, high | 2020–2026 | CC BY 4.0 |
| `czcdc` | 331,549 | Supreme, Supreme Administrative, Constitutional | 1993–2023 | CC BY-NC-SA 4.0 |
| **Total** | **871,171** | Mixed | Mixed | Mixed |

The two licence regimes must never be merged into one blanket permission.
The dataset card says commercial use is allowed for the `justice` configuration,
while the `czcdc` configuration is non-commercial/share-alike. AI-training
permission is separately marked unknown for `justice` and prohibited for
`czcdc` in this initial catalogue. Verify the underlying source terms, attribution,
database rights, privacy constraints, and current card revision before ingestion,
redistribution, or commercial model training.

## Photograph transcription

The handwritten note appears to mention a separate figure of **327,591 decisions**.
The source, date, and meaning of that figure are not legible/identifiable. It is
stored as an unverified note and excluded from the 871,171 total to prevent double
counting.

The note also appears to mention a dataset on Hugging Face, ECLI, case numbers,
court, decision date, legal sentence, cited statutory provisions, keywords, and
anonymization/GDPR. The source card confirms fields including ID, ECLI, source,
court name, case number, decision type, decision date, judge, subject, keywords,
cited provisions, source URL, and full text. It does not establish that every
record has every field populated.

## Data-quality requirements before import

1. Preserve the source record ID and source URL.
2. Keep ECLI and docket/case number as separate identifiers.
3. Preserve court name as published and map to a versioned court ID separately.
4. Preserve decision date and publication date separately.
5. Keep original full text immutable; store OCR/normalization separately.
6. Store legal sentence, cited provisions, and keywords as extracted annotations
   with evidence offsets and confidence, not as unquestioned ground truth.
7. Record source/configuration/licence on every imported record.
8. Do not infer consent for AI training from public availability or a general
   dataset licence statement.
9. Apply anonymization and personal-data review before any downstream release.
10. Track missing fields, duplicates, malformed ECLI, and text-integrity hashes.

## Status

- Catalogue metadata: implemented.
- Dataset counts: transcribed from dataset documentation, not independently
  counted from downloaded Parquet files.
- Actual decision records imported: **0**.
- Court names and historical court versions fully registered: **not complete**.
- Legal completeness or training rights certified: **false**.
