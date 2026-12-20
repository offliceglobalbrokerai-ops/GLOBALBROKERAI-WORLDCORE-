import json
from unittest.mock import patch

import pytest

from worldcore.justice_pdf_isolated import (
    JusticePDFIsolationError,
    parse_justice_pdf_isolated,
)


class FakeProcess:
    pid = 1234
    returncode = 0

    def __init__(self, stdout, stderr=b"", returncode=0):
        self.stdout_value = stdout
        self.stderr_value = stderr
        self.returncode = returncode
        self.kwargs = None

    def communicate(self, input=None, timeout=None):
        self.input = input
        self.timeout = timeout
        return self.stdout_value, self.stderr_value

    def kill(self):
        self.returncode = -9


def test_isolated_launcher_sends_bounded_request_and_preserves_review_only_flags():
    result_payload = {
        "status": "pdf_text_extracted_candidate",
        "raw_body_sha256": "a" * 64,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
        "worker_resource_limits_applied": True,
    }
    process = FakeProcess(json.dumps(result_payload).encode("utf-8"))
    with patch("worldcore.justice_pdf_isolated.subprocess.Popen", return_value=process) as popen:
        result = parse_justice_pdf_isolated(b"%PDF-1.4\n%%EOF", "application/pdf")
    assert result["resource_limits_enforced"] is True
    assert result["network_isolation_enforced"] is False
    assert result["filesystem_isolation_enforced"] is False
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False
    assert popen.call_args.args[0][-1] == "worldcore.justice_pdf_worker"
    header, body = process.input.split(b"\\n", 1)
    request = json.loads(header.decode("utf-8"))
    assert body == b"%PDF-1.4\\n%%EOF"
    assert request["policy"]["cpu_seconds"] == 20


def test_isolated_launcher_rejects_invalid_input_and_policy():
    with pytest.raises(JusticePDFIsolationError):
        parse_justice_pdf_isolated(b"", "application/pdf")
    with pytest.raises(JusticePDFIsolationError):
        parse_justice_pdf_isolated(b"pdf", "application/pdf", timeout_seconds=0)
    with pytest.raises(JusticePDFIsolationError):
        parse_justice_pdf_isolated(
            b"pdf", "application/pdf", policy={"unbounded": 1}
        )


def test_isolated_launcher_rejects_worker_error():
    process = FakeProcess(
        b'{"worker_error":"ValueError","message":"bad PDF"}',
        returncode=2,
    )
    with patch("worldcore.justice_pdf_isolated.subprocess.Popen", return_value=process):
        with pytest.raises(JusticePDFIsolationError, match="bad PDF"):
            parse_justice_pdf_isolated(b"pdf", "application/pdf")


def test_isolated_launcher_rejects_invalid_worker_output():
    process = FakeProcess(b"not-json")
    with patch("worldcore.justice_pdf_isolated.subprocess.Popen", return_value=process):
        with pytest.raises(JusticePDFIsolationError, match="invalid JSON"):
            parse_justice_pdf_isolated(b"pdf", "application/pdf")


def test_isolated_launcher_rejects_oversized_worker_output():
    process = FakeProcess(b"x" * (8 * 1024 * 1024 + 1))
    with patch("worldcore.justice_pdf_isolated.subprocess.Popen", return_value=process):
        with pytest.raises(JusticePDFIsolationError, match="output exceeds"):
            parse_justice_pdf_isolated(b"pdf", "application/pdf")



def test_isolated_launcher_kills_worker_process_group_on_timeout():
    from subprocess import TimeoutExpired

    class TimedOutProcess(FakeProcess):
        calls = 0

        def communicate(self, input=None, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise TimeoutExpired("worker", timeout)
            return b"", b""

    process = TimedOutProcess(b"")
    with (
        patch("worldcore.justice_pdf_isolated.subprocess.Popen", return_value=process),
        patch("worldcore.justice_pdf_isolated.os.name", "posix"),
        patch("worldcore.justice_pdf_isolated.os.killpg") as killpg,
    ):
        with pytest.raises(JusticePDFIsolationError, match="wall-clock timeout"):
            parse_justice_pdf_isolated(b"pdf", "application/pdf", timeout_seconds=1)
    killpg.assert_called_once()
    assert process.calls == 2
