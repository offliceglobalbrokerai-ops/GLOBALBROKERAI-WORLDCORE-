"""Tenant-isolated local ZIP package storage; plugin code is never executed."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from worldcore.plugins.health import check_plugin_directory
from worldcore.plugins.installer import PackageInstaller
from worldcore.plugins.package_manifest import PackageManifest
from worldcore.plugins.publisher_trust import PublisherTrustRegistry


MAX_PACKAGE_BYTES = 5 * 1024 * 1024


class TenantPluginPackageManager:
    def __init__(self, database_path: str | Path, metadata_store: Any, trust_registry: PublisherTrustRegistry | None = None, signature_required: bool = False) -> None:
        self.database_path = str(database_path)
        self._memory_uri = (
            f"file:worldcore_plugin_packages_{uuid4().hex}?mode=memory&cache=shared"
            if self.database_path == ":memory:" else None
        )
        self._memory_anchor = (
            sqlite3.connect(self._memory_uri, uri=True, timeout=10)
            if self._memory_uri else None
        )
        self.trust_registry = trust_registry
        self.signature_required = bool(signature_required)
        if self.signature_required and self.trust_registry is None:
            raise ValueError("signature-required mode needs a publisher trust registry")
        self.metadata_store = metadata_store
        db_path = Path(self.database_path) if self.database_path != ":memory:" else Path(tempfile.mkdtemp(prefix="worldcore-memory-")) / "worldcore.sqlite"
        self.root = db_path.expanduser().parent / "tenant_plugin_packages"
        self.root.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_packages (
                tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL, version TEXT NOT NULL,
                install_path TEXT NOT NULL, sha256 TEXT NOT NULL, manifest TEXT NOT NULL,
                installed_by TEXT NOT NULL, installed_at TEXT NOT NULL,
                publisher_id TEXT, publisher_key_id TEXT, signature_verified INTEGER NOT NULL DEFAULT 0,
                archive_path TEXT, installed_tree_sha256 TEXT, signature_b64 TEXT,
                PRIMARY KEY (tenant_id, plugin_id, version))""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tenant_plugin_packages)")}
            if "publisher_id" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN publisher_id TEXT")
            if "publisher_key_id" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN publisher_key_id TEXT")
            if "signature_verified" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN signature_verified INTEGER NOT NULL DEFAULT 0")
            if "archive_path" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN archive_path TEXT")
            if "installed_tree_sha256" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN installed_tree_sha256 TEXT")
            if "signature_b64" not in columns:
                db.execute("ALTER TABLE tenant_plugin_packages ADD COLUMN signature_b64 TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tenant_plugin_packages ON tenant_plugin_packages(tenant_id, plugin_id)")

    def _connect(self) -> sqlite3.Connection:
        db = (
            sqlite3.connect(self._memory_uri, uri=True, timeout=10)
            if self._memory_uri else sqlite3.connect(self.database_path, timeout=10)
        )
        db.row_factory = sqlite3.Row
        return db

    def _tenant_root(self, tenant_id: str) -> Path:
        digest = hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()
        root = (self.root / digest).resolve()
        if self.root.resolve() not in root.parents:
            raise ValueError("invalid tenant storage path")
        root.mkdir(parents=True, exist_ok=True)
        return root

    def install(self, tenant_id: str, plugin_id: str, package_bytes: bytes, expected_sha256: str, actor_id: str, *, publisher_id: str | None = None, key_id: str | None = None, signature_b64: str | None = None) -> dict[str, Any]:
        if not tenant_id or not actor_id or not package_bytes or len(package_bytes) > MAX_PACKAGE_BYTES:
            raise ValueError("package must be between 1 byte and 5 MiB")
        if len(expected_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256):
            raise ValueError("expected_sha256 must be a 64-character hexadecimal digest")
        declaration = self.metadata_store.get(tenant_id, plugin_id)
        if declaration is None:
            raise KeyError("Organization plugin declaration not found")
        actual = hashlib.sha256(package_bytes).hexdigest()
        if actual.lower() != expected_sha256.lower():
            raise ValueError("package SHA-256 digest does not match expected value")
        verification = None
        if self.signature_required and not (publisher_id and key_id and signature_b64):
            raise PermissionError("publisher signature is required for package installation")
        if any(value is not None for value in (publisher_id, key_id, signature_b64)):
            if not (publisher_id and key_id and signature_b64 and self.trust_registry):
                raise PermissionError("complete publisher signature details and trust registry are required")
            verification = self.trust_registry.verify_package(publisher_id, key_id, package_bytes, signature_b64)
        tenant_root = self._tenant_root(tenant_id)
        temp_root = tenant_root / ".incoming"
        temp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=temp_root, suffix=".zip", delete=False) as stream:
            stream.write(package_bytes)
            package_path = Path(stream.name)
        installed_path: Path | None = None
        archive_path: Path | None = None
        archive_created = False
        try:
            versions = self.list_versions(tenant_id, plugin_id)
            installed_versions = {plugin_id: item["version"] for item in versions}
            installer = PackageInstaller(tenant_root / "installed")
            installed = installer.install(package_path, expected_sha256=actual, installed_versions=installed_versions)
            installed_path = Path(str(installed["path"]))
            manifest = PackageManifest.from_dict(installed["manifest"])
            if manifest.plugin_id != plugin_id:
                shutil.rmtree(installed["path"], ignore_errors=True)
                raise ValueError("package plugin_id does not match organization declaration")
            if manifest.version != declaration["version"]:
                shutil.rmtree(installed["path"], ignore_errors=True)
                raise ValueError("package version does not match organization declaration")
            if sorted(manifest.permissions) != sorted(declaration["permissions"]):
                shutil.rmtree(installed["path"], ignore_errors=True)
                raise ValueError("package permissions do not match organization declaration")
            archive_root = tenant_root / "archives"
            archive_root.mkdir(parents=True, exist_ok=True)
            archive_path = archive_root / f"{hashlib.sha256((plugin_id + ':' + manifest.version).encode()).hexdigest()}.zip"
            # Never overwrite an archive belonging to an earlier or concurrent install.
            # Exclusive creation also makes cleanup ownership explicit on failure.
            with archive_path.open("xb") as archive_stream:
                archive_created = True
                archive_stream.write(package_bytes)
            tree_digest = self._tree_sha256(Path(installed["path"]))
            with self._connect() as db:
                db.execute("""INSERT INTO tenant_plugin_packages
                    (tenant_id,plugin_id,version,install_path,sha256,manifest,installed_by,installed_at,
                     publisher_id,publisher_key_id,signature_verified,archive_path,installed_tree_sha256,signature_b64)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (tenant_id, plugin_id, manifest.version, installed["path"], actual,
                     json.dumps(manifest.to_dict(), sort_keys=True), actor_id, self._now(),
                     verification["publisher_id"] if verification else None,
                     verification["key_id"] if verification else None, int(verification is not None),
                     str(archive_path), tree_digest, signature_b64))
                self._audit(db, tenant_id, plugin_id, manifest.version, "package_installed", actor_id)
            return {"plugin_id": plugin_id, "version": manifest.version, "sha256": actual,
                    "path": installed["path"], "executed": False, "status": "installed_metadata_only",
                    "signature_verified": verification is not None,
                    "publisher_id": verification["publisher_id"] if verification else None,
                    "publisher_key_id": verification["key_id"] if verification else None}
        except Exception:
            if installed_path is not None:
                shutil.rmtree(installed_path, ignore_errors=True)
            if archive_path is not None and archive_created:
                archive_path.unlink(missing_ok=True)
            raise
        finally:
            package_path.unlink(missing_ok=True)

    @staticmethod
    def _now() -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()

    def _audit(self, db: sqlite3.Connection, tenant_id: str, plugin_id: str, version: str, action: str, actor_id: str) -> None:
        db.execute("""INSERT INTO tenant_plugin_audit
            (event_id,tenant_id,plugin_id,action,permission,actor_id,occurred_at)
            VALUES (?,?,?,?,?,?,?)""",
            (hashlib.sha256(f"{tenant_id}:{plugin_id}:{version}:{action}:{actor_id}:{self._now()}".encode()).hexdigest(),
             tenant_id, plugin_id, action, version, actor_id, self._now()))

    def list_versions(self, tenant_id: str, plugin_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT version,sha256,installed_by,installed_at FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? ORDER BY installed_at DESC",
                              (tenant_id, plugin_id)).fetchall()
        return [dict(row) for row in rows]

    def _record(self, tenant_id: str, plugin_id: str, version: str) -> sqlite3.Row:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? AND version=?",
                             (tenant_id, plugin_id, version)).fetchone()
        if row is None:
            raise KeyError("Plugin package not found")
        return row

    @staticmethod
    def _tree_sha256(root: Path) -> str:
        """Hash a package tree while rejecting symlinks and unstable file reads."""
        root = Path(root)
        root_info = root.lstat()
        if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
            raise PermissionError("package tree root must be a real directory")

        digest = hashlib.sha256()
        for path in sorted(root.rglob("*")):
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise PermissionError("package tree must not contain symbolic links")
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise PermissionError("package tree contains a non-regular file")

            relative = path.relative_to(root).as_posix().encode("utf-8")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(path, flags)
            try:
                opened = os.fstat(descriptor)
                if (
                    not stat.S_ISREG(opened.st_mode)
                    or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)
                ):
                    raise PermissionError("package file changed while being verified")
                chunks = bytearray()
                while True:
                    chunk = os.read(descriptor, 1024 * 1024)
                    if not chunk:
                        break
                    chunks.extend(chunk)
                final = os.fstat(descriptor)
                if (
                    (final.st_dev, final.st_ino) != (opened.st_dev, opened.st_ino)
                    or final.st_size != opened.st_size
                    or final.st_mtime_ns != opened.st_mtime_ns
                    or len(chunks) != opened.st_size
                ):
                    raise PermissionError("package file changed while being verified")
            finally:
                os.close(descriptor)

            digest.update(len(relative).to_bytes(4, "big"))
            digest.update(relative)
            digest.update(len(chunks).to_bytes(8, "big"))
            digest.update(chunks)
        return digest.hexdigest()


    def runtime_location(self, tenant_id: str, plugin_id: str, version: str) -> str:
        """Return the verified installation directory recorded for this tenant package."""
        row = self._record(tenant_id, plugin_id, version)
        tenant_root = self._tenant_root(tenant_id).resolve()
        install_root = Path(row["install_path"]).resolve(strict=True)
        if tenant_root not in install_root.parents or not install_root.is_dir():
            raise PermissionError("runtime denied: installed package directory is outside tenant storage")
        return str(install_root)

    def verify_for_runtime(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, Any]:
        """Re-check retained signed archive and extracted files immediately before execution."""
        row = self._record(tenant_id, plugin_id, version)
        tenant_root = self._tenant_root(tenant_id).resolve()
        archive = Path(row["archive_path"] or "").resolve()
        if tenant_root not in archive.parents or not archive.is_file():
            raise PermissionError("runtime denied: retained package archive is missing or outside tenant storage")
        package_bytes = archive.read_bytes()
        if hashlib.sha256(package_bytes).hexdigest() != row["sha256"]:
            raise PermissionError("runtime denied: retained package archive was modified")

        # A package signed at installation remains bound to that publisher key
        # even when signature-required mode is later disabled. Revocation must
        # therefore be enforced for every package whose record says it was signed.
        if self.signature_required and not row["signature_verified"]:
            raise PermissionError("runtime denied: installed package has no verified publisher signature")
        if row["signature_verified"]:
            if not row["publisher_id"] or not row["publisher_key_id"] or not row["signature_b64"]:
                raise PermissionError("runtime denied: signed package trust metadata is incomplete")
            if self.trust_registry is None:
                raise PermissionError("runtime denied: publisher trust registry is unavailable")
            self.trust_registry.verify_package(
                row["publisher_id"], row["publisher_key_id"], package_bytes, row["signature_b64"]
            )

        installed_root = Path(row["install_path"]).resolve()
        if tenant_root not in installed_root.parents or not installed_root.is_dir():
            raise PermissionError("runtime denied: installed package directory is missing or outside tenant storage")
        if not row["installed_tree_sha256"] or self._tree_sha256(installed_root) != row["installed_tree_sha256"]:
            raise PermissionError("runtime denied: installed package files were modified")
        result = {"verified": True, "signature_required": self.signature_required}
        if row["signature_verified"]:
            result.update({"publisher_id": row["publisher_id"], "key_id": row["publisher_key_id"]})
        return result

    def health(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, object]:
        row = self._record(tenant_id, plugin_id, version)
        result = check_plugin_directory(row["install_path"], plugin_id)
        tree_ok = bool(row["installed_tree_sha256"]) and self._tree_sha256(Path(row["install_path"])) == row["installed_tree_sha256"]
        return {**result, "version": version, "sha256": row["sha256"],
                "installed_tree_integrity": tree_ok, "executed": False}

    def uninstall(self, tenant_id: str, plugin_id: str, version: str, actor_id: str) -> bool:
        row = self._record(tenant_id, plugin_id, version)
        path = Path(row["install_path"]).resolve()
        tenant_root = self._tenant_root(tenant_id).resolve()
        if tenant_root not in path.parents:
            raise ValueError("refusing to remove a package outside this organization's storage root")
        shutil.rmtree(path)
        with self._connect() as db:
            db.execute("DELETE FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? AND version=?",
                       (tenant_id, plugin_id, version))
            self._audit(db, tenant_id, plugin_id, version, "package_uninstalled", actor_id)
        return True
