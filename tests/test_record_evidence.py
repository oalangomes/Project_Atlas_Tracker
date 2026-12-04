"""FUT-04: records require known scores and expose their observed fixtures."""
import unittest

from atlas.server_query_analysis import AnalysisQueryMixin


class RecordEvidenceTests(unittest.TestCase):
    def fixture(self, identifier, home=1, away=0, **overrides):
        return {'fixture_id':identifier,'snapshot_id':identifier*10,'fixture_key':f'f{identifier}',
                'date':f'2025-08-{identifier:02}','home_team_ea_id':10,'away_team_ea_id':20,
                'managed_team_ea_id':10,'home_team_name':'Own','away_team_name':'Rival',
                'home_score':home,'away_score':away,'competition_name':'League',**overrides}

    def records(self, rows):
        return AnalysisQueryMixin._record_catalog(rows,[],[],'Selected season')

    def test_absent_score_is_not_zero_draw_or_clean_sheet(self):
        records = self.records([self.fixture(1,None,None)])
        self.assertEqual(records['matchRecords'],[])
        self.assertEqual(records['streakRecords'],[])
        self.assertEqual(records['scoreCoverage']['eligibleScoreFixtures'],0)
        self.assertEqual(records['scoreCoverage']['excludedFixtures'],1)
        self.assertTrue(any('interrupt streaks' in note for note in records['notes']))

    def test_dated_gap_interrupts_runs_instead_of_stitching_surrounding_wins(self):
        records = self.records([self.fixture(4),self.fixture(2,None,0),self.fixture(1),self.fixture(3)])
        streaks = {row['label']:row for row in records['streakRecords']}
        for label in ('Longest winning streak','Longest unbeaten streak','Longest clean-sheet streak'):
            row = streaks[label]
            self.assertEqual((row['value'],row['start_date'],row['end_date']),(2,'2025-08-03','2025-08-04'))
            self.assertEqual([fixture['fixture_id'] for fixture in row['fixtures']],[3,4])
            self.assertEqual([fixture['observation_snapshot_id'] for fixture in row['fixtures']],[30,40])
            self.assertTrue(all(fixture['score']=='1:0' for fixture in row['fixtures']))
        self.assertEqual(records['scoreCoverage'],{'observedFixtures':4,'eligibleScoreFixtures':3,
                                                 'excludedFixtures':1,'undatedFixtures':0})

    def test_zero_is_known_but_negative_unknown_club_and_unlinked_fixtures_are_excluded(self):
        records = self.records([self.fixture(1,0,0),self.fixture(2,99,0,managed_team_ea_id=30),
            self.fixture(3,-1,0),self.fixture(4,20,None),self.fixture(5,20,0,fixture_id=None)])
        self.assertEqual(records['matchRecords'][0]['value'],'0:0')
        self.assertEqual(records['matchRecords'][0]['fixture_id'],1)
        self.assertEqual(records['matchRecords'][0]['observation_snapshot_id'],10)
        self.assertEqual(records['scoreCoverage']['eligibleScoreFixtures'],1)
        self.assertEqual(records['scoreCoverage']['excludedFixtures'],4)
        self.assertFalse(any(row['label']=='Longest winning streak' for row in records['streakRecords']))

    def test_unknown_date_prevents_chronological_streak_claims(self):
        for day in ('','unknown','2025-99-01'):
            with self.subTest(day=day):
                records = self.records([self.fixture(1),self.fixture(2,date=day),self.fixture(3)])
                self.assertEqual(records['streakRecords'],[])
                self.assertEqual(records['scoreCoverage']['undatedFixtures'],1)
                self.assertTrue(any('chronological streak records are unavailable' in note for note in records['notes']))
                self.assertTrue(records['matchRecords'])  # Known scores still support single-game records.

    def test_away_scores_are_oriented_to_managed_club_and_shootout_is_not_added(self):
        away = self.records([self.fixture(1,1,3,managed_team_ea_id=20)])
        win = next(row for row in away['matchRecords'] if row['label']=='Biggest win')
        self.assertEqual((win['value'],win['opponent']),('3:1','Own'))
        cup = self.records([self.fixture(1,0,0,competition_name='Cup',home_penalties=5,away_penalties=4)])
        self.assertFalse(any(row['label']=='Biggest win' for row in cup['matchRecords']))
        self.assertFalse(any(row['label']=='Longest winning streak' for row in cup['streakRecords']))
        self.assertEqual(cup['streakRecords'][0]['fixtures'][0]['score'],'0:0')


if __name__ == '__main__':
    unittest.main()
