import base64
import time

import pytest
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet

from worldcore.kernel_product.identity import IdentityStore, _totp
from worldcore.kernel_product import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = IdentityStore(
        tmp_path / "identity.sqlite3",
        encryption_key=Fernet.generate_key().decode(),
    )
    monkeypatch.setattr(server, "_identity", store)
    return TestClient(server.app)


def test_identity_api_register_login_me_logout(client):
    created = client.post("/api/identity/register", json={
        "email": "api@example.com", "password": "a sufficiently long password"
    })
    assert created.status_code == 201
    assert created.json()["role"] == "viewer"
    login = client.post("/api/identity/login", json={
        "email": "api@example.com", "password": "a sufficiently long password"
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/identity/me", headers=headers).json()["email"] == "api@example.com"
    assert client.post("/api/identity/logout", headers=headers).status_code == 204
    assert client.get("/api/identity/me", headers=headers).status_code == 401


def test_public_registration_cannot_choose_tenant_or_role(client):
    response = client.post("/api/identity/register", json={
        "email": "tenant@example.com",
        "password": "a sufficiently long password",
        "tenant_id": "victim-tenant",
        "role": "owner",
    })
    assert response.status_code == 201
    assert response.json()["role"] == "viewer"
    assert response.json()["tenant_id"] is None


def test_identity_api_recovery_codes_reset_password_and_revoke_session(client):
    client.post("/api/identity/register", json={
        "email": "recover-api@example.com", "password": "original long password"
    })
    login = client.post("/api/identity/login", json={
        "email": "recover-api@example.com", "password": "original long password"
    }).json()
    headers = {"Authorization": "Bearer " + login["access_token"]}
    codes = client.post("/api/identity/recovery/codes", headers=headers).json()["recovery_codes"]
    reset = client.post("/api/identity/recovery/reset", json={
        "email": "recover-api@example.com",
        "recovery_code": codes[0],
        "new_password": "replacement long password",
    })
    assert reset.status_code == 204
    assert client.get("/api/identity/me", headers=headers).status_code == 401
    assert client.post("/api/identity/login", json={
        "email": "recover-api@example.com", "password": "replacement long password"
    }).status_code == 200


def test_identity_api_mfa_enrollment_and_confirmation(client, monkeypatch):
    client.post("/api/identity/register", json={
        "email": "mfa-api@example.com", "password": "a sufficiently long password"
    })
    login = client.post("/api/identity/login", json={
        "email": "mfa-api@example.com", "password": "a sufficiently long password"
    }).json()
    headers = {"Authorization": "Bearer " + login["access_token"]}
    enrollment = client.post("/api/identity/mfa/enroll", headers=headers)
    assert enrollment.status_code == 200
    assert enrollment.json()["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post("/api/identity/mfa/confirm", headers=headers, json={"code": "abcdef"}).status_code == 400
    secret_text = enrollment.json()["secret"]
    secret = base64.b32decode(secret_text + "=" * ((8 - len(secret_text) % 8) % 8))
    counter = int(time.time() // 30)
    confirmed = client.post(
        "/api/identity/mfa/confirm", headers=headers, json={"code": _totp(secret, counter)}
    )
    assert confirmed.status_code == 204
    next_counter = counter + 1
    monkeypatch.setattr("worldcore.kernel_product.identity.time.time", lambda: next_counter * 30 + 1)
    mfa_login = client.post("/api/identity/login", json={
        "email": "mfa-api@example.com",
        "password": "a sufficiently long password",
        "mfa_code": _totp(secret, next_counter),
    })
    assert mfa_login.status_code == 200


def test_api_bootstraps_owner_once_and_enforces_session_role_changes(client, monkeypatch):
    secret = "local-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    user = client.post("/api/identity/register", json={
        "email": "member@example.com", "password": "a sufficiently long password"
    }).json()
    bootstrap = client.post("/api/identity/bootstrap-owner", json={
        "email": "owner@example.com",
        "password": "owner password sufficiently long",
        "bootstrap_token": secret,
    })
    assert bootstrap.status_code == 201
    owner_token = client.post("/api/identity/login", json={
        "email": "owner@example.com", "password": "owner password sufficiently long"
    }).json()["access_token"]
    changed = client.put(
        f"/api/identity/users/{user['user_id']}/role",
        headers={"Authorization": "Bearer " + owner_token},
        json={"role": "operator"},
    )
    assert changed.status_code == 204
    audit = client.get("/api/identity/audit", headers={"Authorization": "Bearer " + owner_token})
    assert audit.status_code == 200
    assert any(event["action"] == "authorization.role_changed" for event in audit.json()["entries"])
    assert client.post("/api/identity/bootstrap-owner", json={
        "email": "second-owner@example.com",
        "password": "another sufficiently long password",
        "bootstrap_token": secret,
    }).status_code == 403


def test_global_identity_audit_is_owner_only_and_verifies_chain(client, monkeypatch):
    secret = "audit-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    client.post("/api/identity/bootstrap-owner", json={
        "email": "audit-owner@example.com",
        "password": "owner password sufficiently long",
        "bootstrap_token": secret,
    })
    owner_token = client.post("/api/identity/login", json={
        "email": "audit-owner@example.com", "password": "owner password sufficiently long"
    }).json()["access_token"]
    owner_headers = {"Authorization": "Bearer " + owner_token}
    audit = client.get("/api/identity/audit", headers=owner_headers)
    assert audit.status_code == 200
    assert audit.json()["integrity"] == "valid"
    viewer = client.post("/api/identity/register", json={
        "email": "audit-viewer@example.com", "password": "a sufficiently long password"
    }).json()
    viewer_token = client.post("/api/identity/login", json={
        "email": viewer["email"], "password": "a sufficiently long password"
    }).json()["access_token"]
    assert client.get("/api/identity/audit", headers={
        "Authorization": "Bearer " + viewer_token
    }).status_code == 403


def test_api_lists_sessions_and_revokes_other_sessions(client):
    client.post("/api/identity/register", json={
        "email": "sessions-api@example.com", "password": "a sufficiently long password"
    })
    first = client.post("/api/identity/login", json={
        "email": "sessions-api@example.com", "password": "a sufficiently long password"
    }).json()["access_token"]
    client.post("/api/identity/login", json={
        "email": "sessions-api@example.com", "password": "a sufficiently long password"
    })
    headers = {"Authorization": "Bearer " + first}
    assert len(client.get("/api/identity/sessions", headers=headers).json()["sessions"]) == 2
    revoked = client.post("/api/identity/sessions/revoke-others", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] == 1
    assert client.get("/api/identity/me", headers=headers).status_code == 200


def test_tenant_api_and_kernel_workers_are_scoped_to_membership(client, monkeypatch, tmp_path):
    import sqlite3
    from worldcore.kernel_product.service import KernelProduct

    secret = "tenant-api-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    client.post("/api/identity/bootstrap-owner", json={
        "email": "tenant-api-owner@example.com",
        "password": "owner password sufficiently long",
        "bootstrap_token": secret,
    })
    owner_token = client.post("/api/identity/login", json={
        "email": "tenant-api-owner@example.com",
        "password": "owner password sufficiently long",
    }).json()["access_token"]
    owner_headers = {"Authorization": "Bearer " + owner_token}
    member = client.post("/api/identity/register", json={
        "email": "tenant-api-member@example.com",
        "password": "member password sufficiently long",
    }).json()
    workspace = client.post(
        "/api/tenants", headers=owner_headers, json={"name": "Operations"}
    ).json()
    assert workspace["tenant_id"].startswith("ten_")
    assigned = client.put(
        f"/api/tenants/members/{member['user_id']}",
        headers=owner_headers,
        json={"tenant_id": workspace["tenant_id"]},
    )
    assert assigned.status_code == 204
    member_token = client.post("/api/identity/login", json={
        "email": "tenant-api-member@example.com",
        "password": "member password sufficiently long",
    }).json()["access_token"]
    member_headers = {"Authorization": "Bearer " + member_token}
    assert client.get("/api/tenants", headers=member_headers).json()["tenants"][0]["tenant_id"] == workspace["tenant_id"]

    kernel_db = tmp_path / "kernel-tenant.db"
    with sqlite3.connect(kernel_db) as connection:
        connection.execute(
            "CREATE TABLE kernel_executions (execution_id TEXT, tenant_id TEXT NOT NULL, "
            "module_id TEXT, status TEXT, created_at TEXT, priority INTEGER)"
        )
        connection.executemany("INSERT INTO kernel_executions VALUES (?,?,?,?,?,?)", [
            ("mine", workspace["tenant_id"], "module.mine", "queued", "2026-01-01", 1),
            ("other", "tenant-other", "module.other", "running", "2026-01-02", 2),
        ])
        connection.execute(
            "CREATE TABLE kernel_audit_log (audit_seq INTEGER, tenant_id TEXT NOT NULL, "
            "actor_id TEXT, action TEXT, payload TEXT, occurred_at TEXT)"
        )
        connection.execute(
            "INSERT INTO kernel_audit_log VALUES (1,?,?,?, '{}', '2026-01-01')",
            (workspace["tenant_id"], "member", "tenant.action"),
        )
    monkeypatch.setattr(server, "_product", KernelProduct(database_path=kernel_db))
    workers = client.get("/api/kernel/workers", headers=member_headers)
    assert workers.status_code == 200
    assert [row["execution_id"] for row in workers.json()["records"]] == ["mine"]
    audit = client.get("/api/kernel/audit", headers=member_headers)
    assert audit.status_code == 200
    assert audit.json()["records"][0]["tenant_id"] == workspace["tenant_id"]


def test_module_access_api_requires_an_explicit_grant(client, monkeypatch, tmp_path):
    import sqlite3
    from worldcore.kernel_product.service import KernelProduct

    secret = "module-grant-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    client.post("/api/identity/bootstrap-owner", json={
        "email": "owner-modules@example.com",
        "password": "owner password sufficiently long",
        "bootstrap_token": secret,
    })
    owner = client.post("/api/identity/login", json={
        "email": "owner-modules@example.com",
        "password": "owner password sufficiently long",
    }).json()["access_token"]
    member = client.post("/api/identity/register", json={
        "email": "member-modules@example.com",
        "password": "member password sufficiently long",
    }).json()
    workspace = client.post("/api/tenants", headers={"Authorization": "Bearer " + owner}, json={
        "name": "Module Workspace"
    }).json()
    assert client.put(
        "/api/tenants/members/" + member["user_id"],
        headers={"Authorization": "Bearer " + owner},
        json={"tenant_id": workspace["tenant_id"]},
    ).status_code == 204
    token = client.post("/api/identity/login", json={
        "email": "member-modules@example.com",
        "password": "member password sufficiently long",
    }).json()["access_token"]
    db_path = tmp_path / "modules.db"
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE kernel_modules (module_id TEXT, version TEXT, state TEXT, dependencies TEXT)")
        db.execute("INSERT INTO kernel_modules VALUES ('alpha.core','1','enabled','[]')")
    monkeypatch.setattr(server, "_product", KernelProduct(database_path=db_path))
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/kernel/modules", headers=headers).json()["modules"] == []
    grant = client.put(
        "/api/identity/users/" + member["user_id"] + "/modules/alpha.core",
        headers={"Authorization": "Bearer " + owner},
        json={"permission": "operate"},
    )
    assert grant.status_code == 204
    visible = client.get("/api/kernel/modules", headers=headers)
    assert [item["module_id"] for item in visible.json()["modules"]] == ["alpha.core"]


def test_kernel_worker_and_audit_endpoints_deny_users_without_tenant(client):
    client.post("/api/identity/register", json={
        "email": "no-tenant@example.com",
        "password": "a sufficiently long password",
    })
    token = client.post("/api/identity/login", json={
        "email": "no-tenant@example.com",
        "password": "a sufficiently long password",
    }).json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/kernel/workers", headers=headers).status_code == 403
    assert client.get("/api/kernel/audit", headers=headers).status_code == 403
