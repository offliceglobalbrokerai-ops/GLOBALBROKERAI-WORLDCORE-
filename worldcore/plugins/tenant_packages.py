"""Tenant-isolated local ZIP package storage; plugin code is never executed."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from worldcore.plugins.health import check_plugin_directory
from worldcore.plugins.installer import PackageInstaller
from worldcore.plugins.package_manifest import PackageManifest


MAX_PACKAGE_BYTES = 5 * 1024 * 1024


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

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _tenant_root(self, tenant_id: str) -> Path:
        digest = hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()
        root = (self.root / digest).resolve()
        if self.root.resolve() not in root.parents:
            raise ValueError("invalid tenant storage path")
        root.mkdir(parents=True, exist_ok=True)
        return root

    def install(self, tenant_id: str, plugin_id: str, package_bytes: bytes, expected_sha256: str, actor_id: str) -> dict[str, Any]:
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

    def execution_info(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, Any]:
        """Return the installed package root and immutable manifest for a guarded launch."""
        row = self._record(tenant_id, plugin_id, version)
        install_path = Path(row["install_path"]).resolve(strict=True)
        tenant_root = self._tenant_root(tenant_id).resolve(strict=True)
        if tenant_root not in install_path.parents or not install_path.is_dir():
            raise ValueError("plugin package path is outside the tenant installation root")
        manifest = json.loads(row["manifest"])
        if manifest.get("plugin_id") != plugin_id or manifest.get("version") != version:
            raise ValueError("installed package manifest does not match package identity")
        entrypoint = manifest.get("entrypoint")
        if not isinstance(entrypoint, str) or not entrypoint.strip():
            raise ValueError("plugin package has no declared entrypoint")
        return {"package_root": str(install_path), "entrypoint": entrypoint, "manifest": manifest}

    def health(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, object]:
        row = self._record(tenant_id, plugin_id, version)
        result = check_plugin_directory(row["install_path"], plugin_id)
        return {**result, "version": version, "sha256": row["sha256"], "executed": False}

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
