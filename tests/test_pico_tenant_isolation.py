import pytest
from worldcore.pico.analytics import MetricSeries
from worldcore.pico.store import PicoStore

def test_pico_tenant_data_isolated_and_legacy_rows_hidden(tmp_path):
    store=PicoStore(tmp_path/"pico.sqlite")
    store.record_series(MetricSeries("sales","sensor-a",(1.0,2.0)))
    store.record_series(MetricSeries("sales","sensor-b",(9.0,)),tenant_id="org-b")
    store.record_series(MetricSeries("sales","sensor-a",(5.0,)),tenant_id="org-a")
    assert [x["value"] for x in store.list_observations("sales",tenant_id="org-a")]==[5.0]
    assert [x["value"] for x in store.list_observations("sales",tenant_id="org-b")]==[9.0]
    assert store.list_observations("sales",tenant_id="org-c")==[]
    assert store.list_metrics(tenant_id="org-a")[0]["observation_count"]==1

def test_pico_tenant_delete_does_not_remove_other_company_data(tmp_path):
    store=PicoStore(tmp_path/"pico.sqlite")
    store.record_series(MetricSeries("orders","a",(1.0,)),tenant_id="org-a")
    store.record_series(MetricSeries("orders","b",(2.0,)),tenant_id="org-b")
    assert store.delete_metric("orders",tenant_id="org-a")==1
    assert [x["value"] for x in store.list_observations("orders",tenant_id="org-b")]==[2.0]


def test_free_core_pico_scope_reads_aggregates_and_deletes_only_local_rows(tmp_path):
    store = PicoStore(tmp_path / "pico-local-scope.sqlite")
    store.record_series(MetricSeries("orders", "local", (1.0, 2.0)))
    store.record_series(MetricSeries("orders", "tenant-a", (10.0,)), tenant_id="org-a")
    store.record_series(MetricSeries("orders", "tenant-b", (20.0,)), tenant_id="org-b")

    assert [row["value"] for row in store.list_observations("orders")] == [1.0, 2.0]
    metrics = store.list_metrics()
    assert len(metrics) == 1
    assert metrics[0]["observation_count"] == 2

    assert store.delete_metric("orders") == 2
    assert store.list_observations("orders") == []
    assert [row["value"] for row in store.list_observations("orders", tenant_id="org-a")] == [10.0]
    assert [row["value"] for row in store.list_observations("orders", tenant_id="org-b")] == [20.0]
