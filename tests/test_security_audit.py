"""Security audit journal and API request-boundary tests."""
import sqlite3
import pytest
from worldcore.api.governance import RequestGovernanceMiddleware
from worldcore.security.audit import SecurityAuditJournal

def test_audit_journal_appends_and_verifies_hash_chain(tmp_path):
    journal = SecurityAuditJournal(str(tmp_path / "audit.sqlite3"))
    first = journal.append(event_type="auth.login", resource="/auth/login", outcome="success")
    second = journal.append(event_type="http.request", resource="/organizations",
                            outcome="failure", actor_id="user-1", request_id="request-1",
                            details={"status": 403})
    result = journal.verify()
    assert result["valid"] is True and result["checked"] == 2
    assert second["previous_hash"] == first["event_hash"]

def test_audit_journal_rejects_update_and_delete(tmp_path):
    path = str(tmp_path / "immutable.sqlite3")
    journal = SecurityAuditJournal(path)
    journal.append(event_type="security.test", resource="/security", outcome="success")
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE security_audit_events SET outcome='tampered'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM security_audit_events")

def test_audit_journal_detects_tampering_after_trigger_bypass(tmp_path):
    path = str(tmp_path / "tamper.sqlite3")
    journal = SecurityAuditJournal(path)
    journal.append(event_type="security.test", resource="/security", outcome="success")
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER security_audit_no_update")
        db.execute("UPDATE security_audit_events SET outcome='tampered'")
    assert journal.verify()["valid"] is False

def test_audit_journal_supports_in_memory_database():
    journal = SecurityAuditJournal(":memory:")
    journal.append(event_type="test", resource="/test", outcome="success")
    assert journal.verify()["valid"] is True

def test_audit_journal_validates_event_fields(tmp_path):
    journal = SecurityAuditJournal(str(tmp_path / "validation.sqlite3"))
    with pytest.raises(ValueError):
        journal.append(event_type="", resource="/test", outcome="success")

@pytest.mark.asyncio
async def test_request_governance_adds_request_id_and_audits_response(tmp_path):
    journal = SecurityAuditJournal(str(tmp_path / "request.sqlite3"))
    async def app(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})
    middleware = RequestGovernanceMiddleware(app, audit_journal=journal)
    sent = []
    messages = [{"type": "http.request", "body": b"", "more_body": False}]
    async def receive():
        return messages.pop(0)
    async def send(message):
        sent.append(message)
    await middleware({"type": "http", "method": "GET",
        "path": "/organizations/secret-id/members", "headers": [], "state": {}}, receive, send)
    assert dict(sent[0]["headers"])[b"x-request-id"]
    verified = journal.verify()
    assert verified["valid"] and verified["checked"] == 1

@pytest.mark.asyncio
async def test_request_governance_rejects_oversized_stream_without_calling_app():
    called = False
    async def app(scope, receive, send):
        nonlocal called
        called = True
    middleware = RequestGovernanceMiddleware(app, max_body_bytes=3)
    sent = []
    messages = [{"type": "http.request", "body": b"four", "more_body": False}]
    async def receive():
        return messages.pop(0)
    async def send(message):
        sent.append(message)
    await middleware({"type": "http", "method": "POST", "path": "/upload",
                      "headers": [], "state": {}}, receive, send)
    assert not called and sent[0]["status"] == 413
