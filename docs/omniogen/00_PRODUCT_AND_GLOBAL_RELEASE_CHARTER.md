# OMNIOGEN — Product and Global Release Charter

Status: **FOUNDATION DRAFT — NOT A RELEASE APPROVAL**

Date: 2026-12-24

## 1. Product identity

- Customer-facing product name: **OMNIOGEN**.
- Product description: independent, modular system-control and runtime platform.
- Product owner / contracting legal entity: **TBD — must be a legally identified person or entity before commercial distribution**.
- Internal source project: GLOBALBROKERAI-WORLDCORE.
- Existing internal implementation name: Kernel.
- Existing v1 license product identifier: `globalbrokerai.kernel`.

The customer brand and internal implementation name are separate. Do not silently change the v1 product identifier: existing signed license documents and schema bind to `globalbrokerai.kernel`. A future OMNIOGEN identifier requires a versioned license-contract migration, dual-verification period, tests, and an explicit release decision. Never rewrite issued license documents.

The OMNIOGEN name is a working brand, not a statement that trademark clearance or registration has been completed.

## 2. Product boundary

OMNIOGEN is three separately versioned deliverables:

1. **OMNIOGEN Core** — lifecycle, module registry, policy, permissions, persistence, execution coordination, audit, health and stable APIs.
2. **OMNIOGEN Control Center** — customer/operator interface for installation status, license state, monitoring, diagnostics, approved repair workflows and recovery.
3. **OMNIOGEN Distribution & Licensing** — installer, signed release artifacts, license manager, public-key trust bundle, update/rollback mechanism, SBOM, notices and legal terms.

A panel is not the Core. A valid license is not an access-control grant. Neither a license nor a UI state may bypass authentication, tenant authorization, capability policy or host operating-system security.

## 3. Product behavior requirements

### Core and runtime
- deterministic startup and shutdown;
- explicit module lifecycle and dependency validation;
- fail-closed authorization and capability checks;
- bounded resource accounting, without claiming OS enforcement unless independently measured;
- durable event and audit records with integrity checks;
- documented public API and compatibility policy.

### Self-Doctor and repair
- report health findings with severity, evidence, uncertainty and recommended action;
- prioritize findings deterministically;
- generate repair plans with exact preconditions, impact, risk, approval identity and plan digest;
- do not execute an unapproved repair;
- execute only allowlisted, typed repair adapters;
- create and verify recovery points before destructive changes;
- verify postconditions and perform a tested rollback when safe;
- retain an auditable record of proposal, approval, execution and outcome.

### Security
- deny by default;
- separate authentication, authorization, licensing and sandbox enforcement;
- protect secrets and customer data;
- redact sensitive values from logs and diagnostics;
- validate inputs and bound resource consumption;
- document threat model, supported hosts and residual risks.

### Distribution
- signed release manifest and artifact hashes;
- reproducible or verifiably repeatable build process;
- dependency and license inventory / SBOM;
- clean install, upgrade, backup, rollback and uninstall procedures;
- supported OS/Python/platform matrix;
- no GitHub Actions requirement.

## 4. Edition model (proposed; not yet commercially enabled)

| Edition | Intended user | Entitlement model |
|---|---|---|
| Core | Individual / evaluator | Local core features; no paid entitlement required |
| Professional | Individual professional | Named feature entitlements and permitted device count |
| Business | Small/medium organization | Organization and tenant scope, defined seats/devices |
| Enterprise | Larger organization | Contracted deployment scope, support and service commitments |
| OEM / Embedded | Software publishers | Distribution and embedding rights under a separate written agreement |

Final feature lists, prices, seat/device rules, renewals, support response times and taxes must be approved before sale. A UI catalogue alone does not grant or enforce an entitlement.

## 5. Global licensing architecture

The licensing system must separate:

- legal permission to use the software (contract);
- cryptographic proof of a license grant (signed license document);
- runtime enforcement of licensed features;
- identity, tenant and capability authorization;
- payment, invoicing and tax services;
- revocation and key lifecycle;
- privacy and data-processing obligations.

A signed license document should bind at minimum: schema version, product ID, license ID, edition, customer/account reference, optional tenant, issue time, start and expiry, feature set, scope/seat/device policy, issuer key ID and signature. Any new claims require a versioned schema and backward-compatibility tests.

### Cryptographic requirements
- customer builds contain public verification keys only;
- signing keys remain in controlled offline/HSM-backed custody, never in source control or customer builds;
- key IDs, activation, rotation, retirement and compromise response are documented;
- licenses and revocation data are signed and versioned;
- malformed, unknown-key, wrong-product, expired and out-of-scope grants fail closed for paid features;
- local Core remains usable where promised by the applicable edition terms;
- offline revocation limitations and clock-tampering limitations are disclosed; do not claim immediate revocation while offline;
- key backup and recovery are tested without copying secrets to ordinary USB media.

## 6. International legal release model

There is no single private software license that automatically overrides the mandatory laws of every country. Use a layered model:

1. Global master software terms, drafted in a controlled source language.
2. Consumer terms and required pre-contract information for each consumer market.
3. Business / enterprise terms, including support, service levels, security schedules and negotiated liability.
4. Privacy notice and data-processing agreement where applicable.
5. Country/region annexes for mandatory local rules, language, governing law, consumer cancellation/refund rights, warranties, tax and dispute resolution.
6. Third-party and open-source notices, attribution and source-offer obligations where applicable.
7. Export, sanctions and restricted-use review appropriate to the product and destinations.

A jurisdiction is **not launch-approved** until local counsel or an appropriately qualified reviewer has signed off the applicable terms and operational controls. Do not label the product “approved in 195 countries” or “globally certified” without evidence.

## 7. Mandatory legal and operational workstreams

- confirm legal owner, contracting entity, address and tax registration;
- establish chain of title for source code, contributions, designs, documentation and data;
- audit every dependency and bundled asset for license compatibility;
- decide whether the existing MIT repository license is intended to remain the source license and how it relates to separate commercial terms;
- perform trademark clearance for OMNIOGEN in relevant territories and classes before launch;
- prepare privacy notice, cookie/telemetry notice if applicable, retention schedule and data-subject workflows;
- document security vulnerability reporting and update policy;
- define consumer and business support, warranty and refund processes;
- prepare country-by-country market approval register;
- obtain legal review of final localized terms.

## 8. Release gates

| Gate | Required evidence | Current disposition |
|---|---|---|
| Brand clearance | Trademark/domain search and counsel review | NOT STARTED |
| Ownership | Contributor/IP provenance and legal owner confirmed | BLOCKED |
| Core quality | Focused and full test suites run on frozen commit | NOT VERIFIED |
| Security | Threat model, adversarial tests and independent review | NOT VERIFIED |
| Repair safety | Approved adapters, snapshots, rollback drills | INCOMPLETE |
| Licensing | Issuer, verifier, key rotation, revocation and feature matrix | INCOMPLETE |
| Packaging | Installer, signed artifacts, SBOM and install/upgrade drills | INCOMPLETE |
| Legal | Master terms and country annex reviews | NOT STARTED |
| Operations | Support, incident, privacy and update processes | NOT STARTED |

No customer release, production license issuance, certification claim or global-compliance claim is authorized until all applicable gates are closed with recorded evidence.

## 9. Current source baseline

The existing repository already contains an Ed25519 offline verifier, operator-side issuer, license schema, and runtime entitlement primitives. Their documented status is **IMPLEMENTED_UNVERIFIED**. Revocation, anti-clock-rollback, full feature-boundary integration, key rotation operations, commercial terms, installer, SBOM and release provenance remain open. See:

- `worldcore/kernel/licensing.py`
- `tools/kernel_license_issuer.py`
- `schemas/kernel_license_v1.schema.json`
- `docs/kernel-completion/32_KERNEL_LICENSE_READINESS_MATRIX.md`
- `docs/kernel-completion/33_OFFLINE_KERNEL_LICENSE_ISSUER.md`
- `docs/kernel-completion/34_KERNEL_LICENSE_ENTITLEMENT_ENFORCEMENT.md`

This charter is a product and engineering baseline. It is not legal advice, a final EULA, a certification or proof of regulatory compliance.
