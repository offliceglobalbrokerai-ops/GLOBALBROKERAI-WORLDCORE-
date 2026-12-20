#!/usr/bin/env bash
set -Eeuo pipefail

REPO_ID="overthelex/cz-court-decisions"
DEFAULT_DIR="${HOME}/GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/cz-court-decisions"
DEST="${1:-$DEFAULT_DIR}"

echo "Dataset: $REPO_ID"
echo "Cilova slozka: $DEST"
echo "Ocekavany objem podle karty datasetu: priblizne 2.05 GB (muze se zmenit)."
mkdir -p "$DEST"

python -m pip install --upgrade huggingface_hub

export JUDIKATURA_DEST="$DEST"
python - <<'PY'
import os
from huggingface_hub import snapshot_download

path = snapshot_download(
    repo_id="overthelex/cz-court-decisions",
    repo_type="dataset",
    local_dir=os.environ["JUDIKATURA_DEST"],
)
print(f"Stazeno do: {path}")
PY

cat > "$DEST/GLOBALBROKERAI_SOURCE_AND_LICENSE.txt" <<'EOF'
Dataset: overthelex/cz-court-decisions
Source: https://huggingface.co/datasets/overthelex/cz-court-decisions
Retrieved by GLOBALBROKERAI local downloader.
Dataset card reports 871,171 decisions and approximately 2.05 GB; verify current file inventory and row counts after download.

IMPORTANT LICENSING SPLIT (as stated by the dataset card):
- justice subset: 539,622 records; CC BY 4.0; attribution required.
- czcdc subset: 331,549 records; CC BY-NC-SA 4.0; non-commercial restriction and share-alike.
Do not use the full combined dataset commercially or redistribute it as one unrestricted package.
Keep source attribution, original license notices, file hashes and retrieval date.
Check the current dataset card and upstream source terms before deployment.
EOF

echo
echo "Download finished. Verify the files and licenses before importing into WORLDCORE."
