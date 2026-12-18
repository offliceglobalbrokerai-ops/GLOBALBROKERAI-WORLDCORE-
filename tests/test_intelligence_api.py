from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_intelligence_data_discovery_graph_and_matching_api(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    first = client.post("/intelligence/records", json={
        "kind": "company", "name": "Northstar Robotics",
        "attributes": {"tags": ["robotics", "automation"]}, "source": "manual"
    })
    second = client.post("/intelligence/records", json={
        "kind": "supplier", "name": "Motion Parts",
        "attributes": {"tags": ["robotics", "components"]}, "source": "catalogue"
    })
    assert first.status_code == 201 and second.status_code == 201
    first_id, second_id = first.json()["record_id"], second.json()["record_id"]
    assert client.get("/intelligence/discover?q=Northstar").json()["results"][0]["record_id"] == first_id
    assert client.get(f"/intelligence/match/{first_id}").json()["matches"][0]["record"]["record_id"] == second_id
    linked = client.post("/intelligence/graph/links", json={
        "source_id": first_id, "target_id": second_id, "relation": "sources_parts_from"
    })
    assert linked.status_code == 201
    assert len(client.get(f"/intelligence/graph/links?record_id={first_id}").json()["links"]) == 1


def test_agent_registry_approval_and_monitoring_api(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    agent = client.post("/intelligence/agents", json={
        "agent_id": "market-watch", "name": "Market Watch",
        "purpose": "Track signals", "capabilities": ["monitor"]
    })
    assert agent.status_code == 201
    assert agent.json()["enabled"] is False
    assert client.post("/intelligence/agents/market-watch/enable").json()["enabled"] is True

    approval = client.post("/intelligence/approvals", json={
        "action": "publish_listing", "payload": {"listing_id": "L-1"},
        "requested_by": "operator"
    })
    assert approval.status_code == 201
    approval_id = approval.json()["approval_id"]
    decision = client.post(f"/intelligence/approvals/{approval_id}/decision", json={
        "decision": "approved", "decided_by": "admin", "note": "Reviewed"
    })
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert client.post(f"/intelligence/approvals/{approval_id}/decision", json={
        "decision": "rejected", "decided_by": "admin"
    }).status_code == 409

    event = client.post("/intelligence/events", json={
        "event_type": "tender.discovered", "subject": "tender:42",
        "details": {"region": "EU"}
    })
    assert event.status_code == 201
    assert client.get("/intelligence/events").json()["events"][0]["event_id"] == event.json()["event_id"]


def test_intelligence_api_validation_and_missing_entities(tmp_path):
    client = TestClient(create_app(tmp_path / "intelligence.sqlite"))
    assert client.post("/intelligence/records", json={
        "kind": "unknown", "name": "Invalid"
    }).status_code == 422
    assert client.get("/intelligence/match/missing").status_code == 404
    assert client.get("/intelligence/discover?q=").status_code == 422
    assert client.post("/intelligence/graph/links", json={
        "source_id": "missing-a", "target_id": "missing-b", "relation": "related"
    }).status_code == 404


def test_opportunity_intelligence_recommendations_and_network_api(tmp_path):
    client = TestClient(create_app(tmp_path / "opportunity-api.sqlite"))
    opportunity = client.post("/intelligence/records", json={
        "kind": "opportunity", "name": "Robotics procurement",
        "attributes": {"tags": ["robotics", "automation"], "industry": ["manufacturing"],
                       "potential": 80, "value": 70, "urgency": 60, "risk": 20},
    })
    supplier = client.post("/intelligence/records", json={
        "kind": "supplier", "name": "Robotics supplier",
        "attributes": {"tags": ["robotics", "automation"], "industry": ["manufacturing"]},
    })
    assert opportunity.status_code == 201 and supplier.status_code == 201
    opportunity_id = opportunity.json()["record_id"]
    supplier_id = supplier.json()["record_id"]

    recommendations = client.get(
        f"/intelligence/opportunities/{opportunity_id}/recommendations"
    )
    assert recommendations.status_code == 200
    assert recommendations.json()["recommendations"][0]["record"]["record_id"] == supplier_id

    network = client.get(f"/intelligence/opportunities/{opportunity_id}/network")
    assert network.status_code == 200
    assert network.json()["opportunity"]["record_id"] == opportunity_id

    scores = client.get("/intelligence/opportunities/scores")
    assert scores.status_code == 200
    assert scores.json()["opportunities"][0]["record"]["record_id"] == opportunity_id

    assert client.get("/intelligence/opportunities/missing/recommendations").status_code == 404
    assert client.get(f"/intelligence/opportunities/{opportunity_id}/recommendations?limit=0").status_code == 422




def test_opportunity_evidence_bundle_connects_signals_and_keeps_candidates_unlinked(tmp_path):
    client = TestClient(create_app(tmp_path / "opportunity-evidence.sqlite"))
    opportunity = client.post("/intelligence/records", json={
        "kind": "opportunity", "name": "Regional robotics procurement",
        "description": "Robotics automation tender for manufacturing",
        "attributes": {"tags": ["robotics", "automation"]},
    })
    unrelated = client.post("/intelligence/records", json={
        "kind": "opportunity", "name": "Organic food distribution",
        "attributes": {"tags": ["agriculture", "food"]},
    })
    assert opportunity.status_code == unrelated.status_code == 201
    opportunity_id = opportunity.json()["record_id"]
    unrelated_id = unrelated.json()["record_id"]

    signal = client.post("/intelligence/signals", json={
        "signal_type": "tender_opportunity",
        "subject": "Regional robotics procurement",
        "summary": "A robotics automation procurement notice.",
        "source_name": "Public tender portal",
        "source_reference": "https://tenders.example.test/robotics/1",
        "entities": ["robotics automation"],
    })
    assert signal.status_code == 201
    event_id = signal.json()["event_id"]

    response = client.get("/intelligence/opportunities/evidence-bundles")
    assert response.status_code == 200
    payload = response.json()
    by_id = {item["opportunity"]["record_id"]: item for item in payload["bundles"]}
    assert by_id[opportunity_id]["signal_count"] == 1
    assert by_id[unrelated_id]["signal_count"] == 0
    evidence = by_id[opportunity_id]["signals"][0]
    assert evidence["event_id"] == event_id
    assert evidence["association_status"] == "candidate_only"
    assert evidence["source_provenance"]["evidence"]["source_host"] == "tenders.example.test"
    assert evidence["verification_status"] == "unverified"
    assert client.get(f"/intelligence/graph/links?record_id={opportunity_id}").json()["links"] == []
    assert client.get("/intelligence/opportunities/evidence-bundles?per_opportunity_limit=0").status_code == 422

def test_market_signal_api_preserves_provenance_and_unverified_status(tmp_path):
    client = TestClient(create_app(tmp_path / "market-signals.sqlite"))
    response = client.post("/intelligence/signals", json={
        "signal_type": "tender_opportunity",
        "subject": "Regional robotics procurement",
        "summary": "A public notice indicates planned procurement activity.",
        "source_name": "Public procurement portal",
        "source_reference": "https://example.test/tender/123",
        "observed_at": "2026-12-18T10:00:00Z",
        "geography": "EU",
        "confidence": 0.72,
        "entities": ["robotics", "manufacturing"],
        "details": {"notice_id": "123"},
    })
    assert response.status_code == 201
    saved = response.json()
    assert saved["event_type"] == "market.signal"
    assert saved["details"]["source_name"] == "Public procurement portal"
    assert saved["details"]["source_reference"] == "https://example.test/tender/123"
    assert saved["details"]["verification_status"] == "unverified"
    listed = client.get("/intelligence/signals")
    assert listed.status_code == 200
    assert listed.json()["signals"][0]["event_id"] == saved["event_id"]

    assert client.post("/intelligence/signals", json={
        "signal_type": "invalid", "subject": "bad", "summary": "bad",
        "source_name": "source", "source_reference": "ref", "confidence": 1.5,
    }).status_code == 422


def test_market_signal_analysis_groups_sources_without_claiming_verification(tmp_path):
    client = TestClient(create_app(tmp_path / "market-signal-analysis.sqlite"))
    base = {
        "signal_type": "tender_opportunity",
        "summary": "Procurement notice for robotics components.",
        "source_reference": "https://example.test/notice",
        "geography": "EU",
        "confidence": 0.8,
    }
    first = client.post("/intelligence/signals", json={
        **base, "subject": "Regional Robotics Procurement",
        "source_name": "Portal A",
    })
    second = client.post("/intelligence/signals", json={
        **base, "subject": "regional robotics procurement!",
        "source_name": "Portal B",
        "source_reference": "https://other.example.test/notice",
    })
    assert first.status_code == 201 and second.status_code == 201

    response = client.get("/intelligence/signals/analysis")
    assert response.status_code == 200
    result = response.json()
    assert result["group_count"] == 1
    group = result["groups"][0]
    assert group["occurrences"] == 2
    assert group["distinct_source_count"] == 2
    assert group["triage"] == "multi_source_candidate"
    assert group["verification_status"] == "unverified"
    assert "do not prove independent sourcing" in result["limitations"][0]
    assert client.get("/intelligence/signals/analysis?limit=0").status_code == 422


def test_market_signal_integrity_fingerprint_detects_tampering(tmp_path):
    client = TestClient(create_app(tmp_path / "market-signal-integrity.sqlite"))
    response = client.post("/intelligence/signals", json={
        "signal_type": "market_change",
        "subject": "Battery material demand",
        "summary": "Demand is increasing.",
        "source_name": "Industry bulletin",
        "source_reference": "https://example.test/bulletin",
    })
    assert response.status_code == 201
    event_id = response.json()["event_id"]

    intact = client.get(f"/intelligence/signals/{event_id}/integrity")
    assert intact.status_code == 200
    assert intact.json()["integrity_status"] == "intact"
    assert intact.json()["algorithm"] == "sha256"
    assert intact.json()["verification_status"] == "unverified"
    assert "does not verify the source" in intact.json()["meaning"]


def test_market_signal_analysis_uses_url_host_and_marks_unresolved_sources(tmp_path):
    client = TestClient(create_app(tmp_path / "market-source-hosts.sqlite"))
    common = {
        "signal_type": "market_change",
        "summary": "A reported change.",
        "subject": "Industrial sensor demand",
    }
    one = client.post("/intelligence/signals", json={
        **common, "source_name": "Same publisher",
        "source_reference": "https://WWW.Example.com/reports/one",
    })
    two = client.post("/intelligence/signals", json={
        **common, "source_name": "Different label",
        "source_reference": "https://example.com:443/reports/two",
    })
    unresolved = client.post("/intelligence/signals", json={
        **common, "subject": "Unresolved source item",
        "source_name": "Manual reference", "source_reference": "not-a-url",
    })
    assert one.status_code == two.status_code == unresolved.status_code == 201
    assert one.json()["details"]["source_host"] == "www.example.com"
    assert two.json()["details"]["source_host"] == "example.com"

    analysis = client.get("/intelligence/signals/analysis").json()
    grouped = next(group for group in analysis["groups"] if group["normalized_subject"] == "industrial sensor demand")
    assert grouped["distinct_source_count"] == 2
    unresolved_group = next(group for group in analysis["groups"] if group["normalized_subject"] == "unresolved source item")
    assert unresolved_group["triage"] == "source_identity_unresolved"
    assert unresolved_group["verification_status"] == "unverified"


def test_market_signal_analysis_prefers_explicit_publisher_identity(tmp_path):
    client = TestClient(create_app(tmp_path / "market-publisher-identity.sqlite"))
    common = {
        "signal_type": "market_change",
        "summary": "A reported market change.",
        "subject": "Industrial robotics demand",
        "source_publisher_id": " Publisher-Group-42 ",
    }
    one = client.post("/intelligence/signals", json={
        **common, "source_name": "Publisher site",
        "source_reference": "https://news.publisher.example/article",
    })
    two = client.post("/intelligence/signals", json={
        **common, "source_name": "Publisher subsite",
        "source_reference": "https://data.publisher.example/report",
    })
    assert one.status_code == two.status_code == 201
    assert one.json()["details"]["source_publisher_id"] == "publisher-group-42"
    analysis = client.get("/intelligence/signals/analysis").json()
    group = next(item for item in analysis["groups"] if item["normalized_subject"] == "industrial robotics demand")
    assert group["distinct_source_count"] == 1
    assert group["triage"] == "single_source"


def test_publisher_registry_resolves_only_explicitly_registered_hosts(tmp_path):
    client = TestClient(create_app(tmp_path / "publisher-registry.sqlite"))
    registered = client.post("/intelligence/publishers", json={
        "publisher_id": "publisher-42",
        "canonical_name": "Example Research Group",
        "hosts": ["News.Example.test", "data.example.test"],
        "evidence_note": "Manually reviewed publisher ownership evidence.",
    })
    assert registered.status_code == 201
    assert registered.json()["hosts"] == ["data.example.test", "news.example.test"]

    known = client.post("/intelligence/signals", json={
        "signal_type": "market_change", "subject": "Robotics demand",
        "summary": "Demand is increasing.", "source_name": "News site",
        "source_reference": "https://news.example.test/article",
    })
    unknown = client.post("/intelligence/signals", json={
        "signal_type": "market_change", "subject": "Robotics demand",
        "summary": "A second report.", "source_name": "Unknown subdomain",
        "source_reference": "https://other.example.test/article",
    })
    assert known.status_code == unknown.status_code == 201
    assert known.json()["details"]["source_publisher_id"] == "publisher-42"
    assert known.json()["details"]["source_identity_method"] == "registered_exact_host"
    assert unknown.json()["details"]["source_publisher_id"] is None
    assert unknown.json()["details"]["source_identity_method"] == "exact_host_fallback"

    listed = client.get("/intelligence/publishers")
    assert listed.status_code == 200
    assert listed.json()["publishers"][0]["publisher_id"] == "publisher-42"


def test_publisher_registry_rejects_duplicate_host_and_invalid_host(tmp_path):
    client = TestClient(create_app(tmp_path / "publisher-registry-validation.sqlite"))
    payload = {"publisher_id": "pub-a", "canonical_name": "Publisher A", "hosts": ["news.example.test"]}
    assert client.post("/intelligence/publishers", json=payload).status_code == 201
    duplicate = client.post("/intelligence/publishers", json={
        "publisher_id": "pub-b", "canonical_name": "Publisher B", "hosts": ["news.example.test"]
    })
    invalid = client.post("/intelligence/publishers", json={
        "publisher_id": "pub-c", "canonical_name": "Publisher C", "hosts": ["https://bad.example.test/path"]
    })
    assert duplicate.status_code == 409
    assert invalid.status_code == 409


def test_market_signal_provenance_returns_stable_evidence_fingerprint(tmp_path):
    client = TestClient(create_app(tmp_path / "market-signal-provenance.sqlite"))
    created = client.post("/intelligence/signals", json={
        "signal_type": "market_change",
        "subject": "Industrial battery demand",
        "summary": "Demand reportedly increased.",
        "source_name": "Industry bulletin",
        "source_reference": "https://bulletin.example.test/reports/demand",
        "observed_at": "2026-12-18T10:00:00Z",
    })
    assert created.status_code == 201
    event_id = created.json()["event_id"]
    provenance = client.get(f"/intelligence/signals/{event_id}/provenance")
    assert provenance.status_code == 200
    body = provenance.json()
    assert body["provenance_status"] == "source_reference_present"
    assert body["evidence"]["source_host"] == "bulletin.example.test"
    assert body["evidence"]["source_reference"] == "https://bulletin.example.test/reports/demand"
    assert len(body["evidence_sha256"]) == 64
    assert body["verification_status"] == "unverified"
    assert "does not prove source authenticity" in body["meaning"]
    again = client.get(f"/intelligence/signals/{event_id}/provenance")
    assert again.json()["evidence_sha256"] == body["evidence_sha256"]


def test_market_signal_provenance_does_not_expose_other_event(tmp_path):
    client = TestClient(create_app(tmp_path / "market-signal-provenance-not-found.sqlite"))
    missing = client.get("/intelligence/signals/not-an-event/provenance")
    assert missing.status_code == 404


def test_market_signal_conflict_detection_exposes_opposing_claims(tmp_path):
    client = TestClient(create_app(tmp_path / "market-conflicts.sqlite"))
    base = {
        "signal_type": "market_change",
        "subject": "Industrial battery demand",
        "source_reference": "https://source.example.test/report",
    }
    up = client.post("/intelligence/signals", json={
        **base, "summary": "Demand increased across the region.",
        "source_name": "Source A",
    })
    down = client.post("/intelligence/signals", json={
        **base, "summary": "Demand decreased across the region.",
        "source_name": "Source B",
        "source_reference": "https://other.example.test/report",
    })
    assert up.status_code == down.status_code == 201
    result = client.get("/intelligence/signals/conflicts")
    assert result.status_code == 200
    body = result.json()
    assert body["conflict_count"] == 1
    conflict = body["conflicts"][0]
    assert conflict["conflict_type"] == "opposing_lexical_polarity"
    assert conflict["positive_claims"][0]["event_id"] == up.json()["event_id"]
    assert conflict["negative_claims"][0]["event_id"] == down.json()["event_id"]
    assert conflict["verification_status"] == "unverified"
    assert "not proof" in body["limitations"][2]


def test_market_signal_conflict_detection_ignores_unknown_polarity(tmp_path):
    client = TestClient(create_app(tmp_path / "market-conflicts-neutral.sqlite"))
    payload = {
        "signal_type": "market_change",
        "subject": "Copper demand",
        "summary": "The market report was published today.",
        "source_name": "Source",
        "source_reference": "https://source.example.test/report",
    }
    assert client.post("/intelligence/signals", json=payload).status_code == 201
    result = client.get("/intelligence/signals/conflicts")
    assert result.status_code == 200
    assert result.json()["conflict_count"] == 0



def test_market_signal_timeline_orders_observations_by_timestamp(tmp_path):
    client = TestClient(create_app(tmp_path / "market-timeline.sqlite"))
    common = {
        "signal_type": "market_change",
        "subject": "Industrial battery demand",
        "source_name": "Industry bulletin",
        "source_reference": "https://bulletin.example.test/report",
    }
    later = client.post("/intelligence/signals", json={
        **common, "summary": "Demand decreased in the latest report.",
        "observed_at": "2026-12-18T12:00:00Z",
    })
    earlier = client.post("/intelligence/signals", json={
        **common, "summary": "Demand increased in the earlier report.",
        "observed_at": "2026-12-17T12:00:00Z",
    })
    assert later.status_code == earlier.status_code == 201
    result = client.get("/intelligence/signals/timeline")
    assert result.status_code == 200
    body = result.json()
    assert body["timeline_count"] == 1
    history = body["timelines"][0]["history"]
    assert history[0]["event_id"] == earlier.json()["event_id"]
    assert history[1]["event_id"] == later.json()["event_id"]
    assert history[0]["temporal_relation"] == "first_observation"
    assert history[1]["temporal_relation"] == "later_observation"
    assert "rather than a factual contradiction" in body["timelines"][0]["interpretation"]


def test_market_signal_timeline_reports_missing_or_invalid_times(tmp_path):
    client = TestClient(create_app(tmp_path / "market-timeline-invalid.sqlite"))
    created = client.post("/intelligence/signals", json={
        "signal_type": "market_change", "subject": "Copper demand",
        "summary": "A report without an observation timestamp.",
        "source_name": "Source", "source_reference": "https://source.example.test/report",
    })
    assert created.status_code == 201
    result = client.get("/intelligence/signals/timeline")
    assert result.status_code == 200
    assert result.json()["invalid_or_missing_timestamp_count"] == 0
    assert result.json()["timeline_count"] == 1


def test_market_signal_verification_assessment_scores_evidence_completeness_only(tmp_path):
    client = TestClient(create_app(tmp_path / "verification-assessment.sqlite"))
    created = client.post("/intelligence/signals", json={
        "signal_type": "market_change",
        "subject": "Industrial battery demand",
        "summary": "A detailed report describes a measurable change in demand across the regional industrial battery market.",
        "source_name": "Industry bulletin",
        "source_reference": "https://bulletin.example.test/reports/demand",
        "observed_at": "2026-12-18T10:00:00Z",
    })
    assert created.status_code == 201
    result = client.get("/intelligence/signals/verification-assessment")
    assert result.status_code == 200
    body = result.json()
    assert body["assessment_count"] == 1
    assessment = body["assessments"][0]
    assert assessment["event_id"] == created.json()["event_id"]
    assert assessment["evidence_completeness_score"] == 85
    assert assessment["verification_status"] == "unverified"
    assert assessment["assessment_type"] == "evidence_completeness_only"
    assert "factual truth" in assessment["explanation"]


def test_market_signal_verification_assessment_handles_missing_evidence(tmp_path):
    client = TestClient(create_app(tmp_path / "verification-assessment-minimal.sqlite"))
    created = client.post("/intelligence/signals", json={
        "signal_type": "market_change", "subject": "Copper demand",
        "summary": "Short note.", "source_name": "Source",
        "source_reference": "not-a-valid-url",
    })
    assert created.status_code == 201
    result = client.get("/intelligence/signals/verification-assessment")
    assert result.status_code == 200
    assessment = result.json()["assessments"][0]
    assert assessment["evidence_completeness_score"] == 0
    assert "source_reference" in assessment["missing_evidence"]
    assert assessment["verification_status"] == "unverified"


def test_signal_review_is_append_only_and_requires_valid_transitions(tmp_path):
    store = IntelligenceStore(tmp_path / "signal-reviews.sqlite")
    signal = store.record_event("market.signal", "Battery demand", {"summary": "Claim"})
    evidence = store.record_event("market.signal", "Battery shipments", {"summary": "Evidence"})
    with pytest.raises(ValueError):
        store.record_signal_review(signal["event_id"], "supported", "Premature decision", [], "reviewer-1")
    first = store.record_signal_review(
        signal["event_id"], "under_review", "Review started", [evidence["event_id"]], "reviewer-1"
    )
    second = store.record_signal_review(
        signal["event_id"], "supported", "Evidence supports this claim", [evidence["event_id"]], "reviewer-2"
    )
    history = store.list_signal_reviews(signal["event_id"])
    assert [item["decision"] for item in history] == ["under_review", "supported"]
    assert history[0]["review_id"] == first["review_id"]
    assert history[1]["review_id"] == second["review_id"]
    with pytest.raises(ValueError):
        store.record_signal_review(signal["event_id"], "rejected", "Invalid direct transition", [], "reviewer-3")


def test_signal_review_rejects_unknown_or_cross_scope_evidence(tmp_path):
    store = IntelligenceStore(tmp_path / "signal-reviews-isolation.sqlite")
    signal_a = store.record_tenant_event("org-a", "market.signal", "Claim A", {})
    evidence_b = store.record_tenant_event("org-b", "market.signal", "Evidence B", {})
    with pytest.raises(KeyError):
        store.record_signal_review(
            signal_a["event_id"], "under_review", "Start review", [evidence_b["event_id"]], "reviewer-a", "org-a"
        )
    with pytest.raises(KeyError):
        store.record_signal_review(
            "missing-event", "under_review", "Start review", [], "reviewer-a", "org-a"
        )
    created = store.record_signal_review(
        signal_a["event_id"], "under_review", "Tenant-local review", [], "reviewer-a", "org-a"
    )
    assert created["tenant_id"] == "org-a"
    assert store.list_signal_reviews(signal_a["event_id"], "org-a")[0]["reviewer_id"] == "reviewer-a"
    assert store.list_signal_reviews(signal_a["event_id"], "org-b") == []
    assert store.list_signal_reviews(signal_a["event_id"]) == []


def test_signal_review_rejects_self_evidence_and_duplicate_evidence(tmp_path):
    store = IntelligenceStore(tmp_path / "signal-reviews-evidence.sqlite")
    signal = store.record_event("market.signal", "Claim", {})
    with pytest.raises(ValueError):
        store.record_signal_review(signal["event_id"], "under_review", "Review", [signal["event_id"]], "reviewer")


def test_signal_review_history_cannot_be_updated_or_deleted(tmp_path):
    import sqlite3

    store = IntelligenceStore(tmp_path / "signal-reviews-immutable.sqlite")
    signal = store.record_event("market.signal", "Claim", {})
    review = store.record_signal_review(
        signal["event_id"], "under_review", "Initial review", [], "reviewer"
    )
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE intelligence_signal_reviews SET rationale='rewritten' WHERE review_id=?",
                       (review["review_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM intelligence_signal_reviews WHERE review_id=?",
                       (review["review_id"],))


def test_market_signal_forecast_uses_numeric_observations_and_labels_estimates(tmp_path):
    client = TestClient(create_app(tmp_path / "market-forecast.sqlite"))
    common = {
        "signal_type": "market_metric", "subject": "Industrial battery demand",
        "source_name": "Industry bulletin", "source_reference": "https://bulletin.example.test/metric",
    }
    for day, value in (("2026-12-01T00:00:00Z", 100), ("2026-12-08T00:00:00Z", 110),
                       ("2026-12-15T00:00:00Z", 120)):
        response = client.post("/intelligence/signals", json={
            **common, "summary": "Reported numeric metric.", "observed_at": day,
            "details": {"unit": "index", "geography": "EU", "metric_value": value},
        })
        assert response.status_code == 201
    result = client.get("/intelligence/signals/forecast?horizon_days=7")
    assert result.status_code == 200
    forecast = next(item for item in result.json()["forecasts"] if item["subject"] == "industrial battery demand")
    assert forecast["forecast_status"] == "baseline_estimate"
    assert forecast["forecast_value"] == 130.0
    assert forecast["trend"] == "rising"
    assert forecast["verification_status"] == "unverified"
    assert forecast["forecast_reliability_label"] == "low"
    assert client.get("/intelligence/signals/forecast?horizon_days=0").status_code == 422


def test_market_signal_forecast_marks_sparse_series_insufficient(tmp_path):
    client = TestClient(create_app(tmp_path / "market-forecast-sparse.sqlite"))
    response = client.post("/intelligence/signals", json={
        "signal_type": "market_metric", "subject": "Copper demand",
        "summary": "One numeric observation.", "source_name": "Source",
        "source_reference": "https://source.example.test/metric",
        "observed_at": "2026-12-10T00:00:00Z",
        "details": {"metric_value": 42, "unit": "index"},
    })
    assert response.status_code == 201
    result = client.get("/intelligence/signals/forecast")
    assert result.status_code == 200
    forecast = next(item for item in result.json()["forecasts"] if item["subject"] == "copper demand")
    assert forecast["forecast_status"] == "insufficient_data"
    assert forecast["forecast_value"] is None


def test_market_signal_anomaly_detector_flags_outlier_against_prior_history(tmp_path):
    client = TestClient(create_app(tmp_path / "market-anomalies.sqlite"))
    common = {
        "signal_type": "market_metric", "subject": "Copper spot index",
        "summary": "Reported numeric metric.", "source_name": "Market bulletin",
        "source_reference": "https://bulletin.example.test/copper",
    }
    values = [100, 101, 99, 100, 102, 98, 160]
    for day, value in enumerate(values, start=1):
        response = client.post("/intelligence/signals", json={
            **common, "observed_at": f"2026-11-{day:02d}T00:00:00Z",
            "details": {"unit": "index", "geography": "EU", "metric_value": value},
        })
        assert response.status_code == 201
    result = client.get("/intelligence/signals/anomalies")
    assert result.status_code == 200
    body = result.json()
    assert body["anomaly_count"] == 1
    anomaly = body["anomalies"][0]
    assert anomaly["observed_value"] == 160
    assert anomaly["direction"] == "above_baseline"
    assert anomaly["anomaly_status"] == "review_candidate"
    assert anomaly["verification_status"] == "unverified"
    assert client.get("/intelligence/signals/anomalies?minimum_history=2").status_code == 422


def test_market_signal_anomaly_detector_requires_prior_history(tmp_path):
    client = TestClient(create_app(tmp_path / "market-anomalies-sparse.sqlite"))
    response = client.post("/intelligence/signals", json={
        "signal_type": "market_metric", "subject": "Copper spot index",
        "summary": "Single reported value.", "source_name": "Source",
        "source_reference": "https://source.example.test/copper",
        "observed_at": "2026-11-01T00:00:00Z",
        "details": {"metric_value": 100, "unit": "index"},
    })
    assert response.status_code == 201
    result = client.get("/intelligence/signals/anomalies")
    assert result.status_code == 200
    assert result.json()["anomaly_count"] == 0
    assert result.json()["insufficient_history_series_count"] == 1



def test_market_intelligence_brief_combines_existing_signal_analyses(tmp_path):
    client = TestClient(create_app(tmp_path / "market-intelligence-brief.sqlite"))
    common = {
        "signal_type": "market_metric",
        "subject": "Industrial battery demand",
        "source_name": "Industry bulletin",
        "source_reference": "https://bulletin.example.test/battery",
    }
    for day, value, summary in (
        ("2026-11-01T00:00:00Z", 100, "Demand is increasing."),
        ("2026-11-08T00:00:00Z", 101, "Demand is increasing."),
        ("2026-11-15T00:00:00Z", 99, "Demand is increasing."),
        ("2026-11-22T00:00:00Z", 100, "Demand is increasing."),
        ("2026-11-29T00:00:00Z", 102, "Demand is increasing."),
        ("2026-12-06T00:00:00Z", 98, "Demand is increasing."),
        ("2026-12-13T00:00:00Z", 160, "Demand is increasing."),
    ):
        response = client.post("/intelligence/signals", json={
            **common, "summary": summary, "observed_at": day,
            "details": {"unit": "index", "geography": "EU", "metric_value": value},
        })
        assert response.status_code == 201
    result = client.get("/intelligence/signals/brief")
    assert result.status_code == 200
    body = result.json()
    assert body["engine"] == "global_market_intelligence_brief_v1"
    assert body["signal_count"] == 7
    assert body["summary"]["anomaly_count"] == 1
    assert body["summary"]["forecast_count"] == 1
    assert body["summary"]["timeline_count"] == 1
    assert body["summary"]["review_queue_count"] >= 1
    assert any(item["review_type"] == "numeric_anomaly" for item in body["review_queue"])
    assert body["components"]["forecasts"]["forecasts"][0]["verification_status"] == "unverified"


def test_market_intelligence_brief_empty_dataset_is_well_formed(tmp_path):
    client = TestClient(create_app(tmp_path / "market-intelligence-brief-empty.sqlite"))
    result = client.get("/intelligence/signals/brief")
    assert result.status_code == 200
    body = result.json()
    assert body["signal_count"] == 0
    assert body["summary"]["review_queue_count"] == 0
    assert body["review_queue"] == []
    assert body["components"]["evidence_assessment"]["mean_evidence_completeness_score"] is None


def test_market_intelligence_brief_discovers_record_candidates_without_creating_links(tmp_path):
    client = TestClient(create_app(tmp_path / "market-intelligence-record-links.sqlite"))
    company = client.post("/intelligence/records", json={
        "kind": "company",
        "name": "Northstar Robotics",
        "description": "Industrial robotics automation supplier",
        "attributes": {"tags": ["robotics", "automation", "manufacturing"]},
        "source": "verified-catalogue",
    })
    unrelated = client.post("/intelligence/records", json={
        "kind": "company",
        "name": "Coastal Foods",
        "description": "Food distribution and agriculture",
        "attributes": {"tags": ["food", "logistics"]},
        "source": "catalogue",
    })
    assert company.status_code == 201 and unrelated.status_code == 201
    signal = client.post("/intelligence/signals", json={
        "signal_type": "supplier_opportunity",
        "subject": "Northstar Robotics",
        "summary": "Potential supplier identified for robotics automation.",
        "source_name": "Industry register",
        "source_reference": "https://industry.example.test/northstar",
        "entities": ["Northstar Robotics"],
        "details": {"geography": "EU"},
    })
    assert signal.status_code == 201

    result = client.get("/intelligence/signals/brief")
    assert result.status_code == 200
    associations = result.json()["components"]["record_associations"]
    assert associations["signals_with_candidates"] == 1
    candidates = associations["associations"][0]["record_candidates"]
    assert candidates[0]["record_id"] == company.json()["record_id"]
    assert candidates[0]["association_status"] == "candidate_only"
    assert all(item["record_id"] != unrelated.json()["record_id"] for item in candidates)
    assert client.get(
        f"/intelligence/graph/links?record_id={company.json()['record_id']}"
    ).json()["links"] == []
