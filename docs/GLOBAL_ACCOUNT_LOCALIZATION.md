# Global account localization and market preferences

## Account fields

Each authenticated account may save:
- a BCP 47 language tag (for example `cs-CZ` or `en`);
- an ISO 3166-1 alpha-2 country preference;
- a three-letter display-currency code (format checked; authoritative ISO 4217 membership is not yet validated);
- an IANA timezone;
- a customer entry type: consumer, entrepreneur, family, student, company, provider or creator.

The defaults are `en`, no country, no display currency, `UTC` and `consumer`. The system does not infer a user's country from IP address or device location. Language tags are syntax-validated preferences; the current UI does not yet guarantee translated coverage for every tag.

## API

- `POST /auth/register` accepts optional language, country, display-currency, timezone and customer-type preferences as part of onboarding.
- `GET /auth/preferences`
- `PATCH /auth/preferences`
- `GET /auth/preferences/options`

All endpoints require an authenticated account session. Preferences are stored per user and are not shared across accounts.

## Market safety boundary

The bundled 249-entry ISO 3166-1 catalogue is country/territory reference data. Entries are not automatically treated as 195 active commercial markets. Country and currency preferences are display settings only:
- selecting a country does not enable sales there;
- selecting a currency does not activate payments or a payment processor;
- the jurisdiction registry remains unverified until separately reviewed;
- tax, legal, payment and data-residency capability states remain separate from the user's preference.

A country profile must be independently sourced, reviewed and activated before the platform can claim that a market capability is available.

## Timezone data

The project includes the Python `tzdata` package so IANA timezone validation is available on Android, Windows and Linux even where the host operating system has no timezone database.
