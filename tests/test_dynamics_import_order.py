"""Historical imports must not reuse dynamics computed against another prefix."""
import json
import unittest
from unittest.mock import patch

from atlas.importer import SnapshotImporter
from atlas.derived_receipts import HistoricalRecoveryPending
from atlas.derived_recovery import plan_derived_recovery
from atlas.derived_recovery_execution import recover_derived_states
from atlas.manifest import ValidatedSnapshot
from atlas.player_dynamics import PlayerDynamicsService
from atlas.repair_database import RepairDatabase
from tests import test_operational_recovery as fixtures


class DynamicsImportOrderTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        self.service = PlayerDynamicsService(self.db)
        self.service.ensure_snapshot(fixture.a2.database_snapshot_id)
        self.service.ensure_snapshot(fixture.b1.database_snapshot_id)
        self.next_season = fixture.load(self.package(4, date='2026-08-01', season=2))
        self.service.ensure_snapshot(self.next_season.database_snapshot_id)

    def package(self, day, *, date='2026-01-01', season=1, injury=0, youth=False):
        item = self.fixture.package('a', day)
        sort = int(date.replace('-', ''))
        item.manifest['career'].update(careerDate=date, careerDateSort=sort)
        item.manifest['ordering'].update(careerDateSort=sort, seasonIndex=season,
                                         managedCompletedFixtureCount=1)
        (item.path / 'manifest.json').write_text(json.dumps(item.manifest), encoding='utf-8')
        (item.path / 'rosters.csv').write_text(
            f'player_id,team_id,primary_position,injury\n7,10,CM,{injury}\n', encoding='utf-8')
        if youth:
            (item.path / 'youth_players.csv').write_text(
                'player_id,display_name,overall,potential,primary_position\n7,Player a,63,80,CM\n', encoding='utf-8')
        return item

    def states(self):
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM player_dynamic_states ORDER BY snapshot_id,player_ea_id')]

    def world(self):
        with self.db.connect() as conn:
            return {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table} ORDER BY rowid')]
                    for table in ('atlas_world_simulation_runs', 'atlas_league_simulations', 'atlas_simulated_player_stats')}

    def imported_states(self, cuts):
        with self.db.connect() as conn:
            return {table: [tuple(row) for row in conn.execute(
                f'SELECT * FROM {table} WHERE snapshot_id IN (SELECT value FROM json_each(?)) ORDER BY rowid',
                (json.dumps(cuts),))] for table in ('player_states', 'roster_states', 'team_states',
                                                  'season_stat_states', 'contract_states', 'youth_player_states', 'player_growth_states')}

    def recover(self, cut):
        career = self.fixture.a1.career_id
        repair = RepairDatabase(self.db.path)
        with repair.connect() as conn:
            plan = plan_derived_recovery(conn, career, cut, settings={})
        result = recover_derived_states(repair, career, cut, settings={}, apply=True,
                                        archive_path=self.fixture.root / f'undo-{cut}.sqlite3',
                                        expected_plan_sha256=plan['planSha256'])
        self.assertEqual(result['receiptStatus'], 'verified')

    def test_historical_injury_changes_predecessor_and_preserves_earlier_cut_other_career_and_packages(self):
        before, world = self.states(), self.world()
        cuts = sorted({row['snapshot_id'] for row in before})
        raw = self.imported_states(cuts)
        package = self.package(3, injury=1)
        packages = self.fixture.packages()
        imported = self.fixture.load(package)
        preserved = {self.fixture.a1.database_snapshot_id, self.fixture.b1.database_snapshot_id}
        self.assertEqual(self.states(), before)
        self.assertEqual(self.world(), world)
        self.assertEqual(self.imported_states(cuts), raw)
        self.assertEqual(self.fixture.packages(), packages)
        with self.assertRaises(HistoricalRecoveryPending):
            self.service.analyze(self.fixture.a2.database_snapshot_id, 7)
        self.recover(self.fixture.a2.database_snapshot_id)
        self.assertEqual([row for row in self.states() if row['snapshot_id'] in preserved],
                         [row for row in before if row['snapshot_id'] in preserved])
        actual = self.service.analyze(self.fixture.a2.database_snapshot_id, 7)
        self.assertEqual(actual['breakdown']['availability']['state'], 'recovery')
        self.assertEqual(actual['breakdown']['availability']['recoveryDaysRemaining'], 21)
        with self.db.connect() as conn:
            order = [tuple(row) for row in conn.execute('SELECT id,import_sequence,same_day_sequence FROM snapshots WHERE career_id=? ORDER BY import_sequence',
                                                       (self.fixture.a1.career_id,))]
            player = conn.execute("SELECT first_seen_snapshot_id,last_seen_snapshot_id FROM entities WHERE career_id=? AND entity_type='player' AND ea_id='7'",
                                  (self.fixture.a1.career_id,)).fetchone()
        self.assertEqual([row[0] for row in order], [self.fixture.a1.database_snapshot_id, imported.database_snapshot_id,
                                                   self.fixture.a2.database_snapshot_id, self.next_season.database_snapshot_id])
        self.assertEqual([row[1] for row in order], [1, 2, 3, 4])
        self.assertEqual([row[2] for row in order], [1, 2, 1, 1])
        self.assertEqual(tuple(player), (self.fixture.a1.database_snapshot_id, self.next_season.database_snapshot_id))
        self.recover(self.next_season.database_snapshot_id)
        def model_values():
            return [{key: value for key, value in row.items() if key not in {'id', 'created_at', 'updated_at'}}
                    for row in self.states()]
        expected = model_values()
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE career_id=?', (self.fixture.a1.career_id,))
        self.service.ensure_snapshot(self.fixture.a2.database_snapshot_id)
        self.service.ensure_snapshot(self.next_season.database_snapshot_id)
        self.assertEqual(model_values(), expected)

    def test_new_historical_academy_observation_is_seen_in_later_season_identity(self):
        cut = self.next_season.database_snapshot_id
        self.assertNotIn('identity', self.service.analyze(cut, 7)['breakdown'])
        self.fixture.load(self.package(3, youth=True))
        with self.assertRaises(HistoricalRecoveryPending):
            self.service.analyze(cut, 7)
        self.recover(cut)
        identity = self.service.analyze(cut, 7)['breakdown']['identity']
        self.assertEqual(identity['key'], f'{self.fixture.a1.career_id}:7:{self.fixture.a1.database_snapshot_id}')
        self.assertEqual(identity['firstSnapshotId'], self.fixture.a1.database_snapshot_id)

    def test_chronological_append_keeps_all_preexisting_dynamics(self):
        before, world = self.states(), self.world()
        self.fixture.load(self.package(5, date='2026-08-02', season=2))
        self.assertEqual(self.states(), before)
        self.assertEqual(self.world(), world)

    def test_duplicate_and_repeated_resequence_leave_ready_states_intact(self):
        before = self.states()
        folder = self.fixture.root / 'packages/a-2'
        package = ValidatedSnapshot(folder, json.loads((folder / 'manifest.json').read_text(encoding='utf-8')), 'content-a-2')
        duplicate = self.fixture.importer.import_validated(package, root=None, move_after=False)
        self.assertEqual(duplicate.status, 'duplicate')
        with self.db.transaction() as conn:
            SnapshotImporter._resequence(conn, self.fixture.a1.career_id)
        self.assertEqual(self.states(), before)

    def test_failure_after_resequence_rolls_back_import_and_invalidation(self):
        package = self.package(3, injury=1)
        before, packages = self.fixture.facts(), self.fixture.packages()
        with patch.object(SnapshotImporter, '_rebuild_entity_lifetimes', side_effect=RuntimeError('lifetime failure')):
            with self.assertRaisesRegex(RuntimeError, 'lifetime failure'):
                self.fixture.importer.import_validated(package, root=None, move_after=False)
        self.assertEqual(self.fixture.facts(), before)
        self.assertEqual(self.fixture.packages(), packages)


if __name__ == '__main__':
    unittest.main()
