"""Command-line entry point for offline CORE 1 contract schema checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .loader import ContractBundle, ContractBundleError, strict_json_load
from .schema_validator import ContractValidationError, validate_contract


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate a CORE 1 contract JSON instance.")
    parser.add_argument("--bundle", required=True, help="Local schemas/propulsive_core_1 directory")
    parser.add_argument("--contract", required=True, help="Contract ID from registry.json")
    parser.add_argument("--input", required=True, help="Path to a UTF-8 JSON instance")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        bundle = ContractBundle(Path(args.bundle))
        instance = strict_json_load(Path(args.input))
        report = validate_contract(bundle, args.contract, instance)
    except (ContractBundleError, ContractValidationError) as exc:
        print(json.dumps({"status": "NOT_VERIFIED", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
