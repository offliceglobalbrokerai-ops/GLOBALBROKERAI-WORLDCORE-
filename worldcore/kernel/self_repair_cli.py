"""Command-line entry point for offline Free Core self-repair diagnostics."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from worldcore.kernel.self_repair import SelfRepairEngine, SelfRepairError


def render_markdown(report: dict[str, object]) -> str:
    lines = [
        "## WORLDCORE SELF-REPAIR ENGINE X",
        "",
        "Mode: offline diagnostic planning; no files or commands are modified.",
        "",
    ]
    plans = report.get("plans", [])
    for index, plan in enumerate(plans, start=1):
        if not isinstance(plan, dict):
            continue
        lines.extend([
            f"### {index}. {plan.get('category', 'unknown')} — {plan.get('severity', 'unknown')}",
            f"- Status: `{plan.get('status', 'unknown')}`",
            f"- Fingerprint: `{plan.get('fingerprint', '')}`",
            f"- {plan.get('summary', 'No summary')}",
            "- Proposed steps:",
        ])
        for step in plan.get("proposed_steps", []):
            lines.append(f"  - {step}")
        lines.append("")
    lines.extend(["Human approval required: **yes**", "Automatic changes: **disabled**", ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Path to captured diagnostic text")
    parser.add_argument("--output", help="Optional path for machine-readable JSON report")
    args = parser.parse_args(argv)

    try:
        diagnostic_text = Path(args.input).read_text(encoding="utf-8")
        report = SelfRepairEngine().report(diagnostic_text)
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.output:
            Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        sys.stdout.write(render_markdown(report))
        return 0
    except (OSError, UnicodeError, SelfRepairError) as exc:
        sys.stderr.write(f"self-repair diagnostic failed: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
