from worldcore.omega_function_registry import (
    PICO_OMEGA_CENTRAL_BRAIN_ID,
    OmegaFunctionRegistry,
)


def test_pico_omega_has_exactly_100_linked_subfunctions():
    registry = OmegaFunctionRegistry()
    report = registry.validate()
    items = registry.list_subfunctions()

    assert report == {
        "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
        "subfunction_count": 100,
        "linked_count": 100,
        "valid": True,
    }
    assert len(items) == 100
    assert [item["sequence"] for item in items] == list(range(1, 101))
    assert all(item["parent_function_id"] == PICO_OMEGA_CENTRAL_BRAIN_ID for item in items)
    assert len({item["function_id"] for item in items}) == 100


def test_pico_omega_subfunction_lookup_uses_stable_id():
    registry = OmegaFunctionRegistry()
    item = registry.get_subfunction(f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.001")

    assert item is not None
    assert item["name"] == "Příjem systémových příkazů"
    assert item["parent_function_id"] == PICO_OMEGA_CENTRAL_BRAIN_ID
