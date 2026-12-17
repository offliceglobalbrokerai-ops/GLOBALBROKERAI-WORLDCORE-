"""Thread-safe, deny-by-default capability policy."""

import re\nfrom threading import RLock\n\n_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")


class CapabilityPolicy:
    """Application-level permission grants, not an operating-system sandbox."""

    def __init__(self) -> None:
        self._grants: dict[str, set[str]] = {}
        self._lock = RLock()

    def grant(self, module_id: str, capability: str) -> bool:
        self._validate(module_id, capability)
        with self._lock:
            allowed = self._grants.setdefault(module_id, set())
            was_granted = capability in allowed
            allowed.add(capability)
            return not was_granted

    def revoke(self, module_id: str, capability: str) -> bool:
        self._validate(module_id, capability)
        with self._lock:
            allowed = self._grants.get(module_id)
            if not allowed or capability not in allowed:
                return False
            allowed.remove(capability)
            if not allowed:
                self._grants.pop(module_id, None)
            return True

    def revoke_all(self, module_id: str) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._grants.pop(module_id, set())))

    def is_allowed(self, module_id: str, capability: str) -> bool:
        with self._lock:
            return capability in self._grants.get(module_id, set())

    def list_grants(self, module_id: str | None = None) -> dict[str, list[str]]:
        with self._lock:
            if module_id is not None:
                values = {module_id: self._grants.get(module_id, set())}
            else:
                values = self._grants
            return {
                key: sorted(capabilities)
                for key, capabilities in sorted(values.items())
                if capabilities
            }

    @staticmethod
    def _validate(module_id: str, capability: str) -> None:
        if (
            not isinstance(module_id, str)
            or not _IDENTIFIER.fullmatch(module_id)
            or len(module_id) > 128
            or not isinstance(capability, str)
            or not _IDENTIFIER.fullmatch(capability)
            or len(capability) > 128
        ):
            raise ValueError("module_id and capability must be valid lowercase identifiers (max 128 characters)")
