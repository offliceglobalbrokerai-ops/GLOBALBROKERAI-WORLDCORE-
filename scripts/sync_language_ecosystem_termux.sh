#!/data/data/com.termux/files/usr/bin/bash
# Safe, additive checkout of the programming-language catalogue branch.
set -euo pipefail

REPO_DIR="${HOME}/GITHUB-ALL-REPOSITORIES/GLOBALBROKERAI-WORLDCORE-"
BRANCH="feature/programming-language-ecosystem-20261226"
WORKTREE="${HOME}/GITHUB-ALL-REPOSITORIES/WORLDCORE-LANGUAGE-ECOSYSTEM"

if [[ ! -d "${REPO_DIR}/.git" ]]; then
  printf 'Repository not found: %s\n' "${REPO_DIR}" >&2
  exit 2
fi

git -C "${REPO_DIR}" fetch origin "${BRANCH}"
if [[ -e "${WORKTREE}" ]]; then
  printf 'Target already exists; preserving it: %s\n' "${WORKTREE}" >&2
  printf 'Inspect it manually; this script will not overwrite or reset it.\n' >&2
  exit 3
fi

git -C "${REPO_DIR}" worktree add "${WORKTREE}" "${BRANCH}"
printf '\nCheckout ready: %s\n' "${WORKTREE}"
printf 'Next: cd "%s" && python -m pytest -q tests/test_language_ecosystem.py\n' "${WORKTREE}"
printf 'Then: python scripts/language_ecosystem.py --check\n'
