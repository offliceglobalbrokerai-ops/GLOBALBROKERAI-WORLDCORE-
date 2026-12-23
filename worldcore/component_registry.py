"""Pinned external component inventory; metadata only, never auto-executed."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ExternalComponent:
    path: str
    repository: str
    commit: str
    role: str
    integration_state: str


PINNED_COMPONENTS: tuple[ExternalComponent, ...] = (
    ExternalComponent("components/GLOBALBROKERAI-WORLDCORE", "GLOBALBROKERAI-WORLDCORE", "f107ed2c897ba77d345872476745e0e9cc332336", "documentation stub", "linked_not_runtime_integrated"),
    ExternalComponent("components/Z-klad-.0", "Z-klad-.0", "2e7825b2002b307016175e3bcfbb324dda25dbf9", "TypeScript business platform foundation", "separate_frontend_foundation"),
    ExternalComponent("components/Pico", "Pico", "4c808e4b02a7f188d2fa680866ab668730e82fdb", "React discovery and governance UI", "separate_frontend_not_api_wired"),
    ExternalComponent("components/CLINICAL-DOCUMENTATION-INTEGRITY-LAYER", "CLINICAL-DOCUMENTATION-INTEGRITY-LAYER", "36138ac1d07b017728a4bbd914640921589b6a4a", "clinical documentation integrity gateway", "separate_service_not_api_wired"),
    ExternalComponent("components/zakony-ceske-republiky", "zakony-ceske-republiky", "505bf2083e44759790f46431a9c8b866027d1730", "Czech legal-source import preparation", "source_preparation_incomplete"),
    ExternalComponent("components/cz", "cz", "dd526761ce5d440274b3ee868fce306e8fbc6886", "Czech legislation Markdown corpus", "data_source_requires_freshness_verification"),
    ExternalComponent("components/omega-metis-hyc", "omega-metis-hyc", "aeeac2007233f5880d66fa2573a4e6f48eb0b00d", "experimental hybrid AI description", "readme_only_no_executable_code"),
    ExternalComponent("components/OMEGA-METIS-HYC-SUPRACORE", "OMEGA-METIS-HYC-SUPRACORE", "b3a24f017f5efe37d4e2e2fb9bfce24549fedddc", "bounded offline algorithm research prototype", "prototype_not_production_integrated"),
    ExternalComponent("components/omega-world-lab", "omega-world-lab", "c96a8f38f33a1814891964368252db4e1a301423", "offline experiment evidence prototype", "prototype_not_production_integrated"),
    ExternalComponent("components/omega-repair-guardian", "omega-repair-guardian", "13d9dc0660aa4b591e4b00781dd92be67dba7d64", "offline diagnostics and test runner", "diagnostics_only_no_autonomous_patch"),
    ExternalComponent("components/termux-chat-bridge", "termux-chat-bridge", "420d565da0ca8f2c25f098b4761cdd76b650e809", "approval-gated Termux bridge", "private_bridge_not_connected"),
)


def list_pinned_components() -> list[dict[str, str]]:
    """Return a stable inventory without importing or executing submodule code."""
    return [asdict(component) for component in PINNED_COMPONENTS]
