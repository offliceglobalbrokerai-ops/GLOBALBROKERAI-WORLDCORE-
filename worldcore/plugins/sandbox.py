"""Fail-closed supervisor contract for externally isolated plugin processes.

A configured launcher is not proof of isolation. Execution requires a trusted
host verifier that confirms the launcher's filesystem, network, syscall and
resource-enforcement contract. Environment configuration alone never enables
plugin execution. This module does not itself implement an OS sandbox.
"""
from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import uuid
import time
from collections import defaultdict
from collections.abc import Callable, ContextManager, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, Thread


class SandboxUnavailableError(RuntimeError):
    """Raised when trusted host verification of sandbox enforcement is unavailable."""


class SandboxExecutionError(RuntimeError):
    """Raised when an isolated plugin process fails or violates the protocol."""


@dataclass(frozen=True)
class SandboxResult:
    plugin_id: str
    return_code: int
    output: dict[str, object]


def linux_process_identity(pid: int) -> dict[str, int | str] | None:
    """Return a verifiable Linux process identity; never infer identity from PID alone."""
    if os.name != "posix" or not Path("/proc").is_dir():
        return None
    try:
        stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        tail = stat_text[stat_text.rfind(")") + 2 :].split()
        if len(tail) <= 19:
            return None
        process_group = int(tail[2])
        start_ticks = int(tail[19])
        status = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
        uid_line = next(line for line in status.splitlines() if line.startswith("Uid:"))
        uid = int(uid_line.split()[1])
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        machine_id_path = Path("/etc/machine-id")
        machine_id = machine_id_path.read_text().strip() if machine_id_path.is_file() else ""
        if not boot_id or not machine_id:
            return None
        return {
            "pid": pid, "process_group": process_group,
            "start_ticks": start_ticks, "uid": uid,
            "boot_id": boot_id, "machine_id": machine_id,
        }
    except (OSError, ValueError, StopIteration, IndexError):
        return None


class PluginProcessSupervisor:
    """Launch a plugin only through an operator-supplied isolation executable."""

    def __init__(
        self,
        launcher: Sequence[str] | None = None,
        *,
        timeout_seconds: float = 10.0,
        max_output_bytes: int = 65_536,
        max_input_bytes: int = 1_048_576,
        enforcement_verifier: Callable[[tuple[str, ...]], bool] | None = None,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be a finite positive number")
        if (
            isinstance(max_output_bytes, bool)
            or not isinstance(max_output_bytes, int)
            or max_output_bytes <= 0
        ):
            raise ValueError("max_output_bytes must be a positive integer")
        if (
            isinstance(max_input_bytes, bool)
            or not isinstance(max_input_bytes, int)
            or max_input_bytes <= 0
        ):
            raise ValueError("max_input_bytes must be a positive integer")
        if isinstance(launcher, (str, bytes)):
            raise ValueError("launcher must be a sequence of argument strings")
        self._launcher = tuple(launcher or ())
        if any(
            not isinstance(item, str) or not item or "\\x00" in item
            for item in self._launcher
        ):
            raise ValueError("launcher arguments must be non-empty strings without NUL bytes")
        # A launcher path is configuration, not evidence that OS isolation is active.
        # Only trusted host integration may provide a verifier for its enforcement
        # contract; environment configuration deliberately cannot provide one.
        self._enforcement_verifier = enforcement_verifier
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes
        self.max_input_bytes = max_input_bytes
        self._active_lock = Lock()
        self._active: dict[tuple[str, str], set[subprocess.Popen]] = defaultdict(set)
        self._termination_generation: dict[tuple[str, str], int] = defaultdict(int)

    @staticmethod
    def _terminate_process_tree(process: subprocess.Popen) -> None:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass
        except OSError:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            except OSError as kill_error:
                raise SandboxExecutionError(
                    "unable to signal plugin process or its process group"
                ) from kill_error

    def terminate_plugin(self, tenant_id: str, plugin_id: str) -> int:
        """Cancel and wait for processes scoped to one tenant plugin.

        This is an in-memory execution cancellation primitive, not a persistent
        permission revocation. A later authorized request may launch a new process.
        """
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise ValueError("plugin_id is required")
        scope = (tenant_id, plugin_id)
        with self._active_lock:
            self._termination_generation[scope] += 1
            processes = tuple(self._active.get(scope, set()))
        for process in processes:
            self._terminate_process_tree(process)
        deadline = time.monotonic() + 2.0
        for process in processes:
            remaining = max(0.0, deadline - time.monotonic())
            try:
                process.wait(timeout=remaining)
            except subprocess.TimeoutExpired as exc:
                raise SandboxExecutionError(
                    "plugin process did not terminate after cancellation"
                ) from exc
            if os.name == "posix":
                while True:
                    try:
                        os.killpg(process.pid, 0)
                    except ProcessLookupError:
                        break
                    except OSError as exc:
                        raise SandboxExecutionError(
                            "unable to verify plugin process group termination"
                        ) from exc
                    if time.monotonic() >= deadline:
                        raise SandboxExecutionError(
                            "plugin process group did not terminate after cancellation"
                        )
                    time.sleep(0.01)
        return len(processes)

    def recover_orphaned_processes(
        self, records: Sequence[dict[str, object]],
        remove_record: Callable[[str], object],
    ) -> dict[str, int | str]:
        """Recover stale process registrations without trusting a PID by itself.

        Recovery is supported only on Linux with readable /proc and machine identity.
        Records from another host are never touched. PID reuse, boot changes and
        missing processes are handled without signaling an unrelated process.
        """
        current_host = linux_process_identity(os.getpid())
        if current_host is None:
            return {
                "status": "unsupported", "terminated": 0, "stale": 0,
                "active": 0, "unresolved": len(records),
            }
        terminated = stale = unresolved = active = 0
        for record in records:
            execution_id = record.get("execution_id")
            if not isinstance(execution_id, str) or not execution_id:
                unresolved += 1
                continue
            if record.get("machine_id") != current_host["machine_id"]:
                continue
            if record.get("boot_id") != current_host["boot_id"]:
                # A changed boot ID may mean a reboot or a cloned machine ID.
                # Without stronger host attestation, retain rather than erase it.
                unresolved += 1
                continue
            pid = record.get("pid")
            pgid = record.get("process_group")
            if (
                isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0
                or isinstance(pgid, bool) or not isinstance(pgid, int) or pgid != pid
            ):
                unresolved += 1
                continue
            recorded_start_ticks = record.get("start_ticks")
            recorded_uid = record.get("uid")
            if (
                isinstance(recorded_start_ticks, bool)
                or not isinstance(recorded_start_ticks, int)
                or recorded_start_ticks <= 0
                or isinstance(recorded_uid, bool)
                or not isinstance(recorded_uid, int)
                or recorded_uid < 0
            ):
                unresolved += 1
                continue
            identity = linux_process_identity(pid)
            if identity is None:
                # If the leader vanished but its process group remains, retain the
                # record: descendants may still be alive, but group ownership is
                # no longer provable from the leader's PID.
                if Path(f"/proc/{pid}").exists():
                    unresolved += 1
                    continue
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    remove_record(execution_id)
                    stale += 1
                except OSError:
                    unresolved += 1
                else:
                    unresolved += 1
                continue
            expected = (
                recorded_start_ticks, recorded_uid,
                record.get("machine_id"), record.get("boot_id"),
            )
            observed = (
                identity.get("start_ticks"), identity.get("uid"),
                identity.get("machine_id"), identity.get("boot_id"),
            )
            if expected != observed or identity.get("process_group") != pgid:
                # PID reuse makes the recorded group ambiguous. Remove only when
                # the group is provably absent; never signal an unverified group.
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    remove_record(execution_id)
                    stale += 1
                except OSError:
                    unresolved += 1
                else:
                    unresolved += 1
                continue
            owner_pid = record.get("owner_pid")
            owner_start = record.get("owner_start_ticks")
            owner_uid = record.get("owner_uid")
            if (
                isinstance(owner_pid, bool) or not isinstance(owner_pid, int)
                or owner_pid <= 0
                or isinstance(owner_start, bool) or not isinstance(owner_start, int)
                or owner_start <= 0
                or isinstance(owner_uid, bool) or not isinstance(owner_uid, int)
                or owner_uid < 0
            ):
                unresolved += 1
                continue
            owner_identity = linux_process_identity(owner_pid)
            if owner_identity is not None:
                if (
                    owner_identity.get("start_ticks") == owner_start
                    and owner_identity.get("uid") == owner_uid
                    and owner_identity.get("machine_id") == current_host["machine_id"]
                    and owner_identity.get("boot_id") == current_host["boot_id"]
                ):
                    # Another live application worker still owns this process.
                    active += 1
                    continue
                # Owner PID has been reused; the recorded worker is gone.
            elif Path(f"/proc/{owner_pid}").exists():
                unresolved += 1
                continue
            # The owner process is gone; only now may this exact child group be reaped.
            try:
                os.killpg(pgid, signal.SIGKILL)
            except ProcessLookupError:
                remove_record(execution_id)
                stale += 1
                continue
            except OSError:
                unresolved += 1
                continue
            deadline = time.monotonic() + 2.0
            while True:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    remove_record(execution_id)
                    terminated += 1
                    break
                except OSError:
                    unresolved += 1
                    break
                if time.monotonic() >= deadline:
                    unresolved += 1
                    break
                time.sleep(0.01)
        return {
            "status": "complete" if unresolved == 0 else "partial",
            "terminated": terminated, "stale": stale,
            "active": active, "unresolved": unresolved,
        }

    def execution_generation(self, tenant_id: str, plugin_id: str) -> int:
        """Capture the cancellation generation before authorization begins."""
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise ValueError("plugin_id is required")
        with self._active_lock:
            return self._termination_generation[(tenant_id, plugin_id)]

    @classmethod
    def from_environment(cls) -> PluginProcessSupervisor:
        raw = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
        if not raw:
            return cls()
        try:
            launcher = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER must be a JSON argv array") from exc
        if (
            not isinstance(launcher, list)
            or not launcher
            or any(not isinstance(item, str) or not item for item in launcher)
        ):
            raise ValueError("sandbox launcher must be a non-empty JSON argv array")
        return cls(launcher)

    @property
    def enabled(self) -> bool:
        if not self._launcher or self._enforcement_verifier is None:
            return False
        try:
            return self._enforcement_verifier(self._launcher) is True
        except Exception:
            return False

    def _require_verified_enforcement(self) -> None:
        if not self._launcher or self._enforcement_verifier is None:
            raise SandboxUnavailableError(
                "plugin execution is disabled: sandbox enforcement has not been verified"
            )
        try:
            verified = self._enforcement_verifier(self._launcher)
        except Exception as exc:
            raise SandboxUnavailableError(
                "plugin execution is disabled: sandbox enforcement verification failed"
            ) from exc
        if verified is not True:
            raise SandboxUnavailableError(
                "plugin execution is disabled: sandbox enforcement has not been verified"
            )

    def execute(
        self,
        *,
        plugin_id: str,
        version: str,
        package_root: str | Path,
        tenant_id: str = "",
        expected_generation: int | None = None,
        launch_guard: Callable[[], ContextManager[object]] | None = None,
        authorization_check: Callable[[], bool] | None = None,
        process_started: Callable[[subprocess.Popen, object], Callable[[], None]] | None = None,
        entrypoint: str,
        payload: dict[str, object],
    ) -> SandboxResult:
        if expected_generation is not None and (
            isinstance(expected_generation, bool)
            or not isinstance(expected_generation, int)
            or expected_generation < 0
        ):
            raise ValueError("expected_generation must be a non-negative integer")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise ValueError("plugin_id is required")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("version is required")
        if not isinstance(tenant_id, str):
            raise ValueError("tenant_id must be a string")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        self._require_verified_enforcement()
        root = Path(package_root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("package_root must be a directory")
        relative = Path(entrypoint)
        if (
            relative.is_absolute()
            or not relative.parts
            or any(part in {"..", "."} for part in relative.parts)
        ):
            raise ValueError("entrypoint must be a safe relative path")
        target = (root / relative).resolve(strict=True)
        if not target.is_file() or not target.is_relative_to(root):
            raise ValueError("entrypoint must resolve to a file inside package_root")

        scope = (tenant_id, plugin_id)
        with self._active_lock:
            generation = (
                self._termination_generation[scope]
                if expected_generation is None
                else expected_generation
            )
            if generation != self._termination_generation[scope]:
                raise SandboxExecutionError("plugin execution was cancelled before launch")

        request = {
            "protocol": "worldcore.plugin.v1",
            "plugin_id": plugin_id,
            "version": version,
            "entrypoint": str(relative),
            "payload": payload,
        }
        try:
            request_bytes = json.dumps(
                request, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError) as exc:
            raise SandboxExecutionError(
                "plugin request must contain only strict JSON values"
            ) from exc
        if len(request_bytes) > self.max_input_bytes:
            raise SandboxExecutionError("plugin request exceeded configured input limit")

        with self._active_lock:
            if self._termination_generation[scope] != generation:
                raise SandboxExecutionError("plugin execution was cancelled before launch")

        guard = launch_guard() if launch_guard is not None else nullcontext()
        unregister_process: Callable[[], None] | None = None
        try:
            # A durable metadata-store guard can hold SQLite's write reservation
            # across Popen and local active-registry insertion. Revocation then
            # linearizes before launch or after this process is visible to the
            # local supervisor; it cannot slip through the launch gap.
            with guard as guard_context:
                process = subprocess.Popen(
                    [*self._launcher, "--", str(root), str(relative)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    shell=False,
                    cwd=root,
                    env={"PATH": os.defpath, "WORLDCORE_PLUGIN_PROTOCOL": "worldcore.plugin.v1"},
                    start_new_session=(os.name == "posix"),
                )
                with self._active_lock:
                    if self._termination_generation[scope] != generation:
                        self._terminate_process_tree(process)
                        process.wait()
                        raise SandboxExecutionError(
                            "plugin execution was cancelled during process launch"
                        )
                    self._active[scope].add(process)
                if process_started is not None:
                    try:
                        unregister_process = process_started(process, guard_context)
                    except Exception:
                        self._terminate_process_tree(process)
                        process.wait()
                        with self._active_lock:
                            self._active[scope].discard(process)
                        raise
        except OSError as exc:
            raise SandboxExecutionError("sandbox launcher could not be started") from exc
        except Exception:
            if "process" in locals():
                try:
                    self._terminate_process_tree(process)
                    process.wait(timeout=2.0)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                with self._active_lock:
                    self._active[scope].discard(process)
            if unregister_process is not None:
                unregister_process()
            raise

        output_exceeded = Event()
        output_lock = Lock()
        output_bytes = 0
        stdout_buffer = bytearray()
        stderr_buffer = bytearray()

        def terminate_process_tree() -> None:
            self._terminate_process_tree(process)

        def drain(stream, buffer: bytearray) -> None:
            nonlocal output_bytes
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    return
                with output_lock:
                    remaining = self.max_output_bytes - output_bytes
                    accepted = min(len(chunk), max(0, remaining))
                    if accepted:
                        buffer.extend(chunk[:accepted])
                        output_bytes += accepted
                    exceeded = accepted < len(chunk)
                if exceeded:
                    output_exceeded.set()
                    terminate_process_tree()

        def send_request() -> None:
            try:
                process.stdin.write(request_bytes)
                process.stdin.flush()
            except (BrokenPipeError, OSError):
                pass
            finally:
                try:
                    process.stdin.close()
                except OSError:
                    pass

        stdout_reader = Thread(target=drain, args=(process.stdout, stdout_buffer), daemon=True)
        stderr_reader = Thread(target=drain, args=(process.stderr, stderr_buffer), daemon=True)
        stdin_writer = Thread(target=send_request, daemon=True)
        stdout_reader.start()
        stderr_reader.start()
        stdin_writer.start()

        timed_out = False
        authorization_revoked = False
        deadline = time.monotonic() + self.timeout_seconds
        try:
            while True:
                if authorization_check is not None:
                    try:
                        authorized = authorization_check()
                    except Exception as exc:
                        terminate_process_tree()
                        process.wait()
                        raise SandboxExecutionError(
                            "plugin execution stopped because authorization status is unavailable"
                        ) from exc
                    if authorized is not True:
                        authorization_revoked = True
                        terminate_process_tree()
                        process.wait()
                        break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    terminate_process_tree()
                    process.wait()
                    break
                try:
                    process.wait(timeout=min(0.1, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            # The launcher must not leave descendants holding inherited pipes open.
            terminate_process_tree()
            stdin_writer.join(timeout=1)
            stdout_reader.join(timeout=1)
            stderr_reader.join(timeout=1)
            for stream in (process.stdin, process.stdout, process.stderr):
                try:
                    stream.close()
                except OSError:
                    pass
            with self._active_lock:
                active = self._active.get(scope)
                if active is not None:
                    active.discard(process)
                    if not active:
                        self._active.pop(scope, None)
            if unregister_process is not None:
                try:
                    unregister_process()
                except Exception as exc:
                    raise SandboxExecutionError(
                        "unable to clear durable plugin process registration"
                    ) from exc

        if authorization_revoked:
            raise SandboxExecutionError("plugin execution was revoked while running")
        if timed_out:
            raise SandboxExecutionError("plugin process exceeded its time limit")
        if stdout_reader.is_alive() or stderr_reader.is_alive() or stdin_writer.is_alive():
            raise SandboxExecutionError("sandbox process pipes did not close")
        if output_exceeded.is_set():
            raise SandboxExecutionError("plugin process output exceeded configured limit")

        stdout = bytes(stdout_buffer)
        if process.returncode != 0:
            raise SandboxExecutionError(
                f"plugin process failed with exit code {process.returncode}"
            )
        try:
            output = json.loads(stdout.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SandboxExecutionError("plugin process returned invalid JSON") from exc
        if not isinstance(output, dict):
            raise SandboxExecutionError("plugin process response must be a JSON object")
        return SandboxResult(plugin_id, process.returncode, output)
