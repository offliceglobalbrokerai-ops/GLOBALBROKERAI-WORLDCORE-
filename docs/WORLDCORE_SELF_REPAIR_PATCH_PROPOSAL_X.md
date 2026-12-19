# WORLDCORE SELF-REPAIR PATCH PROPOSAL X

## Purpose

Create a hash-bound unified diff from caller-supplied original and proposed text for human review.

## Safety contract

- Offline and standard-library only.
- Does not read repository files, write files, execute commands, install packages, or apply patches.
- Accepts only `.py` and `.md` paths under `worldcore/`, `tests/`, or `docs/`.
- Rejects absolute paths, traversal, backslash paths, and Git metadata paths.
- Bounds source text and rationale sizes.
- Records SHA-256 hashes for the base content, proposed content, and generated diff.
- `verify_base()` rejects stale proposals when the current content no longer matches the recorded base hash.
- `verify_approval()` confirms that an externally supplied approval digest matches the exact diff digest; it does not authenticate the approver or establish an authorization identity.
- Every proposal requires human approval; `auto_applicable` is always false.

## Required application protocol (not implemented)

An external trusted reviewer must independently read the current target file, verify `base_sha256`, inspect the full diff, approve the exact proposal, apply it in an isolated worktree, run relevant tests and security checks, and produce a new commit. If the base hash differs, discard the proposal and regenerate it. This module does not implement that protocol.

## Limitations

The builder packages a caller-supplied candidate change; it does not discover root cause, invent a correct code fix, prove semantic safety, verify test coverage, or guarantee that a patch works.
