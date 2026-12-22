#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR"
PYTHON=${PYTHON:-python3}

echo "== AI CORE ONE syntax compilation =="
"$PYTHON" -m compileall -q \
  worldcore/ai/core_one.py worldcore/ai/compute_protocol.py \
  worldcore/ai/network_worker.py worldcore/ai/remote_worker_registry.py \
  worldcore/ai/compute_accelerator.py \
  worldcore/ai/compute_worker_cli.py worldcore/ai/resource_governor.py \
  worldcore/ai/evolution_ledger.py worldcore/ai/benchmark_harness.py \
  worldcore/ai/evolution_runner.py worldcore/ai/evolution_coordinator.py \
  worldcore/ai/evolution_task_journal.py \
  worldcore/ai/evolution_intelligence_analyzer.py \
  worldcore/ai/evolution_knowledge_engine.py \
  worldcore/ai/evolution_experiment_generator.py

echo "== AI CORE ONE focused tests =="
"$PYTHON" -m pytest -q \
  tests/test_ai_core_one.py tests/test_compute_protocol.py \
  tests/test_network_worker.py tests/test_remote_worker_registry.py \
  tests/test_compute_accelerator.py \
  tests/test_compute_worker_cli.py tests/test_resource_governor.py \
  tests/test_evolution_ledger.py tests/test_benchmark_harness.py \
  tests/test_evolution_runner.py tests/test_evolution_coordinator.py \
  tests/test_evolution_task_journal.py \
  tests/test_evolution_intelligence_analyzer.py \
  tests/test_evolution_knowledge_engine.py tests/test_evolution_experiment_generator.py

if command -v ruff >/dev/null 2>&1; then
  echo "== AI CORE ONE lint =="
  ruff check worldcore/ai tests/test_ai_core_one.py tests/test_compute_protocol.py \
    tests/test_network_worker.py tests/test_remote_worker_registry.py \
    tests/test_compute_accelerator.py \
    tests/test_compute_worker_cli.py tests/test_resource_governor.py \
    tests/test_evolution_ledger.py tests/test_benchmark_harness.py \
    tests/test_evolution_runner.py tests/test_evolution_coordinator.py \
    tests/test_evolution_task_journal.py tests/test_evolution_intelligence_analyzer.py \
    tests/test_evolution_knowledge_engine.py tests/test_evolution_experiment_generator.py
else
  echo "RUFF_NOT_INSTALLED: lint step skipped"
fi

if [ "${WORLDCORE_FULL_TESTS:-0}" = "1" ]; then
  echo "== Full WorldCore test suite =="
  "$PYTHON" -m pytest -q
fi
