"""Atomic local persistence for signed OMNIOGEN license documents.

Only public signed license envelopes are stored here. Signing keys and customer
secrets are deliberately outside this store.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any


_MAX_LICENSE_BYTES = 1_048_576
_REQUIRED_ENVELOPE_KEYS = {"key_id", "payload", "signature"}


class LicenseDocumentStore:
    """Persist one signed license envelope with restrictive file permissions."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()
        if self.path.name in {"", ".", ".."}:
            raise ValueError("license path must name a file")

    @staticmethod
    def _validate(document: object) -> dict[str, Any]:
        if not isinstance(document, dict) or set(document) != _REQUIRED_ENVELOPE_KEYS:
            raise ValueError("license document must be a signed envelope")
        if not all(isinstance(document.get(key), str) for key in ("key_id", "signature")):
            raise ValueError("license envelope fields are invalid")
        if not isinstance(document.get("payload"), dict):
            raise ValueError("license payload must be an object")
        try:
            encoded = json.dumps(
                document, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ValueError("license document is not JSON data") from exc
        if len(encoded) > _MAX_LICENSE_BYTES:
            raise ValueError("license document exceeds the size limit")
        return json.loads(encoded.decode("utf-8"))

    def save(self, document: object) -> None:
        """Atomically replace the public license envelope; never follow a target symlink."""
        safe_document = self._validate(document)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError("refusing to write through a symbolic link")
        encoded = (
            json.dumps(safe_document, ensure_ascii=False, sort_keys=True, indent=2)
            + "\\n"
        ).encode("utf-8")
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
        )
        temporary = Path(temporary_name)
        try:
            if os.name == "posix":
                os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            if self.path.is_symlink():
                raise ValueError("refusing to replace a symbolic link")
            os.replace(temporary, self.path)
            if os.name == "posix":
                os.chmod(self.path, 0o600)
            try:
                directory_fd = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                # Some filesystems do not support syncing directory handles.
                pass
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def load(self) -> dict[str, Any] | None:
        """Load a bounded envelope; return None only when no license exists."""
        if not self.path.exists() and not self.path.is_symlink():
            return None
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError("license path must be a regular, non-symlink file")
        if self.path.stat().st_size > _MAX_LICENSE_BYTES:
            raise ValueError("license document exceeds the size limit")
        try:
            raw = self.path.read_bytes()
            value = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("stored license document is unreadable") from exc
        return self._validate(value)

    def delete(self) -> bool:
        """Remove the local license envelope, never following symbolic links."""
        if self.path.is_symlink():
            raise ValueError("refusing to delete through a symbolic link")
        if not self.path.exists():
            return False
        if not self.path.is_file():
            raise ValueError("license path must be a regular file")
        self.path.unlink()
        return True
