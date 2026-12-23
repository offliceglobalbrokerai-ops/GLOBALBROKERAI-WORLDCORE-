"""Central policy decision point tests."""
from worldcore.kernel.permissions import ModulePermissionService, ModulePermissionStore
from worldcore.kernel.policy import CentralPolicyDecisionService, PolicyRequest, PolicyStore


def make_policy(path):
    store = PolicyStore(path)
    permissions = ModulePermissionService(ModulePermissionStore(path))
    return store, permissions, CentralPolicyDecisionService(store, permissions)


def request(**changes):
    values = dict(principal_id="user.alice", action="files.read",
                  resource_type="document", resource_id="doc.1",
                  module_id="module.files", tenant_id="tenant.acme")
    values.update(changes)
    return PolicyRequest(**values)


def test_policy_is_default_deny_and_records_decision(tmp_path):
    store, _, policy = make_policy(tmp_path / "policy.sqlite3")
    result = policy.evaluate(request())
    assert result.allowed is False
    assert result.reason == "no_matching_allow_rule"
    assert result.decision_id is not None
    assert store.decisions("user.alice")[0]["effect"] == "deny"


def test_allow_rule_requires_capability_grant(tmp_path):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    store.add_rule(name="allow document read", effect="allow", created_by="admin.root",
                   action="files.read", resource_type="document",
                   module_id="module.files", tenant_id="tenant.acme")
    assert policy.evaluate(request()).reason == "capability_grant_missing"
    permissions.grant(module_id="module.files", principal_id="user.alice",
                      capability="files.read", actor_id="admin.root", tenant_id="tenant.acme")
    assert policy.evaluate(request()).allowed is True


def test_explicit_deny_overrides_allow_even_with_capability(tmp_path):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    store.add_rule(name="allow", effect="allow", created_by="admin.root",
                   action="files.read", module_id="module.files", tenant_id="tenant.acme")
    store.add_rule(name="deny tenant", effect="deny", created_by="admin.root",
                   action="files.read", module_id="module.files", tenant_id="tenant.acme",
                   conditions={"classification": "restricted"})
    permissions.grant(module_id="module.files", principal_id="user.alice",
                      capability="files.read", actor_id="admin.root", tenant_id="tenant.acme")
    assert policy.evaluate(request(attributes={"classification": "restricted"})).allowed is False
    assert policy.evaluate(request(attributes={"classification": "public"})).allowed is True


def test_tenant_and_principal_scoping_is_exact(tmp_path):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    store.add_rule(name="alice tenant allow", effect="allow", created_by="admin.root",
                   principal_id="user.alice", action="files.read",
                   module_id="module.files", tenant_id="tenant.acme")
    permissions.grant(module_id="module.files", principal_id="user.alice",
                      capability="files.read", actor_id="admin.root", tenant_id="tenant.acme")
    assert policy.evaluate(request()).allowed
    assert not policy.evaluate(request(principal_id="user.bob")).allowed
    assert not policy.evaluate(request(tenant_id="tenant.other")).allowed


def test_policy_rule_can_be_disabled_and_obligations_are_returned(tmp_path):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    rule_id = store.add_rule(name="audit read", effect="allow", created_by="admin.root",
                             action="files.read", module_id="module.files",
                             tenant_id="tenant.acme", obligations=["audit.log"])
    permissions.grant(module_id="module.files", principal_id="user.alice",
                      capability="files.read", actor_id="admin.root", tenant_id="tenant.acme")
    result = policy.evaluate(request())
    assert result.allowed and result.obligations == ("audit.log",)
    assert store.set_enabled(rule_id, False)
    assert not policy.evaluate(request()).allowed


def test_audit_failure_fails_closed(tmp_path, monkeypatch):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    store.add_rule(name="allow", effect="allow", created_by="admin.root",
                   action="files.read", module_id="module.files", tenant_id="tenant.acme")
    permissions.grant(module_id="module.files", principal_id="user.alice",
                      capability="files.read", actor_id="admin.root", tenant_id="tenant.acme")
    def fail_audit(*args):
        raise RuntimeError("audit backend unavailable")

    monkeypatch.setattr(store, "record_decision", fail_audit)
    result = policy.evaluate(request())
    assert result.allowed is False
    assert result.reason == "decision_audit_unavailable"



def test_resource_id_is_part_of_exact_policy_scope(tmp_path):
    store, permissions, policy = make_policy(tmp_path / "policy.sqlite3")
    store.add_rule(
        name="allow one document", effect="allow", created_by="admin.root",
        action="files.read", resource_type="document", resource_id="doc.1",
        module_id="module.files", tenant_id="tenant.acme",
    )
    permissions.grant(
        module_id="module.files", principal_id="user.alice",
        capability="files.read", actor_id="admin.root", tenant_id="tenant.acme",
    )
    assert policy.evaluate(request(resource_id="doc.1")).allowed
    assert not policy.evaluate(request(resource_id="doc.2")).allowed
