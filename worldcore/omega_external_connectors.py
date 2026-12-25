"""Fail-closed outbound connector transport for OMEGA.

Provider endpoints and bearer credentials are configured only by the host
environment. Callers cannot choose a host, inject headers, or read secrets.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ExternalConnectorError(RuntimeError):
    """Sanitized connector error safe to return through the API."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OmegaExternalConnectorTransport:
    """Bounded HTTPS JSON transport with exact-host allowlisting and env secrets."""

    _IDENTIFIER = re.compile(r"^[a-z][a-z0-9_-]{1,62}$")
    _METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
    _MAX_REQUEST_BYTES = 256 * 1024
    _MAX_RESPONSE_BYTES = 1024 * 1024
    _TIMEOUT_SECONDS = 8

    def __init__(self, environ=None) -> None:
        self._environ = os.environ if environ is None else environ
        self._opener = build_opener(_NoRedirect)

    @staticmethod
    def request_fingerprint(payload: dict[str, Any] | list[Any] | None,
                            query: dict[str, Any] | None = None) -> str:
        canonical = json.dumps(
            {"payload": payload, "query": query or {}},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    @staticmethod
    def _prefix(connector_id: str) -> str:
        if (
            not isinstance(connector_id, str)
            or not OmegaExternalConnectorTransport._IDENTIFIER.fullmatch(connector_id)
        ):
            raise ValueError("connector_id must be a lowercase identifier")
        return "WORLDCORE_CONNECTOR_" + connector_id.upper().replace("-", "_") + "_"

    def list_connectors(self) -> dict[str, Any]:
        names = set()
        for key in self._environ:
            match = re.fullmatch(r"WORLDCORE_CONNECTOR_([A-Z0-9_-]+)_BASE_URL", key)
            if match:
                names.add(match.group(1).lower())
        rows = []
        for name in sorted(names):
            prefix = "WORLDCORE_CONNECTOR_" + name.upper().replace("-", "_") + "_"
            raw_url = self._environ.get(prefix + "BASE_URL", "")
            allowed = {
                item.strip().lower()
                for item in self._environ.get(prefix + "ALLOWED_HOSTS", "").split(",")
                if item.strip()
            }
            try:
                parsed = urlsplit(raw_url)
                configured = bool(
                    raw_url and parsed.scheme == "https" and parsed.hostname
                    and not parsed.username and not parsed.password
                    and not parsed.query and not parsed.fragment
                    and parsed.hostname.lower() in allowed
                    and parsed.port in (None, 443)
                    and re.fullmatch(r"/[A-Za-z0-9._~/-]*", parsed.path)
                    and not any(part in {".", ".."} for part in parsed.path.split("/"))
                )
            except ValueError:
                parsed = urlsplit("")
                configured = False
            rows.append({
                "connector_id": name,
                "configured": configured,
                "host": parsed.hostname,
                "bearer_token_configured": bool(self._environ.get(prefix + "TOKEN")),
                "allowed_host_configured": bool(
                    parsed.hostname and parsed.hostname.lower() in allowed
                ),
                "secret_values_exposed": False,
            })
        return {
            "configured_count": len(rows),
            "ready_count": sum(
                row["configured"] and row["bearer_token_configured"] for row in rows
            ),
            "connectors": rows,
            "configuration_source": "process_environment",
            "secret_persistence": "none",
        }

    def _configuration(self, connector_id: str):
        prefix = self._prefix(connector_id)
        raw_url = self._environ.get(prefix + "BASE_URL", "").strip()
        token = self._environ.get(prefix + "TOKEN", "").strip()
        allowed_hosts = {
            item.strip().lower()
            for item in self._environ.get(prefix + "ALLOWED_HOSTS", "").split(",")
            if item.strip()
        }
        if not raw_url or not token or not allowed_hosts:
            raise ExternalConnectorError("Connector is not fully configured")
        parsed = urlsplit(raw_url)
        if (
            parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.hostname.lower() not in allowed_hosts
            or parsed.port not in (None, 443)
            or not re.fullmatch(r"/[A-Za-z0-9._~/-]*", parsed.path)
            or any(part in {".", ".."} for part in parsed.path.split("/"))
        ):
            raise ExternalConnectorError("Connector base URL failed HTTPS allowlist validation")
        base_path = parsed.path.rstrip("/")
        return parsed, token, base_path

    def call(
        self,
        connector_id: str,
        method: str,
        path: str,
        payload: dict[str, Any] | list[Any] | None = None,
        query: dict[str, str | int | float | bool] | None = None,
        approved: bool = False,
        approval_reference: str | None = None,
    ) -> dict[str, Any]:
        method = str(method).upper()
        if method not in self._METHODS:
            raise ValueError("Unsupported external HTTP method")
        parsed, token, base_path = self._configuration(connector_id)
        if (
            not isinstance(path, str)
            or not re.fullmatch(r"/[A-Za-z0-9._~/-]*", path)
            or path.startswith("//")
            or any(part in {".", ".."} for part in path.split("/"))
        ):
            raise ValueError("path must be a relative absolute-path under the configured connector")
        if method != "GET" and (approved is not True or not isinstance(approval_reference, str)
                                or not approval_reference.strip()):
            raise PermissionError(
                "External write requires explicit approval and an approval reference"
            )
        if query is not None and (
            not isinstance(query, dict) or len(query) > 50
            or any(not isinstance(k, str) or not isinstance(v, (str, int, float, bool))
                   for k, v in query.items())
        ):
            raise ValueError("query must contain at most 50 scalar values")
        if payload is not None and not isinstance(payload, (dict, list)):
            raise ValueError("payload must be a JSON object or array")
        if method == "GET" and payload is not None:
            raise ValueError("GET requests must not include a body")
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        if body is not None and len(body) > self._MAX_REQUEST_BYTES:
            raise ValueError("External request payload exceeds 256 KiB")
        base = parsed._replace(path=base_path + path, query="", fragment="")
        url = urlunsplit(base)
        if query:
            url += "?" + urlencode(query)
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "GLOBALBROKERAI-OMEGA/1.0",
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        if approval_reference:
            headers["Idempotency-Key"] = approval_reference[:200]
        request = Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=self._TIMEOUT_SECONDS) as response:
                raw = response.read(self._MAX_RESPONSE_BYTES + 1)
                status_code = response.status
                content_type = response.headers.get("Content-Type", "")
                request_id = (
                    response.headers.get("X-Request-Id")
                    or response.headers.get("Request-Id")
                )
        except HTTPError as exc:
            raise ExternalConnectorError(
                f"External provider returned HTTP {exc.code}"
            ) from None
        except (URLError, TimeoutError, OSError) as exc:
            raise ExternalConnectorError(
                "External provider connection failed or timed out"
            ) from None
        if len(raw) > self._MAX_RESPONSE_BYTES:
            raise ExternalConnectorError("External provider response exceeded 1 MiB")
        decoded: Any = None
        if raw:
            text = raw.decode("utf-8", errors="replace")
            if "json" in content_type.lower():
                try:
                    decoded = json.loads(text)
                except json.JSONDecodeError:
                    raise ExternalConnectorError(
                        "External provider returned invalid JSON"
                    ) from None
            else:
                decoded = text[:16_384]
        return {
            "connector_id": connector_id,
            "http_status": status_code,
            "provider_request_id": request_id,
            "response": decoded,
            "external_data_transmitted": method != "GET" or body is not None or bool(query),
            "secret_values_exposed": False,
            "secret_values_persisted": False,
            "approval_reference": approval_reference if method != "GET" else None,
        }
