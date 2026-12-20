# Payment provider preparation (no live payments)

Status: DESIGN ONLY. No provider account, API credentials, merchant activation, charging, or production release is required for this stage.

## Constraints
- Development and validation remain local-first. Do not enable or trigger GitHub Actions.
- The platform operator plans to establish a Czech business registration (IČO) in January 2027; do not assume registration or merchant approval already exists.
- No automatic paid API calls or automatic fallback to paid services.
- Do not merge the experimental `remove-free-tier` entitlement change until compatibility and security tests are complete. Existing access must not be accidentally blocked.
- Payment entitlement is not plugin execution authorization. All tenant and sandbox controls remain independently enforced.

## Provider-neutral contract (proposed)
- `create_checkout(account_id, plan_id, currency, idempotency_key) -> checkout_reference`: server-controlled product and amount; never trust client-supplied prices.
- `verify_event(raw_body, headers) -> verified_event`: provider-specific signature validation before parsing or acting on payment state.
- `reconcile_payment(provider_payment_id) -> verified_status`: verify authoritative provider status when required.
- `apply_event(verified_event)`: idempotent transaction to record event and update order/subscription/entitlement states.

## Proposed persistence
- `products`: immutable SKU, version, plan and currency/amount configuration.
- `orders`: account/tenant, SKU, price snapshot, currency, status, timestamps, provider reference.
- `payment_events`: unique `(provider, event_id)`, signature verification outcome, receipt time, processing result; avoid storing secrets and unnecessary personal data.
- `subscriptions`: provider subscription ID, account/tenant, current period, cancellation state.
- `licence_grants`: account/tenant, product, source payment/subscription, start/end, revocation reason and audit record.
- `refunds`: original payment, provider refund ID, amount, currency, status and reconciliation.

## Mandatory security properties
1. Never grant a paid licence on frontend redirect or unverified webhook.
2. Validate provider signature using the raw request body and provider SDK or documented verification procedure.
3. Process duplicate and out-of-order events safely; use unique event IDs and database transactions.
4. Match verified provider payment to server-side order, account, currency, amount and product.
5. Handle failed, pending, refunded, disputed, cancelled and expired states; revoke or adjust entitlements according to an explicit policy.
6. Store credentials only in protected environment/secret storage; do not commit them to Git.
7. Keep audit records and tenant isolation; do not treat a successful payment as a sandbox permission.
8. Disable live payment endpoints until merchant onboarding, legal/tax review, security review and test evidence are complete.

## Offline acceptance tests before integration
- Forged and unsigned webhook rejected.
- Duplicate webhook does not double-grant.
- Out-of-order cancellation/refund does not resurrect access.
- Wrong amount/currency/account/tenant rejected.
- Checkout redirect alone never grants access.
- Payment provider unavailable: safe pending state and retry/reconciliation.
- Secrets absent: live mode refuses to start.
- Existing local development features remain usable as approved; no forced payment for development.

## January onboarding checklist
- Confirm IČO and business identity, merchant eligibility and payout account with the selected provider.
- Review VAT/OSS and cross-border digital-services obligations with a qualified accountant before global sales.
- Select provider(s), verify supported countries/currencies, fees, refunds and dispute processes.
- Configure sandbox credentials outside repository and run end-to-end sandbox tests locally.
- Only then consider production credentials, deployment and limited pilot launch.

Reference documentation: https://<scrubbed-url-domain>/checkout/fulfillment ; https://<scrubbed-url-domain>/webhooks/quickstart ; https://<scrubbed-url-domain>/api/rest/webhooks/rest/ .
