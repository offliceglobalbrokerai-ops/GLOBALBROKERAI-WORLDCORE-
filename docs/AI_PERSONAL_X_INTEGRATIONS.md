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

Run `pytest -q tests/personal` and `ruff check worldcore/personal tests/personal`.
No GitHub Actions workflow is required. This code has not been validated on Android or Windows
and does not establish approval or live API access for any provider.


## Authenticated account API

- `GET /personal/integrations` returns the provider catalogue and per-account local consent state.
- `POST /personal/integrations/{provider_id}/consent` stores only scopes declared by that provider manifest.
- `DELETE /personal/integrations/{provider_id}/consent` revokes local scopes and invalidates pending confirmations for that provider.
- `POST /personal/assistant/plan` parses a command and produces a permission-checked plan. It never accepts a client-supplied `user_confirmed` boolean.
- `POST /personal/assistant/confirm` consumes a short-lived, user-bound, one-time confirmation record and re-checks current scopes.

The consent store contains no OAuth client secrets or access tokens. `connection_status` remains `not_connected`; granting a local scope is not an OAuth connection or provider approval. Sensitive pending command text is erased when a confirmation is consumed or revoked.

## Execution boundary

The assistant API returns `execution_status=not_executed` even when a plan is authorized. It does not send messages, read calendars, control windows, capture screens, or start music. Those actions require a real provider/native adapter, user-specific connection state, current consent, and an independently tested execution boundary. Screen and app-control permissions default to denied.
