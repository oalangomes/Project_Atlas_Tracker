"""A linked MatchStats revision must not leave dynamics or its successors stale."""
import unittest
from pathlib import Path

from atlas.derived_state import invalidate_player_dynamics
from atlas.finance_core import FinanceCoreService
from atlas.financial import FinancialService, PROFILE_FILE
from atlas.match_stats_importer import MatchStatsImporter
from atlas.player_finance import PlayerFinanceService
from tests import test_dynamics_temporal_evidence as fixtures


class DynamicsInvalidationTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DynamicsTemporalEvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db, self.service = fixture, fixture.db, fixture.dynamics
        fixture.detail(1, 1, 20, 6)
        self.activate(1, 1)
        with self.db.transaction() as conn:
            for sid, sequence, season, day in ((3, 3, 0, '2026-04-01'), (4, 4, 1, '2026-08-01')):
                cut = dict(conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone())
                cut.update(id=sid, import_sequence=sequence, season_index=season, career_date=day,
                           career_date_sort=int(day.replace('-', '')), external_snapshot_id=str(sid), content_hash=str(sid))
                self.insert(conn, 'snapshots', cut)
                for table in ('player_states', 'roster_states', 'team_states', 'contract_states', 'atlas_world_simulation_runs'):
                    for row in conn.execute(f'SELECT * FROM {table} WHERE snapshot_id=2').fetchall():
                        self.insert(conn, table, dict(row) | {'snapshot_id': sid})
        self.service.ensure_snapshot(3)
        self.service.ensure_snapshot(4)
        # Another career with the same EA IDs and season number must be isolated.
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                         "VALUES(2,'other','other','Other','now','now')")
            cut = dict(conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone())
            self.insert(conn, 'snapshots', cut | {'id': 5, 'career_id': 2, 'external_snapshot_id': 'other', 'content_hash': 'other'})
            for row in conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id=2').fetchall():
                values = dict(row)
                values.pop('id')
                self.insert(conn, 'player_dynamic_states', values | {'career_id': 2, 'snapshot_id': 5})

    @staticmethod
    def insert(conn, table, values):
        columns = ','.join(values)
        conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({','.join('?' for _ in values)})", tuple(values.values()))

    def activate(self, export, snapshot, *, method='manual_verified'):
        with self.db.transaction() as conn:
            MatchStatsImporter._activate_fixture_export(
                conn, export, career_id=1, fixture_id=20, snapshot_id=snapshot,
                confidence=1, mapping={0: 100, 1: 200}, method=method)

    def states(self):
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM player_dynamic_states ORDER BY snapshot_id,player_ea_id')]

    def evidence(self, snapshot):
        return self.service.analyze(snapshot, 11)['breakdown']['seasonPerformance']['detailedMatchEvidence']

    def facts(self):
        with self.db.connect() as conn:
            return {table: [dict(row) for row in conn.execute(f'SELECT * FROM {table} ORDER BY rowid')]
                    for table in ('player_states', 'roster_states', 'contract_states', 'season_stat_states',
                                  'match_player_detailed_stats', 'atlas_world_simulation_runs',
                                  'atlas_simulated_player_stats', 'atlas_league_simulations')}

    def test_revision_refreshes_current_and_successors_preserving_earlier_other_season_and_career(self):
        before = self.states()
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        facts = self.facts()
        self.activate(2, 2)
        self.assertEqual(self.states(), [row for row in before if row['snapshot_id'] in {1, 4, 5}])
        self.assertEqual(self.facts(), facts)
        self.assertEqual(self.evidence(3)['averageRating'], 9)
        self.assertEqual(self.evidence(2)['averageRating'], 9)
        self.assertEqual(self.evidence(1)['averageRating'], 6)
        # Regeneration and predecessor smoothing match a clean calculation.
        with self.db.connect() as conn:
            current = [dict(row) for row in conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id IN (2,3) ORDER BY snapshot_id,player_ea_id')]
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id IN (2,3)')
        self.service.ensure_snapshot(3)
        with self.db.connect() as conn:
            fresh = [dict(row) for row in conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id IN (2,3) ORDER BY snapshot_id,player_ea_id')]
        self.assertEqual([{k: v for k, v in r.items() if k != 'id'} for r in current],
                         [{k: v for k, v in r.items() if k != 'id'} for r in fresh])

    def test_link_and_provenance_only_update_are_idempotent(self):
        before, facts = self.states(), self.facts()
        self.activate(1, 1)
        self.activate(1, 1, method='pipeline_capture_verified')
        self.assertEqual(self.states(), before)
        self.assertEqual(self.facts(), facts)

    def test_readonly_finance_does_not_reuse_invalidated_dynamics(self):
        profile = Path(__file__).resolve().parents[1] / 'reference/financial' / PROFILE_FILE
        finance = PlayerFinanceService(self.db, FinancialService(self.db, profile),
                                       FinanceCoreService(self.db), self.service)
        with self.db.connect() as conn:
            cut = conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone()
            self.assertIn(11, finance.comparison_many(conn, cut, [11]))
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        self.activate(2, 2)
        with self.db.connect() as conn:
            self.assertEqual(finance.comparison_many(conn, cut, [11]), {})
        self.assertEqual(self.evidence(2)['averageRating'], 9)
        with self.db.connect() as conn:
            self.assertGreater(finance.comparison_many(conn, cut, [11])[11]['marketValue'], 0)

    def test_public_manual_link_uses_its_selected_cut_and_invalidates_dependents(self):
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,home_score,away_score,raw_json) "
                         "VALUES(3,20,'20','2026-02-01',1,1,0,'{}')")
            conn.executemany('INSERT INTO match_team_detailed_stats(export_id,team_index,stats_json) VALUES(2,?,?)',
                             [(0, '{"goals_derived":1}'), (1, '{"goals_derived":0}')])
        before = self.states()
        result = MatchStatsImporter(self.db).link_export(1, {'exportId': 2, 'fixtureId': 20, 'team0EaId': 100, 'team1EaId': 200})
        self.assertTrue(result['ok'])
        self.assertEqual(self.states(), [row for row in before if row['snapshot_id'] != 3])
        self.assertEqual(self.evidence(3)['averageRating'], 9)
        self.assertEqual(self.evidence(2)['averageRating'], 6)

    def test_linkage_and_invalidation_roll_back_together(self):
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        before = self.states()
        with self.assertRaisesRegex(RuntimeError, 'rollback'):
            with self.db.transaction() as conn:
                MatchStatsImporter._activate_fixture_export(
                    conn, 2, career_id=1, fixture_id=20, snapshot_id=2,
                    confidence=1, mapping={0: 100, 1: 200}, method='manual_verified')
                raise RuntimeError('rollback')
        self.assertEqual(self.states(), before)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT linkage_status FROM match_stat_exports WHERE id=2').fetchone()[0], 'pending')
            self.assertIsNone(conn.execute('SELECT superseded_by_export_id FROM match_stat_exports WHERE id=1').fetchone()[0])

    def test_earlier_revision_invalidates_its_earlier_cut_too(self):
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        self.activate(2, 2)
        self.service.ensure_snapshot(3)
        self.fixture.detail(3, 1, 20, 8, linkage='pending')
        self.activate(3, 1)
        self.assertEqual({row['snapshot_id'] for row in self.states()}, {4, 5})
        self.assertEqual(self.evidence(1)['averageRating'], 8)

    def test_canonical_predecessor_is_invalidated_even_if_evidence_season_index_differs(self):
        with self.db.transaction() as conn:
            conn.execute('UPDATE snapshots SET season_index=2 WHERE id=3')
            deleted = invalidate_player_dynamics(conn, [2])
        self.assertEqual(deleted, 6)
        self.assertEqual({row['snapshot_id'] for row in self.states()}, {1, 4, 5})

    def test_hub_promotion_moves_cut_and_invalidates_old_evidence(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE match_stat_exports SET linkage_method='hub_fixture_verified' WHERE id=1")
            conn.execute("INSERT INTO hub_match_results(snapshot_id,fixture_id,capture_id,home_score,away_score,managed_team_result) "
                         "VALUES(1,20,'capture',1,0,'win')")
            conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,home_score,away_score,raw_json) "
                         "VALUES(2,20,'20','2026-02-01',1,1,0,'{}')")
        before = self.states()
        MatchStatsImporter(self.db)._promote_hub_links()
        self.assertEqual(self.states(), [row for row in before if row['snapshot_id'] in {4, 5}])
        with self.db.connect() as conn:
            self.assertEqual(tuple(conn.execute('SELECT snapshot_id,linkage_method FROM match_stat_exports WHERE id=1').fetchone()),
                             (2, 'pipeline_capture_verified'))
        self.assertNotIn('detailedMatchEvidence', self.service.analyze(1, 11)['breakdown']['seasonPerformance'])
        self.assertEqual(self.evidence(2)['averageRating'], 6)
        regenerated = self.states()
        MatchStatsImporter(self.db)._promote_hub_links()
        self.assertEqual(self.states(), regenerated)


if __name__ == '__main__':
    unittest.main()
