from fastapi.testclient import TestClient

from worldcore.app import app

module_registry = app.state.module_registry

client = TestClient(app)


def test_kernel_module_listing_is_empty_by_default() -> None:
    response = client.get("/kernel/modules")
    assert response.status_code == 200
    assert response.json() == {"modules": []}


def test_kernel_module_listing_reports_registered_modules() -> None:
    class SampleModule:
        module_id = "sample-api-test"
        version = "1.0.0"

    module_registry.register(SampleModule())
    try:
        response = client.get("/kernel/modules")
        assert response.status_code == 200
        assert response.json() == {
            "modules": [
                {
                    "module_id": "sample-api-test",
                    "version": "1.0.0",
                    "state": "registered",
                }
            ]
        }
    finally:
        module_registry.disable("sample-api-test")
