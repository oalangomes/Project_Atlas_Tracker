"""Observable calculations and source-boundary tests for monthly reports."""
import sqlite3
import unittest
from unittest.mock import patch

from atlas.monthly_report_api import compact_report, markdown_download, report_period
from atlas.monthly_report_markdown import render_month, render_season
from atlas.monthly_reports import _monthly_player, build_month_report, build_season_report
from atlas.positions import DETAILED_POSITION_GROUPS, POSITION_ALIASES


class MonthlyReportTests(unittest.TestCase):
    def test_report_families_preserve_all_positions_aliases_unknowns_and_source_sample(self):
        for family, positions in DETAILED_POSITION_GROUPS.items():
            for position in positions:
                player = _monthly_player({"position": position}, [], None)
                self.assertEqual(player["position"], position)
                self.assertEqual(player["positionFamily"], family)
        for alias, canonical in POSITION_ALIASES.items():
            self.assertEqual(_monthly_player({"position": alias}, [], None)["positionFamily"],
                             _monthly_player({"position": canonical}, [], None)["positionFamily"])
        for position in (None, "", "SUB", "RES", "invalid"):
            player = _monthly_player({"position": position}, [], None)
            self.assertEqual(player["role"], "UNKNOWN")
            self.assertEqual(player["positionFamily"], "unknown")
            self.assertEqual(player["position"], position)

    def test_json_and_markdown_distinguish_attacking_midfield_striker_and_unknown(self):
        players = []
        for pid, position in enumerate(("CAM", "LAM", "RAM", "ST", None), 1):
            players.append(_monthly_player({"playerEaId": pid, "name": f"Player {pid}",
                "position": position, "category": "profissional", "overall": 70, "potential": 80, "age": 21},
                [{"fixtureId": 10, "minutes": 90, "rating": 7, "detail": {"minutes_played": 90, "passes": 10},
                  "position": "ST", "superior": False}], None))
        month = {"month": "2025-08", "partial": False, "matches": [], "players": players, "snapshotIdForPlayerState": 2,
                 "competitions": {}, "goalsFor": 0, "goalsAgainst": 0, "pointsPct": None,
                 "pointsLeague": 0, "exports": 0, "resultCoverage": 0, "rosterChanges": None,
                 "metricCoverage": dict.fromkeys(("expected_goals_derived", "npk_expected_goals", "shots", "passes"), 0),
                 "possessionShare": {"averagePct": None, "coveredMatches": 0, "totalMatches": 0}}
        report = {"careerId": 1, "careerFingerprint": "test", "seasonIndex": 1, "snapshotId": 2,
                  "snapshotCareerDate": "2025-08-31", "teamEaId": 10, "teamName": "Club",
                  "fixtureCount": 0, "playerCount": 5, "months": [month]}
        projected = compact_report(report)["months"][0]["players"]
        self.assertEqual([p["positionFamily"] for p in projected], ["attacking_midfield"] * 3 + ["striker", "unknown"])
        self.assertEqual([p["role"] for p in projected], ["MID"] * 3 + ["ATT", "UNKNOWN"])
        self.assertEqual(players[0]["observedPositions"], ["ST"])
        self.assertEqual(players[0]["per90"]["passes"], 10)
        markdown = render_month(report, month, navigation=False)
        self.assertIn("**posição natural:** CAM · **família:** Meias ofensivos", markdown)
        self.assertIn("### Meias ofensivos\n\n3 atletas", markdown)
        self.assertIn("### Centroavantes\n\n1 atletas", markdown)
        self.assertIn("### Posição desconhecida\n\n1 atletas", markdown)

    def test_monthly_per90_rounds_once_from_source_totals(self):
        player = {"playerEaId": 7, "name": "Player", "position": "ST"}
        matches = [{"fixtureId": 1, "minutes": 94, "rating": 7, "position": "ST",
                    "detail": {"npk_expected_goals": 2.449428, "minutes_played": 94}}]
        result = _monthly_player(player, matches, None)
        self.assertEqual(result["detailedStats"]["npk_expected_goals"], 2.449)
        self.assertEqual(result["per90"]["npk_expected_goals"], 2.35)

    def test_role_metric_rate_uses_only_export_minutes_and_null_coverage(self):
        player = {"playerEaId": 10, "name": "Forward", "position": "ST", "overall": 70,
                  "potential": 75, "age": 22, "category": "profissional"}
        matches = [
            {"fixtureId": 1, "opponent": "A", "rating": 8.0, "minutes": 90,
             "detail": {"minutes_played": 90, "game_rating": 8.0,
                        "npk_goals": 1, "npk_expected_goals": 0.8, "shots": 2},
             "position": None, "superior": False, "reconstructed": None},
            {"fixtureId": 2, "opponent": "B", "rating": 7.0, "minutes": 90,
             "detail": None, "position": None, "superior": False, "reconstructed": None},
        ]
        result = _monthly_player(player, matches, None)
        self.assertEqual(result["minutes"], 180)
        self.assertEqual(result["detailedMatches"], 1)
        self.assertEqual(result["per90"]["npk_goals"], 1.0)
        self.assertIsNone(result["reconstructed"])
        self.assertEqual(result["averageRating"], 7.5)

    def test_two_months_one_fixture_each_and_snapshot_boundaries(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE careers(id INTEGER, fingerprint_candidate TEXT);
            CREATE TABLE snapshots(id INTEGER,career_id INTEGER,season_index INTEGER,
                career_date TEXT,managed_team_ea_id INTEGER,managed_team_name TEXT,import_sequence INTEGER);
            CREATE TABLE fixtures(id INTEGER,fixture_key TEXT,home_team_ea_id INTEGER,away_team_ea_id INTEGER,career_id INTEGER);
            CREATE TABLE fixture_observations(snapshot_id INTEGER,fixture_id INTEGER,date TEXT,
                competition_name TEXT,home_team_name TEXT,away_team_name TEXT,home_score INTEGER,
                away_score INTEGER,managed_team_involved INTEGER,is_completed INTEGER);
            CREATE TABLE roster_states(snapshot_id INTEGER,player_ea_id INTEGER,team_ea_id INTEGER);
            CREATE TABLE youth_player_states(snapshot_id INTEGER,player_ea_id INTEGER,display_name TEXT,
                overall INTEGER,potential INTEGER,primary_position TEXT);
            CREATE TABLE season_stat_states(snapshot_id INTEGER,player_ea_id INTEGER,represented_team_ea_id INTEGER);
            CREATE TABLE team_states(snapshot_id INTEGER,ea_team_id INTEGER,league_ea_id INTEGER,league_name TEXT);
            CREATE TABLE league_states(snapshot_id INTEGER,ea_league_id INTEGER,league_name TEXT,level INTEGER);
            CREATE TABLE player_states(snapshot_id INTEGER,ea_player_id INTEGER,display_name TEXT,
                overall INTEGER,potential INTEGER,primary_position TEXT,raw_json TEXT);
            CREATE TABLE loan_states(snapshot_id INTEGER,player_ea_id INTEGER,parent_team_ea_id INTEGER);
            CREATE TABLE player_match_performances(snapshot_id INTEGER,fixture_key TEXT,player_ea_id INTEGER,
                display_name TEXT,minutes_played INTEGER,rating REAL,actual_position TEXT,actual_position_source TEXT);
            CREATE TABLE match_stat_exports(id INTEGER,snapshot_id INTEGER,fixture_id INTEGER,career_id INTEGER,
                export_status TEXT,linkage_status TEXT,superseded_by_export_id INTEGER,imported_at TEXT,pipeline_capture_id TEXT);
            CREATE TABLE match_team_detailed_stats(export_id INTEGER,team_index INTEGER,team_ea_id INTEGER,stats_json TEXT);
            CREATE TABLE fc26_save_possession(fixture_id INTEGER PRIMARY KEY,snapshot_id INTEGER,
                mxif_sha256 TEXT,home_pct INTEGER,away_pct INTEGER);
            INSERT INTO fc26_save_possession VALUES(102,2,'away',62,38);
        """)
        conn.execute("INSERT INTO careers VALUES (1,'career')")
        conn.executemany("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?)", [
            (1, 1, 1, "2025-07-31", 10, "Club", 1),
            (2, 1, 1, "2025-08-31", 10, "Club", 2)])
        conn.executemany("INSERT INTO fixtures VALUES (?,?,?,?,?)", [(101, "A", 10, 20, 1), (102, "B", 30, 10, 1)])
        conn.executemany("INSERT INTO fixture_observations VALUES (?,?,?,?,?,?,?,?,?,?)", [
            (1, 101, "2025-07-20", "League", "Club", "A", 2, 1, 1, 1),
            (2, 101, "2025-07-20", "League", "Club", "A", 2, 1, 1, 1),
            (2, 102, "2025-08-20", "Cup", "B", "Club", 0, 0, 1, 1)])
        conn.executemany("INSERT INTO roster_states VALUES (?,?,?)", [(1, 7, 10), (2, 7, 10)])
        conn.executemany("INSERT INTO player_states VALUES (?,?,?,?,?,?,?)", [
            (1, 7, "Player", 70, 75, "ST", "{}"), (2, 7, "Player", 71, 75, "ST", "{}")])
        conn.executemany("INSERT INTO team_states VALUES (?,?,?,?)", [
            (2, 10, 100, "League"), (2, 20, 100, "League"), (2, 30, 200, "First")])
        conn.executemany("INSERT INTO league_states VALUES (?,?,?,?)", [(2, 100, "Third", 3), (2, 200, "First", 1)])
        conn.executemany("INSERT INTO player_match_performances VALUES (?,?,?,?,?,?,?,?)", [
            (1, "A", 7, "Player", 90, 8.0, "ST", "career_playerlastmatchhistory_latest_match"),
            (2, "A", 7, "Player", 90, 8.0, "", ""),
            (2, "B", 7, "Player", 45, 7.0, "ST", "career_playerlastmatchhistory_latest_match")])
        with patch("atlas.monthly_reports.detailed_match", return_value=None), \
             patch("atlas.monthly_reports.reconstruct_match_stats", return_value={}):
            report = build_season_report(conn, 1, 1, 2)
            july = build_month_report(conn, 1, 1, 2, "2025-07")
            with self.assertRaises(ValueError):
                build_month_report(conn, 1, 1, 2, "2025-09")
        self.assertEqual(report["fixtureCount"], 2)
        self.assertEqual(report["possessionShare"], {"status": "available", "source": "fc26_save_mxif",
                         "averagePct": 38, "coveredMatches": 1, "totalMatches": 2})
        august = compact_report(report_period(report, "2025-08", "2025-08"))
        self.assertEqual(august["possessionShare"]["totalMatches"], 1)
        self.assertEqual(august["months"][0]["metricCoverage"]["possession_pct"], 1)
        self.assertEqual(august["months"][0]["matches"][0]["possessionPct"], 38)
        self.assertIsNone(july["possessionShare"]["averagePct"])
        self.assertIn("1/2 partidas com posse do save", render_season(report))
        self.assertIn("0/1 partidas com posse do save", render_month(report, july))
        self.assertEqual([len(month["matches"]) for month in report["months"]], [1, 1])
        self.assertEqual(sum(month["pointsLeague"] for month in report["months"]), 3)
        self.assertEqual(report["months"][1]["goalsFor"], 0)
        self.assertTrue(report["months"][1]["matches"][0]["superior"])
        self.assertEqual(july["players"][0]["overall"], 70)
        self.assertEqual(report["months"][1]["players"][0]["comparison"]["overallDelta"], 1)
        self.assertIn("2 partidas únicas", render_season(report))
        august_download = markdown_download(report_period(report, "2025-08", "2025-08"))
        self.assertIn("Relatório de 2025-08 a 2025-08", august_download["content"])
        self.assertIn("1 partidas únicas", august_download["content"])
        self.assertIn("1/1 partidas com posse do save", august_download["content"])
        self.assertNotIn("2025-07", august_download["content"])
        self.assertNotIn("[Índice](README.md)", render_season(report, navigation=False))
        self.assertNotIn("[2025-07](2025-07.md)", render_season(report, navigation=False))
        self.assertIn("0/1 partidas com MatchStats", render_month(report, july))
        self.assertNotIn("[Índice](README.md)", render_month(report, july, navigation=False))
        with self.assertRaises(ValueError):
            build_season_report(conn, 2, 1, 2)
        conn.execute("UPDATE player_states SET primary_position='CAM' WHERE snapshot_id=1")
        with patch("atlas.monthly_reports.detailed_match", return_value=None), \
             patch("atlas.monthly_reports.reconstruct_match_stats", return_value={}):
            positional = build_season_report(conn, 1, 1, 2)
        self.assertEqual([m["players"][0]["positionFamily"] for m in positional["months"]], ["attacking_midfield", "striker"])
        self.assertEqual(positional["months"][0]["players"][0]["observedPositions"], report["months"][0]["players"][0]["observedPositions"])
        # Reusing the slot must not turn two different people into an OVR gain.
        conn.execute("UPDATE player_states SET display_name='New prospect' WHERE snapshot_id=2")
        with patch("atlas.monthly_reports.detailed_match", return_value=None), \
             patch("atlas.monthly_reports.reconstruct_match_stats", return_value={}):
            recycled = build_season_report(conn, 1, 1, 2)
        self.assertEqual(recycled['months'][0]['players'][0]['name'], 'Player')
        self.assertEqual(recycled['months'][1]['players'][0]['name'], 'New prospect')
        self.assertIsNone(recycled['months'][1]['players'][0]['comparison'])
        conn.close()


if __name__ == "__main__":
    unittest.main()
