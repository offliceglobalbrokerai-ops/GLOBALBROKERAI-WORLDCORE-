"""Conservative client primitives for the Czech Ministry of Justice open-data API."""
from __future__ import annotations
from collections.abc import Callable, Iterator, Mapping
from typing import Any
from urllib.parse import urlencode

BASE_URL = "https://rozhodnuti.justice.cz/api/opendata"
DEFAULT_MAX_PAGES_PER_DAY = 100_000

class JusticeOpenDataError(ValueError):
    """Invalid API coordinates or response shape."""

def _check_year(year: int) -> None:
    if not isinstance(year, int) or year < 1900 or year > 2200:
        raise JusticeOpenDataError("year is outside the supported range")

def years_url() -> str:
    return BASE_URL

def months_url(year: int) -> str:
    _check_year(year)
    return f"{BASE_URL}/{year}"

def days_url(year: int, month: int) -> str:
    _check_year(year)
    if not 1 <= month <= 12:
        raise JusticeOpenDataError("month must be between 1 and 12")
    return f"{BASE_URL}/{year}/{month:02d}"

def day_page_url(year: int, month: int, day: int, page: int = 0) -> str:
    _check_year(year)
    if not 1 <= month <= 12:
        raise JusticeOpenDataError("month must be between 1 and 12")
    if not 1 <= day <= 31:
        raise JusticeOpenDataError("day must be between 1 and 31")
    if page < 0:
        raise JusticeOpenDataError("page must be zero or greater")
    return f"{BASE_URL}/{year}/{month:02d}/{day:02d}?{urlencode({'page': page})}"

def extract_records(payload: Any) -> list[Any]:
    """Preserve record content; fail closed on unknown response envelopes."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, Mapping):
        for key in ("data", "items", "results", "decisions", "content"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise JusticeOpenDataError("unrecognized page response; preserve payload for review")

def iter_day_pages(fetch_json: Callable[[str], Any], year: int, month: int, day: int,
                   *, max_pages: int = DEFAULT_MAX_PAGES_PER_DAY
                   ) -> Iterator[tuple[int, Any, list[Any]]]:
    """Yield page number, raw payload and records; stop at first empty page."""
    if max_pages < 1:
        raise JusticeOpenDataError("max_pages must be at least 1")
    for page in range(max_pages):
        payload = fetch_json(day_page_url(year, month, day, page))
        records = extract_records(payload)
        if not records:
            return
        yield page, payload, records
    raise JusticeOpenDataError("max_pages reached; pagination may be incomplete")

def record_detail_uri(record: Mapping[str, Any]) -> str | None:
    """Return a supplied detail URI as data; callers must validate its host."""
    for key in ("detail", "detailUrl", "detail_url", "url", "uri"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None



def extract_catalog_entries(payload: Any, *, id_key: str, count_key: str,
                            link_key: str) -> list[dict[str, Any]]:
    """Validate a year/month/day catalogue while preserving source fields."""
    if not isinstance(payload, list):
        raise JusticeOpenDataError("catalogue response must be a JSON list")
    entries: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, Mapping):
            raise JusticeOpenDataError("catalogue entry must be an object")
        identifier = item.get(id_key)
        count = item.get(count_key)
        link = item.get(link_key)
        if identifier is None or type(count) is not int or count < 0:
            raise JusticeOpenDataError("catalogue entry has invalid identifier or count")
        if not isinstance(link, str) or not link:
            raise JusticeOpenDataError("catalogue entry has no link")
        validate_api_uri(link)
        entries.append(dict(item))
    return entries


def validate_api_uri(uri: str) -> str:
    """Accept only HTTPS links on the official API host and under its API path."""
    from urllib.parse import urlsplit

    if not isinstance(uri, str):
        raise JusticeOpenDataError("API URI must be text")
    parsed = urlsplit(uri)
    try:
        port = parsed.port
    except ValueError as exc:
        raise JusticeOpenDataError("URI has an invalid port") from exc
    valid_api_path = (parsed.path == "/api/opendata"
                      or parsed.path.startswith("/api/opendata/"))
    if (parsed.scheme != "https" or parsed.hostname != "rozhodnuti.justice.cz"
            or port not in (None, 443) or parsed.username or parsed.password
            or not valid_api_path or parsed.fragment):
        raise JusticeOpenDataError("URI is outside the official HTTPS API scope")
    return uri


def declared_count(entries: list[Mapping[str, Any]], *, count_key: str) -> int:
    """Sum source-declared counts; this is not a unique-decision count."""
    total = 0
    for entry in entries:
        value = entry.get(count_key)
        if type(value) is not int or value < 0:
            raise JusticeOpenDataError("invalid declared count")
        total += value
    return total
