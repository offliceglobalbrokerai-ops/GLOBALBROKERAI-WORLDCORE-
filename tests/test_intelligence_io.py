import pytest

from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO


def test_csv_import_requires_consent_and_tracks_source(tmp_path):
    store = IntelligenceStore(tmp_path / "data.sqlite")
    io_service = IntelligenceIO(tmp_path / "data.sqlite")
    csv_text = "kind,name,description,tags\ncompany,Northstar,Robotics maker,robotics;eu\nsupplier,Parts Co,Components,robotics"
    with pytest.raises(PermissionError):
        io_service.import_csv(store, source_id="partner-feed", csv_text=csv_text, consent_confirmed=False)
    result = io_service.import_csv(store, source_id="partner-feed", csv_text=csv_text, consent_confirmed=True)
    assert result["imported_count"] == 2
    assert len(io_service.list_sources()) == 1
    assert io_service.list_sources()[0]["consent_confirmed"] is True
    assert io_service.list_imports()[0]["row_count"] == 2


def test_csv_import_validates_headers_kinds_and_limits(tmp_path):
    store = IntelligenceStore(tmp_path / "data.sqlite")
    io_service = IntelligenceIO(tmp_path / "data.sqlite")
    with pytest.raises(ValueError, match="kind and name"):
        io_service.import_csv(store, source_id="x", csv_text="title\nA", consent_confirmed=True)
    with pytest.raises(ValueError, match="Invalid kind"):
        io_service.import_csv(store, source_id="x", csv_text="kind,name\nunknown,A", consent_confirmed=True)
    with pytest.raises(ValueError, match="1 MB"):
        io_service.import_csv(store, source_id="x", csv_text="x" * 1_000_001, consent_confirmed=True)


def test_csv_export_round_trip_safe_fields(tmp_path):
    store = IntelligenceStore(tmp_path / "data.sqlite")
    record = store.create_record(kind="company", name="Example, Inc.", description="Quoted \"description\"",
                                 attributes={"tags": ["energy", "eu"]}, source="manual")
    exported = IntelligenceIO.export_csv([record])
    assert '"Example, Inc."' in exported
    assert '"Quoted ""description"""' in exported
    assert "energy,eu" in exported


def test_csv_import_is_idempotent_per_source_and_reports_duplicates(tmp_path):
    path = tmp_path / "idempotent.sqlite"
    store = IntelligenceStore(path)
    service = IntelligenceIO(path)
    csv_text = "kind,name,description,tags\\ncompany,Northstar,Robotics,eu"

    first = service.import_csv(
        store, source_id="registry-a", csv_text=csv_text, consent_confirmed=True
    )
    second = service.import_csv(
        store, source_id="registry-a", csv_text=csv_text, consent_confirmed=True
    )

    assert first["imported_count"] == 1
    assert first["skipped_duplicates"] == 0
    assert second["imported_count"] == 0
    assert second["skipped_duplicates"] == 1
    assert len(store.list_records(kind="company")) == 1
    assert service.list_sources()[0]["imported_records"] == 1


def test_csv_import_deduplicates_names_case_insensitively(tmp_path):
    path = tmp_path / "case.sqlite"
    store = IntelligenceStore(path)
    service = IntelligenceIO(path)
    csv_text = "kind,name\\ncompany,Northstar\\ncompany,NORTHSTAR"

    result = service.import_csv(
        store, source_id="registry-a", csv_text=csv_text, consent_confirmed=True
    )

    assert result["imported_count"] == 1
    assert result["skipped_duplicates"] == 1
