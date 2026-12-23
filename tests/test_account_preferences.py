from __future__ import annotations

import pytest

from worldcore.account_preferences import AccountPreferences
from worldcore.auth import AuthService


def _user(database):
    auth = AuthService(str(database))
    return auth.register(
        email="preferences@example.com",
        display_name="Preferences",
        password="a-long-secure-password",
    )


def test_account_preferences_default_and_persisted_localization(tmp_path):
    database = tmp_path / "preferences.sqlite3"
    user = _user(database)
    preferences = AccountPreferences(database)

    default = preferences.get(user["user_id"])
    assert default["language"] == "en"
    assert default["country_code"] is None
    assert default["currency_code"] is None
    assert default["time_zone"] == "UTC"
    assert default["customer_type"] == "consumer"
    assert default["customized"] is False

    saved = preferences.update(user["user_id"], {
        "language": "cs-CZ",
        "country_code": "cz",
        "currency_code": "czk",
        "time_zone": "Europe/Prague",
        "customer_type": "entrepreneur",
    })
    assert saved["language"] == "cs-CZ"
    assert saved["country_code"] == "CZ"
    assert saved["country_name"] == "Czechia"
    assert saved["currency_code"] == "CZK"
    assert saved["time_zone"] == "Europe/Prague"
    assert saved["customer_type"] == "entrepreneur"
    assert saved["customized"] is True


@pytest.mark.parametrize("updates", [
    {"language": "not a locale"},
    {"country_code": "ZZ"},
    {"currency_code": "EURO"},
    {"time_zone": "Not/A_Real_Zone"},
    {"customer_type": "unknown-segment"},
    {"unexpected": "field"},
])
def test_account_preferences_reject_invalid_values(tmp_path, updates):
    database = tmp_path / "invalid-preferences.sqlite3"
    user = _user(database)
    preferences = AccountPreferences(database)
    with pytest.raises(ValueError):
        preferences.update(user["user_id"], updates)


def test_country_options_are_reference_data_not_market_activation(tmp_path):
    database = tmp_path / "preference-options.sqlite3"
    user = _user(database)
    options = AccountPreferences(database).options()
    countries = {item["country_code"]: item for item in options["countries"]}
    assert len(countries) == 249
    assert countries["CZ"]["country_name"] == "Czechia"
    assert countries["CZ"]["market_status"] == "unverified"
    assert "does not enable payments" in options["currency_preference_note"]


def test_preferences_are_isolated_between_accounts(tmp_path):
    database = tmp_path / "preference-isolation.sqlite3"
    first = _user(database)
    auth = AuthService(str(database))
    second = auth.register(
        email="second-preferences@example.com",
        display_name="Second",
        password="another-long-secure-password",
    )
    preferences = AccountPreferences(database)
    preferences.update(first["user_id"], {"language": "cs-CZ", "country_code": "CZ"})
    assert preferences.get(second["user_id"])["language"] == "en"
    assert preferences.get(second["user_id"])["country_code"] is None


def test_concurrent_partial_preference_updates_do_not_overwrite_each_other(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    database = tmp_path / "preference-concurrency.sqlite3"
    user = _user(database)
    preferences = AccountPreferences(database)
    barrier = Barrier(2)

    def update(values):
        barrier.wait()
        return preferences.update(user["user_id"], values)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(update, (
            {"language": "cs-CZ"},
            {"time_zone": "Europe/Prague"},
        )))
    final = preferences.get(user["user_id"])
    assert final["language"] == "cs-CZ"
    assert final["time_zone"] == "Europe/Prague"
