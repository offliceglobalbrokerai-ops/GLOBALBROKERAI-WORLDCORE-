"""Application lifecycle wiring for the local AI CORE ONE scheduler."""

from worldcore.app import create_app


def test_app_owns_local_ai_core_one_and_resource_manager(tmp_path):
    application = create_app(database_path=tmp_path / "worldcore.db")
    core = application.state.ai_core_one
    resources = application.state.ai_resource_manager

    snapshot = core.snapshot()
    assert snapshot["topology"]["logical_slots"] == 1024
    assert snapshot["resource_accounting_enabled"] is True
    assert snapshot["resource_tenant_id"] == "local"
    assert snapshot["active_resource_reservations"] == 0
    assert snapshot["resource_enforcement"] == "accounting_only_not_os_enforced"
    assert resources.snapshot()["accounting_only"] is True
    assert resources.snapshot()["enforced_by_os"] is False
    assert snapshot["nodes"][0]["registered_capabilities"] == []

    shutdown = next(
        callback for callback in application.router.on_shutdown
        if callback.__name__ == "shutdown_ai_core_one"
    )
    shutdown()
    assert core.snapshot()["closed"] is True
