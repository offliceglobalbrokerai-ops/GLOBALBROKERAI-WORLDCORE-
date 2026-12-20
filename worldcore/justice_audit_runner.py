"""Local, metadata-only audit runner for justice.cz open-data pages.

The runner performs read-only GET requests and writes JSONL receipts plus a
summary to a user-selected local directory. It never writes decision texts.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from datetime import date
from typing import Any

from worldcore.justice_archive_receipt import build_page_archive_receipt
from worldcore.justice_raw_archive import persist_raw_response
from worldcore.justice_http_transport import (
    JusticeHttpResponse,
    JusticeTransportError,
    SafeJusticeJsonTransport,
)
from worldcore.justice_opendata_client import (
    JusticeOpenDataError,
    day_page_url,
    extract_records,
    parse_day_catalogue,
    parse_month_catalogue,
    parse_year_catalogue,
)
from worldcore.justice_ingest_batch import canonical_json_sha256


class JusticeAuditRunnerError(RuntimeError):
    """Raised when an audit cannot be completed without guessing source data."""


def audit_day(
    day: Mapping[str, Any],
    *,
    fetch_response: Callable[[str], JusticeHttpResponse],
    batch_id: str,
    max_pages: int = 100_000,
    raw_archive_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], set[str]]:
    """Audit every page for one source day; return receipts and counts only."""
    year = day.get("year")
    month = day.get("month")
    day_text = day.get("day")
    expected = day.get("declared_count")
    if type(year) is not int or type(month) is not int:
        raise JusticeAuditRunnerError("calendar day has invalid year or month")
    if not isinstance(day_text, str) or type(expected) is not int or expected < 0:
        raise JusticeAuditRunnerError("calendar day has invalid date or declared count")
    try:
        parsed_day = date.fromisoformat(day_text)
        if parsed_day.year != year or parsed_day.month != month:
            raise ValueError
        day_number = parsed_day.day
    except (ValueError, IndexError) as exc:
        raise JusticeAuditRunnerError("calendar day is not an ISO date") from exc

    receipts: list[dict[str, Any]] = []
    fingerprints: set[str] = set()
    retrieved = 0
    duplicates = 0
    quarantined = 0
    completed = False
    seen_page_payloads: set[str] = set()

    if type(max_pages) is not int or max_pages < 1:
        raise JusticeAuditRunnerError("max_pages must be a positive integer")

    for page_number in range(max_pages):
        uri = day_page_url(year, month, day_number, page_number)
        response = fetch_response(uri)
        records = extract_records(response.payload)
        page_fingerprint = canonical_json_sha256(response.payload)
        if page_fingerprint in seen_page_payloads:
            raise JusticeAuditRunnerError(
                f"repeated page payload detected for {day_text} at page {page_number}"
            )
        seen_page_payloads.add(page_fingerprint)
        page_receipt = build_page_archive_receipt(
            response,
            batch_id=batch_id,
            page_number=page_number,
            record_count=len(records),
        )
        page_receipt["record_kind"] = "decision_page"
        page_receipt["calendar_date"] = day_text
        if raw_archive_dir is not None:
            archive_result = persist_raw_response(
                response,
                archive_root=raw_archive_dir,
                batch_id=batch_id,
                item_id=f"{day_text}-page-{page_number:06d}",
                record_kind="decision_page",
            )
            page_receipt.update(archive_result)
        receipts.append(page_receipt)
        if not records:
            completed = True
            break
        retrieved += len(records)
        for record in records:
            try:
                fingerprint = canonical_json_sha256(record)
            except ValueError:
                quarantined += 1
                continue
            if fingerprint in fingerprints:
                duplicates += 1
            else:
                fingerprints.add(fingerprint)

    if not completed:
        raise JusticeAuditRunnerError(
            f"pagination limit reached for {day_text}; day is incomplete"
        )

    summary = {
        "date": day_text,
        "expected": expected,
        "retrieved": retrieved,
        "unique_raw_records": len(fingerprints),
        "duplicates_within_day": duplicates,
        "quarantined": quarantined,
        "count_matches_expected": retrieved == expected,
        "pages_including_terminal_empty_page": len(receipts),
        "day_complete": True,
        "pagination_integrity_status": "passed_no_repeated_page_payloads",
        "raw_page_payloads_persisted": raw_archive_dir is not None,
    }
    return receipts, summary, fingerprints


def run_audit(
    *,
    output_dir: Path,
    start_year: int,
    end_year: int,
    max_days: int,
    max_pages_per_day: int,
    transport: SafeJusticeJsonTransport,
    raw_archive_dir: Path | None = None,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Traverse selected years and write local receipt/summary files only."""
    if type(start_year) is not int or type(end_year) is not int or start_year > end_year:
        raise JusticeAuditRunnerError("invalid year range")
    if type(max_days) is not int or max_days < 0:
        raise JusticeAuditRunnerError("max_days must be zero (unlimited) or positive")
    if type(max_pages_per_day) is not int or max_pages_per_day < 1:
        raise JusticeAuditRunnerError("max_pages_per_day must be positive")

    output_dir.mkdir(parents=True, exist_ok=True)
    if batch_id is None:
        batch_id = f"justice-{start_year}-{end_year}-{uuid.uuid4().hex[:12]}"
    if not isinstance(batch_id, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}", batch_id
    ):
        raise JusticeAuditRunnerError("batch_id contains unsafe characters")
    receipts_path = output_dir / f"{batch_id}.receipts.jsonl"
    summary_path = output_dir / f"{batch_id}.summary.json"

    catalogue_receipts: list[dict[str, Any]] = []
    raw_archive_items = 0
    years_response = transport.fetch_response(
        "https://rozhodnuti.justice.cz/api/opendata"
    )
    all_year_rows = parse_year_catalogue(years_response.payload)
    year_receipt = build_page_archive_receipt(
        years_response, batch_id=batch_id, page_number=0,
        record_count=len(all_year_rows),
    )
    if raw_archive_dir is not None:
        year_receipt.update(persist_raw_response(
            years_response, archive_root=raw_archive_dir, batch_id=batch_id,
            item_id="years", record_kind="calendar_catalogue",
        ))
        raw_archive_items += 1
    year_receipt.update({
        "record_kind": "calendar_catalogue",
        "calendar_level": "years",
        "parent": None,
    })
    catalogue_receipts.append(year_receipt)
    year_rows = [
        row for row in all_year_rows
        if start_year <= row["rok"] <= end_year
    ]
    if not year_rows:
        raise JusticeAuditRunnerError("source returned no years in the selected range")

    all_days: list[dict[str, Any]] = []
    for year_row in year_rows:
        year = year_row["rok"]
        months_response = transport.fetch_response(year_row["odkaz"])
        month_rows = parse_month_catalogue(months_response.payload, expected_year=year)
        month_receipt = build_page_archive_receipt(
            months_response, batch_id=batch_id, page_number=0,
            record_count=len(month_rows),
        )
        if raw_archive_dir is not None:
            month_receipt.update(persist_raw_response(
                months_response, archive_root=raw_archive_dir, batch_id=batch_id,
                item_id=f"year-{year}", record_kind="calendar_catalogue",
            ))
            raw_archive_items += 1
        month_receipt.update({
            "record_kind": "calendar_catalogue",
            "calendar_level": "months",
            "parent": {"year": year},
        })
        catalogue_receipts.append(month_receipt)
        for month_row in month_rows:
            month = month_row["mesic"]
            days_response = transport.fetch_response(month_row["odkaz"])
            day_rows = parse_day_catalogue(
                days_response.payload, expected_year=year, expected_month=month
            )
            day_receipt = build_page_archive_receipt(
                days_response, batch_id=batch_id, page_number=0,
                record_count=len(day_rows),
            )
            if raw_archive_dir is not None:
                day_receipt.update(persist_raw_response(
                    days_response, archive_root=raw_archive_dir, batch_id=batch_id,
                    item_id=f"year-{year}-month-{month:02d}",
                    record_kind="calendar_catalogue",
                ))
                raw_archive_items += 1
            day_receipt.update({
                "record_kind": "calendar_catalogue",
                "calendar_level": "days",
                "parent": {"year": year, "month": month},
            })
            catalogue_receipts.append(day_receipt)
            for day_row in day_rows:
                all_days.append({
                    "year": year,
                    "month": month,
                    "day": day_row["datum"],
                    "declared_count": day_row["pocet"],
                    "source_uri": day_row["odkaz"],
                })
                if max_days and len(all_days) >= max_days:
                    break
            if max_days and len(all_days) >= max_days:
                break
        if max_days and len(all_days) >= max_days:
            break

    if not all_days:
        raise JusticeAuditRunnerError("source returned no calendar days in the selected range")

    global_fingerprints: set[str] = set()
    daily_summaries: list[dict[str, Any]] = []
    receipt_count = 0
    retrieved_total = 0
    duplicate_total = 0
    quarantined_total = 0
    expected_total = sum(day["declared_count"] for day in all_days)

    with receipts_path.open("w", encoding="utf-8", newline="\n") as receipt_file:
        for receipt in catalogue_receipts:
            receipt_file.write(json.dumps(
                receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ) + "\n")
            receipt_count += 1
        receipt_file.flush()

        for day in all_days:
            receipts, day_summary, day_fingerprints = audit_day(
                day,
                fetch_response=transport.fetch_response,
                batch_id=batch_id,
                max_pages=max_pages_per_day,
                raw_archive_dir=raw_archive_dir,
            )
            if raw_archive_dir is not None:
                raw_archive_items += len(receipts)
            for receipt in receipts:
                receipt_file.write(json.dumps(
                    receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                ) + "\n")
                receipt_count += 1
            receipt_file.flush()

            for fingerprint in day_fingerprints:
                if fingerprint in global_fingerprints:
                    duplicate_total += 1
                else:
                    global_fingerprints.add(fingerprint)
            retrieved_total += day_summary["retrieved"]
            duplicate_total += day_summary["duplicates_within_day"]
            quarantined_total += day_summary["quarantined"]
            daily_summaries.append(day_summary)

    summary = {
        "batch_id": batch_id,
        "source": "justice.cz",
        "source_years_requested": [start_year, end_year],
        "calendar_days_processed": len(daily_summaries),
        "receipts_written": receipt_count,
        "expected_records_from_selected_day_catalogues": expected_total,
        "retrieved_records": retrieved_total,
        "unique_raw_record_fingerprints_across_run": len(global_fingerprints),
        "raw_fingerprints_are_verified_unique_decisions": False,
        "duplicate_records_detected": duplicate_total,
        "quarantined_records": quarantined_total,
        "daily_declared_count_matches": sum(
            item["count_matches_expected"] for item in daily_summaries
        ),
        "daily_count_mismatches": [
            item["date"] for item in daily_summaries
            if not item["count_matches_expected"]
        ],
        "daily_summaries": daily_summaries,
        "decision_texts_persisted": False,
        "raw_http_bodies_persisted": raw_archive_dir is not None,
        "raw_archive_items_persisted": raw_archive_items,
        "raw_archive_root": (
            str(raw_archive_dir) if raw_archive_dir is not None else None
        ),
        "legal_reuse_approved": False,
        "source_schema_verified": False,
        "run_complete_for_selected_days": True,
        "receipts_file": receipts_path.name,
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit justice.cz open-data page metadata without storing decision texts."
    )
    parser.add_argument("--start-year", type=int, required=True)
    parser.add_argument("--end-year", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("justice-audit-output"))
    parser.add_argument(
        "--max-days", type=int, default=10,
        help="Safety cap; use 0 only when intentionally processing all calendar days.",
    )
    parser.add_argument("--max-pages-per-day", type=int, default=100_000)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--max-response-mb", type=int, default=8)
    parser.add_argument(
        "--raw-archive-dir", type=Path, default=None,
        help="Optional directory for exact raw HTTP bodies and sidecar manifests.",
    )
    parser.add_argument(
        "--batch-id", default=None,
        help="Stable safe identifier to resume/verify an existing local raw archive.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        transport = SafeJusticeJsonTransport(
            timeout=args.timeout,
            max_bytes=args.max_response_mb * 1024 * 1024,
        )
        summary = run_audit(
            output_dir=args.output_dir,
            start_year=args.start_year,
            end_year=args.end_year,
            max_days=args.max_days,
            max_pages_per_day=args.max_pages_per_day,
            transport=transport,
            raw_archive_dir=args.raw_archive_dir,
            batch_id=args.batch_id,
        )
    except (JusticeAuditRunnerError, JusticeOpenDataError, JusticeTransportError, OSError, ValueError) as exc:
        print(f"justice audit failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "batch_id": summary["batch_id"],
        "calendar_days_processed": summary["calendar_days_processed"],
        "retrieved_records": summary["retrieved_records"],
        "unique_raw_record_fingerprints_across_run":
            summary["unique_raw_record_fingerprints_across_run"],
        "duplicate_records_detected": summary["duplicate_records_detected"],
        "daily_count_mismatches": summary["daily_count_mismatches"],
        "receipts_file": summary["receipts_file"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
