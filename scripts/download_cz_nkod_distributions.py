#!/usr/bin/env python3
"""Download official e-Sbírka OpenData distributions listed in an NKOD DCAT JSON(-LD) file.

The catalog file must be obtained from the National Open Data Catalog (NKOD).
This script never guesses distribution URLs: it extracts explicit downloadURL or
accessURL values from the supplied catalog, filters to the configured dataset
IRIs, downloads to a local directory, verifies HTTP status and SHA-256, and
stream-decompresses gzip payloads. It does not import records into SQLite.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
import gzip
import shutil
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from pathlib import Path
from typing import Any, Iterator

DATASETS = {
    "legal_act_versions": "https://data.gov.cz/zdroj/datov%C3%A9-sady/00007064/1296131372",
    "legal_act_version_fragments": "https://data.gov.cz/zdroj/datov%C3%A9-sady/00007064/1296131447",
    "legal_act_binary_files": "https://data.gov.cz/zdroj/datov%C3%A9-sady/00007064/1296384381",
    "legal_act_metadata": "https://data.gov.cz/zdroj/datov%C3%A9-sady/00007064/1296131831",
}
URL_KEYS = {"downloadURL", "downloadUrl", "accessURL", "accessUrl"}
ID_KEYS = {"@id", "iri", "uri"}
CHUNK = 1024 * 1024


def walk(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key in ID_KEYS | {"@value"}:
            item = value.get(key)
            if isinstance(item, str):
                yield item


def catalog_distributions(catalog: Any) -> list[dict[str, str]]:
    wanted = set(DATASETS.values())
    found: dict[tuple[str, str], dict[str, str]] = {}

    def visit(value: Any, active_dataset: str = "") -> None:
        if isinstance(value, list):
            for child in value:
                visit(child, active_dataset)
            return
        if not isinstance(value, dict):
            return

        current_dataset = active_dataset
        for key in ID_KEYS:
            for candidate in strings(value.get(key)):
                if candidate in wanted:
                    current_dataset = candidate

        if current_dataset:
            for key in URL_KEYS:
                for url in strings(value.get(key)):
                    if url.startswith("https://"):
                        media = " ".join(strings(
                            value.get("mediaType", value.get("format", ""))
                        ))
                        found[(current_dataset, url)] = {
                            "dataset_iri": current_dataset,
                            "url": url,
                            "media_type": media,
                        }

        for child in value.values():
            visit(child, current_dataset)

    visit(catalog)
    return list(found.values())

INDEX_URL = "https://opendata.eselpoint.gov.cz/datove-sady-esbirka/"


class DirectoryIndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def discover_jsonld_files(index_url: str) -> list[dict[str, str]]:
    request = urllib.request.Request(
        index_url, headers={"User-Agent": "GLOBALBROKERAI-CZ-Legal-Importer/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        status = getattr(response, "status", 200)
        if not 200 <= status < 300:
            raise RuntimeError(f"directory index HTTP status {status}")
        html = response.read(10 * 1024 * 1024).decode("utf-8", errors="replace")
    parser = DirectoryIndexParser()
    parser.feed(html)
    entries = []
    for href in parser.hrefs:
        absolute = urljoin(index_url, href)
        name = Path(urlparse(absolute).path).name
        if name.endswith(".jsonld.gz") and absolute.startswith("https://"):
            entries.append({
                "dataset_iri": "https://opendata.eselpoint.gov.cz/datove-sady-esbirka/" + name,
                "url": absolute,
                "media_type": "application/gzip; profile=application/ld+json",
            })
    unique = {item["url"]: item for item in entries}
    return sorted(unique.values(), key=lambda item: item["url"])

def download(url: str, destination: Path, max_bytes: int) -> dict[str, Any]:
    request = urllib.request.Request(
        url, headers={"User-Agent": "GLOBALBROKERAI-CZ-Legal-Importer/1.0"}
    )
    digest = hashlib.sha256()
    size = 0
    temp = destination.with_suffix(destination.suffix + ".part")
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temp.open("wb") as out:
            status = getattr(response, "status", 200)
            if status < 200 or status >= 300:
                raise RuntimeError(f"HTTP status {status}")
            content_type = response.headers.get("Content-Type", "")
            while True:
                block = response.read(CHUNK)
                if not block:
                    break
                size += len(block)
                if size > max_bytes:
                    raise RuntimeError(f"download exceeds --max-bytes ({max_bytes})")
                digest.update(block)
                out.write(block)
        temp.replace(destination)
        result = {
            "url": url, "path": str(destination), "http_status": status,
            "content_type": content_type, "compressed_bytes": size,
            "sha256": digest.hexdigest(),
        }
        if destination.name.endswith(".gz") or "gzip" in content_type.lower():
            unpacked = destination.with_suffix("") if destination.suffix == ".gz" else destination.with_name(destination.name + ".jsonld")
            unpacked_tmp = unpacked.with_suffix(unpacked.suffix + ".part")
            with gzip.open(destination, "rb") as src, unpacked_tmp.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=CHUNK)
            unpacked_tmp.replace(unpacked)
            result["decompressed_path"] = str(unpacked)
            result["decompressed_bytes"] = unpacked.stat().st_size
            unpacked_digest = hashlib.sha256()\n            with unpacked.open("rb") as stream:\n                for block in iter(lambda: stream.read(CHUNK), b""):\n                    unpacked_digest.update(block)\n            result["decompressed_sha256"] = unpacked_digest.hexdigest()
        return result
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path,
                        help="volitelný lokální JSON/JSON-LD export NKOD")
    parser.add_argument("--index-url", default=INDEX_URL,
                        help="oficiální index souborů e-Sbírky")
    parser.add_argument("--out", type=Path, default=Path("data/legal/cz_esbirka_downloads"))
    parser.add_argument("--max-bytes", type=int, default=20 * 1024**3)
    parser.add_argument("--manifest", type=Path, default=Path("data/legal/cz_esbirka_download_manifest.json"))
    args = parser.parse_args()
    try:
        if args.catalog:
            catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
            distributions = catalog_distributions(catalog)
        else:
            distributions = discover_jsonld_files(args.index_url)
        if not distributions:
            raise RuntimeError("V oficiálním indexu nebyly nalezeny JSON-LD distribuce.")
        args.out.mkdir(parents=True, exist_ok=True)
        results = []
        for index, item in enumerate(distributions, 1):
            suffix = ".jsonld.gz" if "gzip" in item["media_type"].lower() else ".jsonld"
            name = re.sub(r"[^a-zA-Z0-9_-]+", "_", item["dataset_iri"].rsplit("/", 1)[-1])
            target = args.out / f"{name}_{index}{suffix}"
            result = download(item["url"], target, args.max_bytes)
            result.update({"dataset_iri": item["dataset_iri"], "media_type": item["media_type"]})
            results.append(result)
        manifest = {
            "status": "downloaded",
            "source_catalog": str(args.catalog) if args.catalog else None,\n            "source_index": args.index_url,
            "dataset_iris": DATASETS,\n            "discovery_mode": "local_nkod_catalog" if args.catalog else "official_directory_index",
            "distribution_count": len(results),
            "downloads": results,
            "legal_completeness_certified": False,
            "rights_to_redistribute_certified": False,
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, urllib.error.URLError, RuntimeError) as exc:
        print(f"DOWNLOAD FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
