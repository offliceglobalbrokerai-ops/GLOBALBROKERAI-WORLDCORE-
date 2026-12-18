from worldcore.commerce_accounts import CommerceAccountStore


def test_person_and_business_profiles_are_separate(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    person = store.create_account(principal_type="person", principal_id="user-1")
    business = store.create_account(principal_type="business", principal_id="org-1")
    assert person["customer_id"] != business["customer_id"]
    assert store.get_by_principal("person", "user-1")["customer_id"] == person["customer_id"]
    assert store.get_by_principal("business", "org-1")["customer_id"] == business["customer_id"]


def test_duplicate_principal_is_rejected(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    store.create_account(principal_type="person", principal_id="user-1")
    try:
        store.create_account(principal_type="person", principal_id="user-1")
    except ValueError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("Duplicate commercial identity must be rejected")


def test_global_preferences_are_normalized_and_updated(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    account = store.create_account(
        principal_type="business", principal_id="org-1",
        country_code="cz", preferred_locale="cs-CZ",
        currency_code="czk", billing_email="billing@example.test",
    )
    assert account["country_code"] == "CZ"
    assert account["currency_code"] == "CZK"
    updated = store.update_preferences(account["customer_id"], currency_code="EUR")
    assert updated["currency_code"] == "EUR"
    assert updated["principal_id"] == "org-1"


def test_invalid_region_fields_are_rejected(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    for fields in (
        {"country_code": "CZE"},
        {"preferred_locale": "not a locale"},
        {"currency_code": "EURO"},
    ):
        try:
            store.create_account(
                principal_type="person", principal_id="user-" + str(len(fields)),
                **fields,
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid fields accepted: {fields}")


def test_unknown_principal_type_and_empty_id_are_rejected(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    for kind, identifier in (("platform", "p-1"), ("person", "  ")):
        try:
            store.create_account(principal_type=kind, principal_id=identifier)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid principal must be rejected")


def test_store_does_not_create_payment_or_tax_identifier_fields(tmp_path):
    store = CommerceAccountStore(tmp_path / "commerce.db")
    account = store.create_account(principal_type="person", principal_id="user-1")
    assert "payment_method" not in account
    assert "tax_id" not in account

def test_in_memory_database_persists_across_connections():
    store = CommerceAccountStore(":memory:")
    account = store.create_account(principal_type="person", principal_id="memory-user")
    assert store.get_by_principal("person", "memory-user")["customer_id"] == account["customer_id"]
    updated = store.update_preferences(account["customer_id"], currency_code="EUR")
    assert updated["currency_code"] == "EUR"
