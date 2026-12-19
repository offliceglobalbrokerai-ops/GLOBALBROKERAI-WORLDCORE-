"""Deterministic bounded boundary/adversarial JSON test-case generator.

This produces benign input variations for testing registered algorithms. It does
not generate executable code, exploit payloads, or claim complete fuzz coverage.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any


class AdversarialCaseGenerationError(ValueError):
    """Invalid seed cases or exceeded generation bounds."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise AdversarialCaseGenerationError("seed inputs must be finite JSON data") from exc


class AdversarialCaseGenerator:
    """Create reproducible boundary and adversarial cases from JSON seed objects."""

    def __init__(self, *, max_cases: int = 256, max_depth: int = 8,
                 max_string_length: int = 4096) -> None:
        for name, value in (("max_cases", max_cases), ("max_depth", max_depth),
                            ("max_string_length", max_string_length)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self.max_cases = max_cases
        self.max_depth = max_depth
        self.max_string_length = max_string_length

    def generate(self, *, hypothesis_id: str, plan_id: str,
                 seeds: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        for name, value in (("hypothesis_id", hypothesis_id), ("plan_id", plan_id)):
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise AdversarialCaseGenerationError(f"{name} must be canonical")
        if not isinstance(seeds, (tuple, list)) or not seeds:
            raise AdversarialCaseGenerationError("at least one seed object is required")

        output: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add(seed_index: int, path: str, tag: str, value: Any) -> None:
            if len(output) >= self.max_cases:
                return
            _canonical(value)
            fingerprint = hashlib.sha256(_canonical({
                "seed_index": seed_index, "path": path, "tag": tag, "input": value
            }).encode("utf-8")).hexdigest()
            if fingerprint in seen:
                return
            seen.add(fingerprint)
            output.append({
                "case_id": f"case-{len(output) + 1:04d}",
                "hypothesis_id": hypothesis_id,
                "plan_id": plan_id,
                "seed_index": seed_index,
                "path": path,
                "tag": tag,
                "input": value,
                "input_sha256": hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest(),
            })

        def walk(seed_index: int, value: Any, path: str, depth: int) -> None:
            if len(output) >= self.max_cases:
                return
            if depth > self.max_depth:
                return
            if isinstance(value, dict):
                add(seed_index, path, "boundary-empty-object", {})
                for key in sorted(value):
                    if not isinstance(key, str):
                        raise AdversarialCaseGenerationError("JSON object keys must be strings")
                    walk(seed_index, value[key], f"{path}.{key}", depth + 1)
            elif isinstance(value, list):
                add(seed_index, path, "boundary-empty-array", [])
                if value:
                    add(seed_index, path, "boundary-singleton-array", [value[0]])
                    for index, item in enumerate(value):
                        walk(seed_index, item, f"{path}[{index}]", depth + 1)
            elif isinstance(value, bool):
                add(seed_index, path, "adversarial-boolean-flip", not value)
            elif isinstance(value, int):
                add(seed_index, path, "boundary-zero", 0)
                add(seed_index, path, "boundary-negative-one", -1)
                add(seed_index, path, "boundary-adjacent-low", value - 1)
                add(seed_index, path, "boundary-adjacent-high", value + 1)
            elif isinstance(value, float):
                add(seed_index, path, "boundary-zero", 0.0)
                add(seed_index, path, "boundary-negative", -abs(value))
            elif isinstance(value, str):
                add(seed_index, path, "boundary-empty-string", "")
                add(seed_index, path, "adversarial-unicode", "雪é🙂")
                if len(value) < self.max_string_length:
                    add(seed_index, path, "boundary-extended-string",
                        value + ("x" * min(16, self.max_string_length - len(value))))
                else:
                    add(seed_index, path, "boundary-truncated-string",
                        value[:self.max_string_length])
            elif value is None:
                add(seed_index, path, "adversarial-null-alternative", "")
            else:
                raise AdversarialCaseGenerationError("unsupported seed value")

        for index, seed in enumerate(seeds):
            if not isinstance(seed, Mapping):
                raise AdversarialCaseGenerationError("each seed must be a JSON object")
            safe_seed = json.loads(_canonical(dict(seed)))
            add(index, "$", "seed-original", safe_seed)
            walk(index, safe_seed, "$", 0)
            if len(output) >= self.max_cases:
                break

        body = {
            "schema_version": 1,
            "hypothesis_id": hypothesis_id,
            "plan_id": plan_id,
            "seed_count": len(seeds),
            "case_count": len(output),
            "cases": output,
            "limitations": [
                "deterministic mutations are not exhaustive fuzzing",
                "generated cases have no expected outputs and require an independent oracle",
                "the generator does not execute candidate code",
                "all seed data is operator-supplied and provenance is not independently verified",
            ],
        }
        body["report_sha256"] = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        return body
