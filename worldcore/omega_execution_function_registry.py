"""500-entry registry for OMEGA Execution & Automation Center."""
from __future__ import annotations

from typing import Any

OMEGA_EXECUTION_CENTER_ID = "omega.execution_operations_center"
OMEGA_EXECUTION_CENTER_NAME = "OMEGA Execution & Automation Center"

_GROUPS = [
    "příjem a registrace úloh",
    "analýza a příprava vykonávání",
    "oprávnění a bezpečnost provádění",
    "plánování a harmonogram",
    "řízení vykonávacích front",
    "spouštění operací",
    "automatizace pracovních procesů",
    "řetězení a koordinace úloh",
    "správa systémových zdrojů",
    "správa zařízení a prostředí",
    "integrace a externí konektory",
    "správa souborů a dokumentů",
    "databázové operace",
    "síťové a komunikační operace",
    "řízení změn a aktualizací",
    "chybové stavy a výjimky",
    "obnova a odolnost vykonávání",
    "monitoring a dohled",
    "evidence a audit vykonávání",
    "výsledky a kontrola kvality",
    "lidský zásah a schvalování",
    "AI řízení a inteligentní vykonávání",
    "uživatelské a podnikové operace",
    "výkon, optimalizace a škálování",
    "centrální řízení a propojení OMEGA",
]

_ACTIONS = [
    "požadavek přijmout",
    "zdroj požadavku ověřit",
    "vstupní údaje validovat",
    "rozsah operace určit",
    "identifikátor operace přidělit",
    "duplicitní požadavek odhalit",
    "prioritu stanovit",
    "termín provedení určit",
    "závislosti identifikovat",
    "potřebné zdroje určit",
    "proveditelnost posoudit",
    "bezpečnostní podmínky ověřit",
    "plán operace vytvořit",
    "plán zkontrolovat",
    "schválení vyžádat",
    "stav operace evidovat",
    "výsledek kroku ověřit",
    "chybu klasifikovat",
    "nápravný postup připravit",
    "výsledek předat",
]


class OmegaExecutionFunctionRegistry:
    """Stable catalog of 500 execution and automation subfunctions."""

    parent = {
        "function_id": OMEGA_EXECUTION_CENTER_ID,
        "name": OMEGA_EXECUTION_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
        "depends_on": [
            "pico.omega.central_brain",
            "omega.decision_center",
            "omega.governance_security_center",
        ],
    }

    def __init__(self) -> None:
        self._items = tuple(
            {
                "function_id": f"{OMEGA_EXECUTION_CENTER_ID}.{sequence:03d}",
                "parent_function_id": OMEGA_EXECUTION_CENTER_ID,
                "name": f"{group_name}: {action}",
                "kind": "subfunction",
                "sequence": sequence,
                "group_number": group_number,
                "group": group_name,
                "handler_key": f"domain_{group_number:02d}",
                "status": "registered",
            }
            for group_number, group_name in enumerate(_GROUPS, start=1)
            for action_index, action in enumerate(_ACTIONS, start=1)
            for sequence in [((group_number - 1) * 20) + action_index]
        )
        self.validate()

    def list_subfunctions(
        self, group_number: int | None = None
    ) -> list[dict[str, Any]]:
        if group_number is not None and (
            isinstance(group_number, bool)
            or not isinstance(group_number, int)
            or not 1 <= group_number <= 25
        ):
            raise ValueError("group_number must be an integer between 1 and 25")
        return [
            dict(item)
            for item in self._items
            if group_number is None or item["group_number"] == group_number
        ]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        return next(
            (
                dict(item)
                for item in self._items
                if item["function_id"] == function_id
            ),
            None,
        )

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._items]
        sequences = [item["sequence"] for item in self._items]
        if (
            len(self._items) != 500
            or len(ids) != len(set(ids))
            or sequences != list(range(1, 501))
        ):
            raise ValueError(
                "OMEGA Execution Center must contain exactly 500 unique "
                "ordered subfunctions"
            )
        if any(
            item["parent_function_id"] != self.parent["function_id"]
            for item in self._items
        ):
            raise ValueError("Execution Center subfunction parent linkage is invalid")
        group_counts = {
            number: sum(
                item["group_number"] == number for item in self._items
            )
            for number in range(1, 26)
        }
        if any(count != 20 for count in group_counts.values()):
            raise ValueError(
                "Each execution domain must contain exactly 20 subfunctions"
            )
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": 500,
            "linked_count": 500,
            "group_count": 25,
            "subfunctions_per_group": 20,
            "depends_on": list(self.parent["depends_on"]),
            "valid": True,
        }
