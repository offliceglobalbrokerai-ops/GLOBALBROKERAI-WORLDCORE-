import pytest

from worldcore.secrets import EnvironmentSecretProvider, SecretValue


def test_secret_provider_reads_only_prefixed_environment_values():
    provider = EnvironmentSecretProvider({"WORLDCORE_SECRET_MAIL_API": "top-secret"})
    secret = provider.get("MAIL_API", required=True)
    assert isinstance(secret, SecretValue)
    assert secret.reveal() == "top-secret"
    assert str(secret) == "[REDACTED]"
    assert "top-secret" not in repr(secret)


def test_missing_optional_and_required_secrets():
    provider = EnvironmentSecretProvider({})
    assert provider.get("OPTIONAL") is None
    with pytest.raises(RuntimeError):
        provider.get("REQUIRED", required=True)


def test_secret_names_and_values_are_validated():
    provider = EnvironmentSecretProvider({"WORLDCORE_SECRET_BAD-NAME": "x"})
    with pytest.raises(ValueError):
        provider.get("BAD-NAME")
    provider = EnvironmentSecretProvider({"WORLDCORE_SECRET_BAD": "bad\x00value"})
    with pytest.raises(ValueError):
        provider.get("BAD")
