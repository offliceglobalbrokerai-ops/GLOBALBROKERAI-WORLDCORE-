"""Verified e-Sbírka amendment-instruction vocabulary subset.

Only codes and definitions explicitly present in the published OpenData manual
are included. This catalog is descriptive: it does not apply legal amendments.
"""
from __future__ import annotations

from typing import Any


SOURCE_URL = "https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.htm"
SOURCE_DATASET = 24

INSTRUCTION_CATALOG: dict[str, dict[str, Any]] = {
    "VKLADA": {
        "label_cs": "vkládá část (fragment nebo skupinu fragmentů)",
        "operation_class": "insert",
        "automatic_application": False,
        "verification": "documented",
    },
    "ZAMENUJE": {
        "label_cs": "zaměňuje část (střídá fragment nebo skupinu fragmentů novým zněním)",
        "operation_class": "replace",
        "automatic_application": False,
        "verification": "documented",
    },
}


def describe_instruction(code: str | None) -> dict[str, Any]:
    """Return a known source-backed definition or an explicit unknown result."""
    if not isinstance(code, str) or not code.strip():
        return {
            "code": code,
            "known": False,
            "operation_class": "unknown",
            "automatic_application": False,
        }
    normalized = code.strip()
    definition = INSTRUCTION_CATALOG.get(normalized)
    if definition is None:
        return {
            "code": normalized,
            "known": False,
            "operation_class": "unknown",
            "automatic_application": False,
        }
    return {"code": normalized, "known": True, **definition}
