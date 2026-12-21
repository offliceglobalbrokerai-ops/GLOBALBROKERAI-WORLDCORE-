# GLOBALBROKERAI — COMPETITIVE BENCHMARK REGISTER
Version: 1.0
Status: Register schema and initial baseline; no comparative tests claimed
Branch: `feature/asia-world-core-x`

## 1. Purpose
This register tracks evidence-based comparisons for each GLOBALBROKERAI component. It prevents unsupported claims of uniqueness, superiority, performance or market leadership.

## 2. Required record template
Create one record per component and benchmark campaign.

| Field | Required content |
|---|---|
| Benchmark ID | Stable unique ID, e.g. CB-CORE1-A1.8-001 |
| Component | Exact core/module/level identifier and version |
| Question | Specific capability or claim being evaluated |
| Alternatives | Named products/projects and exact versions |
| Sources | Attributable URLs, publication/update dates and access date |
| Scope parity | Included/excluded capabilities and known differences |
| Scenario | Reproducible workload, user journey or threat scenario |
| Environment | Hardware, OS, runtime, network and configuration |
| Dataset | Origin, version, license, size and preparation |
| Metrics | Definitions, units, measurement tools and thresholds |
| Method | Steps, repetitions, warm-up, sampling and statistical treatment |
| Results | Raw data, summaries, logs and artifact references |
| Limitations | Bias, uncertainty, missing data and confounders |
| Verdict | PASS / WARNING / FAIL / NOT VERIFIED / DEFERRED |
| Follow-up | Improvement tasks, owner and target milestone |

## 3. Evidence rules
- Vendor marketing statements are documented claims, not independently measured results.
- Third-party reviews are secondary evidence; record methodology and date.
- Public benchmark scores are comparable only when versions, hardware, workloads and methodology are sufficiently aligned.
- Security comparisons must define threat model, attacker capability, scope and test conditions.
- Cost comparisons must include usage assumptions, licensing, infrastructure, operations and regional differences.
- Do not infer overall product superiority from one metric or one benchmark.
- Preserve raw results and scripts where redistribution and privacy terms permit.

## 4. Initial component coverage
The register starts with the following planned benchmark entries. These are placeholders for future research, not completed comparisons.

| Benchmark ID | Component | Benchmark focus | Initial status |
|---|---|---|---|
| CB-CORE0-STUDIO-001 | CORE 0 Build & Test Studio | Gate correctness, reproducibility, speed, local resource use, bypass resistance | DEFERRED — implementation absent |
| CB-CORE0-WRITER-001 | CORE 0 Guarded GitHub Writer | Branch-race safety, hash identity, write verification, no force push | DEFERRED — implementation absent |
| CB-CORE1-A1.4-001 | A1.4 Model Selection | Selection quality, policy compliance, cost/latency trade-offs | DEFERRED — comparable test protocol required |
| CB-CORE1-A1.5-001 | A1.5 Model Routing | Routing quality, failover, residency, latency and cost | DEFERRED — comparable test protocol required |
| CB-CORE1-A1.6-001 | A1.6 Task Orchestration | Workflow reliability, recovery, parallel efficiency and traceability | DEFERRED — comparable test protocol required |
| CB-CORE1-A1.7-001 | A1.7 Prompt Management | Versioning, evaluation, reproducibility, policy enforcement | DEFERRED — comparable test protocol required |
| CB-CORE1-A1.8-001 | A1.8 Context Management | Retrieval relevance, isolation, lifecycle controls, latency and cost | DEFERRED — design not yet recorded in this register |

## 5. Benchmark lifecycle
1. Define the claim and falsifiable question.
2. Research current alternatives and record sources.
3. Approve scope parity and test methodology.
4. Implement the test harness and validate it on known cases.
5. Run repeated tests and retain raw evidence.
6. Analyze uncertainty and limitations.
7. Review findings independently where practical.
8. Update the component specification and development ladder.
9. Re-run after material version, configuration or workload changes.

## 6. Anti-gaming rules
No cherry-picking only favorable metrics, suppressing failed runs, changing workloads after seeing results without recording the change, comparing different hardware without disclosure, or presenting a synthetic score as real-world proof. Benchmark code and data must be versioned and licensed for the intended use.

## 7. Initial status
No competitive benchmark has been executed by this register. All listed entries are DEFERRED. The next step is to research the leading alternatives for the first active component and create a reproducible, fair test protocol before claiming advantage.
