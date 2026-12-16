"""UX-03: club administration retains earlier clubs and immutable snapshots."""
from pathlib import Path
import tempfile
import unittest

from atlas.club_names import ClubNameService
from atlas.db import Database


class ClubNameAdministrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "clubs.sqlite3")
        with self.db.transaction() as conn:
            for career in (1,2,3):
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(?,?,?,'Career','x','x')",(career,f'c{career}',f'f{career}'))
            for sid,career,sequence in ((100,1,0),(50,1,1),(3,1,2),(60,2,99)):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                    content_hash,import_status,source_path,imported_at,import_sequence)
                    VALUES(?,?,?,'1',1,'2025-08-01',20250801,10,'Own','x',?,'valid','x','x',?)""",
                    (sid,career,f's{sid}',f'h{sid}',sequence))
            for entity,career,club,first,last in ((1,1,10,50,50),(2,1,20,100,3),(3,2,10,60,60)):
                conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) "
                             "VALUES(?,?,'team',?,?,?)",(entity,career,str(club),first,last))
            for sid,entity,club,name in ((100,2,20,'Earlier despite larger ID'),(50,1,10,'Earlier club'),
                    (50,2,20,'Previous name'),(3,2,20,'Latest name'),(60,3,10,'Other career')):
                conn.execute("""INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,league_name,raw_json)
                    VALUES(?,?,?,?,'League','{}')""",(sid,entity,club,name))
        self.service = ClubNameService(self.db)

    def test_last_observation_per_club_retains_missing_clubs_and_isolates_careers(self):
        items = self.service.list(1)["items"]
        self.assertEqual([(row["eaTeamId"],row["originalName"]) for row in items],[(10,'Earlier club'),(20,'Latest name')])
        self.assertEqual(self.service.list(2)["items"][0]["originalName"],'Other career')
        self.assertEqual(self.service.list(3),{"items":[],"overrideCount":0})

    def test_earlier_club_alias_remains_editable_resettable_and_source_preserved(self):
        with self.db.connect() as conn:
            original = [tuple(row) for row in conn.execute("SELECT * FROM team_states ORDER BY snapshot_id,ea_team_id")]
        self.service.save(1,{"eaTeamId":10,"displayName":"Custom name","note":"Existing note"})
        self.service.save(2,{"eaTeamId":10,"displayName":"Other custom name"})
        item = self.service.list(1)["items"][0]
        self.assertEqual((item["originalName"],item["displayName"],item["note"],item["overridden"]),
                         ('Earlier club','Custom name','Existing note',True))
        self.assertEqual(self.service.list(1)["overrideCount"],1)
        self.service.delete(1,10)
        restored = self.service.list(1)["items"][0]
        self.assertEqual((restored["displayName"],restored["overridden"],restored["note"]),('Earlier club',False,None))
        self.assertEqual(self.service.list(2)["items"][0]["displayName"],'Other custom name')
        with self.db.connect() as conn:
            self.assertEqual([tuple(row) for row in conn.execute("SELECT * FROM team_states ORDER BY snapshot_id,ea_team_id")],original)

    def test_unknown_club_does_not_create_an_override(self):
        with self.assertRaisesRegex(ValueError,"Club not found"):
            self.service.save(1,{"eaTeamId":99,"displayName":"Unknown"})
        self.assertEqual(self.service.mapping(1),{})


if __name__ == "__main__":
    unittest.main()
