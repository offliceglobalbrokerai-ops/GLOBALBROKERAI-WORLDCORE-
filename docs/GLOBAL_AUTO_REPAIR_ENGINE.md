# GLOBAL AUTO-REPAIR ENGINE X

Repository-wide module diagnostics for GLOBALBROKERAI – WORLD CORE X.

## Current implementation

- Discovers Python modules under `worldcore/`.
- Matches modules with repository tests under `tests/`.
- Compiles each module without importing it or triggering startup side effects.
- Runs only discovered pytest files, using an argument array (never a shell command).
- Supports one-module and whole-repository test passes.
- Supports trusted, explicitly registered repair adapters with declared write targets.
- Saves a source baseline only after syntax checks and the component tests pass.\n- Can restore a broken module from that previously passing baseline.\n- Creates a backup before repair, verifies the repair, and rolls back on failure.
- Reports components without tests as **UNVERIFIED**, not as passing.
- Never changes source files unless an application-owned repair adapter is registered.

## Run locally

```bash
python -m worldcore.global_autorepair --root . --module ai/central_coordination
python -m worldcore.global_autorepair --root .
```

The `--repair` flag only enables adapters registered by trusted application code.
The CLI intentionally does not load repair plugins dynamically. No GitHub Actions
workflow is required.

## Important limitation

This is the safe diagnostic and repair framework, not permission for an AI model
to rewrite arbitrary production code. Each automatic repair must be implemented
as a reviewed adapter with a narrow write scope, a verifier, a backup, and a
passing post-repair test. Modules without such an adapter are diagnosed and
reported, but not silently modified.
