"""Command-line entry point for standalone Kernel Core."""
import argparse
import json

from worldcore.kernel_product.service import KernelProduct


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect GLOBALBROKERAI Kernel Core locally.")
    parser.add_argument("command", choices=("status",), nargs="?", default="status")
    parser.parse_args()
    print(json.dumps(KernelProduct().status(), indent=2))


if __name__ == "__main__":
    main()
