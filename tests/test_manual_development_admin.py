"""UX-03: historical maintenance retains imported seasons and existing records."""
from pathlib import Path
import tempfile
import unittest

from atlas.db import Database
from atlas.manual_data import ManualDataService


class ManualDevelopmentAdminTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "admin.sqlite3")
        self.service = ManualDataService(self.db)
        with self.db.transaction() as conn:
            conn.executemany(
                """INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                   VALUES(?,?,?,?,?,?)""",
                [(1,"one","one","One","now","now"),(2,"two","two","Two","now","now")],
            )
            conn.executemany(
                """INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                       career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                       content_hash,import_status,source_path,imported_at,import_sequence)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [(1,1,"s1","1",0,"2025-09-01",20250901,10,"Own","now","h1","valid","test","now",1),
                 (2,2,"s2","1",0,"2030-09-01",20300901,20,"Other","now","h2","valid","test","now",1)],
            )

    def payload(self, **overrides):
        return {"playerEaId":101,"displayName":"Prospect","seasonSelection":"snapshot:0:2025",
                "stage":"custom","effectiveDate":"2025-09-10","overall":62,"potential":84,**overrides}

    def test_imported_seasons_are_available_before_any_manual_season_exists(self):
        before = self.service.overview(1)
        self.assertEqual(before["seasons"], [])
        self.assertEqual(before["developments"], [])
        choices = before["developmentSeasons"]
        self.assertEqual(choices, self.service.player_editor(1,101)["seasons"])
        self.assertEqual([row["selection_value"] for row in choices], ["snapshot:0:2025"])
        self.assertEqual(choices[0]["source_label"], "Imported season")
        # Reading administration does not manufacture an overlay or mutate snapshots.
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM manual_seasons").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0],2)

    def test_existing_development_can_be_updated_and_deleted_without_touching_snapshots(self):
        saved = self.service.save_development(1,self.payload(notes="Existing history"))
        overview = self.service.overview(1)
        row = overview["developments"][0]
        self.assertEqual((row["id"],row["player_ea_id"],row["overall"]),(saved["id"],101,62))
        self.assertEqual(row["notes"],"Existing history")
        choice = overview["developmentSeasons"][0]
        self.assertEqual(choice["selection_value"],f"manual:{saved['manual_season_id']}")
        self.assertTrue(choice["has_snapshots"])
        updated = self.service.save_development(1,self.payload(id=saved["id"],
            seasonSelection=choice["selection_value"],overall=63))
        self.assertEqual(updated["id"],saved["id"])
        self.assertEqual(self.service.player_editor(1,101)["development"][0]["overall"],63)
        self.assertEqual(self.service.overview(2)["developments"],[])
        with self.assertRaisesRegex(ValueError,"not found"):
            self.service.delete_development(2,saved["id"])
        self.service.delete_development(1,saved["id"])
        self.assertEqual(self.service.overview(1)["developments"],[])
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT career_date FROM snapshots WHERE id=1").fetchone()[0],"2025-09-01")

    def test_administration_preserves_manual_only_seasons_and_rejects_unlinked_names(self):
        season = self.service.save_season(1,{"seasonIndex":2,"label":"Legacy season",
            "startYear":2022,"endYear":2023})
        self.service.save_development(1,self.payload(seasonSelection=f"manual:{season['id']}",
            effectiveDate="2022-09-01"))
        overview = self.service.overview(1)
        self.assertEqual([row["start_year"] for row in overview["developmentSeasons"]],[2022,2025])
        self.assertEqual(overview["developments"][0]["season_label"],"Legacy season")
        # A legacy-only player must remain selectable for another point, even
        # when there is no corresponding player_states observation.
        for query in ('Prospect','101'):
            found = self.service.search_players(1,query)
            self.assertEqual(len(found),1)
            self.assertEqual((found[0]["ea_player_id"],found[0]["player_ea_id"],found[0]["source"]),(101,101,"manual"))
        self.assertEqual(self.service.search_players(2,'Prospect'),[])
        with self.assertRaisesRegex(ValueError,"Player ID is missing"):
            self.service.save_development(1,self.payload(playerEaId=None))
        self.assertEqual(len(self.service.overview(1)["developments"]),1)


if __name__ == "__main__":
    unittest.main()
