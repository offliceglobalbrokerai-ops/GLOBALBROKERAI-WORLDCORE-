"""Offline operator-side Ed25519 key generation and Kernel license issuance.

This utility is intentionally outside the installed worldcore package. Never
copy encrypted private keys or passphrases into customer distributions.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path
import stat
import sys
from getpass import getpass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

KEY_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from worldcore.kernel.licensing import (  # noqa: E402
    KernelLicenseVerifier,
    canonical_license_payload,
)
from worldcore.kernel.revocation import KernelLicenseRevocationVerifier  # noqa: E402


def _write_new_private_key(path: Path, key: Ed25519PrivateKey, password: str) -> None:
    if path.exists():
        raise FileExistsError("refusing to overwrite an existing signing key")
    if len(password) < 16:
        raise ValueError("key encryption password must contain at least 16 characters")
    encoded = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password.encode()),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if os.name == "posix":
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def generate_keypair(private_path: Path, key_id: str, password: str) -> dict[str, object]:
    """Create an encrypted PKCS8 private key and a public-key manifest."""
    if not isinstance(key_id, str) or not KEY_ID_PATTERN.fullmatch(key_id) or len(key_id) > 128:
        raise ValueError("key_id must contain 1..128 characters")
    key = Ed25519PrivateKey.generate()
    _write_new_private_key(private_path, key, password)
    public = key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "key_id": key_id,
        "algorithm": "Ed25519",
        "public_key_base64": base64.b64encode(public).decode("ascii"),
    }


def issue_license(
    payload: dict[str, object],
    *,
    key_id: str,
    private_path: Path,
    password: str,
) -> dict[str, object]:
    """Validate and sign one license payload; never writes the private key."""
    if not isinstance(payload, dict):
        raise TypeError("license payload must be a JSON object")
    if private_path.is_symlink() or not private_path.is_file():
        raise ValueError("private key must be a regular, non-symlink file")
    if os.name == "posix":
        mode = stat.S_IMODE(private_path.stat().st_mode)
        if mode & 0o077:
            raise PermissionError("private key permissions must be 0600 or stricter")
    encoded_key = private_path.read_bytes()
    loaded = serialization.load_pem_private_key(
        encoded_key,
        password=password.encode(),
    )
    if not isinstance(loaded, Ed25519PrivateKey):
        raise ValueError("signing key must use Ed25519")
    public = loaded.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    # Reuse the customer-side verifier so issuer and verifier share one contract.
    verifier = KernelLicenseVerifier({key_id: public})
    now = datetime.now(timezone.utc)
    signature = loaded.sign(canonical_license_payload(payload))
    document = {
        "key_id": key_id,
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
    }
    result = verifier.verify(document, now=now)
    if not result.valid:
        raise ValueError(f"license claims rejected: {result.reason}")
    return document


def issue_revocation_manifest(
    revoked_license_ids: list[str],
    *,
    sequence: int,
    key_id: str,
    private_path: Path,
    password: str,
) -> dict[str, object]:
    """Create a signed revocation snapshot accepted by the customer runtime."""
    if not isinstance(key_id, str) or not KEY_ID_PATTERN.fullmatch(key_id):
        raise ValueError("key_id is invalid")
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 1:
        raise ValueError("sequence must be a positive integer")
    if (
        not isinstance(revoked_license_ids, list)
        or len(revoked_license_ids) > 100_000
        or any(
            not isinstance(item, str) or not item or len(item) > 160
            for item in revoked_license_ids
        )
        or len(set(revoked_license_ids)) != len(revoked_license_ids)
    ):
        raise ValueError("revoked_license_ids must be a unique list of valid IDs")
    if private_path.is_symlink() or not private_path.is_file():
        raise ValueError("private key must be a regular, non-symlink file")
    if os.name == "posix" and stat.S_IMODE(private_path.stat().st_mode) & 0o077:
        raise PermissionError("private key permissions must be 0600 or stricter")
    loaded = serialization.load_pem_private_key(
        private_path.read_bytes(), password=password.encode()
    )
    if not isinstance(loaded, Ed25519PrivateKey):
        raise ValueError("signing key must use Ed25519")
    public = loaded.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    issued_at = datetime.now(timezone.utc)
    payload = {
        "product_id": "globalbrokerai.kernel",
        "sequence": sequence,
        "issued_at": issued_at.isoformat(),
        "revoked_license_ids": sorted(revoked_license_ids),
    }
    document = {
        "key_id": key_id,
        "payload": payload,
        "signature": base64.b64encode(
            loaded.sign(canonical_license_payload(payload))
        ).decode("ascii"),
    }
    result = KernelLicenseRevocationVerifier({key_id: public}).verify(
        document, now=issued_at
    )
    if not result.valid:
        raise ValueError(f"revocation claims rejected: {result.reason}")
    return document


def _read_json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("input JSON must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline GLOBALBROKERAI Kernel license issuer")
    commands = parser.add_subparsers(dest="command", required=True)

    key_parser = commands.add_parser("generate-key")
    key_parser.add_argument("--private-key", type=Path, required=True)
    key_parser.add_argument("--key-id", required=True)
    key_parser.add_argument("--public-manifest", type=Path, required=True)

    issue_parser = commands.add_parser("issue")
    issue_parser.add_argument("--private-key", type=Path, required=True)
    issue_parser.add_argument("--key-id", required=True)
    issue_parser.add_argument("--claims", type=Path, required=True)
    issue_parser.add_argument("--output", type=Path, required=True)

    revoke_parser = commands.add_parser("revoke")
    revoke_parser.add_argument("--private-key", type=Path, required=True)
    revoke_parser.add_argument("--key-id", required=True)
    revoke_parser.add_argument("--sequence", type=int, required=True)
    revoke_parser.add_argument("--license-id", action="append", default=[])
    revoke_parser.add_argument("--output", type=Path, required=True)

    args = parser.parse_args()
    password = getpass("Signing-key encryption password: ")
    if args.command == "generate-key":
        if (
            args.private_key.exists()
            or args.private_key.is_symlink()
            or args.public_manifest.exists()
            or args.public_manifest.is_symlink()
        ):
            parser.error("refusing to overwrite an existing key or public manifest")
        if args.private_key.resolve() == args.public_manifest.resolve():
            parser.error("private key and public manifest must use different paths")
        confirmation = getpass("Repeat password: ")
        if password != confirmation:
            parser.error("passwords do not match")
        manifest = generate_keypair(args.private_key, args.key_id, password)
        args.public_manifest.parent.mkdir(parents=True, exist_ok=True)
        args.public_manifest.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + chr(10),
            encoding="utf-8",
        )
        print(f"Encrypted private key created: {args.private_key}")
        print(f"Public key manifest created: {args.public_manifest}")
        return 0

    if args.command == "revoke":
        if args.output.exists() or args.output.is_symlink():
            parser.error("refusing to overwrite an existing revocation document")
        document = issue_revocation_manifest(
            args.license_id,
            sequence=args.sequence,
            key_id=args.key_id,
            private_path=args.private_key,
            password=password,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(document, indent=2, sort_keys=True) + chr(10),
            encoding="utf-8",
        )
        print(f"Signed revocation snapshot created: {args.output}")
        return 0

    if args.output.exists() or args.output.is_symlink():
        parser.error("refusing to overwrite an existing license document")
    document = issue_license(
        _read_json(args.claims),
        key_id=args.key_id,
        private_path=args.private_key,
        password=password,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(document, indent=2, sort_keys=True) + chr(10),
        encoding="utf-8",
    )
    print(f"Signed license created: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
