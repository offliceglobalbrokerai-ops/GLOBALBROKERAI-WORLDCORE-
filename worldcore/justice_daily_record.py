"""Conservative mapper for daily records from justice.cz open data.

This module maps only fields described by the published API material. It does
not fetch detail links, infer decision type, infer judicial role, or establish
case identity from a docket string.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from worldcore.justice_detail_link import classify_daily_detail_link


class JusticeDailyRecordError(ValueError):
    """Raised when a daily source record has an invalid shape."""


def _optional_text(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise JusticeDailyRecordError(f"{field} must be text or null")
    value = value.strip()
    return value or None


def _optional_date(value: Any, field: str) -> str | None:
    text = _optional_text(value, field)
    if text is None:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise JusticeDailyRecordError(f"{field} must be an ISO date") from exc


def _string_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise JusticeDailyRecordError(f"{field} must be a list of strings")
    return [item for item in value if item.strip()]


def map_daily_record(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Map one API list item while retaining its source fields and limits.

    The output is an intermediate source-mapping object, not a complete
    court_decision_record. A separate verified source trace and decision type
    are required before promotion into the canonical corpus.
    """
    if not isinstance(payload, Mapping):
        raise JusticeDailyRecordError("daily decision must be a JSON object")

    court = _optional_text(payload.get("soud"), "soud")
    docket = _optional_text(payload.get("jednaciCislo"), "jednaciCislo")
    if court is None:
        raise JusticeDailyRecordError("soud is required")
    if docket is None:
        raise JusticeDailyRecordError("jednaciCislo is required")

    detail_link = classify_daily_detail_link(payload.get("odkaz"))

    return {
        "mapping_status": "source_metadata_only",
        "source_field_map": {
            "court_name_original": "soud",
            "source_identifier_raw": "jednaciCislo",
            "author_as_published": "autor",
            "ecli": "ecli",
            "decision_date": "datumVydani",
            "publication_date": "datumZverejneni",
            "subject_as_published": "predmetRizeni",
            "keywords": "klicovaSlova",
            "legal_provisions": "zminenaUstanoveni",
            "detail_uri_candidate": "odkaz",
            "detail_link_raw": "odkaz",
            "detail_endpoint_candidate": "odkaz",
        },
        "court_name_original": court,
        "source_identifier_raw": docket,
        "source_identifier_field": "jednaciCislo",
        "source_identifier_declared_label": "Spisová značka",
        "identifier_classification_status": "unverified",
        "file_number_raw": None,
        "author_as_published": _optional_text(payload.get("autor"), "autor"),
        "ecli": _optional_text(payload.get("ecli"), "ecli"),
        "decision_date": _optional_date(payload.get("datumVydani"), "datumVydani"),
        "publication_date": _optional_date(
            payload.get("datumZverejneni"), "datumZverejneni"
        ),
        "subject_as_published": _optional_text(
            payload.get("predmetRizeni"), "predmetRizeni"
        ),
        "keywords": _string_list(payload.get("klicovaSlova"), "klicovaSlova"),
        "legal_provisions": _string_list(
            payload.get("zminenaUstanoveni"), "zminenaUstanoveni"
        ),
        "detail_uri_candidate": payload.get("odkaz"),
        **detail_link,
        "decision_type": "unknown",
        "judicial_role": "unknown",
        "case_identity_established": False,
        "detail_fetched": False,
    }
