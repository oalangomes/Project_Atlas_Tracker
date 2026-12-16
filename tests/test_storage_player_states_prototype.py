import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.storage_player_states_prototype import FIELDS, run


class PlayerStatesPrototypeTests(unittest.TestCase):
    def test_all_variants_reconstruct_complete_rows_with_collision_and_interrupted_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "consistent.sqlite3"
            with sqlite3.connect(source) as db:
                db.executescript(f"""
                    CREATE TABLE snapshots(id,career_id,import_sequence,content_hash);
                    CREATE TABLE player_states(snapshot_id,{','.join(FIELDS)},PRIMARY KEY(snapshot_id,ea_player_id));
                    INSERT INTO snapshots VALUES(1,1,1,'a'), (2,1,2,'b'), (3,1,3,'c'), (4,1,4,'d'),
                                                (5,1,5,'e'), (6,1,6,'f'), (7,2,1,'g');
                """)
                db.executemany("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                    team_ea_id,overall,potential,raw_json) VALUES(?,?,?,?,?,?,?,?)""", [
                    (1, 1, 70, "Alex", 9, 0, None, '{"birthdate_raw":1}'),
                    (2, 1, 70, "Alex", 9, None, 0, '{"birthdate_raw":1}'),
                    # Cut 3 has no observation. Known birthdate remains.
                    (4, 1, 70, "Alex", 9, 0, None, '{"birthdate_raw":2}'),
                    (5, 1, 70, "Alex", 9, 0, None, '{"birthdate_raw":1}'),
                    (6, 1, 70, "Alex", 9, 0, None, '{"birthdate_raw":1}'),
                    (7, 1, 70, "Alex", 9, 0, None, '{"birthdate_raw":1}'),
                ])
            db.close()
            before = hashlib.sha256(source.read_bytes()).digest()
            collision = lambda _: b"collision"
            for layout in "ABCD":
                with self.subTest(layout=layout):
                    directory = root / layout
                    if layout == "D":
                        with self.assertRaisesRegex(RuntimeError, "inside a cut"):
                            run(source, directory, layout, fail_after=2, fingerprint_of=collision)
                        with sqlite3.connect(directory / "players.sqlite3") as db:
                            self.assertEqual(db.execute("SELECT snapshot_id FROM cuts").fetchall(), [(1,)])
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM versions").fetchone(), (1,))
                        db.close()
                        with self.assertRaisesRegex(ValueError, "configuration"):
                            run(source, directory, layout, resume=True, page_size=8192, fingerprint_of=collision)
                    report = run(source, directory, layout, resume=(layout == "D"), fingerprint_of=collision)
                    self.assertEqual(report["rows"], 6)
                    if layout in "BD":
                        self.assertEqual(report["versions"], 5)
                        with sqlite3.connect(directory / "players.sqlite3") as db:
                            observed = dict(db.execute("SELECT snapshot_id,version_id FROM observations"))
                            db.execute("PRAGMA foreign_keys=ON")
                            with self.assertRaises(sqlite3.IntegrityError):
                                db.execute("UPDATE observations SET version_id=? WHERE snapshot_id=7", (observed[1],))
                        db.close()
                        self.assertEqual(observed[5], observed[6])
                        self.assertEqual(len({observed[k] for k in (1, 2, 4, 5, 7)}), 5)
                    repeated = run(source, directory, layout, resume=True, fingerprint_of=collision)
                    self.assertEqual((repeated["rowsWritten"], repeated["rows"]), (0, 6))
            self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)


if __name__ == "__main__":
    unittest.main()
