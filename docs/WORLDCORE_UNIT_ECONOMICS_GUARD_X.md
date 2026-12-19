# WORLDCORE Unit Economics Guard X

## Purpose
Screen proposed commercial prices against known per-sale costs, payment processing
fees and a configurable contribution-margin floor. Return a minimum viable price
and a break-even customer count for the supplied fixed overhead.

## Calculation
All monetary inputs are integer minor units, for one currency and one billing
period. Processor percentage fees are rounded up to the next minor unit.
The minimum price is calculated from listed costs, fixed processor fee,
processor percentage and target contribution margin.

## Guardrails
- The module is deterministic and has no payment-provider integration.
- It does not collect money, activate subscriptions or authorize checkout.
- It does not calculate VAT/sales tax or determine legal tax treatment.
- It excludes refunds, chargebacks, customer acquisition and costs not supplied.
- Break-even volume applies only to the supplied fixed overhead and per-sale
  contribution; it is not a forecast or guarantee of demand.
- Commercial offers must still pass catalogue availability, jurisdiction,
  tax/payment review, and the existing separate price approval workflow.
- Free Core remains free; this module does not add a price to it.

## Integration
Call `evaluate_unit_economics` before an offer is approved for publication.
A false `sellable_by_economics` must block the offer pending repricing or
documented cost-model review. A true result is necessary but not sufficient
for sale approval.
