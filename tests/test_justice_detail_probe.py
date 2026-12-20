import hashlib
import io

import pytest

from worldcore.justice_detail_probe import (
    JusticeDetailProbeError,
    SafeJusticeDetailProbe,
    validate_finaldoc_candidate_uri,
)

URI = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"


class Headers(dict):
    pass


class Response:
    def __init__(self, body=b"%PDF", url=URI, status=200, content_type="application/pdf"):
        self.body = body
        self.url = url
        self.status = status
        self.headers = Headers({"Content-Type": content_type, "Content-Length": str(len(body))})

    def __enter__(self): return self
    def __exit__(self, *args): return False
    def geturl(self): return self.url
    def getcode(self): return self.status
    def read(self, size=-1): return self.body[:size]


class Opener:
    def __init__(self, response): self.response = response
    def open(self, request, timeout): return self.response


def test_accepts_exact_finaldoc_uuid_candidate():
    assert validate_finaldoc_candidate_uri(URI) == URI


@pytest.mark.parametrize("uri", [
    "http://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
    "https://evil.example/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
    URI + "?x=1",
    URI + "#frag",
    "https://rozhodnuti.justice.cz/api/finaldoc/not-a-uuid",
    "https://[bad/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
    "https://rozhodnuti.justice.cz:bad/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
    "https://rozhodnuti.justice.cz@evil.example/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
])
def test_rejects_unsafe_candidate(uri):
    with pytest.raises(JusticeDetailProbeError):
        validate_finaldoc_candidate_uri(uri)


def test_captures_pdf_as_raw_bytes_without_decoding():
    body = b"%PDF-1.7\\x00raw"
    result = SafeJusticeDetailProbe(
        opener_factory=lambda *_: Opener(Response(body))
    ).fetch(URI)
    assert result.raw_body == body
    assert result.content_type == "application/pdf"
    assert result.status_code == 200
    assert result.raw_response_sha256 == hashlib.sha256(body).hexdigest()


def test_rejects_changed_final_uri():
    other = "https://rozhodnuti.justice.cz/api/finaldoc/48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    probe = SafeJusticeDetailProbe(opener_factory=lambda *_: Opener(Response(url=other)))
    with pytest.raises(JusticeDetailProbeError):
        probe.fetch(URI)


def test_enforces_response_size_limit():
    probe = SafeJusticeDetailProbe(
        max_bytes=2,
        opener_factory=lambda *_: Opener(Response(b"large")),
    )
    with pytest.raises(JusticeDetailProbeError):
        probe.fetch(URI)
