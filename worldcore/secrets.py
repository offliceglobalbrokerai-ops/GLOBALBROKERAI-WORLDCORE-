"""Environment-backed secret access; secret values are never persisted by this module."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,99}$")
_PREFIX = "WORLDCORE_SECRET_"


@dataclass(frozen=True)
class SecretValue:
    """A secret wrapper whose string and representation never reveal its value."""
    _value: str = field(repr=False)

    def reveal(self) -> str:
        """Return the secret only to the caller that explicitly requests it."""
        return self._value

    def __str__(self) -> str:
        return "[REDACTED]"

    def __repr__(self) -> str:
        return "SecretValue([REDACTED])"


class EnvironmentSecretProvider:
    """Resolve named secrets from process environment without file/database storage."""

    def __init__(self, environ: dict[str, str] | None = None) -> None:
        self._environ = os.environ if environ is None else environ

    @staticmethod
    def _environment_key(name: str) -> str:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise ValueError("secret name must be an uppercase environment identifier")
        if name.startswith("WORLDCORE_SECRET_"):
            raise ValueError("pass the secret suffix, not the environment prefix")
        return _PREFIX + name

    def get(self, name: str, *, required: bool = False) -> SecretValue | None:
        key = self._environment_key(name)
        value = self._environ.get(key)
        if value is None or value == "":
            if required:
                raise RuntimeError(f"Required secret {key} is not configured")
            return None
        if "\x00" in value:
            raise ValueError("secret contains an invalid NUL character")
        return SecretValue(value)

    def configured(self, name: str) -> bool:
        return self.get(name) is not None
