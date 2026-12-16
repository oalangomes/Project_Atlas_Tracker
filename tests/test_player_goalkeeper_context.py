"""FUT-02: profile context follows fixture roles, not the current registration."""
import json
import csv
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from atlas.db import Database
from atlas.hub_season_stats import FIELDS, import_hub_season_stats
from atlas.manual_data import ManualDataService
from atlas.match_stats_importer import MatchStatsImporter
from atlas.server_queries import QueryApiMixin


class PlayerGoalkeeperContextTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Database(self.root / "profiles.sqlite3")
        self.api = object.__new__(QueryApiMixin)
        self.api.state = SimpleNamespace(database=self.db, manual=ManualDataService(self.db),
            static_dir=self.root, media=Mock(), player_dynamics=Mock(),
            player_finance=SimpleNamespace(analyze=lambda *a: {"market": {}, "dynamic": {}}),
            financial=SimpleNamespace(calculate_player=lambda *a, **kw: {
                "market_value": {"value": 100}, "weekly_wage": {"value": 10}}))

    def seed(self, *, current_position='CB', captured_position='CB', observed_position='GK',
             observed_source='career_playermatchratinghistory_position'):
        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                VALUES(1,'a','a','A','','')""")
            for sid, season, day in ((1,0,'2025-06-01'),(2,1,'2025-07-01'),
                                    (3,1,'2025-08-01'),(4,1,'2025-09-01'),(5,2,'2026-07-01')):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                    season_index,import_sequence,career_date,career_date_sort,managed_team_ea_id,
                    managed_team_name,exported_at_utc,content_hash,import_status,source_path,imported_at)
                    VALUES(?,1,?,'1',?,?,?,0,10,'Club','',?,'valid','','')""",
                    (sid,str(sid),season,sid,day,str(sid)))
            conn.execute("""INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                VALUES(7,1,'player','7',1,5),(8,1,'player','8',1,5)""")
            for sid in range(1,6):
                position = 'GK' if sid==1 else captured_position if sid==2 else current_position
                for pid, name, position in ((7,'Alex',position),(8,'Keeper','GK')):
                    conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,
                        display_name,team_ea_id,team_name,overall,potential,primary_position,raw_json)
                        VALUES(?,?,?, ?,10,'Club',60,80,?,'{}')""", (sid,pid,pid,name,position))
            for sid in (1,2,4):
                conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,1,?,10,20)",
                             (sid,str(sid)))
                conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,
                    career_id,fixture_id,snapshot_id,export_status,linkage_status,imported_at)
                    VALUES(?,?,?,1,?,?,'complete_participant_export','linked','')""", (sid,str(sid),str(sid),sid,sid))
                for index, team, stats in ((0,10,{'saves':4,'goals_conceded':1}),
                                           (1,20,{'shots_on_target':5,'npk_expected_goals':1.8})):
                    conn.execute('INSERT INTO match_team_detailed_stats VALUES(?,?,?,?)',
                                 (sid,index,team,json.dumps(stats)))
                conn.execute("""INSERT INTO match_player_detailed_stats(export_id,player_ea_id,
                    team_index,minutes_played,stats_json) VALUES(?,7,0,90,?)""",
                    (sid,json.dumps({'minutes_played':90,'saves':4,'goals_conceded':1})))
            for sid, fixture, position in ((2,2,observed_position),(4,2,'CB'),(4,4,'GK')):
                conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,
                    fixture_key,player_ea_id,actual_position,actual_position_source,raw_json)
                    VALUES(?,?,?,7,?,?,'{}')""",
                    (sid,str(fixture),str(fixture),position,
                     observed_source if sid==2 else 'career_playermatchratinghistory_position'))

    def test_emergency_keeper_with_changed_or_missing_current_position_keeps_fixture_context(self):
        self.seed()
        self.assert_emergency_context('CB')

    def test_missing_current_position_keeps_emergency_keeper_context(self):
        self.seed(current_position=None)
        self.assert_emergency_context(None)

    def assert_emergency_context(self, position):
        profile = self.api._player(3,7)
        self.assertEqual(profile['player']['primary_position'], position)
        self.assertEqual(profile['goalkeeperSeason']['sample']['appearances'],1)
        self.assertEqual(profile['goalkeeperSeason']['saveRatePct'],80.0)
        matches = {row['exportId']: row for row in profile['detailedMatches']}
        self.assertEqual(set(matches), {1,2})  # Future export and position correction excluded.
        self.assertEqual(matches[2]['goalkeeperEvidence']['keepers'][0]['positionBasis'],'observed')
        self.assertEqual(matches[1]['goalkeeperEvidence']['keepers'][0]['positionBasis'],'registered')

    def test_current_gk_does_not_attribute_outfield_fixture_and_keeps_empty_season_contract(self):
        self.seed(current_position='GK', captured_position='GK', observed_position='CB')
        profile = self.api._player(3,7)
        self.assertEqual(profile['goalkeeperSeason']['sample'], {})
        self.assertIsNone(profile['goalkeeperSeason']['saveRatePct'])
        self.assertNotIn('goalkeeperEvidence', profile['detailedMatches'][0])

    def test_untrusted_emergency_position_does_not_create_a_current_season_panel(self):
        self.seed(observed_source='registered_position')
        profile = self.api._player(3,7)
        self.assertIsNone(profile['goalkeeperSeason'])
        self.assertNotIn('goalkeeperEvidence',profile['detailedMatches'][0])
        self.assertIn('goalkeeperEvidence',profile['detailedMatches'][1])

    def test_multiple_keepers_remain_visible_without_individual_team_context(self):
        self.seed()
        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO match_player_detailed_stats(export_id,player_ea_id,
                team_index,minutes_played,stats_json) VALUES(2,8,0,15,'{"minutes_played":15,"saves":0,"goals_conceded":0}')""")
        profile = self.api._player(3,7)
        side = profile['detailedMatches'][0]['goalkeeperEvidence']
        self.assertEqual(side['state'],'multiple_goalkeepers')
        self.assertEqual({keeper['playerEaId'] for keeper in side['keepers']}, {7,8})
        self.assertIsNone(side['eligibleKeeperId'])
        self.assertIsNone(side['metrics']['opponentXg'])
        self.assertEqual(profile['goalkeeperSeason']['sample'], {'appearances':1,'excluded':1})
        self.assertIsNone(profile['goalkeeperSeason']['saveRatePct'])
        self.assertIsNone(profile['goalkeeperSeason']['goalsPrevented'])

    def test_prior_season_evidence_is_retained_without_creating_a_current_season_panel(self):
        self.seed()
        profile = self.api._player(5,7)
        self.assertIsNone(profile['goalkeeperSeason'])
        matches = {row['exportId']: row for row in profile['detailedMatches']}
        self.assertIn('goalkeeperEvidence',matches[1])
        self.assertIn('goalkeeperEvidence',matches[4])
        self.assertNotIn('goalkeeperEvidence',matches[2])  # Correction is now within the cutoff.

    def test_profile_reconciles_live_appearance_and_partial_match_at_the_selected_cut(self):
        self.seed()
        with self.db.transaction() as conn:
            for fixture, opponent, completed, status in (
                (50, 'Sparta', 1, 'complete_participant_export'),
                (51, 'Cultural', 1, 'partial_save_recovery'),
                (52, 'Cardiff', 1, 'complete_participant_export'),
                (53, 'Oxford', 0, 'complete_participant_export'),
            ):
                conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                    VALUES(?,1,?,10,20)""", (fixture, str(fixture)))
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,
                    home_team_name,away_team_name,date,is_completed,home_score,away_score,managed_team_involved,raw_json)
                    VALUES(5,?,?,'Club',?,'2026-07-01',?,?,?,1,'{}')""",
                    (fixture, str(fixture), opponent, completed, 1 if completed else None, 0 if completed else None))
                if completed:
                    self._add_profile_export(conn, fixture, status, 'pipeline_capture_verified')
            conn.execute("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                competition_object_id,appearances,raw_json) VALUES(5,7,10,1,3,'{}')""")
        before = self.api._player(5, 7)
        self.assertEqual(before["detailedSeasonStats"]["coveragePct"], 66.7)
        self.assertEqual(before["totals"]["post_snapshot_appearances"], 0)

        capture_id = 'pmc_20261208_155531_5ad40054'
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO hub_match_results VALUES(5,53,?,4,0,NULL,NULL,'W')", (capture_id,))
            conn.execute("UPDATE fixtures SET competition_object_id=1 WHERE id=53")
            self._add_profile_export(conn, 53, 'complete_participant_export', 'hub_fixture_verified')
            conn.execute("UPDATE match_stat_exports SET pipeline_capture_id=?,team0_ea_id=10,team1_ea_id=20 WHERE id=53",
                         (capture_id,))
        live = self.api._player(5, 7)
        oxford = next(match for match in live["detailedMatches"] if match["fixtureId"] == 53)
        self.assertEqual((oxford["homeScore"], oxford["awayScore"], oxford["resultSource"]), (4, 0, 'fc26_hub'))
        self.assertEqual((oxford["stats"]["minutes_played"], oxford["stats"]["game_rating"]), (92, 8.0))
        self.assertTrue(next(match for match in live["detailedMatches"] if match["fixtureId"] == 51)["partialRecovery"])
        self.assertEqual(live["totals"]["appearances"], 3)
        self.assertEqual(live["totals"]["post_snapshot_appearances"], 1)
        for summary in (live["detailedSeasonStats"], live["detailedSeasonHistory"][0]):
            self.assertEqual((summary["matchesCovered"], summary["knownAppearances"], summary["coveragePct"]),
                             (3, 4, 75.0))

        roots = [self.root / 'MatchStats' / 'ready']
        receipt = roots[0].parent / 'hub-results' / f'{capture_id}.season.csv'
        receipt.parent.mkdir(parents=True)
        stats_importer = MatchStatsImporter(self.db)
        original_revision = stats_importer.status()['revision']
        row = dict.fromkeys(FIELDS, 0)
        row.update(capture_id=capture_id, represented_team_id=10, player_ea_id=7, competition_object_id=1,
                   competition_name='Carabao Cup', average_rating=7.4, appearances=3, goals=1)
        for appearances, clean_sheets, awards, accepted in (
            (3, 0, 0, False), (4, 5, 0, False), (4, 0, 6, False),
            (4, 0, 0, True), (4, 0, 0, True),
        ):
            row.update(appearances=appearances, clean_sheets=clean_sheets, man_of_the_match=awards)
            with receipt.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, FIELDS)
                writer.writeheader()
                writer.writerow(row)
            import_hub_season_stats(self.db, roots)
            if not accepted:
                self.assertEqual(stats_importer.status()['revision'], original_revision)
        self.assertNotEqual(stats_importer.status()['revision'], original_revision)
        official = self.api._player(5, 7)
        self.assertEqual((official["totals"]["appearances"], official["totals"]["post_snapshot_appearances"]), (4, 0))
        self.assertEqual((official["totals"]["goals"], official["detailedSeasonStats"]["coveragePct"]), (1, 75.0))
        self.assertTrue(any(row.get("source") == "fc26_hub" for row in official["seasonStats"]))
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM hub_season_stat_batches").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT appearances FROM season_stat_states WHERE snapshot_id=5").fetchone()[0], 3)

        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                content_hash,import_status,source_path,imported_at)
                VALUES(6,1,'6','1',2,6,'2026-07-02',0,10,'Club','','6','valid','','')""")
            conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
                team_name,overall,potential,primary_position,raw_json) VALUES(6,7,7,'Alex',10,'Club',60,80,'CB','{}')""")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,
                home_team_name,away_team_name,date,is_completed,home_score,away_score,managed_team_involved,raw_json)
                VALUES(6,53,'53','Club','Oxford','2026-07-01',1,4,0,1,'{}')""")
            conn.execute("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                competition_object_id,appearances,raw_json) VALUES(6,7,10,1,4,'{}')""")
        confirming = self.api._player(6, 7)
        self.assertEqual(confirming["totals"]["post_snapshot_appearances"], 0)
        self.assertEqual(confirming["detailedSeasonStats"]["coveragePct"], 75.0)
        self.assertEqual(next(match for match in confirming["detailedMatches"] if match["fixtureId"] == 53)["homeScore"], 4)
        MatchStatsImporter(self.db)._promote_hub_links()

        current = self.api._player(6, 7)
        self.assertEqual((current["totals"]["appearances"], current["totals"]["post_snapshot_appearances"]), (4, 0))
        self.assertEqual(current["detailedSeasonStats"]["coveragePct"], 75.0)
        self.assertEqual([match["fixtureId"] for match in current["detailedMatches"]].count(53), 1)
        historical = self.api._player(5, 7)
        self.assertEqual(historical["totals"]["post_snapshot_appearances"], 0)
        self.assertEqual(historical["detailedSeasonStats"]["coveragePct"], 66.7)
        self.assertFalse(any(row.get("source") == "fc26_hub" for row in historical["seasonStats"]))
        self.assertNotIn(53, [match["fixtureId"] for match in historical["detailedMatches"]])

    def test_two_hub_receipts_promote_only_complete_latest_totals(self):
        self.seed()
        earlier = "pmc_20261208_120000_11111111"
        later = "pmc_20261208_130000_22222222"
        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                competition_object_id,appearances,goals,raw_json) VALUES(5,7,10,1,3,2,'{}')""")
            for fixture, capture in ((53, earlier), (54, later)):
                conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,competition_object_id,
                    home_team_ea_id,away_team_ea_id) VALUES(?,1,?,1,10,20)""", (fixture, str(fixture)))
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                    managed_team_involved,raw_json) VALUES(5,?,?,'2026-07-01',0,1,'{}')""", (fixture, str(fixture)))
                conn.execute("INSERT INTO hub_match_results VALUES(5,?,?,1,0,NULL,NULL,'W')", (fixture, capture))
                self._add_profile_export(conn, fixture, "complete_participant_export", "hub_fixture_verified")
                conn.execute("UPDATE match_stat_exports SET team0_ea_id=10,pipeline_capture_id=? WHERE id=?",
                             (capture, fixture))
        roots = [self.root / "MatchStats" / "ready"]
        receipts = roots[0].parent / "hub-results"
        receipts.mkdir(parents=True)

        def deliver(capture, appearances, goals):
            row = dict.fromkeys(FIELDS, 0)
            row.update(capture_id=capture, represented_team_id=10, player_ea_id=7, competition_object_id=1,
                       competition_name="Cup", average_rating=7, appearances=appearances, goals=goals)
            with (receipts / f"{capture}.season.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, FIELDS)
                writer.writeheader()
                writer.writerow(row)
            import_hub_season_stats(self.db, roots)
            with self.db.connect() as conn:
                values = conn.execute("""SELECT appearances,goals,stats_origin FROM current_season_stat_states
                    WHERE snapshot_id=5 AND player_ea_id=7 AND competition_object_id=1""").fetchall()
                return [tuple(item) for item in values]

        self.assertEqual(deliver(earlier, 4, 5), [(4, 5, "fc26_hub")])
        revision = MatchStatsImporter(self.db).status()["revision"]
        self.assertEqual(deliver(later, 4, 4), [(4, 5, "fc26_hub")])
        self.assertEqual(MatchStatsImporter(self.db).status()["revision"], revision)
        self.assertEqual(deliver(later, 5, 4), [(5, 4, "fc26_hub")])
        latest_revision = MatchStatsImporter(self.db).status()["revision"]
        self.assertNotEqual(latest_revision, revision)
        # An already accepted capture ID currently denotes an immutable receipt.
        self.assertEqual(deliver(later, 5, 3), [(5, 4, "fc26_hub")])
        self.assertEqual(MatchStatsImporter(self.db).status()["revision"], latest_revision)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM hub_season_stat_batches").fetchone()[0], 2)

    def _add_profile_export(self, conn, fixture, status, method):
        conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,
            snapshot_id,export_status,linkage_status,linkage_method,imported_at)
            VALUES(?,?,?,1,?,5,?,'linked',?,'')""", (fixture, str(fixture), str(fixture), fixture, status, method))
        conn.execute("""INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,minutes_played,
            game_rating,stats_json) VALUES(?,7,0,92,8,'{"minutes_played":92,"game_rating":8}')""", (fixture,))


if __name__ == '__main__':
    unittest.main()
