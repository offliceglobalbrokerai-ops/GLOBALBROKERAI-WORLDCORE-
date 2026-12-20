# Country-by-country commercial goals

Status: offline planning prototype only. The business target is 50 verified paying customers in the first month of each launched country. This is a target, not a guarantee or forecast.

## Country configuration
Each country must have a reviewed record with: ISO 3166-1 alpha-2 country code; currency; supported languages; product availability; lawful sales and payment status; support readiness; local price book; target paying customers; expected subscription mix; estimated monthly operating costs; plugin marketplace transaction volume and commission; WORLD EARNING transaction volume and commission; and evidence of regulatory review. Do not assume all countries are approved just because a country code exists.

The pure calculation module `worldcore/country_profit_targets.py` accepts explicit country and currency codes, a paying customer target, subscription price, marketplace transaction volumes and rates, and estimated monthly costs. It returns gross scenario revenue and a pre-tax operating result. It does not contact providers, collect customer data, make payments or guarantee profit. Country/currency codes are syntax checked only, not checked against live registries.

## Illustrative country templates (not live prices)
- China CN / CNY: Simplified Chinese; check data, payment and local operating requirements.
- Japan JP / JPY: Japanese localization; verify consumer terms and local tax rules.
- Singapore SG / SGD: English-first; verify local payment and privacy requirements.
- Russia RU / RUB: Russian localization; legal, sanctions, export-control and provider-availability review required before enabling sales.
- Czechia CZ / CZK: Czech language; Czech business and tax setup.
- Germany DE / EUR: German localization; EU consumer, VAT and privacy review.
- United States US / USD: English-first; verify state-specific tax and business requirements.
- South Africa ZA / ZAR: English-first with further local language research; review local payment and privacy rules.

Africa, Asia and Europe are not single legal or payment markets. Create separate records for each country. Do not populate prices or cost estimates with guessed facts.

## Financial logic
Monthly subscription revenue = target paying customers x average price.
Plugin commission revenue = plugin transaction volume x plugin commission rate.
WORLD EARNING commission revenue = order transaction volume x earning commission rate.
Estimated pre-tax operating result = all three revenue lines minus explicitly entered monthly costs. This is not accounting profit; taxes, fees, refunds and other costs not entered are excluded.

## Launch safeguards
- No claim of guaranteed income or guaranteed customer acquisition.
- Do not automatically select paid AI providers or enable live payment endpoints.
- Country-level approval required for legal availability, tax, sanctions, payouts, privacy, customer support and refund policies.
- Customer licences and plugin runtime permissions remain separate.
- Run `pytest -q tests/test_country_profit_targets.py` locally. No GitHub Actions.
- Do not merge the experimental `remove-free-tier` branch until entitlement compatibility is resolved.
