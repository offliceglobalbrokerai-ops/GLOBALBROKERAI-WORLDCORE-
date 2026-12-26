"""Account-isolated, text-only project workspaces.

The workspace API never executes project files or invokes tools. Paths are
relative to a per-account project root and symlinks are rejected.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID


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
        target.write_text(content, encoding="utf-8")
        return {"path": relative.as_posix(), "size": len(encoded), "saved": True}
