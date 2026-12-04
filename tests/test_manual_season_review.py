"""UX-03: administration preserves awards, notes and explicit season ownership."""
from pathlib import Path
import tempfile
import unittest

from atlas.db import Database
from atlas.manual_data import ManualDataService


class ManualSeasonReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'review.sqlite3')
        self.service = ManualDataService(self.db)
        with self.db.transaction() as conn:
            for career in (1,2):
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(?,?,?,'Career','x','x')",(career,f'c{career}',f'f{career}'))
            for sid,career,season,day in ((1,1,0,'2025-08-01'),(2,1,1,'2026-08-01'),(3,2,0,'2025-08-01')):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                    content_hash,import_status,source_path,imported_at,import_sequence)
                    VALUES(?,?,?,'1',?,?,20250801,10,'Own','x',?,'valid','x','x',?)""",
                    (sid,career,f's{sid}',season,day,f'h{sid}',sid))

    def award(self, **overrides):
        return {"seasonIndex":0,"awardKey":"player_of_season","playerEaId":101,
                "displayName":"Prospect","reason":"Legacy choice",**overrides}

    def test_imported_choices_and_gate_are_readable_without_creating_overlays(self):
        overview = self.service.overview(1)
        self.assertEqual(overview['seasons'],[])
        self.assertEqual(overview['seasonAwards'],[])
        self.assertEqual(overview['seasonReports'],[])
        self.assertEqual([(s['selection_value'],s['awardsAllowed']) for s in overview['reportSeasons']],
                         [('snapshot:0:2025',True),('snapshot:1:2026',False)])
        self.assertTrue(all(s['awardsReason'] for s in overview['reportSeasons']))
        self.assertEqual(overview['awardCategories'][-1]['key'],'custom')
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM manual_seasons').fetchone()[0],0)

    def test_award_and_note_edit_keep_selected_season_and_other_career(self):
        saved = self.service.save_season_award(1,self.award())
        season_id = saved['manual_season_id']
        self.service.save_season_report_note(1,{'seasonId':season_id,'summaryNote':'Existing review'})
        self.service.save_season_award(1,self.award(id=saved['id'],seasonId=season_id,reason='Updated reason'))
        overview = self.service.overview(1)
        self.assertEqual([(r['id'],r['reason']) for r in overview['seasonAwards']],[(saved['id'],'Updated reason')])
        self.assertEqual(overview['seasonReports'][0]['summary_note'],'Existing review')
        self.assertEqual(overview['seasonReports'][0]['manual_season_id'],season_id)
        self.assertEqual(self.service.overview(2)['seasonAwards'],[])
        with self.assertRaisesRegex(ValueError,'not found'):
            self.service.delete_season_award(2,saved['id'])
        self.service.delete_season_award(1,saved['id'])
        self.assertEqual(self.service.overview(1)['seasonAwards'],[])
        self.assertEqual(self.service.overview(1)['seasonReports'][0]['summary_note'],'Existing review')

    def test_current_season_stays_locked_and_failed_write_does_not_create_overlay(self):
        with self.assertRaisesRegex(ValueError,'final match'):
            self.service.save_season_award(1,self.award(seasonIndex=1))
        self.assertEqual(self.service.overview(1)['seasons'],[])
        # A review remains editable before season completion.
        self.service.save_season_report_note(1,{'seasonIndex':1,'summaryNote':'Current review'})
        overview = self.service.overview(1)
        self.assertEqual(overview['seasonReports'][0]['summary_note'],'Current review')
        selected = next(s for s in overview['reportSeasons'] if s['season_index']==1)
        self.assertFalse(selected['awardsAllowed'])

    def test_manual_only_and_duplicate_years_preserve_all_legacy_ids(self):
        first = self.service.save_season(1,{'seasonIndex':7,'startYear':2020,'endYear':2021,'label':'Legacy A'})
        second = self.service.save_season(1,{'seasonIndex':8,'startYear':2020,'endYear':2021,'label':'Legacy B'})
        saved = self.service.save_season_award(1,self.award(seasonId=first['id'],awardKey='custom',awardLabel='Old custom prize'))
        self.service.save_season_report_note(1,{'seasonId':second['id'],'summaryNote':'Separate review'})
        overview = self.service.overview(1)
        choices = {s['id']:s for s in overview['reportSeasons'] if s.get('id')}
        self.assertEqual(set(choices),{first['id'],second['id']})
        self.assertEqual(overview['seasonAwards'][0]['manual_season_id'],first['id'])
        self.assertEqual(overview['seasonAwards'][0]['id'],saved['id'])
        self.assertEqual(overview['seasonReports'][0]['manual_season_id'],second['id'])
        with self.assertRaisesRegex(ValueError,'not found'):
            self.service.save_season_report_note(2,{'seasonId':first['id'],'summaryNote':'Wrong career'})


if __name__ == '__main__':
    unittest.main()
