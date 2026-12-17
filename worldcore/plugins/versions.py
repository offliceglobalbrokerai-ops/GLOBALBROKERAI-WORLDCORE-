"""Small strict semantic-version helpers; no third-party dependency required."""

from __future__ import annotations

import re

_VERSION = re.compile(r"^(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z.-]+))?$")


def parse_version(value: str) -> tuple[int, int, int, str | None]:
    match = _VERSION.fullmatch(value)
    if not match:
        raise ValueError(f"invalid semantic version: {value}")
    major, minor, patch, prerelease = match.groups()
    return int(major), int(minor), int(patch), prerelease


def version_satisfies(installed: str, requirement: str) -> bool:
    if requirement in {"", "*"}:
        return True
    try:
        return parse_version(installed) == parse_version(requirement)
    except ValueError:
        return False
