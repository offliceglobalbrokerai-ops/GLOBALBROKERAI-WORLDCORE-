# OMNIOGEN — Next-generation control deck

## Product direction

OMNIOGEN is intended to be a governed execution environment for people and AI agents, not another agent chat window. Its design principle is **proof-carrying autonomy**: an agent may act only inside an explicit mission envelope, under bounded authority, with a pre-action consequence review, adversarial checks, a recovery path, and verifiable evidence of what actually happened.

This is a product direction and implementation plan. Only the specific backend-enforced slices identified as implemented below have active controls; the broader architecture is not yet enforced as a whole.

## Control modules

1. **Mission Envelope** — objective, permitted resources, scope, expiry, budget, and explicit deny-by-default boundaries.
2. **Impact Preview** — affected resources, dependency graph, blast radius, reversibility, and approvals before dispatch.
3. **Continuity Capsule** — portable, secret-free work state for safe handoff between people, agents, and devices.
4. **Proof-of-Function Passport** — evidence-based lifecycle state: designed, implemented, API-wired, tested, runtime-observed, independently verified.
5. **Reality Twin** — compare proposed changes against a versioned snapshot of dependencies and system state; detect conflicts and likely side effects.
6. **Adversarial Rehearsal** — replay hostile or malformed inputs, privilege escalation attempts, tool failure, race conditions, and mid-run identity revocation before release.
7. **Recovery Proof** — require a verified checkpoint, tested restoration procedure, recovery owner, and measurable recovery objective before consequential actions.
8. **Autonomy Governor** — enforce per-mission limits for steps, elapsed time, cost, data volume, external side effects, and delegated-agent depth. Exhaustion stops execution; it never silently raises its own limits.

## Differentiation strategy

Public market research already documents agent identity, runtime authorization, human approval, policy replay, rollback, signed audit records, and agent lifecycle governance in existing products and guidance. OMNIOGEN must therefore not position these individual capabilities as unique.

The intended differentiation is their integration into one portable, local-first execution contract that binds:
- the human's intended outcome;
- exact authority and resource scope;
- a pre-execution consequence model;
- adversarial test coverage;
- hard autonomy budgets;
- an independently verifiable execution receipt;
- a recovery proof tied to the exact change;
- continuity handoff without transferring secrets.

A stronger claim such as "world-first" or "nobody else has this" requires a dated competitor matrix, patent/prior-art review where relevant, and hands-on validation. It is not established by this document.

## Required backend architecture

### A. Mission contract
Persist a signed, versioned contract with mission ID, requester, accountable owner, objective, allowed tools/resources, denied actions, data classification, environment, expiry, step/time/cost/data budgets, approval policy, and recovery requirements.

### B. Policy enforcement point
Every tool call and delegation must pass a server-side policy decision. The agent cannot modify its own policy, expand scope, mint credentials, or bypass the enforcement point. Default is deny. Credentials must be short-lived and scoped to one mission and resource.

### C. Consequence graph
Build a versioned dependency graph from registered adapters and observed state. For each proposed change calculate affected nodes, indirect effects, conflicts, reversibility, and confidence. Unknown dependencies must increase risk and can block execution.

### D. Rehearsal engine
Run deterministic policy and failure scenarios against a sandbox or recorded fixture. Record test definitions, environment version, inputs, outputs, and failures. A green result is valid only for the exact contract and version tested.

### E. Execution receipt
For each action record the mission contract hash, actor and agent identities, policy decision, approval identity, tool and version, request/response digests, timestamps, side-effect references, and recovery checkpoint. Sign and chain receipts; support offline verification and export. Never claim that a signature proves an event was captured unless capture coverage is independently established.

### F. Recovery coordinator
Before an action is released, verify the existence and accessibility of a checkpoint and a tested compensating action or rollback. After execution, verify restoration against explicit invariants. A rollback request is not proof of successful recovery.

### G. Autonomy governor
Enforce budgets centrally at the execution boundary, including across child agents. Delegation inherits or reduces authority and budgets; it cannot increase them. Budget exhaustion, policy uncertainty, lost identity, or missing evidence stops the mission and requires an authorized human decision.

## Delivery sequence

1. Replace UI-only controls with persistent backend mission-contract APIs and schema tests.
2. Add deny-by-default authorization at every tool invocation and delegation boundary.
3. Add immutable, attributable execution receipts and offline verification.
4. Implement hard budget enforcement and immediate revocation.
5. Add adapter-based consequence graph and impact analysis.
6. Add adversarial replay and release gates.
7. Add checkpoint verification, restore tests, and recovery invariants.
8. Connect the UI to live APIs; show each capability's evidence state without optimistic labels.
9. Run threat modelling, abuse-case testing, concurrency tests, recovery drills, and independent security review.

## Current implementation status

The frontend component `frontend/src/OmniogenControlDeck.tsx` presents the module catalogue and live operational sections. Mission Contracts, step/cost/impact budgets, Evidence Ledger, AI Workforce task governance, Plugin Control lifecycle operations, and the Impact Preview assessment/approval flow are connected to backend APIs. Impact Preview rechecks decisions at the AI task dispatch boundary. Its dependency graph, measured blast-radius simulation, cryptographic approver signatures, and independent validation remain incomplete. Adversarial Rehearsal, Recovery Proof, Continuity Capsule, Reality Twin, Proof-of-Function Passport, and Release Gate remain architecture/design items until their backend enforcement and tests exist. No UI control by itself creates a security boundary.

Do not mark a module production-ready until its backend enforcement, automated tests, runtime evidence, and recovery behavior are verified. No GitHub Actions workflow is required or introduced by this work.


## Implemented vertical slice — Mission Contract (2026-12-24)

The first backend slice is now present on the implementation branch:

- `worldcore/omniogen/missions.py` stores mission contracts in the existing local SQLite database.
- `POST /omniogen/missions` accepts a contract only when its owner module is enabled and every requested capability is already explicitly granted by the kernel.
- `POST /omniogen/missions/{mission_id}/authorize` rechecks the live kernel capability, contract status, expiry, allowed capability, forbidden action and budgets. Budget consumption is performed atomically in SQLite.
- `POST /omniogen/missions/{mission_id}/revoke` revokes a contract; subsequent authorization is denied.
- `TaskStore` stores a `mission_contract_id`. Global and organization-scoped AI task HTTP routes require a matching Mission Contract; execution rechecks the AI runtime capability and consumes one contract step before provider dispatch. A revoked, expired, wrong-scope, wrong-owner or over-budget contract blocks that task.
- The OMNIOGEN control deck now creates, lists, authorizes and revokes global contracts through the API. Organization APIs also provide tenant-scoped create/list/read/authorize/revoke operations. Both global and tenant AI task execution require a contract from the corresponding scope.
- Kernel events record mission creation, authorization, denial, task authorization and revocation.
- Regression tests were added in `tests/test_omniogen_missions.py`.

### Verification boundary

The GitHub branch contains the implementation and tests, but no test suite or frontend build was executed in this editing session. Do not describe the slice as test-passing or production-ready until the tests, build, concurrency checks, tenant isolation review and security review have actually run. Organization Mission Contracts are scoped to the resolved organization, and tenant task creation/execution can only use a contract from that same organization. Legacy unbound queued records remain readable but cannot be executed through the governed global or tenant task routes. Global local-installation mission routes are still not account-authenticated; do not expose them on a public network until that boundary is secured.


## Proof-carrying execution ledger — implementation slice (2026-12-24)

The Mission Contract store now writes a local SHA-256 hash-chained receipt for mission creation, successful authorization, denied authorization, and revocation. Each receipt contains a sequence number, event timestamp, mission ID, event type, actor ID, canonicalized details, previous hash, and current hash. The append for successful authorization and mission lifecycle mutations shares the SQLite transaction with the corresponding state change.

Read-only endpoints:
- `GET /omniogen/missions/evidence` returns the most recent receipts and current chain verification.
- `GET /omniogen/missions/evidence/verify` recomputes the chain from the first record and reports the first integrity failure.

The OMNIOGEN panel includes a live Evidence Ledger view that reads these endpoints and displays chain status, verified count, receipt events, and hash prefixes. Regression tests cover a valid lifecycle chain and detection of a modified receipt payload.

Security boundary: this is tamper-evident integrity checking, not a digital signature or immutable external anchoring. An attacker able to rewrite the complete local database can recompute the chain. Signed receipts, protected key custody, external checkpoint anchoring, and comprehensive execution-boundary coverage remain future work. Receipt chains are partitioned by organization so the global evidence endpoint does not expose tenant mission receipts; organization members can verify only their own organization's chain. No test or frontend build result is claimed until executed.


## OMNIOGEN technical operations panel

The frontend entry point now presents OMNIOGEN as the primary control center and exposes five navigable views:

- **Operational overview:** live reads from kernel health, module registry, plugins, AI tasks, mission contracts, and evidence verification endpoints. Failed sources are reported rather than silently treated as healthy.
- **Mission Contracts:** create a bounded mission, inspect stored contracts, request a server authorization check, and revoke an active contract.
- **Evidence Ledger:** inspect hash-chained receipts and re-run integrity verification.
- **AI Workforce:** inspect actual task records and their provider/model/status.
- **Plugin Control:** register and unregister declarative plugin manifests, enable/disable plugins, and grant/revoke declared permissions through the existing kernel API. The panel keeps requested and granted permissions separate; registration does not execute plugin code.

The overview also shows the intended Proof-Carrying Execution pipeline and marks architecture-only modules separately from partially implemented backend features. UI presence is not treated as proof that a backend capability is complete. Frontend type-check/build and backend test execution are still required before release.

### Mission Governor panel controls

The Mission Contracts view exposes configurable step, cost-unit, and impact-unit ceilings when creating a contract. It displays used-versus-maximum values for all three budgets and allows a controlled authorization check to submit test cost and impact values. The check consumes one step only when accepted; denied over-budget requests must leave all budget counters unchanged. The authorization-check action uses the first capability declared by the selected contract rather than assuming `ai.execute`. Regression coverage was extended for cost/impact exhaustion and expired-contract rejection. These changes are committed on the implementation branch; test execution and frontend build remain unverified.


### Plugin Control panel wiring

The Plugin Control view now calls the existing `/plugins` lifecycle endpoints: register, enable, disable, grant permission, revoke permission, and unregister. Permission input is checked by the backend against the plugin manifest; undeclared permissions are rejected. The catalog remains metadata-only: this panel does not claim that external plugin code is executed or that every external tool invocation is yet guarded by Mission Contracts. Backend lifecycle and permission-gate tests already exist in `tests/test_plugins.py`; the frontend build and a browser-level interaction test still need to run.


### Tenant-scoped AI Workforce enforcement

Organization Mission Contract endpoints now live under `/organizations/{organization_id}/omniogen/missions`. Access is resolved through the organization membership service. Mission reads, authorization, revocation, and task execution are filtered by the resolved organization ID. Organization task creation rejects missing or cross-organization contracts; task execution consumes one step from the matching tenant contract before provider dispatch. Evidence receipts are hash-chained separately per tenant and exposed through organization-scoped evidence endpoints; the global evidence endpoints return only installation-level receipts. Regression tests cover tenant isolation, governed execution, and evidence privacy. Global local-installation mission endpoints remain unauthenticated and must not be exposed publicly until account authentication is added.


## Impact Preview — implementation slice (2026-12-24)

Implemented on the OMNIOGEN work branch:

- `worldcore/omniogen/impact.py` defines a bounded action-plan schema and deterministic rule engine.
- The engine validates mission status and expiry, requested capability, explicitly forbidden actions, and remaining step/cost/impact budgets without consuming any budget.
- Risk classification considers reversibility, external side effects, data sensitivity, estimated impact, and estimated cost. The generic path uses an explicit action-to-capability allowlist; unknown action types and capability mismatches fail closed. Critical action classes (financial transfer, credential export, security disable, and mass delete) are blocked from this generic path.
- Decisions are explicit: `allow`, `approval_required`, or `block`; the response includes machine-readable block reasons, explicit risk factors, mitigations, a risk score, and flags proving that preview did not start execution or consume budget.
- `POST /omniogen/impact-preview` is protected by the existing installation bearer-token middleware when API tokens are configured. `POST /organizations/{organization_id}/omniogen/impact-preview` resolves the authenticated organization member and reads only that organization's mission.
- Each preview is persisted with a 15-minute expiry and recorded as `impact.preview` in the corresponding installation or tenant evidence chain.
- Medium/high/critical-risk plans without policy violations enter a persisted pending-approval state. Installation decisions use the local installation-admin boundary; organization decisions require an organization admin. Approve/reject decisions are recorded in the matching evidence chain.
- An approval is bound to the exact canonical action-plan hash, mission, tenant, expiry, provider/model target, and SHA-256 digest of the exact AI prompt. The prompt itself is not copied into preview evidence or persisted plan context; only a context digest and the canonical plan fingerprint are retained. It is consumed atomically once at task dispatch and cannot be replayed or reused for a different prompt, provider, model, or plan. AI task records can carry the approval ID.
- Global and organization AI task execution repeat the deterministic assessment, including checking that the provider remains registered, immediately before mission budget consumption and provider dispatch. A blocked or approval-required result stops dispatch. Non-local provider identifiers are treated as external side effects by default; local Ollama/local providers and provider names ending in `-local` are treated as local.
- The OMNIOGEN panel includes an interactive Impact Preview form with contract selection, action, target, capability, estimated budgets, reversibility, external-side-effect flag, data classification, decision, reasons, and mitigations. For `ai.task.execute`, the panel derives the exact provider/model target, offers persisted approve/reject controls, and exposes a one-click create-and-run path only after the current preview allows execution or its exact plan has been approved. Editing any plan input clears the prior preview so a stale approval cannot be launched from the panel.
- The current AI task adapter explicitly estimates one step and zero cost/impact units because the task runtime does not yet meter token cost or measure actual operational impact. The exact prompt is hashed before approval; only its digest is stored with the preview, not the prompt text. It treats the task as reversible/internal; externality is inferred from provider metadata conventions. These are conservative integration defaults, not measured impact data.
- Regression coverage has been added for side-effect-free preview, risk classification, forbidden and unsupported actions, budget checks, tenant isolation, evidence integrity, external-provider dispatch blocking, exact-plan approval binding, and single-use approval consumption. These tests are committed but have not yet been executed.

### Click-through workflow in the OMNIOGEN panel

1. Open **Impact Preview** from the control-deck navigation and select an active Mission Contract.
2. Keep the action as `ai.task.execute`, choose a provider/model registered in the runtime, and enter the exact AI prompt.
3. Select **Vyhodnotit dopady před akcí**. The server checks the contract, budgets, capability, provider registration, risk factors, and the prompt digest. No task is dispatched and no mission budget is consumed.
4. If the result is `approval_required`, an installation administrator or organization administrator (depending on scope) approves or rejects that exact preview. The approval expires after 15 minutes.
5. After approval, **Vytvořit a spustit úlohu podle tohoto posouzení** creates the task with the same prompt/provider/model and passes the approval ID. The execution endpoint recomputes the plan and prompt digest, consumes approval once, rechecks the mission and provider, and only then dispatches.
6. A changed prompt, provider, model, contract, or plan requires a new preview. The UI clears the previous result when plan inputs change.

### Known limits — do not overstate

This is a deterministic rules engine, not an AI prediction model or a live dependency graph. Its estimates depend on values supplied by the caller; it does not yet discover actual affected resources, calculate transitive blast radius, inspect a target system, or run a sandbox simulation. The generic approval-required outcome is a hard stop until an authorized approval is recorded. Organization approval requires an authenticated organization admin; installation approval uses the installation-admin API boundary and should be protected by a configured bearer token when the service is reachable beyond localhost. Individual cryptographic signatures for approvers are not implemented. Provider locality is inferred from the configured provider identifier and must be replaced with trusted provider metadata before production. A preview is advisory and does not reserve budgets; the execution boundary rechecks the contract and budgets atomically before dispatch. The existing receipt chain remains tamper-evident, not cryptographically signed or externally immutable.

No test suite or frontend build result is claimed until the final verification pass has been run.
