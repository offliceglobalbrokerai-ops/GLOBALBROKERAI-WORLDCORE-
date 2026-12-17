from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_pico_api_persists_series_and_returns_history_after_restart(tmp_path) -> None:
    database = tmp_path / "pico-api.sqlite3"
    first_client = TestClient(create_app(database))
    response = first_client.post(
        "/pico/analyze",
        json={
            "metric_id": "cpu.load",
            "source": "local-agent",
            "values": [1.0, 2.0, 3.5],
        },
    )

    assert response.status_code == 200
    assert response.json()["persisted_observations"] == 3

    second_client = TestClient(create_app(database))
    history = second_client.get("/pico/metrics/cpu.load")
    assert history.status_code == 200
    payload = history.json()
    assert payload["metric_id"] == "cpu.load"
    assert [item["value"] for item in payload["observations"]] == [1.0, 2.0, 3.5]
    assert all(item["source"] == "local-agent" for item in payload["observations"])


def test_pico_api_history_limit_is_applied(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico-api.sqlite3"))
    response = client.post(
        "/pico/analyze",
        json={
            "metric_id": "memory.used",
            "source": "local-agent",
            "values": [10.0, 20.0, 30.0],
        },
    )
    assert response.status_code == 200

    history = client.get("/pico/metrics/memory.used?limit=2")
    assert history.status_code == 200
    assert [item["value"] for item in history.json()["observations"]] == [20.0, 30.0]


def test_pico_api_rejects_empty_series_and_invalid_history_limit(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "pico-api.sqlite3"))
    response = client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "local-agent", "values": []},
    )
    assert response.status_code == 422
    assert client.get("/pico/metrics/cpu.load?limit=0").status_code == 422
