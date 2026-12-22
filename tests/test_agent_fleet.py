from pathlib import Path

import pytest

from worldcore.ai.agent_fleet import AgentTask, _agent_prompt, _tasks, run_fleet


def test_default_task_map_contains_ten_isolated_workers():
    tasks = _tasks()
    assert len(tasks) == 10
    assert len({task.branch for task in tasks}) == 10
    assert all(task.branch.startswith("agents/") for task in tasks)


def test_unknown_issue_is_rejected():
    with pytest.raises(ValueError, match="Unknown managed issue"):
        _tasks([999])


def test_prompt_forbids_workflows_merges_and_pushes():
    prompt = _agent_prompt(
        AgentTask(14, "agents/agent-02-kernel-security-20261222"),
        {"title": "Kernel hardening", "body": "Implement isolation", "url": "https://example.invalid/14"},
        "integration/worldcore-unification-20261222",
    )
    assert "Do not edit GitHub Actions" in prompt
    assert "Do not merge branches or push" in prompt
    assert "Kernel hardening" in prompt


def test_parallel_limit_is_bounded(tmp_path: Path):
    with pytest.raises(ValueError, match="max_parallel"):
        run_fleet(tmp_path, tmp_path / "worktrees", [AgentTask(13, "agents/agent-01-coordination-20261222")], max_parallel=11)


def test_timeout_must_be_positive(tmp_path: Path):
    with pytest.raises(ValueError, match="timeout"):
        run_fleet(tmp_path, tmp_path / "worktrees", [AgentTask(13, "agents/agent-01-coordination-20261222")], timeout=0)
