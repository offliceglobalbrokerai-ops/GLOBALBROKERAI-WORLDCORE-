"""Strict adapter for the project's documented Czech legal XML interchange format.

This is NOT a parser for the live e-Sbírka XML schema. It converts a versioned,
controlled interchange XML envelope into the normalized JSON envelope consumed
by CzechLegalStructureImporter. Original XML must be archived separately.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any


class CzechLegalXMLAdapterError(ValueError):
    """Invalid or unsupported XML interchange document."""


class CzechLegalXMLStructureAdapter:
    SCHEMA_ID = "GLOBALBROKERAI-CZ-STRUCTURE-IMPORT"
    SCHEMA_VERSION = "1.0.0"
    XML_FORMAT_ID = "GLOBALBROKERAI-CZ-STRUCTURE-XML"
    XML_FORMAT_VERSION = "1.0.0"
    MAX_XML_BYTES = 50 * 1024 * 1024
    MAX_NODES = 100_000
    MAX_DEPTH = 256
    _DATE = re.compile(r"^\\d{4}-\\d{2}-\\d{2}$")

    @staticmethod
    def _required(value: str | None, field: str, limit: int = 500) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalXMLAdapterError(f"{field} is required")
        return value.strip()

    @staticmethod
    def _date(value: str | None, field: str, optional: bool = False) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str) or not CzechLegalXMLStructureAdapter._DATE.fullmatch(value):
            raise CzechLegalXMLAdapterError(f"{field} must use YYYY-MM-DD")
        from datetime import date
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise CzechLegalXMLAdapterError(f"{field} is not a valid date") from exc
        if parsed.isoformat() != value:
            raise CzechLegalXMLAdapterError(f"{field} must be canonical")
        return value

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def _node(self, element: ET.Element, parent_id: str | None, version_start: str,
              version_end: str | None, depth: int, output: list[dict[str, Any]]) -> None:
        if depth > self.MAX_DEPTH:
            raise CzechLegalXMLAdapterError("XML hierarchy exceeds maximum depth")
        if len(output) >= self.MAX_NODES:
            raise CzechLegalXMLAdapterError("XML hierarchy exceeds maximum node count")
        if self._local_name(element.tag) != "node":
            raise CzechLegalXMLAdapterError("only nested <node> elements are supported")
        node_id = self._required(element.attrib.get("id"), "node.id", 200)
        node_type = self._required(element.attrib.get("type"), "node.type", 100)
        label = self._required(element.attrib.get("label"), "node.label", 500)
        ordinal_raw = self._required(element.attrib.get("ordinal"), "node.ordinal", 20)
        if not ordinal_raw.isdecimal():
            raise CzechLegalXMLAdapterError("node.ordinal must be a non-negative integer")
        start = self._date(element.attrib.get("effective-from"), "node.effective-from") or version_start
        end = self._date(element.attrib.get("effective-until"), "node.effective-until", True)
        if start < version_start or (version_end is not None and (end is None or end > version_end)):
            raise CzechLegalXMLAdapterError("node interval must be contained in version interval")
        if end is not None and end <= start:
            raise CzechLegalXMLAdapterError("node effective-until must be later than effective-from")
        fragment = element.attrib.get("citation-fragment")
        excerpt = element.attrib.get("source-excerpt")
        if excerpt is None:
            raise CzechLegalXMLAdapterError("node.source-excerpt is required")
        text_element = next((child for child in element if self._local_name(child.tag) == "text"), None)
        if text_element is None:
            raise CzechLegalXMLAdapterError("each node requires a <text> child")
        nested = [child for child in element if self._local_name(child.tag) == "node"]
        unexpected = [child for child in element
                      if self._local_name(child.tag) not in {"text", "node"}]
        if unexpected:
            raise CzechLegalXMLAdapterError("unsupported child element in node")
        if sum(1 for child in element if self._local_name(child.tag) == "text") != 1:
            raise CzechLegalXMLAdapterError("each node must contain exactly one <text> child")
        output.append({
            "node_id": node_id,
            "parent_node_id": parent_id,
            "node_type": node_type,
            "label": label,
            "ordinal": int(ordinal_raw),
            "text": "".join(text_element.itertext()),
            "effective_from": start,
            "effective_until": end,
            "source_excerpt": self._required(excerpt, "node.source-excerpt", 10000),
            "citation_fragment": fragment,
        })
        for child in nested:
            self._node(child, node_id, version_start, version_end, depth + 1, output)

    def convert(self, raw_xml: bytes) -> bytes:
        if not isinstance(raw_xml, bytes) or not raw_xml or len(raw_xml) > self.MAX_XML_BYTES:
            raise CzechLegalXMLAdapterError("XML must be non-empty bytes within size limit")
        upper = raw_xml.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            raise CzechLegalXMLAdapterError("DTD and entity declarations are forbidden")
        try:
            root = ET.fromstring(raw_xml)
        except ET.ParseError as exc:
            raise CzechLegalXMLAdapterError("malformed XML") from exc
        if self._local_name(root.tag) != "legal-structure":
            raise CzechLegalXMLAdapterError("root element must be legal-structure")
        if root.attrib.get("format-id") != self.XML_FORMAT_ID:
            raise CzechLegalXMLAdapterError("unsupported XML format-id")
        if root.attrib.get("format-version") != self.XML_FORMAT_VERSION:
            raise CzechLegalXMLAdapterError("unsupported XML format-version")
        if root.attrib.get("schema-id") != self.SCHEMA_ID or root.attrib.get("schema-version") != self.SCHEMA_VERSION:
            raise CzechLegalXMLAdapterError("normalized schema declaration mismatch")
        if root.attrib.get("jurisdiction-id") != "CZ":
            raise CzechLegalXMLAdapterError("jurisdiction-id must be CZ")
        act_id = self._required(root.attrib.get("act-id"), "act-id", 200)
        version_id = self._required(root.attrib.get("version-id"), "version-id", 200)
        start = self._date(root.attrib.get("effective-from"), "effective-from")
        end = self._date(root.attrib.get("effective-until"), "effective-until", True)
        if end is not None and end <= start:
            raise CzechLegalXMLAdapterError("effective-until must be later than effective-from")
        roots = [child for child in root if self._local_name(child.tag) == "node"]
        if not roots or len(roots) != len(list(root)):
            raise CzechLegalXMLAdapterError("root may contain only one or more node elements")
        nodes: list[dict[str, Any]] = []
        for element in roots:
            self._node(element, None, start, end, 1, nodes)
        envelope = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "jurisdiction_id": "CZ",
            "act_id": act_id,
            "version_id": version_id,
            "effective_from": start,
            "effective_until": end,
            "nodes": nodes,
        }
        return json.dumps(envelope, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")

    def convert_with_provenance(self, raw_xml: bytes) -> dict[str, Any]:
        normalized = self.convert(raw_xml)
        import hashlib
        return {
            "normalized_json": normalized,
            "original_xml_sha256": hashlib.sha256(raw_xml).hexdigest(),
            "normalized_json_sha256": hashlib.sha256(normalized).hexdigest(),
            "xml_format_id": self.XML_FORMAT_ID,
            "xml_format_version": self.XML_FORMAT_VERSION,
            "live_esbirka_schema_compatibility_verified": False,
        }
