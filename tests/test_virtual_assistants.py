import threading

import pytest

from worldcore.ai.virtual_assistants import (
    ASSISTANT_ROLES,
    AssistantCapacityFull,
    AssistantRuntimeClosed,
    UnknownAssistant,
    VirtualAssistantRuntime,
)


def test_runtime_exposes_sixteen_logical_roles_but_two_workers_by_default():
    runtime = VirtualAssistantRuntime()
    snapshot = runtime.snapshot()
    assert len(ASSISTANT_ROLES) == 16
    assert snapshot["logical_assistants"] == 16
    assert snapshot["max_workers"] == 2
    assert snapshot["pending"] == 0
    runtime.shutdown()


def test_registered_handler_processes_task_and_returns_identity():
    runtime = VirtualAssistantRuntime(max_workers=1, max_pending=1)
    runtime.register_handler("baseline", lambda payload: {"score": payload["score"]})
    result = runtime.submit("baseline", {"score": 17}).result(timeout=2)
    assert result.assistant_id == "baseline"
    assert result.value == {"score": 17}
    runtime.shutdown()


def test_unknown_role_and_unregistered_handler_are_rejected():
    runtime = VirtualAssistantRuntime()
    with pytest.raises(UnknownAssistant):
        runtime.submit("not-a-role", {})
    with pytest.raises(UnknownAssistant):
        runtime.submit("baseline", {})
    runtime.shutdown()


def test_pending_capacity_is_bounded():
    runtime = VirtualAssistantRuntime(max_workers=1, max_pending=1)
    started = threading.Event()
    release = threading.Event()

    def blocked(_payload):
        started.set()
        release.wait(timeout=2)
        return "ok"

    runtime.register_handler("baseline", blocked)
    first = runtime.submit("baseline", {})
    assert started.wait(timeout=2)
    with pytest.raises(AssistantCapacityFull):
        runtime.submit("baseline", {})
    release.set()
    assert first.result(timeout=2).value == "ok"
    runtime.shutdown()


def test_shutdown_rejects_new_tasks():
    runtime = VirtualAssistantRuntime()
    runtime.shutdown()
    with pytest.raises(AssistantRuntimeClosed):
        runtime.submit("baseline", {})
