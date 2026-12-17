# Free Core and optional Premium features

WORLDCORE follows a permanent local-first Free Core model.

## Free Core guarantee

The Free Core entitlement catalogue is defined in `worldcore/entitlements.py`.
Its baseline is not time-limited and does not require billing, an account with a
payment provider, remote license validation, or a hosted service. Free features
remain enabled independently of Premium availability.

The current catalogue identifies the baseline capabilities: kernel core,
local SQLite persistence, core tasks, local Ollama adapter, IDE dashboard,
basic PICO analytics, intelligence records/graph/discovery, and local CSV
exchange. This catalogue describes product entitlements; it does not claim that
every future capability or production deployment is complete.

## Optional Premium

Premium feature identifiers are listed separately. They are denied by default.
A user cannot grant themselves Premium by sending a tier name or request
parameter. Activation must be implemented later through a trusted server-side
grant mechanism. No payment gateway or remote licensing service is included
in this milestone.

## Enforcement boundary

`is_feature_enabled` is the central policy helper for future feature gates.
Existing Free endpoints are not wrapped in new paywalls by this change.
Unknown feature identifiers are denied. A future billing integration must
never disable or expire the Free Core.

## Verification

Unit tests cover permanent Free access, default-deny Premium, explicit trusted
grants, and unknown feature denial. GitHub Actions is manual-only in this
repository to avoid consuming hosted runner minutes on ordinary commits.
