from pathlib import Path

import pytest

from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy


class Metadata:
    def get(self, tenant_id, plugin_id):
        if (tenant_id, plugin_id) != ("org-a", "crm.connector"):
            return None
        return {
            "permissions": ["crm.read"],
            "granted_permissions": ["crm.read"],
        }


class Packages:
    def __init__(self, installed_root):
        self.installed_root = Path(installed_root)

    def list_versions(self, tenant_id, plugin_id):
        return [{"version": "1.0.0"}] if tenant_id == "org-a" else []

    def health(self, tenant_id, plugin_id, version):
        return {"healthy": True}

    def verify_for_runtime(self, tenant_id, plugin_id, version):
        return {"verified": True}

    def runtime_location(self, tenant_id, plugin_id, version):
        return str(self.installed_root)


class Supervisor:
    enabled = True

    def __init__(self):
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        return {"launched": True}


def policy_for(tmp_path):
    installed = tmp_path / "tenant" / "installed" / "crm.connector" / "1.0.0"
    installed.mkdir(parents=True)
    (installed / "main.py").write_text("print('ok')", encoding="utf-8")
    supervisor = Supervisor()
    policy = TenantPluginRuntimePolicy(Metadata(), Packages(installed), supervisor)
    return policy, installed, supervisor


def test_runtime_rejects_caller_supplied_path_outside_verified_install(tmp_path):
    policy, installed, supervisor = policy_for(tmp_path)
    attacker_path = tmp_path / "attacker-package"
    attacker_path.mkdir()
    (attacker_path / "main.py").write_text("malicious", encoding="utf-8")

    with pytest.raises(PermissionError, match="does not match"):
        policy.execute(
            tenant_id="org-a", plugin_id="crm.connector", version="1.0.0",
            permission="crm.read", package_root=str(attacker_path),
            entrypoint="main.py", payload={},
        )
    assert supervisor.calls == []


def test_runtime_accepts_only_entrypoint_inside_verified_install(tmp_path):
    policy, installed, supervisor = policy_for(tmp_path)
    result = policy.execute(
        tenant_id="org-a", plugin_id="crm.connector", version="1.0.0",
        permission="crm.read", package_root=str(installed),
        entrypoint="main.py", payload={"hello": "world"},
    )
    assert result == {"launched": True}
    assert supervisor.calls[0]["package_root"] == str(installed)
    assert supervisor.calls[0]["entrypoint"] == "main.py"


@pytest.mark.parametrize("entrypoint", ["../outside.py", "/tmp/outside.py", "sub/../../outside.py"])
def test_runtime_rejects_traversal_entrypoint(tmp_path, entrypoint):
    policy, installed, supervisor = policy_for(tmp_path)
    with pytest.raises(PermissionError, match="unsafe plugin entrypoint"):
        policy.execute(
            tenant_id="org-a", plugin_id="crm.connector", version="1.0.0",
            permission="crm.read", package_root=str(installed),
            entrypoint=entrypoint, payload={},
        )
    assert supervisor.calls == []
