import sys

import pytest

from worldcore.ai.worker_cli import main


@pytest.mark.parametrize("interval", ["0", "-1", "nan", "inf", "-inf"])
def test_worker_cli_rejects_non_finite_or_non_positive_interval(
    monkeypatch, interval
):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", "--interval", interval]
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2



@pytest.mark.parametrize("timeout", ["0", "-1", "nan", "inf", "-inf"])
def test_worker_cli_rejects_invalid_request_timeout(monkeypatch, timeout):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", "--request-timeout", timeout]
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2



@pytest.mark.parametrize(
    ("request_timeout", "lease_seconds"),
    [("60", "60"), ("60", "0"), ("60", "nan"), ("120", "inf")],
)
def test_worker_cli_requires_lease_longer_than_request_timeout(
    monkeypatch, request_timeout, lease_seconds
):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worldcore-worker",
            "--request-timeout", request_timeout,
            "--lease-seconds", lease_seconds,
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2



@pytest.mark.parametrize("workers", ["0", "-1", "65"])
def test_worker_cli_rejects_invalid_worker_count(monkeypatch, workers):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", "--workers", workers]
    )
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 2


def test_worker_cli_rejects_poll_interval_above_limit(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", "--interval", "3601"]
    )
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 2



@pytest.mark.parametrize("attempts", ["0", "-1", "101"])
def test_worker_cli_rejects_invalid_max_attempts(monkeypatch, attempts):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", "--max-attempts", attempts]
    )
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 2



@pytest.mark.parametrize("limit", ["0", "-1", "65"])
def test_worker_cli_rejects_invalid_per_scope_concurrency(monkeypatch, limit):
    monkeypatch.setattr(
        sys, "argv",
        ["worldcore-worker", "--max-running-per-scope", limit],
    )
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 2



@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--retry-base-seconds", "-1"),
        ("--retry-base-seconds", "nan"),
        ("--retry-max-seconds", "1"),
        ("--retry-max-seconds", "inf"),
    ],
)
def test_worker_cli_rejects_invalid_retry_backoff(monkeypatch, option, value):
    monkeypatch.setattr(
        sys, "argv", ["worldcore-worker", option, value]
    )
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 2
