"""Hub season overlays resolve identity through the same logical reader in A and H."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from atlas.db import Database, open_logical_read
from atlas.hub_season_stats import COUNTERS, parse_hub_season_stats
from atlas.importer import SnapshotImporter
from atlas.manual_data import ManualDataService
from atlas.media_identity import MediaIdentityMixin
from atlas.player_identity import player_identities
from atlas.server_http import ApiHandler
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database

PLYMOUTH = 1929
NORWICH = 1792
COMPETITION = 824
CAPTURE = "pmc_20261216_084927_8f7d7c86"
NORWICH_HASH = "fa85e8af785b1fd31424c15d59588ffd2f8cd5334e8b108cc36016e235c1a4ad"
IDENTITY_FIELDS = "player_ea_id,display_name,current_club_ea_id,represented_team_ea_id"
METRIC_FIELDS = ("average_rating", *COUNTERS)


def http_payload(database, path, query=None):
    """Route through the real HTTP handler, with ancillary display services isolated."""
    handler = ApiHandler.__new__(ApiHandler)
    media = MediaIdentityMixin()
    media.database = database
    handler.server = SimpleNamespace(state=SimpleNamespace(
        database=database, media=media, manual=ManualDataService(database),
        player_dynamics=Mock(), player_finance=Mock(), financial=Mock(),
    ))
    handler.state.player_finance.stored_player.return_value = ({"world": "missing"}, None)
    handler.state.financial.calculate_player.return_value = {"market_value": {}, "weekly_wage": {}}
    handler._json = Mock()
    handler._api_get(path, query or {})
    handler._json.assert_called_once()
    return handler._json.call_args.args[0]


def overlay_rows(conn):
    return [tuple(row) for row in conn.execute(
        f"SELECT {IDENTITY_FIELDS},{','.join(METRIC_FIELDS)} FROM hub_season_stat_rows "
        "ORDER BY snapshot_id,player_ea_id,competition_object_id"
    )]


class SyntheticHubOverlayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.databases = (Database(self.root / "a.sqlite3"), install_database(self.root / "h.sqlite3"))
        for database in self.databases:
            with database.transaction() as conn:
                conn.execute("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                    VALUES(1,'career','fingerprint','Career','','')""")
            self.snapshot(database, 1, [(7, "Earlier Player", PLYMOUTH, "20020101"),
                                        (8, "Historical Only", PLYMOUTH, "20020101")])
            self.snapshot(database, 2, [(7, "Zulu", NORWICH, "20060101"),
                                        (9, "Alpha", PLYMOUTH, "20020101"),
                                        (10, "No club", None, "20020101"),
                                        (11, "", NORWICH, "20020101")])
            self.batch(database, 1, [7, 8])
            self.batch(database, 2, [11, 10, 9, 8, 7])

    def snapshot(self, database, cut, players):
        with database.transaction() as conn:
            date = f"2026-12-{cut:02d}"
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                season_index,import_sequence,career_date,career_date_sort,managed_team_ea_id,
                managed_team_name,exported_at_utc,content_hash,import_status,source_path,imported_at)
                VALUES(?,1,?,'1.2.0',2,?,?,?,?, 'Plymouth Argyle','',?,'valid','','')""",
                (cut, str(cut), cut, date, 20261200 + cut, PLYMOUTH, str(cut)))
            conn.execute("""INSERT OR IGNORE INTO entities(id,career_id,entity_type,ea_id,
                first_seen_snapshot_id,last_seen_snapshot_id) VALUES(824,1,'competition','824',?,?)""", (cut, cut))
            conn.execute("INSERT INTO competition_states VALUES(?,824,?,NULL,'League','{}')",
                         (cut, COMPETITION))
            rows = []
            for pid, name, team, birth in players:
                conn.execute("""INSERT OR IGNORE INTO entities(id,career_id,entity_type,ea_id,
                    first_seen_snapshot_id,last_seen_snapshot_id) VALUES(?,1,'player',?,?,?)""", (pid, str(pid), cut, cut))
                club = {PLYMOUTH: "Plymouth Argyle", NORWICH: "Norwich City"}.get(team)
                rows.append((cut, pid, pid, name, team, club, 60, 80, "ST", None,
                             None, None, None, None, json.dumps({"birthdate_raw": birth})))
            importer_type = HybridImporter if database is self.databases[1] else SnapshotImporter
            importer_type(database, None)._persist_player_states(conn, 1, cut, rows)
            conn.execute("""INSERT INTO season_stat_states(
                snapshot_id,player_ea_id,represented_team_ea_id,current_club_ea_id,competition_object_id,
                appearances,goals,assists,average_rating,display_name,represented_team_name,raw_json)
                VALUES(?,7,?,?,?,2,1,0,6.0,?,'Plymouth Argyle','{}')""",
                (cut, PLYMOUTH, players[0][2], COMPETITION, players[0][1]))

    def batch(self, database, cut, players):
        with database.transaction() as conn:
            conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,competition_object_id,
                home_team_ea_id,away_team_ea_id) VALUES(?,1,?,?,?,?)""",
                (cut, f"fixture-{cut}", COMPETITION, PLYMOUTH, NORWICH))
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,
                competition_name,home_team_name,away_team_name,date,is_completed,managed_team_involved,raw_json)
                VALUES(?,?,?,'League','Plymouth Argyle','Norwich City',?,0,1,'{}')""",
                (cut, cut, f"fixture-{cut}", f"2026-12-{cut:02d}"))
            capture = f"fixture-batch-{cut}"
            conn.execute("INSERT INTO hub_match_results VALUES(?,?,?,3,0,NULL,NULL,'W')", (cut, cut, capture))
            rows = [dict(dict.fromkeys(COUNTERS, 0), player_ea_id=pid, competition_object_id=COMPETITION,
                         competition_name="League", appearances=4, goals=2, assists=1,
                         average_rating=7.25) for pid in players]
            conn.execute("INSERT INTO hub_season_stat_batches VALUES(?,?,?)",
                         (capture, sha256(capture.encode()).hexdigest(), json.dumps(rows)))

    def test_layouts_and_read_entry_points_share_the_active_overlay(self):
        expected = [(7, "Zulu", NORWICH, PLYMOUTH), (8, None, None, PLYMOUTH),
                    (9, "Alpha", PLYMOUTH, PLYMOUTH), (10, "No club", None, PLYMOUTH),
                    (11, None, NORWICH, PLYMOUTH)]
        baseline = None
        for database in self.databases:
            with self.subTest(database=database.path.name), database.connect() as conn:
                if database is self.databases[1]:
                    self.assertEqual(conn.execute("SELECT count(*) FROM main.player_states").fetchone()[0], 0)
                actual = overlay_rows(conn)
                self.assertEqual([row[:4] for row in actual], expected)
                self.assertEqual(len(actual), 5)
                for row in actual:
                    expected_counters = dict.fromkeys(COUNTERS, 0) | {"appearances": 4, "goals": 2, "assists": 1}
                    self.assertEqual(row[4:], (7.25, *(expected_counters[key] for key in COUNTERS)))
                merged = conn.execute("""SELECT player_ea_id,stats_origin FROM current_season_stat_states
                    WHERE snapshot_id=2 ORDER BY player_ea_id""").fetchall()
                self.assertEqual([tuple(r) for r in merged], [(r[0], "fc26_hub") for r in expected])
                with closing(open_logical_read(database.path)) as read:
                    self.assertEqual(overlay_rows(read), actual)
                    self.assertEqual(read.execute("PRAGMA query_only").fetchone(), (1,))
                with database.read_only(), database.connect() as read:
                    self.assertEqual(overlay_rows(read), actual)
                    self.assertEqual(read.execute("PRAGMA query_only").fetchone()[0], 1)
                if baseline is None:
                    baseline = actual
                self.assertEqual(actual, baseline)

    def test_temporal_identity_and_hub_retirement(self):
        for database in self.databases:
            with self.subTest(database=database.path.name), database.connect() as conn:
                cut1, cut2 = conn.execute("SELECT * FROM snapshots ORDER BY id").fetchall()
                old = player_identities(conn, cut1, [7])[7]
                new = player_identities(conn, cut2, [7])[7]
                self.assertTrue(old.includes(1))
                self.assertFalse(new.includes(1))
                self.assertTrue(new.includes(2))
                prior_only = player_identities(conn, cut2, [8])[8]
                self.assertTrue(prior_only.includes(1))
                self.assertFalse(prior_only.includes(2))
                self.assertEqual(conn.execute("SELECT snapshot_id FROM current_hub_season_stats").fetchone()[0], 2)
                history = conn.execute("""SELECT snapshot_id,display_name,current_club_ea_id,stats_origin
                    FROM current_season_stat_states WHERE player_ea_id=7 ORDER BY snapshot_id""").fetchall()
                self.assertEqual([tuple(r) for r in history], [
                    (1, "Earlier Player", PLYMOUTH, "snapshot"), (2, "Zulu", NORWICH, "fc26_hub")])
            self.snapshot(database, 3, [(7, "Zulu", PLYMOUTH, "20060101")])
            with database.connect() as conn:
                self.assertEqual(overlay_rows(conn), [])
                actual = conn.execute("""SELECT snapshot_id,goals,current_club_ea_id,stats_origin
                    FROM current_season_stat_states WHERE player_ea_id=7 ORDER BY snapshot_id""").fetchall()
                self.assertEqual([tuple(r) for r in actual],
                                 [(1, 1, PLYMOUTH, "snapshot"), (2, 1, NORWICH, "snapshot"), (3, 1, PLYMOUTH, "snapshot")])

    def test_http_profile_dashboard_competition_and_exact_ties(self):
        for database in self.databases:
            with self.subTest(database=database.path.name):
                profile = http_payload(database, "/api/snapshots/2/players/7", {"derived": ["stored"]})
                self.assertEqual((profile["player"]["display_name"], profile["player"]["team_ea_id"]),
                                 ("Zulu", NORWICH))
                row = profile["stats"][0]
                self.assertEqual((row["current_club_ea_id"], row["represented_team_ea_id"], row["stats_origin"]),
                                 (NORWICH, PLYMOUTH, "fc26_hub"))
                live = next(row for row in profile["seasonStats"] if row["source"] == "fc26_hub")
                self.assertEqual(live["represented_team_name"], "Plymouth Argyle")

                dashboard = http_payload(database, "/api/snapshots/2/dashboard")
                competition = http_payload(database, f"/api/snapshots/2/competitions/{COMPETITION}")
                expected = [(7, "Zulu"), (8, None), (9, "Alpha"), (10, "No club"), (11, None)]
                self.assertEqual([(r["player_ea_id"], r["display_name"]) for r in dashboard["leaders"]], expected)
                for key in ("topScorers", "topAssists", "topRatings"):
                    self.assertEqual([(r["player_ea_id"], r["display_name"]) for r in competition[key]], expected)
                    self.assertTrue(all(r["represented_team_ea_id"] == PLYMOUTH for r in competition[key]))

    def test_stale_names_in_other_partitions_cannot_refill_overlay_identity(self):
        for database in self.databases:
            with self.subTest(database=database.path.name):
                with database.transaction() as conn:
                    conn.executemany("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                        competition_object_id,display_name,appearances,goals,assists,raw_json)
                        VALUES(2,8,?,?,'Stale label',0,0,0,'{}')""",
                        [(PLYMOUTH, 900), (NORWICH, COMPETITION)])
                dashboard = http_payload(database, "/api/snapshots/2/dashboard")
                competition = http_payload(database, f"/api/snapshots/2/competitions/{COMPETITION}")
                for items in (dashboard["leaders"], competition["topScorers"]):
                    rows = [r for r in items if r["player_ea_id"] == 8]
                    self.assertEqual([(r["display_name"], r["goals"]) for r in rows], [(None, 2)])


class NorwichEvidenceTests(unittest.TestCase):
    def test_archived_real_batch_in_a_and_h(self):
        source_path = os.environ.get("ATLAS_NORWICH_H")
        csv_path = os.environ.get("ATLAS_NORWICH_HUB_CSV")
        if not source_path or not csv_path:
            self.skipTest("Private original evidence is opt-in via ATLAS_NORWICH_H and ATLAS_NORWICH_HUB_CSV.")
        source_path = Path(source_path)
        raw = Path(csv_path).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), NORWICH_HASH)

        def stamps():
            paths = [source_path.with_name(source_path.name + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
            paths.append(Path(csv_path))
            return [(p.stat().st_size, p.stat().st_mtime_ns) if p.exists() else None for p in paths]

        initial = stamps()
        self.assertFalse(any(stamp and stamp[0] for stamp in (initial[1], initial[3])))
        root = Path(self.enterContext(TemporaryDirectory()))
        cut = 167
        common = {
            "snapshots": ("id=?", (cut,)),
            "hub_match_results": ("snapshot_id=? AND capture_id=?", (cut, CAPTURE)),
            "hub_season_stat_batches": ("capture_id=?", (CAPTURE,)),
            "season_stat_states": ("snapshot_id=?", (cut,)),
        }
        results = []
        with closing(open_logical_read(source_path, immutable=True)) as source:
            fixture = source.execute("""SELECT fixture_id FROM hub_match_results
                WHERE snapshot_id=? AND capture_id=?""", (cut, CAPTURE)).fetchone()
            self.assertEqual(fixture, (468344,))
            snapshot = source.execute("""SELECT career_id,import_sequence,managed_team_ea_id
                FROM snapshots WHERE id=?""", (cut,)).fetchone()
            self.assertEqual(snapshot, (1, 166, PLYMOUTH))
            persisted = source.execute("""SELECT content_hash,rows_json FROM hub_season_stat_batches
                WHERE capture_id=?""", (CAPTURE,)).fetchone()
            parsed = parse_hub_season_stats(raw, CAPTURE, PLYMOUTH)
            self.assertEqual((persisted[0], json.loads(persisted[1])), (NORWICH_HASH, parsed))
            logical_players = source.execute("""SELECT * FROM temp.player_states
                WHERE snapshot_id=?""", (cut,)).fetchall()
            for kind in ("A", "H"):
                with self.subTest(kind=kind):
                    path = root / f"{kind}.sqlite3"
                    tables = common | {"player_states": ("snapshot_id=?", (cut,))}
                    if kind == "H":
                        tables |= {
                            "hybrid_writes": ("1", ()),
                            "observations": ("snapshot_id=?", (cut,)),
                            "versions": ("id IN (SELECT version_id FROM main.observations WHERE snapshot_id=?)", (cut,)),
                        }
                    with closing(sqlite3.connect(path)) as dest, dest:
                        for table, (where, args) in tables.items():
                            ddl = source.execute("SELECT sql FROM main.sqlite_schema WHERE name=?", (table,)).fetchone()[0]
                            dest.execute(ddl)
                            records = (logical_players if kind == "A" and table == "player_states" else
                                       source.execute(f"SELECT * FROM main.{table} WHERE {where}", args).fetchall())
                            if records:
                                placeholders = ",".join("?" for _ in records[0])
                                dest.executemany(f"INSERT INTO {table} VALUES ({placeholders})", records)
                        for view in ("current_hub_season_stats", "hub_season_stat_rows", "current_season_stat_states"):
                            dest.execute(source.execute("SELECT sql FROM main.sqlite_schema WHERE name=?", (view,)).fetchone()[0])
                    with closing(open_logical_read(path, immutable=True)) as conn:
                        self.assertEqual(conn.execute("SELECT * FROM current_hub_season_stats").fetchall(), [(cut, CAPTURE)])
                        rows = overlay_rows(conn)
                        self.assertEqual(len(rows), 86)
                        self.assertEqual(len({row[0] for row in rows}), 30)
                        self.assertTrue(all(row[1] and row[2] == row[3] == PLYMOUTH for row in rows))
                        raw_counts = sorted((r["player_ea_id"], *(r[key] for key in METRIC_FIELDS)) for r in parsed)
                        self.assertEqual(sorted((r[0], *r[4:]) for r in rows), raw_counts)
                        self.assertEqual(conn.execute("""SELECT display_name,goals FROM current_season_stat_states
                            WHERE snapshot_id=167 AND player_ea_id=266886 AND competition_object_id=824""").fetchone(),
                            ("Lorent Tolaj", 20))
                        results.append(rows)
        self.assertEqual(results[0], results[1])
        final = stamps()
        self.assertEqual((final[0], final[-1]), (initial[0], initial[-1]))
        self.assertFalse(any(stamp and stamp[0] for stamp in (final[1], final[3])))
