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
