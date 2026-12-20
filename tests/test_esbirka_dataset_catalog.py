import json
from pathlib import Path


def test_esbirka_dataset_catalog_covers_all_43_sections():
    path = Path("docs/CZ_LEGAL_2027/ESBIRKA_DATASET_CATALOG.json")
    catalog = json.loads(path.read_text(encoding="utf-8"))
    datasets = catalog["datasets"]
    assert catalog["dataset_count_documented"] == 43
    assert len(datasets) == 43
    assert [item["dataset_number"] for item in datasets] == list(range(1, 44))


def test_catalog_does_not_claim_download_or_import_completion():
    catalog = json.loads(
        Path("docs/CZ_LEGAL_2027/ESBIRKA_DATASET_CATALOG.json").read_text(encoding="utf-8")
    )
    assert all(item["downloaded"] is False for item in catalog["datasets"])
    assert all(item["imported"] is False for item in catalog["datasets"])
    assert all(item["identifier_reconciled"] is False for item in catalog["datasets"])
