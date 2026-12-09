import os
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from atlas.save_directory_notifications import SaveDirectoryNotifications
from atlas.watcher import HotFolderWatcher


@unittest.skipUnless(os.name == "nt", "Windows file notifications")
class SaveDirectoryNotificationsTests(unittest.TestCase):
    def test_os_signal_tracks_created_and_updated_save(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            changed = threading.Event()
            watcher = SaveDirectoryNotifications(path, changed.set)
            watcher.start()
            try:
                self.assertFalse(changed.wait(0.05))
                save = path / "CmMgr-test"
                save.write_bytes(b"new save")
                self.assertTrue(changed.wait(3))
                changed.clear()
                save.write_bytes(b"updated save")
                self.assertTrue(changed.wait(3))
            finally:
                watcher.stop()

    def test_watcher_recovers_a_failed_native_subscription_without_restarting_atlas(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            watcher = HotFolderWatcher(SimpleNamespace(database=None), interval=1)
            watcher.save_possession = SimpleNamespace(root=path)
            watchdog = threading.Event()
            original_changed = watcher._save_changed

            def changed():
                original_changed()
                watchdog.set()

            with patch.object(watcher, "scan_once"), patch.object(watcher, "_save_changed", side_effect=changed):
                watcher.start()
                try:
                    failed = watcher._save_notifications
                    watchdog.clear()
                    with patch.object(failed._kernel, "FindNextChangeNotification", return_value=False):
                        (path / "CmMgr-interrupt").write_bytes(b"fail first rearm")
                        failed._thread.join(3)
                        self.assertFalse(failed._thread.is_alive())
                    watcher.trigger()
                    self.assertTrue(watchdog.wait(4), "the watcher never recovered the failed Win32 subscription")
                    self.assertIsNot(watcher._save_notifications, failed)
                    watchdog.clear()
                    (path / "CmMgr-later").write_bytes(b"another save")
                    self.assertTrue(watchdog.wait(3), "future directory events were lost")
                finally:
                    watcher.stop()
