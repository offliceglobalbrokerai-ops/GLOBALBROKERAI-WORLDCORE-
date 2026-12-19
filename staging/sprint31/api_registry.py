from __future__ import annotations

from dataclasses import dataclass
import re

_VERSION = re.compile(r"^v[1-9][0-9]*$")
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True, slots=True)
class ApiOperation:
    operation_id: str
    method: str
    path: str
    version: str
    owner: str
    authenticated: bool = True
    tenant_scoped: bool = True


class ApiRegistry:
    """Isolated contract registry; it does not install runtime routes."""

    def __init__(self) -> None:
        self._operations: dict[str, ApiOperation] = {}
        self._routes: dict[tuple[str, str], str] = {}

    def register(self, operation: ApiOperation) -> None:
        if not operation.operation_id or not operation.owner:
            raise ValueError("operation_id and owner are required")
        if operation.method not in _METHODS:
            raise ValueError("unsupported HTTP method")
        if not _VERSION.fullmatch(operation.version):
            raise ValueError("invalid API version")
        if not operation.path.startswith("/api/") or "?" in operation.path:
            raise ValueError("API path must be a canonical /api/ path")
        if "//" in operation.path or ".." in operation.path:
            raise ValueError("non-canonical API path")
        if operation.authenticated and not operation.tenant_scoped:
            raise ValueError("authenticated operations must declare tenant scope")

        route = (operation.method, operation.path)
        existing_id = self._routes.get(route)
        if existing_id is not None and existing_id != operation.operation_id:
            raise ValueError("route collision")
        existing = self._operations.get(operation.operation_id)
        if existing is not None and existing != operation:
            raise ValueError("operation_id collision")

        self._operations[operation.operation_id] = operation
        self._routes[route] = operation.operation_id

    def get(self, operation_id: str) -> ApiOperation:
        return self._operations[operation_id]

    def snapshot(self) -> tuple[ApiOperation, ...]:
        return tuple(self._operations[key] for key in sorted(self._operations))
