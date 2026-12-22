import hashlib

import pytest

from worldcore.ai.compute_worker_cli import (
    batch_sha256_handler,
    sha256_handler,
    sum_numbers_handler,
)


def test_sha256_worker_capability_returns_digest():
    result = sha256_handler({"data_hex": b"worldcore".hex()})
    assert result == {"sha256": hashlib.sha256(b"worldcore").hexdigest()}


def test_batch_sha256_worker_capability_processes_bounded_batch():
    values = [b"alpha".hex(), b"beta".hex()]
    result = batch_sha256_handler({"items": values})
    assert result["count"] == 2
    assert result["digests"] == [
        hashlib.sha256(b"alpha").hexdigest(),
        hashlib.sha256(b"beta").hexdigest(),
    ]


def test_sum_numbers_worker_capability_rejects_booleans_and_non_finite_values():
    assert sum_numbers_handler({"values": [1, 2.5, 3]}) == {"sum": 6.5, "count": 3}
    with pytest.raises(ValueError, match="finite numbers"):
        sum_numbers_handler({"values": [True]})
    with pytest.raises(ValueError, match="finite numbers"):
        sum_numbers_handler({"values": [float("inf")]})


def test_worker_capabilities_reject_malformed_or_oversized_inputs():
    with pytest.raises(ValueError, match="valid hexadecimal"):
        sha256_handler({"data_hex": "not-hex"})
    with pytest.raises(ValueError, match="1 to 256"):
        batch_sha256_handler({"items": []})
    with pytest.raises(ValueError, match="1 to 10000"):
        sum_numbers_handler({"values": []})
