"""Portable host and resource discovery for the OMEGA universal runtime.

This module uses only the Python standard library. Hardware values are estimates
and are reported as observations, never as deployment guarantees.
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


def _memory_bytes() -> tuple[int | None, int | None]:
    total = available = None
    if sys.platform.startswith("linux"):
        try:
            values: dict[str, int] = {}
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                key, raw = line.split(":", 1)
                parts = raw.strip().split()
                if parts and key in {"MemTotal", "MemAvailable"}:
                    values[key] = int(parts[0]) * 1024
            total = values.get("MemTotal")
            available = values.get("MemAvailable")
        except (OSError, ValueError, IndexError):
            pass

    if total is None:
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0 and page_size > 0:
                total = pages * page_size
        except (AttributeError, OSError, ValueError):
            pass

    if available is None and total is not None:
        # Conservative fallback: do not mistake total RAM for currently free RAM.
        available = None
    return total, available


@dataclass(frozen=True)
class RuntimeEnvironment:
    os_name: str
    os_release: str
    architecture: str
    python_version: str
    cpu_count: int
    memory_total_bytes: int | None
    memory_available_bytes: int | None
    disk_total_bytes: int | None
    disk_free_bytes: int | None
    is_android: bool
    is_termux: bool
    container_hint: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def detect_environment(path: str | os.PathLike[str] = ".") -> RuntimeEnvironment:
    system = platform.system().lower() or sys.platform
    android = (
        "ANDROID_ROOT" in os.environ
        or "ANDROID_DATA" in os.environ
        or "android" in platform.platform().lower()
    )
    prefix = os.environ.get("PREFIX", "")
    termux = android and ("com.termux" in prefix or "termux" in prefix.lower())
    total, available = _memory_bytes()
    try:
        usage = shutil.disk_usage(Path(path).resolve())
        disk_total, disk_free = usage.total, usage.free
    except OSError:
        disk_total = disk_free = None
    return RuntimeEnvironment(
        os_name="android" if android else system,
        os_release=platform.release(),
        architecture=platform.machine() or "unknown",
        python_version=platform.python_version(),
        cpu_count=max(1, os.cpu_count() or 1),
        memory_total_bytes=total,
        memory_available_bytes=available,
        disk_total_bytes=disk_total,
        disk_free_bytes=disk_free,
        is_android=android,
        is_termux=termux,
        container_hint=Path("/.dockerenv").exists() or "container" in os.environ,
    )
