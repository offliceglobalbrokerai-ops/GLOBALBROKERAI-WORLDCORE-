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
does not itself populate states, provinces, autonomous regions or other
subnational jurisdictions. The loader supports a separate ISO 3166-2 JSON
snapshot through the --subdivisions option. Each subdivision code must carry
its country prefix, and the parent country profile must already exist.
Subdivision records are also seeded as unverified and must be reconciled
against official national sources before activation.

The source reference is the official ISO Country Codes page:
https://www.iso.org/iso-3166-country-codes.html. ISO describes alpha-2 as the
general-purpose country code and explains that subdivision codes are a separate
part of the standard. The snapshot's names and current status must be reconciled
against the latest official source before production use.

Run the country loader explicitly with `worldcore-seed-jurisdictions --database data/worldcore.db`.
When a separately sourced ISO 3166-2 JSON snapshot is available, pass
`--subdivisions path/to/subdivisions.json` in the same command.
The command writes to the selected local SQLite database only when invoked;
importing the module does not mutate data. The loader skips existing country
profiles and never overwrites a profile. The JSON snapshot is included as
package data in built distributions.
