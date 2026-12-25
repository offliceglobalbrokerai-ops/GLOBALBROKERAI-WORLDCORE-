# GLOBAL AUTO-REPAIR ENGINE X

Repository-wide module diagnostics for GLOBALBROKERAI – WORLD CORE X.

## Current implementation

- Discovers Python modules under `worldcore/`.
- Matches modules with repository tests under `tests/`.
- Compiles each module without importing it or triggering startup side effects.
- Runs only discovered pytest files, using an argument array (never a shell command).
- Supports one-module and whole-repository test passes.
- Saves a source baseline only after syntax checks and the component tests pass.
- Can restore a broken module from that previously passing baseline.
- Creates a backup before repair, verifies the repair, and rolls back on failure.
- Supports trusted, explicitly registered repair adapters with declared write targets.
- Reports components without tests as **UNVERIFIED**, not as passing.
- Does not use GitHub Actions.

## Run locally

```bash
python -m worldcore.global_autorepair --root . --module ai/central_coordination --save-baseline
python -m worldcore.global_autorepair --root . --repair
```

The `--save-baseline` option records source snapshots only after a component's
syntax checks and matching pytest tests pass. The `--repair` option can restore
source from that previously passing baseline. It can also use trusted repair
adapters registered by application code. The CLI intentionally does not load
repair plugins dynamically.

## Safety boundary

The engine never accepts shell commands or arbitrary AI-generated patches.
A repair adapter is trusted application code and must declare its write targets,
create a backup, verify its result, and pass the component's tests. If no passing
baseline or trusted adapter exists, the engine reports the problem as **BLOCKED**.
It does not guess at a code fix or modify unrelated files.
