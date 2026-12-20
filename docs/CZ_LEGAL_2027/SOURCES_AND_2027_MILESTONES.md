# Official sources and 2027 milestones — CZ

## Primary legal sources

- Czech e-Sbírka: https://www.e-sbirka.cz/
- Czech e-Legislativa: https://e-legislativa.gov.cz/
- Ministry of the Interior — e-Sbírka/e-Legislativa: https://mv.gov.cz/e-sbirka-a-e-legislativa
- EUR-Lex: https://eur-lex.europa.eu/
- EU AI Act Service Desk timeline: https://ai-act-service-desk.ec.europa.eu/en/ai-act-service-desk/timeline/timeline-implementation-eu-ai-act
- European Commission — Cyber Resilience Act: https://digital-strategy.ec.europa.eu/en/policies/cyber-resilience-act
- Czech Office for Personal Data Protection: https://uoou.gov.cz/
- Czech National Cyber and Information Security Agency: https://nukib.gov.cz/
- Czech National Bank: https://www.cnb.cz/
- Czech Trade Inspection Authority: https://coi.gov.cz/
- Czech Financial Analytical Office: https://fau.gov.cz/

## Known 2027 dates to track

| Date | Instrument / event | Platform relevance | Required handling |
|---|---|---|---|
| 2027-01-01 | Czech consolidated legal texts and amendments effective on this date | All modules, according to subject matter | Load exact consolidated wording and amendment history from e-Sbírka; do not infer scope from a monthly index |
| 2027-01-01 | Act No. 159/2026 Sb. reported as changing distance contracts for financial services | Only if the platform offers or intermediates covered financial services | Verify exact enacted title, provisions, scope and effective date in e-Sbírka; review checkout, pre-contractual information and withdrawal UX |
| 2027-01-15 | Mandatory e-Legislativa use for amendments to Acts, according to Ministry of Interior rollout information | Legal-source ingestion and monitoring | Ensure connector can consume revised legislative workflow/data; do not confuse system rollout with substantive law |
| 2027-08-02 | AI Act Article 6(1) and corresponding obligations application milestone, subject to transitional provisions and current consolidated text | AI systems potentially classified high-risk under Annex I product legislation | Reassess classification, conformity route and transitional provisions |
| 2027-08-02 | Member States' AI regulatory sandbox milestone shown in EU AI Act Service Desk timeline | AI testing and regulatory engagement | Track Czech competent authority and sandbox availability |
| 2027-12-02 | Annex III high-risk AI rules milestone shown in current AI Act Service Desk timeline | AI systems in listed high-risk use cases | Complete use-case-specific classification and compliance work before applicable placement/use |
| 2027-12-11 | Main Cyber Resilience Act obligations apply | Software/products with digital elements where platform is in scope as manufacturer/importer/distributor | Complete product classification, secure development, vulnerability handling, support-period and conformity analysis |

## Important limitations

- The Czech Government's 2027 legislative work plan is a plan of proposed legislative tasks, not enacted law. Track bills separately from enacted statutes.
- The Ministry of the Interior warns that e-Sbírka open-data and REST API structures/identifiers may change during rollout and recommends production integrations after 15 January 2027. Build a replaceable adapter and postpone production API coupling until then.
- For each item, store the exact act number, article/section, consolidated wording, publication date, effective date, transitional provision and official source record.
- Third-party legal databases may help discovery but must not replace the authoritative legal text.
- The 2027 AI Act milestones must be checked against the consolidated regulation and the latest Commission timeline at the time of each legal answer.
