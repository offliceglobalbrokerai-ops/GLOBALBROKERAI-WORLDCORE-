"""Bounded raw-byte probe for the unverified Justice.cz finaldoc route.

This is an evidence-capture transport only. It does not interpret PDF/HTML/JSON,
follow redirects outside the same finaldoc UUID, or promote the route to a
verified API contract.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID


class JusticeDetailProbeError(RuntimeError):
    """Raised when a detail probe cannot be performed safely."""


@dataclass(frozen=True)
class JusticeRawDetailResponse:
    requested_uri: str
    final_uri: str
    status_code: int
    content_type: str
    etag: str | None
    last_modified: str | None
    retrieved_at_utc: str
    raw_body: bytes
    response_headers: tuple[tuple[str, str], ...]
    raw_response_sha256: str


def validate_finaldoc_candidate_uri(uri: str) -> str:
    if not isinstance(uri, str) or not uri:
        raise JusticeDetailProbeError("detail URI must be non-empty text")
    try:
        parsed = urlsplit(uri)
        hostname = parsed.hostname
        port = parsed.port
        candidate_id = parsed.path.removeprefix("/api/finaldoc/")
        parsed_uuid = UUID(candidate_id)
    except (ValueError, AttributeError) as exc:
        raise JusticeDetailProbeError("detail URI has an invalid UUID or authority") from exc
    if (
        parsed.scheme != "https"
        or hostname != "rozhodnuti.justice.cz"
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path != f"/api/finaldoc/{candidate_id}"
        or str(parsed_uuid) != candidate_id.lower()
        or parsed.query
        or parsed.fragment
    ):
        raise JusticeDetailProbeError("URI is not an allowed finaldoc candidate")
    return uri


class _SameFinaldocRedirect(HTTPRedirectHandler):
    def __init__(self, original_uri: str):
        self.original_uri = validate_finaldoc_candidate_uri(original_uri)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urljoin
        target = urljoin(req.full_url, newurl)
        validate_finaldoc_candidate_uri(target)
        if target != self.original_uri:
            raise JusticeDetailProbeError("redirect changed the finaldoc resource")
        return super().redirect_request(req, fp, code, msg, headers, target)


class SafeJusticeDetailProbe:
    """Fetch bounded raw bytes without assuming a response media type."""

    def __init__(self, *, timeout: float = 20.0,
                 max_bytes: int = 32 * 1024 * 1024, opener_factory=build_opener):
        if timeout <= 0 or max_bytes < 1:
            raise ValueError("invalid probe limits")
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.opener_factory = opener_factory

    def fetch(self, uri: str) -> JusticeRawDetailResponse:
        validate_finaldoc_candidate_uri(uri)
        opener = self.opener_factory(_SameFinaldocRedirect(uri))
        request = Request(
            uri,
            headers={
                "Accept": "application/pdf, application/json, text/html, "
                          "application/octet-stream;q=0.8, */*;q=0.1",
                "User-Agent": "GLOBALBROKERAI-WORLDCORE/justice-detail-probe",
            },
            method="GET",
        )
        try:
            response = opener.open(request, timeout=self.timeout)
        except HTTPError as exc:
            response = exc
        except (URLError, TimeoutError, JusticeDetailProbeError) as exc:
            raise JusticeDetailProbeError("detail probe request failed safely") from exc
        with response:
            final_uri = response.geturl()
            validate_finaldoc_candidate_uri(final_uri)
            if final_uri != uri:
                raise JusticeDetailProbeError("final response URI changed the resource")
            headers = response.headers
            declared = headers.get("Content-Length")
            if declared is not None:
                try:
                    if int(declared) > self.max_bytes:
                        raise JusticeDetailProbeError("detail response exceeds size limit")
                except ValueError as exc:
                    raise JusticeDetailProbeError("invalid Content-Length header") from exc
            body = response.read(self.max_bytes + 1)
            if len(body) > self.max_bytes:
                raise JusticeDetailProbeError("detail response exceeds size limit")
            status = response.getcode()
            pairs = tuple((str(k), str(v)) for k, v in headers.items())
            return JusticeRawDetailResponse(
                requested_uri=uri,
                final_uri=final_uri,
                status_code=status,
                content_type=headers.get("Content-Type", ""),
                etag=headers.get("ETag"),
                last_modified=headers.get("Last-Modified"),
                retrieved_at_utc=datetime.now(timezone.utc).isoformat(),
                raw_body=body,
                response_headers=pairs,
                raw_response_sha256=hashlib.sha256(body).hexdigest(),
            )
