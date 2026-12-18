# WORLD CORE X — Local Build, Test and Release Runbook

Status: operational procedure; it does not claim that the repository has passed these checks.
Target branch: `worldcore-development`
Scope: local Ubuntu validation only. This procedure does not invoke GitHub Actions.

## 1. Prepare a clean working copy

Download the ZIP for the `worldcore-development` branch or clone that branch:

```bash
git clone --branch worldcore-development https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-.git
cd GLOBALBROKERAI-WORLDCORE-
```

If using the ZIP, extract it and enter the extracted project directory. Do not copy the project over an existing directory without making a backup first.

Record the source revision when using Git:

```bash
git rev-parse HEAD
git status --short
```

Do not put credentials, production data, database files or local environment files into Git.

## 2. Install backend development dependencies

Python 3.11 or newer is required.

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The default local database is SQLite. No paid AI provider or hosted service is required for the basic local validation.

## 3. Install frontend dependencies

Node.js and npm are required for the React/Vite dashboard build.

```bash
node --version
npm --version
cd frontend
npm install
cd ..
```

Dependency installation may require internet access. It does not configure a paid service.

## 4. Run the offline validation gate

From the repository root:

```bash
bash scripts/validate_offline.sh
```

The script compiles Python source, runs the pytest suite, runs Ruff when installed, and builds the frontend when its dependencies are installed. A skipped check is not a pass. A successful result applies only to the exact source revision and local environment used for the run.

For explicit individual checks:

```bash
python -m compileall -q worldcore tests
python -m pytest -q
ruff check .
(cd frontend && npm run build)
```

Record the command, source revision, environment, result and any failure output. Fix failures before proceeding; rerun the complete gate after fixes.

## 5. Start the local application

In terminal 1, from the repository root with the virtual environment active:

```bash
worldcore-serve
```

The supported launcher binds to loopback by default. Do not expose the API publicly by bypassing the launcher.

In terminal 2:

```bash
cd frontend
npm run dev
```

Open the local Vite URL printed by the command. Confirm the dashboard reports the API as connected. Stop both processes with Ctrl+C.

## 6. Manual acceptance checks

- [ ] API health endpoint responds locally.
- [ ] Dashboard loads and reports API connection.
- [ ] Authentication registration/login/logout flows work in a disposable local database.
- [ ] Organization membership and role checks reject unauthorized access.
- [ ] Tenant-scoped records cannot be read across organizations.
- [ ] Kernel module lifecycle and audit integrity checks work.
- [ ] Plugin packages remain inert data until a separately reviewed external sandbox is configured.
- [ ] AI tasks use only the explicitly selected provider; no paid-provider fallback occurs.
- [ ] PICO analytics preserve source provenance and tenant boundaries.
- [ ] Commerce catalogues do not imply that checkout or payment collection is enabled unless a real payment integration is configured and reconciled.
- [ ] No secrets or real customer data are present in the test artifacts.

A local API health response is not proof that every module is correct or production-ready. A test pass is not a security certification.

## 7. Release and GitHub procedure

Only after the local validation gate and relevant manual checks pass:

```bash
git status --short
git diff --check
git add <reviewed-files-only>
git commit -m "Describe the verified change"
git push origin worldcore-development
```

Review the pushed commit and confirm that the intended files and source revision are present on `worldcore-development`. Do not push this work to `main` as part of this procedure.

Do not add, enable, trigger or run GitHub Actions. Keep local validation evidence with the release notes.

## 8. Required validation report

For every test round, record:

- Branch and full commit SHA.
- Ubuntu, Python, Node.js and npm versions.
- Exact commands executed.
- Passed, failed and skipped checks.
- Failure output and linked fix commit(s).
- Manual acceptance checks completed or outstanding.
- Known limitations and whether the build is suitable only for local testing or for a reviewed deployment.

Never label a module TESTED or VERIFIED without the corresponding evidence.
