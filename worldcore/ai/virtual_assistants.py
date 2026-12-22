"""Bounded local runtime for the 16 WORLD CORE X virtual assistant roles.

Only trusted, explicitly registered handlers run. No model-generated Python,
capability grants, credential access, or source-branch writes are performed.
"""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import BoundedSemaphore, Lock
from time import time
from typing import Any, Callable, Mapping
from uuid import uuid4


@dataclass(frozen=True)
class AssistantRole:
    assistant_id: str
    name: str
    mission: str


ASSISTANT_ROLES: tuple[AssistantRole, ...] = (
    AssistantRole("coordinator", "Koordinátor", "Rozdělení úkolů a sestavení výsledků."),
    AssistantRole("baseline", "Měření základu", "Profilování a reprodukovatelné baseline."),
    AssistantRole("algorithms", "Optimalizace algoritmů", "Návrhy efektivnějších algoritmů a struktur."),
    AssistantRole("test_generation", "Generování testů", "Hraniční případy a regresní scénáře."),
    AssistantRole("security", "Bezpečnostní kontrola", "Adversarial analýza a kontrola oprávnění."),
    AssistantRole("memory", "Paměť a zdroje", "Spotřeba RAM, CPU, disku a energie."),
    AssistantRole("reliability", "Spolehlivost", "Obnova po chybách a odolnost."),
    AssistantRole("architecture", "Architektura", "Modularita, závislosti a technický dluh."),
    AssistantRole("api_auth", "API a identity", "Autentizace, autorizace a izolace tenantů."),
    AssistantRole("plugins", "Pluginy a sandbox", "Příjem balíčků a bezpečné spouštění."),
    AssistantRole("storage", "Úložiště", "Integrita, migrace a obnova dat."),
    AssistantRole("ai_runtime", "AI orchestrace", "Modely, poskytovatelé a plánování AI úloh."),
    AssistantRole("performance", "Výkon", "Latence, propustnost a benchmarky."),
    AssistantRole("documentation", "Dokumentace", "Technické záznamy a reprodukovatelné návody."),
    AssistantRole("replication", "Nezávislé ověření", "Opakování testů a kontrola výsledků."),
    AssistantRole("integration", "Integrační brána", "Regrese a kontrola kompatibility."),
)


@dataclass(frozen=True)
class AssistantResult:
    task_id: str
    assistant_id: str
    value: Any


class AssistantRuntimeError(RuntimeError):
    """Base error for virtual assistant runtime."""


class UnknownAssistant(AssistantRuntimeError):
    """Raised when a task targets an unknown or unregistered assistant."""


class AssistantCapacityFull(AssistantRuntimeError):
    """Raised rather than allowing an unbounded queue."""


class AssistantRuntimeClosed(AssistantRuntimeError):
    """Raised after runtime shutdown."""


Handler = Callable[[Mapping[str, Any]], Any]


class VirtualAssistantRuntime:
    """Schedules 16 logical assistants with a device-safe concurrency ceiling.

    All 16 roles are available, while only max_workers handlers run at once.
    max_pending includes running and queued tasks. On constrained Android use
    max_workers=1 or 2; virtual-memory expansion is not physical RAM.
    """

    def __init__(self, *, max_workers: int = 2, max_pending: int = 8) -> None:
        for name, value in (("max_workers", max_workers), ("max_pending", max_pending)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if max_workers > len(ASSISTANT_ROLES):
            raise ValueError("max_workers cannot exceed the 16 available assistant roles")
        if max_pending < max_workers:
            raise ValueError("max_pending must be greater than or equal to max_workers")
        self.max_workers = max_workers
        self.max_pending = max_pending
        self._handlers: dict[str, Handler] = {}
        self._futures: dict[str, Future[Any]] = {}
        self._slots = BoundedSemaphore(max_pending)
        self._lock = Lock()
        self._closed = False
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="worldcore-assistant"
        )

    @staticmethod
    def roles() -> tuple[AssistantRole, ...]:
        return ASSISTANT_ROLES

    def register_handler(self, assistant_id: str, handler: Handler) -> None:
        if assistant_id not in {role.assistant_id for role in ASSISTANT_ROLES}:
            raise UnknownAssistant(assistant_id)
        if not callable(handler):
            raise TypeError("handler must be callable")
        with self._lock:
            if self._closed:
                raise AssistantRuntimeClosed("runtime is shut down")
            if assistant_id in self._handlers:
                raise ValueError(f"handler already registered: {assistant_id}")
            self._handlers[assistant_id] = handler

    def submit(self, assistant_id: str, payload: Mapping[str, Any]) -> Future[AssistantResult]:
        if assistant_id not in {role.assistant_id for role in ASSISTANT_ROLES}:
            raise UnknownAssistant(assistant_id)
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        with self._lock:
            if self._closed:
                raise AssistantRuntimeClosed("runtime is shut down")
            handler = self._handlers.get(assistant_id)
            if handler is None:
                raise UnknownAssistant(f"no trusted handler registered for {assistant_id}")
            if not self._slots.acquire(blocking=False):
                raise AssistantCapacityFull("assistant queue capacity reached")
            task_id = uuid4().hex
            try:
                future = self._executor.submit(
                    self._run, task_id, assistant_id, dict(payload), handler
                )
            except BaseException:
                self._slots.release()
                raise
            self._futures[task_id] = future

            def finished(done: Future[AssistantResult]) -> None:
                with self._lock:
                    self._futures.pop(task_id, None)
                self._slots.release()

            future.add_done_callback(finished)
            return future

    @staticmethod
    def _run(
        task_id: str, assistant_id: str, payload: Mapping[str, Any], handler: Handler
    ) -> AssistantResult:
        return AssistantResult(task_id, assistant_id, handler(payload))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            futures = tuple(self._futures.values())
            registered = tuple(sorted(self._handlers))
            closed = self._closed
        return {
            "logical_assistants": len(ASSISTANT_ROLES),
            "registered_handlers": list(registered),
            "max_workers": self.max_workers,
            "max_pending": self.max_pending,
            "pending": len(futures),
            "running": sum(f.running() for f in futures),
            "closed": closed,
            "execution_mode": "trusted_registered_handlers_only",
            "generated_code_execution": False,
            "autonomous_branch_writes": False,
        }

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = True) -> None:
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=cancel_pending)
