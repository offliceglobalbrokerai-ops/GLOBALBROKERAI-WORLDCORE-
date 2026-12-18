# WORLDCORE Intelligence Services

This milestone adds seven local-first service domains backed by the shared SQLite database.

## Domains
1. **DATA CORE** — structured records for companies, suppliers, investors, customers, products, tenders, patents, people and opportunities; each record retains source provenance.
2. **KNOWLEDGE GRAPH** — explicit typed relationships between existing records, with bounded direct-neighbor and second-degree analysis. Indirect candidates are labelled as inferred paths, not direct facts.
3. **DISCOVERY ENGINE** — local deterministic relevance ranking across names, tags, descriptions, kinds and source identifiers. Every ranked result exposes a score and matched-field explanation; all query terms must match.
4. **MATCHING ENGINE** — deterministic weighted similarity across tags, categories, industries, capabilities, regions and description keywords. Results include a normalized score, matched fields, matched terms and same-kind signal. This is an explainable baseline matcher, not an ML claim.
5. **AI AGENT NETWORK** — metadata-only agent registry. Agents are disabled by default; registration does not execute code.
6. **APPROVAL CENTER** — durable pending/approved/rejected decisions with one-way transitions and decision attribution.
7. **GLOBAL MONITORING** — append-only event history for local market and system signals.

## API
- `POST /intelligence/records`, `GET /intelligence/records`, `GET /intelligence/records/{id}`
- `POST /intelligence/graph/links`, `GET /intelligence/graph/links`
- `GET /intelligence/discover?q=...`, `GET /intelligence/match/{record_id}`
- `POST /intelligence/agents`, `GET /intelligence/agents`, `POST /intelligence/agents/{id}/enable|disable`
- `POST /intelligence/approvals`, `GET /intelligence/approvals`, `POST /intelligence/approvals/{id}/decision`
- `POST /intelligence/events`, `GET /intelligence/events`

All endpoints inherit WORLDCORE bearer-token middleware when tokens are configured. Local SQLite is the default. No external API, hosted service, paid model or plugin code execution is required. Deployments exposed beyond loopback must use the guarded launcher and a strong administrator token.

## Boundaries and next work
Discovery uses a bounded local candidate set and deterministic weighted ranking; it is explainable and does not claim semantic AI. Matching uses explicit tags and remains a deterministic baseline. Monitoring stores events supplied by trusted local callers; it does not crawl external sources. Agent entries are descriptors only and do not run. Approval records gate decisions but do not execute the approved action. Graph analysis is bounded to 500 records/links per request and 200 returned items. Next work: consent-based source connectors, formal migrations, retention controls, stronger role-based controls, semantic retrieval evaluation and UI workflows.


## Opportunity Prediction Engine (heuristic baseline)
- `score_opportunities(limit=50)` ranks global records whose kind is `opportunity`; `score_tenant_opportunities(tenant_id, limit=50)` reads only that tenant's records.
- Version `opportunity-v1` uses explicit numeric attributes on a 0..100 scale: potential (35%), value (30%), urgency (15%) and risk (20%, inverted). Weights are renormalized over available valid signals.
- Each result includes the bounded score, signal completeness (`confidence`), supplied signals, missing signals and an explanation. With no valid signals, score is `null`; incomplete data is not silently treated as zero.
- This is a deterministic local prioritization heuristic, not a trained model, probability estimate, valuation or financial forecast. It performs no external calls and triggers no business action. Tenant scoring is isolated through tenant-scoped record listing.


## Opportunity Intelligence Network
- `analyze_opportunity_network(record_id, limit=50)` combines an opportunity's heuristic score with explicit Knowledge Graph relationships. `analyze_tenant_opportunity_network(tenant_id, record_id, limit=50)` uses only that tenant's records and links.
- Direct parties are records linked directly to the opportunity, with stored relationship and direction. Second-degree records are returned separately as indirect candidates, including the path evidence; they are never represented as confirmed counterparties.
- Results are grouped by record kind (company, supplier, investor, customer, person, product, tender and patent). This is a local graph analysis only: it does not contact parties, create offers or execute transactions.


## Global Opportunity Intelligence recommendations
- `recommend_opportunity_parties(record_id, limit=20)` ranks companies, suppliers, investors, customers, people, products, tenders and patents against an opportunity using the existing weighted matching engine. `recommend_tenant_opportunity_parties(tenant_id, record_id, limit=20)` uses only records and links owned by that tenant.
- Each result includes a 0..100 attribute-similarity score, matched fields and terms, and whether an explicit direct link already exists. Candidates without shared matching evidence are omitted.
- Similarity is not a verified relationship, probability of success or certification of suitability. Recommendations require human review; no outreach, offer or transaction is initiated.


## Opportunity Intelligence API
- `GET /intelligence/opportunities/{record_id}/recommendations?limit=20` returns explainable global counterparty recommendations.
- `GET /intelligence/opportunities/{record_id}/network?limit=50` returns direct parties and separately labelled indirect graph candidates.
- `GET /intelligence/opportunities/scores?limit=50` returns ranked heuristic opportunity scores.
- Organization-scoped recommendations are available at `GET /organizations/{organization_id}/intelligence/opportunities/{record_id}/recommendations?limit=20`. This route resolves the signed-in account and requires viewer access; it reads only that organization's records and links.
- Recommendation and network routes are read-only. They do not contact candidates, create offers or execute transactions.


## Market Signal Intake
- `POST /intelligence/signals` records a market signal with required source name and source reference, signal type, subject, summary, optional observation time and geography, confidence, entities and structured details.
- `GET /intelligence/signals?limit=100` lists the most recent signal events.
- Organization-scoped equivalents are `POST /organizations/{organization_id}/intelligence/signals` and `GET /organizations/{organization_id}/intelligence/signals?limit=100`. They enforce account membership and isolate each organization's event stream.
- Every ingested signal is explicitly labelled `verification_status: unverified`. A source reference is provenance metadata, not proof that the source was fetched or independently validated. This API does not crawl external sources or claim live market coverage.


## Market Signal Triage and Source Diversity
- `GET /intelligence/signals/analysis?limit=500` groups signals by normalized signal type and subject, counts occurrences and distinct submitted source names, and calculates a mean of submitted confidence values where present.
- Organization-scoped analysis is available at `GET /organizations/{organization_id}/intelligence/signals/analysis?limit=500`; it requires viewer access and reads only that organization's signal events.
- Groups with multiple source names are labelled `multi_source_candidate`, not verified. Similar subjects and different source labels do not establish independent sources, truth, or corroboration. All results retain `verification_status: unverified`.


## Market Signal Snapshot Integrity
- Every newly ingested global or tenant market signal receives a SHA-256 fingerprint over its submitted subject and canonical JSON details. The fingerprint excludes its own integrity field and the mutable verification label.
- Inspect a global signal with `GET /intelligence/signals/{event_id}/integrity`; inspect a tenant signal with `GET /organizations/{organization_id}/intelligence/signals/{event_id}/integrity` (viewer permission required).
- The inspection recalculates the digest from the stored snapshot and reports `intact`, `mismatch`, or `fingerprint_missing`. Tenant lookup is scoped in SQL by both tenant and event ID.
- A matching digest only indicates that the stored snapshot matches its recorded fingerprint. It does not establish source authenticity, publisher independence, factual truth, or protection against an administrator who can rewrite both data and fingerprint. External retrieval and signed/immutable audit storage remain future work.


## Source Host Identity for Signal Triage
- New signals record `source_host` when `source_reference` is an absolute HTTP(S) URL with a valid hostname and no embedded credentials. This is parsed locally; ingestion does not fetch the URL or perform DNS/network checks.
- Signal analysis counts distinct exact hostnames, not user-entered source labels. Signals without a parseable host are labelled `source_identity_unresolved` and do not increase the source count.
- Hostname diversity is only a triage hint. Different subdomains or hostnames may share an owner, publisher, or upstream source; this is not proof of independent corroboration. Registrable-domain and publisher-ownership resolution is future work.


## Explicit Publisher Identity
- Market signal intake accepts optional `source_publisher_id` (1–200 characters). It is stored with the signal and included in its SHA-256 snapshot fingerprint.
- During triage, a supplied publisher ID is used as the source identity; otherwise the exact parsed HTTP(S) hostname is used. This avoids counting multiple hosts as separate publishers when the submitter provides the same publisher identifier.
- Publisher IDs are caller-supplied and are not independently validated against a publisher registry. They must not be interpreted as verified legal entities or proof of independent sourcing. A trusted publisher registry and evidence-backed ownership resolution remain future work.


## Publisher Identity Canonicalization and Tenant Parity
- Global and tenant signal intake now normalize explicit publisher IDs by trimming surrounding whitespace and case-folding before storage. Blank or whitespace-only values become `null`.
- Tenant signal records preserve the same publisher identity metadata as global records, so tenant analysis can group known publisher IDs consistently.
- Canonicalization is string normalization only. It does not validate publisher ownership, establish legal identity, or verify independence.


## Managed Publisher Registry
- A persistent SQLite publisher registry stores canonical publisher IDs, names, evidence notes, and explicitly registered hostnames.
- Registry writes use the same global API write-token protection as other global write endpoints; reads are available through the configured read policy.
- Signal intake resolves a hostname only by exact match against an active registry entry. No parent-domain, suffix, DNS, WHOIS, or inferred ownership matching is performed.
- When a registered host matches, its registry publisher ID and canonical name override caller-supplied identity metadata. Otherwise the caller-supplied ID remains explicitly labelled as such, or the exact hostname is used as fallback.
- Registry evidence notes are operator-provided and are not independently validated. Registry matching improves identity consistency; it does not prove the truth of a signal or independence of sources.
- Endpoints: `POST /intelligence/publishers` and `GET /intelligence/publishers`.


## Evidence Provenance
- Global and tenant market-signal APIs expose a read-only provenance view at `/intelligence/signals/{event_id}/provenance` and `/organizations/{organization_id}/intelligence/signals/{event_id}/provenance`.
- The view records the submitted source reference, parsed host, publisher identity and identity method, signal subject/type, observation time, and event recording time.
- A canonical JSON representation receives a SHA-256 evidence fingerprint for stable comparison. Repeated reads of unchanged evidence return the same fingerprint.
- Tenant provenance reads resolve membership and fetch the event using the tenant-scoped store method.
- Provenance is a traceability aid, not source authentication, legal publisher verification, proof that a URL's contents were captured, or proof that a claim is true. Signal verification remains `unverified`.


## Contradiction Intelligence (lexical review candidate)
- `GET /intelligence/signals/conflicts?limit=500` groups global market signals by normalized signal type and subject, then looks for opposing increase/decrease vocabulary in submitted summaries.
- `GET /organizations/{organization_id}/intelligence/signals/conflicts?limit=500` applies the same bounded heuristic to that organization's event stream after viewer access resolution.
- Results preserve both claim summaries, event IDs, publisher/host metadata and observation timestamps. They are labelled `unverified` and are review candidates only.
- The first version uses explicit English and Czech keyword sets. It does not understand negation, units, nuanced context, causality, or time/geography differences. Opposing words therefore do not establish a factual contradiction; absence of a match does not establish agreement.


## Temporal Intelligence
- `GET /intelligence/signals/timeline?limit=500` returns chronological histories grouped by normalized signal type and subject.
- Organization-scoped histories are available at `GET /organizations/{organization_id}/intelligence/signals/timeline?limit=500`; the route resolves viewer membership and reads only tenant events.
- The engine uses ISO-8601 `observed_at`, falling back to the event recording timestamp, and preserves event IDs, summaries and source identity metadata.
- Chronological change is not automatically classified as contradiction or correction. Units, geography, population and reporting windows are not yet reconciled; claims remain unverified.


## Evidence Verification Assessment (completeness only)
- `GET /intelligence/signals/verification-assessment?limit=500` returns a transparent 0–100 evidence-completeness score for each global market signal.
- Organization-scoped assessment is available at `GET /organizations/{organization_id}/intelligence/signals/verification-assessment?limit=500`; it requires viewer access and reads only that organization's signal events.
- The weighted checks are: absolute HTTP(S) source reference (25), parsed hostname (15), exact match to an explicitly registered publisher (15), observation timestamp (15), summary detail of at least 80 characters (15), and intact stored SHA-256 snapshot (15).
- Scores describe metadata completeness only. They are not confidence probabilities, source authentication, corroboration, or factual verification. Every claim remains `unverified`; a human evidence review process is still required.


## Human Evidence Review and Decision History
- Global review endpoints: `POST /intelligence/signals/{event_id}/reviews` and `GET /intelligence/signals/{event_id}/reviews`.
- Organization-scoped equivalents are `POST /organizations/{organization_id}/intelligence/signals/{event_id}/reviews` and `GET /organizations/{organization_id}/intelligence/signals/{event_id}/reviews`; they require member access to submit and viewer access to read.
- Review decisions are append-only: `under_review`, then one of `supported`, `disputed`, or `rejected`. A completed decision can only be reopened as `under_review` before another decision is recorded. Prior decisions are never overwritten.
- Reviewer identity comes from the authenticated account, not the request body. Each entry stores rationale, timestamp, reviewer ID, and linked evidence event IDs.
- Evidence links must point to market-signal events in the same global or tenant scope. Unknown, cross-tenant, duplicate, or self-referential evidence is rejected.
- These are human review labels with recorded rationale, not automatic truth certification. Reviewers remain responsible for assessing source contents and context.


## Predictive Intelligence Engine (numeric trend baseline)
- GET /intelligence/signals/forecast?limit=500&horizon_days=7 produces a deterministic baseline forecast from numeric details.metric_value (or details.value) fields on market signals.
- Organization-scoped forecasting is available at /organizations/{organization_id}/intelligence/signals/forecast?limit=500&horizon_days=7; it requires viewer access and reads only that organization's signal events.
- Series are separated by normalized signal type, subject, geography, and unit. At least three distinct observation timestamps are required; duplicate timestamps are averaged and do not inflate the sample count.
- The first version uses ordinary least-squares linear regression and returns the projected metric, slope, in-sample mean absolute error, observation count, horizon, and a sample-coverage reliability label.
- Reliability labels are not calibrated probabilities. Forecasts are estimates of submitted metrics only, remain unverified, and do not establish causality or predict business success. Sparse, irregular, or biased source data can produce misleading results.
- The engine uses no external service, paid API, hosted model, or automatic transaction/action. Numeric metrics must be supplied by an authorized source or integration; the engine does not scrape the web.


## Anomaly Detection Engine (robust numeric outlier review)
- GET /intelligence/signals/anomalies?limit=500&minimum_history=5&threshold=3.5 scans submitted numeric market-signal metrics for unusual observations.
- Organization-scoped detection is available at /organizations/{organization_id}/intelligence/signals/anomalies with the same parameters; it requires viewer access and reads only that organization's signal events.
- Series are separated by normalized signal type, subject, geography, and unit. Each observation is compared only with earlier distinct timestamps, using a rolling historical median and median absolute deviation (MAD). Multiple reports at one timestamp are averaged.
- Results are labelled review_candidate and unverified. An anomaly means statistically unusual relative to this local history; it does not establish fraud, error, risk, opportunity, or factual truth.
- At least five prior distinct observations are required by default. When historical MAD is zero, any non-identical later value is flagged because a standardized score cannot be calculated.
- The detector does not reconcile seasonality, source reliability, causal context, or measurement changes. Human review is required; no automated action is triggered.


## Unified Global Market Intelligence Brief
- `GET /intelligence/signals/brief?limit=500&horizon_days=7&minimum_history=5&anomaly_threshold=3.5` combines source-diversity analysis, timelines, numeric forecasts, robust anomaly candidates, lexical conflicts, and evidence-completeness assessments into one read-only response.
- The response includes a deterministic review queue. Numeric anomalies and opposing lexical claims are high-priority review candidates; signals with evidence-completeness scores below 50 are normal-priority metadata follow-ups. This is a transparent triage rule, not a calibrated risk score.
- Organization-scoped brief: `GET /organizations/{organization_id}/intelligence/signals/brief` with the same query parameters. It requires viewer access and reads only that organization's event stream.
- The brief does not read or modify human review history, verify source contents, or trigger actions. All results remain unverified; human reviewers retain decision authority.


## Market Signal to Knowledge-Graph Discovery
- The unified brief now includes `components.record_associations`, matching each market signal's subject and explicit entity names against local record names, descriptions, and tags.
- Global matching reads only global records; organization-scoped matching reads only that organization's records.
- Results include deterministic scores, matched terms/fields, match basis, and `association_status=candidate_only`.
- Candidate associations are discovery hints only. They do not create knowledge-graph edges, establish a real-world relationship, or authorize outreach or transactions. A human must review and explicitly create any durable graph link.


## Opportunity Evidence Bundles
- GET /intelligence/opportunities/evidence-bundles?limit=500&per_opportunity_limit=20 assembles signal candidates for each global opportunity record.
- Organization-scoped equivalent: GET /organizations/{organization_id}/intelligence/opportunities/evidence-bundles; it reads only the resolved organization's events and records and requires viewer membership.
- Each candidate includes event ID, deterministic match score and explanation fields, source provenance snapshot, evidence-completeness score/missing fields, anomaly/conflict triage flags, and an explicit candidate_only status.
- Bundles are read-only. They do not create Knowledge Graph edges, verify claims, contact counterparties, or trigger commercial actions. Signals and their source metadata remain unverified.
