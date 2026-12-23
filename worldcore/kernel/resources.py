"""Thread-safe tenant and module resource accounting.

CPU units and memory are accounting estimates only; this manager does not
apply operating-system CPU, memory, namespace, or syscall enforcement.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from uuid import uuid4


@dataclass(frozen=True)
class ResourceLimits:
    cpu_units: int
    memory_mb: int


@dataclass(frozen=True)
class ResourceReservation:
    reservation_id: str
    tenant_id: str
    module_id: str
    cpu_units: int
    memory_mb: int


class ResourceManager:
    """Atomically accounts global, per-tenant, and per-tenant/module budgets."""

    def __init__(self, *, cpu_units: int = 1000, memory_mb: int = 4096) -> None:
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        self._capacity = ResourceLimits(cpu_units, memory_mb)
        self._module_limits: dict[tuple[str, str], ResourceLimits] = {}
        self._reservations: dict[str, ResourceReservation] = {}
        self._lock = RLock()

    def set_module_limits(
        self, module_id: str, *, cpu_units: int, memory_mb: int,
        tenant_id: str = "default",
    ) -> ResourceLimits:
        self._validate_scope(tenant_id, module_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        if cpu_units > self._capacity.cpu_units or memory_mb > self._capacity.memory_mb:
            raise ValueError("module limits cannot exceed global capacity")
        limits = ResourceLimits(cpu_units, memory_mb)
        key = (tenant_id, module_id)
        with self._lock:
            used = self._usage_for(module_id, tenant_id)
            if used.cpu_units > cpu_units or used.memory_mb > memory_mb:
                raise ValueError("new limits cannot be lower than current reservations")
            self._module_limits[key] = limits
        return limits

    def ensure_module_limits(
        self, module_id: str, *, cpu_units: int, memory_mb: int,
        tenant_id: str = "default",
    ) -> ResourceLimits:
        """Install conservative defaults only when an explicit scope is absent.

        Existing operator-defined limits are never overwritten. The operation
        is atomic so concurrent first executions cannot race to replace policy.
        """
        self._validate_scope(tenant_id, module_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        if cpu_units > self._capacity.cpu_units or memory_mb > self._capacity.memory_mb:
            raise ValueError("module limits cannot exceed global capacity")
        key = (tenant_id, module_id)
        with self._lock:
            existing = self._module_limits.get(key)
            if existing is not None:
                return existing
            limits = ResourceLimits(cpu_units, memory_mb)
            self._module_limits[key] = limits
            return limits

    def reserve(
        self, module_id: str, *, cpu_units: int, memory_mb: int,
        tenant_id: str = "default",
    ) -> ResourceReservation:
        self._validate_scope(tenant_id, module_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        key = (tenant_id, module_id)
        with self._lock:
            limits = self._module_limits.get(key)
            if limits is None:
                raise PermissionError("tenant/module has no explicit resource limits")
            scoped_used = self._usage_for(module_id, tenant_id)
            global_used = self._usage_total()
            if scoped_used.cpu_units + cpu_units > limits.cpu_units:
                raise ValueError("tenant/module CPU quota exceeded")
            if scoped_used.memory_mb + memory_mb > limits.memory_mb:
                raise ValueError("tenant/module memory quota exceeded")
            if global_used.cpu_units + cpu_units > self._capacity.cpu_units:
                raise ValueError("global CPU capacity exceeded")
            if global_used.memory_mb + memory_mb > self._capacity.memory_mb:
                raise ValueError("global memory capacity exceeded")
            reservation = ResourceReservation(
                str(uuid4()), tenant_id, module_id, cpu_units, memory_mb
            )
            self._reservations[reservation.reservation_id] = reservation
            return reservation

    def release(self, reservation_id: str) -> bool:
        with self._lock:
            return self._reservations.pop(reservation_id, None) is not None

    def usage(
        self, module_id: str | None = None, *, tenant_id: str | None = None,
    ) -> ResourceLimits:
        with self._lock:
            return self._usage_for(module_id, tenant_id)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            total = self._usage_total()
            scopes = {}
            for (tenant_id, module_id), limits in sorted(self._module_limits.items()):
                used = self._usage_for(module_id, tenant_id)
                scopes[f"{tenant_id}:{module_id}"] = {
                    "tenant_id": tenant_id,
                    "module_id": module_id,
                    "limits": {"cpu_units": limits.cpu_units, "memory_mb": limits.memory_mb},
                    "used": {"cpu_units": used.cpu_units, "memory_mb": used.memory_mb},
                }
            return {
                "accounting_only": True,
                "enforced_by_os": False,
                "capacity": {
                    "cpu_units": self._capacity.cpu_units,
                    "memory_mb": self._capacity.memory_mb,
                },
                "used": {"cpu_units": total.cpu_units, "memory_mb": total.memory_mb},
                "active_reservations": len(self._reservations),
                "tenant_modules": scopes,
            }

    def _usage_for(
        self, module_id: str | None, tenant_id: str | None,
    ) -> ResourceLimits:
        selected = [
            item for item in self._reservations.values()
            if (module_id is None or item.module_id == module_id)
            and (tenant_id is None or item.tenant_id == tenant_id)
        ]
        return ResourceLimits(
            sum(item.cpu_units for item in selected),
            sum(item.memory_mb for item in selected),
        )

    def _usage_total(self) -> ResourceLimits:
        return self._usage_for(None, None)

    @staticmethod
    def _validate_amount(value: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")

    @staticmethod
    def _validate_scope(tenant_id: str, module_id: str) -> None:
        if (
            not isinstance(tenant_id, str) or not tenant_id
            or tenant_id != tenant_id.strip() or len(tenant_id) > 128
        ):
            raise ValueError("tenant_id must be a non-empty identifier of at most 128 characters")
        if (
            not isinstance(module_id, str) or not module_id
            or len(module_id) > 128 or not module_id[0].islower()
            or any(not (char.islower() or char.isdigit() or char in "._-") for char in module_id)
        ):
            raise ValueError("module_id must be a lowercase identifier")
