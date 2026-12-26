from __future__ import annotations

from worldcore.web_development import (
    get_web_development_catalogue,
    get_web_development_snapshot,
    inspect_web_development_toolchains,
)


def test_catalogue_contains_frontend_backend_databases_and_apis():
    catalogue = get_web_development_catalogue()
    sections = {section["id"]: section for section in catalogue}
    assert {"frontend", "backend", "engineering"} <= set(sections)

    frontend_groups = {group["id"]: group for group in sections["frontend"]["groups"]}
    assert {"frontend-languages", "frontend-frameworks", "frontend-libraries"} <= set(frontend_groups)
    frontend_names = {
        item["name"]
        for group in frontend_groups.values()
        for item in group["items"]
    }
    assert {"HTML5", "CSS3", "JavaScript", "React", "Vue", "Next.js", "shadcn/ui", "Tailwind CSS", "Bootstrap"} <= frontend_names

    backend_groups = {group["id"]: group for group in sections["backend"]["groups"]}
    backend_names = {
        item["name"]
        for group in backend_groups.values()
        for item in group["items"]
    }
    assert {"Node.js", "Python", "PHP", "TypeScript", "Java", "MySQL", "MongoDB", "PostgreSQL", "REST", "GraphQL"} <= backend_names


def test_catalogue_is_detached_from_internal_data():
    first = get_web_development_catalogue()
    first[0]["groups"][0]["items"][0]["features"].append("mutated")
    second = get_web_development_catalogue()
    assert "mutated" not in second[0]["groups"][0]["items"][0]["features"]


def test_toolchain_discovery_uses_availability_statuses(monkeypatch):
    monkeypatch.setattr("worldcore.web_development.shutil.which", lambda command: "/hidden/path" if command == "node" else None)
    results = inspect_web_development_toolchains()
    node = next(item for item in results if item["item"] == "javascript")
    html = next(item for item in results if item["item"] == "html5")
    assert node["status"] == "available"
    assert node["available_tools"] == ["node"]
    assert html["status"] == "not_applicable"
    assert all("path" not in item for item in results)


def test_snapshot_reports_tree_counts_and_safe_discovery():
    snapshot = get_web_development_snapshot()
    assert snapshot["service"] == "worldcore.web_development"
    assert snapshot["summary"]["sections"] == 3
    assert snapshot["summary"]["items"] >= 20
    assert snapshot["safety"] == {
        "installs_packages": False,
        "downloads_runtimes": False,
        "executes_compilers": False,
        "executes_user_code": False,
        "starts_database_services": False,
        "exposes_absolute_paths": False,
    }


def test_web_development_catalogue_api_is_read_only_and_available_to_ide(tmp_path):
    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    client = TestClient(create_app(database_path=tmp_path / "web-development-api.sqlite3"))
    response = client.get("/web-development/catalogue")

    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "worldcore.web_development"
    assert payload["summary"]["sections"] == 3
    assert payload["safety"]["executes_user_code"] is False
    assert payload["safety"]["installs_packages"] is False
