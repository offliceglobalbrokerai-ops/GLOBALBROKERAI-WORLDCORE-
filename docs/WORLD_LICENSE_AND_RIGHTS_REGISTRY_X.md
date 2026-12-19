# WORLD LICENSE & RIGHTS REGISTRY X

Status: architecture and implementation specification; no legal rights or third-party licences are asserted by this document.
Target branch: `worldcore-development`.

## Purpose

Maintain evidence-backed rights and licence records for software, AI models, datasets, plugins, APIs, digital products, media and other intellectual property used, distributed or resold through WORLD CORE.

This is a rights-governance registry, not a law firm, licence issuer or automatic legal-compliance certificate.

## Critical repository licensing notice

The repository currently contains a root `LICENSE` file identifying the project as MIT-licensed. Any commercial licensing plan must first decide whether that licence remains applicable, whether future proprietary components are separated, and how existing MIT-licensed releases are treated. Do not silently relabel already published MIT material as exclusive or proprietary. Inventory all dependencies, model weights, datasets and bundled assets before making customer-facing licensing claims.

## Rights record

Each record must contain:
- immutable rights_record_id and tenant/owner scope;
- asset_id, asset_type, title, version and content hash where applicable;
- rights_holder and verified licensor identity/reference;
- licence identifier and exact licence version or contract reference;
- grant type: use, modify, distribute, sublicense, resell, host, train, commercial-use or internal-use;
- permitted purposes, restrictions, attribution and notice requirements;
- territory/country scope, customer segment and channel;
- start date, expiry date, renewal terms and termination conditions;
- seat, device, instance, usage or revenue limits where applicable;
- source evidence reference, evidence hash, reviewer, review date and verification status;
- dependency/parent asset links and obligations inherited from upstream licences;
- status: draft, evidence_pending, reviewed, active, suspended, expired, revoked or disputed;
- immutable audit history and version number.

Do not store full confidential contracts in generic metadata. Store them through the governed document store and reference immutable document/version IDs.

## Licence issuance and customer entitlement

A customer licence is created only after:
1. an eligible offering and approved price/contract exist;
2. payment or approved no-charge grant is verified;
3. the licensor has rights to grant the selected rights and territory;
4. the contract version and terms are snapshotted;
5. customer identity and intended use are recorded;
6. an entitlement is created with explicit scope, limits and validity.

A feature entitlement is not itself proof of intellectual-property ownership or a sublicensing right. Keep commercial subscription, platform feature entitlement, software licence and third-party rights as separate linked records.

## Required lifecycle

- Draft → evidence_pending → reviewed → active.
- Active → suspended / expired / revoked / disputed.
- Renewal creates a new immutable term/version; it must not overwrite prior history.
- Revocation or expiry blocks future use where required, but preserves audit evidence and lawful export/retention duties.
- A dispute or missing evidence must fail closed for distribution, resale, model deployment or other restricted use.

## Required controls

- No licence status can be self-approved by the same actor who submitted evidence, where separation of duties is configured.
- No rights are inferred from possession of a file, public availability, a GitHub URL or a successful download.
- No third-party model, dataset, plugin, API or media may be offered commercially until its exact terms and intended use have been reviewed.
- Licence scope is checked at download, install, execution, distribution and renewal boundaries as applicable.
- Territory, seat, device, instance, version and usage limits are enforced server-side.
- Evidence references must resolve to immutable, access-controlled records.
- Keep SPDX identifier and source notices for open-source dependencies; keep a Software Bill of Materials (SBOM) per release.
- Record AI model provider, model/version, model licence and applicable usage restrictions independently of customer subscription.
- Keep legal review status distinct from automated metadata validation.

## Integration targets

- Commerce catalogue and regional price books.
- Checkout, orders, subscription and payment reconciliation.
- Entitlement lifecycle.
- Plugin package manager and plugin execution gateway.
- Document and contract centre.
- AI provider/model registry.
- Audit and jurisdiction governance.

## Release gate

A product may be marked `licensable` only when rights evidence, territory, permitted use, distribution/sublicensing rights, attribution duties, contract terms, customer-facing notices and enforcement paths are reviewed and approved. A missing or ambiguous item blocks the claim.
