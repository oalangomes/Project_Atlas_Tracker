from __future__ import annotations

import logging
import os
import threading
import time
from typing import Callable

from .fc26_save_possession import SAVE_SETTLE_NS, SavePossessionImporter
from .importer import ImportResult, SnapshotImporter
from .paths import read_snapshot_root

LOGGER = logging.getLogger(__name__)


class HotFolderWatcher:
    """Polling watcher. Filesystem events are only triggers in the contract; validation remains authoritative."""

    def __init__(self, importer: SnapshotImporter, interval: float = 3.0, on_results: Callable[[list[ImportResult]], None] | None = None, match_stats_importer=None, on_match_stats: Callable[[list[dict[str, int]]], None] | None = None):
        self.importer = importer
        self.save_possession = SavePossessionImporter(importer.database)
        self.interval = max(1.0, interval)
        self.on_results = on_results
        self.match_stats_importer = match_stats_importer
        self.on_match_stats = on_match_stats
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._scan_lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._save_deadline: float | None = None
        self._save_notifications = None
        self._thread: threading.Thread | None = None
        self.last_scan_at: float | None = None
        self.last_results: list[ImportResult] = []

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        save_directory_exists = self.save_possession.root and self.save_possession.root.is_dir()
        if os.name == "nt" and save_directory_exists:
            from .save_directory_notifications import SaveDirectoryNotifications
            try:
                self._save_notifications = SaveDirectoryNotifications(self.save_possession.root, self._save_changed)
                self._save_notifications.start()
            except OSError:
                self._save_notifications = None
                LOGGER.warning("FC26 save notifications unavailable", exc_info=True)
        if save_directory_exists:
            # Changes made before we subscribed have no directory event to replay.
            self._save_changed()
        self._thread = threading.Thread(target=self._run, name="snapshot-hot-folder", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._save_notifications:
            self._save_notifications.stop()
            self._save_notifications = None
        if self._thread:
            self._thread.join(timeout=5)

    def trigger(self) -> None:
        self._wake.set()

    def _save_changed(self) -> None:
        with self._save_lock:
            self._save_deadline = time.monotonic() + SAVE_SETTLE_NS / 1_000_000_000
        self._wake.set()

    def _save_update_ready(self) -> bool:
        with self._save_lock:
            if self._save_deadline is None or time.monotonic() < self._save_deadline:
                return False
            self._save_deadline = None
            return True

    def match_changed(self) -> None:
        """A manual fixture link committed outside the watcher."""
        self._save_changed()

    def scan_once(self, *, read_save: bool = True) -> list[ImportResult]:
        with self._scan_lock:
            with self.importer.database.defer_automatic_reports_wake():
                results = self._scan_once(read_save=read_save)
            if results and self.on_results:
                self.on_results(results)
            return results

    def _scan_once(self, *, read_save: bool) -> list[ImportResult]:
        root = read_snapshot_root()
        self.last_results = []
        if root is not None:
            for name in ("incoming", "ready", "imported", "failed"):
                (root / name).mkdir(parents=True, exist_ok=True)
            self.last_results = self.importer.import_ready_root(root)
        linked = []
        if self.match_stats_importer is not None:
            try:
                self.match_stats_importer.scan_once()
                linked = list(getattr(self.match_stats_importer, "last_linked_matches", []) or [])
            except Exception:
                pass
        imported_snapshot = any(result.status == "imported" for result in self.last_results)
        save_changed = self._save_update_ready()
        if read_save or imported_snapshot or linked or save_changed:
            try:
                # Fixture proof must be available before reading save evidence.
                self.save_possession.scan_once()
            except Exception:
                LOGGER.exception("FC26 save possession scan failed")
        if linked and self.on_match_stats:
            self.on_match_stats(linked)
        self.last_scan_at = time.time()
        return self.last_results

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.scan_once(read_save=False)
            except Exception:
                # Importer records individual failures. A watcher-level exception must not terminate monitoring.
                pass
            with self._save_lock:
                deadline = self._save_deadline
            wait = self.interval if deadline is None else min(self.interval, max(0.0, deadline - time.monotonic()))
            self._wake.wait(wait)
