# WORLD CORE Quality & License Guard

## Purpose
Local quality controls only. No GitHub Actions, hosted CI, automatic paid service, or remote AI API is used.

## Commands
Run from the repository root with the project virtual environment active:
- Development gate: `bash tools/quality_gate.sh`
- Strict release gate: `bash tools/quality_gate.sh --release`
- License inventory: `bash tools/license_audit.sh`
- Strict license metadata gate: `bash tools/license_audit.sh --strict`
- Install local commit guard: `bash tools/install_quality_hook.sh`

The gate runs Python compilation, Ruff, the full pytest suite, pip dependency consistency, Bandit and pip-audit when installed, and a dependency license inventory. Strict release mode requires Bandit, pip-audit and a clean strict license inventory.

## Optional audit tools
Install explicitly in the active virtual environment; the repository never installs tools automatically:
```bash
python -m pip install bandit pip-audit pip-licenses
```
The existing development extra already provides pytest, httpx and Ruff.

## Commit guard
The installer configures Git's local `core.hooksPath` and creates a pre-commit hook. It blocks commits if Python compilation or Ruff fails. It deliberately does not run the full suite on every commit, allowing incremental repair while the existing test suite has known failures. Run the full gate before release.

## License and certification boundary
The report inventories license metadata from installed Python distributions only. It does not cover every frontend dependency, vendored file, model, dataset, font, image or other asset. Unknown metadata and flagged license families require human review against the actual distribution and use. This tooling does not grant a license, certify legal compliance or security, or guarantee defect-free software.

## Environment limitations
Tests for Linux sandboxing, seccomp, cgroups and process isolation must run on a host supporting those kernel features. Proot is not equivalent to a full Linux host. The guard does not change application code or bypass authentication and security controls.
