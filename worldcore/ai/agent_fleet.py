"""Local, opt-in runner for isolated coding-agent worktrees.

This runner never uses GitHub Actions. It delegates to a locally installed Codex CLI
inside separate Git worktrees and keeps concurrency bounded.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REPOSITORY = "offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-"
DEFAULT_BASE = "integration/worldcore-unification-20261222"
DEFAULT_WORKTREE_ROOT = ".worldcore-agent-worktrees"
TASKS: tuple[tuple[int, str], ...] = (
    (13, "agents/agent-01-coordination-20261222"),
    (14, "agents/agent-02-kernel-security-20261222"),
    (15, "agents/agent-03-free-core-database-20261222"),
    (16, "agents/agent-04-ai-orchestrator-20261222"),
    (17, "agents/agent-05-ai-personal-20261222"),
    (18, "agents/agent-06-plugin-hub-20261222"),
    (19, "agents/agent-07-pico-analytics-20261222"),
    (20, "agents/agent-08-jurisdictions-20261222"),
    (21, "agents/agent-09-business-os-20261222"),
    (22, "agents/agent-10-global-readiness-20261222"),
)


@dataclass(frozen=True)
class AgentTask:
    issue: int
    branch: str


def _run(command: Sequence[str], *, cwd: Path, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=cwd, text=True, check=True,
        capture_output=True, timeout=timeout,
    )


def _tasks(issues: Sequence[int] | None = None) -> tuple[AgentTask, ...]:
    selected = set(issues) if issues else None
    tasks = tuple(
        AgentTask(issue, branch)
        for issue, branch in TASKS
        if selected is None or issue in selected
    )
    if selected is not None and {task.issue for task in tasks} != selected:
        unknown = sorted(selected - {task.issue for task in tasks})
        raise ValueError(f"Unknown managed issue(s): {unknown}")
    return tasks


def prepare(
    root: Path,
    worktree_root: Path,
    tasks: Sequence[AgentTask],
    *,
    base: str = DEFAULT_BASE,
) -> list[Path]:
    """Preflight every remote ref before attaching isolated worktrees; never overwrite."""
    root = root.resolve()
    target_root = (
        (root / worktree_root).resolve()
        if not worktree_root.is_absolute()
        else worktree_root.resolve()
    )
    if target_root == root or root not in target_root.parents:
        raise ValueError("Worktree directory must be inside the repository and not its root")
    if len({task.issue for task in tasks}) != len(tasks):
        raise ValueError("Duplicate issue in agent task list")
    if len({task.branch for task in tasks}) != len(tasks):
        raise ValueError("Duplicate branch in agent task list")

    for task in tasks:
        if not task.branch.startswith("agents/") or ".." in Path(task.branch).parts:
            raise ValueError(f"Refusing unmanaged branch: {task.branch}")
        destination = target_root / f"issue-{task.issue}"
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Worktree path already exists; inspect it first: {destination}")

    # Refresh remote-tracking refs once, then validate the entire fleet before creating
    # any worktree. A stale/diverged branch must never be silently checked out.
    _run(["git", "fetch", "origin"], cwd=root, timeout=120)
    _run(["git", "check-ref-format", "--branch", base], cwd=root)
    base_ref = f"refs/remotes/origin/{base}"
    _run(["git", "rev-parse", "--verify", base_ref], cwd=root)
    registered = _run(["git", "worktree", "list", "--porcelain"], cwd=root).stdout
    for task in tasks:
        remote_ref = f"refs/remotes/origin/{task.branch}"
        _run(["git", "rev-parse", "--verify", remote_ref], cwd=root)
        destination = target_root / f"issue-{task.issue}"
        if str(destination) in registered:
            raise FileExistsError(f"Path is already registered as a worktree: {destination}")
        try:
            _run(["git", "merge-base", "--is-ancestor", base_ref, remote_ref], cwd=root)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"Agent branch {task.branch} is stale or diverged from {base}; "
                "synchronize it explicitly before prepare"
            ) from exc
        branch_marker = f"branch refs/heads/{task.branch}"
        if branch_marker in registered:
            raise RuntimeError(f"Agent branch is already checked out in another worktree: {task.branch}")
        local_ref = f"refs/heads/{task.branch}"
        try:
            _run(["git", "show-ref", "--verify", "--quiet", local_ref], cwd=root)
        except subprocess.CalledProcessError:
            pass
        else:
            raise RuntimeError(
                f"Local agent branch already exists; inspect it before prepare: {task.branch}"
            )

    target_root.mkdir(parents=True, exist_ok=True)
    prepared: list[Path] = []
    for task in tasks:
        destination = target_root / f"issue-{task.issue}"
        remote_ref = f"refs/remotes/origin/{task.branch}"
        _run(
            ["git", "worktree", "add", "--track", "-b", task.branch, str(destination), remote_ref],
            cwd=root,
        )
        prepared.append(destination)
    return prepared


def _read_issue(issue: int, root: Path) -> dict[str, object]:
    result = _run(
        [
            "gh", "issue", "view", str(issue), "--repo", REPOSITORY,
            "--json", "title,body,state,url",
        ],
        cwd=root,
        timeout=30,
    )
    data = json.loads(result.stdout)
    if data.get("state") != "OPEN":
        raise RuntimeError(f"Issue #{issue} is not open")
    return data


def _agent_prompt(task: AgentTask, issue_data: dict[str, object], base: str) -> str:
    return (
        f"You are the isolated implementation worker for GitHub issue #{task.issue}.\n"
        f"Repository: {REPOSITORY}\nBase branch: {base}\nWorking branch: {task.branch}\n"
        "Before changing code, read AGENTS.md, agent-work/CORE_TASK.md, "
        "docs/agent-coordination/STATUS.md, MESSAGES.md and DECISIONS.md in this worktree. "
        "The CORE_TASK.md file defines your specialist role, scope, acceptance criteria and handoff. "
        "If a required instruction or task file is missing, stop and report the exact path. "
        "Implement only your assigned issue in this worktree. Read the relevant source and tests first. "
        "Make the smallest coherent production-code change, add or update focused tests, "
        "and run the relevant local tests. Do not edit GitHub Actions or workflow files. "
        "Do not change licensing, secrets, billing policy, or the Free Core contract. "
        "Do not merge branches, push, or modify another agent's owned files. "
        "Do not claim tests passed unless you ran them. "
        "Use docs/agent-coordination/MESSAGES.md for a dated handoff record. "
        "For live coordination, use authenticated gh issue comment on your own issue and "
        "the recipient's issue (and #13 for the coordinator); include exact paths, commit SHA "
        "when available, the question/blocker and requested action. If GitHub comments cannot "
        "be posted, state that communication is pending and preserve the message in the file. "
        "Update STATUS.md in your branch with actual state and evidence. "
        "Commit completed changes on this working branch with a descriptive message. "
        "If blocked, do not fabricate progress; leave unverified work uncommitted and report "
        "the exact blocker and next action.\n\n"
        f"Issue title: {issue_data.get('title', '')}\n"
        f"Issue URL: {issue_data.get('url', '')}\n"
        f"Issue requirements:\n{issue_data.get('body', '')}"
    )


def run_task(
    task: AgentTask,
    root: Path,
    worktree_root: Path,
    base: str,
    timeout: int,
    local_ollama: bool = False,
) -> tuple[int, str]:
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI is not installed or is not on PATH")
    if not shutil.which("gh"):
        raise RuntimeError("GitHub CLI 'gh' is not installed or is not on PATH")
    issue_data = _read_issue(task.issue, root)
    workspace = worktree_root / f"issue-{task.issue}"
    if not workspace.is_dir():
        raise FileNotFoundError(f"Missing worktree for issue #{task.issue}: {workspace}")
    command = [codex, "exec", "--sandbox", "workspace-write", "--json"]
    if local_ollama:
        command.extend(["--oss", "--local-provider", "ollama"])
    command.append(_agent_prompt(task, issue_data, base))
    result = subprocess.run(
        command, cwd=workspace, text=True, check=False, timeout=timeout,
    )
    if result.returncode:
        return task.issue, f"agent exited with code {result.returncode}"
    return task.issue, "completed; inspect commit and tests before integration"


def run_fleet(
    root: Path,
    worktree_root: Path,
    tasks: Sequence[AgentTask],
    *,
    base: str = DEFAULT_BASE,
    max_parallel: int = 2,
    timeout: int = 3600,
    local_ollama: bool = False,
) -> list[tuple[int, str]]:
    if not 1 <= max_parallel <= 10:
        raise ValueError("max_parallel must be between 1 and 10")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    root = root.resolve()
    worktree_root = (
        worktree_root.resolve()
        if worktree_root.is_absolute()
        else (root / worktree_root).resolve()
    )
    results: list[tuple[int, str]] = []
    with ThreadPoolExecutor(max_workers=max_parallel) as pool:
        futures = {
            pool.submit(
                run_task, task, root, worktree_root, base, timeout, local_ollama
            ): task
            for task in tasks
        }
        for future in as_completed(futures):
            task = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                results.append((task.issue, f"blocked: {type(exc).__name__}: {exc}"))
    return sorted(results)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="worldcore-agent-fleet")
    parser.add_argument("command", choices=("prepare", "run", "status"))
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--worktree-root", type=Path, default=Path(DEFAULT_WORKTREE_ROOT))
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--issues", type=int, nargs="*")
    parser.add_argument("--max-parallel", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument(
        "--confirm-run", action="store_true",
        help="explicitly authorize local agent execution",
    )
    parser.add_argument(
        "--local-ollama", action="store_true",
        help="use the configured local Ollama model through Codex OSS mode",
    )
    args = parser.parse_args(argv)
    try:
        tasks = _tasks(args.issues)
        if args.command == "prepare":
            paths = prepare(args.repo, args.worktree_root, tasks, base=args.base)
            for path in paths:
                print(f"prepared: {path}")
            return 0
        if args.command == "status":
            result = _run(
                ["git", "worktree", "list", "--porcelain"],
                cwd=args.repo.resolve(),
            )
            print(result.stdout, end="")
            return 0
        if not args.confirm_run:
            parser.error(
                "run requires --confirm-run; this starts local coding agents "
                "and consumes configured resources"
            )
        results = run_fleet(
            args.repo,
            args.worktree_root,
            tasks,
            base=args.base,
            max_parallel=args.max_parallel,
            timeout=args.timeout,
            local_ollama=args.local_ollama,
        )
        for issue, status in results:
            print(f"#{issue}: {status}")
        return 0 if all(status.startswith("completed") for _, status in results) else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"agent-fleet: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
