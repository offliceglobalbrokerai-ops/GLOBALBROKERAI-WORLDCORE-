from pathlib import Path
import subprocess

import pytest

import worldcore.ai.agent_fleet as fleet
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
    assert "Do not merge branches" in prompt
    assert "Do not merge branches, push" in prompt
    assert "agent-work/CORE_TASK.md" in prompt
    assert "docs/agent-coordination/MESSAGES.md" in prompt
    assert "gh issue comment" in prompt
    assert "Kernel hardening" in prompt


def test_parallel_limit_is_bounded(tmp_path: Path):
    with pytest.raises(ValueError, match="max_parallel"):
        run_fleet(tmp_path, tmp_path / "worktrees", [AgentTask(13, "agents/agent-01-coordination-20261222")], max_parallel=11)


def test_timeout_must_be_positive(tmp_path: Path):
    with pytest.raises(ValueError, match="timeout"):
        run_fleet(tmp_path, tmp_path / "worktrees", [AgentTask(13, "agents/agent-01-coordination-20261222")], timeout=0)



def test_prepare_rejects_stale_remote_branch_before_creating_worktrees(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, *, cwd, timeout=None):
        calls.append(command)
        if command[:3] == ["git", "merge-base", "--is-ancestor"]:
            raise subprocess.CalledProcessError(1, command)
        if command[:3] == ["git", "show-ref", "--verify", "--quiet"]:
            raise subprocess.CalledProcessError(1, command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(fleet, "_run", fake_run)
    task = AgentTask(13, "agents/agent-01-coordination-20261222")
    with pytest.raises(RuntimeError, match="stale or diverged"):
        fleet.prepare(tmp_path, Path(".worktrees"), [task])
    assert not any(command[:3] == ["git", "worktree", "add"] for command in calls)
    assert not (tmp_path / ".worktrees").exists()


def test_prepare_uses_explicit_remote_ref_after_successful_preflight(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, *, cwd, timeout=None):
        calls.append(command)
        if command[:3] == ["git", "show-ref", "--verify", "--quiet"]:
            raise subprocess.CalledProcessError(1, command)
        stdout = "worktree /repo\\nHEAD abc123\\n" if command[:3] == ["git", "worktree", "list"] else ""
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(fleet, "_run", fake_run)
    task = AgentTask(13, "agents/agent-01-coordination-20261222")
    result = fleet.prepare(tmp_path, Path(".worktrees"), [task])
    assert result == [tmp_path / ".worktrees" / "issue-13"]
    add_call = next(command for command in calls if command[:3] == ["git", "worktree", "add"])
    assert add_call[3] == "--track"
    assert add_call[4] == "-b"
    assert add_call[5] == "agents/agent-01-coordination-20261222"
    assert add_call[-1] == "refs/remotes/origin/agents/agent-01-coordination-20261222"
