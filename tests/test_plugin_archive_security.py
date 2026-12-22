import zipfile

import pytest

from worldcore.plugins.archive import inspect_archive
from worldcore.plugins.errors import UnsafeArchiveError


def test_archive_rejects_parent_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr("../escape.txt", "no")
    with zipfile.ZipFile(archive_path) as archive, pytest.raises(UnsafeArchiveError):
        inspect_archive(archive)


def test_archive_requires_manifest(tmp_path):
    archive_path = tmp_path / "missing.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("README.md", "not a plugin")
    with zipfile.ZipFile(archive_path) as archive, pytest.raises(UnsafeArchiveError):
        inspect_archive(archive)


@pytest.mark.parametrize("name", [
    "./payload.txt",
    "folder/./payload.txt",
    "folder//payload.txt",
    "folder///payload.txt",
    "folder//",
])
def test_archive_rejects_noncanonical_path_components(tmp_path, name):
    archive_path = tmp_path / "noncanonical.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr(name, "payload")
    with zipfile.ZipFile(archive_path) as archive, pytest.raises(
        UnsafeArchiveError, match="unsafe archive path"
    ):
        inspect_archive(archive)


def test_archive_allows_normal_nested_files_and_directory_entries(tmp_path):
    archive_path = tmp_path / "normal.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr("assets/", "")
        archive.writestr("assets/icon.txt", "safe")
    with zipfile.ZipFile(archive_path) as archive:
        names = [entry.filename for entry in inspect_archive(archive)]
    assert names == ["plugin.json", "assets/", "assets/icon.txt"]
