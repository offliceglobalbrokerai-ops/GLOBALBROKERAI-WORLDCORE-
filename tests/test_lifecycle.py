import pytest

from worldcore.lifecycle import LifecycleError, ServiceLifecycle


def test_lifecycle_starts_dependencies_first_and_stops_reverse():
    calls = []
    lifecycle = ServiceLifecycle()
    lifecycle.register("database", start=lambda: calls.append("start-db"), stop=lambda: calls.append("stop-db"))
    lifecycle.register(
        "api",
        start=lambda: calls.append("start-api"),
        stop=lambda: calls.append("stop-api"),
        depends_on=("database",),
    )
    lifecycle.start()
    lifecycle.start()
    lifecycle.shutdown()
    lifecycle.shutdown()
    assert calls == ["start-db", "start-api", "stop-api", "stop-db"]


def test_start_failure_rolls_back_started_services_in_reverse():
    calls = []
    lifecycle = ServiceLifecycle()
    lifecycle.register("one", start=lambda: calls.append("start-one"), stop=lambda: calls.append("stop-one"))

    def fail():
        calls.append("start-two")
        raise RuntimeError("no details should escape")

    lifecycle.register("two", start=fail, stop=lambda: calls.append("stop-two"), depends_on=("one",))
    with pytest.raises(LifecycleError, match="rolled back"):
        lifecycle.start()
    assert calls == ["start-one", "start-two", "stop-one"]
    assert lifecycle.snapshot()["services"]["one"] == "stopped"
    assert lifecycle.snapshot()["services"]["two"] == "failed"


def test_lifecycle_rejects_missing_dependency_and_cycles():
    missing = ServiceLifecycle()
    missing.register("api", start=lambda: None, stop=lambda: None, depends_on=("database",))
    with pytest.raises(LifecycleError, match="unknown"):
        missing.start()

    cycle = ServiceLifecycle()
    cycle.register("a", start=lambda: None, stop=lambda: None, depends_on=("b",))
    cycle.register("b", start=lambda: None, stop=lambda: None, depends_on=("a",))
    with pytest.raises(LifecycleError, match="cycle"):
        cycle.start()


def test_registration_after_start_is_rejected():
    lifecycle = ServiceLifecycle()
    lifecycle.start()
    with pytest.raises(LifecycleError):
        lifecycle.register("late", start=lambda: None, stop=lambda: None)
