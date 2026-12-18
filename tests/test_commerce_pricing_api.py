from fastapi.testclient import TestClient

from worldcore.app import create_app


PASSWORD = "secure-password-long-123"


def login(client, email):
    response = client.post("/auth/register", json={
        "email": email, "display_name": email.split("@")[0], "password": PASSWORD,
    })
    assert response.status_code in {200, 201}
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_price_book_api_has_separate_global_roles_and_never_publishes_drafts(tmp_path):
    app = create_app(tmp_path / "price-api.db")
    client = TestClient(app)
    creator_headers = login(client, "price-admin@example.test")
    reviewer_headers = login(client, "price-reviewer@example.test")
    customer_headers = login(client, "price-customer@example.test")
    creator_id = client.get("/auth/me", headers=creator_headers).json()["user_id"]
    reviewer_id = client.get("/auth/me", headers=reviewer_headers).json()["user_id"]
    app.state.jurisdiction_access.seed_from_environment(admins=creator_id, reviewers=reviewer_id)

    currency = client.post(
        "/commerce/admin/currencies", headers=creator_headers,
        json={"currency_code": "EUR", "display_name": "Euro", "minor_unit": 2, "numeric_code": "978"},
    )
    assert currency.status_code == 201
    currency_version = currency.json()["version"]
    assert client.get("/commerce/currencies/EUR").status_code == 404
    currency_approval = client.post(
        f"/commerce/admin/currencies/EUR/{currency_version}/approve",
        headers=reviewer_headers,
        json={"source_reference": "ISO-4217-review-2026", "reviewed_at": "2026-01-01T00:00:00Z"},
    )
    assert currency_approval.status_code == 200
    assert client.get("/commerce/currencies/EUR").json()["minor_unit"] == 2

    payload = {
        "offering_id": "pico.intelligence", "country_code": "CZ",
        "currency_code": "EUR", "amount_minor": 1299,
        "billing_interval": "month", "effective_from": "2026-01-01T00:00:00Z",
    }
    assert client.post("/commerce/admin/prices", json=payload).status_code == 401
    assert client.post("/commerce/admin/prices", headers=customer_headers, json=payload).status_code == 403
    unreviewed_currency_price = client.post(
        "/commerce/admin/prices", headers=creator_headers,
        json={**payload, "currency_code": "GBP"},
    )
    assert unreviewed_currency_price.status_code == 409
    created = client.post("/commerce/admin/prices", headers=creator_headers, json=payload)
    assert created.status_code == 201
    price_id = created.json()["price_id"]
    subnational = client.post(
        "/commerce/admin/prices", headers=creator_headers,
        json={**payload, "jurisdiction_code": "CZ-10", "amount_minor": 1399},
    )
    assert subnational.status_code == 201
    assert subnational.json()["jurisdiction_code"] == "CZ-10"
    assert subnational.json()["version"] == 1
    public = client.get("/commerce/prices/pico.intelligence?country_code=CZ&currency_code=EUR")
    assert public.status_code == 404

    evidence = {
        "sales_evidence_ref": "sales-case-2026-1",
        "tax_evidence_ref": "tax-review-2026-1",
        "payment_evidence_ref": "provider-review-2026-1",
    }
    self_approval = client.post(
        f"/commerce/admin/prices/{price_id}/approve",
        headers=creator_headers, json=evidence,
    )
    assert self_approval.status_code == 409
    approved = client.post(
        f"/commerce/admin/prices/{price_id}/approve",
        headers=reviewer_headers, json=evidence,
    )
    assert approved.status_code == 200
    audit = client.get(
        f"/commerce/admin/prices/{price_id}/audit", headers=reviewer_headers
    )
    assert audit.status_code == 200
    assert [event["action"] for event in reversed(audit.json()["events"])] == [
        "draft_created", "price_approved"
    ]
    activation = client.post(
        f"/commerce/admin/prices/{price_id}/activate", headers=creator_headers,
    )
    assert activation.status_code == 409
    audit = client.get(
        "/commerce/admin/currencies/EUR/audit", headers=reviewer_headers
    )
    assert audit.status_code == 200
    assert [event["action"] for event in reversed(audit.json()["events"])] == [
        "draft_created", "metadata_approved"
    ]

    assert client.get("/commerce/admin/prices", headers=reviewer_headers).status_code == 200


def test_region_readiness_endpoint_is_fail_closed_for_unconfigured_country(tmp_path):
    client = TestClient(create_app(tmp_path / "region-readiness.db"))
    response = client.get("/commerce/region-readiness/CZ")
    assert response.status_code == 200
    assert response.json()["decision"] == "manual_review_required"
    assert response.json()["legal_compliance_certified"] is False
