from worldcore.notifications import NotificationStore


def test_notification_is_persisted_and_returned_in_user_inbox(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    created = store.create(
        tenant_id="org-1",
        user_id="user-1",
        event_type="task.completed",
        title="Task completed",
        body="The report is ready.",
        payload={"task_id": "task-7"},
    )
    assert created is not None
    assert created["payload"] == {"task_id": "task-7"}
    assert created["is_read"] is False
    assert store.list_for_user(tenant_id="org-1", user_id="user-1") == [created]


def test_notifications_are_isolated_by_tenant_and_user(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    item = store.create(
        tenant_id="org-1", user_id="user-1",
        event_type="security.notice", title="Security notice",
    )
    assert item is not None
    assert store.list_for_user(tenant_id="org-2", user_id="user-1") == []
    assert store.list_for_user(tenant_id="org-1", user_id="user-2") == []
    assert store.mark_read(
        item["notification_id"], tenant_id="org-2", user_id="user-1"
    ) is None
    assert not store.delete(
        item["notification_id"], tenant_id="org-2", user_id="user-1"
    )


def test_idempotency_key_prevents_duplicate_notifications(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    args = dict(
        tenant_id="org-1", user_id="user-1", event_type="invoice.ready",
        title="Invoice ready", payload={"invoice_id": "inv-1"},
        idempotency_key="invoice-ready-inv-1",
    )
    first = store.create(**args)
    second = store.create(**args)
    assert first["notification_id"] == second["notification_id"]
    assert len(store.list_for_user(tenant_id="org-1", user_id="user-1")) == 1


def test_reusing_idempotency_key_with_different_content_is_rejected(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    store.create(
        tenant_id="org-1", user_id="user-1", event_type="task.ready",
        title="Ready", idempotency_key="same-key",
    )
    try:
        store.create(
            tenant_id="org-1", user_id="user-1", event_type="task.failed",
            title="Failed", idempotency_key="same-key",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Idempotency key reuse with different content must fail")


def test_read_state_and_bulk_read_are_scoped(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    first = store.create(
        tenant_id="org-1", user_id="user-1", event_type="a", title="A"
    )
    second = store.create(
        tenant_id="org-1", user_id="user-1", event_type="b", title="B"
    )
    store.create(tenant_id="org-1", user_id="user-2", event_type="c", title="C")
    assert store.mark_read(
        first["notification_id"], tenant_id="org-1", user_id="user-1"
    )["is_read"] is True
    assert len(store.list_for_user(
        tenant_id="org-1", user_id="user-1", unread_only=True
    )) == 1
    assert store.mark_all_read(tenant_id="org-1", user_id="user-1") == 1
    assert store.list_for_user(
        tenant_id="org-1", user_id="user-1", unread_only=True
    ) == []
    assert store.list_for_user(
        tenant_id="org-1", user_id="user-2", unread_only=True
    )[0]["is_read"] is False


def test_preferences_can_disable_and_reenable_in_app_notifications(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    assert store.get_preferences(
        tenant_id="org-1", user_id="user-1"
    )["in_app_enabled"] is True
    store.set_preferences(
        tenant_id="org-1", user_id="user-1", in_app_enabled=False
    )
    assert store.create(
        tenant_id="org-1", user_id="user-1",
        event_type="message.new", title="New message",
    ) is None
    store.set_preferences(
        tenant_id="org-1", user_id="user-1", in_app_enabled=True
    )
    assert store.create(
        tenant_id="org-1", user_id="user-1",
        event_type="message.new", title="New message",
    ) is not None


def test_invalid_payload_and_limits_are_rejected(tmp_path):
    store = NotificationStore(tmp_path / "notifications.db")
    for payload in ([], {"bad": float("nan")}, {"large": "x" * 17000}):
        try:
            store.create(
                tenant_id="org-1", user_id="user-1",
                event_type="test", title="Test", payload=payload,
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid notification payload must be rejected")
    try:
        store.list_for_user(tenant_id="org-1", user_id="user-1", limit=101)
    except ValueError:
        pass
    else:
        raise AssertionError("Out-of-range page size must be rejected")


def test_in_memory_database_is_shared_between_store_connections():
    store = NotificationStore(":memory:")
    created = store.create(
        tenant_id="org-1", user_id="user-1",
        event_type="system.ready", title="System ready",
    )
    assert created is not None
    assert store.list_for_user(tenant_id="org-1", user_id="user-1")[0]["notification_id"] == created["notification_id"]
