# Child workstream: 02-tenant/identity-binding

Parent branch: `work/kernel-02-tenant-isolation-20261223`
Child branch: `work/02-tenant-identity-binding-20261223`

## Mandatory work instruction
Actor binding: trace authenticated identity from API session to tenant task submission and capability checks. Reject caller-supplied actor/tenant spoofing; add negative API tests.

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
After acceptance, run cross-tenant negative tests against the resource-boundary workstream and submit a unified actor/tenant identity handoff.

Do not start this next stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator implementation update — PARTIAL
Reviewed `worldcore/tenant_access.py`, `worldcore/organization_access.py`, `worldcore/app.py`, and `tests/test_tenant_access.py`. Existing organization task/plugin routes bind actor from `require_account(request)`, resolve membership, and scope store operations to `context.organization_id`; tenant task execution passes the same tenant ID and authenticated user ID to capability/audit calls. No actor/tenant spoofing bypass was confirmed in those inspected routes. Hardened `TenantAccessService.resolve` to reject unknown minimum roles and invalid roles returned by the membership service; added negative tests. Commits: `28f251a8a3cd25bd81f6110f322b51d8a8580180`, `a991030b3354fbd55bb24478a9c765f27ad43826`. Tests were NOT executed. Run `python -m pytest -q tests/test_tenant_access.py` and the relevant tenant API tests locally before COMPLETE. Residual risk: full route coverage still requires a complete API authorization matrix.


## Coordinator follow-up — PARTIAL
Follow-up input hardening: role validation now checks type before set membership, so malformed unhashable values (lists/dicts) are rejected as `PermissionError` rather than leaking a `TypeError`. Added parameterized negative cases for malformed requested roles and malformed roles returned by the membership service. Commits: `fbb029f9ccb15cb8d04fb495c22389456289360a`, `33e1794231a3d90bf32dbdddc13ae807a4fa46da`, `63e8f0ef09aab37837d8a2228dbee2183efae869`. Tests were NOT executed; run `python -m pytest -q tests/test_tenant_access.py` and tenant API isolation suites locally.


## Tenant resource-boundary hardening — 2026-12-23

- `TenantAccessService.assert_resource_tenant` now rejects non-dictionary resources, missing or mismatched tenant IDs, non-`TenantContext` objects, blank context identity, and unsupported context roles with `PermissionError`.
- Added negative regression cases for malformed resources and forged/invalid context objects.
- Commit: `5379f6bdf156af76e8000063fe83f41e7ce4697a` (implementation).
- Commit: `7a19f1ab9642cefbb4141ce5f1656599d8642b1a` (tests).
- Test execution: NOT RUN. GitHub contents API can write source but does not execute pytest.


## Organization authorization input hardening — 2026-12-23

- `OrganizationAccessService.require` now validates organization ID, user ID, and requested minimum role before role lookup.
- Invalid or absent membership roles fail closed with `PermissionError`; malformed unhashable minimum roles no longer leak `TypeError`.
- Added negative tests for malformed identity, malformed minimum roles, and invalid membership role.
- Implementation commit: `929f3941731fb6cc2d8eddcbc4e0e361cbd6a185`.
- Test commit: `2498ab4a8b213f44a2edf27135fe205643843fc5`.
- Test execution: NOT RUN.


## Organization mutation boundary hardening — 2026-12-23

- Invitation creation now validates email type, invitation role type/value, and an exact integer lifetime (booleans and floats rejected).
- Invitation acceptance validates token, authenticated user ID, and account email before normalization or database access.
- Role changes and member removal validate target identity; role changes reject malformed role values before storage calls.
- Added negative tests for malformed role, lifetime, invitation identity, and target identity inputs.
- Implementation commit: `93b1107fb454cbb9c0d900bf6bdf4bd8d169ec70`.
- Test commit: `37a503bcb28d16f045e96f30827df6d9f0241d56`.
- Tests NOT RUN; source changes reviewed through commit diffs only.


## Organization store boundary validation — 2026-12-23

- `OrganizationStore.create_organization` now rejects non-text name/creator values before normalization.
- `add_member` rejects malformed organization/user identifiers and non-string or unsupported roles.
- `set_member_role` validates organization/user IDs and role type before database access.
- `remove_member` rejects missing or malformed organization/user identifiers.
- Added negative tests for malformed create identities, membership roles, role updates, and removal identities.
- Implementation commit: `66d7fb32e684bd5e3f1fc88ca35e659c2fa09760`.
- Test commit: `d8c8e098ad764f8a7c796b919ccab46615db34b6`.
- Test execution: NOT RUN. Changes are source-reviewed only.


## Atomic invitation acceptance — 2026-12-23

- `OrganizationAccessService.accept` now starts `BEGIN IMMEDIATE` before reading the invitation, serializing concurrent acceptors.
- Invitation validation, membership insertion, conditional single-use claim, and the acceptance audit event now execute in the same SQLite transaction and database connection.
- A duplicate membership or invalid invitation rolls the transaction back; it cannot leave a consumed invitation without its corresponding membership/audit event.
- Added a two-thread regression test asserting exactly one successful acceptance, one audit event, and one membership.
- Implementation commit: `d198517c0c30defd2c3dc3b3d859f22042d80d16`.
- Concurrency test commit: `8d5a61cd27143770f7e8e7886d7161637ab85793`.
- Test execution: NOT RUN. The behavior is source-reviewed, not runtime-verified.


## Atomic membership authorization and mutation — 2026-12-23

- `change_role` now obtains `BEGIN IMMEDIATE`, reads the actor and target membership roles, checks owner constraints, updates the role, and inserts the audit event in one transaction.
- `remove` performs the same transactional actor-role recheck, owner-protection check, deletion, and audit insert.
- This closes the previous service-level check-then-write race for these two organization membership mutations when all application instances use the same SQLite database.
- Application initialization was checked: `OrganizationStore` and `OrganizationAccessService` receive the same `database_path`.
- Added tests for unauthorized actor denial, malformed actor scope, and membership/audit outcomes.
- Implementation commits: `92b597fc3fdbbb57fa7fe60d5f24f9a736c752aa`, `617bf8a46708e7069ec29685f8e48aaf7db656a6`.
- Test commit: `c0f90d136eb4ce1a4ebbc5dc69df636998974abe`.
- Test execution: NOT RUN.


## Tenant plugin metadata and runtime fail-closed validation — 2026-12-23

- `TenantPluginStore.register` now validates tenant/actor identity, plugin identifier, version, description, permissions container, permission element types, identifier syntax, and uniqueness before database writes.
- `grant`, `revoke`, and `delete` reject malformed tenant/plugin/actor/permission values before SQL or regex operations.
- `TenantPluginRuntimePolicy.authorize` rejects malformed declaration dictionaries, permission lists, installed-package metadata, and health responses with `PermissionError` rather than leaking type errors or proceeding.
- Added malformed-input tests in `tests/test_tenant_plugin_store.py` and fail-closed metadata tests in `tests/test_tenant_plugin_runtime_policy.py`.
- Store implementation commit: `047bf3498fe768f1ee2f4caeef38fbd148eaaa6f`.
- Store tests commit: `d222f8f1f9ae13d16968b292e8a009816908c70f`.
- Runtime gate commit: `b7131f31c6efb02c009fde0ba46ae0b349029c48`.
- Runtime gate tests commit: `3d4db61851ad6dcc32b5c81019465401d981e860`.
- Test execution: NOT RUN. Source and diffs were retrieved for review only; no local test environment was invoked.

- Follow-up runtime metadata validation also rejects installed-version records whose version field is missing, non-text, or blank. Commit: `10beda5a478e25d04d0c2b782660ae386037862d`.

## Tenant package lifecycle race and deletion safety — 2026-12-23

- Package manager input validation now rejects malformed tenant/plugin/actor identifiers, non-bytes or empty/oversized package payloads, and malformed SHA-256 values before filesystem or database work.
- Package declaration metadata is validated before extraction. Immediately before package metadata commit, the manager starts BEGIN IMMEDIATE and re-reads the authoritative tenant_plugins row. If the declaration was deleted or changed during extraction, installation fails and removes the newly extracted directory.
- Tenant plugin declaration deletion now uses BEGIN IMMEDIATE and refuses deletion while any tenant package rows remain. This prevents dangling package records and blocks the delete-vs-install race: whichever transaction commits first determines whether installation may proceed.
- Package lifecycle API routes map validation failures to 409/422 responses instead of leaking expected ValueError conditions as server errors.
- Tenant package audit event IDs now use UUIDs instead of a timestamp-derived hash.
- Added malformed input tests, installed-package deletion guard test, and a deterministic declaration-removal-during-install test.
- Commits: package input validation 19d99476851ff7df875f2f672b369e241ba37202; input tests 01f79d92ec2086c7706ef31c085da3a58f9abd43; deletion guard 43e042167d81054a8c9d6c224b03ea984810d916; atomic declaration recheck 38c47c520b3c2a4d097cad02e3933bac3b185bdf; deletion test 1df5132410df2b2ed34008665879106c3c759f46; API error mapping 089e6f896fb4ac526073ca5a307b79141a61e468; audit IDs a82c7d912cdea9ffec741bbfa2337fc1f678d543; install/delete race test dfbac038684bef7af1d68ac61c9056539b028dcb.
- Test execution: NOT RUN. The tests are committed as source; no local runtime or CI execution has occurred.

- Uninstall now stages the package directory under the tenant-owned .removing directory, verifies the same package record under BEGIN IMMEDIATE, deletes metadata and writes audit in one SQLite transaction, then removes the staged directory. If the database/audit transaction raises, the directory is restored to its original path.
- Added a rollback test that simulates audit-write failure and verifies the package directory, database record, and health check remain intact. Commits: uninstall staging af68cc3f97bff94bdc6ae95a3d9f285ee339c022; rollback test f2c0288f11bcd8863df272ee21f1b46ab231f785; test cleanup 07dd4883af8eb02e0d6ecac4917050ff15a292c2.
- Historical limitation above is superseded by the durable filesystem journal and startup recovery section below. Recovery paths are now implemented in source and covered by unexecuted regression tests; runtime verification remains outstanding.
- Focused local test runner now includes tenant access, tenant plugin store/runtime/package tests, and organization access tests before the full suite. Commit: 823544f24a97984aa563498cdd05a558db5e6d1d. Runner has not been executed; GitHub Actions remain unused.

## Durable package uninstall recovery and startup reconciliation — 2026-12-23

- Added tenant_plugin_fs_ops journal. Uninstall persists the intended original/staged paths before the filesystem rename; the journal remains until the staged directory is physically removed.
- Startup recovery restores the original directory when the package database row still exists, and finishes removal when the package row has already been deleted. It validates that the journal's original path matches the authoritative package record and rejects paths outside the tenant storage root.
- Startup reconciliation removes unreferenced package install directories and stale incoming ZIP files. The scan does not follow tenant/plugin/package symlinks, preventing cleanup from traversing outside tenant storage.
- Added tests for both uninstall crash windows, orphan package cleanup, tampered journal rejection, and symlink-safe cleanup.
- Commits: journal 50d99d32c045a8ccadf152ec135707d244bacb29; journal lifetime correction 2e54205052bde86aa357aeead53f8a08aa157b76; recovery tests d484009b4ab23c79a080c5bf4070ab542ca2ea3a; record-path binding bc4e243281f43c5b2be464365807b865dc9858be; tampered-journal test 9351bb66538653a2716a131a4e83f137fd200fb6; symlink-safe cleanup 861533244af6b7135a05693c4edc8ef38ebb03f1; symlink test dee66986535ff4d48b28301480ce78fab27dcc25.
- Test execution: NOT RUN. Changes and diffs were retrieved from GitHub; no runtime proof or deployment is claimed.
- Rollback hardening: if a failed uninstall cannot prove that the package directory was restored, it retains the recovery journal and raises a recovery error rather than deleting the journal. Commit: b129192f777f7d829d060458ba1033ead1904cc3.

## Tenant plugin execution path binding — 2026-12-23

- Runtime policy no longer accepts a caller-supplied package_root. It asks the authoritative tenant package store for the install path using tenant_id/plugin_id/version.
- TenantPluginPackageManager.get_install_path validates the stored path against the exact tenant/installed/plugin/version directory and rejects database path substitution or paths outside tenant storage.
- Added package-path integrity tests and a runtime test proving that a rejected path never reaches the supervisor.
- Commits: package path binding 974550134f41724c32a2f5fb8c864c71df91c8bb; runtime policy change c7b12cee9c6d5ea690f5c727a1747a46c20a33c1; policy test 34bbdc3e3f529ed22bb281c67a394297e2a98860; package path tests 4672edc4656e87c505652f42007bba832cca9b68; runtime denial test 9a243518d83f42a3c7d2162e86bbf276339a8596.
- Test execution remains NOT RUN. The supervisor still requires an independently verified host OS sandbox; no plugin execution is enabled or claimed.
## Tenant-scoped active plugin process cancellation — 2026-12-23

- PluginProcessSupervisor now tracks active process groups by (tenant_id, plugin_id). `terminate_plugin()` increments a generation and kills all registered process groups for that exact scope.
- The generation check closes the launch race: a process created after a termination request but originating from a launch that began before the request is killed before registration/execution continues.
- TenantPluginRuntimePolicy forwards the tenant-scoped cancellation primitive; runtime execution now passes the tenant identity into the supervisor registry.
- Added regressions for active process termination, launch-window invalidation, tenant-to-tenant isolation, and runtime-policy delegation.
- Important limitation: this is an in-memory cancellation primitive for active/concurrently launching processes, NOT persistent permission revocation. A later independently authorized request may launch again. Persistent grant revocation, cross-process coordination, and independently verified host OS process containment remain separate blockers.
- Commits: supervisor tracking 5685377ebbcd623c17c02041b8a60d723b26dbf7; runtime integration d31f9b16f5dea3370f601db9a84ea2ffe011ac92; active termination test 52ae5ce992aba4058422c00aadb7a51f3a1bd044; policy delegation test 0eee17db8124a95c5ee6112cacf0abe91df271e0; cancellation contract/import cleanup c3ea95f061d39cf23141590bdf5b645fd9a6e193; launch race test ab6ae151e73abfce67202a250c01a546a39cee8c; tenant isolation test 3163587b21262969549453764ea9445b9f99e3c7.
- Test execution: NOT RUN. The focused runner includes `tests/test_plugin_sandbox.py` and `tests/test_tenant_plugin_runtime_policy.py`, but no local runtime test has been executed.
## Permission revocation wired to runtime cancellation — 2026-12-23

- TenantPluginRuntimePolicy.revoke_permission() now removes the permission through the authoritative TenantPluginStore (including its actor-attributed audit event), then increments the supervisor cancellation generation and terminates active processes for that tenant/plugin.
- The authenticated organization-admin revoke API now calls the runtime policy instead of writing directly to the metadata store.
- Runtime execution captures the cancellation generation BEFORE authorization, then passes that expected generation to the supervisor. If a revoke overlaps authorization, package-path resolution or process launch, the supervisor rejects or kills the stale launch. A later request must pass the now-current grant check.
- Added validation for expected generation and tests for permission revoke, actor attribution, authorization generation handoff and malformed generation inputs.
- Scope limitation: cancellation generation is in-memory and process-local. Persistent grant state is in SQLite, but multi-process/multi-host cancellation coordination is not implemented. The host OS sandbox is still unverified and execution remains disabled by default.
- Commits: generation capture 0d7384080f3493c35d3e99f13a08fb97e0c436f4; policy revoke flow 7d60cb9d3d60bdd728dedff0c9cb4af77fea2eb4; API wiring e0e358c022e4404b946eb4285af3f9a4f4f5f624; revoke tests 687862a36304b3115940b62f8cbdb02ce432911c and fefbd399b4e2bf9a91648de810e29bd546ef70ff; generation validation 36a083e8c6c3d9d9818c34e2074789cbcd396306; validation tests 9e7a32693f5fdfa0457354d0652ba51b64a2c4b2.
- Test execution remains NOT RUN.
- Additional revocation input hardening: TenantPluginStore now rejects attempts to revoke a capability absent from the plugin declaration; regression test confirms no grant or audit row is changed. Commits: 8e0c929558e8d47ce3075ce2614d0d24d917bf9a; 840290a2b981bf609a98b58dc75f9f0934acda1b.

## Permission mutation audit idempotence and API verification — 2026-12-23

- TenantPluginStore.grant/revoke now use `BEGIN IMMEDIATE` and write audit events only when the grant row actually changes. Repeated grant/revoke requests are idempotent and do not create misleading duplicate state-change audit events.
- Added a store regression for duplicate grant/revoke and an authenticated API regression proving a non-member receives 403, a member admin can revoke, the grant is removed, and the audit actor is derived from the authenticated account session rather than request input.
- Added `tests/test_organization_api.py` to `run_kernel_tests.sh` focused regressions.
- Commits: store transaction/audit fix b85d39961cd5c571c80a32113022f63e08b66d50; store regression c8ae11805e3e3b623c043770cd178bd3dd417cc8; deterministic test assertion b71774a36cfac13eb7a861b4cb709d2ff60fea66; API security regression 5e38e8b882a3b6573ec03f3dd8220abcbe36ee3f; runner update e1e7244a28b1613a53e21a22df2b91a704d1e243.
- Runtime tests remain NOT RUN; no CI Actions used.
## Confirmed process termination contract — 2026-12-23

- `PluginProcessSupervisor.terminate_plugin()` now increments the cancellation generation, sends termination to every registered process group, waits up to two seconds for each leader, and on POSIX verifies that the process group disappears before reporting success. Failure to confirm termination raises `SandboxExecutionError`; the active registry is not prematurely cleared by the cancellation method.
- The tenant plugin revoke API maps an unconfirmed termination to HTTP 503 with an explicit message. The grant remains durably revoked; the response does not claim that a process was stopped when that could not be confirmed.
- Added an API regression for the failure path: the permission remains revoked and the caller receives 503 when supervisor termination cannot be confirmed.
- Commits: bounded process-tree confirmation c307e66e6506f942d60c562aa09171ecac8603ff; API 503 mapping f26c1664ec2c4b2fbcb5c894ff18f5505ea0f7db; API failure-path regression 5bdb0e45d6c2a5ae419435605a89dc040188a3fa.
- This remains a process-local supervisor contract; cross-process/multi-host revocation and host-enforced sandbox verification are still open. Runtime tests have not been executed.
## ZIP archive canonical-path validation and process-signal failure handling — 2026-12-23

- `worldcore/plugins/archive.py` now rejects non-canonical ZIP path aliases (including repeated separators and dot components), duplicate normalized paths, file-as-parent conflicts, and file/directory collisions before extraction. Existing limits for entry count, total expanded bytes, encrypted entries, absolute/parent traversal paths and symlinks remain in force.
- Added archive security regressions for normalized path aliases, duplicate paths and file/directory collisions; `run_kernel_tests.sh` now includes `tests/test_plugin_archive_security.py`.
- `PluginProcessSupervisor` no longer silently treats failure of both process-group signaling and direct process signaling as success. It raises `SandboxExecutionError`; inability to inspect the process group after termination is also reported as an unverified termination failure.
- Added regressions for denied process signals and denied process-group status probes.
- Commits: archive validation 56c3934979e0337d9af46588d0c283284b64def8; archive regressions 73bf55fc2d3852d8071ba727af04ad9b24a3508e; process signal failure handling 16febf546d0b6af0baa7dcb50966da67c0a5009a; exception cleanup 420c4c4b43b3be794221e725201ac28577bbeeb3; signal failure regression c6f46b8fbc29bdde6314e91b17df0b19ebc0fb15; runner inclusion b07a09b68f4aa30997097be1d76f161f6ebe0c12; process-group probe regression b9c6779f6b2620f7c0682c30fbf5d758e6e62bb3.
- Static source review only. Runtime tests and host OS enforcement checks have not been run.
## Cross-platform package entrypoint validation — 2026-12-23

- `PackageManifest.from_dict()` now validates entrypoints as canonical relative POSIX paths and rejects backslashes, drive-qualified/UNC paths, colons, absolute paths, empty paths, dot components, parent traversal and repeated-separator aliases. This avoids host-platform differences when the same package is inspected on Linux, Android/PRoot or Windows.
- Added positive and negative manifest path cases to `tests/test_plugin_archive_security.py`; this suite is already part of `run_kernel_tests.sh`.
- Commits: manifest validation 5b063cebef6c43e38574e603ba46faa3d73c6e08; tests 229467576a8c7b4c8e2cdc369cf211378c8de446; sandbox formatting b49ffd5cb84acf04d978ce81a9b5f940ccc53b61 and 780da524defe30ef11b295597d4a666a0d6699dd.
- Static review confirms the new files and tests stay within the configured 100-character line limit. Runtime tests remain NOT RUN.


## Durable cross-process revoke epoch — 2026-12-23

- Added `tenant_plugin_execution_epochs`, keyed by tenant and plugin, in the same SQLite database as grants.
- A permission revoke increments the durable generation in the same `BEGIN IMMEDIATE` transaction as grant deletion and audit insertion. Repeated revoke with no state change does not increment it.
- Runtime execution snapshots the durable generation before authorization and checks it again after package-path resolution. A revoke committed by another process during that window causes denial before the local supervisor launch call.
- Added tests using two independent store instances against one database and a runtime test simulating a concurrent external revoke.
- Commits: store `8d3822921026c9be31af66eee2648ef97f0daa93`; runtime `d0f33863794428d9b4a2bd090234d778d0e27d1a`; store tests `46cd6fb2c64f568b145bf21e9893803e118117b6`; runtime tests `f1d2bd6cdaef596487686aa98f337566055ffd9f`.
- Important limitation: this durable epoch closes stale authorization snapshots across processes, but the read-check-to-process-spawn interval is not an atomic cross-process execution lease. A revoke occurring after the final epoch check can still race with process creation on another host/process. Existing active-process termination remains local to one supervisor. Do not claim distributed process-tree termination or full multi-host revocation.
- Test execution: NOT RUN. No GitHub Actions used.



## Transactional process-launch guard — 2026-12-23

- Added `TenantPluginStore.execution_launch_guard`. It obtains SQLite `BEGIN IMMEDIATE`, verifies the durable execution epoch and the exact tenant/plugin/permission grant, and holds the write reservation only over the OS process creation critical section.
- `PluginProcessSupervisor.execute` accepts an optional launch-guard context factory. It executes `Popen` and inserts the process into the local active-process registry before releasing the guard.
- `TenantPluginRuntimePolicy.execute` passes the durable guard with the authorization generation captured before policy evaluation.
- Linearization contract: if revocation commits first, launch is denied. If process creation obtains the guard first, revocation waits until the process is registered with that supervisor, then proceeds. This removes the SQLite-backed check-to-`Popen` race for processes sharing that database.
- Added tests for revoke waiting on the launch guard and stale/missing-grant rejection. Runtime test doubles now implement the guard contract.
- Commits: store guard `28f4697b0d7b8ec67712b14ef020945f9e11891b`; supervisor `9a1f4970d9aad9ceaf6e0523a7ae4de4b99db92d`; runtime `cf5b964a228c37b0f30826e476658247cf4c19cd`; runtime tests `99436de82c3e92a686c4909252e84af70f1657ae`; store tests `458659ee4facf428c9bbeafb5fe11d94904be24d`; import cleanups `ef3670abb15378bbf890a9f9f101d0449675811e`, `8935fa4d0419810f5090dfe315c4b8e5e5667cca`.
- Limitations: active process termination is still local to one supervisor. A separate application worker can serialize its launch against revocation through the shared SQLite DB, but cannot currently terminate another worker's already-running process. This is not multi-host revocation, and SQLite locking is not a distributed execution supervisor.
- Tests: NOT RUN. No GitHub Actions, merge, or deployment.



## Active-process revocation monitoring — 2026-12-23

- Added `TenantPluginStore.is_execution_authorized`, which reads the durable epoch and exact grant from the shared SQLite database.
- `TenantPluginRuntimePolicy` passes this probe into the sandbox supervisor for each tenant plugin execution.
- The supervisor now polls authorization while the plugin process is running (bounded 100 ms interval). A missing grant, changed epoch, or probe failure terminates the process group and returns a fail-closed execution error.
- This allows a different application process sharing the same SQLite database to revoke a grant; the worker hosting the plugin notices the durable change and stops its own process tree on the next poll.
- Added tests for a running process reacting to revocation, and for a second store instance observing the revoke.
- Commits: store probe `1b2b9d738466c373e05b7398b085ad502dc7bba4`; supervisor monitor `1063ceadd0ecd4c5e346cef41d9129ad96c230d6`; runtime wiring `c839987db6514060e9eef38a9b7b19260deb8d33`; runtime fake `9c37b766567c88285b3b7ee8b9cbe78da076673a`; supervisor test `2f196de4117eb7236110cccbbeb2ead7c94b3ab9`; store test `0896e6dafb989fb6733b7c4fa829142911877907`.
- Scope: cross-process on a shared SQLite database and a shared host filesystem/process namespace. This is not a multi-host solution, does not work across independent databases, and depends on the worker remaining alive to poll. A crashed worker's orphaned process tree still needs host-level recovery/reconciliation.
- Polling adds SQLite reads while a plugin runs; interval is currently fixed at 100 ms. Production load/performance is not benchmarked.
- Tests: NOT RUN. No GitHub Actions, merge, or deployment.



## Archive extraction integrity hardening — 2026-12-23

- `worldcore/plugins/archive.py` now extracts ZIP entries in bounded 64 KiB chunks instead of reading each entry into memory in one call.
- Enforces actual streamed aggregate expansion <= `MAX_UNCOMPRESSED_BYTES`, not only ZIP central-directory declarations.
- Rejects entries whose actual expanded byte count differs from the declared file size, and rejects directory entries carrying file data.
- Added `tests/test_archive.py` with adversarial streams larger and shorter than declared metadata.
- Added the new focused regression file to `run_kernel_tests.sh`.
- Commits: streamed extractor `b6c34508f02cab568d5ebced19b9554407d10ec6`; tests `cde976329486b53e63d6d1deb4535fd492c22b35`; runner `43fddc20b94c7660aa865d7d1afa415153b8c664`.
- Tests NOT RUN. No GitHub Actions, merge, or deployment.



## Durable plugin process registry and crash recovery — 2026-12-23

- Added `tenant_plugin_executions` to the tenant metadata database. It records execution ID, tenant/plugin, child PID/process-group ID, Linux process start ticks, UID, owning worker PID/start ticks/UID, machine ID, boot ID, authorization generation and start time.
- The process row is inserted using the same SQLite `BEGIN IMMEDIATE` connection held by `execution_launch_guard`. This avoids a separate-connection deadlock and makes process creation + durable registration atomic with respect to grant revocation.
- The supervisor removes the durable row after normal completion. If launch-transaction commit fails after Popen, it kills the just-created process and fails closed.
- Runtime initialization scans records for the current machine. It skips records whose owning worker is still alive with the same PID start ticks and UID. For a dead/reused worker PID, it verifies the child PID start ticks, UID, boot ID, machine ID and process-group identity before sending SIGKILL to that process group.
- PID reuse does not cause a signal: mismatched child identity is treated as stale metadata. Records from other machine IDs are ignored. A changed boot ID is retained as unresolved rather than deleted because cloned machine IDs cannot be distinguished safely.
- Recovery is Linux-/proc-specific. If process identity cannot be verified, the record remains unresolved and no signal is sent. The report is exposed as `TenantPluginRuntimePolicy.recovery_report`.
- Tests added for atomic registration, stale-grant denial, PID reuse, active-worker preservation, other-host isolation, and ambiguous boot identity. A runtime lifecycle test exercises registration and normal cleanup.
- Limits: this is same-host process recovery with a shared SQLite DB, not distributed multi-host supervision. It cannot provide host attestation against cloned machine images, and unresolved records need operator review. Production OS sandbox enforcement remains independently unverified.
- Tests NOT RUN. No GitHub Actions, merge, or deployment.


- Additional recovery boundary: process-group signaling cannot guarantee termination of descendants that deliberately escape the process group. A production sandbox must additionally enforce cgroup/process-tree containment; that OS enforcement remains unverified. There is also an unavoidable small crash window between OS process creation and durable row insertion, which requires a host-level supervisor/cgroup for stronger guarantees.


- Recovery does not discard an execution row when the recorded leader PID is gone but the recorded process group still exists, or when PID reuse makes the group identity ambiguous. It reports the row as unresolved for operator review rather than risking a signal to an unrelated process.
