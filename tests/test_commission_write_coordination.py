"""Replay metadata waits for reset; executor/provider work never runs here."""
from contextlib import contextmanager
import json
import threading
import unittest
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.commission import (REPORT_VERSION, _ensure_replay_schema,
                              _run_retroactive_commission_reports_guarded,
                              start_retroactive_commission_reports)
from tests import test_operational_recovery as recovery_tests


class CommissionWriteCoordinationTests(unittest.TestCase):
    def setUp(self):
        self.fixture=recovery_tests.OperationalRecoveryTests();self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.db=self.fixture.db
        with self.db.transaction() as conn:
            cursor=conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,'controlled-match',10,20)",
                                (self.fixture.a1.career_id,))
            self.match_id=cursor.lastrowid
            for sid in (self.fixture.a1.database_snapshot_id,self.fixture.a2.database_snapshot_id):
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                    managed_team_involved,is_completed,raw_json) VALUES(?,?,'controlled-match','2026-01-01',1,1,'{}')""",
                    (sid,self.match_id))

    def during_reset(self, operation):
        reset=CareerResetService(self.db)
        mutate,guard=reset._mutate_copy,self.db.write_guard
        entered,release,attempted,completed=(threading.Event() for _ in range(4))
        errors,responses=[],[]

        def hold(*args,**kwargs):
            entered.set()
            if not release.wait(10):raise TimeoutError('reset barrier')
            return mutate(*args,**kwargs)

        @contextmanager
        def observed_guard():
            if threading.current_thread().name=='ops02-commission':attempted.set()
            with guard():yield

        def run_reset():
            try:reset.reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            except Exception as exc:errors.append(exc)

        def run_operation():
            try:
                responses.append(operation());completed.set()
            except Exception as exc:errors.append(exc)

        with patch.object(reset,'_mutate_copy',side_effect=hold), \
             patch.object(self.db,'write_guard',side_effect=observed_guard):
            reset_thread=threading.Thread(target=run_reset,daemon=True)
            operation_thread=threading.Thread(target=run_operation,name='ops02-commission',daemon=True)
            reset_thread.start()
            try:
                self.assertTrue(entered.wait(10))
                operation_thread.start()
                self.assertTrue(attempted.wait(10))
                self.assertFalse(completed.is_set())
            finally:
                release.set();reset_thread.join(10)
                if operation_thread.ident is not None:operation_thread.join(10)
            self.assertFalse(reset_thread.is_alive())
            self.assertFalse(operation_thread.is_alive())
        self.assertEqual(errors,[])
        self.assertTrue(completed.is_set())
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertIsNotNone(conn.execute('SELECT 1 FROM snapshots WHERE id=?',
                                             (self.fixture.b1.database_snapshot_id,)).fetchone())
        return responses[0]

    def seed_retained_run(self):
        with self.db.transaction() as conn:
            _ensure_replay_schema(conn)
            conn.execute("""INSERT INTO technical_commission_replay_runs
                (job_id,career_id,season_index,snapshot_id,model,language,report_version,status,total_tasks,failed,completed_tasks)
                VALUES('retained',?,1,?,'unit-model','pt-BR',?,'failed',1,1,1)""",
                (self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id,REPORT_VERSION))
            conn.execute("""INSERT INTO technical_commission_replay_tasks
                (job_id,sequence,snapshot_id,import_sequence,season_index,event_date,fixture_id,stage,mode,label,status,attempts,error)
                VALUES('retained',1,?,1,1,'2026-01-01',?,'match','match','controlled','failed',2,'prior failure')""",
                (self.fixture.a1.database_snapshot_id,self.match_id))

    def enqueue(self):
        return start_retroactive_commission_reports(self.db,self.fixture.a1.career_id,1,'unit-model','pt-BR')

    def test_new_job_waits_for_reset_and_is_committed_at_the_retained_snapshot_before_submission(self):
        def submitted(worker,database,career_id,job_id,*args):
            with database.connect() as conn:
                row=conn.execute('SELECT snapshot_id,status,total_tasks FROM technical_commission_replay_runs WHERE job_id=?',
                                 (job_id,)).fetchone()
                self.assertEqual(tuple(row),(self.fixture.a1.database_snapshot_id,'queued',2))
                tasks=conn.execute('SELECT snapshot_id,fixture_id FROM technical_commission_replay_tasks WHERE job_id=? ORDER BY sequence',
                                   (job_id,)).fetchall()
                self.assertEqual([tuple(task) for task in tasks],[(self.fixture.a1.database_snapshot_id,self.match_id)]*2)
        with patch('atlas.commission._REPORT_EXECUTOR.submit',side_effect=submitted) as submit:
            response=self.during_reset(self.enqueue)
            self.assertEqual(response['status'],'queued')
            self.assertEqual(response['deduplicated'],'false')
            submit.assert_called_once()
            repeated=self.enqueue()
            self.assertEqual((repeated['job_id'],repeated['deduplicated']),(response['job_id'],'true'))
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_replay_runs').fetchone()[0],1)

    def test_resumed_retained_job_waits_for_reset_without_losing_its_new_status(self):
        self.seed_retained_run()
        with patch('atlas.commission._REPORT_EXECUTOR.submit') as submit:
            response=self.during_reset(self.enqueue)
            self.assertEqual((response['job_id'],response['deduplicated']),('retained','true'))
            submit.assert_called_once()
        with self.db.connect() as conn:
            self.assertEqual(tuple(conn.execute("SELECT status,failed,completed_tasks FROM technical_commission_replay_runs WHERE job_id='retained'").fetchone()),('queued',0,0))
            self.assertEqual(tuple(conn.execute("SELECT status,attempts,error FROM technical_commission_replay_tasks WHERE job_id='retained'").fetchone()),('pending',0,None))

    def test_worker_failure_metadata_waits_for_reset_without_executing_a_report(self):
        self.seed_retained_run()
        with patch('atlas.commission.run_retroactive_commission_reports',side_effect=RuntimeError('controlled failure')) as work:
            result=self.during_reset(lambda:_run_retroactive_commission_reports_guarded(
                self.db,self.fixture.a1.career_id,'retained','pt-BR','unit-model'))
            self.assertIsNone(result)
            work.assert_called_once()
        with self.db.connect() as conn:
            row=conn.execute("SELECT status,errors_json FROM technical_commission_replay_runs WHERE job_id='retained'").fetchone()
            self.assertEqual(row['status'],'failed')
            self.assertEqual(json.loads(row['errors_json']),[{'stage':'worker','message':'RuntimeError: controlled failure'}])

    def test_failure_metadata_cannot_modify_a_job_from_another_career(self):
        self.seed_retained_run()
        with self.db.connect() as conn:before=list(conn.iterdump())
        with patch('atlas.commission.run_retroactive_commission_reports',side_effect=ValueError('Historical report task not found for this career.')):
            _run_retroactive_commission_reports_guarded(
                self.db,self.fixture.b1.career_id,'retained','pt-BR','unit-model')
        with self.db.connect() as conn:self.assertEqual(list(conn.iterdump()),before)
