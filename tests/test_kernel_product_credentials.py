import pytest

from worldcore.kernel_product.credentials import (
    generate_api_token, hash_api_token, hash_password, verify_api_token, verify_password,
)


def test_password_hash_is_salted_and_verifies():
    first = hash_password("a sufficiently long password")
    second = hash_password("a sufficiently long password")
    assert first != second
    assert verify_password("a sufficiently long password", first)
    assert verify_password("a sufficiently long password", second)


def test_password_verification_rejects_wrong_password_and_malformed_hash():
    encoded = hash_password("correct horse battery staple")
    assert not verify_password("incorrect horse battery staple", encoded)
    assert not verify_password("correct horse battery staple", "plain-text-password")
    assert not verify_password("correct horse battery staple", "scrypt$999999999$8$1$a$b")


@pytest.mark.parametrize("password", ["", "short", "          abc"])
def test_password_hash_rejects_short_passwords(password):
    with pytest.raises(ValueError):
        hash_password(password)


def test_password_hash_rejects_non_string_and_oversized_password():
    with pytest.raises(TypeError):
        hash_password(None)
    with pytest.raises(ValueError):
        hash_password("x" * 1025)


def test_generated_api_token_is_high_entropy_and_verifiable():
    token = generate_api_token()
    digest = hash_api_token(token)
    assert len(token) >= 60
    assert digest.startswith("sha256$")
    assert verify_api_token(token, digest)
    assert not verify_api_token(token + "wrong", digest)


def test_api_token_digest_rejects_malformed_values():
    assert not verify_api_token("token", "plain-text")
    assert not verify_api_token("token", "sha256$not-a-digest")
    with pytest.raises(ValueError):
        hash_api_token("")
