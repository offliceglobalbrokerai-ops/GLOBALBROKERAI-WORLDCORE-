# AI CORE ONE — Distributed Compute Architecture

Status: architecture specification and implementation boundary  
Target branch: `evolution/virtual-assistants-16`  
Automation policy: GitHub Actions must remain disabled and must not be added.

## Product objective

AI CORE ONE is an installable software compute fabric. A phone, tablet, or PC is the user-facing controller; useful work may be delegated to other explicitly connected compute nodes. The goal is to make a modest device control a much larger pool of available compute, potentially including several PCs or servers.

The software cannot manufacture physical CPU, GPU, memory, energy, or network capacity. It can discover, coordinate, pool, and use capacity that exists on devices whose owners have explicitly enrolled them, or on infrastructure the user has authorized. Claims such as “two or three notebooks” are targets to measure against named workloads and reference machines, not guaranteed equivalence.

## 32 × 32 execution model

- 32 top-level lanes.
- 32 sublanes per lane.
- 1,024 stable logical task slots.
- Logical slots are scheduling identities, not CPU cores, threads, GPUs, or simultaneously running AI models.
- A resource-aware scheduler maps eligible tasks onto the currently available local and remote workers.
- Actual concurrency is limited by measured CPU/GPU/memory, thermal state, battery policy, network quality, and node availability.

## System components

1. **Controller** — installed on the phone or desktop; exposes the local API and user controls.
2. **Hierarchical scheduler** — maps work to lane/sub-lane slots, enforces quotas, priorities, deadlines, cancellation, and backpressure.
3. **Node registry** — records enrolled nodes, capabilities, software versions, trust state, last heartbeat, and resource limits.
4. **Worker agent** — opt-in software installed on each contributing PC/server/device. It advertises only approved capabilities and resource budgets.
5. **Transport adapter** — authenticated encrypted communication between controller and worker agents. Network access is opt-in; no open inbound listener by default.
6. **Task protocol** — versioned, typed task envelopes and bounded result payloads. Never accept executable code as a task payload.
7. **Result verifier** — validates schema, provenance, hashes, deterministic checks where possible, and optional independent replication.
8. **Telemetry and benchmark suite** — measures throughput, latency, failures, energy, thermal throttling, network overhead, and cost.

## How external compute is added

- The user explicitly pairs a worker device and approves its role and resource budget.
- The worker proves its identity and negotiates protocol version and supported task types.
- The worker reports available resources; the controller applies conservative limits.
- Tasks are dispatched only when their data, trust level, and workload type are permitted on that node.
- The worker returns a typed result plus execution metadata; the controller validates it before accepting it.
- A node can be paused, revoked, or disconnected at any time.

No third-party device is silently enrolled. No public internet machine is used without its owner's consent. No automatic paid cloud fallback is allowed.

## Security requirements

- Mutual authentication and encrypted transport for remote nodes.
- Per-node identity, revocation, replay protection, bounded message sizes, and protocol versioning.
- Network disabled by default until a transport adapter is explicitly configured.
- No arbitrary shell, Python, or plugin-code execution from remote task messages.
- Per-task CPU, memory, disk, time, and output limits.
- Secrets and production credentials never enter worker task payloads.
- Sensitive user data stays local unless the user explicitly authorizes a data-sharing policy.
- Results from untrusted nodes are treated as untrusted; sensitive or critical tasks require verification or independent replication.
- No autonomous production deployment, repository writes, permission escalation, or disabling of tests/audit.

## Performance policy

The scheduler must benchmark the real workload. More nodes do not always mean faster execution: communication, serialization, synchronization, memory limits, and thermal throttling can dominate. Parallelize tasks that can be split safely; keep sequential workloads local when remote execution would add overhead.

A device profile may reduce local concurrency to protect battery and thermals. Extended/swap RAM is not treated as physical RAM. The system must never claim that virtual memory creates equivalent physical compute capacity.

## Development milestones

1. Implement the 1,024-slot logical fabric and bounded local execution.
2. Add node registry, resource advertisement, and capability negotiation.
3. Define versioned task/result protocol and authenticated transport.
4. Build opt-in worker agents for desktop Linux, Windows, and macOS; then Android where platform constraints permit.
5. Add workload partitioning, result verification, and fault recovery.
6. Publish reproducible benchmarks against named reference devices and workloads.
7. Add user-facing enrollment, permissions, resource caps, pause/revoke, and network/data policies.

## Acceptance criteria

- The 32 × 32 logical address space is stable and testable.
- Queue and worker limits are bounded; overload is rejected or back-pressured.
- A node cannot execute a task type it has not explicitly advertised and been authorized to run.
- Disconnects, stale heartbeats, malformed results, and revoked identities are handled safely.
- Tests run locally; no GitHub Actions workflow is introduced.
- Performance claims are supported by reproducible benchmark reports, including baseline hardware and workload details.

## Virtual network fabric and self-expansion

AI CORE ONE must treat its network fabric as a first-class product capability. It may create virtual nodes, isolated workspaces, logical processors, queues, and task graphs in software. A virtual node is a schedulable execution environment backed by a real enrolled worker, a local process/container/VM, or an explicitly provisioned remote machine. A virtual node without an assigned physical host is a logical placeholder and contributes no compute capacity.

The controller may create and retire these virtual entities automatically within administrator-approved quotas. It must not create cloud accounts, incur charges, scan for or commandeer public machines, install agents on third-party devices, or expose network services without explicit authorization.

### Network topology

- Controller/scheduler: coordinates the fabric and stores policy.
- Virtual compute nodes: logical partitions mapped onto approved hosts.
- Worker agents: execute only declared task types within resource limits.
- Relay/transport nodes: optional authenticated routing where direct peer connections are unavailable; relays do not gain task or data privileges.
- Replication/verification nodes: independently check selected outputs.
- Registry/health service: tracks leases, heartbeats, capabilities, capacity, and revocation.

### Dynamic virtual expansion loop

1. Measure workload shape and current queue pressure.
2. Estimate required resources and identify eligible enrolled hosts.
3. Create virtual task slots and isolated workspaces within configured quotas.
4. Assign each virtual node to an available host and reserve CPU, memory, disk, and network budgets.
5. Dispatch typed tasks; monitor progress, energy, thermal state, and network overhead.
6. Verify results and retry or replicate failed/untrusted work.
7. Scale down idle virtual nodes and release reservations.
8. Record benchmark evidence and update scheduling policy only after regression tests.

### Meaning of “32 × 32 × network”

The 32 × 32 matrix supplies 1,024 logical work slots. The network can map those slots onto a changing number of virtual nodes and real worker hosts. More hosts can increase throughput for parallelizable workloads; more virtual slots alone cannot. A single physical host may run several isolated virtual workers, but their combined resource use remains bounded by that host's actual capacity.

### Required user controls

The product UI must show separately: logical slots, virtual nodes, connected physical hosts, active workers, queued tasks, measured CPU/GPU/memory, network throughput, energy/thermal limits, and benchmarked speedup. It must clearly distinguish available, reserved, and currently executing capacity. Users can pause the fabric, remove a host, revoke its identity, set resource caps, and choose which data classes may leave the controller.

### Product performance claim

Marketing may describe the intended outcome as a scalable distributed compute fabric controlled from a phone. It must not promise “two or three notebooks of power” until reproducible benchmarks demonstrate that result for named workloads against identified reference devices. Report speedup, latency, cost, energy, and reliability separately.

## Implemented foundation (development branch)

The following foundation has now been added on `evolution/virtual-assistants-16`:

- `worldcore/ai/core_one.py`: 32 × 32 logical slot addressing, adaptive local device profile, virtual-node registry, capability allowlists, bounded shared local worker pool, task receipts, cancellation, and node removal.
- `worldcore/ai/compute_protocol.py`: versioned JSON envelopes, HMAC-SHA256 authentication, node identity binding, message-size limits, and timestamp validation.
- `worldcore/ai/network_worker.py`: opt-in remote worker agent and client using caller-provided mutual-TLS contexts; remote agents execute only explicitly registered handlers.
- Tests added for topology, device profiles, bounded scheduling, node lifecycle, remote scheduler dispatch, protocol authentication, and worker-agent TLS policy.

This is a working software foundation, not yet a complete distributed compute product. The central `AICoreOne` scheduler now accepts an explicitly paired `RemoteWorkerClient` and dispatches its typed tasks through the shared bounded controller pool. Certificate provisioning, user-facing node pairing/discovery, durable registry, live end-to-end TLS integration tests, resource telemetry, and real-device benchmarks remain. A configured remote client is not proof that the remote host is currently reachable. Do not describe remote network execution as integrated until those pieces are implemented and tested.


## Adaptive accelerator and local test procedure

`worldcore/ai/compute_accelerator.py` adds adaptive batching for small independent
tasks. It measures observed items/second per workload class and adjusts future
batch sizes toward a configurable target batch duration. It keeps CPU-bound
Python batches conservative because threads do not guarantee CPU parallelism
under the Python GIL. This reduces scheduling overhead where batching is
appropriate; it does not promise a fixed speedup.

Run the focused tests and lint locally from the repository root:

```sh
sh scripts/test_ai_core_one.sh
```

Run the complete repository test suite as a separate, longer step:

```sh
WORLDCORE_FULL_TESTS=1 sh scripts/test_ai_core_one.sh
```

The script does not invoke GitHub Actions, create cloud resources, or install
packages. The developer environment must already have the project's dev
dependencies installed. A missing Ruff executable is reported as a skipped
lint step rather than a test failure.

### Current verification status

The source and test files are committed on the development branch and have
been re-fetched from GitHub after each write. No remote command-execution
facility is available through the connected GitHub interface, and GitHub
Actions are intentionally not used. Therefore the Python tests and Ruff have
not yet been executed in a real project checkout. Do not treat source review
or the presence of test files as a passing test run.


## Installable worker and first network benchmark

The package now exposes `worldcore-compute-worker` through the project entry
points. It provides only bounded built-in benchmark capabilities:
`sha256`, `batch_sha256`, and `sum_numbers`. It does not execute uploaded
Python, shell commands, or arbitrary plugin code.

After installing the project on an explicitly authorized worker machine:

```sh
export WORLDCORE_WORKER_SECRET="use-the-same-random-secret-on-controller-and-worker"
worldcore-compute-worker \
  --node-id worker-01 \
  --cert worker-cert.pem \
  --key worker-key.pem \
  --ca trusted-ca.pem \
  --capability batch_sha256
```

The listener defaults to `127.0.0.1:9443`. To allow a controller on another
machine, the owner must explicitly choose a reachable interface (for example
`--host 0.0.0.0`), configure the firewall, and use certificates whose
subject alternative name matches the controller's `server_hostname`. Do not
expose the worker to the public internet. The same strong random secret must
be provisioned securely to both sides; do not commit it to GitHub.

The controller-side Python API is composed from
`build_client_ssl_context(ca_file, cert_file, key_file)`,
`RemoteWorkerClient(node_id=..., node_secret=..., ssl_context=...,
server_hostname=...)`, `AICoreOne.register_remote_worker(...)`, and
`AdaptiveComputeAccelerator.execute_batch(...)`. The worker node ID must match
the remote client's node ID. The first benchmark should use non-sensitive
synthetic data and compare local versus remote elapsed time; include transfer
and TLS overhead in the measurement.

The current worker CLI is a transport/benchmark foundation, not a general
remote AI model runtime. Model inference adapters, automatic device discovery,
certificate issuance/rotation, and live multi-machine acceptance tests remain
separate milestones.


## Current build increment — 22 December 2026

The current branch now also includes:

- Per-virtual-node worker admission limits in addition to the global shared
  executor ceiling. Cancelling queued work releases all queue and worker slots
  without invoking completion callbacks while the scheduler lock is held.
- `AdaptiveComputeAccelerator`: measured batch-throughput feedback, workload
  profiles, bounded in-flight batches, ordered result aggregation, and
  backpressure-aware submission.
- `worldcore-compute-worker`: installable opt-in worker CLI with mutual TLS,
  environment-provisioned shared secret, loopback-only default binding, and
  bounded built-in benchmark capabilities.
- A controller-side TLS context helper and strict protocol clock/version
  validation.
- A local focused test/lint runner and an AI CORE ONE stage in the existing
  Ubuntu full-suite runner.

Six focused test modules plus the resource governor suite now contain 41
test functions, including parameterized cases (60 test cases in total). These are prepared regression
tests, not a reported pass. The local checkout must execute the test runner
before the implementation can be marked tested.


## Live resource governor and scheduler hardening

The current branch adds `worldcore/ai/resource_governor.py`:

- Samples CPU count, available physical/container memory, and normalized
  one-minute CPU load using standard-library interfaces.
- Excludes swap/Android extended RAM from physical-memory budgeting.
- Computes a conservative worker-admission budget from CPU, memory reserve,
  per-worker memory allowance, and current CPU pressure.
- Applies a live admission ceiling to `AICoreOne`; work already running is
  allowed to finish, while new work is rejected until the budget permits it.
- Exposes the current budget and reserved worker count in the controller
  snapshot.

The scheduler now attempts other eligible virtual nodes when the least-loaded
candidate has reached its per-node worker or queue limit. This prevents a
saturated small node from hiding available capacity on another enrolled host.
The global runtime admission limit remains authoritative across all local and
remote virtual nodes.

The governor is an initial conservative policy, not a thermal-management
implementation. Android thermal zones, battery state, GPU/NPU utilization,
per-process memory pressure, and network quality still require platform
adapters and device validation. The governor does not increase the device's
physical capabilities.
