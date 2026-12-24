"""Concurrency regression tests for Kernel Runtime read/write serialization."""

from threading import Event, Thread

import pytest

from worldcore.kernel import Kernel


@pytest.mark.parametrize(
    ("kernel_reader", "store_reader"),
    [
        ("list_events", "list_events"),
        ("list_audit", "list_audit"),
        ("audit_integrity", "audit_integrity"),
    ],
)
def test_kernel_serializes_audit_reads_with_event_writes(
    tmp_path, monkeypatch, kernel_reader, store_reader
):
    kernel = Kernel(tmp_path / f"serialized-{kernel_reader}.sqlite3")
    kernel.record_event("test.seed", {"source": "seed"})

    reader_entered_store = Event()
    allow_reader_to_finish = Event()
    writer_started = Event()
    writer_finished = Event()
    errors = []
    original_reader = getattr(kernel.store, store_reader)

    def delayed_reader(*args, **kwargs):
        reader_entered_store.set()
        assert allow_reader_to_finish.wait(timeout=2)
        return original_reader(*args, **kwargs)

    monkeypatch.setattr(kernel.store, store_reader, delayed_reader)

    def read():
        try:
            getattr(kernel, kernel_reader)()
        except Exception as exc:  # pragma: no cover - asserted below
            errors.append(exc)

    def write():
        writer_started.set()
        try:
            kernel.record_event("test.concurrent_write", {"source": "writer"})
        except Exception as exc:  # pragma: no cover - asserted below
            errors.append(exc)
        finally:
            writer_finished.set()

    reader_thread = Thread(target=read)
    reader_thread.start()
    assert reader_entered_store.wait(timeout=2)

    writer_thread = Thread(target=write)
    writer_thread.start()
    assert writer_started.wait(timeout=2)
    assert not writer_finished.wait(timeout=0.05)

    allow_reader_to_finish.set()
    reader_thread.join(timeout=2)
    writer_thread.join(timeout=2)

    assert not reader_thread.is_alive()
    assert not writer_thread.is_alive()
    assert errors == []
    assert writer_finished.is_set()
    assert any(
        item["name"] == "test.concurrent_write"
        for item in kernel.list_events()
    )
