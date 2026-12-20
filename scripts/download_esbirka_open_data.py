#!/usr/bin/env python3
"""Resumable, checksum-recording downloader for the PICO e-Sbírka open-data inventory.

This downloads source payloads to local storage. It does not commit payloads to Git.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import shutil
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOWED_HOST = "opendata.eselpoint.gov.cz"
USER_AGENT = "PICO-Legal-Archive/1.0 (bulk open-data retrieval; contact repository owner)"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_gzip(path: Path) -> None:
    with gzip.open(path, "rb") as stream:
        while stream.read(1024 * 1024):
            pass


def validate_source_url(url: str) -> bool:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname == ALLOWED_HOST and not parsed.username and not parsed.password


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not validate_source_url(newurl):
            raise urllib.error.URLError("Redirect target is outside the approved official data host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_one(item: dict[str, Any], output: Path, retries: int) -> dict[str, Any]:
    name = str(item["name"])
    url = str(item["url"])
    if not name.endswith(".gz") or Path(name).name != name:
        return {"name": name, "status": "rejected_filename"}
    # Validate the source host before making any network request.
    if not validate_source_url(url):
        return {"name": name, "status": "rejected_host", "url": url}

    target = output / name
    partial = output / (name + ".part")
    if target.exists():
        try:
            validate_gzip(target)
            return {
                "name": name, "url": url, "status": "already_present",
                "bytes": target.stat().st_size, "sha256": sha256_file(target),
            }
        except (OSError, EOFError):
            target.unlink(missing_ok=True)

    last_error = None
    for attempt in range(retries + 1):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.build_opener(SafeRedirectHandler()).open(req, timeout=90) as response:
                status = getattr(response, "status", 200)
                if offset and status == 206:
                    content_range = response.headers.get("Content-Range", "")
                    if not content_range.startswith(f"bytes {offset}-"):
                        raise OSError("Server returned an invalid Content-Range for resume")
                if offset and status != 206:
                    partial.unlink(missing_ok=True)
                    offset = 0
                mode = "ab" if offset and status == 206 else "wb"
                with partial.open(mode) as sink:
                    shutil.copyfileobj(response, sink, length=1024 * 1024)
            validate_gzip(partial)
            os.replace(partial, target)
            return {
                "name": name, "url": url, "status": "downloaded",
                "bytes": target.stat().st_size, "sha256": sha256_file(target),
                "completed_at": utc_now(),
            }
        except (OSError, EOFError, urllib.error.URLError, TimeoutError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(min(2 ** attempt, 30))
    return {
        "name": name, "url": url, "status": "failed",
        "partial_bytes": partial.stat().st_size if partial.exists() else 0,
        "error": last_error,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=Path("data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json"))
    parser.add_argument("--output", type=Path, default=None, help="Defaults to PICO_LEGAL_DATA_DIR/esbirka or ./pico_legal_data/esbirka")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="Optional exact filenames to download")
    args = parser.parse_args()

    if not 1 <= args.workers <= 4:
        parser.error("--workers must be between 1 and 4")
    if not 0 <= args.retries <= 8:
        parser.error("--retries must be between 0 and 8")
    inventory_path = args.inventory.resolve()
    if not inventory_path.is_file():
        parser.error(f"Inventory not found: {inventory_path}")
    output = args.output or Path(os.environ.get("PICO_LEGAL_DATA_DIR", "pico_legal_data")) / "esbirka"
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)

    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    files = inventory.get("files", [])
    if args.only:
        wanted = set(args.only)
        files = [item for item in files if item.get("name") in wanted]
        missing = wanted - {item.get("name") for item in files}
        if missing:
            parser.error("Unknown inventory filenames: " + ", ".join(sorted(missing)))
    if not files:
        parser.error("No files selected")

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fetch_one, item, output, args.retries) for item in files]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print(f"{result['status']}: {result['name']}", flush=True)

    results.sort(key=lambda row: row["name"])
    manifest = {
        "source_inventory": str(inventory_path),
        "source_snapshot_date": inventory.get("snapshot_date"),
        "retrieved_at": utc_now(),
        "output_directory": str(output),
        "selected_files": len(files),
        "downloaded_or_present": sum(r["status"] in {"downloaded", "already_present"} for r in results),
        "failed_or_rejected": sum(r["status"] not in {"downloaded", "already_present"} for r in results),
        "results": results,
    }
    manifest_path = output / "download-manifest.json"
    temp_manifest = output / "download-manifest.json.tmp"
    temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp_manifest, manifest_path)
    print(f"Manifest: {manifest_path}")
    print(f"Completed: {manifest['downloaded_or_present']}/{len(files)}")
    return 0 if manifest["failed_or_rejected"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
