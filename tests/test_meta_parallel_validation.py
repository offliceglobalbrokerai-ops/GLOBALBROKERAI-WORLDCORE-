from datetime import datetime, timezone

from worldcore.meta_parallel_validation import MetaParallelValidationMatrix


def valid_record():
    return {
        "record_id": "record-001",
        "jurisdiction_id": "CZ",
        "module_id": "JUR-005",
        "schema_version": "1.0.0",
        "source_ref": "fixture://validation-test",
        "payload": {
            "effective_from": "2026-01-01",
            "effective_until": "2027-01-01",
            "relationships": [
                {"target_record_id": "record-002", "relation_type": "amends"}
            ],
        },
    }


def test_valid_record_passes_structural_validation(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    result = matrix.validate(valid_record())
    assert result["valid"] is True
    assert result["findings"] == []
    assert result["source_authenticity_verified"] is False


def test_required_fields_and_identifiers_are_checked(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    result = matrix.validate({"record_id": "bad id", "jurisdiction_id": "cz"})
    codes = {item["code"] for item in result["findings"]}
    assert "REQUIRED_FIELD_MISSING" in codes
    assert "INVALID_RECORD_ID" in codes
    assert "INVALID_JURISDICTION_ID" in codes


def test_jurisdiction_and_schema_allowlists_are_enforced(tmp_path):
    matrix = MetaParallelValidationMatrix(
        tmp_path / "quarantine.db",
        allowed_jurisdictions={"CZ"},
        allowed_schema_versions={"2.0.0"},
    )
    result = matrix.validate(valid_record())
    codes = {item["code"] for item in result["findings"]}
    assert "SCHEMA_VERSION_NOT_ALLOWED" in codes


def test_temporal_interval_must_be_ordered_and_timezone_aware(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    record = valid_record()
    record["payload"]["effective_from"] = "2027-01-01"
    record["payload"]["effective_until"] = "2026-01-01"
    result = matrix.validate(record)
    assert "TEMPORAL_INTERVAL_INVALID" in {
        item["code"] for item in result["findings"]
    }
    record["payload"]["effective_from"] = "2026-01-01T10:00:00"
    assert "INVALID_TEMPORAL_VALUE" in {
        item["code"] for item in matrix.validate(record)["findings"]
    }


def test_relationship_self_edges_and_duplicates_are_rejected(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    record = valid_record()
    record["payload"]["relationships"] = [
        {"target_record_id": "record-001", "relation_type": "cites"},
        {"target_record_id": "record-002", "relation_type": "amends"},
        {"target_record_id": "record-002", "relation_type": "amends"},
    ]
    codes = {item["code"] for item in matrix.validate(record)["findings"]}
    assert "SELF_RELATIONSHIP" in codes
    assert "DUPLICATE_RELATIONSHIP" in codes


def test_invalid_record_is_quarantined_idempotently(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    record = valid_record()
    record["jurisdiction_id"] = "cz"
    findings = matrix.validate(record)["findings"]
    first = matrix.quarantine(record, findings)
    second = matrix.quarantine(record, findings)
    assert first["created"] is True
    assert second["created"] is False
    stored = matrix.get_quarantined("record-001")
    assert stored["record"] == record
    assert matrix.quarantine_status()["quarantined_records"] == 1


def test_quarantine_rejects_conflicting_record_id(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    record = valid_record()
    matrix.quarantine(record, [{"code": "TEST"}])
    changed = valid_record()
    changed["payload"]["changed"] = True
    try:
        matrix.quarantine(changed, [{"code": "TEST"}])
    except ValueError as exc:
        assert "QUARANTINE_RECORD_ID_CONFLICT" in str(exc)
    else:
        raise AssertionError("expected quarantine conflict")


def test_relationship_container_and_source_reference_are_validated(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    record = valid_record()
    record["source_ref"] = "not-a-uri"
    record["payload"]["relationships"] = "invalid"
    codes = {item["code"] for item in matrix.validate(record)["findings"]}
    assert "SOURCE_REFERENCE_MALFORMED" in codes
    assert "RELATIONSHIPS_NOT_LIST" in codes


def test_non_object_record_is_rejected(tmp_path):
    matrix = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    result = matrix.validate(["not", "an", "object"])
    assert result["valid"] is False
    assert result["findings"][0]["code"] == "RECORD_NOT_OBJECT"
