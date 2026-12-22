# WORLD CORE X — Parallel Evolution Intelligence Architecture

Status: proposed architecture and staged engineering specification; not implemented or certified.

## 1. Purpose

Build a controlled parallel research-and-optimization system that can generate candidate improvements, evaluate them against reproducible baselines, learn from verified outcomes, and submit the best candidates for human-approved integration. It must not rewrite or replace the production kernel autonomously.

The goal is measurable improvement in defined workload metrics, not an unbounded or scientifically undefined claim of "more than 100% performance".

## 2. Recommended initial scale

Start with **8 independent worker lanes** on the development device/server:
1. Baseline measurement and profiling.
2. Algorithm and data-structure optimization.
3. Test generation and edge-case discovery.
4. Security and adversarial testing.
5. Resource and memory optimization.
6. Reliability, crash recovery and fault injection.
7. Architecture and dependency review.
8. Independent result replication and regression verification.

The coordinator is not counted as a worker lane. Each lane is a constrained task runner, not an autonomous privileged agent. On a constrained Android device, use 2–4 concurrent lanes; on a capable development host, begin with 8 and scale only after measured resource headroom. These are starting limits, not claims about current repository capacity.

## 3. Closed-loop workflow

1. **Baseline** — record commit, environment, test set, hardware, runtime, memory, CPU, and workload.
2. **Hypothesis** — create one narrowly scoped, falsifiable optimization proposal.
3. **Candidate** — produce an isolated patch or experiment branch/worktree; never edit the active production branch directly.
4. **Static gates** — formatting, lint, type checks, dependency and secret scans.
5. **Correctness gates** — unit, integration, property-based, regression and compatibility tests.
6. **Security gates** — tenant-boundary, permission, malicious-input, archive, sandbox and secret-leak tests.
7. **Performance gates** — repeated benchmark runs against the same baseline and workload; report median and p95, variance, CPU, memory, and energy where measurable.
8. **Independent replication** — a separate lane reruns the candidate and checks that the result is reproducible.
9. **Decision** — accept only when correctness and security remain green and the measured target metric improves without unacceptable regressions.
10. **Human approval** — create a reviewable patch/PR. No automatic merge or production rollout.
11. **Learning record** — preserve hypothesis, code diff, environment, raw results, failures, reviewer decision and reproducibility metadata.

## 4. Optimization scorecard

Never collapse all quality into one opaque "superintelligence score". Report separate metrics:
- Correctness: pass rate and invariant violations.
- Security: confirmed findings by severity; unauthorized access must remain zero in the test suite.
- Latency: median and p95.
- Throughput: completed valid workloads per second/minute.
- Resource use: peak and steady-state RAM, CPU time, storage and energy when available.
- Reliability: crash rate, recovery time, retry correctness and data-loss rate.
- Reproducibility: independent rerun agreement.
- Maintainability: complexity, test coverage of changed behavior, dependency footprint.

A candidate is rejected if it improves speed by weakening security, correctness, isolation, durability or auditability.

## 5. Safe autonomy boundaries

Allowed without approval:
- Read repository content.
- Run tests and benchmarks in an isolated, resource-limited environment.
- Generate candidate patches in disposable workspaces.
- Compare results and produce reports.

Requires explicit approval:
- Modify protected or active integration branches.
- Change permissions, sandbox policy, authentication, signing keys or production configuration.
- Add dependencies, network egress or external AI providers.
- Merge, publish releases, deploy, delete user data or alter persistent production state.

Forbidden:
- Self-granting privileges or capabilities.
- Disabling tests, audit, security checks or resource limits to improve a score.
- Executing untrusted generated code on the host.
- Treating model-generated test results as evidence without actual execution.
- Autonomous merging or production deployment.

## 6. Isolation and resource budgets

Each worker must have:
- A separate temporary workspace and unique run ID.
- Read-only source input plus a disposable candidate output area.
- Explicit CPU, memory, disk, process-count and wall-clock limits enforced by the OS/container runtime.
- Network disabled by default; allowlisted access only when a task requires it.
- No production credentials, signing keys, account tokens or user datasets.
- Structured logs with bounded size and retention.
- Cancellation and cleanup verified after success, timeout and crash.

Process-local counters in WORLD CORE are not sufficient as OS enforcement or distributed quotas. Until an external sandbox and shared quotas are verified, keep execution local, single-process and fail-closed.

## 7. Learning without uncontrolled self-modification

Store learning as versioned experiment records and approved knowledge artifacts. A worker may propose changes to algorithms, prompts, tests or architecture, but it cannot silently rewrite its own policy, tool permissions, evaluator, acceptance criteria or audit history. Evaluators should be independent of the worker being evaluated to reduce reward hacking and circular validation.

## 8. Rollout stages

- Stage A — benchmark harness and experiment ledger only; no code-writing agents.
- Stage B — 2–4 isolated workers generating candidate patches; manual review.
- Stage C — 8 lanes with independent replication and adversarial testing.
- Stage D — scale concurrency only after OS isolation, shared resource controls, queue recovery and workload benchmarks are proven.
- Stage E — optional multi-host research pool, only with authenticated workers, signed artifacts, tenant isolation and centralized audit.

## 9. Definition of "ready"

The feature is not test-ready until:
- Baselines are reproducible from a clean checkout.
- Worker isolation is verified at the OS boundary.
- Resource exhaustion and cancellation tests pass.
- A malicious candidate cannot access secrets, host files or other tenants.
- A failed or killed worker cannot corrupt the source branch or experiment ledger.
- Candidate results are independently reproducible.
- The system refuses to accept a faster but incorrect or less secure candidate.
- Full regression suite and security suite have actually run in the declared environment.

## 10. Current implementation status

This document defines the target architecture only. No parallel evolutionary workers, autonomous self-learning loop, or superintelligence capability is claimed to exist in the current repository. Implementation must proceed in staged, testable modules and respect the repository's no-GitHub-Actions and no-main-change constraints.

## Implementation update — Stage A evidence ledger

The repository now includes `worldcore/ai/evolution_ledger.py` and
`tests/test_evolution_ledger.py`.

Implemented in this stage:
- SQLite-backed experiment records with owner-scoped reads and decisions.
- Immutable baseline, candidate and independent-replication measurements.
- Structured metrics, commit references, correctness/security gate results and
  environment metadata required for reproducibility.
- Acceptance checks for minimum target-metric improvement, identical run
  environment, matching baseline/candidate references and independent
  replication within a bounded tolerance.
- Fail-closed decisions when measurements are missing, correctness/security
  gates fail, the environment differs or replication does not agree.
- A positive decision means **verified for human review only**. The ledger
  cannot execute candidate code, write source branches, merge or deploy.

The focused Ubuntu and AI CORE test runners include the new ledger suite.
This implementation is the experiment evidence and decision-record layer,
not yet a sandboxed autonomous code-generation or benchmark-execution system.
Actual test execution remains a separate validation requirement.

## Implementation update — Stage A benchmark harness

The repository also includes `worldcore/ai/benchmark_harness.py` and
`tests/test_benchmark_harness.py`.

- Benchmarks can run only callbacks explicitly registered by trusted application
  code. The harness accepts no Python source, shell command, module path or
  remotely supplied executable.
- Iterations and warmups have hard configured bounds.
- Every invocation receives a fresh JSON-compatible payload snapshot.
- Outputs must be deterministic and finite JSON-compatible data; the harness
  records a SHA-256 output fingerprint.
- Results include callback latency median/p95, measured callback throughput and
  peak traced Python memory.
- Memory tracing is stopped even when a benchmark fails.

The harness returns measurements; it does not automatically write to the
EvolutionLedger yet. A reviewed adapter is still needed to bind a baseline,
candidate and independent replication run to a single experiment record.
The two new suites currently define 19 test functions and 25 parameterized
test cases in total. They have been added to the focused local validation
scripts; they have not yet been executed in this GitHub-only workflow.

## Implementation update — benchmark-to-ledger adapter

`worldcore/ai/evolution_runner.py` now connects the registered benchmark
harness to the SQLite evidence ledger. It verifies experiment ownership and
the expected baseline/candidate commit reference before running a benchmark,
then records throughput, median/p95 latency and traced memory under the
selected experiment role.

Correctness and security results remain explicit inputs from separate test
and security runs; benchmark speed cannot mark either gate as passed. The
adapter does not execute untrusted code or modify source control.

The three new suites now contain 22 test functions and 28 test cases, including
parameterized cases. All three are included in both local validation scripts.
They are prepared but have not yet been executed in this workflow.


## Implementation update — bounded Evolution Coordinator

The repository now includes `worldcore/ai/evolution_coordinator.py` and
`tests/test_evolution_coordinator.py`.

- Creates an owner-scoped experiment in the evidence ledger and five unique
  structured role tasks: hypothesis, candidate design, independent review,
  security review and replication planning.
- Schedules tasks through an explicitly created AI CORE ONE virtual node with
  a bounded worker and pending-task budget.
- Accepts exactly five trusted application callbacks; it does not load
  dynamically generated handlers or execute source supplied in task payloads.
- Every task receives unique task/run IDs and a JSON-only context snapshot.
- Each plan can be scheduled once by its recorded owner. Results are returned
  as futures for explicit downstream handling.
- Task metadata explicitly disables generated-code execution and source-control
  modification. The coordinator does not run benchmarks, mark correctness or
  security gates as passed, evaluate the ledger, create commits, merge or deploy.

The focused test scripts now include the coordinator module and its tests.
The coordinator is an orchestration layer, not an autonomous coding agent or
an OS-level sandbox. Actual test execution remains required before validation.


## Implementation update — durable task journal and result collection

The coordinator now uses `worldcore/ai/evolution_task_journal.py` by default,
with a SQLite journal adjacent to the configured EvolutionLedger database.
The journal can also be supplied explicitly.

- Plan registration stores each role's task ID, run ID, capability and bounded
  JSON payload before scheduling.
- The coordinator claims tasks before submitting them to AI CORE ONE.
- Future callbacks persist successful finite-JSON results or bounded failure
  records. Repeated completion is idempotent only when the stored result is
  identical; results are immutable after completion.
- Owner-scoped status reads expose pending, running, completed and failed tasks.
- An interrupted running task is not silently retried. Explicit recovery
  confirmation requeues it with **at-least-once** semantics; handlers must be
  idempotent on run_id because the prior execution may have completed an
  external side effect before the process stopped.
- `resume_pending` submits only pending tasks from an already issued plan,
  allowing recovery after a partial submission or an explicit interruption reset.
- The journal enforces unique task IDs, run IDs and role-per-plan, plus a
  32 KiB JSON payload/result bound and bounded error text.

The journal is persistence and audit state, not an OS process supervisor.
It does not prove that a remote worker stopped after a timeout, and recovery
must not be treated as exactly-once execution. The focused test scripts now
include journal tests and coordinator persistence assertions. These tests are
prepared but have not yet been executed in this GitHub-only workflow.


## Implementation update — deterministic Evolution Intelligence Analyzer

The repository now includes `worldcore/ai/evolution_intelligence_analyzer.py`
and `tests/test_evolution_intelligence_analyzer.py`.

- Reads owner-scoped experiment and measurement evidence from the ledger.
- Produces per-metric baseline/candidate/replication comparisons and percentage
  changes without combining unlike metrics into a synthetic score.
- Reports missing evidence, failed correctness/security gates, environment
  mismatches, commit mismatches and replication divergence.
- Marks secondary metric direction as unclassified unless the experiment
  explicitly defines its direction; it does not guess whether lower or higher
  is better.
- Drafts cautious follow-up hypotheses only when the relevant evidence is
  complete enough and no error-level gate finding exists. Suggestions always
  require human review.
- A zero baseline is handled without division by zero and is explicitly
  identified as unsuitable for an ordinary percentage comparison.

This analyzer is deterministic evidence interpretation, not machine learning,
causal inference, autonomous code generation or a self-modifying intelligence.
It does not alter ledger decisions or acceptance thresholds. The new suite is
included in both local focused test runners. Tests have been prepared but not
executed in this GitHub-only workflow.


## Implementation update — persistent Evolution Knowledge Engine

The repository now includes `worldcore/ai/evolution_knowledge_engine.py`
and `tests/test_evolution_knowledge_engine.py`.

- Captures only finalized ledger experiments with complete baseline,
  candidate and replication evidence.
- Stores a versioned structured analysis and the ledger's final decision in
  a separate SQLite knowledge database.
- Uses owner-scoped records, deterministic record IDs and SHA-256 evidence
  fingerprints.
- Repeated capture of unchanged evidence is idempotent. A different evidence
  fingerprint for an already captured experiment is rejected rather than
  silently overwriting history.
- Supports bounded recent-history and similar-experiment lookup by component,
  target metric and optimization direction.
- Preserves rejected experiments as negative evidence; it does not discard
  failures or turn them into successful recommendations.
- Uses explicit SQLite connection closing and bounded query limits.

The knowledge engine is a persistent evidence index, not a vector database,
general-purpose memory model or autonomous learner. Similarity currently means
exact matching of the declared component, metric and direction fields. It does
not infer causality or execute follow-up hypotheses. New experiments still
require an explicit coordinator call and human-controlled workflow.

The focused AI CORE ONE and Ubuntu test runners include the new module and
tests. Tests have been prepared but have not been executed in this workflow.


### Additional evidence-gating refinement

Positive follow-up hypotheses are now emitted only when the ledger status is
`verified_for_human_review` and no error-level evidence finding exists.
A rejected experiment may still be retained in the knowledge database as
negative evidence, but replication divergence or a failed gate cannot seed a
positive optimization proposal. A regression test covers this distinction.


## Implementation update — evidence-backed Evolution Experiment Generator

Added `worldcore/ai/evolution_experiment_generator.py` and its focused tests.
It drafts proposals only from complete verified knowledge records and
analyzer-authored follow-up hypotheses. Rejected, incomplete, or error-gated
records cannot produce proposals. Each proposal preserves the source record ID
and evidence fingerprint. Creating a coordinator plan is an explicit separate
call; it embeds provenance and the human-review requirement. It does not
schedule workers, execute generated code, modify Git, merge, or deploy.
Tests are included in local runners but have not been executed in this
GitHub-only workflow.
