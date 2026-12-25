"""Review-only, hash-bound self-repair patch proposal builder.

This module creates unified-diff proposals for human review. It never writes
patches to the filesystem or applies them automatically.
"""

from __future__ import annotations

import difflib
import hashlib
import hmac
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


class PatchProposalError(ValueError):
    """Raised when a patch proposal is invalid or targets an unsafe path."""


@dataclass(frozen=True, slots=True)
class PatchProposal:
    """Immutable patch proposal bound to exact base and proposed content."""

    path: str
    rationale: str
    base_sha256: str
    proposed_sha256: str
    unified_diff: str
    patch_sha256: str
    requires_human_approval: bool = True
    auto_applicable: bool = False


class SelfRepairPatchBuilder:
    """Build bounded, review-only unified diffs without modifying files."""

    MAX_CONTENT_CHARS = 200_000
    MAX_RATIONALE_CHARS = 2_000
    MAX_PATH_CHARS = 240
    _SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9_.-]+$")
    _FORBIDDEN_COMPONENTS = {
        ".git",
        ".github",
        "__pycache__",
        "private",
        "secrets",
        "secret",
        "credentials",
        "token",
        "tokens",
    }

    def _validate_path(self, path: str) -> str:
        if not isinstance(path, str) or not path or len(path) > self.MAX_PATH_CHARS:
            raise PatchProposalError("Patch path must be a non-empty relative path.")
        if "\\" in path or "\x00" in path:
            raise PatchProposalError("Patch path contains an unsupported character.")

        candidate = PurePosixPath(path)
        parts = candidate.parts
        if (
            candidate.is_absolute()
            or not parts
            or path in {".", ".."}
            or any(part in {"", ".", ".."} for part in parts)
            or any(not self._SAFE_COMPONENT.fullmatch(part) for part in parts)
        ):
            raise PatchProposalError("Patch path must be a safe relative file path.")

        lowered = {part.lower() for part in parts}
        if any(part.lower().split(".", 1)[0] in self._FORBIDDEN_COMPONENTS for part in parts) or any(part.lower().startswith(".git") for part in parts):
            raise PatchProposalError("Patch path targets a protected location.")

        # Keep proposals inside the source, test, or documentation trees.
        if parts[0] not in {"worldcore", "tests", "docs"}:
            raise PatchProposalError("Patch path must be under worldcore/, tests/, or docs/.")
        if candidate.suffix.lower() not in {".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml"}:
            raise PatchProposalError("Patch path has an unsupported file extension.")
        return candidate.as_posix()

    def build(
        self,
        path: str,
        base_content: str,
        proposed_content: str,
        rationale: str,
    ) -> PatchProposal:
        safe_path = self._validate_path(path)
        if not isinstance(base_content, str) or not isinstance(proposed_content, str):
            raise PatchProposalError("Patch contents must be text.")
        if len(base_content) > self.MAX_CONTENT_CHARS or len(proposed_content) > self.MAX_CONTENT_CHARS:
            raise PatchProposalError("Patch content exceeds the configured size limit.")
        if base_content == proposed_content:
            raise PatchProposalError("Identical content does not produce a patch.")
        if not isinstance(rationale, str) or not rationale.strip():
            raise PatchProposalError("A non-empty rationale is required.")
        if len(rationale) > self.MAX_RATIONALE_CHARS:
            raise PatchProposalError("Rationale exceeds the configured size limit.")

        base_bytes = base_content.encode("utf-8")
        proposed_bytes = proposed_content.encode("utf-8")
        diff_lines = difflib.unified_diff(
            base_content.splitlines(keepends=True),
            proposed_content.splitlines(keepends=True),
            fromfile=f"a/{safe_path}",
            tofile=f"b/{safe_path}",
        )
        unified_diff = "".join(diff_lines)
        if not unified_diff:
            raise PatchProposalError("Unable to produce a unified diff.")

        patch_bytes = unified_diff.encode("utf-8")
        return PatchProposal(
            path=safe_path,
            rationale=rationale.strip(),
            base_sha256=hashlib.sha256(base_bytes).hexdigest(),
            proposed_sha256=hashlib.sha256(proposed_bytes).hexdigest(),
            unified_diff=unified_diff,
            patch_sha256=hashlib.sha256(patch_bytes).hexdigest(),
        )

    @staticmethod
    def verify_base(proposal: PatchProposal, current_content: str) -> bool:
        """Return whether current content exactly matches the proposal base."""
        if not isinstance(current_content, str):
            return False
        digest = hashlib.sha256(current_content.encode("utf-8")).hexdigest()
        return hmac.compare_digest(proposal.base_sha256, digest)

    @staticmethod
    def verify_approval(proposal: PatchProposal, approved_patch_sha256: str) -> bool:
        """Return whether approval names the exact immutable patch digest."""
        if not isinstance(approved_patch_sha256, str):
            return False
        return hmac.compare_digest(proposal.patch_sha256, approved_patch_sha256)
