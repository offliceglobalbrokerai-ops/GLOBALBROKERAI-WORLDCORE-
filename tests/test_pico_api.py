from fastapi.testclient import TestClient

from worldcore.app import create_app


def authenticated_client(database):
    client = TestClient(create_app(database))
    registration = client.post("/auth/register", json={
        "email": "pico-user@example.test",
        "display_name": "PICO User",
        "password": "Correct-Horse-Battery-42!",
    })
    assert registration.status_code in (201, 409)
    login = client.post("/auth/login", json={
        "email": "pico-user@example.test",
        "password": "Correct-Horse-Battery-42!",
    })
    assert login.status_code == 200
    client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    return client


def test_pico_api_persists_series_and_returns_history_after_restart(tmp_path) -> None:
    database = tmp_path / "pico-api.sqlite3"
    first_client = authenticated_client(database)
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

    second_client = authenticated_client(database)
    history = second_client.get("/pico/metrics/cpu.load")
    assert history.status_code == 200
    payload = history.json()
    assert payload["metric_id"] == "cpu.load"
    assert [item["value"] for item in payload["observations"]] == [1.0, 2.0, 3.5]
    assert all(item["source"] == "local-agent" for item in payload["observations"])


def test_pico_api_history_limit_is_applied(tmp_path) -> None:
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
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
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
    response = client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "local-agent", "values": []},
    )
    assert response.status_code == 422
    assert client.get("/pico/metrics/cpu.load?limit=0").status_code == 422


def test_pico_api_deletes_metric_history_and_is_idempotent(tmp_path) -> None:
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
    response = client.post(
        "/pico/analyze",
        json={
            "metric_id": "disk.used",
            "source": "local-agent",
            "values": [4.0, 5.0],
        },
    )
    assert response.status_code == 200

    deleted = client.delete("/pico/metrics/disk.used")
    assert deleted.status_code == 200
    assert deleted.json() == {"metric_id": "disk.used", "deleted_observations": 2}
    assert client.get("/pico/metrics/disk.used").json()["observations"] == []

    repeated = client.delete("/pico/metrics/disk.used")
    assert repeated.status_code == 200
    assert repeated.json()["deleted_observations"] == 0


def test_pico_api_lists_metric_catalogue_with_counts_and_time_bounds(tmp_path) -> None:
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
    for metric_id, values in (("cpu.load", [1.0, 2.0]), ("memory.used", [8.0])):
        response = client.post(
            "/pico/analyze",
            json={"metric_id": metric_id, "source": "local-agent", "values": values},
        )
        assert response.status_code == 200

    catalogue = client.get("/pico/metrics")
    assert catalogue.status_code == 200
    metrics = catalogue.json()["metrics"]
    assert [item["metric_id"] for item in metrics] == ["cpu.load", "memory.used"]
    assert metrics[0]["observation_count"] == 2
    assert metrics[0]["source_count"] == 1
    assert metrics[0]["first_observed_at"] <= metrics[0]["last_observed_at"]
    assert metrics[1]["observation_count"] == 1



def test_pico_api_returns_summary_for_stored_metric(tmp_path) -> None:
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
    created = client.post(
        "/pico/analyze",
        json={"metric_id": "cpu.load", "source": "sensor-a", "values": [2.0, 4.0, 6.0]},
    )
    assert created.status_code == 200

    response = client.get("/pico/metrics/cpu.load/summary")
    assert response.status_code == 200
    summary = response.json()
    assert summary["sample_count"] == 3
    assert summary["observation_count"] == 3
    assert summary["mean"] == 4.0
    assert summary["direction"] == "increasing"


def test_pico_api_summary_returns_404_for_unknown_metric(tmp_path) -> None:
    client = authenticated_client(tmp_path / "pico-api.sqlite3")
    assert client.get("/pico/metrics/missing/summary").status_code == 404


def test_pico_api_requires_authentication(tmp_path):
    client = TestClient(create_app(tmp_path / "pico-unauth.sqlite3"))
    assert client.post("/pico/analyze", json={
        "metric_id": "private.metric", "source": "agent", "values": [1.0]
    }).status_code == 401
    assert client.get("/pico/metrics").status_code == 401



def test_pico_api_does_not_expose_personal_metrics_to_another_account(tmp_path):
    database = tmp_path / "pico-two-users.sqlite3"

    def login(email, name):
        client = TestClient(create_app(database))
        registration = client.post("/auth/register", json={
            "email": email,
            "display_name": name,
            "password": "Correct-Horse-Battery-42!",
        })
        assert registration.status_code == 201
        response = client.post("/auth/login", json={
            "email": email,
            "password": "Correct-Horse-Battery-42!",
        })
        assert response.status_code == 200
        client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})
        return client

    owner = login("owner@example.test", "Owner")
    other = login("other@example.test", "Other")
    created = owner.post("/pico/analyze", json={
        "metric_id": "private.metric", "source": "agent", "values": [7.0]
    })
    assert created.status_code == 200
    assert other.get("/pico/metrics/private.metric").json()["observations"] == []
    assert other.delete("/pico/metrics/private.metric").json()["deleted_observations"] == 0
    assert owner.get("/pico/metrics/private.metric").json()["observations"][0]["value"] == 7.0
