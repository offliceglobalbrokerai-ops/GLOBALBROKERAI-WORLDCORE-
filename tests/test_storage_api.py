from fastapi.testclient import TestClient

from worldcore.app import create_app


def setup_client(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_STORAGE_ROOT", str(tmp_path / "objects"))
    monkeypatch.setenv("WORLDCORE_STORAGE_MAX_OBJECT_BYTES", "4096")
    client = TestClient(create_app(tmp_path / "storage-api.sqlite3"))
    registered = client.post("/auth/register", json={
        "email": "storage-owner@example.com",
        "display_name": "Storage Owner",
        "password": "long-password-for-storage-tests",
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", json={
        "email": "storage-owner@example.com",
        "password": "long-password-for-storage-tests",
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def create_org(client, name):
    response = client.post("/organizations", json={"name": name})
    assert response.status_code == 201
    return response.json()["organization_id"]


def test_storage_api_upload_list_download_delete(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "Storage Test Org")
    payload = b"storage api content"

    created = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=payload,
        headers={
            "X-File-Name": "notes.txt",
            "Content-Type": "text/plain; charset=utf-8",
            "X-Data-Classification": "confidential",
        },
    )
    assert created.status_code == 201
    object_id = created.json()["object_id"]

    listed = client.get(f"/organizations/{organization_id}/storage/objects")
    assert listed.status_code == 200
    assert [item["object_id"] for item in listed.json()["objects"]] == [object_id]

    downloaded = client.get(
        f"/organizations/{organization_id}/storage/objects/{object_id}"
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"storage api content"

    deleted = client.delete(
        f"/organizations/{organization_id}/storage/objects/{object_id}"
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_storage_api_cannot_read_object_through_another_tenant(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_a = create_org(client, "Storage Org A")
    organization_b = create_org(client, "Storage Org B")
    created = client.post(
        f"/organizations/{organization_b}/storage/objects",
        content=b"private tenant bytes",
        headers={"X-File-Name": "private.txt", "Content-Type": "text/plain"},
    )
    assert created.status_code == 201
    object_id = created.json()["object_id"]

    denied = client.get(
        f"/organizations/{organization_a}/storage/objects/{object_id}"
    )
    assert denied.status_code == 404


def test_storage_api_rejects_missing_filename_header(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "Storage Missing Filename")
    response = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=b"some bytes",
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 422


def test_storage_api_rejects_oversized_stream(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "Storage Oversized")
    response = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=b"x" * 4097,
        headers={"X-File-Name": "large.bin", "Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 413



def test_storage_api_replace_uses_compare_and_swap_version(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "Storage Replace")
    created = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=b"original version",
        headers={"X-File-Name": "version.txt", "Content-Type": "text/plain"},
    )
    assert created.status_code == 201
    object_id = created.json()["object_id"]
    original_digest = created.json()["sha256"]

    replaced = client.put(
        f"/organizations/{organization_id}/storage/objects/{object_id}",
        content=b"replacement version",
        headers={
            "If-Match": f'"{original_digest}"',
            "X-File-Name": "version-2.txt",
            "Content-Type": "text/plain",
        },
    )
    assert replaced.status_code == 200
    assert replaced.json()["sha256"] != original_digest

    downloaded = client.get(
        f"/organizations/{organization_id}/storage/objects/{object_id}"
    )
    assert downloaded.content == b"replacement version"

    stale = client.put(
        f"/organizations/{organization_id}/storage/objects/{object_id}",
        content=b"stale overwrite",
        headers={
            "If-Match": f'"{original_digest}"',
            "X-File-Name": "stale.txt",
            "Content-Type": "text/plain",
        },
    )
    assert stale.status_code == 404
    assert client.get(
        f"/organizations/{organization_id}/storage/objects/{object_id}"
    ).content == b"replacement version"

def test_storage_api_streaming_download_returns_safe_filename_and_etag(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "Storage Streaming Download")
    payload = b"streamed response body" * 1000
    created = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=payload,
        headers={
            "X-File-Name": "report červený.txt",
            "Content-Type": "text/plain; charset=utf-8",
        },
    )
    assert created.status_code == 201
    object_id = created.json()["object_id"]

    response = client.get(
        f"/organizations/{organization_id}/storage/objects/{object_id}"
    )
    assert response.status_code == 200
    assert response.content == payload
    assert response.headers["content-length"] == str(len(payload))
    assert response.headers["etag"] == f'"{created.json()["sha256"]}"'
    assert "filename*=UTF-8''report%20%C4%8Derven%C3%BD.txt" in response.headers["content-disposition"]
    assert response.headers["x-content-type-options"] == "nosniff"



def test_storage_acl_api_rejects_non_member_grantee(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    organization_id = create_org(client, "ACL Grant Boundary")
    created = client.post(
        f"/organizations/{organization_id}/storage/objects",
        content=b"private",
        headers={"X-File-Name": "private.txt", "Content-Type": "text/plain"},
    )
    assert created.status_code == 201
    response = client.post(
        f"/organizations/{organization_id}/storage/objects/{created.json()['object_id']}/permissions",
        json={"principal_id": "not-a-member", "permission": "read"},
    )
    assert response.status_code == 403
