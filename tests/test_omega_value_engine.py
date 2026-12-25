import pytest

from worldcore.omega_value_engine import OmegaValueEngine, ValueCase, ValueSnapshot


def snapshot(cost=1000, hours=100, cycle=2, tasks=100, errors=10, days=30):
    return ValueSnapshot(cost, hours, cycle, tasks, errors, days)


def test_reports_measured_customer_value_and_payback():
    report = OmegaValueEngine().evaluate(ValueCase(
        baseline=snapshot(), current=snapshot(cost=700, hours=70, errors=5),
        monthly_platform_fee=50, one_time_implementation_cost=500,
        evidence_references=("pilot-report-001",),
    ))
    assert report["status"] == "measurement_recorded"
    assert report["monthly"]["gross_cost_savings"] == 304.38
    assert report["monthly"]["net_savings"] == 254.38
    assert report["monthly"]["labor_hours_saved"] == 30.44
    assert report["payback_months"] == 1.97


def test_does_not_claim_verified_value_without_evidence():
    report = OmegaValueEngine().evaluate(ValueCase(baseline=snapshot(), current=snapshot(cost=700)))
    assert report["status"] == "measurement_incomplete"
    assert "Do not present" in report["claim_policy"]


def test_normalizes_different_observation_windows():
    report = OmegaValueEngine().evaluate(ValueCase(
        baseline=snapshot(cost=2000, days=60), current=snapshot(cost=1000, days=30),
        evidence_references=("a", "b"),
    ))
    assert report["monthly"]["baseline_operating_cost"] == report["monthly"]["current_operating_cost"]


@pytest.mark.parametrize("bad", [
    ValueSnapshot(-1, 1, 1, 1, 0, 30),
    ValueSnapshot(1, float("nan"), 1, 1, 0, 30),
    ValueSnapshot(1, 1, 1, 1, 2, 30),
    ValueSnapshot(1, 1, 1, True, 0, 30),
    ValueSnapshot(1, 1, 1, 1, 0, 0),
])
def test_rejects_invalid_snapshots(bad):
    with pytest.raises(ValueError):
        OmegaValueEngine().evaluate(ValueCase(baseline=bad, current=snapshot()))


def test_rejects_negative_platform_cost():
    with pytest.raises(ValueError):
        OmegaValueEngine().evaluate(ValueCase(
            baseline=snapshot(), current=snapshot(), monthly_platform_fee=-1
        ))


def test_keeps_negative_outcomes_visible():
    report = OmegaValueEngine().evaluate(ValueCase(
        baseline=snapshot(cost=500), current=snapshot(cost=900),
        evidence_references=("pilot",),
    ))
    assert report["monthly"]["gross_cost_savings"] < 0
    assert report["annual_net_benefit_after_implementation"] < 0
    assert report["payback_months"] is None


def test_value_engine_is_exposed_through_omega_control_plane(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-value.sqlite3"))
    report = omega.evaluate_customer_value(ValueCase(
        baseline=snapshot(),
        current=snapshot(cost=700),
        evidence_references=("pilot-evidence",),
    ))
    assert report["status"] == "measurement_recorded"
    assert report["currency"] == "EUR"
