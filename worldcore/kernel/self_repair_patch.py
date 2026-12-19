"""Review-only patch proposal builder for Free Core self-repair."""
from __future__ import annotations

import difflib
import hashlib
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath


class PatchProposalError(ValueError):
    """Raised when a proposed patch violates the review-only safety contract."""


@dataclass(frozen=True)
class PatchProposal:
    target_path: str
    base_sha256: str
    proposed_sha256: str
    patch_sha256: str
    unified_diff: str
    rationale: str
    requires_human_approval: bool = True
    auto_applicable: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class SelfRepairPatchBuilder:
    """Build bounded, reviewable unified diffs; never reads or writes files."""

    MAX_CONTENT_CHARS = 512_000
    MAX_RATIONALE_CHARS = 2_000
    ALLOWED_ROOTS = ("worldcore", "tests", "docs")

    def build(self, target_path: str, original_content: str, proposed_content: str, rationale: str) -> PatchProposal:
        path = self._validate_path(target_path)
        if not isinstance(original_content, str) or not isinstance(proposed_content, str):
            raise PatchProposalError("original_content and proposed_content must be strings")
        if len(original_content) > self.MAX_CONTENT_CHARS or len(proposed_content) > self.MAX_CONTENT_CHARS:
            raise PatchProposalError("patch content exceeds the configured size limit")
        if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > self.MAX_RATIONALE_CHARS:
            raise PatchProposalError("rationale must be non-empty and within the configured size limit")
        if original_content == proposed_content:
            raise PatchProposalError("proposed content is identical to the original content")

        original_bytes = original_content.encode("utf-8")
        proposed_bytes = proposed_content.encode("utf-8")
        diff = "".join(difflib.unified_diff(
            original_content.splitlines(keepends=True),
            proposed_content.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        ))
        if not diff or len(diff) > self.MAX_CONTENT_CHARS * 2:
            raise PatchProposalError("generated diff is empty or exceeds the configured size limit")
        return PatchProposal(
            target_path=path,
            base_sha256=hashlib.sha256(original_bytes).hexdigest(),
            proposed_sha256=hashlib.sha256(proposed_bytes).hexdigest(),
            patch_sha256=hashlib.sha256(diff.encode("utf-8")).hexdigest(),
            unified_diff=diff,
            rationale=rationale.strip(),
        )

    @staticmethod
    def verify_base(proposal: PatchProposal, current_content: str) -> bool:
        """Return true only when the current target content matches the proposal base hash."""
        if not isinstance(current_content, str):
            raise PatchProposalError("current_content must be a string")
        current_hash = hashlib.sha256(current_content.encode("utf-8")).hexdigest()
        return current_hash == proposal.base_sha256

    @staticmethod
    def verify_approval(proposal: PatchProposal, approved_patch_sha256: str) -> bool:
        """Bind an external human approval to this exact immutable diff digest."""
        if not isinstance(approved_patch_sha256, str):
            raise PatchProposalError("approved_patch_sha256 must be a string")
        return approved_patch_sha256 == proposal.patch_sha256

    @classmethod
    def _validate_path(cls, target_path: str) -> str:
        if not isinstance(target_path, str) or not target_path or "\\" in target_path or "\x00" in target_path:
            raise PatchProposalError("target_path must be a safe repository-relative POSIX path")
        path = PurePosixPath(target_path)
        if not path.parts or path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
            raise PatchProposalError("absolute paths and traversal segments are forbidden")
        if path.parts[0] not in cls.ALLOWED_ROOTS or path.suffix not in (".py", ".md"):
            raise PatchProposalError("target must be a Python or Markdown file under worldcore/, tests/, or docs/")
        sensitive_names = {"secret", "secrets", "credential", "credentials", "private", "key", "keys", "cert", "certs", "token", "tokens"}
        for part in path.parts:
            lowered = part.lower()
            stem = PurePosixPath(lowered).stem
            if lowered == ".git" or lowered.startswith(".git") or lowered in sensitive_names or stem in sensitive_names:
                raise PatchProposalError("sensitive or Git metadata paths are forbidden")
        return path.as_posix()
