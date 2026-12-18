"""Authenticated, customer-scoped pre-release commerce enquiry API tests."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def login(client, email):
    registered = client.post("/auth/register", json={
        "email": email, "display_name": email.split("@")[0],
        "password": PASSWORD,
    })
    assert registered.status_code in {200, 201}
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def create_customer(client, headers):
    response = client.post("/commerce/account", headers=headers, json={"country_code": "CZ"})
    assert response.status_code == 201
    return response.json()


def test_customer_can_submit_and_list_non_binding_enquiries(tmp_path):
    client = TestClient(create_app(tmp_path / "enquiries.sqlite3"))
    headers = login(client, "buyer@example.com")
    customer = create_customer(client, headers)

    created = client.post("/commerce/enquiries", headers=headers, json={
        "offering_id": "pico.intelligence",
        "message": "Please contact me when this planned service is available.",
        "customer_id": "forged-customer-id",
    })
    assert created.status_code == 201
    assert created.json()["customer_id"] == customer["customer_id"]
    assert created.json()["customer_id"] != "forged-customer-id"
    assert created.json()["status"] == "open"

    listed = client.get("/commerce/enquiries", headers=headers)
    assert listed.status_code == 200
    assert [row["enquiry_id"] for row in listed.json()["enquiries"]] == [created.json()["enquiry_id"]]

    detail = client.get("/commerce/enquiries/" + created.json()["enquiry_id"], headers=headers)
    assert detail.status_code == 200


def test_enquiry_api_requires_session_and_customer_profile(tmp_path):
    client = TestClient(create_app(tmp_path / "enquiries-auth.sqlite3"))
    assert client.post("/commerce/enquiries", json={"offering_id": "pico.intelligence"}).status_code == 401

    headers = login(client, "profile@example.com")
    response = client.post("/commerce/enquiries", headers=headers, json={
        "offering_id": "pico.intelligence",
    })
    assert response.status_code == 409


def test_enquiry_cannot_be_read_by_another_customer(tmp_path):
    client = TestClient(create_app(tmp_path / "enquiries-isolation.sqlite3"))
    owner_headers = login(client, "owner@example.com")
    other_headers = login(client, "other@example.com")
    create_customer(client, owner_headers)
    create_customer(client, other_headers)

    created = client.post("/commerce/enquiries", headers=owner_headers, json={
        "offering_id": "workspace.business",
    })
    assert created.status_code == 201

    hidden = client.get(
        "/commerce/enquiries/" + created.json()["enquiry_id"],
        headers=other_headers,
    )
    assert hidden.status_code == 404


def test_enquiry_api_rejects_free_core_and_unknown_offerings(tmp_path):
    client = TestClient(create_app(tmp_path / "enquiries-validation.sqlite3"))
    headers = login(client, "validation@example.com")
    create_customer(client, headers)

    free = client.post("/commerce/enquiries", headers=headers, json={
        "offering_id": "worldcore.free",
    })
    unknown = client.post("/commerce/enquiries", headers=headers, json={
        "offering_id": "not.a.real.offering",
    })
    assert free.status_code == 422
    assert unknown.status_code == 404


def test_business_enquiries_are_scoped_to_authorized_organization(tmp_path):
    client = TestClient(create_app(tmp_path / "business-enquiries.sqlite3"))
    owner_headers = login(client, "business-owner@example.com")
    outsider_headers = login(client, "business-outsider@example.com")
    viewer_headers = login(client, "business-viewer@example.com")

    organization = client.post(
        "/organizations", headers=owner_headers, json={"name": "Acme"}
    )
    assert organization.status_code == 201
    organization_id = organization.json()["organization_id"]

    invitation = client.post(
        f"/organizations/{organization_id}/invitations",
        headers=owner_headers,
        json={"email": "business-viewer@example.com", "role": "viewer"},
    )
    assert invitation.status_code == 201
    accepted = client.post(
        "/organizations/invitations/accept",
        headers=viewer_headers,
        json={"token": invitation.json()["invitation_token"]},
    )
    assert accepted.status_code == 200

    profile = client.post(
        f"/organizations/{organization_id}/commerce-account",
        headers=owner_headers,
        json={"country_code": "CZ", "currency_code": "EUR"},
    )
    assert profile.status_code == 201

    created = client.post(
        f"/organizations/{organization_id}/commerce-enquiries",
        headers=owner_headers,
        json={"offering_id": "integration.api", "message": "Discuss API access."},
    )
    assert created.status_code == 201

    listed = client.get(
        f"/organizations/{organization_id}/commerce-enquiries",
        headers=owner_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["enquiries"][0]["enquiry_id"] == created.json()["enquiry_id"]
    viewer_list = client.get(
        f"/organizations/{organization_id}/commerce-enquiries",
        headers=viewer_headers,
    )
    assert viewer_list.status_code == 200
    viewer_create = client.post(
        f"/organizations/{organization_id}/commerce-enquiries",
        headers=viewer_headers,
        json={"offering_id": "pico.intelligence"},
    )
    assert viewer_create.status_code == 403

    denied = client.get(
        f"/organizations/{organization_id}/commerce-enquiries",
        headers=outsider_headers,
    )
    assert denied.status_code == 403


def test_shared_memory_stores_keep_data_across_connections():
    from worldcore.commerce_accounts import CommerceAccountStore
    from worldcore.commerce_enquiries import CommerceEnquiryStore

    accounts = CommerceAccountStore(":memory:")
    enquiries = CommerceEnquiryStore(":memory:")
    customer = accounts.create_account(principal_type="person", principal_id="memory-user")
    enquiry = enquiries.create(
        customer_id=customer["customer_id"], offering_id="pico.intelligence"
    )
    assert accounts.get_by_principal("person", "memory-user")["customer_id"] == customer["customer_id"]
    assert enquiries.get(
        enquiry["enquiry_id"], customer_id=customer["customer_id"]
    )["enquiry_id"] == enquiry["enquiry_id"]


def test_commerce_admin_api_requires_global_admin_and_records_status_audit(tmp_path):
    app = create_app(tmp_path / "commerce-admin.sqlite3")
    client = TestClient(app)
    admin_headers = login(client, "global-admin@example.com")
    customer_headers = login(client, "customer-admin-test@example.com")
    admin_me = client.get("/auth/me", headers=admin_headers).json()
    app.state.jurisdiction_access.seed_from_environment(admins=admin_me["user_id"])
    customer = create_customer(client, customer_headers)
    created = client.post("/commerce/enquiries", headers=customer_headers, json={"offering_id": "pico.intelligence"})
    assert created.status_code == 201
    enquiry_id = created.json()["enquiry_id"]
    assert client.get("/commerce/admin/enquiries").status_code == 401
    assert client.get("/commerce/admin/enquiries", headers=customer_headers).status_code == 403
    listed = client.get("/commerce/admin/enquiries", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["enquiries"][0]["customer_id"] == customer["customer_id"]
    changed = client.patch(f"/commerce/admin/enquiries/{enquiry_id}/status", headers=admin_headers, json={"status": "qualified"})
    assert changed.status_code == 200
    assert changed.json()["status"] == "qualified"
    audit = client.get(f"/commerce/admin/enquiries/{enquiry_id}/audit", headers=admin_headers)
    assert audit.status_code == 200
    assert len(audit.json()["events"]) == 1
    assert audit.json()["events"][0]["actor_id"] == admin_me["user_id"]
    invalid = client.patch(f"/commerce/admin/enquiries/{enquiry_id}/status", headers=admin_headers, json={"status": "paid"})
    assert invalid.status_code == 422
