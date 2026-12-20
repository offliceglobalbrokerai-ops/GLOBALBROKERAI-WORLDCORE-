import io
import pytest

from worldcore.justice_http_transport import (
    JusticeTransportError,
    SafeJusticeJsonTransport,
    _SameHostRedirectHandler,
)


class FakeHeaders(dict):
    pass


class FakeResponse:
    def __init__(self, body, content_type="application/json", url="https://rozhodnuti.justice.cz/api/opendata"):
        self.body = body
        self.headers = FakeHeaders({"Content-Type": content_type, "Content-Length": str(len(body))})
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self.url

    def getcode(self):
        return 200

    def read(self, size=-1):
        return self.body[:size]


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def open(self, request, timeout):
        self.calls += 1
        return self.response


def test_transport_decodes_json_and_sets_limits():
    opener = FakeOpener(FakeResponse(b'{"ok": true}'))
    transport = SafeJusticeJsonTransport(opener=opener, retries=0)
    assert transport.fetch_json("https://rozhodnuti.justice.cz/api/opendata") == {"ok": True}
    assert opener.calls == 1


def test_fetch_response_retains_raw_bytes_and_headers():
    raw = b'{"ok": true}'
    response = FakeResponse(raw)
    response.headers["ETag"] = '"v1"'
    response.headers["Last-Modified"] = "Sat, 20 Dec 2026 10:00:00 GMT"
    transport = SafeJusticeJsonTransport(opener=FakeOpener(response), retries=0)
    result = transport.fetch_response("https://rozhodnuti.justice.cz/api/opendata")
    assert result.raw_body == raw
    assert result.payload == {"ok": True}
    assert result.etag == '"v1"'
    assert result.status_code == 200


def test_transport_rejects_external_host_before_request():
    opener = FakeOpener(FakeResponse(b'{}'))
    transport = SafeJusticeJsonTransport(opener=opener, retries=0)
    with pytest.raises(JusticeTransportError):
        transport.fetch_json("https://example.com/api/opendata")
    assert opener.calls == 0


def test_transport_rejects_non_json_content_type():
    opener = FakeOpener(FakeResponse(b'{}', content_type="text/html"))
    transport = SafeJusticeJsonTransport(opener=opener, retries=0)
    with pytest.raises(JusticeTransportError):
        transport.fetch_json("https://rozhodnuti.justice.cz/api/opendata")


def test_transport_rejects_oversized_body():
    opener = FakeOpener(FakeResponse(b'{"long":"0123456789"}'))
    transport = SafeJusticeJsonTransport(opener=opener, max_bytes=8, retries=0)
    with pytest.raises(JusticeTransportError):
        transport.fetch_json("https://rozhodnuti.justice.cz/api/opendata")


def test_transport_rejects_external_final_url():
    opener = FakeOpener(FakeResponse(
        b'{}', url="https://attacker.example/api/opendata"
    ))
    transport = SafeJusticeJsonTransport(opener=opener, retries=0)
    with pytest.raises(JusticeTransportError):
        transport.fetch_json("https://rozhodnuti.justice.cz/api/opendata")


def test_redirect_handler_rejects_external_redirect():
    handler = _SameHostRedirectHandler()
    request = type("Request", (), {"full_url": "https://rozhodnuti.justice.cz/api/opendata"})()
    with pytest.raises(JusticeTransportError):
        handler.redirect_request(
            request, io.BytesIO(), 302, "Found", {}, "https://attacker.example/"
        )


def test_transport_rejects_invalid_json():
    opener = FakeOpener(FakeResponse(b'not-json'))
    transport = SafeJusticeJsonTransport(opener=opener, retries=0)
    with pytest.raises(JusticeTransportError):
        transport.fetch_json("https://rozhodnuti.justice.cz/api/opendata")



def test_transport_preserves_response_headers():
    response = FakeResponse(b'{"ok": true}')
    response.headers["X-Source-Revision"] = "rev-7"
    result = SafeJusticeJsonTransport(
        opener=FakeOpener(response), retries=0
    ).fetch_response("https://rozhodnuti.justice.cz/api/opendata")
    assert ("X-Source-Revision", "rev-7") in result.response_headers
