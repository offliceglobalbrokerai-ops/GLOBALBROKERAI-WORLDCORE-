#!/usr/bin/env python3
"""Print or inspect the WORLD CORE programming-language catalogue."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Support direct execution from any working directory without requiring installation.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from worldcore.language_ecosystem import get_language_catalogue, inspect_toolchains


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the catalogue as JSON")
    parser.add_argument("--check", action="store_true", help="inspect local toolchain availability")
    args = parser.parse_args()

    if args.check:
        print(json.dumps(inspect_toolchains(), ensure_ascii=False, indent=2))
    elif args.json:
        print(json.dumps(get_language_catalogue(), ensure_ascii=False, indent=2))
    else:
        for group in get_language_catalogue():
            print(f'\n{group["name"]}')
            for language in group["languages"]:
                print(f'  - {language["name"]}')
        print("\nUse --json for machine-readable output or --check for local toolchain status.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
