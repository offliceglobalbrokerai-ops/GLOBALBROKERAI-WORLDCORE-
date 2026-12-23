# Kernel child clone — Independent audit-chain verifier

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-chain-verifier-20261223`

## Primary assignment
Inspect event hash chain and build/validate an independent read-only verifier if canonical event format supports it.

## Procedure
Inspect actual source/tests first. Implement only evidence-based changes with focused tests. An audit hash chain in the same database is not an external trust anchor; do not claim tamper-proof or off-host protection without independent verification. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add tamper, reorder, truncate and missing-event test vectors.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.


## Coordinator implementation update — PARTIAL
Added `worldcore/kernel/audit_verify.py`, a pure read-only verifier for exported audit/event snapshots using the current SQLite hash-chain canonicalization. It verifies ascending sequence order, unique and paired event IDs, event/audit field equality, payload JSON, previous-hash links and entry hashes. Added `tests/test_kernel_audit_verify.py` with valid, payload tamper, previous hash, entry hash, event mismatch, missing/extra event, reorder, truncate and malformed JSON cases. Added the verifier tests to `run_kernel_tests.sh`. Commits: `f0d2c6908d7cde00dde72fcace8837379611952c`, `570d870f07ba3721c9ba4ed7587ec1f0a683f52d`, `1164a58f8143464aa7f8505a22c41eb302679ad0`, `01310e7d622be6675d2c714c8304b2ec51ac1d5b`. Tests were NOT executed. Run `python -m pytest -q tests/test_kernel_audit_verify.py` and `bash run_kernel_tests.sh` locally. This verifier proves internal snapshot consistency only; it cannot detect an attacker who rewrites both the database and exported snapshot, and it does not supply an off-host signed checkpoint.
