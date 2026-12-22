"""Registry for auditable security mechanisms; registration is not activation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, slots=True)
class Mechanism:
    mechanism_id: str
    problem: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    dependencies: tuple[str, ...]
    trust_boundary: str
    invariants: tuple[str, ...]
    cost: str
    threats: tuple[str, ...]
    tests: tuple[str, ...]
    evidence: tuple[str, ...] = ()
    version: str = "0.1.0"
    deprecation_path: str = "retain-compatible-adapter-until-major-version"

    def __post_init__(self) -> None:
        required = (self.mechanism_id, self.problem, self.trust_boundary,
                    self.cost, self.version, self.deprecation_path)
        if not all(value.strip() for value in required):
            raise ValueError("mechanism contract has blank required fields")
        if not self.invariants or not self.tests:
            raise ValueError("mechanism requires invariants and test references")


class MechanismRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Mechanism] = {}

    def register(self, mechanism: Mechanism) -> None:
        if mechanism.mechanism_id in self._items:
            raise ValueError(f"duplicate mechanism: {mechanism.mechanism_id}")
        missing = set(mechanism.dependencies) - self._items.keys()
        if missing:
            raise ValueError(f"unregistered dependencies: {sorted(missing)}")
        self._items[mechanism.mechanism_id] = mechanism

    def get(self, mechanism_id: str) -> Mechanism:
        return self._items[mechanism_id]

    def all(self) -> tuple[Mechanism, ...]:
        return tuple(self._items.values())

    def validate_batch(self, mechanisms: Iterable[Mechanism]) -> None:
        staged = dict(self._items)
        for item in mechanisms:
            if item.mechanism_id in staged:
                raise ValueError(f"duplicate mechanism: {item.mechanism_id}")
            missing = set(item.dependencies) - staged.keys()
            if missing:
                raise ValueError(f"unregistered dependencies: {sorted(missing)}")
            staged[item.mechanism_id] = item
