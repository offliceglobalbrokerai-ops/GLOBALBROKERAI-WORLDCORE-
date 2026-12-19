"""Deterministic, bounded proposal generation for numeric algorithm parameters.

This module mutates JSON configuration only. It never writes or executes source
code and cannot establish novelty or fitness without an external evaluation.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class EvolutionProposalError(ValueError):
    """Invalid proposal configuration or exceeded generation bounds."""


@dataclass(frozen=True)
class ParameterMutation:
    """One explicit numeric parameter change at a dotted object path."""

    path: str
    delta: int | float
    minimum: int | float
    maximum: int | float

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or not self.path or any(
            not _ID.fullmatch(part) for part in self.path.split(".")
        ):
            raise ValueError("path must contain canonical dotted identifiers")
        for name in ("delta", "minimum", "maximum"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if self.minimum > self.maximum:
            raise ValueError("minimum must not exceed maximum")
        if self.delta == 0:
            raise ValueError("delta must be non-zero")


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise EvolutionProposalError("configuration must be finite JSON data") from exc


def _set_path(config: dict[str, Any], path: str, value: int | float) -> None:
    parts = path.split(".")
    node: dict[str, Any] = config
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            raise EvolutionProposalError(f"mutation path is not an object path: {path}")
        node = child
    leaf = parts[-1]
    if leaf not in node:
        raise EvolutionProposalError(f"mutation parameter does not exist: {path}")
    if leaf not in node:
        raise EvolutionProposalError(f"mutation parameter does not exist: {path}")
    old = node[leaf]
    if isinstance(old, bool) or not isinstance(old, (int, float)) or not math.isfinite(old):
        raise EvolutionProposalError(f"mutation parameter is not finite numeric data: {path}")
    changed = old + value
    if isinstance(changed, float) and not math.isfinite(changed):
        raise EvolutionProposalError(f"mutation result is not finite: {path}")
    node[leaf] = changed


class AlgorithmEvolutionEngine:
    """Generate reproducible one-step parameter variants within explicit bounds."""

    def __init__(self, *, max_mutations: int = 64) -> None:
        if isinstance(max_mutations, bool) or not isinstance(max_mutations, int) or max_mutations <= 0:
            raise ValueError("max_mutations must be a positive integer")
        self.max_mutations = max_mutations

    def propose(self, *, base_id: str, base_config: Mapping[str, Any],
                mutations: Sequence[ParameterMutation]) -> dict[str, Any]:
        if not isinstance(base_id, str) or not _ID.fullmatch(base_id):
            raise EvolutionProposalError("base_id must be a canonical identifier")
        if not isinstance(base_config, Mapping) or not isinstance(mutations, (tuple, list)):
            raise EvolutionProposalError("base_config and mutations have invalid types")
        if not mutations:
            raise EvolutionProposalError("at least one mutation is required")
        if len(mutations) > self.max_mutations:
            raise EvolutionProposalError("mutation limit exceeded")
        _canonical(dict(base_config))
        seen_paths: set[str] = set()
        proposals: list[dict[str, Any]] = []
        for mutation in mutations:
            if not isinstance(mutation, ParameterMutation):
                raise EvolutionProposalError("all mutations must be ParameterMutation instances")
            if mutation.path in seen_paths:
                raise EvolutionProposalError("only one mutation per parameter is allowed")
            seen_paths.add(mutation.path)
            config = copy.deepcopy(dict(base_config))
            path_parts = mutation.path.split(".")
            node: Mapping[str, Any] = config
            for part in path_parts[:-1]:
                child = node.get(part)
                if not isinstance(child, Mapping):
                    raise EvolutionProposalError(f"mutation path is not an object path: {mutation.path}")
                node = child
            if path_parts[-1] not in node:
                raise EvolutionProposalError(f"mutation parameter does not exist: {mutation.path}")
            old = node[path_parts[-1]]
            if isinstance(old, bool) or not isinstance(old, (int, float)) or not math.isfinite(old):
                raise EvolutionProposalError(f"mutation parameter is not finite numeric data: {mutation.path}")
            value = old + mutation.delta
            if value < mutation.minimum or value > mutation.maximum:
                continue
            _set_path(config, mutation.path, mutation.delta)
            config_json = _canonical(config)
            fingerprint = hashlib.sha256(config_json.encode("utf-8")).hexdigest()
            proposals.append({
                "candidate_id": f"{base_id}-{fingerprint[:16]}",
                "base_id": base_id,
                "mutation": {
                    "path": mutation.path, "delta": mutation.delta,
                    "from": old, "to": value,
                    "minimum": mutation.minimum, "maximum": mutation.maximum,
                },
                "config": config,
                "config_sha256": fingerprint,
            })
        proposals.sort(key=lambda item: (item["mutation"]["path"], item["candidate_id"]))
        report: dict[str, Any] = {
            "schema_version": 1,
            "base_id": base_id,
            "base_config_sha256": hashlib.sha256(
                _canonical(dict(base_config)).encode("utf-8")
            ).hexdigest(),
            "generated": len(proposals),
            "rejected_by_bounds": len(mutations) - len(proposals),
            "proposals": proposals,
            "status": "proposals_generated",
            "limitations": [
                "numeric configuration variants only; no source-code generation or execution",
                "variants are not evidence of novelty, correctness, or improved performance",
                "candidate evaluation must be performed separately in a controlled environment",
            ],
        }
        report["report_sha256"] = hashlib.sha256(
            _canonical(report).encode("utf-8")
        ).hexdigest()
        return report
