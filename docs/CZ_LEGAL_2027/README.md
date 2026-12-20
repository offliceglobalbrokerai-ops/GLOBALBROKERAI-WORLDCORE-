# Czech Republic Legal Intelligence — 2027 baseline

**Scope:** Czech Republic + directly applicable European Union law, baseline target 2027-01-01.  
**Status:** Initial structured legal inventory and compliance architecture. This is not a complete legal opinion, not proof of compliance, and not a substitute for review by qualified Czech/EU counsel.

## Purpose

This profile is the first national jurisdiction module for GLOBALBROKERAI – WORLD CORE X. It maps legal sources to platform capabilities and stores effective dates, applicability conditions, obligations, evidence requirements, and unresolved questions.

## Legal layers

1. **Constitutional and international layer** — constitutional order, EU treaties, ECHR and applicable international conventions.
2. **EU primary law and Charter** — treaties, Charter of Fundamental Rights and general principles.
3. **EU directly applicable law** — regulations including GDPR, DSA, AI Act, Data Act, CRA and other applicable instruments.
4. **EU directives and Czech transposition** — national acts implementing directives; never assume a directive alone fully determines private-party obligations.
5. **Czech statutes** — Acts of Parliament and their consolidated wording on the relevant date.
6. **Czech secondary legislation** — government regulations, ministerial decrees and implementing measures.
7. **Regulatory decisions and guidance** — competent authorities' binding decisions, official guidance and supervisory practice, clearly distinguished from legislation.
8. **Contracts and platform rules** — customer terms, privacy notices, processor agreements, marketplace rules, supplier agreements, SLAs and internal policies.
9. **Operational controls and evidence** — technical safeguards, logs, records, assessments, training, incident processes and audit evidence.

## 2027 date handling

The target date is **2027-01-01**. Each source must be stored with:
- publication and effective dates;
- applicable/consolidated version;
- future effective dates and transitional provisions;
- territorial and material scope;
- status: `in_force`, `applies_from_2027`, `future`, `repealed`, `draft`, or `verification_required`.

Do not treat a bill, government legislative plan, proposal, guidance document or future application date as law already in force.

## Platform service mapping

Assess separately: accounts and identity; AI PERSONAL X and other AI; SaaS/software; cloud/hosting; cybersecurity products; marketplace/intermediation; payments and payouts; subscriptions; advertising; education; creator monetisation; employment/platform work; data licensing; communications and VPN; cross-border transfers.

A legal obligation applies only when its legal scope and the platform's actual role/activity meet the relevant criteria. A feature name alone does not determine licensing or regulatory status.

## Required answer format

Every legal question response must include:
1. direct answer and assumptions;
2. relevant jurisdiction and platform role;
3. instrument, article/section and version;
4. effective date and transitional rule;
5. official source link and retrieval/verification date;
6. applicability analysis for the affected WORLD CORE module;
7. required action, owner and evidence;
8. contract/document impact;
9. uncertainty and mandatory counsel review where needed.

If the legal source or facts are missing, answer `not verified` and ask for the minimum missing facts. Never fabricate an article number, permit, legal conclusion or official source.

## Online connector design (prepare now; activate later)

Use adapters for e-Sbírka/e-Legislativa, EUR-Lex, and official regulator sites. Store immutable source snapshots and hashes, detect amendments, compare versions, create review tasks, and publish updates only after validation. External access must be opt-in and must not be required for local-first core operation.

## Current implementation boundary

This directory is a **seed inventory and schema**, not an exhaustive codification of all Czech law. Before production use, complete the source-by-source inventory, verify consolidated texts effective on 2027-01-01, map every relevant obligation, and obtain Czech/EU legal review.
