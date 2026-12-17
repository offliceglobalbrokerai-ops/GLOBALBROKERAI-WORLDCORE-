"""Permission validation helpers for package manifests."""

from __future__ import annotations

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.plugins.package_manifest import PackageManifest


def declared_permissions_are_granted(
    manifest: PackageManifest, policy: CapabilityPolicy
) -> bool:
    return all(policy.is_allowed(manifest.plugin_id, item) for item in manifest.permissions)


def grant_declared_permissions(
    manifest: PackageManifest, policy: CapabilityPolicy, requested: set[str]
) -> None:
    undeclared = requested.difference(manifest.permissions)
    if undeclared:
        raise ValueError(f"permissions not declared by package: {sorted(undeclared)}")
    for permission in requested:
        policy.grant(manifest.plugin_id, permission)
