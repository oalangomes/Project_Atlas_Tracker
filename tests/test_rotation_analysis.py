from __future__ import annotations

import json
import sqlite3
import unittest
from unittest.mock import patch

from atlas.rotation_analysis import _completed_fixtures, rotation_continuity


class RotationContinuityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE snapshots(id INTEGER,career_id INTEGER,season_index INTEGER,
                import_sequence INTEGER,career_date TEXT,managed_team_ea_id INTEGER);
            CREATE TABLE fixtures(id INTEGER,career_id INTEGER,home_team_ea_id INTEGER,away_team_ea_id INTEGER);
            CREATE TABLE fixture_observations(snapshot_id INTEGER,fixture_id INTEGER,managed_team_involved INTEGER,
                is_completed INTEGER,date TEXT,competition_name TEXT,home_team_name TEXT,away_team_name TEXT,
                home_score INTEGER,away_score INTEGER,raw_json TEXT);
            CREATE TABLE match_stat_exports(id INTEGER,career_id INTEGER,fixture_id INTEGER,snapshot_id INTEGER,
                linkage_status TEXT,export_status TEXT,team0_ea_id INTEGER,team1_ea_id INTEGER);
            CREATE TABLE match_player_detailed_stats(export_id INTEGER,team_index INTEGER,
                player_ea_id INTEGER,stats_json TEXT);
            CREATE TABLE match_team_detailed_stats(export_id INTEGER,team_index INTEGER,stats_json TEXT);
            INSERT INTO snapshots VALUES(1,1,1,1,'2025-08-01',100),
                                        (2,1,1,2,'2025-08-02',100),
                                        (3,1,1,3,'2025-08-09',100),
                                        (4,1,1,4,'2025-08-16',100);
            INSERT INTO fixtures VALUES(20,1,100,200),(30,1,300,100),(40,1,100,400);
            INSERT INTO fixture_observations VALUES
                (2,20,1,1,'2025-08-02','League','Own','Rival A',2,1,'{}'),
                (3,30,1,1,'2025-08-09','Cup','Rival B','Own',1,1,'{}'),
                (4,40,1,1,'2025-08-16','League','Own','Rival C',3,0,'{}');
            INSERT INTO match_stat_exports VALUES
                (1,1,20,2,'linked','complete_participant_export',100,200),
                (2,1,30,3,'linked','complete_participant_export',300,100),
                (3,1,40,4,'linked','complete_participant_export',100,400);
        """)
        for export_id, own_index, players in ((1, 0, list(range(1, 12))),
                                               (2, 1, list(range(1, 9)) + [12, 13, 14]),
                                               (3, 0, list(range(21, 32)))):
            for slot, player_id in enumerate(players):
                self.conn.execute("INSERT INTO match_player_detailed_stats VALUES(?,?,?,?)",
                                  (export_id, own_index, player_id, json.dumps({"array_index": slot})))
            own = {"shots": 10, "npk_expected_goals": 1.5} if export_id != 2 else {"shots": 7}
            opponent = {"shots": 5, "npk_expected_goals": 0.8}
            for index, stats in ((own_index, own), (1 - own_index, opponent)):
                self.conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,?,?)",
                                  (export_id, index, json.dumps(stats)))

    def test_candidate_query_keeps_completion_corrections_before_final_filter(self):
        self.conn.execute("INSERT INTO fixture_observations VALUES(3,20,1,0,'2025-08-02','League','Own','Rival A',NULL,NULL,'{}')")
        self.assertEqual([row['fixture_id'] for row in _completed_fixtures(self.conn,1,[1],2)], [20])
        self.assertEqual([row['fixture_id'] for row in _completed_fixtures(self.conn,1,[1],3)], [30])
        self.conn.execute("INSERT INTO fixture_observations VALUES(4,20,1,1,'2025-08-02','League','Own','Rival A',2,1,'{}')")
        restored = _completed_fixtures(self.conn,1,[1],4)
        self.assertEqual([row['fixture_id'] for row in restored], [20,30,40])
        self.assertEqual(restored[0]['observation_snapshot_id'],4)

    def test_candidate_query_does_not_resurrect_removed_club_membership(self):
        self.conn.execute("INSERT INTO fixture_observations VALUES(3,20,0,1,'2025-08-02','League','Own','Rival A',2,1,'{}')")
        self.assertEqual([row['fixture_id'] for row in _completed_fixtures(self.conn,1,[1],3)], [30])
        # Sequence ties retain the original snapshot-id tie-break, not insertion order.
        self.conn.execute("INSERT INTO snapshots VALUES(5,1,1,3,'2025-08-09',100)")
        self.conn.execute("INSERT INTO fixture_observations VALUES(5,20,1,1,'2025-08-02','League','Own','Rival A',3,1,'{}')")
        restored = _completed_fixtures(self.conn,1,[1],3)
        self.assertEqual([row['fixture_id'] for row in restored], [20,30])
        self.assertEqual(restored[0]['observation_snapshot_id'],5)
        self.assertEqual(restored[0]['home_score'],3)

    def test_candidate_query_scopes_career_season_and_future_before_ranking(self):
        self.conn.executescript("""
            INSERT INTO fixtures VALUES(50,1,100,500);
            INSERT INTO snapshots VALUES(6,2,1,3,'2025-08-09',100),
                                        (7,1,2,3,'2026-08-09',100),
                                        (8,1,1,8,'2025-09-09',100);
            INSERT INTO fixture_observations VALUES
                (3,50,0,1,'2025-08-09','Cup','Own','Rival',0,0,'{}'),
                (6,50,1,1,'2025-08-09','Cup','Other career','Rival',9,0,'{}'),
                (7,50,1,1,'2026-08-09','Cup','Own','Rival',3,0,'{}'),
                (8,50,1,1,'2025-09-09','Cup','Own','Rival',5,0,'{}');
        """)
        self.assertEqual([row['fixture_id'] for row in _completed_fixtures(self.conn,1,[1],3)], [20,30])
        all_seasons = _completed_fixtures(self.conn,1,[1,2],3)
        self.assertEqual([(row['fixture_id'],row['observation_snapshot_id']) for row in all_seasons],
                         [(20,2),(30,3),(50,7)])
        self.assertEqual([row['fixture_id'] for row in _completed_fixtures(self.conn,1,[],3)], [])

    def test_comparison_requires_three_distinct_fixtures_in_each_group(self):
        for table in ('match_player_detailed_stats', 'match_team_detailed_stats', 'match_stat_exports',
                      'fixture_observations', 'fixtures', 'snapshots'):
            self.conn.execute(f'DELETE FROM {table}')
        squads = [list(range(1, 12))] * 4 + [list(range(start, start + 11)) for start in (21, 41, 61)]
        for sequence, squad in enumerate(squads, 1):
            day = f'2025-08-{sequence:02}'
            self.conn.execute('INSERT INTO snapshots VALUES(?,1,1,?,?,100)', (sequence, sequence, day))
            self.conn.execute('INSERT INTO fixtures VALUES(?,1,100,200)', (sequence,))
            self.conn.execute('INSERT INTO fixture_observations VALUES(?,?,1,1,?,\'League\',\'Own\',\'Rival\',1,0,\'{}\')',
                              (sequence, sequence, day))
            self.conn.execute("INSERT INTO match_stat_exports VALUES(?,1,?,?,'linked','complete_participant_export',100,200)",
                              (sequence, sequence, sequence))
            for slot, player in enumerate(squad):
                self.conn.execute('INSERT INTO match_player_detailed_stats VALUES(?,0,?,?)',
                                  (sequence, player, json.dumps({'array_index': slot})))
            own = {'shots': 0, 'npk_expected_goals': 1.5} if sequence == 2 else {'shots': 0}
            for side, stats in ((0, own), (1, {'shots': 0})):
                self.conn.execute('INSERT INTO match_team_detailed_stats VALUES(?,?,?)',
                                  (sequence, side, json.dumps(stats)))
        with patch('atlas.rotation_analysis.pre_match_competitive_context', return_value={'available': False}), \
             patch('atlas.rotation_analysis.match_lineup_phases', return_value=None):
            early = rotation_continuity(self.conn, 1, self.conn.execute('SELECT * FROM snapshots WHERE id=6').fetchone(), [1])
            final = rotation_continuity(self.conn, 1, self.conn.execute('SELECT * FROM snapshots WHERE id=7').fetchone(), [1])
        self.assertEqual((early['groups']['continued']['matches'], early['groups']['changed']['matches']), (3, 2))
        self.assertFalse(early['comparisonEligible'])
        self.assertEqual(early['comparisonStatus'], 'insufficient_group_sample')
        self.assertEqual((final['groups']['continued']['fixtureIds'], final['groups']['changed']['fixtureIds']),
                         ([2, 3, 4], [5, 6, 7]))
        self.assertTrue(final['comparisonEligible'])
        self.assertEqual(final['comparisonStatus'], 'descriptive')
        self.assertEqual(final['groups']['continued']['metrics']['npkXgFor'],
                         {'average': 1.5, 'coveredMatches': 1, 'groupMatches': 3})
        self.assertEqual(final['groups']['changed']['metrics']['shotsFor']['average'], 0)
        self.assertIsNone(final['groups']['changed']['metrics']['npkXgFor']['average'])

    def tearDown(self) -> None:
        self.conn.close()

    def test_as_of_snapshot_previous_xi_and_missing_metric(self) -> None:
        snapshot = self.conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone()
        calls: list[tuple[int, str]] = []

        def context(conn, career_id, source_snapshot, match_date, team_id, opponent_id, raw):
            calls.append((source_snapshot["id"], match_date))
            return {"available": True, "opponent_overall_gap": 3 if opponent_id == 300 else -1,
                    "as_of_snapshot_id": source_snapshot["id"] - 1,
                    "opponent": {"league_level": 3}, "opponent_table_position": None}

        with patch("atlas.rotation_analysis.pre_match_competitive_context", side_effect=context), \
             patch("atlas.rotation_analysis.match_lineup_phases", return_value=None):
            result = rotation_continuity(self.conn, 1, snapshot, [1])
        self.assertEqual(calls, [(2, "2025-08-02"), (3, "2025-08-09")])
        self.assertEqual(result["coverage"]["completedMatches"], 2)
        self.assertEqual([(row["fixtureId"], row["observationSnapshotId"]) for row in result["matches"]],
                         [(20, 2), (30, 3)])
        self.assertEqual(result["coverage"]["groupedMatches"], 1)
        self.assertEqual(result["matches"][0]["exclusionReason"], "previous_xi_unavailable")
        self.assertEqual(result["matches"][1]["retainedStarters"], 8)
        self.assertEqual(result["matches"][1]["rotationGroup"], "continued")
        self.assertIsNone(result["groups"]["continued"]["metrics"]["npkXgFor"]["average"])
        self.assertEqual(result["groups"]["continued"]["metrics"]["shotsFor"]["coveredMatches"], 1)
        self.assertEqual(result["possessionShare"]["status"], "unavailable")
        self.assertFalse(result["comparisonEligible"])

    def test_filters_keep_previous_match_reference(self) -> None:
        snapshot = self.conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone()
        with patch("atlas.rotation_analysis.pre_match_competitive_context", return_value={
                "available": True, "opponent_overall_gap": 4, "as_of_snapshot_id": 1,
                "opponent": {}, "opponent_table_position": None}), \
             patch("atlas.rotation_analysis.match_lineup_phases", return_value=None):
            result = rotation_continuity(self.conn, 1, snapshot, [1],
                                         {"competition": "Cup", "venue": "away", "opponentTier": "stronger"})
        self.assertEqual([row["fixtureId"] for row in result["matches"]], [30])
        self.assertEqual(result["matches"][0]["retainedStarters"], 8)
        self.assertEqual(result["coverage"]["selectedMatches"], 1)
        self.assertEqual(result["coverage"]["knownInitialXi"], 1)

    def test_possession_uses_team_id_filtered_fixtures_and_capture_cutoff(self) -> None:
        self.conn.executescript("""
            CREATE TABLE fc26_save_possession(fixture_id INTEGER PRIMARY KEY,snapshot_id INTEGER,
                mxif_sha256 TEXT,home_pct INTEGER,away_pct INTEGER);
            INSERT INTO fc26_save_possession VALUES(20,2,'home',0,100),(30,4,'away',40,60);
            DELETE FROM match_stat_exports WHERE fixture_id=20;
        """)
        with patch("atlas.rotation_analysis.pre_match_competitive_context", return_value={}), \
             patch("atlas.rotation_analysis.match_lineup_phases", return_value=None):
            def result(snapshot_id, filters=None):
                snapshot = self.conn.execute("SELECT * FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()
                return rotation_continuity(self.conn, 1, snapshot, [1], filters)

            early = result(3)
            late = result(4)
            away = result(4, {"venue": "away"})
        self.assertEqual(early["possessionShare"], {"status": "available", "source": "fc26_save_mxif",
                         "averagePct": 0, "coveredMatches": 1, "totalMatches": 2})
        self.assertEqual([m["metrics"]["possessionPct"] for m in late["matches"]], [0, 60, None])
        self.assertEqual(late["possessionShare"]["averagePct"], 30)
        self.assertEqual(late["possessionShare"]["coveredMatches"], 2)
        self.assertEqual(late["possessionShare"]["totalMatches"], 3)
        self.assertEqual(away["possessionShare"]["averagePct"], 60)
        self.assertEqual(away["possessionShare"]["totalMatches"], 1)

    def test_missing_previous_xi_does_not_compare_across_gap(self) -> None:
        self.conn.execute("DELETE FROM match_stat_exports WHERE id=1")
        snapshot = self.conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone()
        with patch("atlas.rotation_analysis.pre_match_competitive_context", return_value={
                "available": False, "reason": "no_prior_same_season_snapshot"}), \
             patch("atlas.rotation_analysis.match_lineup_phases", return_value=None):
            result = rotation_continuity(self.conn, 1, snapshot, [1])
        self.assertEqual(result["coverage"]["linkedDetailedMatches"], 1)
        self.assertEqual(result["coverage"]["groupedMatches"], 0)
        self.assertEqual(result["matches"][1]["exclusionReason"], "previous_xi_unavailable")
        self.assertIsNone(result["matches"][1]["retainedStarters"])

    def test_unknown_opponent_formation_is_a_separate_filter(self) -> None:
        snapshot = self.conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone()
        with patch("atlas.rotation_analysis.pre_match_competitive_context", return_value={
                "available": False, "reason": "no_prior_same_season_snapshot"}), \
             patch("atlas.rotation_analysis.match_lineup_phases", return_value=None):
            result = rotation_continuity(self.conn, 1, snapshot, [1],
                                         {"opponentFormation": "unknown"})
        self.assertEqual([row["fixtureId"] for row in result["matches"]], [20, 30])
        self.assertEqual(result["coverage"]["selectedMatches"], 2)
        self.assertEqual(result["groups"]["continued"]["matches"], 1)


if __name__ == "__main__":
    unittest.main()
