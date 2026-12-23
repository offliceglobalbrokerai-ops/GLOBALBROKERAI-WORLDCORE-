"""Cross-process serialization for local plugin-manager mutations."""

from __future__ import annotations

import os
import stat
from contextlib import contextmanager
from pathlib import Path
from threading import Lock, RLock
from typing import Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

_registry_guard = Lock()
_thread_locks: dict[str, RLock] = {}


@contextmanager
def plugin_manager_lock(root: str | Path) -> Iterator[None]:
    """Serialize install/uninstall transactions across threads and processes.

    POSIX uses flock on a no-follow, regular lock file. Other platforms retain
    in-process serialization rather than failing to import the package.
    """
    manager_root = Path(root).resolve(strict=True)
    lock_path = manager_root / ".plugin-manager.lock"
    key = str(lock_path)
    with _registry_guard:
        thread_lock = _thread_locks.setdefault(key, RLock())

    with thread_lock:
        flags = os.O_CREAT | os.O_RDWR
        flags |= getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(lock_path, flags, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise RuntimeError("plugin manager lock must be a regular file")
            if fcntl is not None:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)
