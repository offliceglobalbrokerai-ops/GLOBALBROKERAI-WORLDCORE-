"""Create review-only, hash-bound self-repair patch proposals.

This module never writes files or applies patches. Every proposal requires
human approval and is bound to the exact base and proposed content digests.
"""
from __future__ import annotations

import difflib
import hashlib
import hmac
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


class PatchProposalError(ValueError):
    """Raised when a proposed patch is invalid or targets an unsafe path."""


@dataclass(frozen=True, slots=True)
class PatchProposal:
    path: str
    rationale: str
    base_sha256: str
    proposed_sha256: str
    patch_sha256: str
    unified_diff: str
    requires_human_approval: bool = True
    auto_applicable: bool = False


class SelfRepairPatchBuilder:
    """Build bounded unified-diff proposals without modifying the filesystem."""

    MAX_CONTENT_CHARS = 1_000_000
    MAX_RATIONALE_CHARS = 2_000

    _SAFE_ROOTS = frozenset({"worldcore", "tests", "docs"})
    _BLOCKED_NAMES = frozenset({
        "private.py", "secrets.md", "token.py", ".gitconfig",
        ".env", "credentials", "secrets", "id_rsa",
    })

    @classmethod
    def _validate_path(cls, path: str) -> str:
        if not isinstance(path, str) or not path or "\\" in path:
            raise PatchProposalError("path must be a safe relative POSIX path")
        if path.startswith("/") or re.match(r"^[A-Za-z]:", path):
            raise PatchProposalError("absolute paths are not allowed")
        parts = path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise PatchProposalError("path traversal is not allowed")
        parsed = PurePosixPath(path)
        if parsed.is_absolute() or not parsed.parts or parsed.parts[0] not in cls._SAFE_ROOTS:
            raise PatchProposalError("path is outside the permitted project roots")
        lowered = [part.lower() for part in parsed.parts]
        if any(part in cls._BLOCKED_NAMES for part in lowered):
            raise PatchProposalError("sensitive paths are not allowed")
        if any(part.startswith(".") for part in lowered):
            raise PatchProposalError("hidden paths are not allowed")
        if ".github" in lowered or "workflows" in lowered:
            raise PatchProposalError("workflow paths are not allowed")
        if parsed.suffix.lower() not in {".py", ".md", ".toml", ".json", ".yaml", ".yml"}:
            raise PatchProposalError("unsupported patch target type")
        return parsed.as_posix()

    def build(
        self,
        path: str,
        base_content: str,
        proposed_content: str,
        rationale: str,
    ) -> PatchProposal:
        safe_path = self._validate_path(path)
        if not isinstance(base_content, str) or not isinstance(proposed_content, str):
            raise PatchProposalError("patch content must be text")
        if len(base_content) > self.MAX_CONTENT_CHARS or len(proposed_content) > self.MAX_CONTENT_CHARS:
            raise PatchProposalError("patch content exceeds the configured size limit")
        if not isinstance(rationale, str) or not rationale.strip():
            raise PatchProposalError("a non-empty rationale is required")
        if len(rationale) > self.MAX_RATIONALE_CHARS:
            raise PatchProposalError("rationale exceeds the configured size limit")
        if base_content == proposed_content:
            raise PatchProposalError("identical content does not produce a patch")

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
            raise PatchProposalError("unable to create a unified diff")

        return PatchProposal(
            path=safe_path,
            rationale=rationale.strip(),
            base_sha256=hashlib.sha256(base_bytes).hexdigest(),
            proposed_sha256=hashlib.sha256(proposed_bytes).hexdigest(),
            patch_sha256=hashlib.sha256(unified_diff.encode("utf-8")).hexdigest(),
            unified_diff=unified_diff,
        )

    @staticmethod
    def verify_base(proposal: PatchProposal, current_content: str) -> bool:
        if not isinstance(proposal, PatchProposal) or not isinstance(current_content, str):
            return False
        digest = hashlib.sha256(current_content.encode("utf-8")).hexdigest()
        return hmac.compare_digest(proposal.base_sha256, digest)

    @staticmethod
    def verify_approval(proposal: PatchProposal, approved_patch_sha256: str) -> bool:
        if not isinstance(proposal, PatchProposal) or not isinstance(approved_patch_sha256, str):
            return False
        if not re.fullmatch(r"[0-9a-f]{64}", approved_patch_sha256):
            return False
        return hmac.compare_digest(proposal.patch_sha256, approved_patch_sha256)
