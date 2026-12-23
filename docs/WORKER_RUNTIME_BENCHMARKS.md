# Worker Runtime Benchmarks

## Benchmark status

No benchmark has been executed for this branch. Throughput, p95/p99 latency, memory consumption, CPU use and maximum safe concurrency are therefore **unknown**. Do not publish performance or scale claims.

## Required benchmark matrix

| Scenario | Measure |
|---|---|
| Single worker, short async handler | Throughput and queue latency |
| 2/4/8/16 worker slots | Throughput, p95/p99 latency, memory |
| Multiple tenants with uneven queues | Per-tenant wait time and fairness |
| Retry storm | Queue growth and backoff correctness |
| Worker termination during execution | Recovery time and duplicate side effects |
| Cancellation under load | Cancellation latency and late-write rejection |
| Large task result near 1 MiB | Serialization time and memory |
| SQLite contention | Claim latency and lock wait |

## Acceptance gates

Run on declared supported hardware and Python versions. Record command, commit SHA, environment, sample count and raw results. Establish thresholds only after baseline measurements. Do not use production customer data or destructive load tests.
