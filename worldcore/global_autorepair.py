"""Repository-wide, allowlisted diagnostics and transactional self-repair.

The engine discovers Python components, compiles their source, and runs only
pytest files discovered inside the configured tests directory. It never accepts
shell commands, executes arbitrary repair text, or changes files without an
explicit trusted RepairAdapter registered by application code.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from uuid import uuid4


@dataclass(frozen=True)
class Component:
    component_id: str
    source_files: tuple[Path, ...]
    test_files: tuple[Path, ...]


@dataclass(frozen=True)
class RepairAdapter:
    """Trusted in-process repair routine with declared write scope and verifier."""

    component_id: str
    target_paths: tuple[Path, ...]
    apply: Callable[[Path], None]
    verify: Callable[[Path], bool]
    description: str


class GlobalAutoRepairEngine:
    """Discover, diagnose, test, and safely repair individual repository modules."""

    def __init__(
        self,
        repository_root: str | Path,
        *,
        source_root: str = "worldcore",
        tests_root: str = "tests",
        timeout_seconds: int = 180,
        output_limit: int = 12000,
    ) -> None:
        self.root = Path(repository_root).resolve()
        self.source_root = self._inside_root(source_root)
        self.tests_root = self._inside_root(tests_root)
        if not self.root.is_dir():
            raise ValueError("repository_root must be an existing directory")
        if not 1 <= timeout_seconds <= 3600:
            raise ValueError("timeout_seconds must be between 1 and 3600")
        self.timeout_seconds = timeout_seconds
        self.output_limit = max(1000, output_limit)
        self._repairers: dict[str, RepairAdapter] = {}

    def _inside_root(self, value: str | Path) -> Path:
        path = (self.root / value).resolve()
        if path != self.root and self.root not in path.parents:
            raise ValueError("Configured path escapes repository root")
        return path

    def _relative(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def discover(self) -> list[Component]:
        """Discover Python source modules and matching repository test files."""
        if not self.source_root.is_dir():
            return []
        test_files = sorted(self.tests_root.rglob("test_*.py")) if self.tests_root.is_dir() else []
        components: list[Component] = []
        for source in sorted(self.source_root.rglob("*.py")):
            if "__pycache__" in source.parts or source.name == "__init__.py":
                continue
            relative = source.relative_to(self.source_root).with_suffix("")
            component_id = relative.as_posix()
            stem = source.stem
            package_prefix = "_".join(relative.parts[:-1])
            candidate_names = {f"test_{stem}.py"}
            if package_prefix:
                candidate_names.add(f"test_{package_prefix}_{stem}.py")
            matched = tuple(
                test for test in test_files
                if test.name in candidate_names
                or test.relative_to(self.tests_root).with_suffix("").as_posix()
                == f"test_{component_id.replace('/', '_')}"
            )
            components.append(
                Component(component_id, (source.resolve(),), tuple(sorted(set(matched))))
            )
        return components

    def register_repairer(self, adapter: RepairAdapter) -> None:
        """Register trusted code; duplicate registrations are rejected."""
        if adapter.component_id in self._repairers:
            raise ValueError(f"Repair adapter already registered: {adapter.component_id}")
        if not adapter.target_paths:
            raise ValueError("A repair adapter must declare at least one target path")
        safe_targets = tuple(self._inside_root(path) for path in adapter.target_paths)
        if any(not path.is_file() for path in safe_targets):
            raise ValueError("Every repair target must already be a regular file")
        self._repairers[adapter.component_id] = RepairAdapter(
            adapter.component_id, safe_targets, adapter.apply, adapter.verify,
            adapter.description,
        )

    def run_component(
        self, component_id: str, *, repair: bool = False, save_baseline: bool = False
    ) -> dict:
        components = {item.component_id: item for item in self.discover()}
        component = components.get(component_id)
        if component is None:
            raise KeyError(f"Unknown component: {component_id}")

        initial = self._diagnose(component)
        repair_result = {"attempted": False, "status": "NOT_NEEDED"}
        final = initial
        if initial["status"] != "PASS" and repair:
            adapter = self._repairers.get(component_id)
            if adapter is not None:
                repair_result = self._apply_repair(adapter)
            else:
                repair_result = self._restore_baseline(component)
                if repair_result is None:
                    repair_result = {
                        "attempted": False,
                        "status": "BLOCKED",
                        "reason": "No trusted repair adapter or previously passing baseline exists",
                    }
            if repair_result["status"] == "REPAIRED":
                final = self._diagnose(component)
                repair_result["verified"] = final["status"] == "PASS"
                if not repair_result["verified"]:
                    repair_result["status"] = "REPAIR_DID_NOT_PASS_RETEST"
        if save_baseline and final["status"] == "PASS":
            self._save_baseline(component)
        return {
            "component_id": component_id,
            "source_files": [self._relative(p) for p in component.source_files],
            "test_files": [self._relative(p) for p in component.test_files],
            "initial_diagnosis": initial,
            "repair": repair_result,
            "final_diagnosis": final,
            "overall": "PASS" if final["status"] == "PASS" else "ATTENTION_REQUIRED",
        }

    def run_all(self, *, repair: bool = False, save_baseline: bool = False) -> dict:
        results = [
            self.run_component(
                item.component_id, repair=repair, save_baseline=save_baseline
            )
            for item in self.discover()
        ]
        passed = sum(item["overall"] == "PASS" for item in results)
        return {
            "engine": "GLOBAL AUTO-REPAIR ENGINE X",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "repository_root": str(self.root),
            "repair_enabled": repair,
            "component_count": len(results),
            "passed_components": passed,
            "attention_required": len(results) - passed,
            "overall": "PASS" if passed == len(results) else "ATTENTION_REQUIRED",
            "results": results,
        }

    def _diagnose(self, component: Component) -> dict:
        started = time.monotonic()
        errors: list[str] = []
        for source in component.source_files:
            try:
                text = source.read_text(encoding="utf-8")
                compile(text, self._relative(source), "exec")
            except (OSError, UnicodeError, SyntaxError) as exc:
                errors.append(f"{self._relative(source)}: {type(exc).__name__}: {exc}")

        test_result = None
        if component.test_files and not errors:
            command = [
                sys.executable, "-m", "pytest", "-q", "--disable-warnings",
                "--maxfail=1", *[str(path) for path in component.test_files],
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=self.root,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                    check=False,
                )
                output = (completed.stdout + "\n" + completed.stderr).strip()
                test_result = {
                    "exit_code": completed.returncode,
                    "status": "PASS" if completed.returncode == 0 else "FAIL",
                    "output": output[-self.output_limit:],
                }
            except subprocess.TimeoutExpired as exc:
                test_result = {
                    "status": "TIMEOUT",
                    "output": str(exc)[-self.output_limit:],
                }
            except OSError as exc:
                test_result = {"status": "ERROR", "output": str(exc)}

        status = "FAIL" if errors else (
            test_result["status"] if test_result else "NO_TESTS"
        )
        # No matching test is not a pass: the component is only syntax-checked.
        if status == "NO_TESTS":
            status = "UNVERIFIED"
        return {
            "status": "PASS" if status == "PASS" else status,
            "syntax_errors": errors,
            "tests": test_result,
            "duration_seconds": round(time.monotonic() - started, 3),
        }

    def _baseline_directory(self, component: Component) -> Path:
        return self.root / ".global_autorepair_baseline" / component.component_id

    def _save_baseline(self, component: Component) -> None:
        """Store source only after syntax checks and the component tests pass."""
        baseline = self._baseline_directory(component)
        for source in component.source_files:
            destination = baseline / source.relative_to(self.root)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    def _restore_baseline(self, component: Component) -> dict | None:
        """Restore source from a prior passing snapshot, never from an unverified copy."""
        baseline = self._baseline_directory(component)
        pairs = [
            (source, baseline / source.relative_to(self.root))
            for source in component.source_files
        ]
        if not pairs or any(not saved.is_file() for _, saved in pairs):
            return None

        def apply(repository_root: Path) -> None:
            for target, saved in pairs:
                destination = repository_root / target.relative_to(self.root)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(saved, destination)

        def verify(repository_root: Path) -> bool:
            for target, _ in pairs:
                path = repository_root / target.relative_to(self.root)
                try:
                    compile(path.read_text(encoding="utf-8"), str(path), "exec")
                except (OSError, UnicodeError, SyntaxError):
                    return False
            return True

        adapter = RepairAdapter(
            component_id=component.component_id,
            target_paths=tuple(target for target, _ in pairs),
            apply=apply,
            verify=verify,
            description="Restore source files from a previously passing baseline",
        )
        result = self._apply_repair(adapter)
        result["baseline_used"] = True
        return result

    def _apply_repair(self, adapter: RepairAdapter) -> dict:
        backup_root = self.root / ".global_autorepair_backups" / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
        )
        saved: list[tuple[Path, Path]] = []
        try:
            backup_root.mkdir(parents=True, exist_ok=False)
            for target in adapter.target_paths:
                safe_target = self._inside_root(target)
                if not safe_target.is_file():
                    raise ValueError(f"Repair target is no longer a file: {target}")
                backup = backup_root / self._relative(safe_target)
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(safe_target, backup)
                saved.append((safe_target, backup))

            adapter.apply(self.root)
            if not adapter.verify(self.root):
                raise RuntimeError("Repair adapter verification returned false")
            return {
                "attempted": True,
                "status": "REPAIRED",
                "description": adapter.description,
                "backup_directory": self._relative(backup_root),
                "targets": [self._relative(path) for path, _ in saved],
            }
        except Exception as exc:
            rollback_errors: list[str] = []
            for target, backup in reversed(saved):
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(backup, target)
                except OSError as rollback_exc:
                    rollback_errors.append(
                        f"{self._relative(target)}: {type(rollback_exc).__name__}: {rollback_exc}"
                    )
            return {
                "attempted": True,
                "status": "ROLLBACK_FAILED" if rollback_errors else "BLOCKED",
                "reason": f"{type(exc).__name__}: {exc}",
                "rollback_errors": rollback_errors,
                "backup_directory": self._relative(backup_root),
            }


def main() -> int:
    parser = argparse.ArgumentParser(description="GLOBALBROKERAI safe module diagnostics")
    parser.add_argument("--root", default=".", help="Repository root")
    parser.add_argument("--module", help="Discovered component ID, e.g. ai/orchestrator")
    parser.add_argument(
        "--repair", action="store_true",
        help="Restore passing baselines or use registered repair adapters",
    )
    parser.add_argument(
        "--save-baseline", action="store_true",
        help="Save source snapshots only after a passing test run",
    )
    parser.add_argument("--timeout", type=int, default=180, help="Per-component pytest timeout")
    args = parser.parse_args()

    engine = GlobalAutoRepairEngine(args.root, timeout_seconds=args.timeout)
    report = (
        engine.run_component(args.module, repair=args.repair, save_baseline=args.save_baseline)
        if args.module else engine.run_all(repair=args.repair, save_baseline=args.save_baseline)
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
