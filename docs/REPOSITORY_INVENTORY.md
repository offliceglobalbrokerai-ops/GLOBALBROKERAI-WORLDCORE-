# GLOBALBROKERAI-WORLDCORE- — Repository Inventory

## Snapshot
- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Branch: `feature/kernel-transactional-lifecycle`
- Inventory source: Git tree for the branch head at commit `2a0f590b5b196cdc98a822d91f21f4bc8ee3432`.
- Tracked tree entries: 144 files and directories were not counted as files.
- This is a structural inventory, not a code audit, test report, security certification, or proof of production readiness.

## Top-level composition
| Area | Files | Purpose |
|---|---:|---|
| `worldcore/` | 61 | Python application and domain services |
| `tests/` | 39 | Automated test source files; not executed as part of this inventory |
| `docs/` | 22 | Architecture, operations, product and subsystem documentation |
| `frontend/` | 14 | React/TypeScript/Vite user interface |
| `scripts/` | 2 | Termux install and start scripts |
| Root configuration and metadata | 6 | README, license, Python project config, env example, gitignore and CI workflow |

## Application modules

### AI orchestration — `worldcore/ai/`
- `__init__.py`
- `orchestrator.py`
- `providers.py`
- `worker.py`
- `worker_cli.py`

Provides the AI orchestration/provider/worker code structure. The existence of these modules does not by itself establish that an external model provider is configured or that autonomous agents are running.

### Authentication — `worldcore/auth/`
- `__init__.py`
- `email_verification.py`
- `password_reset.py`
- `passwords.py`
- `rate_limit.py`
- `service.py`
- `sessions.py`
- `store.py`
- `tokens.py`
- `users.py`

Contains user identity, password handling, sessions, tokens, verification, reset and rate-limit components.

### Kernel — `worldcore/kernel/`
- `__init__.py`
- `capabilities.py`
- `config.py`
- `discovery.py`
- `events.py`
- `evolution.py`
- `health.py`
- `registry.py`
- `runtime.py`
- `store.py`

Contains module registry and lifecycle, capability policy, event bus, health reporting, SQLite metadata/audit persistence, bounded evolution proposals, and system self-discovery. The self-discovery method is connected to kernel-owned metadata APIs. It does not provide continuous autonomous execution, public internet research, LLM-driven code generation, or production deployment.

### Plugins — `worldcore/plugins/`
- `__init__.py`
- `archive.py`
- `audit.py`
- `builder.py`
- `cli.py`
- `config.py`
- `engine.py`
- `errors.py`
- `health.py`
- `installer.py`
- `lockfile.py`
- `manager.py`
- `package_manifest.py`
- `permissions.py`
- `resolver.py`
- `sandbox.py`
- `signing.py`
- `storage.py`
- `tenant_packages.py`
- `tenant_runtime_policy.py`
- `tenant_store.py`
- `versions.py`

Contains plugin package metadata, resolution, installation, management, permissions, signing, storage, tenant package policy, auditing, and sandbox-related components. A sandbox module/configuration is not equivalent to a verified operating-system isolation boundary.

### Other Python application modules
- `worldcore/__init__.py`
- `worldcore/app.py`
- `worldcore/config.py`
- `worldcore/database.py`
- `worldcore/entitlements.py`
- `worldcore/intelligence.py`
- `worldcore/intelligence_io.py`
- `worldcore/organization_access.py`
- `worldcore/organizations.py`
- `worldcore/server.py`
- `worldcore/tenant_access.py`

These form the application entry points and shared services for intelligence, database access, entitlements, organizations, tenant access and server operation.

### PICO — `worldcore/pico/`
- `__init__.py`
- `analytics.py`
- `store.py`

Contains PICO analytics and persistence components.

## Frontend — `frontend/`
- `.env.example`
- `.gitignore`
- `index.html`
- `package.json`
- `src/App.tsx`
- `src/IntelligencePanel.tsx`
- `src/PicoPanel.tsx`
- `src/api.ts`
- `src/main.tsx`
- `src/pico.ts`
- `src/styles.css`
- `src/vite-env.d.ts`
- `tsconfig.json`
- `vite.config.ts`

React/TypeScript/Vite interface with application shell, intelligence and PICO panels, API client, styling and build configuration.

## Documentation — `docs/`
- `ACCOUNT_IDENTITY_AND_AUTH.md`
- `ARCHITECTURE.md`
- `DEPLOYMENT_CONFIGURATION.md`
- `ENTITLEMENT_LIFECYCLE.md`
- `FREE_CORE.md`
- `INTELLIGENCE_DATA_SOURCES.md`
- `INTELLIGENCE_SERVICES.md`
- `KERNEL_TRANSACTIONAL_LIFECYCLE.md`
- `MEGA_META_AI_AUTONOMOUS_EVOLUTION.md`
- `MEGA_META_AI_SYSTEM_SELF_DISCOVERY.md`
- `MONETIZATION_MODEL.md`
- `ORGANIZATIONS_AND_MEMBERSHIPS.md`
- `ORGANIZATION_ACCESS.md`
- `PICO_INTELLIGENCE.md`
- `PLUGIN_PACKAGES.md`
- `PLUGIN_SANDBOX.md`
- `ROADMAP.md`
- `TASK_WORKER.md`
- `TENANT_ISOLATION.md`
- `TERMUX.md`
- `WORKER_OPERATIONS.md`
- `WORLDCORE_IDE.md`

The documentation covers architecture, identity, deployment, commercial model, intelligence, kernel, plugins, tenancy, workers, Termux and roadmap.

## Test source files — `tests/`
39 test files are present:
- `test_ai_orchestrator.py`
- `test_ai_runtime_authorization.py`
- `test_auth.py`
- `test_auth_api.py`
- `test_auth_rate_limit.py`
- `test_config.py`
- `test_database.py`
- `test_entitlements.py`
- `test_entitlements_api.py`
- `test_health.py`
- `test_intelligence.py`
- `test_intelligence_api.py`
- `test_intelligence_io.py`
- `test_intelligence_io_api.py`
- `test_intelligence_tenant_isolation.py`
- `test_intelligence_tenant_services.py`
- `test_kernel.py`
- `test_kernel_api.py`
- `test_kernel_operations.py`
- `test_kernel_transactional_lifecycle.py`
- `test_organization_access.py`
- `test_organization_api.py`
- `test_organizations.py`
- `test_pico_analytics.py`
- `test_pico_api.py`
- `test_pico_store.py`
- `test_pico_tenant_isolation.py`
- `test_plugin_archive_security.py`
- `test_plugin_packages.py`
- `test_plugin_resolver.py`
- `test_plugin_sandbox.py`
- `test_plugins.py`
- `test_server_security.py`
- `test_task_api.py`
- `test_task_worker.py`
- `test_tenant_isolation.py`
- `test_tenant_plugin_packages.py`
- `test_tenant_plugin_runtime_policy.py`
- `test_tenant_plugin_store.py`

Test files are source artifacts only. No tests were run for this inventory or the recent kernel changes.

## Root and operational files
- `.env.example` — example environment variable names/settings.
- `.github/workflows/ci.yml` — CI workflow definition exists in the repository. It was not triggered by this work.
- `.gitignore` — Git ignore rules.
- `LICENSE` — repository license text.
- `README.md` — project overview and entry documentation.
- `pyproject.toml` — Python project/build/tool configuration.
- `scripts/termux/install.sh` — Termux installation helper.
- `scripts/termux/start.sh` — Termux startup helper.

## Scope and status notes
- This inventory describes the contents of the named branch at the recorded tree SHA, not every branch or every other repository in the organization.
- It does not claim that every documented capability is fully implemented or operational.
- No tests, benchmarks, builds, CI workflows, GitHub Actions, merges, or deployments were run to create this inventory.
