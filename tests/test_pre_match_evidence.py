"""Pre-match selection separates observed appearances from the known calendar."""
import json
import sqlite3
import unittest

from atlas.pre_match_selection import selection_evidence


class PreMatchEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id);
            CREATE TABLE fixture_observations(snapshot_id,fixture_id,date,time,competition_name,
                managed_team_involved,is_completed,home_team_name,away_team_name);
            CREATE TABLE player_match_performances(snapshot_id,player_ea_id,minutes_played,rating,
                fixture_key,date,artificial_key,raw_json,actual_position,actual_position_source);
            CREATE TABLE roster_states(snapshot_id,team_ea_id,player_ea_id,teamsheet_slot_raw,primary_position);
            CREATE TABLE player_states(snapshot_id,ea_player_id,display_name,primary_position,overall);
            INSERT INTO roster_states VALUES(7,10,42,9,'CM'),(7,10,43,28,'ST'),(8,10,99,9,'CM'),(7,20,88,9,'CM');
            INSERT INTO player_states VALUES(7,42,'Selected','CAM',70),(7,43,'No history','ST',60);
        ''')
        self.snapshot = {'id': 7, 'career_id': 1, 'career_date': '2026-03-26', 'managed_team_ea_id': 10}
        self.target = {'date': '2026-04-01', 'competition_name': 'League', 'home_team_ea_id': 10,
                       'away_team_ea_id': 20, 'raw_json': '{}'}

    def fixture(self, fid, day, completed=1, snapshot=7, career=1, involved=1):
        self.db.execute('INSERT INTO fixtures VALUES(?,?,?,?,?)', (fid, career, f'key-{fid}', 10, 20))
        self.db.execute('INSERT INTO fixture_observations VALUES(?,?,?,\'12:00\',\'League\',?,?,\'Club\',\'Rival\')',
                        (snapshot, fid, day, involved, completed))

    def appearance(self, fid, day, minutes, rating, snapshot=7, team=10, player=42, position='CM',
                   provenance='career_playermatchratinghistory_position'):
        self.db.execute('INSERT INTO player_match_performances VALUES(?,?,?,?,?,?,?,?,?,?)',
            (snapshot, player, minutes, rating, f'key-{fid}', day, f'{fid}-{player}',
             json.dumps({'managed_team_id': str(team)}), position, provenance))

    def test_form_and_load_use_only_observed_completed_games_at_the_cutoff(self):
        for fid, day, minutes, rating in (
            (1, '2026-03-10', 90, 10),  # Older than five individual appearances.
            (2, '2026-03-15', 90, 8), (3, '2026-03-18', 60, 7),
            (4, '2026-03-20', 30, 6), (5, '2026-03-22', 20, None),
            (6, '2026-03-25', 10, 0)):
            self.fixture(fid, day)
            self.appearance(fid, day, minutes, rating, position='ST' if fid == 6 else 'CM',
                            provenance='untrusted' if fid == 6 else 'career_playermatchratinghistory_position')
        for fid, day, options in (
            (7, '2026-03-29', {'completed': 0}),  # Scheduled before the target; not observed workload.
            (8, '2026-03-30', {}),  # Inconsistent future completion cannot supply observations.
            (9, '2026-03-24', {'career': 2}), (10, '2026-03-24', {'snapshot': 8}),
            (11, '2026-03-24', {'involved': 0}), (12, '2026-04-01', {})):
            self.fixture(fid, day, **options)
            self.appearance(fid, day, 90, 10)
        self.appearance(6, '2026-03-25', 90, 10, snapshot=8)
        self.appearance(6, '2026-03-25', 90, 10, team=20)
        squad, context = selection_evidence(self.db, self.snapshot, self.target, competitive={})
        self.assertEqual([p['player_ea_id'] for p in squad], [42, 43])
        selected, unknown = squad
        self.assertEqual(selected['position'], 'CAM')
        self.assertEqual(selected['recorded_minutes_last_team_games'], 210)
        self.assertEqual(selected['recorded_appearances_last_team_games'], 5)
        self.assertEqual(selected['recent_rated_minutes'], 180)
        self.assertEqual(selected['recent_rated_appearances'], 3)
        self.assertEqual(selected['recent_average_rating'], 7.33)
        self.assertEqual(selected['observed_positions'], ['CM'])
        self.assertIsNone(unknown['recorded_minutes_last_team_games'])
        self.assertIsNone(unknown['recent_average_rating'])
        self.assertEqual(context['recent_team_game_count'], 5)
        self.assertEqual(context['previous_meetings'], 6)

    def test_calendar_uses_scheduled_previous_match_without_projecting_appearances(self):
        self.fixture(1, '2026-03-25')
        self.fixture(2, '2026-03-29', completed=0)
        self.fixture(3, '2026-03-30')  # Completed beyond the selected career date is not evidence.
        self.fixture(4, '2026-04-05', completed=0)
        squad, context = selection_evidence(self.db, self.snapshot, self.target, competitive={})
        self.assertEqual(context['previous_fixture']['fixture_id'], 2)
        self.assertEqual(context['previous_fixture']['is_completed'], 0)
        self.assertEqual(context['following_fixture']['fixture_id'], 4)
        self.assertEqual(context['following_fixture']['is_completed'], 0)
        self.assertEqual(context['days_since_previous_game'], 3)
        self.assertEqual(context['days_until_following_game'], 4)
        self.assertEqual(context['recent_team_game_count'], 1)
        self.assertTrue(all(p['recorded_minutes_last_team_games'] is None for p in squad))

    def test_live_result_overlay_is_used_when_available(self):
        self.fixture(1, '2026-03-25', completed=0)
        self.appearance(1, '2026-03-25', 30, 7)
        self.db.execute('''CREATE VIEW current_fixture_observations AS
            SELECT snapshot_id,fixture_id,date,time,competition_name,managed_team_involved,
                1 is_completed,home_team_name,away_team_name FROM fixture_observations''')
        squad, context = selection_evidence(self.db, self.snapshot, self.target, competitive={})
        self.assertEqual(squad[0]['recorded_minutes_last_team_games'], 30)
        self.assertEqual(context['previous_fixture']['is_completed'], 1)
        self.assertEqual(self.db.execute('SELECT is_completed FROM fixture_observations').fetchone()[0], 0)
