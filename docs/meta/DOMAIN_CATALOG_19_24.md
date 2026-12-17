# Domain Catalogue — META-001.19 to META-001.24

**ID:** META-CATALOG-19-24  
**Version:** 1.0.0  
**Status:** Proposed domains; no implementation implied

This document consolidates the six later product-domain proposals. The earlier component sequence numbers 320–499 are provisional references and require registry reconciliation.

## META-001.19 — Global Marketplace & Digital Economy

**Purpose:** discovery and workflow management for products, services, software, digital goods, professional services and commercial offers.

**Capabilities:**
- seller and buyer profiles;
- product/service/digital listing catalogues;
- listing validation and publication lifecycle;
- marketplace search and recommendation;
- supplier discovery and demand matching;
- quote, order and contract workflow;
- transaction status and dispute workflow;
- commission and marketplace analytics;
- localization and external API.

**Core entities:** Listing, SellerProfile, BuyerProfile, Quote, Order, TransactionReference, Dispute, MarketplacePolicy.

**Rules:** do not store payment-card data in the domain; delegate payment processing to a compliant provider adapter. Keep seller price, platform fees, taxes and total customer cost distinct. Order creation is not proof of payment or delivery. External legal terms require review by the responsible party.

**Proposed API:** `GET /api/v1/marketplace/listings`, `POST /api/v1/marketplace/search`, `POST /api/v1/marketplace/requests`, `POST /api/v1/marketplace/quotes`, `POST /api/v1/marketplace/orders`.

**Events:** `marketplace.listing.published.v1`, `marketplace.quote.created.v1`, `marketplace.order.created.v1`, `marketplace.order.completed.v1`, `marketplace.dispute.opened.v1`.

**Acceptance criteria:** tenant-scoped listing access; invalid listings rejected; fee breakdown visible; duplicate order submission idempotent; order status transitions audited; disputes retain evidence references.

## META-001.20 — World Knowledge & Learning

**Purpose:** learning paths, courses, lessons, exercises, assessments, tutors and evidence-backed skill records.

**Capabilities:**
- learner profile and goals;
- skill taxonomy and baseline assessment;
- adaptive learning-path generation;
- course and lesson management;
- content provenance and licensing;
- AI tutor and explanations;
- practical exercises and assessments;
- progress tracking;
- expert teaching marketplace;
- certificate and credential references;
- accessibility and localization.

**Core entities:** LearningProfile, LearningGoal, Skill, LearningPath, Course, Lesson, Exercise, Assessment, CredentialReference.

**Rules:** distinguish platform-issued completion records from externally accredited qualifications. Preserve content author, license, source and revision. AI-generated explanations must be labeled and checked for high-impact educational claims. Do not infer a verified skill solely from course attendance.

**Proposed API:** `POST /api/v1/learning/goals`, `POST /api/v1/learning/paths`, `GET /api/v1/learning/courses`, `POST /api/v1/learning/assessments`, `GET /api/v1/learning/progress`.

**Events:** `learning.goal.created.v1`, `learning.path.generated.v1`, `learning.assessment.completed.v1`, `learning.skill.verified.v1`.

**Acceptance criteria:** user can inspect and edit learning goals; progress is reproducible from recorded activity; licensed content cannot be redistributed outside its grant; credentials show issuer and verification scope.

## META-001.21 — Global Experience & Personal World

**Purpose:** configurable personal and organizational experience over shared workspace, identity and entitlement services.

**Capabilities:**
- personal-world profile and workspace selection;
- goals, dashboard and navigation configuration;
- module discovery and activation;
- personal projects, documents, learning and communication shortcuts;
- privacy and accessibility center;
- localization and layout preferences;
- export and account-data controls;
- onboarding and feedback.

**Core entities:** ExperienceProfile, WorkspaceContext, DashboardLayout, PreferenceSet, ModuleActivation, PrivacySetting.

**Rules:** personalization never grants authorization. Workspace changes must not implicitly share data. Preferences are user-controlled and versioned. Analytics and external sharing require appropriate consent and policy. Paid module visibility and entitlement are distinct.

**Proposed API:** `GET /api/v1/experience/world`, `GET /api/v1/experience/dashboard`, `PUT /api/v1/experience/preferences`, `POST /api/v1/experience/modules`, `POST /api/v1/experience/export`.

**Events:** `experience.world.created.v1`, `experience.workspace.switched.v1`, `experience.module.activated.v1`, `experience.preferences.updated.v1`.

**Acceptance criteria:** workspace switch enforces data boundaries; unauthorized module activation is rejected server-side; preference changes are reversible; export is scoped to the requesting user and policy.

## META-001.22 — Global Communication & Media

**Purpose:** conversations, team channels, meetings, voice/video adapters, translation, transcription and communication-to-work workflows.

**Capabilities:**
- direct and group messaging;
- business and team channels;
- message delivery and search;
- meeting scheduling;
- optional voice/video provider adapters;
- speech recognition and synthesis adapters;
- translation with source text retained;
- transcription and meeting summaries;
- media asset references;
- support and communication automation;
- moderation, retention and analytics.

**Core entities:** Conversation, Participant, Message, Channel, Meeting, MediaAssetReference, Transcript, CommunicationConsent.

**Rules:** message confidentiality follows workspace policy. Recording/transcription requires appropriate consent and retention rules. Encryption claims must match actual cryptographic implementation. Translation must not silently replace the source. Never claim end-to-end encryption unless the protocol and key management genuinely provide it.

**Proposed API:** `POST /api/v1/communication/conversations`, `POST /api/v1/communication/messages`, `POST /api/v1/communication/translate`, `POST /api/v1/communication/meetings`, `GET /api/v1/communication/search`.

**Events:** `communication.message.delivered.v1`, `communication.meeting.completed.v1`, `communication.transcript.created.v1`, `communication.action.proposed.v1`.

**Acceptance criteria:** participant access is checked on every read; retention expiry is enforced; recording consent is recorded; duplicate delivery is handled; summaries link to source transcript and time range.

## META-001.23 — World Research & Innovation

**Purpose:** evidence-based research workflows, experiment tracking, technology assessment, reproducibility and innovation collaboration.

**Capabilities:**
- research project and question management;
- source and publication discovery adapters;
- literature review and evidence registry;
- hypothesis and protocol tracking;
- datasets and validation;
- statistical analysis and simulation adapters;
- technology and patent discovery adapters;
- research teams and funding discovery;
- publication and reproducibility records;
- ethics and compliance workflow.

**Core entities:** ResearchProject, ResearchQuestion, Hypothesis, SourceRecord, EvidenceRecord, Experiment, DatasetReference, ResultRecord, EthicsReview.

**Rules:** a generated synthesis is not an experiment or discovery. Preserve source, retrieval date, method, dataset version and limitations. Do not represent patent search as legal freedom-to-operate advice. Research involving people or sensitive data requires the relevant ethics and legal review before execution.

**Proposed API:** `POST /api/v1/research/projects`, `POST /api/v1/research/questions`, `POST /api/v1/research/literature-review`, `POST /api/v1/research/experiments`, `POST /api/v1/research/datasets/validate`.

**Events:** `research.project.created.v1`, `research.evidence.registered.v1`, `research.experiment.completed.v1`, `research.result.reviewed.v1`.

**Acceptance criteria:** evidence retains provenance; conflicting results remain visible; datasets are versioned; protocol and analysis metadata are retained; result verification requires evidence and reviewer identity.

## META-001.24 — Global Opportunity & Career

**Purpose:** discover and manage jobs, freelance work, grants, tenders, partnerships, research opportunities and career paths.

**Capabilities:**
- source registry and opportunity discovery;
- classification and freshness validation;
- skills and career profiles;
- job and freelance matching;
- business, grant and tender discovery;
- eligibility assessment;
- application preparation and tracking;
- deadlines and alerts;
- opportunity risk/value analysis;
- outcome tracking and analytics.

**Core entities:** Opportunity, OpportunitySource, CareerProfile, SkillProfile, EligibilityAssessment, Application, Deadline, OutcomeRecord.

**Rules:** show source and last-checked time. Never claim an opportunity is open without current evidence. Matching scores are explainable and do not guarantee selection. Application submission requires user approval. Investment-related opportunities must not be presented as personalized investment advice.

**Proposed API:** `POST /api/v1/opportunities/search`, `POST /api/v1/opportunities/match`, `POST /api/v1/opportunities/assess`, `POST /api/v1/opportunities/applications`, `GET /api/v1/opportunities/deadlines`.

**Events:** `opportunity.discovered.v1`, `opportunity.matched.v1`, `opportunity.application.created.v1`, `opportunity.outcome.recorded.v1`.

**Acceptance criteria:** stale opportunities are flagged; matching criteria are inspectable; eligibility uncertainty is explicit; submissions require confirmation; source failures are visible.

## Shared domain integration

All six domains use shared identity, authorization, tenant/workspace context, data governance, audit, usage metering and API versioning. Cross-domain workflows are coordinated by META-002 and META-005. Domain services remain owners of their business rules and records.

## Provisional catalogue references

The historical conversational sequence allocated 30 proposed component labels to each domain (320–499). This is not a verified unique-component count. A canonical registry must reconcile these labels with earlier META-001 entries and with existing repository code before implementation tickets are created.
