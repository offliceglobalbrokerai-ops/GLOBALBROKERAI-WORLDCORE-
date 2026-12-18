import pytest

from worldcore.auth.store import AuthStore
from worldcore.commerce_accounts import CommerceAccountStore
from worldcore.jurisdiction_access import JurisdictionAccessControl


def test_auth_store_memory_database_survives_between_connections():
    store = AuthStore(":memory:")
    user = store.create_user(
        email="memory@example.test",
        display_name="Memory User",
        password_hash="test-hash",
    )
    assert store.get_user(user["user_id"])["email"] == "memory@example.test"
    assert store.get_user_by_email("MEMORY@example.test")["user_id"] == user["user_id"]
    store.close()
    with pytest.raises(RuntimeError, match="closed"):
        store.get_user(user["user_id"])


def test_commerce_store_memory_database_survives_between_connections():
    store = CommerceAccountStore(":memory:")
    account = store.create_account(
        principal_type="person",
        principal_id="memory-user",
        country_code="cz",
    )
    assert store.get_by_principal("person", "memory-user")["customer_id"] == account["customer_id"]
    store.close()
    with pytest.raises(RuntimeError, match="closed"):
        store.get_by_principal("person", "memory-user")


def test_jurisdiction_store_memory_database_survives_between_connections():
    auth_store = AuthStore(":memory:")
    admin = auth_store.create_user(
        email="admin@example.test",
        display_name="Admin",
        password_hash="test-hash",
    )
    reviewer = auth_store.create_user(
        email="reviewer@example.test",
        display_name="Reviewer",
        password_hash="test-hash",
    )
    access = JurisdictionAccessControl(":memory:", auth_store)
    assert access.seed_from_environment(admins=admin["user_id"]) == {
        "global_admin": 1,
        "reviewer": 0,
    }
    granted = access.grant(
        actor_id=admin["user_id"],
        subject_user_id=reviewer["user_id"],
        role="reviewer",
    )
    assert granted["role"] == "reviewer"
    assert access.role(reviewer["user_id"]) == "reviewer"
    access.close()
    with pytest.raises(RuntimeError, match="closed"):
        access.role(reviewer["user_id"])
