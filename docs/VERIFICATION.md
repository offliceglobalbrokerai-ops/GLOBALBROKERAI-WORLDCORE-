# Local verification

Run the complete main-repository verification without GitHub Actions:

```bash
bash scripts/verify_local.sh
```

The script runs, independently and in order:

1. `python -m ruff check .`
2. `python -m pytest -q`
3. `npm --prefix frontend run build` (TypeScript checks and Vite production build)

It reports every check and returns a non-zero exit code if any check fails. It
does not install dependencies, access the network, modify source files, or run
GitHub Actions. Install the project and development dependencies locally before
running it. The script does not claim that external submodule test suites have
been run; each submodule requires its own documented verification.
