import json

import pytest

from worldcore.plugins.storage import PluginStore


def test_plugin_store_uses_atomic_unique_temp_and_round_trips(tmp_path):
    path = tmp_path / "plugins.json"
    store = PluginStore(path)

    store.save({"sample": {"version": "1.0.0"}})

    assert path.read_text(encoding="utf-8").endswith("\n")
    assert store.load() == {"sample": {"version": "1.0.0"}}
    assert list(tmp_path.glob(".plugins.json.*.tmp")) == []


def test_plugin_store_rejects_symlinked_metadata(tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"outside": True}), encoding="utf-8")
    path = tmp_path / "plugins.json"
    path.symlink_to(outside)
    store = PluginStore(path)

    with pytest.raises(ValueError, match="must not be a symlink"):
        store.load()
    with pytest.raises(ValueError, match="must not be a symlink"):
        store.save({"changed": True})

    assert json.loads(outside.read_text(encoding="utf-8")) == {"outside": True}


def test_plugin_store_rejects_non_finite_json_and_preserves_previous_file(tmp_path):
    path = tmp_path / "plugins.json"
    store = PluginStore(path)
    store.save({"stable": True})
    original = path.read_bytes()

    with pytest.raises(ValueError):
        store.save({"invalid": float("nan")})

    assert path.read_bytes() == original
    assert list(tmp_path.glob(".plugins.json.*.tmp")) == []
