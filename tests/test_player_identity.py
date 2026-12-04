"""Recycled EA IDs must not transfer another person's development history."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from atlas.commission import _briefing_facts
from atlas.db import Database
from atlas.manual_data import ManualDataService
from atlas.player_identity import player_identities
from atlas.server_queries import QueryApiMixin


class PlayerIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "identity.sqlite3")
        with self.db.transaction() as c:
            c.execute("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                         VALUES(1,'career','fingerprint','Career','now','now')""")
            for sid, day in [(1, '2025-10-30'), (2, '2026-05-01'), (3, '2026-06-28'), (4, '2026-06-28')]:
                c.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                             import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,
                             exported_at_utc,content_hash,import_status,source_path,imported_at)
                             VALUES(?,1,?,'1',0,?,?,0,10,'Home','now',?,'valid','test','now')""",
                          (sid, str(sid), sid, day, str(sid)))
            c.execute("""INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                         VALUES(1,1,'player','460011',1,4)""")

    def seed(self, observations=None):
        observations = observations or [
            (1, 'Gabriel Simpson', 56, 59, 155436, 198),
            (3, 'Raúl Vargas', 60, 85, 155770, 83),
            (4, 'Raúl Vargas', 61, 85, 155770, 83)]
        with self.db.transaction() as c:
            for observation in observations:
                self.observation(c, *observation)

    @staticmethod
    def observation(c, sid, name, overall, potential, birth=None, nationality=None):
        raw = json.dumps({'birthdate_raw': birth, 'nationality_id': nationality})
        c.execute("""INSERT INTO youth_player_states VALUES(?,460011,?,?,?,'CM','{}')""",
                  (sid, name, overall, potential))
        c.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                     overall,potential,primary_position,nationality_id,raw_json)
                     VALUES(?,1,460011,?,?,?,'CM',?,?)""", (sid, name, overall, potential, nationality, raw))

    def identity(self, sid):
        with self.db.connect() as c:
            cut = c.execute('SELECT * FROM snapshots WHERE id=?', (sid,)).fetchone()
            return player_identities(c, cut, [460011])[460011]

    def test_reuse_preserves_old_cut_and_excludes_future_same_day_import(self):
        self.seed()
        old, current, later = self.identity(1), self.identity(3), self.identity(4)
        self.assertEqual(old.snapshot_ids, {1})
        self.assertFalse(old.reused)
        self.assertEqual(current.snapshot_ids, {3})
        self.assertTrue(current.reused)
        self.assertEqual(later.snapshot_ids, {3, 4})
        self.assertEqual(current.key, later.key)
        self.assertNotEqual(old.key, current.key)

    def test_absence_and_accent_formatting_do_not_create_new_person(self):
        self.seed([(1, 'Gabriel Simpson', 56, 59, 155436, 198),
                   (4, '  GABRÍEL   SIMPSON ', 60, 85, 155436, 198)])
        self.assertEqual(self.identity(4).snapshot_ids, {1, 4})

    def test_homonym_with_changed_birthdate_is_separate(self):
        self.seed([(1, 'Gabriel Simpson', 56, 59, 155436, 198),
                   (3, 'Gabriel Simpson', 60, 85, 155770, 198),
                   (4, 'Gabriel Simpson', 61, 85, 155770, 198)])
        self.assertEqual(self.identity(4).snapshot_ids, {3, 4})

    def test_missing_fields_do_not_bridge_conflicting_birthdates(self):
        self.seed([(1, 'Gabriel Simpson', 56, 59, 155436, 198),
                   (2, 'Gabriel Simpson', 57, 59, None, None),
                   (3, 'Gabriel Simpson', 60, 85, 155770, None)])
        self.assertEqual(self.identity(3).snapshot_ids, {3})

    def test_youth_report_and_checkpoints_exclude_previous_occupant(self):
        self.seed()
        api = object.__new__(QueryApiMixin)
        api.state = SimpleNamespace(database=self.db, manual=ManualDataService(self.db), financial=SimpleNamespace(
            calculate_player=lambda *a, **kw: {'market_value': {'value': 1}, 'weekly_wage': {'value': 1}}))
        api._enrich_players = lambda players: players
        old = api._youth(1)['players'][0]
        new = api._youth(3)['players'][0]
        self.assertEqual(old['academyCheckpoints'][0]['potential'], 59)
        self.assertEqual([p['potential'] for p in new['academyCheckpoints']], [85])
        self.assertNotEqual(old['identity']['key'], new['identity']['key'])
        with self.db.connect() as c:
            context, _, _ = _briefing_facts(c, 1, 3, 'youth_development', None, 460011)
        facts = {f['id']: f['value'] for f in context['facts']}
        self.assertEqual([p['overall'] for p in facts['youth_trajectory']], [60])

    def test_plan_is_hidden_and_cannot_be_overwritten_by_new_occupant(self):
        self.seed()
        manual = ManualDataService(self.db)
        payload = {'playerEaId': 460011, 'basisSnapshotId': 1,
                   'displayName': 'Gabriel Simpson', 'objectives': 'Train passing.'}
        manual.save_youth_plan(1, payload)
        with self.assertRaisesRegex(ValueError, 'EA ID was reused'):
            manual.save_youth_plan(1, {**payload, 'basisSnapshotId': 3, 'displayName': 'Raúl Vargas'})
        api = object.__new__(QueryApiMixin)
        api.state = SimpleNamespace(database=self.db, manual=manual, financial=SimpleNamespace(
            calculate_player=lambda *a, **kw: {'market_value': {'value': 1}, 'weekly_wage': {'value': 1}}))
        api._enrich_players = lambda players: players
        self.assertIsNotNone(api._youth(1)['players'][0]['youthPlan'])
        self.assertIsNone(api._youth(3)['players'][0]['youthPlan'])

    def test_player_profile_keeps_only_this_persons_history_and_statistics(self):
        self.seed()
        with self.db.transaction() as c:
            for sid, appearances in [(1, 20), (3, 1)]:
                c.execute("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                             competition_object_id,appearances,raw_json) VALUES(?,460011,10,99,?,'{}')""",
                          (sid, appearances))
                c.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,1,?,10,20)",
                          (sid, str(sid)))
                day = '2025-10-30' if sid == 1 else '2026-06-28'
                c.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,raw_json)
                             VALUES(?,?,?,?,'{}')""", (sid, sid, str(sid), day))
                c.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,
                             fixture_id,snapshot_id,export_status,linkage_status,imported_at)
                             VALUES(?,?,?,1,?,?,'complete_participant_export','linked','now')""",
                          (sid, str(sid), str(sid), sid, sid))
                c.execute("""INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,stats_json)
                             VALUES(?,460011,0,?)""", (sid, json.dumps({'minutes_played': 90, 'npk_goals': appearances})))
        api = object.__new__(QueryApiMixin)
        api.state = SimpleNamespace(database=self.db, manual=ManualDataService(self.db),
            static_dir=Path(self.tmp.name), media=Mock(), player_dynamics=Mock(),
            player_finance=SimpleNamespace(analyze=lambda *a: {'market': {'value': 1}, 'dynamic': {}}),
            financial=SimpleNamespace(calculate_player=lambda *a, **kw: {
                'market_value': {'value': 1}, 'weekly_wage': {'value': 1}}))
        profile = api._player(3, 460011)
        self.assertEqual([p['snapshot_id'] for p in profile['history']], [3])
        self.assertEqual(profile['academyJourney']['state'],'academy')
        self.assertEqual([p['snapshot_id'] for p in profile['academyJourney']['academy']],[3])
        self.assertIsNone(profile['academyJourney']['transition'])
        self.assertEqual([p['snapshot_id'] for p in profile['statHistory']], [3])
        self.assertEqual([p['appearances'] for p in profile['seasonStats']], [1])
        self.assertEqual([p['snapshotId'] for p in profile['detailedMatches']], [3])
        self.assertEqual(profile['detailedSeasonStats']['aggregate']['npk_goals'], 1)
        self.assertEqual(profile['detailedSeasonHistory'][0]['aggregate']['npk_goals'], 1)
        old = api._player(1, 460011)
        self.assertEqual(old['player']['display_name'], 'Gabriel Simpson')
        self.assertEqual(old['seasonStats'][0]['appearances'], 20)
        self.assertEqual(old['detailedSeasonStats']['aggregate']['npk_goals'], 20)


if __name__ == '__main__':
    unittest.main()
