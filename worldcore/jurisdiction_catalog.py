"""Load the bundled ISO 3166-1 alpha-2 reference snapshot into the registry."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any
from .jurisdictions import JurisdictionProfile, JurisdictionRegistry

DEFAULT_CATALOG = Path(__file__).resolve().parent / "data" / "jurisdictions" / "iso3166_1.json"

def load_country_catalog(registry: JurisdictionRegistry, catalog_path: str | Path = DEFAULT_CATALOG) -> dict[str, Any]:
    """Idempotently seed country-level reference profiles; never overwrites newer data."""
    payload = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    if payload.get("standard") != "ISO 3166-1 alpha-2" or payload.get("schema_version") != 1:
        raise ValueError("unsupported jurisdiction catalogue format")
    entries = payload.get("entries")
    if not isinstance(entries, list) or len(entries) != payload.get("entry_count"):
        raise ValueError("catalogue entry count mismatch")
    seen: set[str] = set()
    inserted = 0
    skipped = 0
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"code", "name"}:
            raise ValueError("each catalogue entry must contain code and name")
        code, name = item["code"], item["name"]
        if code in seen:
            raise ValueError(f"duplicate country code: {code}")
        seen.add(code)
        if registry.get(code, "COUNTRY") is not None:
            skipped += 1
            continue
        registry.register(JurisdictionProfile(
            country_code=code, jurisdiction_code="COUNTRY", version=1,
            display_name=name, status="unverified",
            sales_status="unknown", payment_status="unknown",
            tax_status="not_configured", data_residency_status="unknown",
            source_reference=payload["source_reference"],
            notes="Seeded from a reference snapshot. Verify current official naming and all jurisdiction-specific rules before activation.",
        ))
        inserted += 1
    return {"catalogue_entries": len(entries), "inserted": inserted, "skipped_existing": skipped,
            "source_reference": payload["source_reference"], "all_profiles_unverified": True}


def main(argv: list[str] | None = None) -> int:
    """Explicit maintenance command; writes only to the selected local database."""
    parser = argparse.ArgumentParser(description="Seed WORLDCORE country jurisdiction metadata")
    parser.add_argument("--database", default="data/worldcore.db", help="SQLite database path")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG), help="ISO alpha-2 JSON snapshot")
    args = parser.parse_args(argv)
    result = load_country_catalog(JurisdictionRegistry(args.database), args.catalog)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
