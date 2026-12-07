"""Observed performance belongs to its represented club and identified competition."""
import unittest

from atlas.world_simulation import observed_league_row, WorldSimulationService, _names_match


def stat(team,competition,goals=0,name='League'):
    return {'represented_team_ea_id':team,'competition_object_id':competition,
            'competition_name':name,'goals':goals}


class WorldObservedTeamTests(unittest.TestCase):
    def test_old_club_is_not_used_and_exact_competition_wins_over_an_alias(self):
        old=stat(100,700,9);current=stat(200,700,1);other=stat(200,800,7)
        for rows in ([old,other,current],[current,other,old]):
            self.assertIs(observed_league_row(rows,200,700,'League'),current)
        self.assertIsNone(observed_league_row([old,other],200,700,'League'))

    def test_name_fallback_requires_one_current_club_candidate(self):
        one,two=stat(200,700),stat(200,800)
        self.assertIs(observed_league_row([stat(100,800),one],200,None,'League'),one)
        self.assertIsNone(observed_league_row([one,two],200,None,'League'))
        self.assertIsNone(observed_league_row([two,one],200,None,'League'))
        self.assertIsNone(observed_league_row([stat(200,700,name='Other')],200,None,'League'))

    def test_invalid_or_unresolved_team_identity_cannot_borrow_a_club(self):
        for team in (None,0,-1,200.5,'Infinity'):
            self.assertIsNone(observed_league_row([stat(team,700)],team,700,'League'))
            self.assertIsNone(observed_league_row([stat(team,700)],200,700,'League'))

    def test_ambiguous_catalog_ties_have_no_arbitrary_winner(self):
        candidates=[{'competition_object_id':value,'static_competition_id':13,
            'fixture_count':2,'fixture_team_ids':{100,200},'competition_name':'League'} for value in (700,800)]
        for rows in (candidates,list(reversed(candidates))):
            self.assertIsNone(WorldSimulationService._domestic_competition_id(13,'League',rows))
            self.assertIsNone(WorldSimulationService._matching_deeper_competition(13,'League',rows,[100,200]))
        self.assertEqual(WorldSimulationService._domestic_competition_id(13,'League',candidates[:1]),700)
        self.assertEqual(WorldSimulationService._matching_deeper_competition(13,'League',candidates[:1],[100,200])['competition_object_id'],700)

    def test_name_aliases_do_not_match_inside_a_word_or_borrow_a_cup(self):
        for other in ('UEFA Europa League','Mata-mata Lg One','A-League Cup','A-League Playoffs'):
            self.assertFalse(_names_match('A-League',other))
        self.assertTrue(_names_match('A-League','Australia A-League'))
        self.assertTrue(_names_match('EFL League One','England League One'))
        self.assertIsNone(observed_league_row([stat(200,700,name='League Cup')],200,None,'League'))

    def test_same_name_foreign_members_cannot_identify_the_domestic_competition(self):
        other={'competition_object_id':700,'competition_name':'League','fixture_team_ids':{300,400}}
        self.assertIsNone(WorldSimulationService._domestic_competition_id(13,'League',[other],[100,200]))
        local=other | {'competition_object_id':800,'fixture_team_ids':{100}}
        self.assertEqual(WorldSimulationService._domestic_competition_id(13,'League',[other,local],[100,200]),800)

    def test_normalized_playoff_alias_cannot_bypass_the_catalog_phase_guard(self):
        row={'competition_object_id':700,'competition_name':'League One Playoffs',
             'fixture_count':2,'fixture_team_ids':{100,200}}
        self.assertIsNone(WorldSimulationService._domestic_competition_id(13,'League One',[row],[100,200]))
        self.assertIsNone(WorldSimulationService._matching_deeper_competition(13,'League One',[row],[100,200]))
