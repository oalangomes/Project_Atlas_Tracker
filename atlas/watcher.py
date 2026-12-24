from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import nullcontext
from typing import Callable

from .importer import ImportResult, SnapshotImporter
from .paths import read_snapshot_root
from .save_file import SAVE_SETTLE_NS, SaveCohortDeferred

LOGGER = logging.getLogger(__name__)
SAVE_NOTIFICATION_RETRY_SECONDS = 15.0


class HotFolderWatcher:
    """Polling watcher. Filesystem events are only triggers in the contract; validation remains authoritative."""

    def __init__(self, importer: SnapshotImporter, interval: float = 3.0, on_results: Callable[[list[ImportResult]], None] | None = None, match_stats_importer=None, on_match_stats: Callable[[list[dict[str, int]]], None] | None = None, *, scan_guard=nullcontext, snapshot_scan=None, save_reader=None):
        self.importer = importer
        self.save_reader = save_reader
        self.interval = max(1.0, interval)
        self.on_results = on_results
        self.match_stats_importer = match_stats_importer
        self.on_match_stats = on_match_stats
        self._scan_guard = scan_guard
        self._snapshot_scan = snapshot_scan
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._scan_lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._save_deadline: float | None = None
        self._save_notifications = None
        self._save_notification_lock = threading.Lock()
        self._save_notification_retry_at = 0.0
        self._thread: threading.Thread | None = None
        self.last_scan_at: float | None = None
        self.last_results: list[ImportResult] = []

    @property
    def thread_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._save_notification_retry_at = 0.0
        if self._ensure_save_notifications() or self.save_reader is not None:
            # Changes made before we subscribed have no directory event to replay.
            self._save_changed()
        self._thread = threading.Thread(target=self._run, name="snapshot-hot-folder", daemon=True)
        self._thread.start()

    def _ensure_save_notifications(self) -> bool:
        if self.save_reader is None or os.name != "nt":
            return False
        with self._save_notification_lock:
            if self._stop.is_set() or time.monotonic() < self._save_notification_retry_at:
                return False
            if self._save_notifications:
                if self._save_notifications.is_running():
                    return False
                self._save_notifications.stop()
                self._save_notifications = None
            root = self.save_reader.root
            if not root or not root.is_dir():
                self._save_notification_retry_at = time.monotonic() + SAVE_NOTIFICATION_RETRY_SECONDS
                return False
            from .save_directory_notifications import SaveDirectoryNotifications
            try:
                notifications = SaveDirectoryNotifications(root, self._save_changed)
                notifications.start()
            except OSError:
                self._save_notification_retry_at = time.monotonic() + SAVE_NOTIFICATION_RETRY_SECONDS
                LOGGER.warning("FC26 save notifications unavailable", exc_info=True)
                return False
            self._save_notifications = notifications
            return True

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        with self._save_notification_lock:
            if self._save_notifications:
                self._save_notifications.stop()
                self._save_notifications = None
        if self._thread:
            self._thread.join()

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
        if self.save_reader is not None:
            self._save_changed()

    def scan_once(self, *, read_save: bool = True, strict_save: bool = False) -> list[ImportResult]:
        with self._scan_lock:
            root = read_snapshot_root()
            # The separate process needs its own authority admission. Holding
            # the parent's writer slot while awaiting it would deadlock.
            imported = self._snapshot_scan(root) if self._snapshot_scan is not None and root is not None else None
            if imported and any(result.status == "imported" for result in imported):
                self.importer.database.automatic_reports_wake.set()
            with self._scan_guard():
                with self.importer.database.defer_automatic_reports_wake():
                    results = self._scan_once(root=root, read_save=read_save, imported=imported, strict_save=strict_save)
                if results and self.on_results:
                    self.on_results(results)
                return results

    def _scan_once(self, *, root, read_save: bool, imported=None, strict_save: bool = False) -> list[ImportResult]:
        self.last_results = []
        if root is not None:
            for name in ("incoming", "ready", "imported", "failed"):
                (root / name).mkdir(parents=True, exist_ok=True)
            self.last_results = self.importer.import_ready_root(root) if imported is None else imported
        linked = []
        scanned_matches = False
        if self.match_stats_importer is not None:
            try:
                self.match_stats_importer.scan_once()
                scanned_matches = True
                linked = list(getattr(self.match_stats_importer, "last_linked_matches", []) or [])
            except Exception:
                LOGGER.exception("MatchStats scan failed, deferring recovery")
        imported_snapshot = any(result.status == "imported" for result in self.last_results)
        save_changed = self._save_update_ready()
        scanned_save = False
        if self.save_reader is not None:
            try:
                if read_save or imported_snapshot or linked or save_changed or self.save_reader.has_pending_selection():
                    # Fixture proof must be available before ingesting save evidence.
                    self.save_reader.scan_once()
                    scanned_save = True
            except SaveCohortDeferred:
                if strict_save:
                    raise
                self._save_changed()
            except Exception:
                if strict_save:
                    raise
                LOGGER.exception("FC26 save scan failed")
        if (root is not None and scanned_matches
                and getattr(self.save_reader, "confirmed_matches", None) is not None):
            from .match_recovery_import import scan_recoveries
            try:
                linked.extend(scan_recoveries(self.save_reader, root, live=scanned_save))
            except Exception:
                if strict_save:
                    raise
                LOGGER.exception("FC26 partial match recovery failed")
        if linked and self.on_match_stats:
            self.on_match_stats(linked)
        self.last_scan_at = time.time()
        return self.last_results

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                if self._ensure_save_notifications():
                    # Reconcile writes missed during the subscription gap.
                    self._save_changed()
                self.scan_once(read_save=False)
            except Exception:
                # Importer records individual failures. A watcher-level exception must not terminate monitoring.
                pass
            with self._save_lock:
                deadline = self._save_deadline
            wait = self.interval if deadline is None else min(self.interval, max(0.0, deadline - time.monotonic()))
            self._wake.wait(wait)
