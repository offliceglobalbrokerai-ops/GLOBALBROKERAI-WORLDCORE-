from worldcore.intelligence import IntelligenceStore


def test_records_discovery_and_graph_relationships_persist(tmp_path):
    store = IntelligenceStore(tmp_path / "intelligence.sqlite")
    company = store.create_record(kind="company", name="Alpha", attributes={"tags": ["robotics", "eu"]})
    supplier = store.create_record(kind="supplier", name="Beta", attributes={"tags": ["robotics", "parts"]})
    assert store.discover("Alpha")[0]["record_id"] == company["record_id"]
    link = store.link_records(company["record_id"], supplier["record_id"], "buys_from")
    assert link["relation"] == "buys_from"
    assert len(store.list_links(company["record_id"])) == 1
    assert IntelligenceStore(tmp_path / "intelligence.sqlite").get_record(company["record_id"]) is not None


def test_matching_is_deterministic_and_excludes_source(tmp_path):
    store = IntelligenceStore(tmp_path / "matching.sqlite")
    first = store.create_record(kind="company", name="A", attributes={"tags": ["ai", "energy"]})
    store.create_record(kind="supplier", name="B", attributes={"tags": ["ai"]})
    matches = store.match(first["record_id"])
    assert matches[0]["record"]["name"] == "B"
    assert matches[0]["matched_terms"] == ["ai"]


def test_agent_registry_is_metadata_only_and_disabled_by_default(tmp_path):
    store = IntelligenceStore(tmp_path / "agents.sqlite")
    agent = store.register_agent(agent_id="research", name="Research", purpose="Research", capabilities=["search"])
    assert agent["enabled"] is False
    assert store.set_agent_enabled("research", True)["enabled"] is True


def test_approval_is_single_decision_and_auditable(tmp_path):
    store = IntelligenceStore(tmp_path / "approvals.sqlite")
    request = store.request_approval("publish_offer", {"record_id": "abc"}, "operator")
    decided = store.decide_approval(request["approval_id"], "approved", "admin", "checked")
    assert decided["status"] == "approved"
    assert decided["decided_by"] == "admin"
    try:
        store.decide_approval(request["approval_id"], "rejected", "admin")
    except ValueError as exc:
        assert "no longer pending" in str(exc)
    else:
        raise AssertionError("A completed approval must not be changed")


def test_monitoring_event_history(tmp_path):
    store = IntelligenceStore(tmp_path / "events.sqlite")
    event = store.record_event("market.signal", "company:abc", {"score": 0.8})
    assert store.list_events()[0]["event_id"] == event["event_id"]
