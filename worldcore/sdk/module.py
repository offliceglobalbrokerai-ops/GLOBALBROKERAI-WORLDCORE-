"""Stable starter interfaces for trusted in-process WORLDCORE modules."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from worldcore.kernel import Kernel, ModuleDescriptor, RegisteredModule


class WorldCoreModule(ABC):
    """Base class for trusted modules supplied by the host application.

    Subclasses are ordinary Python code and execute in the host process when
    passed to PluginRuntime. This base class is not a security sandbox.
    """

    module_id: str
    version: str

    @abstractmethod
    def start(self) -> None:
        """Initialize the module."""

    @abstractmethod
    def stop(self) -> None:
        """Release resources owned by the module."""


@dataclass(frozen=True)
class ModuleRegistration:
    """Declarative metadata used to register a module with the kernel."""

    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


def register_module(
    kernel: Kernel, registration: ModuleRegistration
) -> RegisteredModule:
    """Register module metadata without importing or executing module code."""
    return kernel.register_module(
        registration.module_id,
        registration.version,
        registration.dependencies,
    )
