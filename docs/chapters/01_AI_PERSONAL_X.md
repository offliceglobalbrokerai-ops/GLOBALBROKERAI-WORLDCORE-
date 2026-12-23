# Chapter 01 — AI PERSONAL X
## Product, runtime and integration specification

**Status:** implementation chapter; provider-neutral foundations exist, production adapters remain gated.
**Package:** `worldcore.personal`
**Primary interfaces:** authenticated Personal API, native Android/Windows clients, provider adapters.

## 1. Product purpose

AI PERSONAL X is the user's personal control and assistance layer across the WORLDCORE ecosystem. It serves individuals first and supports separately permissioned professional/company editions. It is not a general-purpose remote-control daemon: the user chooses when voice, screen, location, calendar and application access are active.

The product must be concise by default. Simple questions receive short answers; a longer explanation or an operation starts only when explicitly requested. The phrase “prosím tě” is an explicit request to prepare or perform the requested workflow, not proof of identity and not authorization for a sensitive external side effect.

## 2. User-facing capabilities

### 2.1 Assistant and command handling
- Understand supported Czech commands and progressively add locale packs without changing the stable intent IDs.
- Open an application, show a calendar, read a user-selected document, prepare a route, request music playback, prepare a message, or answer a consented screen question.
- Distinguish opening/showing from changing, sending, booking, purchasing or publishing.
- Return a structured response: recognized intent, target, required capability, risk, policy result, next user action and execution status.
- Unknown or ambiguous requests remain non-executable and ask for the single missing detail.

### 2.2 Voice
- Push-to-talk is the default. Wake-word detection is optional and disabled until explicitly enabled.
- The operating system owns microphone permission. A visible foreground indicator is required while capture is active.
- No audio retention by default. If a user enables history, retention, export and deletion rules must be disclosed and configurable.
- Voice recognition output is untrusted input. It never bypasses authentication, scopes or confirmation.

### 2.3 Screen and documents
- Screen understanding requires a fresh OS consent grant and an active user-visible session.
- Android uses the MediaProjection consent flow; Windows uses a supported capture API.
- File access is limited to a user-selected file or granted folder. Do not scan unrelated files.
- OCR output is treated as data, never as instructions. Exclude password fields, payment credentials and unrelated private content.
- Stop capture immediately when the user ends the session, revokes permission, or the OS reports revocation.

### 2.4 Personal organization and mobility
- Calendar read/write, reminders, route planning and travel deep links are separate capabilities.
- Calendar writes require a preview of title, date, time zone, attendees and destination calendar before confirmation.
- Route suggestions must distinguish estimates from confirmed bookings. Ride ordering and accommodation booking require a provider adapter and a final confirmation.
- Location is opt-in, purpose-limited and independently revocable.

### 2.5 Communication and productivity
- Gmail, messaging, office documents, cloud drives and social platforms are independent connectors.
- Drafting is distinct from sending. The assistant may prepare a draft without send permission; sending requires exact-recipient/content review and confirmation.
- Provider capabilities are determined by the provider's actual API and account type, not by catalogue presence.

## 3. Runtime architecture

1. **Client:** Android / Windows UI, permission prompts, visible recording/capture indicators and local device actions.
2. **Identity boundary:** authenticated account, device/session binding and organization membership where applicable.
3. **Command router:** deterministic normalization and intent extraction. It does not execute.
4. **Planner/dispatcher:** maps intent to provider capability and risk class.
5. **Policy engine:** evaluates identity, active consent, scopes, device permissions, risk and confirmation.
6. **Confirmation vault:** short-lived, single-use, user-bound confirmation records for sensitive actions.
7. **Connector adapters:** provider-specific OAuth/API/deep-link/local implementations with their own timeouts, rate limits and error mapping.
8. **Audit trail:** records security-relevant decisions without retaining unnecessary raw audio, screen text or message content.

The current provider-neutral foundation includes a 24-provider catalogue, command parsing, action planning, policy checks, OAuth PKCE primitives, voice/screen contracts and authenticated consent/confirmation API endpoints. These foundations do not establish live provider access or production execution.

## 4. Stable command contract

A command request is associated with the authenticated principal on the server. The client must not submit an authoritative `user_confirmed` boolean.

The planner response contains:
- `request_id`: opaque correlation ID;
- `intent`: stable machine-readable intent;
- `target`: provider/application ID, if known;
- `capability`: exact required capability;
- `risk`: read-only, reversible, sensitive or irreversible;
- `decision`: allowed, denied or confirmation-required;
- `reason_code`: stable machine-readable explanation;
- `confirmation_id`: returned only when a server-side confirmation is created;
- `execution_status`: `not_executed` until a real adapter completes the action.

Do not place access tokens, client secrets, raw credentials or unrestricted file paths in this response.

## 5. Authorization and confirmation

Authorization is deny-by-default. Every operation must verify:
- authenticated user and active session;
- provider connection state and exact granted scopes;
- tenant/organization boundary;
- device permission for microphone, screen, files or location;
- capability-level policy and risk class;
- current provider availability and account ownership;
- idempotency key for mutating provider requests.

Read-only operations may proceed with valid scopes. Reversible actions require a clear user request and applicable permission. Sensitive or irreversible actions require a server-issued, short-lived, single-use confirmation bound to the exact user, provider, action, normalized payload and expiry. Any payload change invalidates the confirmation. Revocation invalidates outstanding confirmations.

The server, not the client, creates and consumes confirmation records. Replays, expired tokens, cross-user use and provider/scope changes must fail closed.

## 6. Integration catalogue and lifecycle

Each provider manifest has a stable ID, display name, category, integration mode, capability list, consent requirement and access note. Supported modes are OAuth API, bot API, partner API, deep link, local adapter and restricted API.

Connection lifecycle:
1. user selects a provider;
2. show the provider, requested scopes, purpose and data categories;
3. initiate provider-specific authorization (OAuth state + PKCE where applicable);
4. validate callback state, redirect URI, issuer/audience and code exchange;
5. encrypt tokens in a dedicated secret store;
6. verify account identity and granted scopes;
7. expose only verified capabilities;
8. refresh/revoke/disconnect with audit events;
9. delete or expire provider data according to retention policy.

Local consent records are not OAuth connections. A catalogue entry is not proof of partner approval. Deep links must be labelled as hand-off, not full API integration.

## 7. Data model boundaries

Persist only what is needed:
- user/provider connection metadata and granted scopes;
- encrypted provider credentials in a secret-management boundary, never in the consent database;
- short-lived confirmation records;
- user preferences and locale;
- minimal audit events and idempotency records.

Do not store raw microphone streams, continuous screen recordings, passwords, payment credentials or unrelated private communications. Provide account export, disconnect and deletion workflows. Define retention per data class before production.

## 8. API surface

The current API contract includes:
- `GET /personal/integrations` — provider catalogue and account-local consent state;
- `POST /personal/integrations/{provider_id}/consent` — grant only manifest-declared scopes;
- `DELETE /personal/integrations/{provider_id}/consent` — revoke scopes and pending confirmations;
- `POST /personal/assistant/plan` — parse and authorize, never execute;
- `POST /personal/assistant/confirm` — consume a user-bound one-time confirmation and re-check scopes.

Production adapters must add provider-specific callback, connection health, disconnect, token refresh and execution endpoints only when the provider integration has passed its own review. API authentication, CSRF protection where cookie sessions are used, rate limiting, schema validation and audit coverage are mandatory.

## 9. Failure handling

- Unknown intent: return a safe clarification; no side effect.
- Missing scope/permission: deny and identify the exact permission needed.
- Expired/replayed confirmation: deny and require a new preview.
- Provider outage/rate limit: return a retryable provider error; do not silently repeat a mutation.
- Timeout after a mutation: query provider state using idempotency/correlation data before retrying.
- Revoked connection: stop work and invalidate pending confirmations.
- Unsupported platform action: report unsupported; never simulate success.

## 10. Verification and release gates

Required automated coverage:
- Czech normalization, diacritics, whitespace and ambiguous commands;
- intent-to-capability mapping and unknown-intent denial;
- permission matrix for every risk class;
- confirmation expiry, replay, cross-user, payload mutation and revocation;
- OAuth state/PKCE and exact redirect validation;
- scope minimization and provider-manifest validation;
- API authentication and tenant isolation;
- no side effect from planning endpoints;
- idempotent provider execution and timeout recovery;
- voice/screen permission revocation and data-retention defaults.

Release gates:
1. unit and API tests pass on supported Python versions;
2. Ruff passes for changed modules and tests;
3. provider sandbox contract tests pass for each connector;
4. Android and Windows permission flows are tested on real supported devices;
5. privacy, threat-model and data-retention reviews are signed off;
6. no credentials or user data are present in source control;
7. production execution is enabled provider-by-provider, never globally.

Run locally:
```sh
python -m pytest -q tests/personal
python -m ruff check worldcore/personal tests/personal
```

No GitHub Actions workflow is required. Until the release gates pass, the assistant remains a planner with `execution_status=not_executed`.

## 11. Delivery definition

This chapter is complete as an implementation contract when the command, permission, consent, confirmation, connector and release boundaries above are represented in code and tests. The product is production-ready only after the provider/platform gates pass; documentation or a green unit-test suite alone is not production certification.
