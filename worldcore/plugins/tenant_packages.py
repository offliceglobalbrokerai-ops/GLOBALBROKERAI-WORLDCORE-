"""Tenant-isolated local ZIP package storage; plugin code is never executed."""
from __future__ import annotations

import hashlib
import json
from functools import wraps
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from worldcore.plugins.health import check_plugin_directory
from worldcore.plugins.installer import PackageInstaller
from worldcore.plugins.package_manifest import PackageManifest
from worldcore.plugins.operation_lock import plugin_manager_lock


MAX_PACKAGE_BYTES = 5 * 1024 * 1024
_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")


def _serialized(method):
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with plugin_manager_lock(self.root):
            return method(self, *args, **kwargs)
    return wrapper


class TenantPluginPackageManager:
    def __init__(self, database_path: str | Path, metadata_store: Any) -> None:
        self.database_path = str(database_path)
        self.metadata_store = metadata_store
        db_path = Path(self.database_path) if self.database_path != ":memory:" else Path.cwd() / ".worldcore-memory-placeholder"
        self.root = db_path.expanduser().parent / "tenant_plugin_packages"
        self.root.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_packages (
                tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL, version TEXT NOT NULL,
                install_path TEXT NOT NULL, sha256 TEXT NOT NULL, manifest TEXT NOT NULL,
                installed_by TEXT NOT NULL, installed_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, plugin_id, version))""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tenant_plugin_packages ON tenant_plugin_packages(tenant_id, plugin_id)")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_fs_ops (
                op_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL,
                version TEXT NOT NULL, original_path TEXT NOT NULL, staged_path TEXT NOT NULL,
                created_at TEXT NOT NULL)""")
        self.recover_filesystem_state()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate_scope(tenant_id: str, plugin_id: str) -> None:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or len(tenant_id) > 200
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
        ):
            raise ValueError("valid tenant and plugin identifiers are required")

    @staticmethod
    def _validate_actor(actor_id: str) -> None:
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 200:
            raise ValueError("valid actor identifier is required")

    def _tenant_root(self, tenant_id: str) -> Path:
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 200:
            raise ValueError("valid tenant identifier is required")
        digest = hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()
        candidate = self.root / digest
        if candidate.is_symlink():
            raise PermissionError("tenant storage directory must not be a symlink")
        root = candidate.resolve()
        if root != self.root.resolve() / digest:
            raise PermissionError("tenant storage directory does not match its tenant identity")
        if self.root.resolve() not in root.parents:
            raise ValueError("invalid tenant storage path")
        root.mkdir(parents=True, exist_ok=True)
        return root

    @_serialized
    def recover_filesystem_state(self) -> dict[str, int]:
        """Recover interrupted uninstall operations and remove unreferenced package directories."""
        restored = 0
        removed = 0
        with self._connect() as db:
            operations = db.execute("SELECT * FROM tenant_plugin_fs_ops ORDER BY created_at").fetchall()
        for operation in operations:
            original_raw = Path(operation["original_path"])
            staged_raw = Path(operation["staged_path"])
            if original_raw.is_symlink() or staged_raw.is_symlink():
                raise RuntimeError("tenant package recovery paths must not be symlinks")
            original = original_raw.resolve()
            staged = staged_raw.resolve()
            tenant_root = self._tenant_root(operation["tenant_id"]).resolve()
            if tenant_root not in original.parents or tenant_root not in staged.parents:
                raise RuntimeError("tenant package recovery path escaped its storage root")
            with self._connect() as db:
                record = db.execute(
                    "SELECT install_path FROM tenant_plugin_packages "
                    "WHERE tenant_id=? AND plugin_id=? AND version=?",
                    (operation["tenant_id"], operation["plugin_id"], operation["version"]),
                ).fetchone()
            if record is not None:
                if Path(record["install_path"]).resolve() != original:
                    raise RuntimeError("tenant package recovery journal does not match package metadata")
                if staged.exists() and not original.exists():
                    original.parent.mkdir(parents=True, exist_ok=True)
                    staged.rename(original)
                    restored += 1
                elif staged.exists() and original.exists():
                    shutil.rmtree(staged)
                    removed += 1
                elif not original.exists():
                    raise RuntimeError("installed package and staged recovery directory are both missing")
            elif staged.exists():
                shutil.rmtree(staged)
                removed += 1
            with self._connect() as db:
                db.execute("DELETE FROM tenant_plugin_fs_ops WHERE op_id=?", (operation["op_id"],))

        with self._connect() as db:
            referenced = {
                str(Path(row["install_path"]).resolve())
                for row in db.execute("SELECT install_path FROM tenant_plugin_packages").fetchall()
            }
        installed_root = self.root.resolve()
        if installed_root.exists():
            for tenant_dir in installed_root.iterdir():
                if tenant_dir.is_symlink() or not tenant_dir.is_dir():
                    continue
                tenant_root = tenant_dir.resolve()
                if installed_root not in tenant_root.parents:
                    continue
                packages_root = tenant_root / "installed"
                if packages_root.is_dir() and not packages_root.is_symlink():
                    for plugin_dir in packages_root.iterdir():
                        if plugin_dir.is_symlink() or not plugin_dir.is_dir():
                            continue
                        for candidate in plugin_dir.iterdir():
                            if (
                                candidate.is_symlink()
                                or not candidate.is_dir()
                                or tenant_root not in candidate.resolve().parents
                            ):
                                continue
                            if str(candidate.resolve()) not in referenced:
                                shutil.rmtree(candidate)
                                removed += 1
                incoming_root = tenant_root / ".incoming"
                if incoming_root.is_dir() and not incoming_root.is_symlink():
                    for incoming in incoming_root.iterdir():
                        if incoming.is_file() and not incoming.is_symlink():
                            incoming.unlink()
                            removed += 1
        return {"restored": restored, "removed": removed}

    @_serialized
    def install(self, tenant_id: str, plugin_id: str, package_bytes: bytes, expected_sha256: str, actor_id: str) -> dict[str, Any]:
        self._validate_scope(tenant_id, plugin_id)
        self._validate_actor(actor_id)
        if (
            not isinstance(package_bytes, bytes)
            or not 1 <= len(package_bytes) <= MAX_PACKAGE_BYTES
        ):
            raise ValueError("package must be bytes between 1 byte and 5 MiB")
        if (
            not isinstance(expected_sha256, str)
            or len(expected_sha256) != 64
            or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256)
        ):
            raise ValueError("expected_sha256 must be a 64-character hexadecimal digest")
        declaration = self.metadata_store.get(tenant_id, plugin_id)
        if declaration is None:
            raise KeyError("Organization plugin declaration not found")
        if (
            not isinstance(declaration, dict)
            or not isinstance(declaration.get("version"), str)
            or not declaration["version"].strip()
            or not isinstance(declaration.get("permissions"), list)
            or any(not isinstance(item, str) for item in declaration["permissions"])
        ):
            raise ValueError("organization plugin declaration is malformed")
        actual = hashlib.sha256(package_bytes).hexdigest()
        if actual.lower() != expected_sha256.lower():
            raise ValueError("package SHA-256 digest does not match expected value")
        tenant_root = self._tenant_root(tenant_id)
        temp_root = tenant_root / ".incoming"
        temp_root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=temp_root, suffix=".zip", delete=False) as stream:
            stream.write(package_bytes)
            package_path = Path(stream.name)
        installed_path: Path | None = None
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
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute(
                    "SELECT version, permissions FROM tenant_plugins "
                    "WHERE tenant_id=? AND plugin_id=?",
                    (tenant_id, plugin_id),
                ).fetchone()
                if current is None:
                    raise KeyError("Organization plugin declaration was removed during installation")
                current_permissions = [
                    item for item in current["permissions"].split(",") if item
                ]
                if (
                    current["version"] != manifest.version
                    or sorted(current_permissions) != sorted(manifest.permissions)
                ):
                    raise ValueError("organization plugin declaration changed during installation")
                db.execute("INSERT INTO tenant_plugin_packages VALUES (?,?,?,?,?,?,?,?)",
                           (tenant_id, plugin_id, manifest.version, installed["path"], actual,
                            json.dumps(manifest.to_dict(), sort_keys=True), actor_id, self._now()))
                self._audit(db, tenant_id, plugin_id, manifest.version, "package_installed", actor_id)
            return {"plugin_id": plugin_id, "version": manifest.version, "sha256": actual,
                    "path": installed["path"], "executed": False, "status": "installed_metadata_only"}
        except Exception:
            if installed_path is not None:
                shutil.rmtree(installed_path, ignore_errors=True)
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
            (str(uuid4()), tenant_id, plugin_id, action, version, actor_id, self._now()))

    def list_versions(self, tenant_id: str, plugin_id: str) -> list[dict[str, Any]]:
        self._validate_scope(tenant_id, plugin_id)
        with self._connect() as db:
            rows = db.execute("SELECT version,sha256,installed_by,installed_at FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? ORDER BY installed_at DESC",
                              (tenant_id, plugin_id)).fetchall()
        return [dict(row) for row in rows]

    def _record(self, tenant_id: str, plugin_id: str, version: str) -> sqlite3.Row:
        self._validate_scope(tenant_id, plugin_id)
        if not isinstance(version, str) or not version.strip() or len(version) > 100:
            raise ValueError("valid package version is required")
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? AND version=?",
                             (tenant_id, plugin_id, version)).fetchone()
        if row is None:
            raise KeyError("Plugin package not found")
        return row

    def get_install_path(self, tenant_id: str, plugin_id: str, version: str) -> str:
        row = self._record(tenant_id, plugin_id, version)
        tenant_root = self._tenant_root(tenant_id).resolve()
        recorded_path = Path(row["install_path"])
        if recorded_path.is_symlink():
            raise PermissionError("installed package path must not be a symlink")
        path = recorded_path.resolve(strict=True)
        if tenant_root not in path.parents or not path.is_dir():
            raise PermissionError("installed package path is outside tenant storage")
        expected_root = (tenant_root / "installed" / plugin_id / version).resolve()
        if path != expected_root:
            raise PermissionError("installed package path does not match tenant package identity")
        return str(path)

    def health(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, object]:
        self._record(tenant_id, plugin_id, version)
        result = check_plugin_directory(
            self.get_install_path(tenant_id, plugin_id, version), plugin_id
        )
        return {**result, "version": version, "sha256": row["sha256"], "executed": False}

    @_serialized
    def uninstall(self, tenant_id: str, plugin_id: str, version: str, actor_id: str) -> bool:
        self._validate_scope(tenant_id, plugin_id)
        self._validate_actor(actor_id)
        row = self._record(tenant_id, plugin_id, version)
        recorded_path = Path(row["install_path"])
        if recorded_path.is_symlink():
            raise ValueError("refusing to remove a symlinked tenant package")
        path = recorded_path.resolve()
        tenant_root = self._tenant_root(tenant_id).resolve()
        if tenant_root not in path.parents or not path.is_dir():
            raise ValueError("refusing to remove a package outside this organization's storage root")
        removal_root = tenant_root / ".removing"
        removal_root.mkdir(parents=True, exist_ok=True)
        staged_path = removal_root / str(uuid4())
        operation_id = str(uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO tenant_plugin_fs_ops VALUES (?,?,?,?,?,?,?)",
                (operation_id, tenant_id, plugin_id, version, str(path), str(staged_path), self._now()),
            )
        path.rename(staged_path)
        try:
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute(
                    "SELECT install_path FROM tenant_plugin_packages "
                    "WHERE tenant_id=? AND plugin_id=? AND version=?",
                    (tenant_id, plugin_id, version),
                ).fetchone()
                if current is None or Path(current["install_path"]).resolve() != path:
                    raise RuntimeError("package metadata changed during uninstall")
                db.execute(
                    "DELETE FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? AND version=?",
                    (tenant_id, plugin_id, version),
                )
                self._audit(db, tenant_id, plugin_id, version, "package_uninstalled", actor_id)
        except Exception:
            if staged_path.exists() and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                staged_path.rename(path)
            elif staged_path.exists() or not path.exists():
                raise RuntimeError("unable to restore package after failed uninstall; recovery journal retained")
            with self._connect() as db:
                db.execute("DELETE FROM tenant_plugin_fs_ops WHERE op_id=?", (operation_id,))
            raise
        shutil.rmtree(staged_path)
        with self._connect() as db:
            db.execute("DELETE FROM tenant_plugin_fs_ops WHERE op_id=?", (operation_id,))
        return True
