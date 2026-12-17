import os
import tempfile
import unittest
from pathlib import Path
from struct import pack, pack_into
from types import SimpleNamespace

from atlas.career_reset import CareerResetService
from atlas.db import Database
from atlas.fc26_save_possession import SavePossessionImporter
from atlas.fc26_save_transfer_fees import (
    _negotiations, persist_transfer_fees, read_save_transfer_negotiations,
)
from atlas.server_http import ApiHandler
from tests.test_fc26_save_possession import make_save


def negotiation(key, cash, *, action=0, exchange=-1, day=20260312):
    player, seller, buyer = key
    offer = bytearray(41)
    request = bytearray(38)
    for record, fee_offset, value in ((offer, 14, cash if action == 0 else 100),
                                      (request, 11, cash if action == 4 else 200)):
        record[0] = record[5] = 1
        pack_into("<i", record, 1, exchange)
        pack_into("<i", record, fee_offset, value)
    accepted = b"\x01\x01\x01" + pack("<I", day) + bytes((1, 0, action))
    return b"\x01" + pack("<III", player, buyer, seller) + (b"\x01\x01\x00\x00\x00" + offer
            + b"\x01\x01\x00\x00\x00" + request + b"\x01\x01\x00\x00\x00" + accepted)


def with_negotiations(*records):
    return make_save() + b"\x04\0\0\0mfrt" + b"".join(records) + b"\x04\0\0\0mcct"


class SaveTransferFeesTests(unittest.TestCase):
    def test_reading_accepted_cash_ignores_other_terms_and_nonfinal_actions(self):
        incoming, outgoing, pending = (1000, 555, 1929), (1001, 1929, 555), (1002, 555, 1929)
        data = with_negotiations(negotiation(incoming, 50, exchange=2000),
                                 negotiation(outgoing, 75, action=4),
                                 negotiation(pending, 90, action=6))
        parsed = read_save_transfer_negotiations(data)
        purchase, = _negotiations(parsed.block, incoming)
        sale, = _negotiations(parsed.block, outgoing)
        self.assertEqual((purchase.cash, purchase.exchange_player), (50, 2000))
        self.assertEqual((sale.cash, sale.exchange_player), (75, None))
        self.assertEqual(_negotiations(parsed.block, pending), [])
        self.assertIsNone(read_save_transfer_negotiations(data[:-2]))
        self.assertIsNone(read_save_transfer_negotiations(data + data))

    def test_save_monitor_imports_without_csv_and_respects_cut_career_and_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = Database(root / "atlas.sqlite3")
            with db.transaction() as conn:
                for career in (1, 2):
                    conn.execute("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                                    VALUES(?,?,?,'Career','','')""", (career, str(career), str(career)))
                for snapshot, career, sequence, season, day in (
                    (1, 1, 1, 1, "2026-03-10"), (2, 1, 2, 1, "2026-03-15"), (3, 1, 3, 1, "2026-03-18"),
                    (4, 1, 5, 2, "2026-07-02"), (5, 2, 1, 1, "2026-03-10"), (6, 2, 2, 1, "2026-03-15"),
                    (7, 1, 4, 1, "2026-03-19"),
                ):
                    conn.execute("""INSERT INTO snapshots
                        (id,career_id,external_snapshot_id,schema_version,season_index,career_date,career_date_sort,
                         managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
                        VALUES(?,?,?,'1',?,?,?,1929,'',?,?,'imported','','')""",
                                 (snapshot, career, str(snapshot), season, day, int(day.replace("-", "")), sequence, str(snapshot)))
                for entity, career, first, last in ((1, 1, 1, 7), (2, 2, 5, 6)):
                    conn.execute("INSERT INTO entities VALUES(?,?,'player','1000',?,?)", (entity, career, first, last))
                for snapshot, entity, team in ((1, 1, 555), (2, 1, 1929), (3, 1, 1929), (7, 1, 1929),
                                               (5, 2, 555), (6, 2, 1929)):
                    conn.execute("""INSERT INTO player_states (snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,raw_json)
                                    VALUES(?,?,1000,'Player',?,'{}')""", (snapshot, entity, team))
                conn.execute("""INSERT INTO fixtures (id,career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                                VALUES(9,1,'f1',1929,361)""")
                conn.execute("""INSERT INTO fixture_observations
                    (snapshot_id,fixture_id,fixture_key,date,is_completed,home_score,away_score,managed_team_involved,raw_json)
                    VALUES(3,9,'f1','2026-03-17',1,1,0,1,'{}')""")
                conn.executemany("""INSERT INTO player_match_performances (snapshot_id,artificial_key,fixture_key,join_status,
                    player_ea_id,minutes_played,raw_json) VALUES(3,?,'f1','joined_by_date',?,90,'{}')""",
                                 [(str(player), player) for player in range(1000, 1011)])

            handler = ApiHandler.__new__(ApiHandler)
            media = SimpleNamespace(team_brief_many=lambda _: {}, player_media_many=lambda _: {})
            handler.server = SimpleNamespace(state=SimpleNamespace(database=db, media=media))
            key = (1000, 555, 1929)
            save = with_negotiations(negotiation(key, 50))
            path = root / "CmMgrTest"
            importer = SavePossessionImporter(db, root)
            for timestamp, unsupported in enumerate((
                with_negotiations(negotiation(key, 0)),
                with_negotiations(negotiation(key, 50), negotiation(key, 50, day=20260311)),
                with_negotiations(negotiation(key, 50, day=20260316)),  # after the observed move
                with_negotiations(negotiation((1111, 555, 1929), 90)),  # no observed move
            ), start=1):
                path.write_bytes(unsupported)
                os.utime(path, (timestamp, timestamp))
                importer.scan_once()
                self.assertIsNone(handler._transfers(3, 1)["own"][0]["fee"])
            path.write_bytes(save)
            os.utime(path, (10, 10))
            self.assertEqual(importer.scan_once(), 1)
            self.assertEqual(SavePossessionImporter(db, root).scan_once(), 0)
            result = handler._transfers(3, 1)
            self.assertEqual(len(result["own"]), 1)
            self.assertEqual(result["own"][0]["fee"], 50)
            self.assertEqual(result["own"][0]["feeProvenance"]["snapshotId"], 3)
            self.assertEqual(result["own"][0]["feeProvenance"]["clubAcceptanceDate"], "2026-03-12")
            self.assertEqual(result["summary"]["knownFees"], 1)
            self.assertIsNone(handler._transfers(2, 1)["own"][0]["fee"])
            self.assertEqual(handler._transfers(4, 2)["summary"]["knownFees"], 0)
            self.assertIsNone(handler._transfers(6, 1)["own"][0]["fee"])

            conflict = read_save_transfer_negotiations(with_negotiations(negotiation(key, 51)))
            with db.transaction() as conn:
                self.assertEqual(persist_transfer_fees(conn, 7, 9, "2026-03-17", conflict), 1)
            self.assertIsNone(handler._transfers(7, 1)["own"][0]["fee"])
            self.assertEqual(handler._transfers(3, 1)["own"][0]["fee"], 50)
            reset = CareerResetService(db)
            copy = root / "reset.sqlite3"
            reset._copy_database(db.path, copy)
            reset._mutate_copy(copy, career_id=1, snapshot_id=3, target_imported_at="2026-03-18T00:00:00Z",
                               target_date="2026-03-18", target_date_sort=20260318, later_snapshot_ids=[4, 7],
                               removed_match_export_ids=[], removed_pulse_ids=[])
            with Database(copy).connect() as conn:
                self.assertEqual([row[0] for row in conn.execute(
                    "SELECT json_extract(facts_json,'$.snapshot_id') FROM transfer_market_events"
                )], [3])
