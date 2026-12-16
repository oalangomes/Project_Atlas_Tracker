"""DAD-07 observes registrations and loan relationships without choosing a source winner."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from atlas.registration_audit import audit_player_registrations, registration_markdown
from scripts.audit_player_registrations import main
from tests import test_operational_recovery as recovery


class RegistrationAuditTests(unittest.TestCase):
    def setUp(self):
        self.fixture=recovery.OperationalRecoveryTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.db=self.fixture.db;self.sid=self.fixture.a1.database_snapshot_id;self.career=self.fixture.a1.career_id

    def read(self,players=None,snapshot=None,career=None):
        with self.db.connect() as conn:
            conn.execute('PRAGMA query_only=ON')
            return audit_player_registrations(conn,career or self.career,snapshot or self.sid,players)

    def add_player(self,conn,pid,team=None,rosters=(),contract=None,loan=None,name=None):
        entity=conn.execute("INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(?,'player',?,?,?)",
            (self.career,str(pid),self.sid,self.sid)).lastrowid
        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,raw_json)
            VALUES(?,?,?,?,?,'{}')""",(self.sid,entity,pid,name or f'Player {pid}',team))
        for roster in rosters:
            te=conn.execute("SELECT id FROM entities WHERE career_id=? AND entity_type='team' AND ea_id=?",(self.career,str(roster))).fetchone()
            tid=te[0] if te else conn.execute("INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(?,'team',?,?,?)",
                (self.career,str(roster),self.sid,self.sid)).lastrowid
            conn.execute("INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,team_ea_id,raw_json) VALUES(?,?,?,?,?,'{}')",
                (self.sid,entity,tid,pid,roster))
        if contract is not None:conn.execute("INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,raw_json) VALUES(?,?,?,'{}')",(self.sid,pid,contract))
        if loan is not None:conn.execute("INSERT INTO loan_states(snapshot_id,player_ea_id,parent_team_ea_id,loan_team_ea_id,raw_json) VALUES(?,?,?,?,'{}')",(self.sid,pid,*loan))

    def test_outgoing_and_incoming_loans_preserve_parent_contract_and_playing_club(self):
        with self.db.transaction() as conn:
            self.add_player(conn,101,20,(20,),10,(10,20))
            self.add_player(conn,102,10,(10,),20,(20,10))
        rows={row['playerEaId']:row for row in self.read()['players']}
        self.assertEqual(rows[101]['playerClubId'],20);self.assertEqual(rows[101]['contractClubIds'],[10])
        self.assertEqual(rows[102]['playerClubId'],10);self.assertEqual(rows[102]['contractClubIds'],[20])
        self.assertEqual(rows[101]['alignment'],'matched');self.assertEqual(rows[102]['alignment'],'matched')
        self.assertFalse(rows[101]['managedRosterPlayerClubDisagreement'])
        self.assertEqual(rows[101]['recordedLoans'][0]['loan_team_ea_id'],20)

    def test_same_cut_disagreement_is_visible_without_source_precedence_or_future_repair(self):
        with self.db.transaction() as conn:self.add_player(conn,103,20,(10,),10)
        before=self.read([103]);row=before['players'][0]
        self.assertEqual(row['alignment'],'different');self.assertTrue(row['managedRosterPlayerClubDisagreement'])
        self.assertFalse(row['recordedLoanConnectsDisagreeingTeams'])
        self.assertEqual((row['playerClubId'],row['rosterClubIds'],row['contractClubIds']),(20,[10],[10]))
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO youth_player_states VALUES(?,103,'Later state',99,99,'ST','{}')",(self.fixture.a2.database_snapshot_id,))
        self.assertEqual(self.read([103]),before)

    def test_loan_can_connect_disagreeing_clubs_without_becoming_independent_confirmation(self):
        with self.db.transaction() as conn:self.add_player(conn,104,20,(10,),10,(10,20))
        report=self.read([104]);row=report['players'][0]
        self.assertEqual(row['alignment'],'different');self.assertTrue(row['recordedLoanConnectsDisagreeingTeams'])
        self.assertIn('not independent',report['sourceSemantics']['loanDestination'])

    def test_missing_records_and_zero_club_are_not_inferred_as_free_agent_or_release(self):
        with self.db.transaction() as conn:
            self.add_player(conn,105,None,(10,));self.add_player(conn,106,0,(10,))
            self.add_player(conn,108,20,(0,));self.add_player(conn,109,20,())
        report=self.read([105,106,108,109,999]);self.assertEqual(report['summary']['incomplete'],5)
        rows={row['playerEaId']:row for row in report['players']}
        self.assertIsNone(rows[105]['playerClubId']);self.assertEqual(rows[106]['playerClubId'],0)
        self.assertFalse(rows[999]['playerRecordPresent']);self.assertEqual(rows[999]['rosterClubIds'],[])
        self.assertTrue(all(not row['managedRosterPlayerClubDisagreement'] for row in rows.values()))

    def test_multiple_rosters_exact_large_ids_and_academy_registration_remain_separate(self):
        large=2**62+101
        with self.db.transaction() as conn:
            self.add_player(conn,large,10,(10,999))
            conn.execute("INSERT INTO youth_player_states VALUES(?,?,'Prospect',50,80,'CM','{}')",(self.sid,large))
        row=self.read([large,large])['players'][0]
        self.assertEqual(row['playerEaId'],large);self.assertEqual(row['rosterClubIds'],[10,999])
        self.assertEqual(row['alignment'],'matched');self.assertTrue(row['academyObserved'])
        self.assertNotIn('promotion',row)

    def test_borrowed_transaction_factory_and_database_are_preserved_on_success_and_error(self):
        with self.db.connect() as conn:
            before=list(conn.iterdump());conn.row_factory=None;conn.execute('BEGIN')
            conn.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('unit','info','caller','unit')")
            result=audit_player_registrations(conn,self.career,self.sid)
            self.assertEqual(result['snapshotId'],self.sid);self.assertIsNone(conn.row_factory);self.assertTrue(conn.in_transaction)
            with self.assertRaises(ValueError):audit_player_registrations(conn,self.fixture.b1.career_id,self.sid)
            self.assertIsNone(conn.row_factory);self.assertTrue(conn.in_transaction)
            conn.rollback();self.assertEqual(list(conn.iterdump()),before)
        self.assertEqual(self.read([])['players'],[])
        for ids in ([0],[-1],[True],[1,'2'],[2**63]):
            with self.assertRaises(ValueError):self.read(ids)

    def test_cli_json_markdown_and_source_journal_alias_protection(self):
        target=self.fixture.root/'audit.json'
        base=['audit','--database',str(self.db.path),'--career-id',str(self.career),'--snapshot-id',str(self.sid),'--player-id','7']
        before=self.db.path.read_bytes()
        with patch('sys.argv',base+['--output',str(target)]):self.assertEqual(main(),0)
        report=json.loads(target.read_text(encoding='utf-8'));self.assertEqual(report['snapshotId'],self.sid)
        with patch('sys.argv',base+['--format','markdown','--output',str(target)]):self.assertEqual(main(),0)
        self.assertIn('não é confirmação independente',target.read_text(encoding='utf-8'))
        self.assertEqual(self.db.path.read_bytes(),before)
        protected=[self.db.path,*(Path(str(self.db.path)+suffix) for suffix in ('-wal','-shm','-journal'))]
        alias=self.fixture.root/'alias.sqlite3';os.link(self.db.path,alias);protected.append(alias)
        for output in protected:
            with patch('sys.argv',base+['--output',str(output)]),redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:main()
            self.assertEqual(error.exception.code,2)

    def test_markdown_escapes_names_and_keeps_absence_distinct(self):
        with self.db.transaction() as conn:self.add_player(conn,107,None,(10,),name='<b>Nome|teste\nseguinte</b>')
        text=registration_markdown(self.read([107]));self.assertIn('&lt;b&gt;Nome\\|teste seguinte&lt;/b&gt;',text)
        self.assertNotIn('<b>',text);self.assertIn('Não registrado',text)


if __name__=='__main__':unittest.main()
