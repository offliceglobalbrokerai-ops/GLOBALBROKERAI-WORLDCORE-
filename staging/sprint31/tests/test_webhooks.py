import pytest

from staging.sprint31.worldcore.developer.webhooks import (
    canonical_payload,
    sign_payload,
    verify_signature,
)


def test_signature_is_stable_for_equivalent_key_order():
    secret = b"x" * 32
    first = {"event": "order.created", "data": {"id": "o-1", "amount": 10}}
    second = {"data": {"amount": 10, "id": "o-1"}, "event": "order.created"}
    assert sign_payload(secret, first) == sign_payload(secret, second)


def test_short_secret_is_rejected():
    with pytest.raises(ValueError):
        sign_payload(b"short", {"event": "test"})


def test_non_finite_json_number_is_rejected():
    with pytest.raises(ValueError):
        canonical_payload({"amount": float("nan")})


def test_malformed_signature_fails_closed():
    assert verify_signature(b"x" * 32, {"event": "test"}, "sha1=not-valid") is False
