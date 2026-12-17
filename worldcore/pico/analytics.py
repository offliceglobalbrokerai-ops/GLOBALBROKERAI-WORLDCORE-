"""Deterministic time-series summaries with explicit data provenance."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from statistics import fmean, median, pstdev


@dataclass(frozen=True)
class MetricSeries:
    metric_id: str
    source: str
    values: tuple[float, ...]


@dataclass(frozen=True)
class MetricAnalysis:
    metric_id: str
    source: str
    sample_count: int
    first_value: float
    latest_value: float
    minimum: float
    maximum: float
    mean: float
    median: float
    population_stddev: float
    direction: str
    absolute_change: float
    percent_change: float | None
    explanation: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def analyze_series(series: MetricSeries) -> MetricAnalysis:
    """Summarize numeric observations without forecasting or causal claims."""
    if not series.metric_id.strip():
        raise ValueError("metric_id must not be empty")
    if not series.source.strip():
        raise ValueError("source provenance must not be empty")
    if not series.values:
        raise ValueError("at least one observation is required")
    if any(not math.isfinite(value) for value in series.values):
        raise ValueError("all observations must be finite numbers")

    first = series.values[0]
    latest = series.values[-1]
    change = latest - first
    direction = "increasing" if change > 0 else "decreasing" if change < 0 else "flat"
    percent = None if first == 0 else (change / abs(first)) * 100
    explanation = (
        f"{len(series.values)} observations from {series.source}; "
        f"latest value is {direction} relative to the first observation."
    )
    return MetricAnalysis(
        metric_id=series.metric_id,
        source=series.source,
        sample_count=len(series.values),
        first_value=first,
        latest_value=latest,
        minimum=min(series.values),
        maximum=max(series.values),
        mean=fmean(series.values),
        median=median(series.values),
        population_stddev=pstdev(series.values),
        direction=direction,
        absolute_change=change,
        percent_change=percent,
        explanation=explanation,
    )
