"""SQLite execution-state concurrency regression tests."""
from worldcore.kernel.store import KernelStore


def test_idempotent_execution_create_across_store_instances(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)

    assert first.create_execution(
        "exec-race", "tenant.a", "module.a", "a" * 64, "2026-01-01T00:00:00Z"
    )
    assert not second.create_execution(
        "exec-race", "tenant.a", "module.a", "a" * 64, "2026-01-01T00:00:01Z"
    )


def test_execution_compare_and_set_across_store_instances(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)
    first.create_execution(
        "exec-cas", "tenant.a", "module.a", "b" * 64, "2026-01-01T00:00:00Z"
    )

    outcomes = (
        first.transition_execution(
            "exec-cas", "queued", "running", "2026-01-01T00:00:01Z"
        ),
        second.transition_execution(
            "exec-cas", "queued", "running", "2026-01-01T00:00:02Z"
        ),
    )

    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 1
    assert first.get_execution("exec-cas")["status"] == "running"


def test_recovery_serializes_with_execution_transitions(tmp_path):
    database = tmp_path / "shared.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)
    first.create_execution(
        "exec-recovery", "tenant.a", "module.a", "c" * 64, "2026-01-01T00:00:00Z"
    )

    assert first.transition_execution(
        "exec-recovery", "queued", "running", "2026-01-01T00:00:01Z"
    )
    assert second.recover_interrupted_executions("2026-01-01T00:00:02Z") == 1
    assert first.get_execution("exec-recovery")["status"] == "interrupted"
