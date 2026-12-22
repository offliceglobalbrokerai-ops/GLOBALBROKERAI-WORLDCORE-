import time

import pytest

from worldcore.ai.compute_protocol import ProtocolError, sign_message, verify_message


SECRET = b"test-only-secret-material-32-bytes-minimum"


def valid_message():
    return {
        "version": 1,
        "type": "task",
        "node_id": "worker-test",
        "task_id": "task-1",
        "timestamp": time.time(),
        "nonce": "0123456789abcdef",
        "payload": {"value": 7},
    }


def test_signed_message_verifies_for_expected_worker():
    signed = sign_message(valid_message(), SECRET)
    result = verify_message(signed, SECRET, expected_node_id="worker-test")
    assert result["task_id"] == "task-1"
    assert result["payload"] == {"value": 7}


def test_tampered_message_is_rejected():
    signed = sign_message(valid_message(), SECRET)
    signed["payload"]["value"] = 99
    with pytest.raises(ProtocolError, match="authentication"):
        verify_message(signed, SECRET)


def test_wrong_node_identity_is_rejected():
    signed = sign_message(valid_message(), SECRET)
    with pytest.raises(ProtocolError, match="identity mismatch"):
        verify_message(signed, SECRET, expected_node_id="another-worker")


def test_stale_message_is_rejected():
    message = valid_message()
    message["timestamp"] = 1
    signed = sign_message(message, SECRET)
    with pytest.raises(ProtocolError, match="clock skew"):
        verify_message(signed, SECRET, now=10_000)


def test_short_secret_and_non_json_payload_are_rejected():
    with pytest.raises(ProtocolError, match="32 bytes"):
        sign_message(valid_message(), b"short")
    message = valid_message()
    message["payload"] = {"not-json": object()}
    with pytest.raises(ProtocolError, match="JSON-compatible"):
        sign_message(message, SECRET)


def test_boolean_protocol_version_is_not_accepted_as_integer_one():
    message = valid_message()
    message["version"] = True
    signed = sign_message(message, SECRET)
    with pytest.raises(ProtocolError, match="version"):
        verify_message(signed, SECRET)


@pytest.mark.parametrize("clock", [True, float("nan"), float("inf")])
def test_invalid_verification_clock_is_rejected(clock):
    signed = sign_message(valid_message(), SECRET)
    with pytest.raises(ProtocolError, match="verification clock"):
        verify_message(signed, SECRET, now=clock)


def test_boolean_message_timestamp_is_rejected():
    message = valid_message()
    message["timestamp"] = True
    signed = sign_message(message, SECRET)
    with pytest.raises(ProtocolError, match="timestamp"):
        verify_message(signed, SECRET)


@pytest.mark.parametrize("timestamp", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_message_timestamp_cannot_be_signed(timestamp):
    message = valid_message()
    message["timestamp"] = timestamp
    with pytest.raises(ProtocolError, match="JSON-compatible"):
        sign_message(message, SECRET)
