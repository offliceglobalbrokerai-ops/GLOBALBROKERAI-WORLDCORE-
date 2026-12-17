from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_task_api_creates_lists_and_reads_task(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    response = client.post(
        "/tasks",
        json={"prompt": "hello", "provider": "ollama", "model": "qwen"},
    )
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"

    assert client.get("/tasks").json()["tasks"][0]["task_id"] == task["task_id"]
    assert client.get(f"/tasks/{task['task_id']}").json() == task


def test_task_api_validates_payload_and_unknown_task(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "api.sqlite3"))
    assert client.post("/tasks", json={"prompt": "", "provider": "ollama", "model": "qwen"}).status_code == 422
    assert client.get("/tasks/not-a-real-id").status_code == 404
