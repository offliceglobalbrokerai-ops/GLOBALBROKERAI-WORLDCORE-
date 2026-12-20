"""Bounded HTML-to-text extraction for archived court-detail bytes.

This parser is deliberately format-only: it removes non-visible active or
non-content elements and returns text. It does not infer a response schema,
select fields, execute scripts, fetch resources, or create canonical records.
"""
from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser
from typing import Any


class JusticeHTMLParserError(ValueError):
    """Raised when an HTML detail document is unsafe or unsupported."""


_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
})
_DROP_TAGS = frozenset({
    "head", "script", "style", "noscript", "template", "iframe", "object",
    "embed", "svg", "canvas",
})
_BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl",
    "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2",
    "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol",
    "p", "pre", "section", "table", "tbody", "td", "th", "tr", "ul",
})
_HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:;|$)",
    re.IGNORECASE,
)
_SPACE = re.compile(r"[\t\f\v ]+")
_BLANK_LINES = re.compile(r"\n[ \t]*\n(?:[ \t]*\n)+")


class _VisibleTextParser(HTMLParser):
    def __init__(self, *, max_depth: int, max_nodes: int, max_text_chars: int):
        super().__init__(convert_charrefs=True)
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.max_text_chars = max_text_chars
        self.stack: list[tuple[str, bool]] = []
        self.nodes = 0
        self.text_chars = 0
        self.parts: list[str] = []

    def _count_node(self) -> None:
        self.nodes += 1
        if self.nodes > self.max_nodes:
            raise JusticeHTMLParserError("HTML node count exceeds configured limit")

    def _append(self, value: str) -> None:
        if not value:
            return
        self.text_chars += len(value)
        if self.text_chars > self.max_text_chars:
            raise JusticeHTMLParserError("HTML extracted text exceeds configured limit")
        self.parts.append(value)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._count_node()
        tag = tag.lower()
        parent_hidden = self.stack[-1][1] if self.stack else False
        attr_map = {key.lower(): value for key, value in attrs}
        style = attr_map.get("style") or ""
        own_hidden = (
            tag in _DROP_TAGS
            or "hidden" in attr_map
            or (attr_map.get("aria-hidden") or "").strip().lower() == "true"
            or bool(_HIDDEN_STYLE.search(style))
        )
        hidden = parent_hidden or own_hidden
        if tag in _BLOCK_TAGS and not hidden:
            self._append("\n")
        if tag not in _VOID_TAGS:
            self.stack.append((tag, hidden))
            if len(self.stack) > self.max_depth:
                raise JusticeHTMLParserError("HTML nesting exceeds configured limit")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                was_hidden = self.stack[index][1]
                del self.stack[index:]
                if tag in _BLOCK_TAGS and not was_hidden:
                    self._append("\n")
                return

    def handle_data(self, data: str) -> None:
        self._count_node()
        if not (self.stack and self.stack[-1][1]):
            self._append(data)

    def result(self) -> str:
        text = "".join(self.parts).replace("\r\n", "\n").replace("\r", "\n")
        lines = [_SPACE.sub(" ", line).strip() for line in text.split("\n")]
        normalized = "\n".join(line for line in lines if line)
        normalized = _BLANK_LINES.sub("\n\n", normalized)
        return normalized.strip()


def parse_justice_html_document(
    raw_body: bytes,
    content_type: str,
    *,
    max_bytes: int = 4 * 1024 * 1024,
    max_depth: int = 64,
    max_nodes: int = 100_000,
    max_text_chars: int = 2_000_000,
) -> dict[str, Any]:
    """Decode bounded text/html bytes and return normalized visible text."""
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticeHTMLParserError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticeHTMLParserError("content_type is required")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "text/html":
        raise JusticeHTMLParserError("content type must be text/html")
    limits = {
        "max_bytes": (max_bytes, len(raw_body)),
        "max_depth": (max_depth, 1),
        "max_nodes": (max_nodes, 1),
        "max_text_chars": (max_text_chars, 1),
    }
    for name, (value, minimum) in limits.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise JusticeHTMLParserError(f"{name} must be an integer >= {minimum}")
    if len(raw_body) > max_bytes:
        raise JusticeHTMLParserError("HTML document exceeds byte limit")
    try:
        source_text = raw_body.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise JusticeHTMLParserError("HTML document must be strict UTF-8") from exc
    if "\x00" in source_text:
        raise JusticeHTMLParserError("HTML document contains a NUL character")

    parser = _VisibleTextParser(
        max_depth=max_depth,
        max_nodes=max_nodes,
        max_text_chars=max_text_chars,
    )
    try:
        parser.feed(source_text)
        parser.close()
        extracted_text = parser.result()
    except JusticeHTMLParserError:
        raise
    except Exception as exc:
        raise JusticeHTMLParserError("HTML parsing failed") from exc
    if not extracted_text:
        raise JusticeHTMLParserError("HTML document contains no visible text")

    return {
        "parser_schema": "justice_html_parse_result_v1",
        "content_type": media_type,
        "raw_body_sha256": hashlib.sha256(raw_body).hexdigest(),
        "raw_body_bytes": len(raw_body),
        "extracted_text": extracted_text,
        "extracted_text_sha256": hashlib.sha256(extracted_text.encode("utf-8")).hexdigest(),
        "parser": "python.html.parser.HTMLParser",
        "active_content_executed": False,
        "external_resources_fetched": False,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }
