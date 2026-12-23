import io
import zipfile

import pytest

from worldcore.plugins.archive import extract_archive
from worldcore.plugins.errors import UnsafeArchiveError


def _archive(path):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr("payload.bin", b"x")
    return zipfile.ZipFile(path)


def test_extractor_rejects_actual_stream_larger_than_declared_entry(tmp_path, monkeypatch):
    archive = _archive(tmp_path / "package.zip")
    original_open = archive.open

    def oversized_open(entry, *args, **kwargs):
        if entry.filename == "payload.bin":
            return io.BytesIO(b"x" * 1024)
        return original_open(entry, *args, **kwargs)

    monkeypatch.setattr(archive, "open", oversized_open)
    try:
        with pytest.raises(UnsafeArchiveError, match="declared size"):
            extract_archive(archive, tmp_path / "out")
    finally:
        archive.close()


def test_extractor_rejects_actual_stream_shorter_than_declared_entry(tmp_path, monkeypatch):
    archive = _archive(tmp_path / "package.zip")
    original_open = archive.open

    def truncated_open(entry, *args, **kwargs):
        if entry.filename == "payload.bin":
            return io.BytesIO(b"")
        return original_open(entry, *args, **kwargs)

    monkeypatch.setattr(archive, "open", truncated_open)
    try:
        with pytest.raises(UnsafeArchiveError, match="does not match"):
            extract_archive(archive, tmp_path / "out")
    finally:
        archive.close()
