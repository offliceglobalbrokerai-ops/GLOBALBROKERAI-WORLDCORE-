# WORLDCORE component integration map

This inventory was assembled from the 11 Git submodule entries pinned by the
main repository at commit `ccd25df759925b1d94bec277aaa60995c0b1a587`.
Each repository tree was fetched at the exact pinned commit. The main project
must treat these as separate codebases with separate release and test status.

| Submodule | Pinned commit | Observed content | Integration status / limitation |
|---|---|---|---|
| `components/GLOBALBROKERAI-WORLDCORE` | `f107ed2c897ba77d345872476745e0e9cc332336` | 2 files: README and Czech user guide | Documentation stub; no runtime service verified. |
| `components/Z-klad-.0` | `2e7825b2002b307016175e3bcfbb324dda25dbf9` | 36 files; TypeScript/Express/Vite Foundation 1.0 app | Separate web foundation. Its own README says preloaded entities/opportunities are synthetic demo data and external connectors/agents are designed or in progress. Not yet wired to the Python API. |
| `components/Pico` | `4c808e4b02a7f188d2fa680866ab668730e82fdb` | 45 files; React/Vite/TypeScript discovery UI | Separate UI with search, suppliers, buyers, matches, graph, research and governance views. No shared API contract or runtime integration verified. |
| `components/CLINICAL-DOCUMENTATION-INTEGRITY-LAYER` | `36138ac1d07b017728a4bbd914640921589b6a4a` | 170 files; clinical integrity gateway, cryptographic certificates and offline verification | Separate domain service. Requires explicit API, identity, tenancy, privacy and deployment integration before it can be treated as a WORLDCORE service. |
| `components/zakony-ceske-republiky` | `505bf2083e44759790f46431a9c8b866027d1730` | 44 files; source/import preparation and documentation | README explicitly says legal texts have not yet been downloaded/uploaded. Not a complete legal corpus. |
| `components/cz` | `dd526761ce5d440274b3ee868fce306e8fbc6886` | 8,941 files, mainly Czech legislation in Markdown | Separate legal dataset. Its README reports retrieval on 2026-10-11 and describes scope exclusions. It must be checked against current official e-Sbírka before legal use; it is not legal advice. |
| `components/omega-metis-hyc` | `aeeac2007233f5880d66fa2573a4e6f48eb0b00d` | 1 file: README | Descriptive prototype placeholder; no executable code present at this pinned revision. |
| `components/OMEGA-METIS-HYC-SUPRACORE` | `b3a24f017f5efe37d4e2e2fb9bfce24549fedddc` | 13 files; bounded offline candidate-composition/evolution prototype | Research prototype. Its README claims a separate 334-test release, not verified by the main repository. No production or superintelligence claim is made. |
| `components/omega-world-lab` | `c96a8f38f33a1814891964368252db4e1a301423` | 5 files; offline experiment evidence store and tests | Prototype for recording/verifying experiment evidence; not a deployment gate or trusted signature system. |
| `components/omega-repair-guardian` | `13d9dc0660aa4b591e4b00781dd92be67dba7d64` | 3 files; Python syntax scan and bounded test runner | Diagnostic prototype. README explicitly says it does not autonomously patch code, commit or push. Test commands execute code and require a trusted environment. |
| `components/termux-chat-bridge` | `420d565da0ca8f2c25f098b4761cdd76b650e809` | 43 files; Termux bridge and operational documentation | Private approval-gated bridge. No live bridge session or API integration verified. |

## Main repository integration

The Python main repository currently contains these domain areas:

- Kernel lifecycle, dependency registry, capability policy, event journal and
  SQLite persistence.
- OMEGA supervisory control plane, including module lifecycle and capability
  delegation through the plugin engine.
- Account authentication, sessions and rate limiting.
- Organization and tenant access controls.
- AI orchestration with explicit provider selection and a shared on-demand
  task worker.
- Plugin manifests, package storage, runtime policy and process supervisor
  configuration.
- PICO analytics and storage.
- Intelligence records, graph links, approvals and data I/O.
- Jurisdiction catalog, rules, governance and access control.
- Commerce account preferences and entitlement catalogue.
- React/TypeScript WORLDCORE IDE and intelligence panels.

OMEGA's `GET /omega/status` inventory lists service objects constructed by the
main API process. It is an initialization inventory, not a deep service health
check. A registered submodule or service object is not proof of functional
integration.

## Required completion gates

1. Define and version API contracts for each external UI/service.
2. Add explicit adapters and shared identity/tenant authorization at each
   boundary; never trust a UI or submodule to enforce tenancy on its own.
3. Add migration/version compatibility rules for shared data and events.
4. Verify legal-data provenance, currency, effective dates and coverage against
   authoritative sources before operational use.
5. Establish separate dependency locks, reproducible builds and tests for each
   submodule; run them locally without GitHub Actions.
6. Verify sandboxing and process isolation with OS-level tests. A configured
   launcher alone is not proof of isolation.
7. Run the full main-repository test suite and frontend typecheck/build in a
   controlled local environment, record exact commands and results, and fix all
   failures before merge.
8. Conduct security, privacy, backup/recovery, load, accessibility and
   jurisdictional reviews before production deployment.

## Truthful current status

The submodules are pinned and their trees are present in GitHub as separate
repositories. OMEGA is connected to the initialized Python service objects and
routes module/plugin lifecycle and capability requests through the central
control plane. The entire multi-repository product is **not yet complete**:
runtime adapters, legal-data freshness checks, private bridge integration,
frontend integration, end-to-end verification and production deployment remain
open gates. No completion percentage or production certification is asserted.
