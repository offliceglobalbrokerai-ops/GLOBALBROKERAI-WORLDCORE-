import hashlib

import pytest

from worldcore.kernel.self_repair_patch import PatchProposalError, SelfRepairPatchBuilder


def test_builds_hash_bound_review_only_unified_diff():
    proposal = SelfRepairPatchBuilder().build(
        "worldcore/kernel/example.py",
        "VALUE = 1\n",
        "VALUE = 2\n",
        "Correct the documented default.",
    )
    assert proposal.base_sha256 == hashlib.sha256(b"VALUE = 1\n").hexdigest()
    assert proposal.proposed_sha256 == hashlib.sha256(b"VALUE = 2\n").hexdigest()
    assert proposal.patch_sha256 == hashlib.sha256(proposal.unified_diff.encode("utf-8")).hexdigest()
    assert "--- a/worldcore/kernel/example.py" in proposal.unified_diff
    assert "+++ b/worldcore/kernel/example.py" in proposal.unified_diff
    assert proposal.requires_human_approval is True
    assert proposal.auto_applicable is False


@pytest.mark.parametrize("path", [
    ".", "../outside.py", "/tmp/outside.py", "worldcore/../../secret.py",
    ".github/workflows/test.yml", "worldcore/secrets.md", "worldcore/private.py", "tests/token.py", "docs/.gitconfig.md", "worldcore\\escape.py",
])
def test_rejects_unsafe_paths(path):
    with pytest.raises(PatchProposalError):
        SelfRepairPatchBuilder().build(path, "a", "b", "reason")


def test_rejects_empty_rationale_identical_content_and_oversized_input():
    builder = SelfRepairPatchBuilder()
    with pytest.raises(PatchProposalError):
        builder.build("tests/test_example.py", "same", "same", "no-op")
    with pytest.raises(PatchProposalError):
        builder.build("tests/test_example.py", "a", "b", " ")
    with pytest.raises(PatchProposalError):
        builder.build("tests/test_example.py", "x" * (builder.MAX_CONTENT_CHARS + 1), "b", "reason")


def test_proposal_builder_does_not_apply_or_write_changes(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    before = target.read_bytes()
    SelfRepairPatchBuilder().build("tests/example.py", "VALUE = 1\n", "VALUE = 2\n", "review")
    assert target.read_bytes() == before


def test_base_verification_rejects_stale_file_content():
    builder = SelfRepairPatchBuilder()
    proposal = builder.build("worldcore/kernel/example.py", "OLD = 1\n", "NEW = 1\n", "fix")
    assert builder.verify_base(proposal, "OLD = 1\n") is True
    assert builder.verify_base(proposal, "CHANGED = 1\n") is False


def test_approval_is_bound_to_exact_patch_digest():
    builder = SelfRepairPatchBuilder()
    proposal = builder.build("worldcore/kernel/example.py", "OLD = 1\n", "NEW = 1\n", "fix")
    assert builder.verify_approval(proposal, proposal.patch_sha256) is True
    assert builder.verify_approval(proposal, "0" * 64) is False
