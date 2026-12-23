"""Thread-safe application-level resource quotas and reservations.

CPU is represented by abstract scheduler units, not operating-system CPU shares.
Memory values are accounting estimates in MiB, not enforced process limits.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from threading import RLock
from uuid import uuid4


@dataclass(frozen=True)
class ResourceLimits:
    cpu_units: int
    memory_mb: int


@dataclass(frozen=True)
class ResourceReservation:
    reservation_id: str
    module_id: str
    cpu_units: int
    memory_mb: int
    tenant_id: str | None = None


class ResourceManager:
    """Atomically accounts global and per-module resource budgets."""

    def __init__(self, *, cpu_units: int = 1000, memory_mb: int = 4096) -> None:
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        self._capacity = ResourceLimits(cpu_units, memory_mb)
        self._module_limits: dict[str, ResourceLimits] = {}
        self._tenant_limits: dict[str, ResourceLimits] = {}
        self._reservations: dict[str, ResourceReservation] = {}
        self._lock = RLock()

    def set_module_limits(
        self, module_id: str, *, cpu_units: int, memory_mb: int
    ) -> ResourceLimits:
        self._validate_module_id(module_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        if cpu_units > self._capacity.cpu_units or memory_mb > self._capacity.memory_mb:
            raise ValueError("module limits cannot exceed global capacity")
        limits = ResourceLimits(cpu_units, memory_mb)
        with self._lock:
            used = self._usage_for(module_id)
            if used.cpu_units > cpu_units or used.memory_mb > memory_mb:
                raise ValueError("new limits cannot be lower than current reservations")
            self._module_limits[module_id] = limits
        return limits

    def set_tenant_limits(
        self, tenant_id: str, *, cpu_units: int, memory_mb: int
    ) -> ResourceLimits:
        self._validate_tenant_id(tenant_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        if cpu_units > self._capacity.cpu_units or memory_mb > self._capacity.memory_mb:
            raise ValueError("tenant limits cannot exceed global capacity")
        limits = ResourceLimits(cpu_units, memory_mb)
        with self._lock:
            used = self._usage_for(tenant_id=tenant_id)
            if used.cpu_units > cpu_units or used.memory_mb > memory_mb:
                raise ValueError("new tenant limits cannot be lower than current reservations")
            self._tenant_limits[tenant_id] = limits
        return limits

    def reserve(
        self, module_id: str, *, cpu_units: int, memory_mb: int,
        tenant_id: str | None = None,
    ) -> ResourceReservation:
        self._validate_module_id(module_id)
        self._validate_amount(cpu_units, "cpu_units")
        self._validate_amount(memory_mb, "memory_mb")
        with self._lock:
            limits = self._module_limits.get(module_id)
            if limits is None:
                raise PermissionError("module has no explicit resource limits")
            module_used = self._usage_for(module_id)
            global_used = self._usage_total()
            if module_used.cpu_units + cpu_units > limits.cpu_units:
                raise ValueError("module CPU quota exceeded")
            if module_used.memory_mb + memory_mb > limits.memory_mb:
                raise ValueError("module memory quota exceeded")
            if global_used.cpu_units + cpu_units > self._capacity.cpu_units:
                raise ValueError("global CPU capacity exceeded")
            if global_used.memory_mb + memory_mb > self._capacity.memory_mb:
                raise ValueError("global memory capacity exceeded")
            if tenant_id is not None:
                self._validate_tenant_id(tenant_id)
                tenant_limits = self._tenant_limits.get(tenant_id)
                if tenant_limits is None:
                    raise PermissionError("tenant has no explicit resource limits")
                tenant_used = self._usage_for(tenant_id=tenant_id)
                if tenant_used.cpu_units + cpu_units > tenant_limits.cpu_units:
                    raise ValueError("tenant CPU quota exceeded")
                if tenant_used.memory_mb + memory_mb > tenant_limits.memory_mb:
                    raise ValueError("tenant memory quota exceeded")
            reservation = ResourceReservation(
                str(uuid4()), module_id, cpu_units, memory_mb, tenant_id
            )
            self._reservations[reservation.reservation_id] = reservation
            return reservation

    def release(self, reservation_id: str) -> bool:
        with self._lock:
            return self._reservations.pop(reservation_id, None) is not None

    def usage(
        self, module_id: str | None = None, *, tenant_id: str | None = None
    ) -> ResourceLimits:
        if tenant_id is not None:
            self._validate_tenant_id(tenant_id)
        with self._lock:
            return self._usage_for(module_id, tenant_id)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            total = self._usage_total()
            return {
                "accounting_only": True,
                "enforced_by_os": False,
                "capacity": {
                    "cpu_units": self._capacity.cpu_units,
                    "memory_mb": self._capacity.memory_mb,
                },
                "used": {"cpu_units": total.cpu_units, "memory_mb": total.memory_mb},
                "active_reservations": len(self._reservations),
                "tenants": {
                    tenant_id: {
                        "limits": {
                            "cpu_units": limits.cpu_units,
                            "memory_mb": limits.memory_mb,
                        },
                        "used": {
                            "cpu_units": self._usage_for(tenant_id=tenant_id).cpu_units,
                            "memory_mb": self._usage_for(tenant_id=tenant_id).memory_mb,
                        },
                    }
                    for tenant_id, limits in sorted(self._tenant_limits.items())
                },
                "modules": {
                    module_id: {
                        "limits": {
                            "cpu_units": limits.cpu_units,
                            "memory_mb": limits.memory_mb,
                        },
                        "used": {
                            "cpu_units": self._usage_for(module_id).cpu_units,
                            "memory_mb": self._usage_for(module_id).memory_mb,
                        },
                    }
                    for module_id, limits in sorted(self._module_limits.items())
                },
            }

    def _usage_for(
        self, module_id: str | None = None, tenant_id: str | None = None
    ) -> ResourceLimits:
        items = (
            item for item in self._reservations.values()
            if (module_id is None or item.module_id == module_id)
            and (tenant_id is None or item.tenant_id == tenant_id)
        )
        cpu = sum(item.cpu_units for item in items)
        items = (
            item for item in self._reservations.values()
            if (module_id is None or item.module_id == module_id)
            and (tenant_id is None or item.tenant_id == tenant_id)
        )
        memory = sum(item.memory_mb for item in items)
        return ResourceLimits(cpu, memory)

    def _usage_total(self) -> ResourceLimits:
        return self._usage_for()

    @staticmethod
    def _validate_tenant_id(tenant_id: str) -> None:
        if (
            not isinstance(tenant_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", tenant_id)
        ):
            raise ValueError("tenant_id must be a canonical ASCII identifier")

    @staticmethod
    def _validate_amount(value: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")

    @staticmethod
    def _validate_module_id(module_id: str) -> None:
        if (
            not isinstance(module_id, str)
            or not module_id
            or len(module_id) > 128
            or not module_id[0].islower()
            or any(not (char.islower() or char.isdigit() or char in "._-") for char in module_id)
        ):
            raise ValueError("module_id must be a lowercase identifier")
