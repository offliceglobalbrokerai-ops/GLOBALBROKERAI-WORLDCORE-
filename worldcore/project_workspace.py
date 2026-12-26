"""Account-isolated, text-only project workspaces.

The workspace API never executes project files or invokes tools. Paths are
relative to a per-account project root and symlinks are rejected.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID, uuid4


MAX_TEXT_BYTES = 1_000_000
MAX_FILES = 500


class ProjectWorkspaceError(ValueError):
    """Raised when a workspace operation violates its path or content policy."""


class ProjectWorkspaceStore:
    """Manage a bounded set of text files under a local project workspace root."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    @staticmethod
    def _project_key(project_id: str) -> str:
        try:
            return str(UUID(project_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProjectWorkspaceError("Invalid project identifier") from exc

    def _workspace(self, user_id: str, project_id: str) -> Path:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 200:
            raise ProjectWorkspaceError("Invalid account identifier")
        account_key = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
        return self.root / account_key / self._project_key(project_id)

    def _checked_workspace(self, user_id: str, project_id: str) -> Path:
        workspace = self._workspace(user_id, project_id)
        account_root = workspace.parent
        if account_root.is_symlink() or workspace.is_symlink():
            raise ProjectWorkspaceError("Symbolic links are not allowed in project workspaces")
        resolved_account = account_root.resolve()
        resolved_workspace = workspace.resolve()
        if (
            not resolved_account.is_relative_to(self.root)
            or resolved_workspace.parent != resolved_account
        ):
            raise ProjectWorkspaceError("Workspace path is outside the configured root")
        return resolved_workspace

    def initialize(self, user_id: str, project_id: str) -> dict[str, Any]:
        workspace = self._workspace(user_id, project_id)
        self.root.mkdir(parents=True, exist_ok=True)
        account_root = workspace.parent
        if account_root.is_symlink() or workspace.is_symlink():
            raise ProjectWorkspaceError("Symbolic links are not allowed in project workspaces")
        if account_root.exists() and not account_root.is_dir():
            raise ProjectWorkspaceError("Account workspace root is not a directory")
        account_root.mkdir(exist_ok=True)
        if not account_root.resolve().is_relative_to(self.root):
            raise ProjectWorkspaceError("Workspace path is outside the configured root")
        if workspace.exists() and not workspace.is_dir():
            raise ProjectWorkspaceError("Project workspace path is not a directory")
        workspace.mkdir(exist_ok=True)
        self._checked_workspace(user_id, project_id)
        listing = self.list_files(user_id, project_id)
        return {
            "initialized": True,
            "file_count": len(listing["files"]),
            "max_file_bytes": MAX_TEXT_BYTES,
        }

    @staticmethod
    def _relative_path(path: str) -> PurePosixPath:
        if not isinstance(path, str) or not path or len(path) > 512:
            raise ProjectWorkspaceError("A relative file path is required")
        if (
            "\x00" in path
            or "\\" in path
            or (len(path) > 1 and path[0].isalpha() and path[1] == ":")
        ):
            raise ProjectWorkspaceError("Invalid file path")
        raw_parts = path.split("/")
        invalid_windows_chars = '<>:"|?*'
        if any(
            part in {"", ".", "..", ".git"}
            or part.endswith((" ", "."))
            or any(character in part for character in invalid_windows_chars)
            for part in raw_parts
        ):
            raise ProjectWorkspaceError("File path must stay inside the project workspace")
        relative = PurePosixPath(path)
        if relative.is_absolute():
            raise ProjectWorkspaceError("File path must stay inside the project workspace")
        return relative

    def _target(
        self, workspace: Path, relative: PurePosixPath, *, create_parents: bool = False
    ) -> Path:
        if not workspace.exists() or not workspace.is_dir():
            raise FileNotFoundError("Project workspace is not initialized")
        resolved_workspace = workspace.resolve()
        if workspace.is_symlink() or not resolved_workspace.is_relative_to(self.root):
            raise ProjectWorkspaceError("Workspace path is outside the configured root")
        current = resolved_workspace
        for part in relative.parts[:-1]:
            current = current / part
            if current.is_symlink():
                raise ProjectWorkspaceError("Symbolic links are not allowed in project workspaces")
            if create_parents:
                if current.exists():
                    if not current.is_dir():
                        raise ProjectWorkspaceError("A file blocks the requested directory path")
                else:
                    current.mkdir()
            elif not current.exists():
                raise FileNotFoundError("File not found")
            if not current.is_dir():
                raise ProjectWorkspaceError("A file blocks the requested directory path")
            if not current.resolve().is_relative_to(resolved_workspace):
                raise ProjectWorkspaceError("File path escapes the project workspace")
        target = current / relative.parts[-1]
        if target.is_symlink():
            raise ProjectWorkspaceError("Symbolic links are not allowed in project workspaces")
        if not target.resolve(strict=False).is_relative_to(resolved_workspace):
            raise ProjectWorkspaceError("File path escapes the project workspace")
        return target

    def list_files(self, user_id: str, project_id: str) -> dict[str, Any]:
        workspace = self._workspace(user_id, project_id)
        if not workspace.exists():
            raise FileNotFoundError("Project workspace is not initialized")
        workspace = self._checked_workspace(user_id, project_id)
        if not workspace.is_dir():
            raise FileNotFoundError("Project workspace is not initialized")
        files: list[dict[str, Any]] = []
        for current, directories, filenames in os.walk(workspace, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name for name in directories
                if name != ".git" and not (current_path / name).is_symlink()
            )
            for filename in sorted(filenames):
                target = current_path / filename
                if target.is_symlink() or not target.is_file():
                    continue
                try:
                    relative = target.relative_to(workspace).as_posix()
                    stat = target.stat()
                except (OSError, ValueError):
                    continue
                files.append({"path": relative, "size": stat.st_size})
                if len(files) >= MAX_FILES:
                    return {"files": files, "truncated": True, "limit": MAX_FILES}
        return {"files": files, "truncated": False, "limit": MAX_FILES}

    def read_text(self, user_id: str, project_id: str, path: str) -> dict[str, Any]:
        workspace = self._checked_workspace(user_id, project_id)
        relative = self._relative_path(path)
        target = self._target(workspace, relative)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError("File not found")
        if target.stat().st_size > MAX_TEXT_BYTES:
            raise ProjectWorkspaceError("File exceeds the 1 MB text-file limit")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ProjectWorkspaceError("Only UTF-8 text files are supported") from exc
        return {"path": relative.as_posix(), "content": content, "size": target.stat().st_size}

    def rename_file(
        self, user_id: str, project_id: str, source_path: str, destination_path: str
    ) -> dict[str, str]:
        """Rename one regular file without replacing an existing destination."""
        workspace = self._checked_workspace(user_id, project_id)
        source_relative = self._relative_path(source_path)
        destination_relative = self._relative_path(destination_path)
        if source_relative == destination_relative:
            raise ProjectWorkspaceError("Source and destination paths are identical")
        source = self._target(workspace, source_relative)
        destination = self._target(workspace, destination_relative)
        if not source.exists() or not source.is_file():
            raise FileNotFoundError("Source file not found")
        if destination.exists():
            raise FileExistsError("Destination file already exists")
        try:
            # link() creates the destination atomically and fails if it exists;
            # unlink() then removes the original name without replacing files.
            os.link(source, destination, follow_symlinks=False)
        except FileExistsError:
            raise FileExistsError("Destination file already exists") from None
        except OSError as exc:
            raise ProjectWorkspaceError("File could not be renamed safely") from exc
        try:
            source.unlink()
        except OSError:
            destination.unlink(missing_ok=True)
            raise
        return {
            "source_path": source_relative.as_posix(),
            "path": destination_relative.as_posix(),
            "renamed": True,
        }

    def delete_file(self, user_id: str, project_id: str, path: str) -> dict[str, str | bool]:
        """Delete one regular file; directories are never removed."""
        workspace = self._checked_workspace(user_id, project_id)
        relative = self._relative_path(path)
        target = self._target(workspace, relative)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError("File not found")
        target.unlink()
        return {"path": relative.as_posix(), "deleted": True}

    def _history_directory(
        self, user_id: str, project_id: str, relative: PurePosixPath
    ) -> Path:
        account_key = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
        project_key = self._project_key(project_id)
        file_key = hashlib.sha256(relative.as_posix().encode("utf-8")).hexdigest()
        history_root = self.root / ".history"
        account_root = history_root / account_key
        project_root = account_root / project_key
        target = project_root / file_key
        for directory in (history_root, account_root, project_root, target):
            if directory.is_symlink():
                raise ProjectWorkspaceError("Symbolic links are not allowed in file history")
        history_root.mkdir(parents=True, exist_ok=True)
        account_root.mkdir(exist_ok=True)
        project_root.mkdir(exist_ok=True)
        target.mkdir(exist_ok=True)
        if not target.resolve().is_relative_to(history_root.resolve()):
            raise ProjectWorkspaceError("File history path escapes its storage root")
        return target

    def _snapshot_text(
        self, user_id: str, project_id: str, relative: PurePosixPath, content: str
    ) -> str:
        version_id = str(uuid4())
        directory = self._history_directory(user_id, project_id, relative)
        snapshot = {
            "version_id": version_id,
            "path": relative.as_posix(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "content": content,
        }
        destination = directory / f"{version_id}.json"
        temporary = directory / f".{version_id}.tmp"
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        temporary.replace(destination)
        retained = sorted(
            directory.glob("*.json"),
            key=lambda item: item.stat().st_mtime_ns,
            reverse=True,
        )
        for expired in retained[50:]:
            if not expired.is_symlink():
                expired.unlink(missing_ok=True)
        return version_id

    def list_versions(
        self, user_id: str, project_id: str, path: str
    ) -> dict[str, Any]:
        self._checked_workspace(user_id, project_id)
        relative = self._relative_path(path)
        directory = self._history_directory(user_id, project_id, relative)
        versions: list[dict[str, Any]] = []
        for snapshot_path in directory.glob("*.json"):
            if snapshot_path.is_symlink() or not snapshot_path.is_file():
                continue
            try:
                snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
                if snapshot.get("path") != relative.as_posix():
                    continue
                versions.append({
                    "version_id": snapshot["version_id"],
                    "path": relative.as_posix(),
                    "created_at": snapshot["created_at"],
                    "size": len(snapshot["content"].encode("utf-8")),
                })
            except (OSError, ValueError, KeyError, TypeError):
                continue
        versions.sort(key=lambda item: item["created_at"], reverse=True)
        return {"versions": versions[:50], "truncated": len(versions) > 50}

    def restore_version(
        self, user_id: str, project_id: str, path: str, version_id: str
    ) -> dict[str, Any]:
        self._checked_workspace(user_id, project_id)
        relative = self._relative_path(path)
        try:
            version_key = str(UUID(version_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProjectWorkspaceError("Invalid file version identifier") from exc
        directory = self._history_directory(user_id, project_id, relative)
        snapshot_path = directory / f"{version_key}.json"
        if snapshot_path.is_symlink() or not snapshot_path.is_file():
            raise FileNotFoundError("File version not found")
        try:
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProjectWorkspaceError("File version is unreadable") from exc
        if snapshot.get("path") != relative.as_posix() or not isinstance(snapshot.get("content"), str):
            raise ProjectWorkspaceError("File version does not match the requested path")
        if len(snapshot["content"].encode("utf-8")) > MAX_TEXT_BYTES:
            raise ProjectWorkspaceError("Saved file version exceeds the 1 MB text-file limit")
        restored = self.write_text(user_id, project_id, relative.as_posix(), snapshot["content"])
        return {"path": relative.as_posix(), "version_id": version_key, "restored": True, **restored}

    def write_text(self, user_id: str, project_id: str, path: str, content: str) -> dict[str, Any]:
        if not isinstance(content, str):
            raise ProjectWorkspaceError("File content must be text")
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_TEXT_BYTES:
            raise ProjectWorkspaceError("File exceeds the 1 MB text-file limit")
        workspace = self._checked_workspace(user_id, project_id)
        relative = self._relative_path(path)
        target = self._target(workspace, relative, create_parents=True)
        if target.exists() and not target.is_file():
            raise ProjectWorkspaceError("Target path is not a regular file")
        if target.exists():
            if target.stat().st_size > MAX_TEXT_BYTES:
                raise ProjectWorkspaceError("Existing file exceeds the 1 MB text-file limit")
            try:
                previous_content = target.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise ProjectWorkspaceError("Only UTF-8 text files are supported") from exc
            self._snapshot_text(user_id, project_id, relative, previous_content)
        target.write_text(content, encoding="utf-8")
        return {"path": relative.as_posix(), "size": len(encoded), "saved": True}
