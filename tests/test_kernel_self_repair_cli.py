from worldcore.kernel.self_repair_cli import main


def test_cli_writes_json_and_safe_markdown_summary(tmp_path, capsys):
    diagnostic = tmp_path / "pytest.log"
    output = tmp_path / "repair.json"
    diagnostic.write_text("FAILED tests/test_demo.py::test_case - AssertionError", encoding="utf-8")

    assert main(["--input", str(diagnostic), "--output", str(output)]) == 0

    rendered = capsys.readouterr().out
    assert "WORLDCORE SELF-REPAIR ENGINE X" in rendered
    assert "test_assertion" in rendered
    assert "Automatic changes: **disabled**" in rendered
    assert output.exists()
    assert "FAILED tests/test_demo.py" not in output.read_text(encoding="utf-8")


def test_cli_returns_error_for_missing_input(tmp_path, capsys):
    missing = tmp_path / "missing.log"
    assert main(["--input", str(missing)]) == 2
    assert "self-repair diagnostic failed" in capsys.readouterr().err
