"""Safe declarative plugin catalog and lifecycle operations."""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule


def _is_lower_identifier(value: str) -> bool:
    if not value or not "a" <= value[0] <= "z":
        return False
    separator_pending = False
    for character in value[1:]:
        if "a" <= character <= "z" or "0" <= character <= "9":
            separator_pending = False
        elif character in "._-" and not separator_pending:
            separator_pending = True
        else:
            return False
    return not separator_pending


@dataclass(frozen=True)
class PluginManifest:
    plugin_id: str
    version: str
    description: str = ""
    permissions: tuple[str, ...] = ()


class PluginEngine:
    """Manage plugin manifests without executing untrusted plugin code."""

    def __init__(
        self,
        registry: ModuleRegistry | None = None,
        policy: CapabilityPolicy | None = None,
    ) -> None:
        self.registry = registry or ModuleRegistry()
        self.policy = policy or CapabilityPolicy()
        self._manifests: dict[str, PluginManifest] = {}
        self._lock = RLock()

    def register(self, manifest: PluginManifest) -> PluginManifest:
        self._validate_manifest(manifest)
        with self._lock:
            if manifest.plugin_id in self._manifests:
                raise ValueError(f"plugin already registered: {manifest.plugin_id}")
            self.registry.register(
                _PluginModule(module_id=manifest.plugin_id, version=manifest.version)
            )
            self._manifests[manifest.plugin_id] = manifest
            return manifest

    def restore_manifest(self, manifest: PluginManifest) -> PluginManifest:
        """Restore persisted declarative metadata without executing plugin code."""
        self._validate_manifest(manifest)
        with self._lock:
            if manifest.plugin_id in self._manifests:
                raise ValueError(f"plugin already registered: {manifest.plugin_id}")
            registered = self.registry.get(manifest.plugin_id)
            if registered is None or registered.version != manifest.version:
                raise ValueError("persisted plugin manifest does not match kernel registry")
            self._manifests[manifest.plugin_id] = manifest
            return manifest

    def enable(self, plugin_id: str) -> RegisteredModule:
        with self._lock:
            self._require_plugin(plugin_id)
            return self.registry.enable(plugin_id)

    def disable(self, plugin_id: str) -> RegisteredModule:
        with self._lock:
            self._require_plugin(plugin_id)
            return self.registry.disable(plugin_id)

    def grant_permission(self, plugin_id: str, permission: str) -> None:
        with self._lock:
            manifest = self._require_plugin(plugin_id)
            if permission not in manifest.permissions:
                raise ValueError("permission is not declared in plugin manifest")
            self.policy.grant(plugin_id, permission)

    def revoke_permission(self, plugin_id: str, permission: str) -> bool:
        with self._lock:
            self._require_plugin(plugin_id)
            return self.policy.revoke(plugin_id, permission)

    def require_permission(self, plugin_id: str, permission: str) -> None:
        """Reject plugin operations unless the plugin is enabled and explicitly granted."""
        with self._lock:
            manifest = self._require_plugin(plugin_id)
            registered = self.registry.get(plugin_id)
            if registered is None or registered.state is not ModuleState.ENABLED:
                raise PermissionError(f"plugin is not enabled: {plugin_id}")
            if permission not in manifest.permissions:
                raise PermissionError(f"permission is not declared: {permission}")
            if not self.policy.is_allowed(plugin_id, permission):
                raise PermissionError(f"permission not granted: {permission}")

    def unregister(self, plugin_id: str) -> PluginManifest:
        with self._lock:
            manifest = self._require_plugin(plugin_id)
            self.registry.unregister(plugin_id)
            self.policy.revoke_all(plugin_id)
            del self._manifests[plugin_id]
            return manifest

    def get(self, plugin_id: str) -> dict[str, object] | None:
        with self._lock:
            manifest = self._manifests.get(plugin_id)
            if manifest is None:
                return None
            return self._as_dict(manifest, self.registry.get(plugin_id))

    def list_plugins(self) -> list[dict[str, object]]:
        with self._lock:
            return [
                self._as_dict(manifest, self.registry.get(plugin_id))
                for plugin_id, manifest in sorted(self._manifests.items())
            ]

    def _require_plugin(self, plugin_id: str) -> PluginManifest:
        manifest = self._manifests.get(plugin_id)
        if manifest is None:
            raise KeyError(f"unknown plugin: {plugin_id}")
        return manifest

    def _as_dict(
        self, manifest: PluginManifest, registered: RegisteredModule | None
    ) -> dict[str, object]:
        return {
            "plugin_id": manifest.plugin_id,
            "version": manifest.version,
            "description": manifest.description,
            "permissions": list(manifest.permissions),
            "granted_permissions": sorted(
                permission
                for permission in manifest.permissions
                if self.policy.is_allowed(manifest.plugin_id, permission)
            ),
            "state": registered.state.value if registered else "missing",
        }

    @staticmethod
    def _validate_manifest(manifest: PluginManifest) -> None:
        if not isinstance(manifest.plugin_id, str) or not _is_lower_identifier(manifest.plugin_id):
            raise ValueError("plugin_id must be a lowercase identifier")
        if not isinstance(manifest.version, str) or not manifest.version.strip():
            raise ValueError("version must be a non-empty string")
        if len(manifest.description) > 500:
            raise ValueError("description must be 500 characters or fewer")
        if len(set(manifest.permissions)) != len(manifest.permissions):
            raise ValueError("permissions must be unique")
        for permission in manifest.permissions:
            if not isinstance(permission, str) or not _is_lower_identifier(permission):
                raise ValueError("permissions must be lowercase capability identifiers")


@dataclass(frozen=True)
class _PluginModule:
    module_id: str
    version: str
