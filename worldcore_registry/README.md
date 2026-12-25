# WORLD CORE X: source registry

This is a safe, offline-first **inventory skeleton**, not a working superintelligence or autonomous repairer. The source of truth for the 11 submodule URLs and target branches is the parent's `.gitmodules` file. `inventory.py` reads that file and inspects only locally initialized checkouts; it does not fetch private code, execute project code, modify sources, commit, or merge.

From the parent checkout:

```sh
git submodule update --init --recursive  # optional; requires access to private repositories
python -m worldcore_registry.inventory . --output inventory.json
```

Do not commit `inventory.json` if it contains private filenames or paths. Without initialized submodules the report records `not_initialized`, not a fabricated inventory. The report includes tracked files and Python function/class names, limited to 10,000 tracked files per submodule and 500 KB per Python file. It does not enumerate remote branches, TypeScript symbols, dynamic imports or dependency graphs yet.

Next phases: dependency map, isolated test runners, bounded repair proposals, review-gated PRs, rollback logs. No paid APIs or GitHub Actions required. No auto-merge.
