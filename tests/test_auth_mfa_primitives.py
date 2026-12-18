import base64

import pytest

from worldcore.auth.mfa import (
    MFAConfigurationError,
    MFASecretCipher,
    MFASecretError,
    _decode_encryption_key,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    provisioning_uri,
    totp_code,
    verify_recovery_code,
    verify_totp,
)


def test_encryption_key_requires_exactly_32_bytes():
    with pytest.raises(MFAConfigurationError):
        _decode_encryption_key(None)
    with pytest.raises(MFAConfigurationError):
        _decode_encryption_key(base64.urlsafe_b64encode(b"short").decode())


def test_aes_gcm_encrypts_and_authenticates_secret():
    cipher = MFASecretCipher(b"k" * 32)
    envelope = cipher.encrypt("JBSWY3DPEHPK3PXP")
    assert envelope != "JBSWY3DPEHPK3PXP"
    assert cipher.decrypt(envelope) == "JBSWY3DPEHPK3PXP"
    with pytest.raises(MFASecretError):
        MFASecretCipher(b"x" * 32).decrypt(envelope)


def test_totp_matches_rfc_6238_sha1_vectors():
    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    vectors = {
        59: "94287082",
        1111111109: "07081804",
        1111111111: "14050471",
        1234567890: "89005924",
        2000000000: "69279037",
        20000000000: "65353130",
    }
    for timestamp, expected in vectors.items():
        assert totp_code(secret, timestamp=timestamp, digits=8) == expected


def test_totp_verification_returns_matching_counter_and_rejects_bad_code():
    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    timestamp = 59
    code = totp_code(secret, timestamp=timestamp)
    assert code == "287082"
    assert verify_totp(secret, code, timestamp=timestamp, window=0) == 1
    assert verify_totp(secret, "000000", timestamp=timestamp, window=0) is None


def test_totp_rejects_malformed_codes():
    secret = generate_totp_secret()
    assert verify_totp(secret, "12x456", timestamp=1_700_000_000) is None
    assert verify_totp(secret, "12345", timestamp=1_700_000_000) is None


def test_recovery_codes_are_hashed_and_verifiable():
    code = generate_recovery_codes(1)[0]
    digest = hash_recovery_code(code)
    assert code not in digest
    assert verify_recovery_code(code, digest)
    assert not verify_recovery_code("FFFF-FFFF-FFFF-FFFF", digest)


def test_recovery_code_generation_bounds():
    with pytest.raises(ValueError):
        generate_recovery_codes(0)


def test_provisioning_uri_contains_expected_parameters():
    secret = generate_totp_secret()
    uri = provisioning_uri(secret, account_name="user@example.test", issuer="WorldCore")
    assert uri.startswith("otpauth://totp/")
    assert "algorithm=SHA1" in uri
    assert "digits=6" in uri
