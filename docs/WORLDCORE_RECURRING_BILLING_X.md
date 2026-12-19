# WORLDCORE Recurring Billing X

Implements SQLite subscription state and verified-provider-event recording:
pending_payment, active, past_due and canceled states; approved active monthly/yearly
price lookup; amount/currency matching; unique provider event IDs; replay-safe
duplicate delivery; immediate or period-end cancellation request.

Security boundary: this module does not verify webhook signatures, charge cards,
store card data, create invoices, calculate renewal dates, execute scheduled
cancellation, retry collections, process refunds/chargebacks, or reconcile settlement.
The caller MUST verify provider signature, account and live/test environment before
record_provider_event. Caller supplies the verified next period boundary.

Production still requires provider adapter, signed webhook verification, durable
event inbox/outbox, renewal scheduler, settlement reconciliation, tax/invoice
compliance, alerting, backups and production database operations.
