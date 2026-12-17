"""Linux inotify monitor for registered vaults with incremental reconciliation."""

from __future__ import annotations

from .connection import connect

import ctypes
import logging
import os
import select
import struct
import threading
import time
from contextlib import closing
from pathlib import Path

import psycopg2

from .vault_index import INDEXED_SUFFIXES, SKIPPED_DIRS, VaultIndex


_LOG = logging.getLogger(__name__)
_EVENT = struct.Struct("iIII")
_IN_CLOSE_WRITE = 0x00000008
_IN_MOVED_FROM = 0x00000040
_IN_MOVED_TO = 0x00000080
_IN_CREATE = 0x00000100
_IN_DELETE = 0x00000200
_IN_DELETE_SELF = 0x00000400
_IN_MOVE_SELF = 0x00000800
_IN_Q_OVERFLOW = 0x00004000
_IN_ISDIR = 0x40000000
_WATCH_MASK = (_IN_CLOSE_WRITE | _IN_MOVED_FROM | _IN_MOVED_TO | _IN_CREATE |
               _IN_DELETE | _IN_DELETE_SELF | _IN_MOVE_SELF)
_LIBC = ctypes.CDLL(None, use_errno=True)
_LIBC.inotify_init1.argtypes = [ctypes.c_int]
_LIBC.inotify_init1.restype = ctypes.c_int
_LIBC.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
_LIBC.inotify_add_watch.restype = ctypes.c_int


class VaultMonitor:
    def __init__(self, index: VaultIndex, *, debounce: float = 0.35,
                 discovery_interval: float = 10.0, audit_interval: float = 1800.0) -> None:
        self.index = index
        self.debounce = debounce
        self.discovery_interval = discovery_interval
        self.audit_interval = audit_interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._fd: int | None = None
        self._watches: dict[int, tuple[str, Path, Path]] = {}
        self._roots: dict[str, Path] = {}
        self._pending: dict[str, set[str]] = {}
        self._due: dict[str, float] = {}
        self._full: set[str] = set()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        fd = _LIBC.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1 failed")
        self._fd = fd
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="oke-vault-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        self._thread = None
        self._watches.clear()
        self._roots.clear()

    def _watch_tree(self, vault_id: str, root: Path, start: Path) -> None:
        for directory, dirs, _ in os.walk(start, followlinks=False):
            dirs[:] = [name for name in dirs if name not in SKIPPED_DIRS and not name.startswith(".")
                       and not (Path(directory) / name).is_symlink()]
            path = Path(directory)
            wd = _LIBC.inotify_add_watch(self._fd, os.fsencode(path), _WATCH_MASK)
            if wd < 0:
                raise OSError(ctypes.get_errno(), f"inotify watch failed: {path}")
            self._watches[wd] = (vault_id, root, path)

    def _discover(self) -> None:
        with closing(connect(self.index.core.dsn)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, root_path FROM oke.vaults")
                rows = cur.fetchall()
        for vault_id, raw_root in rows:
            key = str(vault_id)
            root = Path(raw_root)
            if key in self._roots or not root.is_dir():
                continue
            self._roots[key] = root
            self._watch_tree(key, root, root)
            self._full.add(key)

    def _read_events(self) -> None:
        if self._fd is None:
            return
        try:
            data = os.read(self._fd, 1024 * 1024)
        except BlockingIOError:
            return
        offset = 0
        while offset + _EVENT.size <= len(data):
            wd, mask, _, length = _EVENT.unpack_from(data, offset)
            offset += _EVENT.size
            name = os.fsdecode(data[offset:offset + length].split(b"\0", 1)[0])
            offset += length
            if mask & _IN_Q_OVERFLOW:
                self._full.update(self._roots)
                continue
            watch = self._watches.get(wd)
            if watch is None:
                continue
            vault_id, root, directory = watch
            path = directory / name if name else directory
            if mask & _IN_ISDIR:
                if name and not name.startswith(".") and name not in SKIPPED_DIRS and path.is_dir() and not path.is_symlink():
                    self._watch_tree(vault_id, root, path)
                self._full.add(vault_id)
            elif path.suffix.lower() in INDEXED_SUFFIXES and not name.startswith("."):
                self._pending.setdefault(vault_id, set()).add(path.relative_to(root).as_posix())
                self._due[vault_id] = time.monotonic() + self.debounce

    def _flush(self) -> None:
        now = time.monotonic()
        for vault_id in list(self._full):
            try:
                self.index.scan(vault_id)
                self._full.discard(vault_id)
                self._pending.pop(vault_id, None)
                self._due.pop(vault_id, None)
            except Exception:
                _LOG.exception("vault full reconciliation failed: %s", vault_id)
        for vault_id, due in list(self._due.items()):
            if now < due or vault_id in self._full:
                continue
            paths = self._pending.pop(vault_id, set())
            self._due.pop(vault_id, None)
            if not paths:
                continue
            try:
                self.index.scan_paths(vault_id, paths)
            except Exception:
                _LOG.exception("vault incremental reconciliation failed: %s", vault_id)
                self._full.add(vault_id)

    def _run(self) -> None:
        next_discovery = 0.0
        next_audit = time.monotonic() + self.audit_interval
        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_discovery:
                try:
                    self._discover()
                except Exception:
                    _LOG.exception("vault discovery failed")
                next_discovery = now + self.discovery_interval
            if now >= next_audit:
                self._full.update(self._roots)
                next_audit = now + self.audit_interval
            try:
                ready, _, _ = select.select([self._fd], [], [], 0.1)
                if ready:
                    self._read_events()
                self._flush()
            except Exception:
                _LOG.exception("vault monitor event loop failed")
                self._stop.wait(0.5)
