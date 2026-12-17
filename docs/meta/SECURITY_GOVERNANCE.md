# Security and Governance Baseline

**ID:** META-SEC-001  
**Version:** 1.0.0  
**Status:** Proposed control baseline

## 1. Security objectives

Protect account identity, tenant data, business records, documents, AI context, credentials and financial operations. Security requirements apply to every domain, not only META-007.

## 2. Identity and authorization

Authentication establishes an identity. Authorization evaluates whether that identity may perform a specific action on a specific resource in a specific context.

Use least privilege and deny by default. Roles are useful defaults, but resource access must also consider tenant, workspace, ownership, explicit grants, policy and operation.

Entitlements and authorization are separate:
- authorization answers whether the actor may access the resource/action;
- entitlement answers whether the account has an active product right or usage allowance.

A paid subscription must never bypass tenant isolation.

## 3. Tenant and workspace isolation

- Derive tenant context from authenticated server-side membership.
- Validate ownership and membership for every resource operation.
- Apply tenant scoping to queries, caches, background jobs, exports and search indexes.
- Do not trust opaque IDs as authorization.
- Prevent cross-tenant references in events and webhook payloads.
- Test direct-object-reference attacks and workspace switching.
- Keep personal and business workspaces separated unless an explicit sharing grant exists.

## 4. Data classification

Suggested classes:
- PUBLIC — approved for public disclosure.
- INTERNAL — ordinary platform operational information.
- CONFIDENTIAL — business or personal records with restricted access.
- RESTRICTED — credentials, sensitive personal data, security material or high-impact records.

Classification drives storage, logging, export, retention and model-routing policies. Do not log secrets or full sensitive prompts by default.

## 5. AI and agent controls

AI output is untrusted input. Validate it before it can trigger actions or become authoritative knowledge.

Agents must:
- have a stable identity and explicit capability manifest;
- receive only scoped credentials and context;
- call tools through an authorization gateway;
- have bounded time, memory, token and cost budgets;
- be auditable and stoppable;
- not grant themselves permissions;
- not disable policy enforcement or erase audit records.

Require human approval for payments, orders, contract acceptance, external publication, destructive changes, credential changes and other high-impact operations.

## 6. Plugin and worker boundary

The current in-process plugin runtime is not an OS-level security sandbox. Trusted in-process module objects must not be described as safely isolating hostile code. Untrusted third-party code requires a separately designed process/container boundary, hardened IPC, filesystem/network restrictions, resource limits and security testing before execution is permitted.

Worker health supervision and worker execution permissions are separate concerns. A health endpoint does not prove that arbitrary execution is safe.

## 7. Secrets and cryptography

- Keep secrets out of source control, logs and client bundles.
- Use environment or dedicated secret-management mechanisms appropriate to deployment.
- Rotate credentials and support revocation.
- Use maintained cryptographic libraries and documented key lifecycle.
- Do not invent custom cryptography.
- Do not claim end-to-end encryption unless key ownership and protocol behavior support the claim.

## 8. Audit

Audit security-sensitive actions with actor, tenant, workspace, action, resource reference, decision, result, timestamp and correlation ID. Protect audit storage from unauthorized modification. Minimize personal and secret data in logs.

## 9. Retention and privacy

Define retention per data class and domain. Support access, correction, export and deletion workflows where legally required. Deletion must account for backups, replicas, search indexes and downstream processors. Legal holds and retention exceptions must be explicit and access-controlled.

This architecture is not a declaration of GDPR or other regulatory compliance. Compliance requires legal assessment, implemented controls, contracts and operational evidence.

## 10. Incident and resilience governance

Define severity, owner, escalation, containment, recovery and post-incident review. Set RTO/RPO only after service criticality and infrastructure capability are assessed. Backup success is not proven until restoration is tested.

## 11. Required security tests

- cross-tenant read/write denial;
- workspace isolation;
- missing/expired authorization;
- privilege escalation;
- agent tool denial;
- secret redaction;
- webhook signature and replay rejection;
- idempotent financial operation;
- rate and resource limit enforcement;
- backup restore and recovery verification.

## 12. Release gate

A release cannot be called production-ready until relevant security tests, dependency review, configuration review, rollback plan, observability and operational ownership are evidenced.
