from __future__ import annotations

import sqlite3
import pytest

from worldcore.project_work import ProjectWorkStore


def test_project_and_tasks_are_tenant_scoped(tmp_path):
    store = ProjectWorkStore(tmp_path / "work.db")
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Launch")
    task = store.create_task(tenant_id="org-a", actor_id="u1", project_id=project["project_id"],
                             title="Prepare release", due_date="2027-01-15")
    assert task is not None
    assert store.list_tasks(tenant_id="org-a", project_id=project["project_id"])[0]["task_id"] == task["task_id"]
    assert store.list_tasks(tenant_id="org-b", project_id=project["project_id"]) == []
    assert store.create_task(tenant_id="org-b", actor_id="u2", project_id=project["project_id"],
                             title="Cross tenant") is None


def test_task_transition_uses_optimistic_version_and_audit(tmp_path):
    store = ProjectWorkStore(tmp_path / "work.db")
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Launch")
    task = store.create_task(tenant_id="org-a", actor_id="u1", project_id=project["project_id"],
                             title="Prepare release")
    updated = store.update_task(tenant_id="org-a", actor_id="u1", task_id=task["task_id"],
                                expected_version=1, status="in_progress", assignee_ref="user-2")
    assert updated["version"] == 2
    assert updated["status"] == "in_progress"
    with pytest.raises(ValueError, match="version conflict"):
        store.update_task(tenant_id="org-a", actor_id="u1", task_id=task["task_id"],
                          expected_version=1, status="completed")
    events = store.audit_history(tenant_id="org-a", entity_type="task", entity_id=task["task_id"])
    assert [event["action"] for event in events] == ["task_updated", "task_created"]


def test_invalid_dates_and_statuses_are_rejected(tmp_path):
    store = ProjectWorkStore(tmp_path / "work.db")
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        store.create_project(tenant_id="org-a", actor_id="u1", name="Bad", due_date="2027-2-1")
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Launch")
    with pytest.raises(ValueError, match="Invalid task status"):
        store.list_tasks(tenant_id="org-a", project_id=project["project_id"], status="done")


def test_work_event_history_is_append_only(tmp_path):
    path = tmp_path / "work.db"
    store = ProjectWorkStore(path)
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Launch")
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE work_events SET action='tampered' WHERE entity_id=?", (project["project_id"],))


def test_task_dependencies_gate_completion_and_prevent_cycles(tmp_path):
    store = ProjectWorkStore(tmp_path / "work.db")
    project = store.create_project(tenant_id="org-a", actor_id="u1", name="Launch")
    prerequisite = store.create_task(
        tenant_id="org-a", actor_id="u1", project_id=project["project_id"], title="Prepare"
    )
    dependent = store.create_task(
        tenant_id="org-a", actor_id="u1", project_id=project["project_id"], title="Release"
    )
    dependency = store.add_task_dependency(
        tenant_id="org-a", actor_id="u1", task_id=dependent["task_id"],
        depends_on_task_id=prerequisite["task_id"],
    )
    assert dependency["prerequisite_status"] == "open"
    with pytest.raises(ValueError, match="prerequisite tasks"):
        store.update_task(
            tenant_id="org-a", actor_id="u1", task_id=dependent["task_id"],
            expected_version=1, status="completed",
        )
    store.update_task(
        tenant_id="org-a", actor_id="u1", task_id=prerequisite["task_id"],
        expected_version=1, status="completed",
    )
    completed = store.update_task(
        tenant_id="org-a", actor_id="u1", task_id=dependent["task_id"],
        expected_version=1, status="completed",
    )
    assert completed["status"] == "completed"
    with pytest.raises(ValueError, match="cycle"):
        store.add_task_dependency(
            tenant_id="org-a", actor_id="u1", task_id=prerequisite["task_id"],
            depends_on_task_id=dependent["task_id"],
        )


def test_task_dependencies_are_same_project_and_tenant_scoped(tmp_path):
    store = ProjectWorkStore(tmp_path / "work.db")
    project_a = store.create_project(tenant_id="org-a", actor_id="u1", name="A")
    project_b = store.create_project(tenant_id="org-a", actor_id="u1", name="B")
    task_a = store.create_task(
        tenant_id="org-a", actor_id="u1", project_id=project_a["project_id"], title="A task"
    )
    task_b = store.create_task(
        tenant_id="org-a", actor_id="u1", project_id=project_b["project_id"], title="B task"
    )
    foreign = store.create_project(tenant_id="org-b", actor_id="u2", name="Foreign")
    foreign_task = store.create_task(
        tenant_id="org-b", actor_id="u2", project_id=foreign["project_id"], title="Foreign task"
    )
    with pytest.raises(ValueError, match="same project"):
        store.add_task_dependency(
            tenant_id="org-a", actor_id="u1", task_id=task_a["task_id"],
            depends_on_task_id=task_b["task_id"],
        )
    assert store.add_task_dependency(
        tenant_id="org-a", actor_id="u1", task_id=task_a["task_id"],
        depends_on_task_id=foreign_task["task_id"],
    ) is None
    assert store.list_task_dependencies(tenant_id="org-b", task_id=task_a["task_id"]) == []
