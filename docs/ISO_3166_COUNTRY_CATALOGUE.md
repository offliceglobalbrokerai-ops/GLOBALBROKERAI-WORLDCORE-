# ISO 3166-1 Country Reference Snapshot

The repository includes `worldcore/data/jurisdictions/iso3166_1.json`, a 249-entry alpha-2
reference snapshot, and `worldcore/jurisdiction_catalog.py`, an idempotent loader
that creates version-1 country-level profiles in the jurisdiction registry.

The snapshot is a reference dataset, not a legal or commercial configuration.
Every seeded profile is `unverified`; locale lists and currencies are intentionally
not guessed. Sales, payment and data-residency capabilities remain `unknown`,
and tax remains `not_configured`. No country is thereby approved for sale or
payment processing.

ISO 3166 distinguishes country/area identifiers (Part 1) from subdivision
identifiers (Part 2) and formerly used identifiers (Part 3). The country list
does not populate states, provinces, autonomous regions or other subnational
jurisdictions. Those must be imported as separate, source-backed profiles using
the country prefix and local authoritative references.

The source reference is the official ISO Country Codes page:
https://www.iso.org/iso-3166-country-codes.html. ISO describes alpha-2 as the
general-purpose country code and explains that subdivision codes are a separate
part of the standard. The snapshot's names and current status must be reconciled
against the latest official source before production use.

Run the loader explicitly with `worldcore-seed-jurisdictions --database data/worldcore.db`.
The command writes to the selected local SQLite database only when invoked;
importing the module does not mutate data. The loader skips existing country
profiles and never overwrites a profile. The JSON snapshot is included as
package data in built distributions.
