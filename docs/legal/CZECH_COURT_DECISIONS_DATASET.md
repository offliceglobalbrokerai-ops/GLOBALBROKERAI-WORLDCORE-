# Czech court decisions — local acquisition

This directory contains a downloader for the public dataset `overthelex/cz-court-decisions`.

## Run in Termux

From the repository root:

```bash
bash scripts/legal/download_czech_court_decisions.sh
```

Or provide a destination directory (for example a mounted USB path):

```bash
bash scripts/legal/download_czech_court_decisions.sh "/storage/XXXX-XXXX/GLOBALBROKERAI/judikatura"
```

The downloader uses the Hugging Face Hub client and stores the complete dataset snapshot locally. The upstream dataset card currently reports 871,171 decisions and approximately 2.05 GB; confirm the actual downloaded file inventory and row counts after retrieval.

## License boundary — mandatory

The upstream dataset card describes two subsets:
- `justice`: 539,622 records, CC BY 4.0.
- `czcdc`: 331,549 records, CC BY-NC-SA 4.0.

The second subset is marked non-commercial. Therefore the combined dataset must **not** be treated as cleared for commercial licensing, resale, or unrestricted redistribution. Preserve attribution and license notices, keep the subsets separated in the legal-data registry, and obtain legal review before commercial use. The official Ministry API publishes anonymized decisions through a REST API, but the API page itself does not display a clear blanket commercial license.

## Data handling

- Keep source files immutable.
- Generate SHA-256 checksums after download.
- Record retrieval date, upstream revision, source URL, subset, license, and verification state.
- Import into WORLDCORE only after validation and deduplication.
- Do not commit the multi-gigabyte data files to GitHub; keep data on local storage / USB and version the downloader and metadata only.

Sources:
- https://huggingface.co/datasets/overthelex/cz-court-decisions
- https://rozhodnuti.justice.cz/opendata/
- https://github.com/MSPotevrenadata/soudnirozhonduti_api
