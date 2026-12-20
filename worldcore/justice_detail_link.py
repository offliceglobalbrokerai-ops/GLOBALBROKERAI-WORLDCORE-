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
    parsed = urlsplit(uri)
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
