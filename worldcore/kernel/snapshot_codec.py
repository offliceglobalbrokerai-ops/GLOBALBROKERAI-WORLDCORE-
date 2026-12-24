"""Authenticated encryption for persisted OMNIOGEN repair snapshots.

Keys are supplied out of band by the operator. Only ciphertext and its digest
are stored in SQLite; this module never writes key material to the database.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
from typing import Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


_MAGIC = b"OGSNAP1"
_NONCE_BYTES = 12
_TAG_BYTES = 16
_MAX_CIPHERTEXT_BYTES = 16 * 1024 * 1024
_MAX_PLAINTEXT_BYTES = 15 * 1024 * 1024
_KEY_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_KEYS_ENV = "OMNIOGEN_RECOVERY_KEYS"
_ACTIVE_KEY_ENV = "OMNIOGEN_RECOVERY_ACTIVE_KEY_ID"


class KernelAeadSnapshotCodec:
    """Versioned AES-256-GCM codec with key IDs and plan-bound associated data."""

    def __init__(
        self,
        keys: Mapping[str, bytes],
        *,
        active_key_id: str,
    ) -> None:
        if not isinstance(keys, Mapping) or not keys or len(keys) > 8:
            raise ValueError("one to eight recovery encryption keys are required")
        normalized: dict[str, bytes] = {}
        for key_id, key in keys.items():
            if (
                not isinstance(key_id, str)
                or len(key_id) > 64
                or _KEY_ID.fullmatch(key_id) is None
            ):
                raise ValueError("recovery key identifier is invalid")
            if not isinstance(key, bytes) or len(key) != 32:
                raise ValueError("recovery encryption keys must be exactly 32 bytes")
            normalized[key_id] = bytes(key)
        if (
            not isinstance(active_key_id, str)
            or len(active_key_id) > 64
            or _KEY_ID.fullmatch(active_key_id) is None
            or active_key_id not in normalized
        ):
            raise ValueError("active recovery key ID is invalid or absent from the keyring")
        self._keys = normalized
        self._active_key_id = active_key_id

    @classmethod
    def from_environment(cls) -> KernelAeadSnapshotCodec | None:
        """Load a bounded base64url keyring; absent configuration keeps recovery fail-closed."""
        encoded = os.environ.get(_KEYS_ENV)
        active_key_id = os.environ.get(_ACTIVE_KEY_ENV)
        if encoded is None and active_key_id is None:
            return None
        if not encoded or not active_key_id:
            raise ValueError("both OMNIOGEN recovery key environment variables are required")
        if len(encoded) > 8192:
            raise ValueError("OMNIOGEN recovery keyring configuration is too large")
        try:
            raw_keys = json.loads(encoded)
        except (TypeError, ValueError) as exc:
            raise ValueError("OMNIOGEN recovery keyring must be a JSON object") from exc
        if not isinstance(raw_keys, dict) or not raw_keys or len(raw_keys) > 8:
            raise ValueError("OMNIOGEN recovery keyring must contain one to eight keys")
        keys: dict[str, bytes] = {}
        for key_id, value in raw_keys.items():
            if not isinstance(value, str) or not value or len(value) > 128:
                raise ValueError("recovery key values must be base64url strings")
            try:
                padded = value + ("=" * (-len(value) % 4))
                key = base64.b64decode(padded, altchars=b"-_", validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError("recovery key value is not valid base64url") from exc
            keys[key_id] = key
        return cls(keys, active_key_id=active_key_id)

    @staticmethod
    def _context_bytes(context: object) -> bytes:
        if not isinstance(context, dict):
            raise ValueError("snapshot encryption context must be an object")
        required = {"plan_id", "operation", "finding"}
        if set(context) != required:
            raise ValueError("snapshot encryption context has an invalid shape")
        if any(
            not isinstance(value, str) or not value.strip() or len(value) > 128
            for value in context.values()
        ):
            raise ValueError("snapshot encryption context values must be bounded identifiers")
        return json.dumps(
            context, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")

    def seal(self, snapshot: object, context: dict[str, object]) -> bytes:
        """Serialize a JSON-safe backup and encrypt it with AES-256-GCM."""
        try:
            plaintext = json.dumps(
                snapshot, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise ValueError("recovery snapshot must be finite UTF-8 JSON data") from exc
        if not plaintext or len(plaintext) > _MAX_PLAINTEXT_BYTES:
            raise ValueError("recovery snapshot plaintext exceeds the 15 MiB limit")
        context_bytes = self._context_bytes(context)
        key_id = self._active_key_id.encode("ascii")
        nonce = os.urandom(_NONCE_BYTES)
        header = _MAGIC + bytes((len(key_id),)) + key_id + nonce
        ciphertext = AESGCM(self._keys[self._active_key_id]).encrypt(
            nonce, plaintext, header + context_bytes,
        )
        envelope = header + ciphertext
        if len(envelope) > _MAX_CIPHERTEXT_BYTES:
            raise ValueError("encrypted recovery snapshot exceeds the 16 MiB limit")
        return envelope

    def open(self, ciphertext: bytes, context: dict[str, object]) -> object:
        """Authenticate, decrypt and decode a snapshot using its versioned key ID."""
        if (
            not isinstance(ciphertext, bytes)
            or len(ciphertext) > _MAX_CIPHERTEXT_BYTES
            or len(ciphertext) < len(_MAGIC) + 1 + 1 + _NONCE_BYTES + _TAG_BYTES
            or not ciphertext.startswith(_MAGIC)
        ):
            raise ValueError("encrypted recovery snapshot envelope is invalid")
        key_id_length = ciphertext[len(_MAGIC)]
        key_id_start = len(_MAGIC) + 1
        nonce_start = key_id_start + key_id_length
        payload_start = nonce_start + _NONCE_BYTES
        if key_id_length < 1 or key_id_length > 64 or payload_start + _TAG_BYTES > len(ciphertext):
            raise ValueError("encrypted recovery snapshot header is invalid")
        try:
            key_id = ciphertext[key_id_start:nonce_start].decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("encrypted recovery snapshot key ID is invalid") from exc
        key = self._keys.get(key_id)
        if key is None:
            raise ValueError("encrypted recovery snapshot key ID is not trusted")
        header = ciphertext[:payload_start]
        nonce = ciphertext[nonce_start:payload_start]
        try:
            plaintext = AESGCM(key).decrypt(
                nonce, ciphertext[payload_start:], header + self._context_bytes(context),
            )
        except InvalidTag as exc:
            raise ValueError("encrypted recovery snapshot authentication failed") from exc
        if len(plaintext) > _MAX_PLAINTEXT_BYTES:
            raise ValueError("decrypted recovery snapshot exceeds the 15 MiB limit")
        try:
            return json.loads(plaintext.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise ValueError("decrypted recovery snapshot is not valid JSON") from exc
