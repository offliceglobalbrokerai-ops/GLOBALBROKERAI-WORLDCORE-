"""Package integrity helpers based on SHA-256 digests."""

from __future__ import annotations

import hashlib
from pathlib import Path

from worldcore.plugins.errors import PluginPackageError


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: str | Path, expected: str | None) -> str:
    actual = sha256_file(path)
    if expected is not None and actual.lower() != expected.lower():
        raise PluginPackageError("package SHA-256 digest does not match expected value")
    return actual
