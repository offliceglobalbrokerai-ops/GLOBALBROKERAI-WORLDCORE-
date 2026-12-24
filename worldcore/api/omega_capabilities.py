"""Read-only API for browsing the OMEGA capability catalog."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from worldcore.ai.omega_capabilities import OmegaCapabilityError, OmegaCapabilityRegistry

router = APIRouter(prefix="/omega/capabilities", tags=["omega-capabilities"])
_registry = OmegaCapabilityRegistry()


@router.get("")
def list_capabilities():
    """First click: list the 500 top-level OMEGA functions."""
    try:
        return {"count": 500, "functions": _registry.list_functions()}
    except OmegaCapabilityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/{function_id}")
def get_capability(function_id: str):
    """Second click: open a function and list its subfunctions."""
    try:
        normalized = str(function_id).zfill(3)
        subfunctions = [
            _registry.get_subfunction(normalized),
            _registry.get_subfunction(normalized),
        ]
        # The second record is read directly from the validated catalog.
        catalog = _registry._load()
        function = next(item for item in catalog["functions"] if item["function_id"] == normalized)
        return {
            "function_id": normalized,
            "title": function["title"],
            "subfunctions": function["subfunctions"],
        }
    except (OmegaCapabilityError, StopIteration) as exc:
        raise HTTPException(status_code=404, detail="OMEGA capability not found") from exc


@router.get("/{function_id}/subfunctions/{subfunction_id}")
def get_subfunction_detail(function_id: str, subfunction_id: str):
    """Third click: open the exact subfunction detail."""
    try:
        normalized = str(function_id).zfill(3)
        catalog = _registry._load()
        function = next(item for item in catalog["functions"] if item["function_id"] == normalized)
        subfunction = next(
            item for item in function["subfunctions"]
            if item["subfunction_id"] == subfunction_id
        )
        return {
            "function_id": normalized,
            "function_title": function["title"],
            "subfunction": subfunction,
        }
    except (OmegaCapabilityError, StopIteration) as exc:
        raise HTTPException(status_code=404, detail="OMEGA subfunction not found") from exc
