# Child workstream: 03-sandbox/host-enforcement

Parent branch: `work/kernel-03-os-sandbox-20261223`
Child branch: `work/03-sandbox-host-enforcement-20261223`

## Mandatory work instruction
Host enforcement contract: specify and implement only verifiable capability probes for namespaces, seccomp, filesystem/network restrictions, cgroups and UID isolation. Keep execution disabled unless all mandatory controls are positively verified.

## Rules
- Work only on this child branch; do not merge or rebase other work.
- Inspect the actual source and current tests before changing anything.
- Implement source changes, not documentation-only progress, whenever the canonical implementation exists.
- Add focused regression and negative tests for every behavior changed.
- Do not use GitHub Actions.
- Do not weaken fail-closed behavior or label unverified OS controls as verified.
- Do not modify credentials, production secrets, billing, legal decisions or unrelated modules.
- Record exact files/commits changed, test commands and actual outcomes. If tests cannot run, state that explicitly.
- If the required canonical source is absent, record the exact missing path and dependency as BLOCKED; do not fabricate a replacement.
- No merge, deployment, force-push or destructive reset.

## Completion criteria
A child is complete only when implementation exists, focused tests pass in a supported local environment, and limitations are documented.

## Prepared next stage — after acceptance
After acceptance, reconcile the host enforcement verifier with resource-limit results and produce a fail-closed platform capability report; do not enable execution on unverified hosts.

Do not self-start the next stage. Coordinator review and explicit authorization are required. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator review — BLOCKED
Inspected `worldcore/plugins/sandbox.py` and `tests/test_plugin_sandbox_fail_closed.py`. The current supervisor explicitly does not implement OS isolation; it requires an injected verifier callback. The expected canonical host implementations are absent from this branch: `worldcore/kernel/linux_sandbox_profile.py`, `linux_namespaces.py`, `cgroup_v2.py`, and `linux_seccomp.py` all returned NOT_FOUND. The environment launcher alone is already fail-closed and cannot enable execution. No fake host probe or verifier was added. No source changes made. To proceed, the canonical host-enforcement implementation must be located in an authoritative repository ref or separately approved for design/implementation. Tests were not run.
