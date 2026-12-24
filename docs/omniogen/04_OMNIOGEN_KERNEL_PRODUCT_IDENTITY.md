# OMNIOGEN — product identity and naming policy

**Status:** Product naming decision recorded; legal/trademark clearance and release approval remain open.

## 1. Customer-facing identity

The standalone system core is named **OMNIOGEN**. Use this exact spelling and
capitalization in customer-facing product descriptions, product catalogues,
Control Center headings, installation guidance, licence documents, packaging
and sales materials.

The product must not be marketed to customers under the former descriptive
label "GLOBALBROKERAI Kernel". When historical context is necessary, describe
it as "OMNIOGEN, formerly referred to as the GLOBALBROKERAI Kernel".

## 2. Technical compatibility

The branding decision does not authorize a risky mass rename of established
technical identifiers. Until a separately reviewed migration is designed and
tested, preserve:

- Python distribution name `globalbrokerai-worldcore`;
- Python import namespace `worldcore`;
- internal package path `worldcore/kernel/`;
- existing database tables, configuration keys, event names and API paths;
- existing source-level class and method names where renaming could break
  integrations, persisted state, or compatibility.

These are internal implementation identifiers. New customer-facing surfaces
must display OMNIOGEN. New technical identifiers may use an `omniogen` prefix
when doing so does not break an existing public contract.

## 3. Product boundaries

OMNIOGEN consists of distinct deliverables:

1. **OMNIOGEN Core** — runtime, lifecycle, policy, persistence, audit and
   execution coordination.
2. **OMNIOGEN Control Center** — customer/operator management interface.
3. **OMNIOGEN Distribution** — installable package, platform adapters,
   upgrade/recovery process and software bill of materials.
4. **OMNIOGEN Licensing** — signed entitlement format, issuer, verification,
   activation/revocation lifecycle and commercial terms.

A feature in one deliverable must not be described as complete merely because
another deliverable contains a related library primitive or UI entry.

## 4. Honest release and legal status

The product name is a working brand, not evidence of trademark availability,
ownership, registration, certification, or legal approval. Trademark searches,
jurisdiction-specific legal review, licence terms, privacy/security review,
export review where applicable, and release acceptance must be completed
before a global commercial launch.

The repository's MIT licence remains the repository licence unless a reviewed
and approved licensing change is made. Product branding alone does not change
open-source licence obligations or create proprietary rights.

## 5. Acceptance rule

Every customer-visible page and package must consistently identify the
product as OMNIOGEN. Internal compatibility identifiers may remain unchanged.
A full repository/package/database rename requires its own migration plan,
compatibility tests, rollback strategy and explicit release approval.
