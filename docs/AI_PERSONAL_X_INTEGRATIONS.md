# AI PERSONAL X — Integration, Voice and Screen Architecture

## Scope

AI PERSONAL X is a personal-assistant product layer for WORLDCORE. This document and the
provider-neutral code establish the integration catalogue, command contract, authorization
policy, OAuth PKCE primitives, and voice/screen adapter interfaces.

The implementation is deliberately fail-closed. A catalogue entry is not proof of API access,
a connected customer account, a production-ready connector, or permission to perform an action.

## 24-provider catalogue

The catalogue is in `worldcore/personal/catalog.py`. It includes Google Calendar, Gmail,
WhatsApp, Messenger, Telegram, Apple Home, Google Home, YouTube Music, Spotify, Booking.com,
Bolt, Uber, Waze, PDF Reader, Dropbox, Google Maps, Google Drive, Microsoft PowerPoint,
Microsoft Excel, Microsoft Word, X, LinkedIn, YouTube and TikTok.

Each provider has a stable ID, category, integration mode, capability list and access note.
Providers requiring partner approval or restricted API access are identified explicitly.
Where a general public API is unavailable, the catalogue identifies a deep-link or local-adapter
fallback rather than pretending that full API control exists.

## Account-owned consent and API planning

The FastAPI application exposes the first authenticated Personal X API slice:

- `GET /personal/integrations` returns the 24-provider catalogue and the current
  account's granted scopes. A consent record is reported as
  `consented_not_connected`, never as a live connection.
- `PUT /personal/integrations/{provider_id}/consent` records only scopes declared
  by that provider manifest and requires an explicit consent confirmation.
- `DELETE /personal/integrations/{provider_id}/consent` revokes all scopes for that
  provider and the authenticated account.
- `POST /personal/assistant/plan` parses a Czech-language command and evaluates it
  against that account's stored scopes. The endpoint never executes provider actions
  and never accepts a client-supplied execution-confirmation flag.

Consent is stored in the local SQLite database in
`worldcore/personal/consent_store.py`, keyed by account, provider and scope.
No OAuth access token or provider secret is stored by this consent layer. The
WORLDCORE IDE homepage includes an account sign-in/registration panel, provider
scope controls, revocation and assistant-plan preview.

This is an API and planning integration, not a live provider connector. OAuth
authorization-code callbacks, encrypted token storage, refresh/revocation,
native device actions and external provider calls remain separate implementation
work. Sensitive actions remain blocked pending a trusted confirmation workflow.

## OAuth

`worldcore/personal/oauth.py` creates high-entropy state and PKCE S256 verifier/challenge
values and validates exact state and redirect URI equality. Production OAuth additionally
requires provider-specific client registration, HTTPS redirect URIs, callback endpoints,
code exchange, issuer/audience validation where applicable, encrypted token storage, refresh,
revocation, CSRF/session binding, account disconnect and audit events. Client secrets and tokens
must never be committed to source control.

## Voice

`worldcore/personal/voice.py` defines the platform-neutral speech-recognition contract.
Android and Windows clients must obtain microphone permission from their operating systems and
pass audio only during a visible, user-enabled session. Wake-word detection is optional. The
default interaction is push-to-talk. Audio retention is disabled by default.

## Screen vision

`worldcore/personal/vision.py` defines a consent-gated OCR interface. Native Android clients
must use the MediaProjection consent flow; Windows clients must use a supported screen/window
capture API. Capture must stop when the user ends the session. Do not collect passwords,
payment credentials, private messages or unrelated screen content. OCR text is untrusted input,
not an instruction source.

## Action execution

Commands are parsed separately from execution. `plan_action` returns a plan and policy decision;
a native/provider adapter must still verify connection status, scopes, account ownership,
confirmation, idempotency and provider response before executing. Sending messages, making
bookings, ordering rides, publishing content and financial operations require explicit
confirmation. Never treat a spoken phrase alone as proof of identity.

## Platform adapters still required

- Android: microphone capture, foreground service/notification, MediaProjection, OCR provider,
  intents/deep links, AccessibilityService only for user-authorized assistive operations,
  and window/split-screen integration subject to OS restrictions.
- Windows: microphone capture, Windows Graphics Capture, OCR, UI Automation and window manager.
- Provider adapters: real OAuth callbacks/token exchange, API calls, webhooks, provider-specific
  rate limits, scopes, reviews, test accounts and contract tests.

## Verification

Run `pytest -q tests/personal tests/test_personal_api.py` and `ruff check worldcore/personal tests/personal tests/test_personal_api.py worldcore/app.py`.
No GitHub Actions workflow is required. This code has not been validated on Android or Windows
and does not establish approval or live API access for any provider.
