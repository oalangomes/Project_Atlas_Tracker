"""A writer arriving after the probe must not mix generation input prefixes."""
from contextlib import contextmanager
import json
import unittest
from unittest.mock import patch

from atlas import player_dynamics as dynamics
from atlas.derived_receipts import HistoricalRecoveryPending
from atlas.derived_state import invalidate_player_dynamics, previous_dynamic_snapshot
from tests import test_dynamics_import_order as import_fixtures
from tests import test_reused_estimate_repair as repair_fixtures
from tests import test_visibility_derivatives as visibility_fixtures


@contextmanager
def before_first_transaction(database, action):
    """Commit a real competing operation immediately before BEGIN IMMEDIATE."""
    original = database.transaction
    fired = []

    @contextmanager
    def transaction():
        if not fired:
            fired.append(True)
            # The competing importer uses the real database, not this injector.
            with patch.object(database, 'transaction', original):
                action()
        with original() as conn:
            yield conn

    with patch.object(database, 'transaction', transaction):
        yield fired


class DynamicsGenerationRaceTests(unittest.TestCase):
    def setUp(self):
        fixture = import_fixtures.DynamicsImportOrderTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db, self.service = fixture, fixture.db, fixture.service
        self.cut = fixture.fixture.a2.database_snapshot_id
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=?', (self.cut,))

    def test_late_historical_import_reselects_the_predecessor_before_smoothing(self):
        package = self.fixture.package(3, injury=1)
        packages = self.fixture.fixture.packages()
        imported = []
        with before_first_transaction(self.db, lambda: imported.append(self.fixture.fixture.load(package))):
            with self.assertRaises(HistoricalRecoveryPending):
                self.service.ensure_snapshot(self.cut)
        self.fixture.recover(self.cut)
        with self.db.connect() as conn:
            row = conn.execute('SELECT breakdown_json FROM player_dynamic_states WHERE snapshot_id=? AND player_ea_id=7', (self.cut,)).fetchone()
            current = conn.execute('SELECT * FROM snapshots WHERE id=?', (self.cut,)).fetchone()
            predecessor = previous_dynamic_snapshot(conn, current)['id']
        breakdown = json.loads(row[0])
        self.assertEqual(predecessor, imported[0].database_snapshot_id)
        self.assertEqual(breakdown['availability']['state'], 'recovery')
        self.assertEqual(breakdown['availability']['recoveryDaysRemaining'], 21)
        self.assertEqual(self.fixture.fixture.packages(), packages)

    def test_late_identity_import_in_another_season_refreshes_identity_and_the_same_predecessor(self):
        package = self.fixture.package(3, date='2025-05-01', youth=True)
        imported = []
        old_parent = self.fixture.fixture.a1.database_snapshot_id
        with before_first_transaction(self.db, lambda: imported.append(self.fixture.fixture.load(package))):
            with self.assertRaises(HistoricalRecoveryPending):
                self.service.ensure_snapshot(self.cut)
        self.fixture.recover(self.cut)
        with self.db.connect() as conn:
            current = conn.execute('SELECT * FROM snapshots WHERE id=?', (self.cut,)).fetchone()
            self.assertEqual(previous_dynamic_snapshot(conn, current)['id'], old_parent)
            rows = {row['snapshot_id']: json.loads(row['breakdown_json']) for row in conn.execute(
                'SELECT snapshot_id,breakdown_json FROM player_dynamic_states WHERE player_ea_id=7 AND snapshot_id IN (?,?)',
                (self.cut, old_parent))}
        self.assertEqual(set(rows), {self.cut, old_parent})
        for row in rows.values():
            self.assertEqual(row['identity']['firstSnapshotId'], imported[0].database_snapshot_id)
            self.assertEqual(row['identity']['firstCareerDate'], '2025-05-01')

    def test_repeated_input_changes_abort_without_publishing_partial_states(self):
        with self.db.connect() as conn:
            before = list(conn.iterdump())
        validations = []

        def unstable(conn, cut):
            if conn.in_transaction:
                validations.append(cut['id'])
                return None
            return previous_dynamic_snapshot(conn, cut)

        with patch('atlas.player_dynamics.previous_dynamic_snapshot', side_effect=unstable):
            with self.assertRaisesRegex(RuntimeError, 'changed.*generation'):
                self.service.ensure_snapshot(self.cut)
        self.assertEqual(validations, [self.cut] * 3)
        with self.db.connect() as conn:
            self.assertEqual(list(conn.iterdump()), before)


class DynamicsContextRaceTests(unittest.TestCase):
    def test_visibility_change_between_world_ready_and_dynamic_transaction_restarts_with_matching_world(self):
        fixture = visibility_fixtures.VisibilityDerivativeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        service = fixture.b
        with service.database.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
        with before_first_transaction(service.database, lambda: fixture.a.world.settings.save({'hideWomensFootball': False})):
            service.ensure_snapshot(2)
        with service.database.connect() as conn:
            version = conn.execute('SELECT model_version FROM atlas_world_simulation_runs WHERE snapshot_id=2').fetchone()[0]
            leagues = {row[0] for row in conn.execute('SELECT DISTINCT league_ea_id FROM atlas_league_simulations WHERE snapshot_id=2')}
            states = conn.execute('SELECT COUNT(*) FROM player_dynamic_states WHERE snapshot_id=2').fetchone()[0]
        self.assertEqual(version, service.world.cache_context()[0])
        self.assertEqual(leagues, {13, 53})
        self.assertEqual(states, 8)

    def test_invalidation_during_implicit_identity_repair_regenerates_all_missing_players(self):
        fixture = repair_fixtures.ReusedEstimateRepairTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        service = dynamics.PlayerDynamicsService(fixture.db)
        service.ensure_snapshot(3)

        def invalidate():
            with fixture.db.transaction() as conn:
                invalidate_player_dynamics(conn, [3])

        with before_first_transaction(fixture.db, invalidate):
            service.ensure_snapshot(4)
        with fixture.db.connect() as conn:
            rows = {(row['snapshot_id'], row['player_ea_id']) for row in conn.execute(
                'SELECT snapshot_id,player_ea_id FROM player_dynamic_states WHERE snapshot_id IN (3,4)')}
        self.assertEqual(rows, {(sid, pid) for sid in (3, 4) for pid in (777, 460011)})
