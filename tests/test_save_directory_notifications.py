import os
from pathlib import Path
import tempfile
import threading
import unittest

from atlas.save_directory_notifications import SaveDirectoryNotifications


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
