from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry


def source(**overrides):
    values = dict(
        source_id="cz-esbirka",
        jurisdiction_id="CZ",
        publisher="Ministerstvo vnitra ČR",
        base_url="https://e-sbirka.gov.cz/",
        access_method="web",
        authority_level="official",
        status="unverified",
        authentication_required=None,
        limitations=("API credentials not configured",),
    )
    values.update(overrides)
    return LegalSource(**values)


def test_register_and_read_source(tmp_path):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    saved = registry.register(source(), version=1)
    assert saved["source_id"] == "cz-esbirka"
    assert saved["authority_level"] == "official"
    assert saved["status"] == "unverified"
    assert registry.get("cz-esbirka")["record_id"] == saved["record_id"]


def test_source_versions_are_immutable(tmp_path):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    first = registry.register(source(), version=1)
    registry.register(source(status="reviewed", checked_at="2026-12-20T08:00:00Z"), version=2)
    assert registry.get("cz-esbirka")["version"] == 2
    assert registry.get("cz-esbirka", version=1)["record_id"] == first["record_id"]


def test_non_increasing_version_rejected(tmp_path):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    registry.register(source(), version=1)
    try:
        registry.register(source(), version=1)
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate version accepted")


def test_rejects_non_https_or_embedded_credentials():
    for url in ("http://example.org", "https://user:secret@example.org"):
        try:
            LegalSourceRegistry(":memory:").register(source(base_url=url), version=1)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe URL accepted")


def test_rejects_invalid_temporal_coverage():
    invalid = source(
        coverage_start="2026-12-20T00:00:00Z",
        coverage_end="2026-01-01T00:00:00Z",
    )
    try:
        LegalSourceRegistry(":memory:").register(invalid, version=1)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid temporal range accepted")


def test_rejects_naive_timestamps():
    try:
        LegalSourceRegistry(":memory:").register(
            source(checked_at="2026-12-20T08:00:00"), version=1
        )
    except ValueError:
        pass
    else:
        raise AssertionError("timezone-naive timestamp accepted")


def test_filters_by_jurisdiction_and_latest_status(tmp_path):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    registry.register(source(), version=1)
    registry.register(source(status="retired"), version=2)
    registry.register(source(source_id="us-courts", jurisdiction_id="US"), version=1)
    assert [x["source_id"] for x in registry.list_sources(jurisdiction_id="US")] == ["us-courts"]
    assert registry.get("cz-esbirka")["status"] == "retired"
    assert len(registry.list_sources(include_retired=True)) == 2


def test_status_does_not_claim_verification_or_coverage():
    status = LegalSourceRegistry(":memory:").registry_status()
    assert status["source_count"] == 0
    assert status["all_sources_verified"] is False
