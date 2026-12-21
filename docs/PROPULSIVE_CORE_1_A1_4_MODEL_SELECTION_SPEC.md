# CORE 1 — A1.4 Model Selection
**Status:** Functional specification / implementation pending verification  
**Branch:** `feature/asia-world-core-x`  
**Parent:** A1 — AI ORCHESTRATOR TECHNOLOGY  
**Purpose:** Define the complete user-facing configuration path for selecting and configuring an AI model.

## 1. User interaction contract

Every selectable row is an active navigation item. Clicking it must open its child menu or a detail/settings view. A label, checkbox, or price-only update is not sufficient. The UI must show the current path, preserve selections when navigating backward, validate required fields, and provide a clear next/back action.

Path:
`CORE 1 → A1 → A1.4 Model Selection → provider → model → model settings → routing/fallback → validation → review`.

The interactive demo in chat is not the repository implementation. Repository UI work must implement and test the same behavior.

## 2. A1.4 responsibility

A1.4 selects an eligible model for a task using configured provider connections, model capabilities, user policy, availability, latency, quality requirements and cost limits. It does not own provider credentials, execute arbitrary provider requests, or independently bypass A1 orchestration policy. Secrets belong in the approved secret-management boundary, not in UI state or exported configuration.

## 3. Navigation tree and functional menus

### A1.4.1 Provider selection
Selectable provider types:
- OpenAI
- Anthropic
- Google
- Mistral AI
- DeepSeek
- Local model runtime
- Custom OpenAI-compatible or otherwise explicitly supported endpoint

Provider detail must show: provider name/type, connection method, endpoint region where applicable, authentication method, credential reference (never secret value), connection status, supported API capabilities, data-processing/retention notes where verified, and test-connection action.

Provider entries are catalog definitions, not proof that an account is connected. Provider availability and supported capabilities must be discovered from maintained provider metadata or a verified provider API; do not hardcode a claim that every model is available.

### A1.4.2 Model catalog
After choosing a provider, show only models supported by that provider connection. Each model detail includes:
- provider model identifier and display name;
- version/snapshot where available;
- lifecycle/availability status and last verification time;
- supported modalities and input/output formats;
- context window and maximum output, when documented;
- tool/function calling, structured output, streaming and other capability flags;
- regional or deployment constraints where applicable;
- source and verification state for each catalog fact.

Provide search, filters, refresh, and a custom model identifier path when supported. Distinguish provider-verified metadata from user-entered estimates.

### A1.4.3 Model purpose and capability profile
Allow the user to classify the model for one or more purposes:
- general assistant;
- reasoning and analysis;
- coding;
- classification/extraction;
- vision and image understanding;
- audio/speech;
- embeddings or retrieval;
- translation;
- custom task.

Purpose labels are routing hints, not guarantees of model quality. Capability checks must prevent selecting a model for an unsupported task.

### A1.4.4 Generation and request parameters
Expose only parameters supported by the selected model/API:
- temperature and sampling controls;
- maximum output tokens;
- top-p and other supported sampling options;
- stop sequences;
- response format / JSON schema;
- tool choice and parallel tool-call controls;
- streaming;
- timeout and cancellation policy.

For every parameter show its meaning, allowed range, default, provider/model support, validation and effective value. Do not display unsupported controls as active. Do not assume identical semantics across providers.

### A1.4.5 Selection policy
Offer:
- fixed model;
- automatic capability-based selection;
- cost-priority;
- latency-priority;
- quality-priority;
- policy-constrained selection;
- user-defined weighted policy.

For weighted policy, configure weights and hard limits separately. Hard limits must not be overridden by weights. Show the reason for each selection decision.

### A1.4.6 Context and data handling
Configure the permitted context source, maximum context budget, truncation/summarization strategy, data classification eligibility, and whether a provider may receive the data. The selection screen must display relevant data-handling restrictions and block incompatible provider/model choices. Actual context assembly remains under the context-management component.

### A1.4.7 Fallback and retry
Configure optional fallback model(s), ordered priority, retry count, eligible failure classes, timeout threshold, cooldown and circuit-breaker behavior. Prevent retry loops and enforce task-level cost and time budgets. Fallback must re-run policy and capability checks.

### A1.4.8 Cost and usage limits
Display verified provider price references and their effective date/currency where available. Estimate input/output cost only when token rates and usage estimates are known; label estimates. Configure per-request, per-user, per-agent and workspace budgets, warning thresholds, and hard-stop behavior. Include non-token charges where applicable. Never invent prices.

### A1.4.9 Performance and quality preferences
Configure latency target, availability preference, quality profile, and optional evaluation profile. Show observed metrics only when backed by telemetry and sufficient sample size; distinguish measured values from provider claims and user estimates.

### A1.4.10 Access and policy
Configure which users, roles, agents and workspaces may use the model. Enforce provider allowlists, data-classification restrictions, geography constraints and budget permissions. A1.4 cannot grant permissions that the security/governance components deny.

### A1.4.11 Test and validation
Provide:
- connection test without exposing credentials;
- capability compatibility validation;
- parameter validation;
- policy and permission validation;
- optional controlled test request with explicit user approval;
- clear diagnostic result and correlation ID.

A successful connection test is not proof of model quality or production readiness.

### A1.4.12 Review and activation
Show a complete summary: provider, model ID/version, capabilities, effective parameters, selection policy, fallback chain, data constraints, access scope, budget limits, verification status and unresolved warnings. Actions: save draft, activate, duplicate configuration, export non-secret configuration, or cancel. Activation must be an explicit action and must pass validation.

## 4. Data contract (conceptual)

A model-selection configuration should contain:
- stable configuration ID and schema version;
- provider reference and credential reference (not secret material);
- model identifier and version;
- capability snapshot and provenance;
- supported parameter values;
- selection policy and hard constraints;
- context/data policy references;
- fallback chain and retry policy;
- cost budget and price-source metadata;
- access policy reference;
- status, created/updated timestamps and actor;
- validation results and audit correlation.

Secrets, raw credentials and private keys must never be included in exported configuration, logs, screenshots or Git commits.

## 5. Lifecycle

`draft → validated → active → suspended/deprecated`.

Changes to an active configuration create a new version or revision. Rollback must identify the previous version and record who initiated it. A provider/model becoming unavailable must not silently change the active model; it must follow the configured fallback policy and record the reason.

## 6. Error states

Handle at least: provider not connected, credential reference invalid, model unavailable, unsupported capability, invalid parameter, policy denied, data residency conflict, budget exceeded, timeout, rate limit, provider outage, invalid response, and catalog metadata stale. Each error must have a stable code, safe user-facing explanation, diagnostic correlation ID, and permitted recovery action.

## 7. Monitoring and audit

Record configuration version, selected provider/model, selection reason, capability/policy decision, latency, token/usage metrics where available, cost source, fallback event and outcome. Do not log secrets or unrestricted sensitive prompts. Respect configured retention and data-classification policies.

## 8. Pricing presentation

Separate:
1. CORE 1 configuration/setup price;
2. recurring platform/service price;
3. variable provider consumption;
4. optional managed connection or support service.

Provider consumption is calculated from verified current provider rates and actual measured usage. If rates are unavailable or stale, show “price not verified” rather than a fabricated amount. Currency conversion must use a dated exchange-rate source.

## 9. UI acceptance criteria

- Clicking A1.4 opens A1.4.1 provider selection.
- Clicking a provider opens its connection/catalog detail.
- Choosing a provider opens A1.4.2 with the appropriate model catalog.
- Clicking a model opens its capability and parameter settings.
- Every child row opens a meaningful next view or detail.
- Back navigation preserves all prior selections.
- Unsupported parameters are hidden or disabled with an explanation.
- Validation errors identify the exact field and recovery path.
- Review displays the full configuration and separates verified facts from estimates.
- Export excludes secrets.
- UI interaction tests cover each navigation edge, validation, back navigation and state persistence.
- No GitHub Actions workflow is required or should be triggered for this work.

## 10. Implementation status

This document records the agreed specification. It does not claim that the A1.4 frontend, provider connections, live model discovery, billing, tests or runtime integration have been implemented. Those require repository code and local verification evidence.
