"""Tests for GLOBAL AUTO-REPAIR ENGINE X."""
from __future__ import annotations

from pathlib import Path

import pytest

from worldcore.global_autorepair import (
    GlobalAutoRepairEngine,
    RepairAdapter,
)


def make_repo(tmp_path: Path) -> Path:
    (tmp_path / "worldcore" / "sample").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "worldcore" / "sample" / "service.py").write_text(
        "def answer():\n    return 42\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_service.py").write_text(
        "def test_answer():\n    assert 42 == 42\n", encoding="utf-8"
    )
    return tmp_path


def test_discovery_finds_component_and_matching_test(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    engine = GlobalAutoRepairEngine(root)
    components = engine.discover()
    assert [item.component_id for item in components] == ["sample/service"]
    assert [path.name for path in components[0].test_files] == ["test_service.py"]


def test_unknown_component_is_rejected(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    engine = GlobalAutoRepairEngine(root)
    with pytest.raises(KeyError):
        engine.run_component("../outside")


def test_syntax_diagnostic_marks_invalid_module(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    source = root / "worldcore" / "sample" / "service.py"
    source.write_text("def broken(:\n", encoding="utf-8")
    engine = GlobalAutoRepairEngine(root)
    result = engine.run_component("sample/service")
    assert result["initial_diagnosis"]["status"] == "FAIL"
    assert result["overall"] == "ATTENTION_REQUIRED"


def test_repair_adapter_backups_and_retests(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    source = root / "worldcore" / "sample" / "service.py"
    source.write_text("def answer(:\n", encoding="utf-8")
    engine = GlobalAutoRepairEngine(root)

    def apply(repository_root: Path) -> None:
        (repository_root / "worldcore" / "sample" / "service.py").write_text(
            "def answer():\n    return 42\n", encoding="utf-8"
        )

    def verify(repository_root: Path) -> bool:
        text = (repository_root / "worldcore" / "sample" / "service.py").read_text(
            encoding="utf-8"
        )
        compile(text, "service.py", "exec")
        return "return 42" in text

    engine.register_repairer(
        RepairAdapter(
            component_id="sample/service",
            target_paths=(Path("worldcore/sample/service.py"),),
            apply=apply,
            verify=verify,
            description="Restore known-good sample implementation",
        )
    )
    result = engine.run_component("sample/service", repair=True)
    assert result["repair"]["status"] == "REPAIRED"
    assert result["repair"]["verified"] is True
    assert result["overall"] == "PASS"
    assert list((root / ".global_autorepair_backups").rglob("service.py"))


def test_repair_without_registered_adapter_is_blocked(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    (root / "worldcore" / "sample" / "service.py").write_text("def broken(:\n")
    engine = GlobalAutoRepairEngine(root)
    result = engine.run_component("sample/service", repair=True)
    assert result["repair"]["status"] == "BLOCKED"
    assert result["overall"] == "ATTENTION_REQUIRED"


def test_verified_baseline_restores_a_broken_module(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    source = root / "worldcore" / "sample" / "service.py"
    engine = GlobalAutoRepairEngine(root)

    baseline_result = engine.run_component("sample/service", save_baseline=True)
    assert baseline_result["overall"] == "PASS"

    source.write_text("def damaged(:\\n", encoding="utf-8")
    repaired = engine.run_component("sample/service", repair=True)

    assert repaired["repair"]["status"] == "REPAIRED"
    assert repaired["repair"]["baseline_used"] is True
    assert repaired["repair"]["verified"] is True
    assert repaired["overall"] == "PASS"
    assert "return 42" in source.read_text(encoding="utf-8")
