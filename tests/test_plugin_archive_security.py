import zipfile

import pytest

from worldcore.plugins.archive import inspect_archive
from worldcore.plugins.errors import UnsafeArchiveError
from worldcore.plugins.package_manifest import PackageManifest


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


@pytest.mark.parametrize(
    "entrypoint",
    [
        "",
        "../outside.py",
        "folder/../outside.py",
        "./main.py",
        "folder//main.py",
        "folder\\\\main.py",
        "/absolute/main.py",
        "C:relative.py",
        "C:\\\\absolute.py",
        "//server/share/plugin.py",
        "folder:stream.py",
    ],
)
def test_manifest_rejects_noncanonical_or_cross_platform_entrypoints(entrypoint):
    with pytest.raises(ValueError, match="canonical safe relative path|safe relative path"):
        PackageManifest.from_dict(
            {
                "plugin_id": "demo.plugin",
                "version": "1.0.0",
                "entrypoint": entrypoint,
            }
        )


def test_manifest_accepts_nested_canonical_relative_entrypoint():
    manifest = PackageManifest.from_dict(
        {
            "plugin_id": "demo.plugin",
            "version": "1.0.0",
            "entrypoint": "src/main.py",
        }
    )
    assert manifest.entrypoint == "src/main.py"

@pytest.mark.parametrize(
    "entry_name",
    [
        "C:relative.txt",
        "D:/absolute.txt",
        "folder/file:alternate-stream",
        "folder:stream/file.txt",
    ],
)
def test_archive_rejects_windows_drive_and_alternate_stream_paths(tmp_path, entry_name):
    archive_path = tmp_path / "windows-path.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("plugin.json", "{}")
        archive.writestr(entry_name, "unsafe")

    with zipfile.ZipFile(archive_path) as archive, pytest.raises(UnsafeArchiveError):
        inspect_archive(archive)

