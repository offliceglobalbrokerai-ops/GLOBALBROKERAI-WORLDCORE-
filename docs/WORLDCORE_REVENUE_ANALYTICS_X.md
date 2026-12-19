# WORLDCORE Revenue Analytics X

## Scope
A deterministic analytics function over caller-supplied commercial events. It
summarizes payments, refunds, direct costs and acquisition costs in one currency
and one half-open reporting period. It reports collected cash-like payment events,
not invoices or accrual-basis recognized revenue.

## Metrics
- Gross collected, refunds and net collected.
- Contribution after supplied direct costs.
- Paying customers, ARPU and blended CAC.
- Optional simplified LTV estimate from ARPU and supplied monthly churn.
- LTV/CAC estimate and per-customer acquisition-cost breakdown.

## Data contract and limits
- Input events must come from a payment provider or reconciled internal ledger;
  this function does not authenticate or verify event signatures.
- Refunds must reference a payment included in the same reporting period input.
  Cross-period refunds need a future ledger-backed reconciliation model.
- LTV is a simplified estimate, not cohort analysis or a forecast.
- Taxes, processor fees, fixed overhead, deferred revenue and chargebacks are
  excluded and must be modelled before treating contribution as profit.
- No payment credentials are stored and no payment is initiated.
- This module does not activate offerings or bypass regional review and pricing approval.

## Next production requirements
Signed provider webhooks, idempotent durable event ingestion, reconciliation,
multi-currency accounting, tax treatment, refund/chargeback lifecycle, audit trail,
and accountant-reviewed revenue recognition.
