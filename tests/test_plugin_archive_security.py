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


@pytest.mark.parametrize(
    "entries",
    [
        [("plugin.json", "{}"), ("folder//item.txt", "one")],
        [("plugin.json", "{}"), ("folder/./item.txt", "one")],
        [("plugin.json", "{}"), ("same.txt", "one"), ("same.txt/", "")],
        [("plugin.json", "{}"), ("node", "file"), ("node/child.txt", "child")],
        [("plugin.json", "{}"), ("node/child.txt", "child"), ("node", "file")],
    ],
)
def test_archive_rejects_noncanonical_duplicate_and_file_directory_collisions(
    tmp_path, entries
):
    archive_path = tmp_path / "ambiguous.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for name, value in entries:
            archive.writestr(name, value)

    with zipfile.ZipFile(archive_path) as archive, pytest.raises(UnsafeArchiveError):
        inspect_archive(archive)
