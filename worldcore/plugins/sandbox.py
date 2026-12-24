"""Opt-in supervisor contract for externally isolated plugin processes.

This module does not claim to provide an OS sandbox. Operators must configure a
trusted sandbox launcher (for example, a container/runtime policy) that enforces
filesystem, network, syscall and resource isolation. Without that launcher,
plugin execution is disabled.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import threading
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager


class SandboxUnavailableError(RuntimeError):
    """Raised when no trusted external sandbox launcher is configured."""


class SandboxExecutionError(RuntimeError):
    """Raised when an isolated plugin process fails or violates the protocol."""


class SandboxExecutionCancelled(SandboxExecutionError):
    """Raised when an active plugin process is explicitly cancelled."""


@dataclass(frozen=True)
class SandboxResult:
    plugin_id: str
    return_code: int
    output: dict[str, object]


class PluginProcessSupervisor:
    """Launch a plugin only through an operator-supplied isolation executable."""

    def __init__(
        self,
        launcher: Sequence[str] | None = None,
        *,
        timeout_seconds: float = 10.0,
        max_output_bytes: int = 65_536,
        max_input_bytes: int = 1_048_576,
        cgroup_manager: CgroupV2Manager | None = None,
        cgroup_limits: CgroupV2Limits | None = None,
        reviewed: bool = True,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be a finite positive number")
        for name, value in (
            ("max_output_bytes", max_output_bytes),
            ("max_input_bytes", max_input_bytes),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if launcher is not None:
            if (
                isinstance(launcher, (str, bytes))
                or not isinstance(launcher, Sequence)
                or not launcher
                or any(not isinstance(item, str) or not item.strip() for item in launcher)
            ):
                raise ValueError("launcher must be a non-empty sequence of non-empty strings")
        if (cgroup_manager is None) != (cgroup_limits is None):
            raise ValueError("cgroup_manager and cgroup_limits must be configured together")
        if cgroup_manager is not None:
            if not callable(getattr(cgroup_manager, "create", None)) or not (
                callable(getattr(cgroup_manager, "remove", None))
                or callable(getattr(cgroup_manager, "terminate_and_remove", None))
            ):
                raise TypeError("cgroup_manager must provide create() and safe cleanup")
            if sum(item.count("{cgroup_path}") for item in (launcher or ())) != 1:
                raise ValueError("cgroup-enabled launcher must contain exactly one {cgroup_path} placeholder")
        self._cgroup_manager = cgroup_manager
        self._cgroup_limits = cgroup_limits
        self._launcher = tuple(launcher or ())
        self.reviewed = bool(reviewed)
        self._active_lock = threading.RLock()
        self._active_processes: dict[str, subprocess.Popen] = {}
        self._active_jobs: dict[str, object] = {}
        # Execution IDs are reserved before Popen to make startup cancellable.
        self._starting_ids: set[str] = set()
        self._cancelled_ids: set[str] = set()
        self._closed = False
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes
        self.max_input_bytes = max_input_bytes

    @classmethod
    def from_environment(cls) -> PluginProcessSupervisor:
        raw = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
        if not raw:
            return cls(reviewed=False)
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
        reviewed = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_REVIEWED", "").strip().lower() in {
            "1", "true", "yes",
        }
        cgroup_root = os.environ.get("WORLDCORE_PLUGIN_CGROUP_V2_ROOT", "").strip()
        cgroup_limit_names = {
            "WORLDCORE_PLUGIN_CGROUP_CPU_QUOTA_US": "cpu_quota_us",
            "WORLDCORE_PLUGIN_CGROUP_CPU_PERIOD_US": "cpu_period_us",
            "WORLDCORE_PLUGIN_CGROUP_MEMORY_MAX_BYTES": "memory_max_bytes",
            "WORLDCORE_PLUGIN_CGROUP_PIDS_MAX": "pids_max",
        }
        configured_limits = {
            field: os.environ[name].strip()
            for name, field in cgroup_limit_names.items()
            if os.environ.get(name, "").strip()
        }
        if configured_limits and not cgroup_root:
            raise ValueError(
                "WORLDCORE_PLUGIN_CGROUP_V2_ROOT is required when cgroup limits are configured"
            )
        if cgroup_root:
            from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager

            parsed_limits: dict[str, int] = {}
            for field, raw_value in configured_limits.items():
                try:
                    parsed_limits[field] = int(raw_value, 10)
                except ValueError as exc:
                    raise ValueError(f"invalid integer for cgroup setting {field}") from exc
            limits = CgroupV2Limits(**parsed_limits)
            manager = CgroupV2Manager(cgroup_root)
            return cls(
                launcher,
                cgroup_manager=manager,
                cgroup_limits=limits,
                reviewed=reviewed,
            )
        return cls(launcher, reviewed=reviewed)

    @property
    def enabled(self) -> bool:
        """Only enable process execution when the operator explicitly attests review."""
        return bool(self._launcher) and self.reviewed

    def cancel(self, execution_id: str) -> bool:
        """Terminate an active external process."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise ValueError("execution_id must be a non-empty string")
        with self._active_lock:
            process = self._active_processes.get(execution_id)
            job = self._active_jobs.get(execution_id)
            if process is None:
                if execution_id in self._starting_ids:
                    self._cancelled_ids.add(execution_id)
                    return True
                return False
            try:
                self._terminate_process(process, job)
            except Exception:
                # Do not report cancellation if the OS refused process control.
                return False
            self._cancelled_ids.add(execution_id)
            return True

    def cancel_pending(self, execution_id: str) -> bool:
        """Latch cancellation for an execution that is registered upstream but not launched yet."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise ValueError("execution_id must be a non-empty string")
        with self._active_lock:
            process = self._active_processes.get(execution_id)
            job = self._active_jobs.get(execution_id)
            if process is not None:
                try:
                    self._terminate_process(process, job)
                except Exception:
                    return False
                self._cancelled_ids.add(execution_id)
                return True
            self._cancelled_ids.add(execution_id)
            return True

    def clear_cancelled(self, execution_id: str) -> None:
        """Clear an upstream cancellation latch after its execution lifecycle ends."""
        with self._active_lock:
            if execution_id not in self._active_processes and execution_id not in self._starting_ids:
                self._cancelled_ids.discard(execution_id)

    def shutdown(self) -> dict[str, int]:
        """Fence new launches and terminate every active or starting process boundary."""
        with self._active_lock:
            self._closed = True
            active_ids = tuple(self._active_processes)
            starting_ids = tuple(self._starting_ids)
            for execution_id in starting_ids:
                self._cancelled_ids.add(execution_id)
        terminated = 0
        failed = 0
        for execution_id in active_ids:
            try:
                if self.cancel(execution_id):
                    terminated += 1
                else:
                    failed += 1
            except OSError:
                failed += 1
        return {
            "active_processes_seen": len(active_ids),
            "starting_processes_fenced": len(starting_ids),
            "termination_requests_confirmed": terminated,
            "termination_failures": failed,
        }

    def recover_orphaned_executions(self, execution_ids: Sequence[str]) -> dict[str, int] | None:
        """Clean cgroups belonging only to executions durably marked interrupted.

        Returns None when cgroup containment is not configured; process groups
        alone cannot provide reliable cross-process crash recovery.
        """
        if self._cgroup_manager is None:
            return None
        cleaned = 0
        missing = 0
        for execution_id in execution_ids:
            if not isinstance(execution_id, str) or not execution_id.strip():
                raise ValueError("execution_ids must contain non-empty strings")
            if self._cgroup_manager.recover_orphaned_execution(execution_id):
                cleaned += 1
            else:
                missing += 1
        return {"cgroups_terminated_and_removed": cleaned, "cgroups_not_found": missing}

    @staticmethod
    def _terminate_process(process: subprocess.Popen, job: object | None = None) -> None:
        import signal
        if job is not None:
            job.terminate()
        elif os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        elif process.poll() is None:
            process.kill()

    def execute(
        self,
        *,
        plugin_id: str,
        version: str,
        package_root: str | Path,
        entrypoint: str,
        payload: dict[str, object],
        execution_id: str | None = None,
        memory_limit_mb: int | None = None,
    ) -> SandboxResult:
        if not self.enabled:
            raise SandboxUnavailableError("plugin execution is disabled: no sandbox launcher configured")
        root = Path(package_root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("package_root must be a directory")
        relative = Path(entrypoint)
        if relative.is_absolute() or not relative.parts or any(part in {"..", "."} for part in relative.parts):
            raise ValueError("entrypoint must be a safe relative path")
        target = (root / relative).resolve(strict=True)
        if not target.is_file() or not target.is_relative_to(root):
            raise ValueError("entrypoint must resolve to a file inside package_root")

        if memory_limit_mb is not None and (
            isinstance(memory_limit_mb, bool)
            or not isinstance(memory_limit_mb, int)
            or memory_limit_mb <= 0
        ):
            raise ValueError("memory_limit_mb must be a positive integer")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise ValueError("plugin_id is required")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("version is required")
        try:
            encoded_payload = json.dumps(payload, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("sandbox payload must contain finite JSON values only") from exc
        request = {
            "protocol": "worldcore.plugin.v1",
            "plugin_id": plugin_id,
            "version": version,
            "entrypoint": str(relative),
            "payload": json.loads(encoded_payload),
        }
        encoded_request = json.dumps(request, separators=(",", ":"), allow_nan=False)
        if len(encoded_request.encode("utf-8")) > self.max_input_bytes:
            raise SandboxExecutionError("plugin request exceeded configured input limit")
        import signal

        if execution_id is not None and (
            not isinstance(execution_id, str) or not execution_id.strip()
        ):
            raise ValueError("execution_id must be a non-empty string")
        if self._cgroup_manager is not None and execution_id is None:
            raise ValueError("execution_id is required when cgroup enforcement is enabled")
        with self._active_lock:
            if self._closed:
                raise SandboxExecutionError("plugin process supervisor is shutting down")
            if execution_id is not None:
                if execution_id in self._active_processes or execution_id in self._starting_ids:
                    raise SandboxExecutionError("execution_id already has an active process")
                if execution_id in self._cancelled_ids:
                    self._cancelled_ids.discard(execution_id)
                    raise SandboxExecutionCancelled(
                        "plugin execution was cancelled before process startup"
                    )
                self._starting_ids.add(execution_id)
        cgroup_group: Path | None = None
        windows_job = None
        process = None
        try:
            if os.name == "nt":
                from worldcore.plugins.windows_job import WindowsJobObject
                windows_job = WindowsJobObject()
            if self._cgroup_manager is not None:
                effective_limits = self._cgroup_limits
                if memory_limit_mb is not None:
                    requested_bytes = memory_limit_mb * 1024 * 1024
                    effective_limits = replace(
                        effective_limits,
                        memory_max_bytes=min(effective_limits.memory_max_bytes, requested_bytes),
                    )
                cgroup_group = self._cgroup_manager.create(execution_id, effective_limits)
            launch_argv = [
                item.replace("{cgroup_path}", str(cgroup_group)) if cgroup_group is not None else item
                for item in self._launcher
            ]
            process = subprocess.Popen(
                [*launch_argv, "--", str(root), str(relative)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=False, shell=False, cwd=root,
                env={"PATH": os.defpath, "WORLDCORE_PLUGIN_PROTOCOL": "worldcore.plugin.v1"},
                close_fds=True, start_new_session=(os.name == "posix"),
                creationflags=0x00000004 if windows_job is not None else 0,
            )
            if windows_job is not None:
                windows_job.assign(int(process._handle))
                windows_job.resume_suspended_process(int(process._handle))
        except BaseException as launch_error:
            if process is not None and process.poll() is None:
                try:
                    process.kill()
                    process.wait(timeout=1.0)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if windows_job is not None:
                windows_job.close()
            if cgroup_group is not None:
                try:
                    getattr(self._cgroup_manager, "terminate_and_remove", self._cgroup_manager.remove)(cgroup_group)
                except Exception as cleanup_error:
                    raise SandboxExecutionError("failed to clean up execution cgroup after launch failure") from cleanup_error
            if execution_id is not None:
                with self._active_lock:
                    self._starting_ids.discard(execution_id)
                    self._cancelled_ids.discard(execution_id)
            if process is not None and os.name == "nt":
                raise SandboxExecutionError(
                    "Windows launcher could not be assigned to its Job Object"
                ) from launch_error
            raise
        if execution_id is not None:
            with self._active_lock:
                self._starting_ids.discard(execution_id)
                startup_cancelled = execution_id in self._cancelled_ids
                if not startup_cancelled:
                    self._active_processes[execution_id] = process
                    if windows_job is not None:
                        self._active_jobs[execution_id] = windows_job
            if startup_cancelled:
                termination_error: OSError | None = None
                try:
                    self._terminate_process(process, windows_job)
                except OSError as exc:
                    termination_error = exc
                    # Best-effort direct-child cleanup if process-group control
                    # is unavailable. Do not claim that descendant containment
                    # succeeded when the OS rejected the group signal.
                    if process.poll() is None:
                        try:
                            process.kill()
                        except OSError:
                            pass
                try:
                    process.wait(timeout=max(0.1, min(self.timeout_seconds, 1.0)))
                except subprocess.TimeoutExpired:
                    if process.poll() is None:
                        try:
                            process.kill()
                            process.wait(timeout=1.0)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
                finally:
                    with self._active_lock:
                        self._active_processes.pop(execution_id, None)
                        self._active_jobs.pop(execution_id, None)
                        self._starting_ids.discard(execution_id)
                        self._cancelled_ids.discard(execution_id)
                    if windows_job is not None:
                        windows_job.close()
                        windows_job = None
                    if cgroup_group is not None:
                        getattr(self._cgroup_manager, "terminate_and_remove", self._cgroup_manager.remove)(cgroup_group)
                        cgroup_group = None
                if termination_error is not None:
                    raise SandboxExecutionError(
                        "cancellation during startup could not terminate the full process boundary"
                    ) from termination_error
                raise SandboxExecutionCancelled(
                    "plugin execution was cancelled during process startup"
                )
        captured: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
        overflow = threading.Event()

        def terminate_process() -> None:
            # Kill descendants too, even if the process-group leader exited.
            self._terminate_process(process, windows_job)

        def drain(name: str, stream: object) -> None:
            # Read in bounded chunks and terminate immediately on overflow.
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                remaining = self.max_output_bytes + 1 - len(captured[name])
                if remaining > 0:
                    captured[name].extend(chunk[:remaining])
                if len(chunk) > remaining or len(captured[name]) > self.max_output_bytes:
                    overflow.set()
                    terminate_process()
                    break

        def write_input() -> None:
            try:
                process.stdin.write(encoded_request.encode("utf-8"))
                process.stdin.close()
            except (BrokenPipeError, OSError):
                pass

        readers = [
            threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
            threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
        ]
        writer = threading.Thread(target=write_input, daemon=True)
        for reader in readers:
            reader.start()
        writer.start()
        def cleanup_cgroup() -> None:
            nonlocal cgroup_group
            if cgroup_group is not None:
                group = cgroup_group
                try:
                    getattr(self._cgroup_manager, "terminate_and_remove", self._cgroup_manager.remove)(group)
                except Exception as exc:
                    raise SandboxExecutionError("execution cgroup could not be removed; process containment may remain") from exc
                cgroup_group = None

        def cleanup_windows_job() -> None:
            nonlocal windows_job
            if windows_job is not None:
                windows_job.close()
                windows_job = None

        def unregister_process() -> None:
            if execution_id is not None:
                with self._active_lock:
                    self._active_processes.pop(execution_id, None)
                    self._active_jobs.pop(execution_id, None)
                    self._starting_ids.discard(execution_id)
                    self._cancelled_ids.discard(execution_id)
            cleanup_cgroup()
            cleanup_windows_job()

        def finish_process() -> bool:
            """Atomically close cancellation registration and consume its outcome."""
            was_cancelled = False
            if execution_id is not None:
                with self._active_lock:
                    was_cancelled = execution_id in self._cancelled_ids
                    self._active_processes.pop(execution_id, None)
                    self._active_jobs.pop(execution_id, None)
                    self._starting_ids.discard(execution_id)
                    self._cancelled_ids.discard(execution_id)
            cleanup_cgroup()
            cleanup_windows_job()
            return was_cancelled

        def bounded_cleanup() -> None:
            terminate_process()
            try:
                process.wait(timeout=max(0.1, min(self.timeout_seconds, 1.0)))
            except subprocess.TimeoutExpired:
                # The process group was signalled; do not block the caller
                # forever if the immediate child cannot be reaped promptly.
                pass
            join_timeout = max(0.1, min(self.timeout_seconds, 1.0))
            for reader in readers:
                reader.join(timeout=join_timeout)
            writer.join(timeout=join_timeout)
            if any(reader.is_alive() for reader in readers) or writer.is_alive():
                for stream in (process.stdin, process.stdout, process.stderr):
                    try:
                        stream.close()
                    except OSError:
                        pass
            unregister_process()

        try:
            process.wait(timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            bounded_cleanup()
            raise SandboxExecutionError(
                "plugin process exceeded its time limit and was terminated"
            ) from exc
        except BaseException:
            bounded_cleanup()
            raise
        # A launcher can exit while a descendant keeps inherited stdout or
        # stderr descriptors open. Never wait indefinitely for pipe EOF.
        drain_timeout = max(0.1, min(self.timeout_seconds, 1.0))
        for reader in readers:
            reader.join(timeout=drain_timeout)
        if any(reader.is_alive() for reader in readers):
            terminate_process()
            for reader in readers:
                reader.join(timeout=drain_timeout)
            if any(reader.is_alive() for reader in readers):
                for stream in (process.stdout, process.stderr):
                    try:
                        stream.close()
                    except OSError:
                        pass
                unregister_process()
                raise SandboxExecutionError(
                    "plugin process descendants kept output pipes open after launcher exit"
                )
        writer.join(timeout=drain_timeout)
        if writer.is_alive():
            terminate_process()
            writer.join(timeout=drain_timeout)
            if writer.is_alive():
                try:
                    process.stdin.close()
                except OSError:
                    pass
                unregister_process()
                raise SandboxExecutionError(
                    "plugin process input pipe did not close after launcher exit"
                )
        # Checking cancellation and unregistering must be one atomic operation.
        # Otherwise cancel() could report success between the check and unregister,
        # while this invocation incorrectly returns a successful result.
        was_cancelled = finish_process()
        if was_cancelled:
            raise SandboxExecutionCancelled("plugin execution was cancelled")
        if overflow.is_set():
            raise SandboxExecutionError("plugin process output exceeded configured limit")
        completed_return_code = process.returncode
        stdout_text = bytes(captured["stdout"]).decode("utf-8", errors="strict")
        stderr_text = bytes(captured["stderr"]).decode("utf-8", errors="replace")
        if completed_return_code != 0:
            raise SandboxExecutionError(f"plugin process failed with exit code {completed_return_code}")
        try:
            output = json.loads(stdout_text)
        except json.JSONDecodeError as exc:
            raise SandboxExecutionError("plugin process returned invalid JSON") from exc
        if not isinstance(output, dict):
            raise SandboxExecutionError("plugin process response must be a JSON object")
        return SandboxResult(plugin_id, completed_return_code, output)
