import math

import pytest

from worldcore.pico.analytics import MetricSeries
from worldcore.pico.store import PicoStore


def test_pico_store_persists_observations_across_instances(tmp_path):
    database = tmp_path / "worldcore.db"
    first = PicoStore(database)
    assert first.record_series(MetricSeries("cpu.load", "local-agent", (1.0, 2.5))) == 2

    reopened = PicoStore(database)
    observations = reopened.list_observations("cpu.load")
    assert [item["value"] for item in observations] == [1.0, 2.5]
    assert all(item["source"] == "local-agent" for item in observations)
    assert all(item["observed_at"] for item in observations)


def test_pico_store_rejects_invalid_series_without_partial_write(tmp_path):
    store = PicoStore(tmp_path / "worldcore.db")
    with pytest.raises(ValueError):
        store.record_series(MetricSeries("cpu.load", "local-agent", (1.0, math.nan)))
    assert store.list_observations("cpu.load") == []


def test_pico_store_applies_limit(tmp_path):
    store = PicoStore(tmp_path / "worldcore.db")
    store.record_series(MetricSeries("cpu.load", "local-agent", (1.0, 2.0, 3.0)))
    assert [row["value"] for row in store.list_observations("cpu.load", 2)] == [2.0, 3.0]



def test_pico_store_catalogue_aggregates_sources_and_counts(tmp_path):
    store = PicoStore(tmp_path / "worldcore.db")
    store.record_series(MetricSeries("cpu.load", "sensor-a", (1.0, 2.0)))
    store.record_series(MetricSeries("cpu.load", "sensor-b", (3.0,)))
    store.record_series(MetricSeries("memory.used", "sensor-a", (8.0,)))

    catalogue = store.list_metrics()
    assert [item["metric_id"] for item in catalogue] == ["cpu.load", "memory.used"]
    assert catalogue[0]["observation_count"] == 3
    assert catalogue[0]["source_count"] == 2
    assert catalogue[0]["first_observed_at"] <= catalogue[0]["last_observed_at"]
