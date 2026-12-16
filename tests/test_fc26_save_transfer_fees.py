import hashlib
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
    VerifiedTransferFee, VerifiedTransferFees, persist_transfer_fees, verify_save_transfer_fees,
)
from atlas.server_http import ApiHandler
from tests.test_fc26_save_possession import make_save


HEADER = ("type,date,playerid,exchangeplayerid,teamfromid,teamtoid,playername,"
          "exchangeplayername,teamfromname,teamtoname,fee,total_deal_value")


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


def reference(*rows, confirmation=False):
    header = HEADER + (",fee_confirmed" if confirmation else "")
    return ("\n".join((header, *rows)) + "\n").encode()


class SaveTransferFeesTests(unittest.TestCase):
    def test_comparison_uses_accepted_cash_and_preserves_zero_only_with_confirmation(self):
        source = with_negotiations(negotiation((1000, 555, 1929), 50, exchange=2000),
                                   negotiation((1001, 1929, 555), 75, action=4),
                                   negotiation((1002, 555, 1929), 0))
        rows = (
            "transfer,20260313,1000,2000,555,1929,Player, with comma,Swap,Seller,Buyer,50,300",
            "transfer,20260313,1001,,1929,555,P2,,Seller,Buyer,75,75",
            "transfer,20260313,1002,,555,1929,P3,,Seller,Buyer,0,0",
        )
        verified = verify_save_transfer_fees(source, reference(*rows), (1929, 361))
        self.assertEqual([(entry.key, entry.cash) for entry in verified.fees], [
            ((1000, 555, 1929), 50), ((1001, 1929, 555), 75),
        ])
        verified = verify_save_transfer_fees(source, reference(rows[-1] + ",true", confirmation=True), (1929, 361))
        self.assertEqual(verified.fees[0].cash, 0)

    def test_different_amount_incomplete_negotiation_malformed_save_and_repeated_pair_are_rejected(self):
        key = (1000, 555, 1929)
        row = "transfer,20260313,1000,,555,1929,P1,,Seller,Buyer,50,50"
        matching = reference(row)
        for source in (with_negotiations(negotiation(key, 51)), with_negotiations(negotiation(key, 50, action=6)),
                       with_negotiations(negotiation(key, 50))[:-2],
                       with_negotiations(negotiation(key, 50), negotiation(key, 50, day=20260311))):
            self.assertIsNone(verify_save_transfer_fees(source, matching, (1929, 361)))
        valid = with_negotiations(negotiation(key, 50))
        self.assertIsNone(verify_save_transfer_fees(valid, reference(row, row.replace(",50,50", ",51,51")), (1929, 361)))
        self.assertIsNone(verify_save_transfer_fees(valid, matching, (88, 361)))

    def test_save_monitor_and_existing_api_require_reference_and_respect_cut_career_and_conflicts(self):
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
            save = with_negotiations(negotiation((1000, 555, 1929), 50))
            path = root / "CmMgrTest"
            path.write_bytes(save)
            os.utime(path, (1, 1))
            importer = SavePossessionImporter(db, root)
            importer.scan_once()
            self.assertIsNone(handler._transfers(3, 1)["own"][0]["fee"])
            payload = reference("transfer,20260313,1000,,555,1929,Player,,Seller,Buyer,50,50")
            wrong = root / f"{path.name}.{'0' * 64}.transfer-history.csv"
            wrong.write_bytes(payload)
            os.utime(wrong, (1, 1))
            self.assertEqual(importer.scan_once(), 0)
            correct = root / f"{path.name}.{hashlib.sha256(save).hexdigest()}.transfer-history.csv"
            correct.write_bytes(payload)
            os.utime(correct, (1, 1))
            self.assertEqual(importer.scan_once(), 1)
            self.assertEqual(SavePossessionImporter(db, root).scan_once(), 0)
            result = handler._transfers(3, 1)
            self.assertEqual(len(result["own"]), 1)
            self.assertEqual(result["own"][0]["fee"], 50)
            self.assertEqual(result["own"][0]["feeProvenance"]["snapshotId"], 3)
            self.assertEqual(result["summary"]["knownFees"], 1)
            self.assertIsNone(handler._transfers(2, 1)["own"][0]["fee"])
            self.assertEqual(handler._transfers(4, 2)["summary"]["knownFees"], 0)
            self.assertIsNone(handler._transfers(6, 1)["own"][0]["fee"])

            conflict = VerifiedTransferFees("different-save", "different-export",
                (VerifiedTransferFee((1000, 555, 1929), "2026-03-13", "2026-03-12", 51),))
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
