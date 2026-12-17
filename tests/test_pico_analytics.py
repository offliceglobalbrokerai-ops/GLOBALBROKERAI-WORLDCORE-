import math

import pytest

from worldcore.pico.analytics import MetricSeries, analyze_series


def test_analysis_is_deterministic_and_preserves_provenance():
    series = MetricSeries("cpu.load", "local-agent", (1.0, 2.0, 3.0))
    result = analyze_series(series)
    assert result.sample_count == 3
    assert result.mean == 2.0
    assert result.median == 2.0
    assert result.direction == "increasing"
    assert result.absolute_change == 2.0
    assert result.percent_change == 200.0
    assert result.source == "local-agent"


def test_zero_baseline_has_no_percent_change():
    result = analyze_series(MetricSeries("counter", "test-fixture", (0.0, 4.0)))
    assert result.percent_change is None
    assert result.direction == "increasing"


def test_flat_series_is_reported_without_prediction():
    result = analyze_series(MetricSeries("flat", "fixture", (5.0, 5.0)))
    assert result.direction == "flat"
    assert result.absolute_change == 0.0


@pytest.mark.parametrize("values", [(), (math.inf,), (math.nan,)])
def test_invalid_observations_are_rejected(values):
    with pytest.raises(ValueError):
        analyze_series(MetricSeries("metric", "fixture", values))
