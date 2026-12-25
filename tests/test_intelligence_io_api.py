from fastapi.testclient import TestClient

from worldcore.app import create_app


def account(client: TestClient, email: str = "intel@example.com") -> dict[str, str]:
    created = client.post("/auth/register", json={
        "email": email,
        "display_name": "Intelligence User",
        "password": "secure-password-long-123",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": email,
        "password": "secure-password-long-123",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_csv_import_requires_consent_and_exposes_source_history_and_export(tmp_path):
    client = TestClient(create_app(tmp_path / "csv.sqlite"))
    headers = account(client)
    csv_text = "kind,name,description,tags\ncompany,Northstar,Robotics maker,robotics|eu"
    denied = client.post("/intelligence/import/csv", headers=headers, json={
        "source_id": "partner-csv", "csv_text": csv_text, "consent_confirmed": False
    })
    assert denied.status_code == 403
    imported = client.post("/intelligence/import/csv", headers=headers, json={
        "source_id": "partner-csv", "csv_text": csv_text, "consent_confirmed": True
    })
    assert imported.status_code == 201
    assert imported.json()["imported_count"] == 1
    assert client.get("/intelligence/sources", headers=headers).json()["sources"][0]["source_id"] == "partner-csv"
    assert client.get("/intelligence/imports", headers=headers).json()["imports"][0]["row_count"] == 1
    history = client.get("/intelligence/imports", headers=headers).json()["imports"]
    assert history[0]["status"] == "completed"
    assert history[0]["source_id"] == "partner-csv"
    exported = client.get("/intelligence/export.csv", headers=headers)
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "Northstar" in exported.text


def test_csv_import_rejects_invalid_csv_and_empty_rows(tmp_path):
    client = TestClient(create_app(tmp_path / "csv.sqlite"))
    headers = account(client)
    invalid = client.post("/intelligence/import/csv", headers=headers, json={
        "source_id": "source", "csv_text": "name\nMissing kind", "consent_confirmed": True
    })
    assert invalid.status_code == 422
    empty = client.post("/intelligence/import/csv", headers=headers, json={
        "source_id": "source", "csv_text": "kind,name\n", "consent_confirmed": True
    })
    assert empty.status_code == 422


def test_csv_import_endpoint_reports_duplicate_rows_on_reimport(tmp_path):
    client = TestClient(create_app(tmp_path / "duplicate.sqlite"))
    headers = account(client)
    payload = {
        "source_id": "registry-a",
        "csv_text": "kind,name\ncompany,Northstar",
        "consent_confirmed": True,
    }
    first = client.post("/intelligence/import/csv", headers=headers, json=payload)
    second = client.post("/intelligence/import/csv", headers=headers, json=payload)
    assert first.status_code == 201
    assert first.json()["imported_count"] == 1
    assert first.json()["skipped_duplicates"] == 0
    assert second.status_code == 201
    assert second.json()["imported_count"] == 0
    assert second.json()["skipped_duplicates"] == 1
    assert len(client.get("/intelligence/records?kind=company", headers=headers).json()["records"]) == 1


def test_csv_sources_and_imports_are_isolated_between_accounts(tmp_path):
    client = TestClient(create_app(tmp_path / "isolated.csv.sqlite"))
    first = account(client, "first@example.com")
    second = account(client, "second@example.com")
    payload = {
        "source_id": "registry-a",
        "csv_text": "kind,name\ncompany,Private Company",
        "consent_confirmed": True,
    }
    assert client.post("/intelligence/import/csv", headers=first, json=payload).status_code == 201
    assert client.get("/intelligence/sources", headers=second).json()["sources"] == []
    assert client.get("/intelligence/imports", headers=second).json()["imports"] == []
    assert client.get("/intelligence/export.csv", headers=second).text.count("Private Company") == 0
