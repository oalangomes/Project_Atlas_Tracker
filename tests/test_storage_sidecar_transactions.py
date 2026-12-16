from collections import OrderedDict
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from atlas import json_storage_codec
from scripts.storage_player_states_prototype import _dec, _observe_version, _schema, READ_CUT


class SidecarTransactionsTest(unittest.TestCase):
    def test_atomic_publication_and_scoped_version_references(self):
        for codec in (None, json_storage_codec):
            with self.subTest(compressed=codec is not None), tempfile.TemporaryDirectory() as temp:
                with closing(sqlite3.connect(Path(temp) / "sidecar.sqlite3")) as writer, \
                     closing(sqlite3.connect(Path(temp) / "sidecar.sqlite3")) as reader:
                    self.exercise(writer, reader, codec)

    def exercise(self, writer, reader, codec):
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA foreign_keys=ON")
        _schema(writer, dedup=True, compact=codec is not None)
        original = (1, 10, "Player", None, None, 0, None, None, None, None, None, None, 0, '{ "raw": null }')
        revised = (*original[:-1], '{ "raw": 0 }')

        def publish(cut, career=1, incarnation=1, state=original, failure=None):
            with writer:
                writer.execute("INSERT INTO cuts VALUES(?,?,?,0)", (cut, career, cut))
                # All values deliberately collide. Exact bytes and identity must win.
                version = _observe_version(writer, (career, incarnation), state, codec, OrderedDict(), lambda _row: b"same")
                if failure == "version":
                    raise RuntimeError(failure)
                writer.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?)", (cut, career, state[1], incarnation,
                                                                                state[2], state[3], version))
                if failure == "reference":
                    raise RuntimeError(failure)
                writer.execute("UPDATE cuts SET complete_rows=1 WHERE snapshot_id=?", (cut,))
            return version

        first = publish(10)
        reader.execute("BEGIN")
        self.assertEqual(reader.execute(READ_CUT, (11,)).fetchall(), [])
        for failure in ("version", "reference"):
            with self.assertRaisesRegex(RuntimeError, failure):
                publish(11, state=revised, failure=failure)
            self.assertEqual(writer.execute("SELECT COUNT(*) FROM versions").fetchone(), (1,))
            self.assertIsNone(writer.execute("SELECT 1 FROM cuts WHERE snapshot_id=11").fetchone())
        self.assertEqual(publish(11), first)
        self.assertEqual(reader.execute(READ_CUT, (11,)).fetchall(), [])
        reader.commit()
        self.assertEqual(_dec(reader.execute(READ_CUT, (11,)).fetchone(), codec), (11, *original))
        corrected = publish(9, state=revised)
        reused = publish(12, incarnation=2)
        other_career = publish(13, career=2)
        self.assertEqual(len({first, corrected, reused, other_career}), 4)
        self.assertEqual(_dec(reader.execute(READ_CUT, (9,)).fetchone(), codec), (9, *revised))
        self.assertEqual(_dec(reader.execute(READ_CUT, (10,)).fetchone(), codec), (10, *original))
        with writer:
            writer.execute("DELETE FROM observations WHERE snapshot_id=11 AND career_id=1")
            writer.execute("DELETE FROM cuts WHERE snapshot_id=11 AND career_id=1")
        with self.assertRaises(sqlite3.IntegrityError), writer:
            writer.execute("DELETE FROM versions WHERE id=?", (first,))
        self.assertEqual(writer.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(_dec(reader.execute(READ_CUT, (13,)).fetchone(), codec), (13, *original))
