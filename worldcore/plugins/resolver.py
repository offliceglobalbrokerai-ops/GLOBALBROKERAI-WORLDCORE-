"""Deterministic dependency checks for already-installed plugin packages."""

from __future__ import annotations

from worldcore.plugins.errors import DependencyResolutionError
from worldcore.plugins.versions import version_satisfies


def validate_dependencies(
    dependencies: dict[str, str], installed: dict[str, str], *, installing_id: str | None = None
) -> None:
    for dependency_id, requirement in sorted(dependencies.items()):
        if dependency_id == installing_id:
            raise DependencyResolutionError("a plugin cannot depend on itself")
        actual = installed.get(dependency_id)
        if actual is None or not version_satisfies(actual, requirement):
            raise DependencyResolutionError(
                f"dependency {dependency_id!r} requires {requirement!r}; installed version: {actual!r}"
            )
