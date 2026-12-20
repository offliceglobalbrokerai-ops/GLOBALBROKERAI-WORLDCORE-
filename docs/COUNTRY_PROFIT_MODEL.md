# GLOBALBROKERAI: country profit model

Status: development planning model only. No real transactions, tax determination, currency conversion, or guaranteed profit.

## Inputs per country
- ISO-style two-letter country code and three-letter currency code (syntax only)
- Target paying customers (default 50) and average monthly subscription price in local currency
- Plugin Hub gross transaction volume and platform commission rate (default 15%)
- WORLD EARNING gross transaction volume and platform commission rate (default 5%)
- Assumed refunds, payment fee percentage, fixed fee and number of charged transactions
- AI compute, hosting, support, marketing and other monthly operating costs
- Optional illustrative tax reserve rate; not a substitute for country-specific tax advice

## Calculations
- Subscription revenue = customers * average subscription price.
- Plugin revenue = plugin transaction volume * plugin commission rate.
- Earning revenue = earning transaction volume * earning commission rate.
- Platform gross revenue = sum of these three revenue lines. Marketplace transaction volume itself is NOT platform revenue.
- Estimated refunds = platform gross revenue * assumed refund rate.
- Estimated payment fees = platform gross revenue * fee percentage + transaction count * fixed fee. Real marketplace payment fees may instead be assessed on gross transaction volume, so validate this with the provider before use.
- Operating result before tax = gross revenue - refunds - payment fees - compute - hosting - support - marketing - other costs.
- Illustrative tax reserve = positive operating result * user-entered reserve rate. This is NOT a statutory tax calculation.

## Code
`worldcore/country_profit_portfolio.py` provides `CountryProfitScenario.calculate()` and `country_portfolio()` for multiple countries. It never adds CZK, EUR, JPY and other currencies together; totals are grouped by currency until verified FX rates are provided. All rates and costs are assumptions, not measured data.

## Example
For CZ / CZK, 50 customers at 700 CZK, plugin sales volume 10,000 CZK at 15%, earning orders volume 20,000 CZK at 5%, refunds 2%, payment fees 1% plus 5 CZK for 50 transactions, and 3,000 CZK operating costs: platform gross revenue 37,500 CZK, estimated pre-tax operating result 33,125 CZK. With an illustrative 10% reserve the remainder is 29,812.50 CZK. These are hypothetical inputs only.

## Verification
Run locally: `pytest -q tests/test_country_profit_portfolio.py`. Tests are committed but not confirmed executed. Do not enable GitHub Actions. Do not merge the `remove-free-tier` development branch without resolving its unrelated entitlement compatibility changes.

## Before any country launch
Confirm lawful service availability, payment and payout support, tax/VAT obligations, refund rules, privacy, language and customer support. For Russia and other restricted destinations, obtain sanctions and export-control review. No country is automatically approved by this model.
