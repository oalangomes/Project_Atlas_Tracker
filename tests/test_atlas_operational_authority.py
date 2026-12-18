"""Runtime startup and the hot folder across a real registry publication."""

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from atlas.db import Database
from atlas.hub_season_stats import FIELDS, import_hub_season_stats
from atlas.player_dynamics import PlayerDynamicsService
from atlas.settings import SettingsService
from scripts.atlas_cycle6_hybrid import DirectPublication, install_database
from scripts.atlas_cycle9_authority import Authority
from tests import test_fixture_identity_ingestion as fixtures
from tests import test_player_goalkeeper_context as hub_fixtures

ROOT = Path(__file__).resolve().parents[1]
CONTROLLED_RUNTIME = """
from pathlib import Path
import sys
import time
from unittest.mock import patch

from atlas.importer import SnapshotImporter
from run import main

lab = Path(sys.argv[2])
persist = SnapshotImporter._persist_player_states

def pause_after_persist(self, *args):
    result = persist(self, *args)
    if (lab / 'hold-import').is_file():
        (lab / 'import-staged').touch()
        deadline = time.monotonic() + 15
        while not (lab / 'release-import').is_file():
            if time.monotonic() >= deadline:
                raise TimeoutError('The test did not release the importer')
            time.sleep(0.02)
    return result

with patch.object(SnapshotImporter, '_persist_player_states', pause_after_persist):
    raise SystemExit(main())
"""
CONTROLLED_WRITERS = """
from pathlib import Path
import sys
import time
from unittest.mock import patch

from atlas import derived_receipts, hub_season_stats
from atlas.db import StaleGeneration
from atlas.player_dynamics import PlayerDynamicsService
from scripts.atlas_cycle9_authority import Authority

lab, action = Path(sys.argv[1]), sys.argv[2]
database = Authority(lab).database()

def pause():
    (lab / (action + '-staged')).touch()
    until = time.monotonic() + 20
    while not (lab / (action + '-release')).is_file():
        if time.monotonic() > until:
            raise TimeoutError(action)
        time.sleep(0.02)

if action == 'receipt':
    original = derived_receipts.persist_generation_receipt

    def persist(*args):
        original(*args)
        pause()

    with database.write_guard(), patch.object(derived_receipts, 'persist_generation_receipt', persist):
        PlayerDynamicsService(database).ensure_snapshot(5)
else:
    original = hub_season_stats.parse_hub_season_stats

    def parse(*args):
        result = original(*args)
        pause()
        return result

    with patch.object(hub_season_stats, 'parse_hub_season_stats', parse):
        try:
            hub_season_stats.import_hub_season_stats(database, [lab / 'MatchStats' / 'ready'])
        except StaleGeneration:
            raise SystemExit(73)
"""


class OperationalAuthorityTests(unittest.TestCase):
    def test_normal_launcher_uses_h_for_fresh_profiles_and_refuses_native_ones(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy), TemporaryDirectory(prefix="atlas-layout-policy-") as directory:
                root = Path(directory).resolve()
                local = root / "local"
                profile = local / "ProjectAtlasTracker"
                profile.mkdir(parents=True)
                native = profile / "atlas_tracker.sqlite3"
                if legacy:
                    Database(native)
                    original = native.read_bytes()
                env = {**os.environ, "LOCALAPPDATA": str(local), "USERPROFILE": str(root / "user"),
                       "ATLAS_AUTO_MATCH_ANALYSIS": "0"}
                result = subprocess.run([sys.executable, "-B", str(ROOT / "run.py"), "--scan", "--no-browser"],
                                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=25)
                authority = Authority.for_workspace(profile, "main")
                if legacy:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Layout A is offline", result.stdout + result.stderr)
                    self.assertIsNone(authority)
                    self.assertEqual(native.read_bytes(), original)
                    self.assertFalse((profile / "export_path.txt").exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(authority.current().format, "H")
                    self.assertFalse(native.exists())

    def test_normal_launcher_routes_workspace_and_worker_to_hybrid(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="atlas-workspace-h-")))
        appdata = root / "local" / "ProjectAtlasTracker"
        generations = root / "generations"
        workspace = "ws_aabbccddeeff"
        profile = appdata / "workspaces" / workspace
        profile.mkdir(parents=True)
        generations.mkdir()
        legacy = Database(profile / "atlas_tracker.sqlite3")
        initial = Database(generations / "a.sqlite3")
        hybrid = install_database(generations / "h.sqlite3")
        authority = Authority(generations)
        a = authority.initialize(initial.path, workspace_id=workspace)
        authority.switch(a, lambda _: hybrid.path)
        ready = root / "exports" / "ready"
        ready.mkdir(parents=True)
        (appdata / "workspaces.json").write_text(json.dumps({
            "schemaVersion": 3, "activeWorkspaceId": workspace, "workspaces": [
                {"id": workspace, "kind": "career", "dataDir": f"workspaces/{workspace}",
                 "snapshotRoot": str(ready.parent), "careerFingerprint": "a"}],
        }), encoding="utf-8")
        (profile / "storage-authority.json").write_text(json.dumps({
            "workspaceId": workspace, "directory": str(generations),
        }), encoding="utf-8")
        fixture = fixtures.FixtureIdentityIngestionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        packet = fixture.packet(is_completed=0)
        shutil.copytree(packet, ready / packet.name)
        log = root / "server.log"
        env = dict(os.environ, LOCALAPPDATA=str(appdata.parent), USERPROFILE=str(root / "user"),
                   ATLAS_AUTO_MATCH_ANALYSIS="0")
        checked = subprocess.run([sys.executable, "-B", str(ROOT / "run.py"), "--verify-storage"],
                                 cwd=ROOT, env=env, check=True, capture_output=True, timeout=15)
        offline = json.loads(checked.stdout)
        self.assertEqual((offline["workspaceId"], offline["format"], offline["snapshots"]), (workspace, "H", 0))
        self.assertFalse((appdata / "runtime_state.json").exists())
        self.assertFalse((appdata / "export_path.txt").exists())
        with log.open("wb") as output:
            proc = subprocess.Popen([sys.executable, "-B", str(ROOT / "run.py"), "--no-browser", "--port", "18765"],
                                    cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            ready_by = time.monotonic() + 30
            while not (appdata / "runtime_state.json").exists() and proc.poll() is None and time.monotonic() < ready_by:
                time.sleep(0.05)
            self.assertTrue((appdata / "runtime_state.json").exists(), log.read_text(errors="replace"))
            url = json.loads((appdata / "runtime_state.json").read_text(encoding="utf-8"))["url"]
            with urlopen(Request(url + "api/import/scan", data=b"{}",
                                 headers={"Content-Type": "application/json"}), timeout=15) as response:
                self.assertEqual(response.status, 200)
            legacy_reset = Request(url + "api/careers/1/reset", data=b'{"snapshotId":1,"deleteRawFiles":true}',
                                   headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as denied:
                urlopen(legacy_reset, timeout=5)
            with denied.exception as response:
                self.assertEqual(response.code, 410)
                self.assertEqual(json.load(response)["status"], "retired")
            self.assertEqual(list(generations.rglob("*reset*.sqlite3")), [])
            with urlopen(url + "api/status", timeout=5) as response:
                info = json.load(response)
            self.assertEqual(info["workspace"]["id"], workspace)
            self.assertEqual(info["storageAuthority"]["format"], "H")
            self.assertTrue(info["watcherActive"])
            self.assertEqual(Path(info["snapshotRoot"]), ready.parent)
            self.assertEqual(info["snapshotCount"], 1, log.read_text(errors="replace"))
            with closing(authority.database().connect()) as conn, legacy.connect() as original:
                self.assertEqual(conn.execute("SELECT count(*) FROM player_states").fetchone()[0], 1)
                self.assertEqual(original.execute("SELECT count(*) FROM snapshots").fetchone()[0], 0)
            with urlopen(Request(url + "api/shutdown", data=b"{}",
                                 headers={"Content-Type": "application/json"}), timeout=10) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(proc.wait(timeout=15), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)

    def test_cutover_keeps_committed_receipts_and_new_authority_retries_hub_totals(self):
        fixture = hub_fixtures.PlayerGoalkeeperContextTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.seed()
        lab = fixture.root
        capture = 'pmc_20261208_155531_5ad40054'
        with fixture.db.transaction() as conn:
            conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id,
                         competition_object_id) VALUES(53,1,'53',10,20,1)""")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,
                         home_team_name,away_team_name,date,is_completed,home_score,away_score,managed_team_involved,raw_json)
                         VALUES(5,53,'53','Club','Oxford','2026-07-01',1,4,0,1,'{}')""")
            conn.execute("INSERT INTO hub_match_results VALUES(5,53,?,4,0,NULL,NULL,'W')", (capture,))
            fixture._add_profile_export(conn, 53, 'complete_participant_export', 'hub_fixture_verified')
            conn.execute("UPDATE match_stat_exports SET pipeline_capture_id=?,team0_ea_id=10,team1_ea_id=20 WHERE id=53",
                         (capture,))
        roots = [lab / 'MatchStats' / 'ready']
        receipt = roots[0].parent / 'hub-results' / f'{capture}.season.csv'
        receipt.parent.mkdir(parents=True)
        with receipt.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, FIELDS)
            writer.writeheader()
            writer.writerow(dict.fromkeys(FIELDS, 0) | {'capture_id': capture, 'represented_team_id': 10,
                            'player_ea_id': 7, 'competition_object_id': 1, 'competition_name': 'Cup',
                            'average_rating': 7.4, 'appearances': 1, 'goals': 1})

        authority = Authority(lab)
        initial = authority.initialize(fixture.db.path)
        self.enterContext(patch('atlas.settings.global_settings_path', return_value=lab / 'test-settings.json'))
        staging = lab / 'publication'
        staging.mkdir()

        def start(action):
            proc = subprocess.Popen([sys.executable, '-B', '-c', CONTROLLED_WRITERS, str(lab), action], cwd=ROOT)

            def stop():
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)

            self.addCleanup(stop)
            signal = lab / (action + '-staged')
            until = time.monotonic() + 10
            while not signal.exists() and proc.poll() is None and time.monotonic() < until:
                time.sleep(0.02)
            self.assertTrue(signal.exists(), f'{action} did not reach its publication boundary')
            return proc

        hub = start('hub')
        generation = start('receipt')
        database = authority.database(initial)

        def publish():
            (lab / 'publication-attempted').touch()
            return authority.switch(initial, lambda _: DirectPublication(staging, database=database).publish().path)

        with ThreadPoolExecutor(max_workers=1) as executor:
            publication = executor.submit(publish)
            until = time.monotonic() + 5
            try:
                while not (lab / 'publication-attempted').is_file() and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertTrue((lab / 'publication-attempted').is_file())
                self.assertEqual(authority.current(), initial)
            finally:
                (lab / 'receipt-release').touch()
            self.assertEqual(generation.wait(timeout=15), 0)
            active = publication.result(timeout=20)
        (lab / 'hub-release').touch()
        self.assertEqual(hub.wait(timeout=15), 73)
        with closing(database.connect()) as conn:
            original = conn.execute('SELECT receipt_sha256 FROM derived_generation_receipts ORDER BY kind').fetchall()
            self.assertEqual(len(original), 2)
            self.assertEqual(conn.execute('SELECT count(*) FROM hub_season_stat_batches').fetchone()[0], 0)
        reopened = authority.database(active)
        import_hub_season_stats(reopened, roots)
        import_hub_season_stats(reopened, roots)
        with closing(reopened.connect()) as conn:
            self.assertEqual(conn.execute('SELECT receipt_sha256 FROM derived_generation_receipts ORDER BY kind').fetchall(),
                             original)
            self.assertEqual(conn.execute('SELECT capture_id FROM hub_season_stat_batches').fetchone()[0], capture)
            self.assertEqual(conn.execute('SELECT count(*) FROM hub_season_stat_batches').fetchone()[0], 1)

    def test_running_atlas_refuses_a_pending_package_after_switch_and_restart_imports_it(self):
        artifacts = ROOT / 'artifacts'
        artifacts.mkdir(exist_ok=True)
        lab = Path(self.enterContext(TemporaryDirectory(prefix='atlas-authority-runtime-', dir=artifacts)))
        active = lab / 'current.sqlite3'
        Database(active)
        authority = Authority(lab)
        initial = authority.initialize(active)
        appdata = lab / 'local' / 'ProjectAtlasTracker'
        appdata.mkdir(parents=True)
        self.enterContext(patch('atlas.settings.global_settings_path', return_value=appdata / 'global_settings.json'))
        (appdata / 'workspaces.json').write_text(json.dumps({
            'schemaVersion': 3, 'activeWorkspaceId': 'main', 'workspaces': [
                {'id': 'main', 'kind': 'main', 'dataDir': '.', 'careerFingerprint': 'a'}],
        }), encoding='utf-8')
        fixture = fixtures.FixtureIdentityIngestionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        log = lab / 'runtime-test.log'

        def request(url, path, *, post=False):
            req = Request(url + path, data=b'{}' if post else None,
                          headers={'Content-Type': 'application/json'})
            try:
                with urlopen(req, timeout=10) as result:
                    return result.status, json.load(result)
            except HTTPError as error:
                with error:
                    return error.code, json.load(error)

        def stop(process):
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)

        def start(*, controlled=False):
            entrypoint = ['-c', CONTROLLED_RUNTIME] if controlled else [str(ROOT / 'run.py')]
            with log.open('ab') as output:
                proc = subprocess.Popen(
                    [sys.executable, '-B', *entrypoint, '--authority-lab', str(lab),
                     '--no-browser', '--port', '18765'], cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            self.addCleanup(stop, proc)
            until = time.monotonic() + 30
            while time.monotonic() < until and proc.poll() is None:
                try:
                    state = json.loads((appdata / 'runtime_state.json').read_text(encoding='utf-8'))
                    if state['pid'] == proc.pid and request(state['url'], 'api/status')[0] == 200:
                        return proc, state['url']
                except (OSError, ValueError):
                    pass
                time.sleep(0.05)
            self.fail(log.read_text(encoding='utf-8', errors='replace'))

        old, old_url = start(controlled=True)
        first = fixture.packet(is_completed=0)
        shutil.copytree(first, lab / 'watch' / 'ready' / first.name)
        status, _ = request(old_url, 'api/import/scan', post=True)
        self.assertEqual(status, 200)
        self.assertEqual(request(old_url, 'api/status')[1]['snapshotCount'], 1)
        database = authority.database(initial)
        service = PlayerDynamicsService(database)
        service.world.settings = SettingsService(database)
        service.ensure_snapshot(1)
        staging = lab / 'publication'
        staging.mkdir()

        def prepare(current):
            (lab / 'candidate-started').touch()
            return DirectPublication(staging, database=database).publish().path

        second = fixture.packet(is_completed=0)
        (lab / 'hold-import').touch()
        shutil.copytree(second, lab / 'watch' / 'ready' / second.name)
        with ThreadPoolExecutor(max_workers=2) as workers:
            scan = workers.submit(request, old_url, 'api/import/scan', post=True)
            until = time.monotonic() + 10
            try:
                while not (lab / 'import-staged').exists() and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertTrue((lab / 'import-staged').exists())
                attempted = lab / 'switch-attempted'

                def publish():
                    attempted.touch()
                    return authority.switch(initial, prepare)

                switch = workers.submit(publish)
                until = time.monotonic() + 5
                while not attempted.exists() and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertTrue(attempted.exists())
                self.assertFalse((lab / 'candidate-started').exists())
                self.assertEqual(authority.current(), initial)
            finally:
                (lab / 'release-import').touch()
            published = switch.result(timeout=20)
            self.assertIn(scan.result(timeout=10)[0], (200, 409))
        self.assertEqual(published.epoch, 2)
        third = fixture.packet(is_completed=0)
        pending = lab / 'watch' / 'ready' / third.name
        shutil.copytree(third, pending)
        code, response = request(old_url, 'api/import/scan', post=True)
        self.assertEqual((code, response['status']), (409, 'stale_generation'))
        self.assertTrue((pending / 'READY').is_file())
        previous = request(old_url, 'api/status')[1]
        self.assertEqual(previous['snapshotCount'], 2)
        self.assertTrue(previous['storageAuthority']['restartRequired'])
        self.assertEqual(request(old_url, 'api/shutdown', post=True)[0], 200)
        self.assertEqual(old.wait(timeout=12), 0)

        new, new_url = start()
        self.assertEqual(request(new_url, 'api/import/scan', post=True)[0], 200)
        latest = request(new_url, 'api/status')[1]
        self.assertEqual(latest['snapshotCount'], 3)
        self.assertEqual(latest['storageAuthority']['format'], 'H')
        self.assertFalse(pending.exists())
        with closing(authority.database().connect()) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM snapshots').fetchone()[0], 3)
            self.assertEqual(conn.execute('SELECT count(*) FROM player_states').fetchone()[0], 3)
        self.assertEqual(request(new_url, 'api/shutdown', post=True)[0], 200)
        self.assertEqual(new.wait(timeout=12), 0)
