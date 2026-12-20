"""Strict validation for public Justice.cz decision-page links.

This validates only the public UI route observed on the official portal. It
does not infer or implement an undocumented JSON/PDF detail API endpoint.
"""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from uuid import UUID


class JusticeDetailLinkError(ValueError):
    """Raised when a candidate decision-page URI is outside the known route."""


def validate_public_decision_page_uri(uri: str) -> str:
    """Accept the observed official /rozhodnuti/?id=<UUID> page route only."""
    if not isinstance(uri, str) or not uri:
        raise JusticeDetailLinkError("detail URI must be non-empty text")
    try:
        parsed = urlsplit(uri)
    except ValueError as exc:
        raise JusticeDetailLinkError("detail URI is malformed") from exc
    try:
        port = parsed.port
    except ValueError as exc:
        raise JusticeDetailLinkError("detail URI has an invalid port") from exc
    if (
        parsed.scheme != "https"
        or parsed.hostname != "rozhodnuti.justice.cz"
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path != "/rozhodnuti/"
        or parsed.fragment
    ):
        raise JusticeDetailLinkError("detail URI is outside the observed official page route")
    try:
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise JusticeDetailLinkError("detail URI query string is malformed") from exc
    if set(query) != {"id"} or len(query["id"]) != 1:
        raise JusticeDetailLinkError("detail URI must contain exactly one id parameter")
    try:
        UUID(query["id"][0])
    except (ValueError, AttributeError) as exc:
        raise JusticeDetailLinkError("detail id must be a UUID") from exc
    return uri



def classify_daily_detail_link(raw_value: object) -> dict[str, object]:
    """Classify a daily API 'odkaz' without changing or fetching its raw value.

    A valid public-page URI proves only that the value matches the observed
    HTML route shape. It does not prove that the page belongs to this record,
    nor does it establish a JSON/PDF endpoint.
    """
    result: dict[str, object] = {
        "detail_link_raw": raw_value,
        "detail_link_classification_status": "missing",
        "detail_link_validated_uri": None,
        "detail_link_validation_error": None,
        "source_detail_page_id": None,
    }
    if raw_value is None:
        return result
    if not isinstance(raw_value, str):
        result["detail_link_classification_status"] = "rejected"
        result["detail_link_validation_error"] = "detail link must be text or null"
        return result
    if not raw_value:
        return result
    try:
        validated = validate_public_decision_page_uri(raw_value)
        parsed = urlsplit(validated)
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    except JusticeDetailLinkError as exc:
        result["detail_link_classification_status"] = "rejected"
        result["detail_link_validation_error"] = str(exc)
        return result
    result.update({
        "detail_link_classification_status": "route_shape_validated_source_binding_unverified",
        "detail_link_validated_uri": validated,
        "source_detail_page_id": query["id"][0],
    })
    return result
