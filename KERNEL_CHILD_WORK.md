# Kernel child clone — Kernel configuration validation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/09-integration-config-validation-20261223`

## Primary assignment
Audit configuration defaults, type/range validation, environment variable precedence and secret exposure. Fail closed on unsafe settings.

## Procedure
Inspect actual source, branch ancestry and tests first. Make only evidence-based changes. No merge, rebase, deployment, force-push, destructive reset or GitHub Actions. Run local tests and record exact output. Do not describe planned behavior as implemented or unverified behavior as ready.

## Acceptance
Verified source changes and passing focused tests, or an evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then add startup validation tests for missing, malformed and conflicting configuration.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; conflicts/risks; COMPLETE/PARTIAL/BLOCKED.


## Coordinator review — PARTIAL
Reviewed `worldcore/config.py`, `worldcore/server.py`, `tests/test_config.py`, and `pyproject.toml`. Provider selection is allowlisted to `none` or `ollama`; unsupported/paid provider names are rejected. Remote server binding requires a literal IP and an API token of at least 32 characters. `WORLDCORE_ENV` is accepted as an unvalidated string, but no authoritative environment enum/consumer contract was found in the inspected files, so no enum was invented. No source changes made. Tests were NOT executed. Run `python -m pytest -q tests/test_config.py tests/test_server_security.py` locally; complete the environment contract review before COMPLETE.
