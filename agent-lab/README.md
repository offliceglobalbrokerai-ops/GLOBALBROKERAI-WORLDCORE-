# GLOBALBROKERAI Virtual Agent Lab

This branch defines a reproducible, isolated development container for the ten assigned World Core workers.

## What this creates

- A Debian-based Python 3.11 development container.
- GitHub CLI and Python test tooling.
- A consistent workspace for the existing repository and its agent-fleet runner.
- No GitHub Actions, no automatic merge, no force-push, and no automatic deployment.

## Important distinction

Committing this configuration creates the **environment definition**, not a running cloud machine. A Codespace/container must still be provisioned by an authorized GitHub account or started locally. This repository connection cannot provision a Codespace or execute shell commands.

## Start the environment

1. Open this branch in GitHub: `infra/virtual-agent-lab-20261222`.
2. Create a Codespace from this branch, or open the repository in a compatible Dev Container locally.
3. In the terminal, verify the environment:

   ```bash
   python --version
   git --version
   gh --version
   ```

4. Authenticate GitHub CLI interactively with `gh auth login`.
5. Install and authenticate a supported Codex CLI runtime in that environment. Do not copy API keys or tokens into repository files.
6. Verify the existing fleet runner:

   ```bash
   python -m pip install -e '.[dev]'
   worldcore-agent-fleet status
   ```

7. Prepare isolated worktrees before any agent is started:

   ```bash
   worldcore-agent-fleet prepare --max-parallel 1
   ```

8. Start workers only after reviewing the prepared worktrees and explicitly authorizing execution:

   ```bash
   worldcore-agent-fleet run --confirm-run --max-parallel 1
   ```

## Isolation and safety

- Each worker receives its own Git worktree and assigned branch.
- Workers must not merge or push; review and integration remain a separate coordinator step.
- Start with one worker at a time on constrained hardware.
- Do not treat a prepared worktree as an active agent.
- Record actual commits and test output in `docs/agent-coordination/STATUS.md`.
- Never mark tests as passed unless they were executed in the environment.
- Free Core remains local-first; no billing, remote licence check, cloud dependency, or paid model is introduced by this environment definition.

## Current state

- Environment definition: committed in this branch.
- Runtime instance: not provisioned.
- Agent processes: not started.
- Tests: not run by this environment definition.
