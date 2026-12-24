# Building a local WORLD CORE X release bundle

This is a local build procedure. It does not use GitHub Actions and does not
publish a release or deploy the service.

## Requirements

- Python 3.11 or newer
- Node.js and npm
- A working package-index connection for Python and npm dependencies
- A supported local Linux development environment for the full backend test run

## Build

From the repository root:

```bash
bash scripts/build_release_bundle.sh
```

The default build runs `scripts/verify_local.sh` first. That installs the
project's development dependencies, compiles Python source and tests, runs
Ruff, and executes the full pytest suite. The script stops on the first failed
gate and does not create a release archive.

After backend verification it builds a Python wheel and the React/Vite
production frontend, then creates a timestamped `.tar.gz` under
`dist/releases/`. The archive contains the wheel, frontend static assets,
project metadata, selected operational documentation, build information and
SHA-256 checksums.

To explicitly create a diagnostic bundle without running tests:

```bash
RUN_TESTS=0 bash scripts/build_release_bundle.sh
```

A bundle created with `RUN_TESTS=0` is explicitly marked as not test-verified.
It must not be used as evidence of release readiness.

## Important boundaries

- The archive is a build/deployment bundle, not yet a signed consumer installer.
- The FastAPI service can serve the production frontend from the same origin
  when `WORLDCORE_FRONTEND_DIR` points to the built `frontend/` directory.
  The release launcher sets this automatically.
- The Linux bundle installer and launcher are documented in
  [INSTALLING_RELEASE.md](INSTALLING_RELEASE.md). The existing Termux installer
  is a separate Android local-development path; see [TERMUX.md](TERMUX.md).
- First-run commercial license activation, a guided administrator bootstrap,
  Android APK packaging, Windows/macOS installers, and production signing are
  not claimed by this bundle.
- The Kernel module registry is not permission to execute arbitrary module
  code. Plugin execution remains fail-closed unless the host sandbox is
  configured and independently verified.
- A successful build and test run is necessary but does not replace a real-host
  sandbox test, backup/restore test, security review or deployment acceptance.

Do not label a build as production-ready unless every applicable gate in
[RELEASE_AND_SECURITY_GATES.md](RELEASE_AND_SECURITY_GATES.md) has recorded
evidence.
