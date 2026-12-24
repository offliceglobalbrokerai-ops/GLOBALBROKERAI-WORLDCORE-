"""Tests for guarded WORLDCORE API server startup."""

import pytest

from worldcore.server import main, validate_bind, validate_port


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_loopback_bind_does_not_require_public_api_token(host):
    validate_bind(host, "")


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "::"])
def test_non_loopback_bind_requires_long_token(host):
    with pytest.raises(ValueError, match="WORLDCORE_API_TOKEN"):
        validate_bind(host, "short")


def test_non_loopback_bind_accepts_configured_token():
    validate_bind("0.0.0.0", "x" * 32)


@pytest.mark.parametrize("port", [1, 80, 443, 8000, 65535])
def test_valid_tcp_ports(port):
    validate_port(port)


@pytest.mark.parametrize("port", [0, -1, 65536, True, 1.5, "8000"])
def test_invalid_tcp_ports_are_rejected(port):
    with pytest.raises(ValueError, match="port must"):
        validate_port(port)


def test_main_rejects_bad_port_before_starting_uvicorn(monkeypatch):
    import worldcore.server as server

    def unexpected_start(*args, **kwargs):
        raise AssertionError("uvicorn must not start for an invalid port")

    monkeypatch.setattr(server.uvicorn, "run", unexpected_start)
    with pytest.raises(ValueError, match="port must"):
        main(["--port", "70000"])


def test_main_starts_single_worker_after_validation(monkeypatch):
    import worldcore.server as server

    calls = []
    monkeypatch.setattr(server.uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    main(["--host", "127.0.0.1", "--port", "8123"])
    assert calls == [
        (("worldcore.app:app",), {
            "host": "127.0.0.1", "port": 8123, "workers": 1,
        })
    ]
