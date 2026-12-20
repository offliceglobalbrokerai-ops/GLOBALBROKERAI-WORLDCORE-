# Country profit scenarios

This is an offline planning tool, not a sales forecast or guarantee. It builds on `worldcore/country_profit_portfolio.py` without altering real payments, customer records or country eligibility.

## Default assumptions (editable in code)

| Scenario | Customer multiplier | Marketplace volume multiplier | Operating cost multiplier | Assumed refund rate |
|---|---:|---:|---:|---:|
| Pessimistic | 0.4 | 0.5 | 1.2 | 8% |
| Base | 1.0 | 1.0 | 1.0 | 2% |
| Optimistic | 1.6 | 1.5 | 0.9 | 1% |

Starting with a target of 50 paying customers, the three scenarios model 20, 50 and 80 customers. They are deliberately illustrative assumptions, not industry statistics, probabilities or verified local-market forecasts. Customer counts and payment transaction counts are rounded to the nearest integer (half up). Subscription price and commission percentages remain as explicitly entered. The payment percentage and fixed transaction fee are not automatically adjusted by scenario, except through their underlying revenue and transaction counts.

## Calculation
Use `compare_country(CountryProfitScenario(...))` for one country or `compare_countries([...])` for a set. Results contain the existing breakdown of subscriptions, platform commissions, refunds, payment fees, operating costs, tax reserve and estimated result. Countries in different currencies are not summed together.

Example with CZ/CZK, 50 customers, 700 CZK per subscription and 1,000 CZK monthly hosting cost, no marketplace volume or payment fees: pessimistic result before tax 11,680 CZK; base 33,300 CZK; optimistic 54,540 CZK. The numbers are hypothetical and exclude any costs not entered.

## Safety and verification
- No network calls, GitHub Actions, paid services or live billing.
- Run `pytest -q tests/test_country_profit_scenarios.py` locally. Tests were committed but have not been executed or independently validated here.
- Do not merge the `remove-free-tier` branch until unrelated entitlement compatibility issues are resolved.
- Country-specific prices, costs, taxes, legal access and payment-provider fees must be verified before commercial use.
