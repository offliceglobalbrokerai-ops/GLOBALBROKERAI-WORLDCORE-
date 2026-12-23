"""Read-only product facade over the existing WORLDCORE kernel package."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

@dataclass(frozen=True)
class Component:
    name: str
    path: str
    present: bool
    purpose: str

_COMPONENTS = (
    ("Kernel runtime", "runtime.py", "Coordinates kernel runtime lifecycle."),
    ("Module registry", "registry.py", "Tracks registered kernel modules."),
    ("Execution gateway", "execution.py", "Defines the guarded execution request boundary."),
    ("Supervisor", "supervisor.py", "Tracks execution supervision and lifecycle."),
    ("Health monitor", "health.py", "Reports kernel health information."),
    ("Durable store", "store.py", "Persists kernel state and recovery metadata."),
    ("Linux sandbox profile", "linux_sandbox_profile.py", "Describes Linux sandbox configuration; not proof of isolation."),
    ("Linux seccomp", "linux_seccomp.py", "Contains Linux syscall-filter support."),
)

class KernelProduct:
    """Safe inspection interface for the existing kernel source tree."""
    def __init__(self, kernel_dir: str | Path | None = None) -> None:
        self.kernel_dir = Path(kernel_dir) if kernel_dir else Path(__file__).resolve().parents[1] / "kernel"

    def components(self) -> list[Component]:
        return [Component(name, str(self.kernel_dir / filename), (self.kernel_dir / filename).is_file(), purpose) for name, filename, purpose in _COMPONENTS]

    def status(self) -> dict[str, Any]:
        components = self.components()
        present = sum(item.present for item in components)
        return {
            "product": "GLOBALBROKERAI Kernel Core", "version": "0.1.0",
            "status": "ready_for_local_inspection" if present == len(components) else "incomplete",
            "components_present": present, "components_expected": len(components),
            "components": [asdict(item) for item in components],
            "execution_enabled": False, "sandbox_verified": False,
            "notes": [
                "Inspection shell only; not a security certification.",
                "Execution controls remain disabled until an independently reviewed sandbox is configured.",
                "Component presence does not imply production readiness or successful runtime tests.",
            ],
        }
