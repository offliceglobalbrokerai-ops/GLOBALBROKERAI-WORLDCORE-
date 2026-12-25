"""Tests for the native OMEGA 010 predictive coordination runtime."""
import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_predictive_function_registry import OMEGA_PREDICTIVE_CENTER_ID


def test_all_100_predictive_capabilities_have_native_dispatch(tmp_path):
    kernel = Kernel(tmp_path / "predictive-all.sqlite3")
    try:
        omega = OmegaControlPlane(kernel)
        report = omega.list_predictive_functions()
        assert report["runtime_connected"] is True
        assert report["runtime_status"] == "native_local_read_only"
        assert report["capabilities"]["implemented"] == 100
        assert report["capabilities"]["dispatch_ready"] == 100
        for sequence in range(1, 101):
            function_id = f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}"
            result = omega.execute_predictive_subfunction(function_id)
            assert result["status"] == "completed"
            assert result["executed"] is True
            assert result["mutation_applied"] is False
            assert result["execution_authorized"] is False
            activity = omega.evidence_function_runtime.list_activity(function_id)
            assert activity[0]["operation"] == "predictive_subfunction.request"
            assert activity[0]["outcome"] == "completed"
    finally:
        kernel.close()


def test_predictive_metrics_produce_bounded_linear_estimate(tmp_path):
    kernel = Kernel(tmp_path / "predictive-metrics.sqlite3")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_predictive_subfunction(
            f"{OMEGA_PREDICTIVE_CENTER_ID}.021",
            {"metrics": {"queue_depth": [2, 4, 6, 8]}},
        )
        estimate = result["result"]["predictions"]["queue_depth"]
        assert estimate["next_estimate"] == 10
        assert estimate["trend"] == "increasing"
        assert estimate["confidence"] == "not_calibrated"
        assert result["mutation_applied"] is False
    finally:
        kernel.close()


def test_predictive_change_proposal_is_approval_gated(tmp_path):
    kernel = Kernel(tmp_path / "predictive-change.sqlite3")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_predictive_subfunction(
            f"{OMEGA_PREDICTIVE_CENTER_ID}.061",
            {"change": {"module_id": "worldcore.omega"}},
        )
        proposal = result["result"]
        assert proposal["approval_recorded"] is False
        assert proposal["change_applied"] is False
        assert "human_approval" in proposal["preconditions"]
    finally:
        kernel.close()


def test_predictive_runtime_rejects_invalid_metrics_and_unknown_ids(tmp_path):
    kernel = Kernel(tmp_path / "predictive-invalid.sqlite3")
    try:
        omega = OmegaControlPlane(kernel)
        with pytest.raises(ValueError):
            omega.execute_predictive_subfunction(
                f"{OMEGA_PREDICTIVE_CENTER_ID}.021",
                {"metrics": {"queue_depth": [1, "bad", 3]}},
            )
        with pytest.raises(KeyError):
            omega.execute_predictive_subfunction("omega.predictive.unknown")
    finally:
        kernel.close()


def test_predictive_chain_executes_only_explicitly_supplied_steps(tmp_path):
    kernel = Kernel(tmp_path / "predictive-chain.sqlite3")
    try:
        omega = OmegaControlPlane(kernel)
        result = omega.execute_predictive_chain({
            1: {},
            21: {"metrics": {"latency": [10, 12, 14]}},
            61: {"change": {"module_id": "worldcore.omega"}},
        })
        assert result["status"] == "completed"
        assert result["requested_count"] == 3
        assert result["completed_count"] == 3
        assert result["production_mutations_enabled"] is False
        assert all(item["mutation_applied"] is False for item in result["results"])
    finally:
        kernel.close()
