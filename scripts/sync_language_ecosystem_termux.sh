#!/data/data/com.termux/files/usr/bin/bash
# Additive checkout of the OMEGA + IDE language ecosystem integration.
set -euo pipefail

BRANCH="feature/language-ecosystem-omega-ide-20261226"
REPO_DIR="${WORLDCORE_REPO_DIR:-}"
if [[ -z "${REPO_DIR}" ]]; then
  for candidate in "${HOME}/GLOBALBROKERAI-WORLDCORE-" "${HOME}/GITHUB-ALL-REPOSITORIES/GLOBALBROKERAI-WORLDCORE-"; do
    if [[ -d "${candidate}/.git" ]]; then
      REPO_DIR="${candidate}"
      break
    fi
  done
fi
WORKTREE="${HOME}/WORLDCORE-LANGUAGE-OMEGA-IDE"

if [[ -z "${REPO_DIR}" || ! -d "${REPO_DIR}/.git" ]]; then
  printf 'Set WORLDCORE_REPO_DIR to the existing repository path.\n' >&2
  exit 2
fi

git -C "${REPO_DIR}" fetch origin "${BRANCH}"
if [[ -e "${WORKTREE}" ]]; then
  printf 'Target already exists; preserving it: %s\n' "${WORKTREE}" >&2
  printf 'Inspect it manually; this script will not overwrite or reset it.\n' >&2
  exit 3
fi

git -C "${REPO_DIR}" worktree add "${WORKTREE}" "${BRANCH}"
cd "${WORKTREE}"
printf '\nCheckout ready: %s\n' "${WORKTREE}"
printf '\nRun focused validation:\n'
printf 'python -m pytest -q tests/test_language_ecosystem.py tests/test_language_ecosystem_integration.py\n'
printf 'python -m ruff check worldcore/language_ecosystem.py worldcore/language_ecosystem_integration.py worldcore/app.py tests/test_language_ecosystem.py tests/test_language_ecosystem_integration.py\n'
printf 'python -m pytest -q tests/test_ai_orchestrator.py tests/test_omega.py\n'
