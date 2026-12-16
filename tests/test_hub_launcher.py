import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run
from atlas.instance_lock import AtlasAlreadyRunning


class HubLauncherTests(unittest.TestCase):
    def test_ensure_running_reuses_instance_before_opening_any_workspace(self):
        with (patch('sys.argv', ['run.py', '--no-browser', '--ensure-running']),
              patch.object(run.SingleInstanceLock, 'acquire', side_effect=AtlasAlreadyRunning),
              patch.object(run, 'initialize_workspace_context') as initialize):
            self.assertEqual(run.main(), 0)
        initialize.assert_not_called()

    def test_launcher_encodes_installation_paths_and_requests_headless_start(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            with patch.object(run, 'PROJECT_ROOT', directory / "Pasta d'Équipe"):
                run.register_hub_launcher(directory)
            launcher = (directory / 'atlas-hub-launch.cmd').read_text(encoding='ascii')
            command = base64.b64decode(launcher.split()[-1]).decode('utf-16-le')
            self.assertIn("Pasta d''Équipe", command)
            self.assertIn("'--no-browser', '--ensure-running'", command)
            self.assertIn("-WindowStyle Hidden", command)


if __name__ == '__main__':
    unittest.main()
