import zipfile

import pytest

from worldcore.plugins.archive import inspect_archive
from worldcore.plugins.errors import UnsafeArchiveError


def test_archive_rejects_parent_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr("../escape.txt", "no")
    with zipfile.ZipFile(archive_path) as archive:
        with pytest.raises(UnsafeArchiveError):
            inspect_archive(archive)


def test_archive_requires_manifest(tmp_path):
    archive_path = tmp_path / "missing.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("README.md", "not a plugin")
    with zipfile.ZipFile(archive_path) as archive:
        with pytest.raises(UnsafeArchiveError):
            inspect_archive(archive)
