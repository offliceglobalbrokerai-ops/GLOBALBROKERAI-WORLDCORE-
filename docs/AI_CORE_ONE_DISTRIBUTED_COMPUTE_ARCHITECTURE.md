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
