from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_csv_import_requires_consent_and_exposes_source_history_and_export(tmp_path):
    client = TestClient(create_app(tmp_path / "csv.sqlite"))
    csv_text = "kind,name,description,tags\ncompany,Northstar,Robotics maker,robotics,eu"
    denied = client.post("/intelligence/import/csv", json={
        "source_id": "partner-csv", "csv_text": csv_text, "consent_confirmed": False
    })
    assert denied.status_code == 403
    imported = client.post("/intelligence/import/csv", json={
        "source_id": "partner-csv",
        "csv_text": "kind,name,description,tags\ncompany,Northstar,Robotics maker,robotics|eu",
        "consent_confirmed": True
    })
    assert imported.status_code == 201
    assert imported.json()["imported_count"] == 1
    assert client.get("/intelligence/sources").json()["sources"][0]["source_id"] == "partner-csv"
    assert client.get("/intelligence/imports").json()["imports"][0]["row_count"] == 1
    exported = client.get("/intelligence/export.csv")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "Northstar" in exported.text


def test_csv_import_rejects_invalid_csv_and_empty_rows(tmp_path):
    client = TestClient(create_app(tmp_path / "csv.sqlite"))
    invalid = client.post("/intelligence/import/csv", json={
        "source_id": "source", "csv_text": "name\nMissing kind", "consent_confirmed": True
    })
    assert invalid.status_code == 422
    empty = client.post("/intelligence/import/csv", json={
        "source_id": "source", "csv_text": "kind,name\n", "consent_confirmed": True
    })
    assert empty.status_code == 422


def test_csv_import_endpoint_reports_duplicate_rows_on_reimport(tmp_path):
    client = TestClient(create_app(tmp_path / "duplicate.sqlite"))
    payload = {
        "source_id": "registry-a",
        "csv_text": "kind,name\\ncompany,Northstar",
        "consent_confirmed": True,
    }

    first = client.post("/intelligence/import/csv", json=payload)
    second = client.post("/intelligence/import/csv", json=payload)

    assert first.status_code == 201
    assert first.json()["imported_count"] == 1
    assert first.json()["skipped_duplicates"] == 0
    assert second.status_code == 201
    assert second.json()["imported_count"] == 0
    assert second.json()["skipped_duplicates"] == 1
    assert len(client.get("/intelligence/records?kind=company").json()["records"]) == 1
