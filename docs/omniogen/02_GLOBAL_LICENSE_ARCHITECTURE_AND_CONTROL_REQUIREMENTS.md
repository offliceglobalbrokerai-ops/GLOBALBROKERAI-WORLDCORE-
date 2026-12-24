# OMNIOGEN — Global License Architecture and Control Requirements

Status: **ENGINEERING SPECIFICATION — NOT YET FULLY IMPLEMENTED OR LEGALLY APPROVED**  
Version: 0.1 | Date: 2026-12-24

## 1. Purpose

Define a robust, auditable license lifecycle for OMNIOGEN. This specification is separate from the legal contract. A cryptographically valid license proves that an authorized issuer signed a data object; it does not by itself prove that the customer accepted valid terms, paid an invoice, has authority to act for a company, or is authorized to access a tenant.

## 2. Trust boundaries

Keep these decisions independent:

1. Contract status: what legal terms and order govern the customer.
2. License authenticity: whether the license signature and issuer key are trusted.
3. Entitlement: which product features, limits and dates are granted.
4. Identity and authorization: who is acting and what that principal may do.
5. Payment and tax: whether commercial obligations are satisfied.
6. Runtime policy: whether the requested operation is safe and allowed on this host.

No one layer may silently override another. A valid license must never grant administrator privileges, bypass tenant boundaries, grant arbitrary code execution, or weaken host security.

## 3. License lifecycle

States to model explicitly:

- DRAFT — prepared by issuer, not usable;
- ISSUED — signed and delivered;
- ACTIVE — within validity window and accepted by verifier;
- SUSPENDED — temporarily disabled under contract and law;
- EXPIRED — validity period ended;
- REVOKED — issuer has signed a revocation record;
- REPLACED — superseded by a new license;
- INVALID — signature, schema, product, issuer or claims failed validation.

Every transition requires a reason, actor, timestamp, evidence and audit event. State must not be inferred from a UI label.

## 4. Signed license claims

Versioned schema should include:

- schema identifier and version;
- immutable license ID;
- product ID and product release compatibility range;
- edition and explicit feature identifiers;
- legal customer reference (avoid unnecessary personal data);
- tenant / organization reference where applicable;
- issued-at, not-before, expiry and renewal metadata;
- permitted installation, seat, device or instance limits;
- deployment scope (personal, business, OEM, evaluation);
- issuer key ID and signature algorithm;
- terms identifier, terms version, locale and acceptance evidence reference;
- optional offline grace policy with exact duration and limitations.

Do not put payment-card data, passwords, private keys or unnecessary personal data in a license token. Avoid embedding full legal names or addresses where a pseudonymous customer reference suffices.

## 5. Cryptographic controls

- Use an approved, maintained cryptographic library and versioned algorithms.
- Verify signatures over a canonical representation; reject ambiguous encodings and duplicate keys.
- Trust only pinned public keys distributed through a controlled signed trust bundle.
- Private signing keys must never be in the repository, installer, customer machine or ordinary USB.
- Prefer hardware-backed or tightly controlled offline signing custody; document dual control for production key operations.
- Maintain key IDs, activation dates, rotation, retirement, compromise response and audit records.
- Test unknown keys, malformed signatures, altered claims, algorithm downgrade, duplicate fields and corrupted trust bundles.
- Define a signed key-transition mechanism and emergency key revocation process.
- Keep a documented recovery process if the signing infrastructure is unavailable.

## 6. Time, offline operation and revocation

A local machine clock is not a trusted time source. Anti-clock-rollback measures can raise confidence but cannot make an offline device tamper-proof. Document the threat model and do not claim perfect clock protection.

For online products, use authenticated server time and signed, cacheable status responses. For offline products, define a bounded lease/grace interval and the last successful validation time. Revocation cannot be instantaneous on a permanently disconnected device; disclose this limitation and choose a commercially and legally appropriate policy.

Do not brick customer data or destroy user work on expiry/revocation. Restrict paid functionality according to contract, preserve export and recovery rights, and keep essential safety and data-integrity functions available where promised or legally required.

## 7. Runtime enforcement

Create a single entitlement decision interface that:
- accepts a verified license context and authenticated principal;
- checks product, edition, feature, tenant, scope, time and limits;
- returns allow/deny plus stable reason code and audit metadata;
- fails closed for paid features on invalid or uncertain entitlement;
- never converts an entitlement into an authorization role;
- is applied at service/API boundaries, not only hidden UI controls.

Feature IDs must be stable and documented. A disabled button is not enforcement. Tests must call protected service/API operations directly and prove denial without entitlement.

## 8. Privacy and data minimization

License verification should work locally without transmitting personal data unless the selected edition explicitly requires online activation. Any activation endpoint must disclose fields, purpose, retention, region, subprocessors and legal basis. Do not collect hardware fingerprints by default. If device binding is offered, provide a transparent, proportionate method, reset/replacement process and privacy review.

## 9. Operations and audit

Production issuer operations require:
- authorized issuer roles and separation of duties;
- strong authentication and approval for high-impact issuance/revocation;
- immutable issuance/revocation logs;
- key inventory and periodic access review;
- backups and tested recovery;
- incident playbook for key compromise;
- customer support process for lost device, reinstallation, transfer and disputed license;
- reconciliation between orders, contract acceptance, issued license and revocation state.

## 10. Required test matrix

At minimum: valid license; wrong product; unsupported schema; unknown key; tampered payload; invalid signature; not-before; expiry boundary; revoked; replaced; wrong edition; missing feature; seat/device limit; tenant mismatch; scope mismatch; malformed dates; timezone boundary; clock rollback; offline grace expiry; stale revocation snapshot; key rotation; compromised key; issuer unavailable; reinstall; device replacement; export and data preservation on expiry.

Tests must be executed against a frozen commit and their actual output retained. Test files alone are not evidence of passing behavior.

## 11. Current implementation boundary

The repository has an Ed25519 offline verification foundation and a local issuer utility. This specification does not claim that all lifecycle states, production key custody, revocation, online status, anti-rollback, feature enforcement, customer self-service or operational controls are implemented. Track each as a separately evidenced work item in the release readiness matrix.
