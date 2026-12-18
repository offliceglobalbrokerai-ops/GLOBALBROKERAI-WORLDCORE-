from fastapi.testclient import TestClient

from worldcore.app import create_app


def _token(client, email):
    password = "test-password-long-enough"
    registered = client.post("/auth/register", json={
        "email": email, "display_name": "Learning User", "password": password
    })
    assert registered.status_code == 201
    logged_in = client.post("/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def _approve_opportunity(client, opportunity_id, monkeypatch, reviewer_email):
    reviewer_token = _token(client, reviewer_email)
    reviewer = client.app.state.auth_service.authenticate(reviewer_token)
    reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
    monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
    decision = client.post(
        f"/hub/earning/review/opportunities/{opportunity_id}/decision",
        headers=reviewer_headers, json={"decision": "approved", "note": "Reviewed demand"}
    )
    assert decision.status_code == 200
    assert decision.json()["visible_in_radar"] is True



def test_learning_enrollment_and_idempotent_lesson_completion(tmp_path):
    with TestClient(create_app(tmp_path / "learning.sqlite3")) as client:
        token = _token(client, "learn@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        courses = client.get("/hub/earning/learning/courses")
        assert courses.status_code == 200
        assert len(courses.json()["items"]) >= 3
        assert all(
            lesson.get("content") and lesson.get("exercise") and lesson.get("deliverable")
            for course in courses.json()["items"] for lesson in course["lessons"]
        )

        enrolled = client.post(
            "/hub/earning/learning/enroll/digital-freelance-foundations",
            headers=headers, json={"learning_goal": "Create a service portfolio"}
        )
        assert enrolled.status_code == 201
        assert enrolled.json()["status"] == "in_progress"
        missing_reflection = client.post(
            "/hub/earning/learning/lessons/complete", headers=headers,
            json={"lesson_id": "offer-design"}
        )
        assert missing_reflection.status_code == 422

        first = client.post(
            "/hub/earning/learning/lessons/complete", headers=headers,
            json={"lesson_id": "offer-design", "reflection": "Defined one service"}
        )
        again = client.post(
            "/hub/earning/learning/lessons/complete", headers=headers,
            json={"lesson_id": "offer-design", "reflection": "Retry with a short note"}
        )
        assert first.status_code == 200
        assert again.json()["completed_lessons"] == 1
        assert again.json()["progress_percent"] == 25


def test_learning_requires_enrollment_and_authentication(tmp_path):
    with TestClient(create_app(tmp_path / "learning-auth.sqlite3")) as client:
        assert client.get("/hub/earning/learning/me").status_code == 401
        token = _token(client, "not-enrolled@example.test")
        response = client.post(
            "/hub/earning/learning/lessons/complete",
            headers={"Authorization": f"Bearer {token}"},
            json={"lesson_id": "offer-design", "reflection": "Attempt before enrollment"}
        )
        assert response.status_code == 409


def test_trust_review_is_limited_to_owned_evidence(tmp_path):
    with TestClient(create_app(tmp_path / "trust.sqlite3")) as client:
        first = _token(client, "trust-one@example.test")
        second = _token(client, "trust-two@example.test")
        first_headers = {"Authorization": f"Bearer {first}"}
        second_headers = {"Authorization": f"Bearer {second}"}
        evidence = client.post(
            "/hub/earning/skills/evidence", headers=first_headers,
            json={"skill_name": "Python", "evidence_type": "project",
                  "description": "Small sample project"}
        )
        assert evidence.status_code == 201
        evidence_id = evidence.json()["evidence_id"]
        denied = client.post(
            "/hub/earning/trust/reviews", headers=second_headers,
            json={"evidence_id": evidence_id}
        )
        assert denied.status_code == 404
        submitted = client.post(
            "/hub/earning/trust/reviews", headers=first_headers,
            json={"evidence_id": evidence_id, "context": "Please review this project"}
        )
        assert submitted.status_code == 201
        assert submitted.json()["status"] == "pending_review"


def test_opportunity_radar_explains_keyword_matches(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "radar.sqlite3")) as client:
        token = _token(client, "radar@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        client.post(
            "/hub/earning/skills/evidence", headers=headers,
            json={"skill_name": "web-development", "evidence_type": "portfolio"}
        )
        client.post(
            "/hub/earning/opportunities", headers=headers,
            json={"title": "Website build opportunity",
                  "description": "A local shop needs a responsive business website.",
                  "category": "web-development", "country_code": "CZ"}
        )
        opportunity = client.get("/hub/earning/opportunities?country_code=CZ", headers=headers).json()["items"]
        assert opportunity == []
        # User-submitted demand is invisible to matching until an independent reviewer approves it.
        with client.app.state.earning_store.connect() as db:
            pending = db.execute(
                "SELECT opportunity_id FROM hub_opportunity_signals WHERE owner_user_id=?",
                (client.app.state.auth_service.authenticate(token)["user_id"],),
            ).fetchone()
        assert pending is not None
        _approve_opportunity(client, pending["opportunity_id"], monkeypatch, "radar-reviewer@example.test")
        matches = client.get("/hub/earning/radar/matches", headers=headers)
        assert matches.status_code == 200
        assert matches.json()["items"][0]["match_score"] > 0
        assert matches.json()["external_market_data"] is False


def test_plugin_submission_is_private_and_requires_review(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "plugins.sqlite3")) as client:
        token = _token(client, "plugin-seller@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        invalid_manifest = client.post(
            "/hub/earning/plugins/submissions", headers=headers,
            json={"name": "Invalid Helper", "version": "0.1.0",
                  "category": "business-tools",
                  "description": "A helper that prepares draft invoice descriptions.",
                  "pricing_model": "free", "price_amount": 0,
                  "permissions": ["Read Files"]}
        )
        assert invalid_manifest.status_code == 422
        created = client.post(
            "/hub/earning/plugins/submissions", headers=headers,
            json={"name": "Invoice Helper", "version": "0.1.0",
                  "category": "business-tools",
                  "description": "A helper that prepares draft invoice descriptions.",
                  "pricing_model": "free", "price_amount": 0,
                  "permissions": ["storage.read", "network.fetch"]}
        )
        assert created.status_code == 201
        submission_id = created.json()["submission_id"]
        queued = client.post(
            f"/hub/earning/plugins/submissions/{submission_id}/request-review",
            headers=headers
        )
        assert queued.status_code == 200
        assert queued.json()["status"] == "pending_review"
        seller = client.app.state.auth_service.authenticate(token)
        reviewer_token = _token(client, "plugin-manifest-reviewer@example.test")
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        queue = client.get(
            "/hub/earning/review/queue",
            headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        assert queue.status_code == 200
        manifest = queue.json()["plugin_submissions"][0]["manifest"]
        assert manifest["plugin_id"].startswith("invoice-helper-")
        assert manifest["permissions"] == ["storage.read", "network.fetch"]
        assert client.get("/hub/earning/plugins/submissions/me", headers=headers).json()["publication_enabled"] is False


def test_growth_dashboard_does_not_claim_income(tmp_path):
    with TestClient(create_app(tmp_path / "growth.sqlite3")) as client:
        token = _token(client, "growth@example.test")
        response = client.get(
            "/hub/earning/growth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["income_tracking"] == "not_available_until_payment_ledger_exists"
        assert response.json()["verified_growth_claims"] is False
        assert response.json()["counts"]["opportunities_submitted"] == 0
        assert response.json()["counts"]["completed_provider_orders"] == 0
        assert len(response.json()["milestones"]) == 14
        assert response.json()["counts"]["business_inquiries_received"] == 0
        assert response.json()["counts"]["business_inquiries_sent"] == 0

def test_microbusiness_publication_requires_owned_draft_and_review(tmp_path):
    with TestClient(create_app(tmp_path / "business-review.sqlite3")) as client:
        token = _token(client, "business-owner@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        created = client.post(
            "/hub/earning/microbusinesses", headers=headers,
            json={"name": "Studio North", "category": "design",
                  "description": "A small independent design and branding service.",
                  "country_code": "CZ", "currency": "EUR"}
        )
        assert created.status_code == 201
        business_id = created.json()["business_id"]
        queued = client.post(
            f"/hub/earning/microbusinesses/{business_id}/request-publication",
            headers=headers
        )
        assert queued.status_code == 200
        assert queued.json()["status"] == "pending_review"


def test_revenue_policy_discloses_missing_money_movement(tmp_path):
    with TestClient(create_app(tmp_path / "revenue-policy.sqlite3")) as client:
        token = _token(client, "revenue@example.test")
        response = client.get(
            "/hub/earning/revenue/policy",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["payment_processing"] == "not_integrated"
        assert response.json()["financial_ledger"] == "sandbox_only_not_production"
        assert response.json()["quote_is_not_a_payment"] is True


def test_fee_rate_cannot_be_overridden_by_request_parameter(monkeypatch):
    monkeypatch.setenv("WORLDCORE_PLATFORM_FEE_BPS", "500")
    with TestClient(create_app()) as client:
        response = client.get("/hub/earning/fee-quote?amount=100&fee_rate_bps=0")
        assert response.status_code == 200
        assert response.json()["platform_fee_rate_bps"] == 500
        assert response.json()["platform_fee"] == 5.0

def test_reviewers_are_allowlisted_and_evidence_decisions_are_audited(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "reviewer.sqlite3")) as client:
        owner_token = _token(client, "evidence-owner@example.test")
        reviewer_token = _token(client, "evidence-reviewer@example.test")
        owner = client.app.state.auth_service.authenticate(owner_token)
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        evidence = client.post(
            "/hub/earning/skills/evidence", headers=owner_headers,
            json={"skill_name": "Python", "evidence_type": "project",
                  "description": "Reviewable project evidence"}
        ).json()
        review = client.post(
            "/hub/earning/trust/reviews", headers=owner_headers,
            json={"evidence_id": evidence["evidence_id"]}
        )
        assert review.status_code == 201

        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(owner["user_id"]))
        self_review = client.post(
            f"/hub/earning/review/trust/{review.json()['review_id']}/decision",
            headers=owner_headers, json={"decision": "approved"}
        )
        assert self_review.status_code == 403

        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        queue = client.get("/hub/earning/review/queue", headers=reviewer_headers)
        assert queue.status_code == 200
        assert queue.json()["trust_reviews"][0]["skill_name"] == "Python"
        decision = client.post(
            f"/hub/earning/review/trust/{review.json()['review_id']}/decision",
            headers=reviewer_headers, json={"decision": "approved", "note": "Evidence checked"}
        )
        assert decision.status_code == 200
        assert decision.json()["evidence_verification_status"] == "verified"
        mine = client.get("/hub/earning/skills/me", headers=owner_headers)
        assert mine.json()["items"][0]["verification_status"] == "verified"

def test_reviewer_approval_does_not_publish_plugin_or_storefront(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "reviewer-boundaries.sqlite3")) as client:
        seller_token = _token(client, "plugin-seller@example.test")
        reviewer_token = _token(client, "plugin-reviewer@example.test")
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        seller_headers = {"Authorization": f"Bearer {seller_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        plugin = client.post(
            "/hub/earning/plugins/submissions", headers=seller_headers,
            json={"name": "Safe Helper", "version": "1.0.0",
                  "category": "utilities",
                  "description": "A small utility plugin awaiting package inspection.",
                  "pricing_model": "free"}
        ).json()
        client.post(
            f"/hub/earning/plugins/submissions/{plugin['submission_id']}/request-review",
            headers=seller_headers
        )
        decision = client.post(
            f"/hub/earning/review/plugins/{plugin['submission_id']}/decision",
            headers=reviewer_headers, json={"decision": "approved"}
        )
        assert decision.status_code == 200
        assert decision.json()["published"] is False
        assert decision.json()["executable"] is False

def test_microbusiness_reviewer_approval_is_not_publication(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "business-approval.sqlite3")) as client:
        owner_token = _token(client, "business-owner@example.test")
        reviewer_token = _token(client, "business-reviewer@example.test")
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        business = client.post(
            "/hub/earning/microbusinesses", headers=owner_headers,
            json={"name": "North Studio", "category": "design",
                  "description": "A small design service for local organizations.",
                  "country_code": "CZ", "currency": "EUR"}
        ).json()
        client.post(
            f"/hub/earning/microbusinesses/{business['business_id']}/request-publication",
            headers=owner_headers
        )
        decision = client.post(
            f"/hub/earning/review/businesses/{business['business_id']}/decision",
            headers=reviewer_headers, json={"decision": "approved", "note": "Draft reviewed"}
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"
        assert decision.json()["public_storefront_enabled"] is False
        directory = client.get("/hub/earning/microbusinesses/public?country_code=CZ")
        assert directory.status_code == 200
        assert directory.json()["directory_only"] is True
        assert directory.json()["full_storefront"] is False
        assert directory.json()["items"][0]["name"] == "North Studio"
        assert "owner_user_id" not in directory.json()["items"][0]

def test_learning_assessment_hides_answers_and_records_attempt(tmp_path):
    with TestClient(create_app(tmp_path / "assessment.sqlite3")) as client:
        token = _token(client, "assessment@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        not_enrolled = client.get(
            "/hub/earning/learning/assessments/web-development-starter", headers=headers
        )
        assert not_enrolled.status_code == 409
        enrolled = client.post(
            "/hub/earning/learning/enroll/web-development-starter",
            headers=headers, json={"learning_goal": "Build an accessible website"}
        )
        assert enrolled.status_code == 201
        assessment = client.get(
            "/hub/earning/learning/assessments/web-development-starter", headers=headers
        )
        assert assessment.status_code == 200
        assert len(assessment.json()["items"]) == 3
        assert all("correct" not in question for question in assessment.json()["items"])
        submitted = client.post(
            "/hub/earning/learning/assessments/web-development-starter/submit",
            headers=headers,
            json={"answers": {
                "semantic": "For meaning and accessibility",
                "responsive": "Work across screen sizes",
                "accessibility": "Provide labels and keyboard access"
            }}
        )
        assert submitted.status_code == 200
        assert submitted.json()["score_percent"] == 100
        assert submitted.json()["passed"] is True
        assert submitted.json()["accredited_certificate"] is False
        history = client.get("/hub/earning/learning/assessment-attempts/me", headers=headers)
        assert history.status_code == 200
        assert history.json()["items"][0]["score_percent"] == 100
        assert history.json()["items"][0]["passed"] is True

def test_course_requires_lessons_and_passed_assessment_for_completion(tmp_path):
    with TestClient(create_app(tmp_path / "course-completion.sqlite3")) as client:
        token = _token(client, "course-completion@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        enrolled = client.post(
            "/hub/earning/learning/enroll/digital-freelance-foundations",
            headers=headers, json={"learning_goal": "Create a freelance service"}
        )
        assert enrolled.status_code == 201
        for lesson_id in ["offer-design", "portfolio-basics", "client-briefs", "delivery-quality"]:
            response = client.post(
                "/hub/earning/learning/lessons/complete", headers=headers,
                json={"lesson_id": lesson_id, "reflection": f"Completed practical work for {lesson_id}"}
            )
            assert response.status_code == 200
        before_assessment = client.get("/hub/earning/learning/me", headers=headers).json()["items"][0]
        assert before_assessment["progress_percent"] == 100
        assert before_assessment["status"] == "in_progress"
        result = client.post(
            "/hub/earning/learning/assessments/digital-freelance-foundations/submit",
            headers=headers,
            json={"answers": {
                "scope": "Deliverables, exclusions and acceptance criteria",
                "portfolio": "A real project with context and outcome",
                "change": "Document and agree the change"
            }}
        )
        assert result.status_code == 200
        assert result.json()["course_status"] == "completed"
        after_assessment = client.get("/hub/earning/learning/me", headers=headers).json()["items"][0]
        assert after_assessment["status"] == "completed"


def test_opportunity_radar_filters_country_language_and_budget(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "radar-filters.sqlite3")) as client:
        token = _token(client, "radar-filters@example.test")
        headers = {"Authorization": f"Bearer {token}"}
        evidence = client.post(
            "/hub/earning/skills/evidence", headers=headers,
            json={"skill_name": "Python data analysis", "evidence_type": "project",
                  "description": "Pandas reporting and data dashboards"}
        )
        assert evidence.status_code == 201
        local = client.post(
            "/hub/earning/opportunities", headers=headers,
            json={"title": "Python reporting dashboard", "description": "Build a Python and pandas data reporting dashboard.",
                  "category": "data-analysis", "country_code": "CZ", "language": "cs",
                  "budget_amount": 1200, "currency": "EUR"}
        )
        remote = client.post(
            "/hub/earning/opportunities", headers=headers,
            json={"title": "Python data automation", "description": "Create a Python data automation workflow.",
                  "category": "data-analysis", "country_code": "US", "language": "en",
                  "budget_amount": 400, "currency": "USD"}
        )
        assert local.status_code == remote.status_code == 201
        _approve_opportunity(client, local.json()["opportunity_id"], monkeypatch, "radar-local-reviewer@example.test")
        _approve_opportunity(client, remote.json()["opportunity_id"], monkeypatch, "radar-remote-reviewer@example.test")
        filtered = client.get(
            "/hub/earning/radar/matches?country_code=CZ&language=cs&min_budget=500&max_budget=1500&currency=EUR",
            headers=headers
        )
        assert filtered.status_code == 200
        assert [item["opportunity"]["opportunity_id"] for item in filtered.json()["items"]] == [
            local.json()["opportunity_id"]
        ]
        invalid = client.get(
            "/hub/earning/radar/matches?min_budget=1500&max_budget=500", headers=headers
        )
        assert invalid.status_code == 422
        missing_currency = client.get(
            "/hub/earning/radar/matches?min_budget=100", headers=headers
        )
        assert missing_currency.status_code == 422
        assert filtered.json()["employment_decision"] is False
        assert filtered.json()["income_guaranteed"] is False


def test_learning_project_requires_completed_lesson_and_independent_review(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "learning-project.sqlite3")) as client:
        learner_token = _token(client, "project-learner@example.test")
        reviewer_token = _token(client, "project-reviewer@example.test")
        learner_headers = {"Authorization": f"Bearer {learner_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        learner = client.app.state.auth_service.authenticate(learner_token)
        enrolled = client.post(
            "/hub/earning/learning/enroll/web-development-starter",
            headers=learner_headers, json={"learning_goal": "Build an accessible website"}
        )
        assert enrolled.status_code == 201
        payload = {
            "course_id": "web-development-starter", "lesson_id": "web-structure",
            "title": "Small business sitemap",
            "description": "A structured sitemap and page outline for a three-page local service website.",
            "artifact_url": "https://example.test/portfolio/sitemap"
        }
        early = client.post("/hub/earning/learning/projects", headers=learner_headers, json=payload)
        assert early.status_code == 409
        completed = client.post(
            "/hub/earning/learning/lessons/complete", headers=learner_headers,
            json={"lesson_id": "web-structure", "reflection": "Created the sitemap and mapped page actions."}
        )
        assert completed.status_code == 200
        project = client.post("/hub/earning/learning/projects", headers=learner_headers, json=payload)
        assert project.status_code == 201
        project_id = project.json()["project_id"]

        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(learner["user_id"]))
        self_review = client.post(
            f"/hub/earning/review/learning-projects/{project_id}/decision",
            headers=learner_headers, json={"decision": "approved"}
        )
        assert self_review.status_code == 403

        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        queue = client.get("/hub/earning/review/queue", headers=reviewer_headers)
        assert queue.status_code == 200
        assert queue.json()["learning_projects"][0]["project_id"] == project_id
        decision = client.post(
            f"/hub/earning/review/learning-projects/{project_id}/decision",
            headers=reviewer_headers, json={"decision": "approved", "note": "Reviewed submitted project"}
        )
        assert decision.status_code == 200
        assert decision.json()["skill_evidence_created"] is True
        evidence = client.get("/hub/earning/skills/me", headers=learner_headers)
        assert evidence.json()["items"][0]["verification_status"] == "verified"
        mine = client.get("/hub/earning/learning/projects/me", headers=learner_headers)
        assert mine.json()["items"][0]["status"] == "approved"


def test_opportunity_reports_can_suspend_a_listing_after_independent_review(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "opportunity-report.sqlite3")) as client:
        owner_token = _token(client, "reported-owner@example.test")
        reporter_token = _token(client, "listing-reporter@example.test")
        reviewer_token = _token(client, "report-reviewer@example.test")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        reporter_headers = {"Authorization": f"Bearer {reporter_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        opportunity = client.post(
            "/hub/earning/opportunities", headers=owner_headers,
            json={"title": "Remote Python data reporting", "description": "Build a small Python reporting tool for a local service provider.",
                  "category": "data-analysis", "country_code": "CZ", "language": "cs"}
        )
        assert opportunity.status_code == 201
        _approve_opportunity(
            client, opportunity.json()["opportunity_id"], monkeypatch,
            "initial-opportunity-reviewer@example.test"
        )
        owner_report = client.post(
            f"/hub/earning/opportunities/{opportunity.json()['opportunity_id']}/reports",
            headers=owner_headers,
            json={"reason": "other", "description": "Owners must not report their own listing."}
        )
        assert owner_report.status_code == 409
        report = client.post(
            f"/hub/earning/opportunities/{opportunity.json()['opportunity_id']}/reports",
            headers=reporter_headers,
            json={"reason": "misleading", "description": "The stated delivery requirements appear inconsistent with the described budget."}
        )
        assert report.status_code == 201
        duplicate = client.post(
            f"/hub/earning/opportunities/{opportunity.json()['opportunity_id']}/reports",
            headers=reporter_headers,
            json={"reason": "other", "description": "A duplicate report should be rejected."}
        )
        assert duplicate.status_code == 409
        reporter = client.app.state.auth_service.authenticate(reporter_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reporter["user_id"]))
        self_review = client.post(
            f"/hub/earning/review/opportunity-reports/{report.json()['report_id']}/decision",
            headers=reporter_headers, json={"decision": "upheld"}
        )
        assert self_review.status_code == 403
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        queue = client.get("/hub/earning/review/queue", headers=reviewer_headers)
        assert queue.status_code == 200
        assert queue.json()["opportunity_reports"][0]["report_id"] == report.json()["report_id"]
        decision = client.post(
            f"/hub/earning/review/opportunity-reports/{report.json()['report_id']}/decision",
            headers=reviewer_headers, json={"decision": "upheld", "note": "Listing evidence reviewed"}
        )
        assert decision.status_code == 200
        assert decision.json()["opportunity_suspended"] is True
        listing = client.get("/hub/earning/opportunities?country_code=CZ", headers=reporter_headers)
        assert listing.json()["items"] == []
        owner_notifications = client.get("/hub/earning/notifications/me", headers=owner_headers)
        reporter_notifications = client.get("/hub/earning/notifications/me", headers=reporter_headers)
        assert any(item["notification_type"] == "opportunity_report_upheld" for item in owner_notifications.json()["items"])
        assert any(item["notification_type"] == "opportunity_report" for item in reporter_notifications.json()["items"])


def test_approved_plugin_submission_registers_existing_org_package_declaration(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "plugin-org-link.sqlite3")) as client:
        seller_token = _token(client, "org-plugin-seller@example.test")
        reviewer_token = _token(client, "org-plugin-reviewer@example.test")
        seller_headers = {"Authorization": f"Bearer {seller_token}"}
        reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
        organization = client.post(
            "/organizations", headers=seller_headers,
            json={"name": "Plugin Seller Workspace"}
        )
        assert organization.status_code == 201
        organization_id = organization.json()["organization_id"]
        submission = client.post(
            "/hub/earning/plugins/submissions", headers=seller_headers,
            json={"name": "Organization Report Tool", "version": "1.0.0",
                  "category": "business-tools",
                  "description": "Creates structured reporting summaries for organization teams.",
                  "pricing_model": "free", "price_amount": 0,
                  "permissions": ["storage.read"],
                  "organization_id": organization_id}
        )
        assert submission.status_code == 201
        submission_id = submission.json()["submission_id"]
        queued = client.post(
            f"/hub/earning/plugins/submissions/{submission_id}/request-review",
            headers=seller_headers
        )
        assert queued.status_code == 200
        reviewer = client.app.state.auth_service.authenticate(reviewer_token)
        monkeypatch.setenv("WORLDCORE_EARNING_REVIEWER_IDS", str(reviewer["user_id"]))
        decision = client.post(
            f"/hub/earning/review/plugins/{submission_id}/decision",
            headers=reviewer_headers, json={"decision": "approved", "note": "Manifest reviewed"}
        )
        assert decision.status_code == 200
        assert decision.json()["organization_plugin_registered"] is True
        plugins = client.get(
            f"/organizations/{organization_id}/plugins", headers=seller_headers
        )
        assert plugins.status_code == 200
        registered = plugins.json()["plugins"][0]
        assert registered["plugin_id"] == decision.json()["plugin_id"]
        assert registered["permissions"] == ["storage.read"]
        assert registered["state"] == "metadata_only"

        import base64
        import hashlib
        import io
        import json
        import zipfile
        package_buffer = io.BytesIO()
        manifest = {
            "plugin_id": decision.json()["plugin_id"], "version": "1.0.0",
            "description": "Creates structured reporting summaries for organization teams.",
            "permissions": ["storage.read"], "dependencies": {}, "entrypoint": None
        }
        with zipfile.ZipFile(package_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("plugin.json", json.dumps(manifest))
        package_bytes = package_buffer.getvalue()
        uploaded = client.post(
            f"/organizations/{organization_id}/plugins/{decision.json()['plugin_id']}/packages",
            headers=seller_headers,
            json={"package_base64": base64.b64encode(package_bytes).decode("ascii"),
                  "expected_sha256": hashlib.sha256(package_bytes).hexdigest()}
        )
        assert uploaded.status_code == 201
        assert uploaded.json()["plugin_id"] == decision.json()["plugin_id"]
        packages = client.get(
            f"/organizations/{organization_id}/plugins/{decision.json()['plugin_id']}/packages",
            headers=seller_headers
        )
        assert packages.status_code == 200
        assert packages.json()["packages"][0]["version"] == "1.0.0"
