from __future__ import annotations

import unittest
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from atlas.db import Database
from atlas.match_lineups import (_formation_shape, _line_shape, match_lineup_phases,
                                 save_match_formation_estimates)


class MatchLineupPhasesTests(unittest.TestCase):
    def test_old_formation_cache_is_invalidated_on_startup(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "atlas.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                with conn:
                    conn.execute("CREATE TABLE app_meta(key TEXT PRIMARY KEY,value TEXT)")
                    conn.execute("INSERT INTO app_meta VALUES('schema_version','3')")
                    conn.execute("""CREATE TABLE match_formation_estimates(
                        source_export_id INTEGER,team_ea_id INTEGER,phase TEXT,model_id TEXT,
                        formation TEXT,evidence_json TEXT,saved_at TEXT,
                        PRIMARY KEY(source_export_id,team_ea_id,phase,model_id))""")
                    for model, phase in (("atlas-match-formation-estimate-v1", "initial"),
                                         ("atlas-match-formation-estimate-v2", "initial"),
                                         ("atlas-match-formation-estimate-v2", "final"),
                                         ("atlas-match-formation-estimate-v3", "initial")):
                        conn.execute("""INSERT INTO match_formation_estimates
                            (source_export_id,team_ea_id,phase,model_id,formation,evidence_json,saved_at)
                            VALUES(36,1929,?,?,?,'{}','2026-01-10')""",
                            (phase, model, "3-2-4-1" if phase == "final" else "4-2-3-1"))
            db = Database(path)
            with db.connect() as conn:
                models = [tuple(row) for row in conn.execute(
                    "SELECT model_id,phase,validity FROM match_formation_estimates ORDER BY model_id,phase")]
            self.assertEqual(models, [("atlas-match-formation-estimate-v1", "initial", "superseded"),
                                      ("atlas-match-formation-estimate-v2", "final", "superseded"),
                                      ("atlas-match-formation-estimate-v2", "initial", "superseded"),
                                      ("atlas-match-formation-estimate-v3", "initial", "active")])

    def test_position_bands_refine_4231_and_keep_523(self) -> None:
        tactical = ["GK", "RB", "RCB", "LCB", "LB", "RDM", "LDM", "RM", "CAM", "LM", "ST"]
        history = {i: {"actual_position": pos} for i, pos in enumerate(tactical, start=1)}
        self.assertEqual(_formation_shape(set(history), history), ("4-2-3-1", "role_bands"))
        defensive = ["GK", "RWB", "RCB", "CB", "LCB", "LWB", "RCM", "LCM", "RW", "ST", "LW"]
        history = {i: {"actual_position": pos} for i, pos in enumerate(defensive, start=1)}
        self.assertEqual(_formation_shape(set(history), history), ("5-2-3", "broad_lines"))

    def test_incomplete_starter_positions_are_not_inferred(self) -> None:
        positions = ["GK", "RB", "RCB", "LCB", "LB", "RM", "RCM", "CM", "LCM", "LM", "ST"]
        history = {index: {"actual_position": position, "minutes_played": "90"}
                   for index, position in enumerate(positions, start=1)}
        del history[3]["actual_position"]
        self.assertIsNone(_line_shape(set(range(1, 12)), history))

    def fixture_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE snapshots(id INTEGER,career_id INTEGER,import_sequence INTEGER);
            CREATE TABLE match_stat_exports(id INTEGER,snapshot_id INTEGER,fixture_id INTEGER,
                team0_ea_id INTEGER,team1_ea_id INTEGER);
            CREATE TABLE fixtures(id INTEGER,fixture_key TEXT,competition_object_id INTEGER);
            CREATE TABLE fixture_observations(snapshot_id INTEGER,fixture_id INTEGER,
                managed_team_involved INTEGER,is_completed INTEGER,date TEXT,competition_name TEXT);
            CREATE TABLE generic_snapshot_rows(snapshot_id INTEGER,file_name TEXT,raw_json TEXT);
            CREATE TABLE match_player_detailed_stats(export_id INTEGER,team_index INTEGER,
                player_ea_id INTEGER,stats_json TEXT);
            INSERT INTO snapshots VALUES(1,1,1),(2,1,2);
            INSERT INTO match_stat_exports VALUES(1,2,9,100,200);
            INSERT INTO fixtures VALUES(9,'fixture-9',1);
            INSERT INTO fixture_observations VALUES(1,9,1,0,'2026-01-01','Cup');
            INSERT INTO fixture_observations VALUES(2,9,1,1,'2026-01-01','Cup');
        """)
        positions = ["GK", "RB", "RCB", "LCB", "LB", "RM", "RCM", "CM", "LCM", "LM", "ST"]
        for index, position in enumerate(positions, start=1):
            row = {"team_id": "100", "player_id": str(index), "actual_position": position,
                   "minutes_played": "90"}
            for snapshot_id in (1, 2):
                conn.execute("INSERT INTO generic_snapshot_rows VALUES(?,'last_match_players.csv',?)",
                             (snapshot_id, json.dumps(row)))
            conn.execute("INSERT INTO match_player_detailed_stats VALUES(1,0,?,?)",
                         (index, json.dumps({"array_index": index - 1})))
        return conn

    def test_snapshot_history_must_be_fresh_for_this_fixture(self) -> None:
        conn = self.fixture_connection()
        detail = {"exportId": 1, "snapshotId": 2}
        self.assertIsNone(match_lineup_phases(conn, detail, 9))
        conn.execute("UPDATE generic_snapshot_rows SET raw_json=? WHERE snapshot_id=2 AND json_extract(raw_json,'$.player_id')='6'",
                     (json.dumps({"team_id": "100", "player_id": "6", "actual_position": "RM", "minutes_played": "51"}),))
        conn.execute("INSERT INTO generic_snapshot_rows VALUES(2,'last_match_players.csv',?)",
                     (json.dumps({"team_id": "100", "player_id": "12", "actual_position": "ST", "minutes_played": "39"}),))
        phases = match_lineup_phases(conn, detail, 9)
        self.assertEqual(phases["teams"][0]["initialFormation"], "4-5-1")
        self.assertNotIn("finalFormation", phases["teams"][0])
        conn.execute("""CREATE TABLE match_formation_estimates(
            source_export_id INTEGER,team_ea_id INTEGER,phase TEXT,model_id TEXT,
            formation TEXT,evidence_json TEXT,saved_at TEXT,
            PRIMARY KEY(source_export_id,team_ea_id,phase,model_id))""")
        save_match_formation_estimates(conn, phases)
        self.assertEqual(conn.execute("SELECT phase,formation FROM match_formation_estimates").fetchall()[0]["phase"], "initial")
        conn.execute("UPDATE generic_snapshot_rows SET raw_json=? WHERE snapshot_id=2 AND json_extract(raw_json,'$.player_id')='12'",
                     (json.dumps({"team_id": "100", "player_id": "12", "actual_position": "RM", "minutes_played": "39"}),))
        phases = match_lineup_phases(conn, detail, 9)
        self.assertEqual(phases["teams"][0]["initialFormation"], "4-5-1")
        self.assertNotIn("finalFormation", phases["teams"][0])
        save_match_formation_estimates(conn, phases)
        stored = conn.execute("SELECT phase,formation,evidence_json FROM match_formation_estimates ORDER BY phase").fetchall()
        self.assertEqual([(row["phase"], row["formation"]) for row in stored],
                         [("initial", "4-5-1")])
        self.assertEqual(json.loads(stored[0]["evidence_json"])["lineShape"], "4-5-1")

    def test_global_history_decodes_only_participants_and_keeps_fresh_rival(self) -> None:
        conn = self.fixture_connection()
        positions = ["GK", "RB", "RCB", "LCB", "LB", "RM", "RCM", "CM", "LCM", "LM", "ST"]
        team_ids = ["200", "200.0", "2e2", " 200 ", "200.9"]
        for slot, position in enumerate(positions):
            player_id = slot + 101
            conn.execute("INSERT INTO match_player_detailed_stats VALUES(1,1,?,?)",
                         (player_id, json.dumps({"array_index": slot})))
            for snapshot_id in (1, 2):
                row = {"team_id": team_ids[slot % len(team_ids)], "player_id": str(player_id),
                       "actual_position": position,
                       "minutes_played": "51" if snapshot_id == 2 and slot == 5 else "90"}
                conn.execute("INSERT INTO generic_snapshot_rows VALUES(?,'last_match_players.csv',?)",
                             (snapshot_id, json.dumps(row)))
        # Same player IDs in unrelated teams cannot establish fresh fixture evidence.
        for snapshot_id in (1, 2):
            conn.executemany("INSERT INTO generic_snapshot_rows VALUES(?,'last_match_players.csv',?)",
                             [(snapshot_id, json.dumps({"team_id": "999", "player_id": str(i),
                                                        "minutes_played": str(snapshot_id * 45)}))
                              for i in range(1, 401)])
        decoded_teams = []
        decode = json.loads

        def record_decode(raw, *args, **kwargs):
            result = decode(raw, *args, **kwargs)
            if isinstance(result, dict) and "team_id" in result:
                decoded_teams.append(result["team_id"])
            return result

        with patch("atlas.match_lineups.json.loads", side_effect=record_decode):
            phases = match_lineup_phases(conn, {"exportId": 1, "snapshotId": 2}, 9)
        self.assertEqual([(team["teamEaId"], team["initialFormation"]) for team in phases["teams"]],
                         [(200, "4-5-1")])
        self.assertNotIn("999", decoded_teams)
        self.assertLess(len(decoded_teams), 50)
        # A snapshot arriving with unchanged rival history must still be rejected.
        conn.execute("UPDATE generic_snapshot_rows SET raw_json=json_set(raw_json,'$.minutes_played','90') "
                     "WHERE json_extract(raw_json,'$.team_id') IN ('200','200.0','2e2',' 200 ','200.9')")
        self.assertIsNone(match_lineup_phases(conn, {"exportId": 1, "snapshotId": 2}, 9))


if __name__ == "__main__":
    unittest.main()
