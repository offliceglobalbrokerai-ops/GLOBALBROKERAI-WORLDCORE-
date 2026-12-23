"""Safe ZIP package inspection and extraction."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

from worldcore.plugins.errors import UnsafeArchiveError

MAX_FILES = 500
MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024


def inspect_archive(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    entries = archive.infolist()
    if len(entries) > MAX_FILES:
        raise UnsafeArchiveError("package contains too many files")
    total = 0
    seen: set[str] = set()
    entry_kinds: dict[str, str] = {}
    for entry in entries:
        name = entry.filename
        path = PurePosixPath(name)
        windows_path = PureWindowsPath(name)
        mode = entry.external_attr >> 16
        if (
            not name
            or path.is_absolute()
            or windows_path.is_absolute()
            or bool(windows_path.drive)
            or ":" in name
            or "\\" in name
            or not path.parts
            or any(part in {"", ".", ".."} for part in path.parts)
        ):
            raise UnsafeArchiveError(f"unsafe archive path: {name!r}")
        if path.parts[0].endswith(":"):
            raise UnsafeArchiveError("drive-qualified paths are not allowed")
        if stat.S_ISLNK(mode):
            raise UnsafeArchiveError("symbolic links are not allowed in plugin packages")
        normalized = path.as_posix()
        raw_path = name[:-1] if name.endswith("/") else name
        if raw_path != normalized or name.endswith("//"):
            raise UnsafeArchiveError(f"non-canonical archive path: {name!r}")
        if normalized in seen:
            raise UnsafeArchiveError(f"duplicate archive entry: {name}")
        kind = "directory" if entry.is_dir() else "file"
        parents = [PurePosixPath(*path.parts[:index]).as_posix()
                   for index in range(1, len(path.parts))]
        if any(entry_kinds.get(parent) == "file" for parent in parents):
            raise UnsafeArchiveError("archive file entry is used as a parent directory")
        if kind == "file" and any(
            existing.startswith(normalized + "/") for existing in seen
        ):
            raise UnsafeArchiveError("archive directory entry conflicts with a file")
        seen.add(normalized)
        entry_kinds[normalized] = kind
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
    extracted_bytes = 0
    for entry in entries:
        target = (destination / entry.filename).resolve()
        if root not in target.parents and target != root:
            raise UnsafeArchiveError("archive entry escapes installation directory")
        if entry.is_dir():
            if entry.file_size != 0:
                raise UnsafeArchiveError("archive directory entry contains file data")
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        entry_bytes = 0
        with archive.open(entry) as source, target.open("xb") as output:
            while True:
                chunk = source.read(64 * 1024)
                if not chunk:
                    break
                entry_bytes += len(chunk)
                extracted_bytes += len(chunk)
                if entry_bytes > entry.file_size:
                    raise UnsafeArchiveError("archive entry expanded beyond its declared size")
                if extracted_bytes > MAX_UNCOMPRESSED_BYTES:
                    raise UnsafeArchiveError("package expands beyond the configured size limit")
                output.write(chunk)
        if entry_bytes != entry.file_size:
            raise UnsafeArchiveError("archive entry size does not match its directory metadata")
