# Local coding-agent fleet (no GitHub Actions)

The repository includes an opt-in local runner for the ten managed engineering issues.
It uses separate Git worktrees and a locally installed Codex CLI; it does not dispatch
GitHub Actions, create hosted runners, or merge/push changes.

## Requirements

- Git with the repository checked out.
- GitHub CLI (`gh`) authenticated for this repository.
- Codex CLI (`codex`) installed and authenticated locally, or configured local Ollama for OSS mode.
- The managed `agents/agent-*` branches already created from
  `integration/worldcore-unification-20261222`.

Codex execution is sandboxed to `workspace-write`, approval prompts are disabled for
non-interactive operation, and network access is not requested. Review the Codex CLI's
local sandbox behavior for the operating system before running. Start with one worker
on a trusted development device.

## Commands

Install the package in editable mode, then prepare independent worktrees:

```bash
pip install -e .
worldcore-agent-fleet prepare
worldcore-agent-fleet status
```

Run only after explicitly authorizing local agent execution:

```bash
worldcore-agent-fleet run --confirm-run --max-parallel 1 --issues 14
```

Use a local Ollama model instead of a hosted Codex model when your Codex CLI and Ollama setup support OSS mode:\n\n```bash\nworldcore-agent-fleet run --confirm-run --local-ollama --max-parallel 1 --issues 14\n```\n\nRun all ten with a conservative concurrency limit:

```bash
worldcore-agent-fleet run --confirm-run --max-parallel 2
```

Worktrees are created under `.worldcore-agent-worktrees/issue-N`. The runner refuses
to overwrite an existing worktree. Remove a worktree only after reviewing and preserving
its changes, using `git worktree remove` manually.

Each agent is instructed to inspect code and tests, make a focused implementation,
run relevant tests, and commit only on its own branch. It is instructed not to edit
workflow files, change licensing/Free Core policy, merge, or push. These are prompt-level
constraints, not a substitute for reviewing the resulting diff. A successful process
exit is not proof of correctness: inspect every commit and run the complete local
validation suite before integration.

The runner requires no cloud orchestration service and has no automatic startup.
