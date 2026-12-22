"""Live resource budgeting for AI CORE ONE.

The governor limits admission based on measured host resources. It does not
create memory, CPU cores, GPU capacity, or swap-backed worker capacity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from worldcore.ai.core_one import AICoreOne


@dataclass(frozen=True)
class ResourceSample:
    cpu_count: int
    memory_total_bytes: int
    memory_available_bytes: int
    cpu_load_percent: float | None = None


@dataclass(frozen=True)
class ResourceBudget:
    max_workers: int
    cpu_worker_limit: int
    memory_worker_limit: int
    pressure: str
    reason: str


class DeviceResourceGovernor:
    """Calculate and apply a conservative worker-admission budget."""

    def __init__(
        self,
        *,
        base_max_workers: int,
        reserve_memory_bytes: int = 1 << 30,
        bytes_per_worker: int = 512 << 20,
        cpu_utilization_target: float = 0.75,
    ) -> None:
        if isinstance(base_max_workers, bool) or not isinstance(base_max_workers, int) or base_max_workers < 1:
            raise ValueError("base_max_workers must be a positive integer")
        if isinstance(reserve_memory_bytes, bool) or not isinstance(reserve_memory_bytes, int) or reserve_memory_bytes < 0:
            raise ValueError("reserve_memory_bytes must be a non-negative integer")
        if isinstance(bytes_per_worker, bool) or not isinstance(bytes_per_worker, int) or bytes_per_worker < 1:
            raise ValueError("bytes_per_worker must be a positive integer")
        if (
            isinstance(cpu_utilization_target, bool)
            or not isinstance(cpu_utilization_target, (int, float))
            or not math.isfinite(cpu_utilization_target)
            or not 0 < cpu_utilization_target <= 1
        ):
            raise ValueError("cpu_utilization_target must be in (0, 1]")
        self.base_max_workers = base_max_workers
        self.reserve_memory_bytes = reserve_memory_bytes
        self.bytes_per_worker = bytes_per_worker
        self.cpu_utilization_target = float(cpu_utilization_target)
        self._last_budget: ResourceBudget | None = None

    @staticmethod
    def sample_system() -> ResourceSample:
        """Read physical/container memory and CPU count without counting swap."""
        cpu_count = max(1, os.cpu_count() or 1)
        total = available = 0
        try:
            with open("/proc/meminfo", encoding="ascii") as stream:
                values = {}
                for line in stream:
                    key, raw = line.split(":", 1)
                    if key in {"MemTotal", "MemAvailable"}:
                        values[key] = int(raw.strip().split()[0]) * 1024
                total = values.get("MemTotal", 0)
                available = values.get("MemAvailable", 0)
        except (OSError, ValueError, IndexError):
            pass

        for limit_path, current_path in (
            ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
            ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "/sys/fs/cgroup/memory/memory.usage_in_bytes"),
        ):
            try:
                with open(limit_path, encoding="ascii") as stream:
                    raw_limit = stream.read().strip()
                if raw_limit == "max":
                    continue
                limit = int(raw_limit)
                with open(current_path, encoding="ascii") as stream:
                    current = int(stream.read().strip())
                if 0 < limit < (1 << 60):
                    total = min(total, limit) if total else limit
                    cgroup_available = max(0, limit - current)
                    available = min(available, cgroup_available) if available else cgroup_available
                    break
            except (OSError, ValueError):
                continue

        load = None
        try:
            one_minute, _, _ = os.getloadavg()
            load = min(100.0, max(0.0, one_minute / cpu_count * 100.0))
        except (AttributeError, OSError):
            pass
        return ResourceSample(cpu_count, total, available, load)

    def evaluate(self, sample: ResourceSample) -> ResourceBudget:
        if not isinstance(sample, ResourceSample):
            raise TypeError("sample must be a ResourceSample")
        if (
            isinstance(sample.cpu_count, bool)
            or not isinstance(sample.cpu_count, int)
            or sample.cpu_count < 1
        ):
            raise ValueError("cpu_count must be a positive integer")
        for value, name in (
            (sample.memory_total_bytes, "memory_total_bytes"),
            (sample.memory_available_bytes, "memory_available_bytes"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if sample.memory_total_bytes and sample.memory_available_bytes > sample.memory_total_bytes:
            raise ValueError("available memory cannot exceed total memory")
        if sample.cpu_load_percent is not None and (
            isinstance(sample.cpu_load_percent, bool)
            or not isinstance(sample.cpu_load_percent, (int, float))
            or not math.isfinite(sample.cpu_load_percent)
            or not 0 <= sample.cpu_load_percent <= 100
        ):
            raise ValueError("cpu_load_percent must be between 0 and 100")

        cpu_limit = max(1, int(sample.cpu_count * self.cpu_utilization_target))
        memory_after_reserve = max(
            0, sample.memory_available_bytes - self.reserve_memory_bytes
        )
        memory_limit = max(1, memory_after_reserve // self.bytes_per_worker)
        limit = min(self.base_max_workers, cpu_limit, memory_limit)
        pressure = "normal"
        reasons = [f"cpu={cpu_limit}", f"memory={memory_limit}"]
        if sample.cpu_load_percent is not None and sample.cpu_load_percent >= 90:
            limit = max(1, limit - 1)
            pressure = "high"
            reasons.append("high_cpu_load")
        elif sample.cpu_load_percent is not None and sample.cpu_load_percent >= 75:
            pressure = "elevated"
            reasons.append("elevated_cpu_load")
        budget = ResourceBudget(
            max_workers=int(limit),
            cpu_worker_limit=cpu_limit,
            memory_worker_limit=int(memory_limit),
            pressure=pressure,
            reason=";".join(reasons),
        )
        self._last_budget = budget
        return budget

    def apply(
        self, core: AICoreOne, sample: ResourceSample | None = None
    ) -> ResourceBudget:
        """Apply a new admission ceiling; in-flight work is allowed to finish."""
        measured = sample if sample is not None else self.sample_system()
        budget = self.evaluate(measured)
        core.set_runtime_worker_limit(min(core.max_workers, budget.max_workers))
        return budget

    def snapshot(self) -> dict[str, object]:
        budget = self._last_budget
        return {
            "base_max_workers": self.base_max_workers,
            "reserve_memory_bytes": self.reserve_memory_bytes,
            "bytes_per_worker": self.bytes_per_worker,
            "last_budget": None if budget is None else {
                "max_workers": budget.max_workers,
                "cpu_worker_limit": budget.cpu_worker_limit,
                "memory_worker_limit": budget.memory_worker_limit,
                "pressure": budget.pressure,
                "reason": budget.reason,
            },
            "swap_counted_as_physical_memory": False,
        }
