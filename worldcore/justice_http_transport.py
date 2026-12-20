"""Bounded HTTPS JSON transport for the Czech justice open-data API."""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import (
    HTTPRedirectHandler,
    Request,
    build_opener,
)

from worldcore.justice_opendata_client import (
    JusticeOpenDataError,
    validate_api_uri,
)


class JusticeTransportError(RuntimeError):
    """Raised when a source response cannot be safely retrieved or decoded."""


_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class JusticeHttpResponse:
    """Verified transport envelope; raw bytes are retained for local archiving."""

    requested_uri: str
    final_uri: str
    status_code: int
    content_type: str
    etag: str | None
    last_modified: str | None
    retrieved_at_utc: str
    raw_body: bytes
    payload: Any
    response_headers: tuple[tuple[str, str], ...] = ()



class _SameHostRedirectHandler(HTTPRedirectHandler):
    """Permit redirects only within the official HTTPS API namespace."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        try:
            validate_api_uri(target)
        except JusticeOpenDataError as exc:
            raise JusticeTransportError("redirect left the official API scope") from exc
        return super().redirect_request(req, fp, code, msg, headers, target)


class SafeJusticeJsonTransport:
    """Fetch JSON with bounded response size, timeout and conservative retries."""

    def __init__(
        self,
        *,
        timeout: float = 20.0,
        max_bytes: int = 8 * 1024 * 1024,
        retries: int = 2,
        backoff_seconds: float = 0.5,
        user_agent: str = "GLOBALBROKERAI-WORLDCORE/justice-open-data (+local archival client)",
        opener=None,
        sleep=time.sleep,
        jitter=random.random,
    ) -> None:
        if timeout <= 0 or max_bytes < 1 or retries < 0 or backoff_seconds < 0:
            raise ValueError("invalid transport limits")
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.user_agent = user_agent
        self.opener = opener or build_opener(_SameHostRedirectHandler())
        self.sleep = sleep
        self.jitter = jitter

    def fetch_json(self, uri: str) -> Any:
        """Compatibility helper returning only the decoded JSON payload."""
        return self.fetch_response(uri).payload

    def fetch_response(self, uri: str) -> JusticeHttpResponse:
        """Fetch JSON and retain exact response bytes plus retrieval metadata."""
        from datetime import datetime, timezone

        try:
            validate_api_uri(uri)
        except JusticeOpenDataError as exc:
            raise JusticeTransportError("refusing a non-official API URI") from exc

        request = Request(
            uri,
            headers={"Accept": "application/json", "User-Agent": self.user_agent},
            method="GET",
        )

        for attempt in range(self.retries + 1):
            try:
                with self.opener.open(request, timeout=self.timeout) as response:
                    final_uri = response.geturl()
                    validate_api_uri(final_uri)
                    headers = response.headers
                    content_type = headers.get("Content-Type", "")
                    if "json" not in content_type.lower():
                        raise JusticeTransportError("source response is not JSON")
                    declared_length = headers.get("Content-Length")
                    if declared_length is not None:
                        try:
                            if int(declared_length) > self.max_bytes:
                                raise JusticeTransportError("source response exceeds size limit")
                        except ValueError as exc:
                            raise JusticeTransportError("invalid Content-Length header") from exc
                    body = response.read(self.max_bytes + 1)
                    if len(body) > self.max_bytes:
                        raise JusticeTransportError("source response exceeds size limit")
                    status = response.getcode() if hasattr(response, "getcode") else 200
                    etag = headers.get("ETag")
                    last_modified = headers.get("Last-Modified")
                    response_headers = tuple(
                        (str(key), str(value)) for key, value in headers.items()
                    )
                try:
                    payload = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise JusticeTransportError("source response is not valid UTF-8 JSON") from exc
                return JusticeHttpResponse(
                    requested_uri=uri,
                    final_uri=final_uri,
                    status_code=status,
                    content_type=content_type,
                    etag=etag,
                    last_modified=last_modified,
                    retrieved_at_utc=datetime.now(timezone.utc).isoformat(),
                    raw_body=body,
                    payload=payload,
                    response_headers=response_headers,
                )
            except HTTPError as exc:
                if exc.code not in _RETRYABLE_STATUS or attempt >= self.retries:
                    raise JusticeTransportError(f"justice API returned HTTP {exc.code}") from exc
            except URLError as exc:
                if attempt >= self.retries:
                    raise JusticeTransportError("justice API network request failed") from exc
            except TimeoutError as exc:
                if attempt >= self.retries:
                    raise JusticeTransportError("justice API request timed out") from exc

            delay = self.backoff_seconds * (2 ** attempt)
            delay *= 0.5 + max(0.0, min(1.0, float(self.jitter())))
            self.sleep(delay)

        raise JusticeTransportError("justice API retry loop exhausted")
