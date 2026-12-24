import json

import pytest

from worldcore.ai.omega_capabilities import OmegaCapabilityError, OmegaCapabilityRegistry


def test_catalog_has_500_functions_and_one_baseline_subfunction_each():
    registry = OmegaCapabilityRegistry()
    functions = registry.list_functions()
    assert len(functions) == 500
    for number in range(1, 501):
        function = registry.get_function(f"{number:03d}")
        assert len(function["subfunctions"]) == 2
        assert [sub["subfunction_id"] for sub in function["subfunctions"]] == [
            f"{number:03d}.01", f"{number:03d}.02"
        ]
    assert [item["function_id"] for item in functions] == [
        f"{number:03d}" for number in range(1, 501)
    ]
    assert all(item["subfunction_id"] == f"{item['function_id']}.01" for item in functions)


@pytest.mark.parametrize("function_id", ["001", "250", "500"])
def test_baseline_subfunction_validates_request_envelope(function_id):
    registry = OmegaCapabilityRegistry()
    result = registry.validate_subfunction_request(
        function_id,
        {
            "request_id": "req-1",
            "requested_by": "operator-1",
            "scope_id": "tenant-1",
            "payload": {"mode": "inspect"},
        },
    )
    assert result["valid"] is True
    assert result["function_id"] == function_id
    assert result["subfunction_id"] == f"{function_id}.01"
    assert result["normalized_request"]["payload"] == {"mode": "inspect"}
    assert result["domain_execution_status"] == "not_implemented"


@pytest.mark.parametrize(
    "request",
    [
        {},
        {"request_id": "x", "requested_by": "u", "scope_id": "s"},
        {
            "request_id": "x", "requested_by": "u", "scope_id": "s",
            "payload": {}, "unexpected": True,
        },
        {
            "request_id": "x", "requested_by": "u", "scope_id": "s",
            "payload": [],
        },
        {
            "request_id": "x", "requested_by": "u", "scope_id": "s",
            "payload": {"not_json": object()},
        },
    ],
)
def test_invalid_request_envelopes_are_rejected(request):
    with pytest.raises(OmegaCapabilityError):
        OmegaCapabilityRegistry().validate_subfunction_request("001", request)


def test_unknown_function_is_rejected():
    with pytest.raises(OmegaCapabilityError, match="Unknown OMEGA function"):
        OmegaCapabilityRegistry().get_subfunction("501")


def test_catalog_corruption_is_rejected(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"catalog_id": "OMEGA_MASTER_500", "functions": []}))
    with pytest.raises(OmegaCapabilityError, match="exactly 500"):
        OmegaCapabilityRegistry(path).list_functions()

@pytest.mark.parametrize("function_id", ["001", "250", "500"])
def test_second_subfunction_validates_result_envelope(function_id):
    registry = OmegaCapabilityRegistry()
    result = registry.validate_subfunction_result(
        function_id, "req-2", "tenant-1", {"accepted": True, "score": 1}
    )
    assert result["valid"] is True
    assert result["subfunction_id"] == f"{function_id}.02"
    assert result["checks"]["json_serializable"] is True
    assert result["domain_execution_status"] == "not_implemented"


@pytest.mark.parametrize(
    "request_id,scope_id,result",
    [
        ("", "tenant", {}),
        ("req", "", {}),
        ("req", "tenant", []),
        ("req", "tenant", {"bad": object()}),
    ],
)
def test_second_subfunction_rejects_invalid_results(request_id, scope_id, result):
    with pytest.raises(OmegaCapabilityError):
        OmegaCapabilityRegistry().validate_subfunction_result(
            "001", request_id, scope_id, result
        )



def test_second_subfunction_can_be_retrieved_by_id():
    subfunction = OmegaCapabilityRegistry().get_subfunction("001", "001.02")
    assert subfunction["operation"] == "validate_result"
