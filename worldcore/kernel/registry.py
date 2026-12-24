"""Thread-safe module registry with dependency-aware lifecycle transitions."""

from dataclasses import dataclass
from enum import Enum
import re
from threading import RLock
from typing import Protocol


class ModuleState(str, Enum):
    REGISTERED = "registered"
    ENABLED = "enabled"
    DISABLED = "disabled"


class WorldcoreModule(Protocol):
    module_id: str
    version: str


@dataclass(frozen=True)
class RegisteredModule:
    module_id: str
    version: str
    state: ModuleState = ModuleState.REGISTERED
    dependencies: tuple[str, ...] = ()
    dependency_constraints: tuple[tuple[str, str], ...] = ()
    kernel_api_constraint: str = "*"


_VERSION_CORE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
_CONSTRAINT_TERM = re.compile(r"^(>=|<=|>|<|==|=)?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


def _version_core(value: str) -> tuple[int, int, int]:
    match = _VERSION_CORE.fullmatch(value)
    if match is None:
        raise ValueError("version constraints require stable semantic versions MAJOR.MINOR.PATCH")
    return tuple(int(part) for part in match.groups())


def _validate_constraint(constraint: str) -> None:
    if constraint == "*":
        return
    if not isinstance(constraint, str) or not constraint or constraint != constraint.strip():
        raise ValueError("dependency version constraint must be a non-empty canonical string")
    for term in constraint.split(","):
        term = term.strip()
        if term.startswith("^") or term.startswith("~"):
            _version_core(term[1:])
        elif _CONSTRAINT_TERM.fullmatch(term) is None:
            raise ValueError("dependency constraint must use *, ^, ~ or comma-separated semantic version comparisons")


def _version_satisfies(version: str, constraint: str) -> bool:
    if constraint == "*":
        return True
    candidate = _version_core(version)
    for term in constraint.split(","):
        term = term.strip()
        if term.startswith("^"):
            lower = _version_core(term[1:])
            upper = (
                (lower[0] + 1, 0, 0) if lower[0] > 0
                else (0, lower[1] + 1, 0) if lower[1] > 0
                else (0, 0, lower[2] + 1)
            )
            if not lower <= candidate < upper:
                return False
            continue
        if term.startswith("~"):
            lower = _version_core(term[1:])
            upper = (lower[0], lower[1] + 1, 0)
            if not lower <= candidate < upper:
                return False
            continue
        match = _CONSTRAINT_TERM.fullmatch(term)
        if match is None:
            raise ValueError("invalid dependency version constraint")
        operator = match.group(1) or "=="
        expected = tuple(int(part) for part in match.groups()[1:])
        checks = {
            ">=": candidate >= expected, "<=": candidate <= expected,
            ">": candidate > expected, "<": candidate < expected,
            "=": candidate == expected, "==": candidate == expected,
        }
        if not checks[operator]:
            return False
    return True
class ModuleRegistry:
    """Metadata-only registry; it never imports or executes module code."""

    def __init__(self, *, kernel_api_version: str = "1.0.0") -> None:
        _version_core(kernel_api_version)
        self.kernel_api_version = kernel_api_version
        self._modules: dict[str, RegisteredModule] = {}
        self._lock = RLock()

    def register(
        self, module: WorldcoreModule, *, dependencies: tuple[str, ...] = (),
        dependency_constraints: dict[str, str] | None = None,
        kernel_api_constraint: str = "*",
    ) -> RegisteredModule:
        module_id = getattr(module, "module_id", "")
        version = getattr(module, "version", "")
        if (
            not isinstance(module_id, str)
            or len(module_id) > 128
            or not _valid_identifier(module_id)
        ):
            raise ValueError("module_id must be a lowercase identifier of at most 128 characters")
        if (
            not isinstance(version, str)
            or not version
            or version != version.strip()
            or len(version) > 100
            or not version.isascii()
            or any(ord(character) < 33 or ord(character) > 126 for character in version)
        ):
            raise ValueError("version must be a canonical printable ASCII value of at most 100 characters")
        if (
            not isinstance(dependencies, tuple)
            or len(dependencies) > 128
            or any(not isinstance(item, str) for item in dependencies)
        ):
            raise ValueError("dependencies must be a tuple of at most 128 module identifiers")
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("module dependencies must be unique")
        if module_id in dependencies:
            raise ValueError("a module cannot depend on itself")
        if any(not _valid_identifier(item) or len(item) > 128 for item in dependencies):
            raise ValueError("dependencies must be lowercase module identifiers of at most 128 characters")
        constraints = {} if dependency_constraints is None else dependency_constraints
        if not isinstance(constraints, dict) or any(
            not isinstance(key, str) or key not in dependencies for key in constraints
        ):
            raise ValueError("dependency constraints must reference declared dependencies")
        for constraint in constraints.values():
            _validate_constraint(constraint)
        _validate_constraint(kernel_api_constraint)

        with self._lock:
            if module_id in self._modules:
                raise ValueError(f"module already registered: {module_id}")
            missing = [item for item in dependencies if item not in self._modules]
            if missing:
                raise ValueError(f"unknown module dependencies: {', '.join(missing)}")
            entry = RegisteredModule(
                module_id=module_id,
                version=version,
                dependencies=tuple(sorted(dependencies)),
                dependency_constraints=tuple(sorted(constraints.items())),
                kernel_api_constraint=kernel_api_constraint,
            )
            self._modules[module_id] = entry
            return entry

    def enable(self, module_id: str) -> RegisteredModule:
        with self._lock:
            current = self._require(module_id)
            constraints = dict(current.dependency_constraints)
            if not _version_satisfies(self.kernel_api_version, current.kernel_api_constraint):
                raise ValueError(
                    f"module requires Kernel API {current.kernel_api_constraint}; "
                    f"running Kernel API is {self.kernel_api_version}"
                )
            unavailable = [
                dependency
                for dependency in current.dependencies
                if (
                    self._modules[dependency].state is not ModuleState.ENABLED
                    or not _version_satisfies(
                        self._modules[dependency].version,
                        constraints.get(dependency, "*"),
                    )
                )
            ]
            if unavailable:
                raise ValueError(
                    f"dependencies must be enabled and satisfy version constraints: {', '.join(unavailable)}"
                )
            return self._replace_state(current, ModuleState.ENABLED)

    def disable(self, module_id: str) -> RegisteredModule:
        with self._lock:
            current = self._require(module_id)
            active_dependents = [
                item.module_id
                for item in self._modules.values()
                if item.state is ModuleState.ENABLED and module_id in item.dependencies
            ]
            if active_dependents:
                raise ValueError(
                    f"enabled dependents must be disabled first: {', '.join(sorted(active_dependents))}"
                )
            return self._replace_state(current, ModuleState.DISABLED)

    def unregister(self, module_id: str) -> RegisteredModule:
        with self._lock:
            current = self._require(module_id)
            if current.state is ModuleState.ENABLED:
                raise ValueError("disable the module before unregistering it")
            dependents = [
                item.module_id
                for item in self._modules.values()
                if module_id in item.dependencies
            ]
            if dependents:
                raise ValueError(
                    f"remove dependent modules first: {', '.join(sorted(dependents))}"
                )
            del self._modules[module_id]
            return current

    def get(self, module_id: str) -> RegisteredModule | None:
        with self._lock:
            return self._modules.get(module_id)

    def list_modules(self) -> list[RegisteredModule]:
        with self._lock:
            return sorted(self._modules.values(), key=lambda item: item.module_id)

    def restore(self, module_id: str, state: ModuleState) -> RegisteredModule:
        """Restore persisted state after dependencies have been registered."""
        with self._lock:
            current = self._require(module_id)
            if state is ModuleState.ENABLED:
                constraints = dict(current.dependency_constraints)
                if not _version_satisfies(self.kernel_api_version, current.kernel_api_constraint):
                    raise ValueError(
                        f"module requires Kernel API {current.kernel_api_constraint}; "
                        f"running Kernel API is {self.kernel_api_version}"
                    )
                unavailable = [
                    dependency
                    for dependency in current.dependencies
                    if (
                        self._modules[dependency].state is not ModuleState.ENABLED
                        or not _version_satisfies(
                            self._modules[dependency].version,
                            constraints.get(dependency, "*"),
                        )
                    )
                ]
                if unavailable:
                    raise ValueError("cannot restore module before its dependencies")
            if state is ModuleState.DISABLED and any(
                item.state is ModuleState.ENABLED and module_id in item.dependencies
                for item in self._modules.values()
            ):
                raise ValueError("cannot disable a module with enabled dependents")
            return self._replace_state(current, state)

    def _require(self, module_id: str) -> RegisteredModule:
        current = self._modules.get(module_id)
        if current is None:
            raise KeyError(f"unknown module: {module_id}")
        return current

    def _replace_state(
        self, current: RegisteredModule, state: ModuleState
    ) -> RegisteredModule:
        updated = RegisteredModule(
            module_id=current.module_id,
            version=current.version,
            state=state,
            dependencies=current.dependencies,
            dependency_constraints=current.dependency_constraints,
            kernel_api_constraint=current.kernel_api_constraint,
        )
        self._modules[current.module_id] = updated
        return updated


def _valid_identifier(value: str) -> bool:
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
