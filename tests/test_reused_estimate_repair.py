import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from atlas.finance_core import FinanceCoreService
from atlas.financial import FinancialService, PROFILE_FILE
from atlas.player_dynamics import IDENTITY_VERSION, MODEL_ID, PlayerDynamicsService
from atlas.player_finance import PlayerFinanceService
from atlas.world_simulation import MODEL_ID as WORLD_MODEL
from scripts.recalculate_reused_estimates import RepairDatabase, repair
from tests import test_player_identity as fixtures


class ReusedEstimateRepairTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.PlayerIdentityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.seed()
        self.db = fixture.db
        self.output = Path(fixture.tmp.name) / 'audit'
        with self.db.transaction() as c:
            fixture.observation(c, 2, 'Gabriel Simpson', 57, 59, 155436, 198)
            c.execute("INSERT INTO entities VALUES(2,1,'player','777',1,4)")
            for sid in range(1, 5):
                c.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,overall,potential,raw_json)
                             VALUES(?,2,777,'Unrelated',70,80,'{}')""", (sid,))
                c.execute("INSERT INTO atlas_world_simulation_runs(snapshot_id,model_version,created_at,updated_at) VALUES(?,?,'now','now')",
                          (sid, WORLD_MODEL))
            c.execute("""INSERT INTO player_dynamic_states(career_id,snapshot_id,player_ea_id,base_overall,potential,
                         dynamic_overall,dynamic_delta,form_score,morale_score,fitness_score,performance_source,confidence,
                         breakdown_json,model_version,created_at,updated_at)
                         SELECT 1,snapshot_id,ea_player_id,overall,potential,overall+6,6,90,90,25,'simulated',0.5,?,?,'now','now'
                         FROM player_states""", (json.dumps({'availability': {'state': 'injured', 'recoveryDaysRemaining': 60}}), MODEL_ID))

    def states(self):
        with self.db.connect() as c:
            return [dict(r) for r in c.execute('SELECT * FROM player_dynamic_states ORDER BY snapshot_id,player_ea_id')]

    def finance(self, sid):
        dynamics = PlayerDynamicsService(self.db)
        financial = FinancialService(self.db, Path(__file__).resolve().parents[1] / 'reference/financial' / PROFILE_FILE)
        finance = PlayerFinanceService(self.db, financial, FinanceCoreService(self.db), dynamics)
        with self.db.connect() as c:
            snapshot = c.execute('SELECT * FROM snapshots WHERE id=?', (sid,)).fetchone()
            return finance.comparison_many(c, snapshot, [460011])[460011]

    def test_new_person_does_not_inherit_delta_or_injury_and_unrelated_rows_are_unchanged(self):
        before = self.states()
        PlayerDynamicsService(self.db).ensure_snapshot(4)
        after = self.states()
        old = {(r['snapshot_id'], r['player_ea_id']): r for r in before}
        new = {(r['snapshot_id'], r['player_ea_id']): r for r in after}
        for key in old:
            if key not in {(3, 460011), (4, 460011)}:
                self.assertEqual(new[key], old[key])
        first = json.loads(new[3, 460011]['breakdown_json'])
        following = json.loads(new[4, 460011]['breakdown_json'])
        self.assertIsNone(first['previousDelta'])
        self.assertNotEqual(first['availability']['state'], 'recovery')
        self.assertEqual(first['identityVersion'], IDENTITY_VERSION)
        self.assertEqual(following['previousDelta'], new[3, 460011]['dynamic_delta'])
        self.assertEqual(first['identity']['key'], following['identity']['key'])

    def test_preview_apply_backup_valuation_and_idempotency(self):
        # Cached estimates can exist without a world run. A scoped repair must
        # not rebuild historical leagues to fill that unrelated cache.
        with self.db.transaction() as c:
            c.execute('DELETE FROM atlas_world_simulation_runs')
        before = self.states()
        market_before = self.finance(3)
        preview = repair(RepairDatabase(self.db.path), 1, self.output)
        self.assertEqual(preview['rows'], 2)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.states(), before)
        result = repair(RepairDatabase(self.db.path), 1, self.output, apply=True)
        self.assertTrue(result['applied'])
        self.assertEqual(result['rows'], 2)
        backup = json.loads(Path(result['backup']).read_text(encoding='utf-8'))
        self.assertEqual(sum(len(p['rows']) for p in backup['plan']), 2)
        self.assertNotEqual(self.finance(3)['marketValue'], market_before['marketValue'])
        self.assertEqual(repair(RepairDatabase(self.db.path), 1, self.output)['rows'], 0)
        with self.db.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM atlas_world_simulation_runs').fetchone()[0], 0)

    def test_unplanned_write_aborts_and_rolls_back(self):
        before = self.states()
        def unrelated_write(service, sid, **kwargs):
            with service.database.transaction() as c:
                c.execute('UPDATE player_dynamic_states SET dynamic_delta=99 WHERE player_ea_id=777')
        with patch.object(PlayerDynamicsService, 'ensure_snapshot', unrelated_write):
            with self.assertRaisesRegex(sqlite3.IntegrityError, 'unplanned player'):
                repair(RepairDatabase(self.db.path), 1, self.output, apply=True)
        self.assertEqual(self.states(), before)


if __name__ == '__main__':
    unittest.main()
