# Local verification

This repository does not require GitHub Actions. Run the full local check from the repository root:

```bash
bash scripts/verify_local.sh
```

The script checks Python 3.11+, installs the project and development dependencies with pip, compiles all source and test modules, runs Ruff, then runs the full pytest suite.

If dependencies are already installed in the active environment:

```bash
SKIP_INSTALL=1 bash scripts/verify_local.sh
```

On Termux or Ubuntu proot, run it from the same environment in which the project dependencies are installed. A successful compile step is not a substitute for Ruff and pytest passing. Preserve the complete output when any stage fails; do not treat a collection error as a test pass.
