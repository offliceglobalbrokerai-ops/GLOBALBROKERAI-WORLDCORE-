# WORLD CORE X Asia Bridge: separate business line

Status: development-only workflow prototype on `remove-free-tier`. Not production-ready. No actual data exchange, supplier verification, billing, or external API access.

## Value proposition
A B2B intermediary between Czech/EU companies and individual Asian markets, starting with China, Japan and Singapore. Services: verified business inquiries, bilingual supplier discovery, translation, document workflow, evidence-backed regional research, and optional licensed AI training-data brokerage. Never promise access to restricted platforms, guaranteed partner quality or profit.

## Customer journey
1. Tenant creates a case with origin, destination, purpose and category (`trade` or `training_data`).
2. Submit for review with an idempotency key.
3. Human reviewer verifies company identity, counterpart, lawful purpose, sanctions, export controls and explicit approval. For training datasets also verify provenance and rights; for personal data require approved cross-border transfer mechanism.
4. If any required approval is missing, block. No implicit approval or automatic transfer.
5. Approved cases may be marked completed **offline**. This prototype does not send or store actual dataset contents.

## Revenue model (planning only)
- B2B subscriptions for workspace and regional research.
- Clearly disclosed fees for completed supplier introductions or projects, subject to contract and local law.
- Separate licensing or mediation commission for eligible training datasets, only after documented rights and legal review.
- Model each country with existing `country_profit_portfolio.py` and `country_profit_scenarios.py`. Do not treat marketplace GMV as platform revenue.

## Resilience and operational controls
Implemented in pure Python: fail-closed status transitions, duplicate-request idempotency keys, audit event list, simple manual-reset circuit breaker for future provider adapters. NOT implemented: durable DB transaction/outbox, real queue, distributed deduplication, automatic retry/backoff, rate limits, backups, failover, monitoring, health checks, encryption, tenant auth or disaster recovery. Do not claim zero downtime. Future design: PostgreSQL transactional outbox, Redis Streams or RabbitMQ with dead-letter queue, Prometheus metrics, Grafana alerts, restore drills, strict tenant authorization, regional source provenance and contractual data retention.

## Legal gates
EU personal data transfers to third countries require a valid GDPR Chapter V transfer route and other GDPR compliance; EU Commission SCCs are one possible safeguard, not an automatic authorization. Chinese outbound personal information transfers have separate PIPL/CAC requirements. AI training content requires verified licence/copyright and data protection assessment. Sanctions/export-control screening must be performed for both counterparties and services. Keep all transfers disabled until country-specific qualified review.

Official references:
- EU Commission SCCs: https://<scrubbed-url-domain>/law/law-topic/data-protection/international-dimension-data-protection/new-standard-contractual-clauses-questions-and-answers-overview_en
- EU AI Act GPAI obligations: https://<scrubbed-url-domain>/en/factpages/general-purpose-ai-obligations-under-ai-act

## Local verification
`pytest -q tests/test_asia_bridge.py` (not run here). Do not enable GitHub Actions or paid services. Do not merge the `remove-free-tier` branch until existing entitlement changes are tested and reconciled.
