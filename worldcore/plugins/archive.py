"""Safe ZIP package inspection and extraction."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path, PurePosixPath

from worldcore.plugins.errors import UnsafeArchiveError

MAX_FILES = 500
MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024


def inspect_archive(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    entries = archive.infolist()
    if len(entries) > MAX_FILES:
        raise UnsafeArchiveError("package contains too many files")
    total = 0
    seen: set[str] = set()
    for entry in entries:
        name = entry.filename
        # Validate the raw ZIP name before PurePosixPath normalizes it.
        # PurePosixPath collapses repeated separators and "." components, so
        # inspecting only path.parts would silently accept ambiguous aliases.
        path = PurePosixPath(name)
        mode = entry.external_attr >> 16
        raw_path = name[:-1] if name.endswith("/") else name
        raw_parts = raw_path.split("/") if raw_path else []
        if (
            not name
            or path.is_absolute()
            or "\\" in name
            or any(part in {"", ".", ".."} for part in raw_parts)
        ):
            raise UnsafeArchiveError(f"unsafe archive path: {name!r}")
        if path.parts[0].endswith(":"):
            raise UnsafeArchiveError("drive-qualified paths are not allowed")
        if stat.S_ISLNK(mode):
            raise UnsafeArchiveError("symbolic links are not allowed in plugin packages")
        if name in seen:
            raise UnsafeArchiveError(f"duplicate archive entry: {name}")
        seen.add(name)
        total += entry.file_size
        if total > MAX_UNCOMPRESSED_BYTES:
            raise UnsafeArchiveError("package expands beyond the configured size limit")
        if entry.flag_bits & 0x1:
            raise UnsafeArchiveError("encrypted archive entries are not supported")
    if "plugin.json" not in seen:
        raise UnsafeArchiveError("package is missing plugin.json")
    return entries


def extract_archive(archive: zipfile.ZipFile, destination: Path) -> None:
    entries = inspect_archive(archive)
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    for entry in entries:
        target = (destination / entry.filename).resolve()
        if root not in target.parents and target != root:
            raise UnsafeArchiveError("archive entry escapes installation directory")
        if entry.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(entry) as source, target.open("xb") as output:
            output.write(source.read(MAX_UNCOMPRESSED_BYTES + 1))
