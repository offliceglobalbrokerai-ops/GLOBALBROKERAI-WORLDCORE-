# Free Core and optional Premium features

WORLDCORE follows a permanent local-first Free Core model.

## Free Core guarantee

The Free Core entitlement catalogue is defined in `worldcore/entitlements.py`.
Its baseline is not time-limited and does not require billing, a payment-provider
account, remote licence validation, or a hosted service. Free features remain
available independently of Premium configuration.

The catalogue currently covers kernel core, local SQLite persistence, core tasks,
the local Ollama adapter, IDE dashboard, basic PICO analytics, intelligence
records/graph/discovery, and local CSV exchange. Catalogue membership is a
product entitlement declaration; it does not claim that every future capability
or production deployment is complete.

## Trusted Premium configuration

Optional Premium feature identifiers are listed separately and denied by default.
An operator may configure an explicit comma-separated allowlist in the backend
environment variable `WORLDCORE_PREMIUM_FEATURES`, for example:

```sh
WORLDCORE_PREMIUM_FEATURES=analytics.advanced,workspace.team_collaboration
```

Only identifiers present in `PREMIUM_FEATURES` are accepted. Unknown identifiers
are ignored. The API reads this server-side configuration; no request parameter,
browser state, client-side tier selection, or public endpoint can grant Premium.
Protect deployment environment settings as administrator secrets and restart
or reload the application after changing deployment configuration.

This allowlist is an operator-controlled entitlement switch, not a payment system,
cryptographic licence, signed grant, or customer identity system. Do not expose
it to end users or populate it from untrusted input. There is no billing gateway
or remote licence validation in this milestone.

## Enforcement boundary

`is_feature_enabled` is the central policy helper. The `/entitlements` endpoint
reports the Free catalogue and per-feature Premium configuration state. Existing
Free endpoints are not placed behind paywalls by this work, and the Premium
catalogue is not yet wired into every corresponding service route. Before selling
a Premium module, add and test a server-side gate at each relevant operation,
with authorization and audit logging. Unknown feature identifiers are denied.

A future billing integration must never disable, expire, or degrade the Free Core.
No silent paid-provider fallback is permitted.

## Verification

Unit and API regression tests are committed for the allowlist and public catalogue.
They have not been executed in this milestone. GitHub Actions remains manual-only
to avoid consuming hosted runner minutes on ordinary commits.
