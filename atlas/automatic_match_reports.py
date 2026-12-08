from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from typing import Any

from .db import Database
from .metric_evidence import COMPLETE_EXPORT_STATUSES

LOGGER = logging.getLogger(__name__)
WAIT_FOR_MATCHSTATS_SECONDS = 30
RETRY_DELAYS = (15, 60)
ACTIVATION_KEY = "automatic_match_reports_activated_at"


def automatic_match_reports_enabled() -> bool:
    return os.environ.get("ATLAS_AUTO_MATCH_ANALYSIS", "").lower() in {"1", "true", "on"}


def activate_automatic_match_reports(database: Database) -> None:
    if automatic_match_reports_enabled():
        with database.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO app_meta(key,value) VALUES(?,?)", (ACTIVATION_KEY, str(int(time.time()))))


def record_completed_matches(conn: sqlite3.Connection, career_id: int, snapshot_id: int) -> None:
    """Record newly confirmed managed fixtures in the snapshot transaction."""
    if not automatic_match_reports_enabled():
        return
    # A career's first snapshot is its baseline. Use sporting order for the
    # previous cut and export time for activation; import_sequence can be resequenced.
    conn.execute(
        """INSERT OR IGNORE INTO automatic_match_reports(career_id,fixture_id,snapshot_id,ready_at)
           SELECT s.career_id, fo.fixture_id, s.id, ?
           FROM snapshots s JOIN fixture_observations fo ON fo.snapshot_id=s.id
           JOIN app_meta activation ON activation.key=?
           JOIN snapshots previous ON previous.id=(
               SELECT p.id FROM snapshots p WHERE p.career_id=s.career_id AND p.id<>s.id
               ORDER BY p.import_sequence DESC,p.id DESC LIMIT 1
           )
           WHERE s.id=? AND s.career_id=? AND s.import_sequence>previous.import_sequence
             AND unixepoch(s.exported_at_utc)>=CAST(activation.value AS INTEGER)
             AND fo.managed_team_involved=1 AND fo.is_completed=1
             AND fo.home_score>=0 AND fo.away_score>=0
             AND (fo.date>=previous.career_date OR EXISTS (
                 SELECT 1 FROM fixture_observations pending WHERE pending.snapshot_id=previous.id
                   AND pending.fixture_id=fo.fixture_id AND pending.is_completed=0
             ))
             AND NOT EXISTS (
                 SELECT 1 FROM snapshots prior JOIN fixture_observations seen
                   ON seen.snapshot_id=prior.id AND seen.fixture_id=fo.fixture_id
                 WHERE prior.career_id=s.career_id AND prior.id<>s.id
                   AND seen.is_completed=1 AND seen.home_score>=0 AND seen.away_score>=0
             )""",
        (time.time() + WAIT_FOR_MATCHSTATS_SECONDS, ACTIVATION_KEY, snapshot_id, career_id),
    )


def record_complete_matchstats(conn: sqlite3.Connection, export_id: int) -> None:
    """Release the first report or its single upgrade inside the linkage transaction."""
    if not automatic_match_reports_enabled():
        return
    statuses = sorted(COMPLETE_EXPORT_STATUSES)
    placeholders = ",".join("?" for _ in statuses)
    conn.execute(
        f"""UPDATE automatic_match_reports AS job
            SET detail_snapshot_id=source.cut_id,
                state=CASE WHEN job.state='running' THEN 'running' ELSE 'queued' END,
                attempts=CASE WHEN job.state='running' THEN job.attempts ELSE 0 END,
                ready_at=?
            FROM (
                SELECT job.career_id,job.fixture_id,
                       CASE WHEN s.import_sequence>origin.import_sequence THEN s.id ELSE origin.id END AS cut_id
                FROM match_stat_exports e JOIN automatic_match_reports job
                  ON job.career_id=e.career_id AND job.fixture_id=e.fixture_id
                JOIN snapshots s ON s.id=e.snapshot_id AND s.career_id=e.career_id
                JOIN snapshots origin ON origin.id=job.snapshot_id AND origin.season_index=s.season_index
                JOIN fixture_observations fo ON fo.snapshot_id=s.id AND fo.fixture_id=e.fixture_id
                WHERE e.id=? AND e.linkage_status='linked' AND e.superseded_by_export_id IS NULL
                  AND e.linkage_method IS NOT 'hub_fixture_verified' AND e.export_status IN ({placeholders})
                  AND fo.managed_team_involved=1 AND fo.is_completed=1
                  AND fo.home_score>=0 AND fo.away_score>=0
            ) source
            WHERE job.career_id=source.career_id AND job.fixture_id=source.fixture_id
              AND job.detail_snapshot_id IS NULL AND job.result_complete=0""",
        (time.time(), export_id, *statuses),
    )


def _job_at_cut(conn: sqlite3.Connection, career_id: int, fixture_id: int, snapshot_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT a.*, selected.import_sequence AS selected_sequence,
                  result.import_sequence AS result_sequence, target.import_sequence AS target_sequence
           FROM automatic_match_reports a
           JOIN snapshots origin ON origin.id=a.snapshot_id
           JOIN snapshots selected ON selected.id=? AND selected.career_id=a.career_id
               AND selected.season_index=origin.season_index AND selected.import_sequence>=origin.import_sequence
           JOIN snapshots target ON target.id=COALESCE(a.detail_snapshot_id,a.snapshot_id)
           LEFT JOIN snapshots result ON result.id=a.result_snapshot_id
           WHERE a.career_id=? AND a.fixture_id=?""",
        (snapshot_id, career_id, fixture_id),
    ).fetchone()


def _published_report(conn: sqlite3.Connection, career_id: int, fixture_id: int, snapshot_id: int,
                      model: str, source_hash: str) -> dict[str, Any] | None:
    from .commission import _report_cache_eligible

    row = conn.execute(
        """SELECT payload_json FROM technical_commission_report_cache
           WHERE career_id=? AND snapshot_id=? AND mode='match' AND scope_key=? AND model=? AND source_hash=?""",
        (career_id, snapshot_id, f"fixture:{fixture_id}", model, source_hash),
    ).fetchone()
    if row and _report_cache_eligible(row["payload_json"], False, expected_mode="match"):
        return json.loads(row["payload_json"])
    return None


def automatic_match_status(conn: sqlite3.Connection, career_id: int, fixture_id: int, snapshot_id: int,
                           known: str = "") -> dict[str, Any]:
    job = _job_at_cut(conn, career_id, fixture_id, snapshot_id)
    if job is None:
        return {"state": "missing"}
    state = job["state"]
    if job["result_sequence"] is not None and job["result_sequence"] <= job["selected_sequence"]:
        published_cut, model, source_hash = job["result_snapshot_id"], job["result_model"], job["result_hash"]
        complete = bool(job["result_complete"])
    else:
        published_cut, model, source_hash = job["snapshot_id"], job["limited_result_model"], job["limited_result_hash"]
        complete = False
    if job["target_sequence"] > job["selected_sequence"]:
        # A later report is terminal for this older view. Keep its own limited
        # report visible without polling a job that belongs to another cut.
        state = "historical" if source_hash else "missing"
    elif state in {"queued", "running"} and not automatic_match_reports_enabled():
        state = "paused"
    elif state == "queued" and job["result_snapshot_id"] is None and job["detail_snapshot_id"] is None \
            and job["attempts"] == 0 and job["ready_at"] > time.time():
        state = "waiting_matchstats"
    status: dict[str, Any] = {"state": state, "complete": complete}
    if model and source_hash:
        revision = f"{published_cut}:{source_hash}:{model}"
        if revision == known:
            status["revision"] = revision
        elif (result := _published_report(conn, career_id, fixture_id, published_cut, model, source_hash)) is not None:
            status.update(revision=revision, result=result, snapshot_id=published_cut)
    return status


def pending_automatic_match_job(conn: sqlite3.Connection, career_id: int, fixture_id: int,
                                snapshot_id: int) -> dict[str, Any] | None:
    if automatic_match_reports_enabled():
        job = _job_at_cut(conn, career_id, fixture_id, snapshot_id)
        if job and snapshot_id == (job["detail_snapshot_id"] or job["snapshot_id"]) and job["state"] in {"queued", "running"}:
            return {"job_id": job["job_id"], "status": job["state"], "automatic": True}
    return None


def automatic_match_job(conn: sqlite3.Connection, career_id: int, job_id: str,
                        snapshot_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT fixture_id FROM automatic_match_reports WHERE career_id=? AND job_id=?",
                       (career_id, job_id)).fetchone()
    if row is None:
        return None
    status = automatic_match_status(conn, career_id, row["fixture_id"], snapshot_id)
    state = status["state"]
    if state in {"waiting_matchstats", "queued", "running"}:
        return {"job_id": job_id, "status": "running", "automatic": True}
    if state in {"ready", "historical"} and status.get("result"):
        return {"job_id": job_id, "status": "done", "result": status["result"]}
    return {"job_id": job_id, "status": "failed"}


class AutomaticMatchReportWorker:
    def __init__(self, database: Database):
        self.database = database
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not automatic_match_reports_enabled() or (self._thread and self._thread.is_alive()):
            return
        # The desktop launcher holds the workspace instance lock. A running
        # claim at startup belongs to the prior instance; its cache publication
        # either committed together with the queue entry or did not commit.
        with self.database.transaction() as conn:
            conn.execute("UPDATE automatic_match_reports SET state='queued', claim_token=NULL WHERE state='running'")
            # A complete export may have been linked while the worker was paused.
            for row in conn.execute(
                """SELECT export.id FROM automatic_match_reports a JOIN match_stat_exports export
                     ON export.fixture_id=a.fixture_id AND export.career_id=a.career_id
                   WHERE a.result_complete=0 AND a.detail_snapshot_id IS NULL AND export.superseded_by_export_id IS NULL
                     AND export.linkage_status='linked' AND export.linkage_method IS NOT 'hub_fixture_verified'"""
            ).fetchall():
                record_complete_matchstats(conn, row["id"])
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="automatic-match-reports", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self.run_once():
                    continue
            except Exception:
                LOGGER.exception("Automatic match report worker failed to process the queue")
            self._stop.wait(2)

    def run_once(self) -> bool:
        from .commission import get_commission_report_for_database

        with self.database.connect() as conn:
            job = conn.execute(
                "SELECT * FROM automatic_match_reports WHERE state='queued' AND ready_at<=? ORDER BY ready_at LIMIT 1",
                (time.time(),),
            ).fetchone()
        if job is None:
            return False
        token = uuid.uuid4().hex
        with self.database.transaction() as conn:
            claim = conn.execute(
                """UPDATE automatic_match_reports SET state='running',claim_token=?
                   WHERE job_id=? AND state='queued' AND detail_snapshot_id IS ?""",
                (token, job["job_id"], job["detail_snapshot_id"]),
            )
            if not claim.rowcount:
                return True
        snapshot_id = job["detail_snapshot_id"] or job["snapshot_id"]

        def publish(conn: sqlite3.Connection, result: dict[str, Any]) -> bool:
            complete = any(fact["id"] == "matchstats" for fact in result.get("fact_catalog", []))
            if not complete and job["detail_snapshot_id"] is not None and job["result_snapshot_id"] is not None:
                # A removed or superseded export must not replace a prior report
                # with a second limited one. Keep waiting for eligible detail.
                conn.execute(
                    """UPDATE automatic_match_reports SET state='ready',detail_snapshot_id=NULL,claim_token=NULL,attempts=0
                       WHERE job_id=? AND claim_token=?""", (job["job_id"], token),
                )
                return False
            # A linked export can become eligible at a newer cut while the model
            # is running. Checking the target here prevents publishing an
            # initial partial report when the complete one can be generated.
            return bool(conn.execute(
                """UPDATE automatic_match_reports SET state='ready', claim_token=NULL, attempts=0,
                          result_snapshot_id=?,result_model=?,result_hash=?,result_complete=?,
                          limited_result_model=COALESCE(?,limited_result_model),
                          limited_result_hash=COALESCE(?,limited_result_hash),
                          detail_snapshot_id=CASE WHEN ? THEN detail_snapshot_id ELSE NULL END
                   WHERE job_id=? AND claim_token=? AND detail_snapshot_id IS ?""",
                (snapshot_id, result["model"], result["source_hash"], int(complete),
                 result["model"] if not complete and snapshot_id == job["snapshot_id"] else None,
                 result["source_hash"] if not complete and snapshot_id == job["snapshot_id"] else None, int(complete),
                 job["job_id"], token, job["detail_snapshot_id"]),
            ).rowcount)

        try:
            result = get_commission_report_for_database(self.database, job["career_id"], snapshot_id, "match",
                                                        fixture_id=job["fixture_id"], _publish=publish)
        except Exception:
            LOGGER.exception("Automatic match report failed for fixture %s", job["fixture_id"])
            result = {}
        if not result.get("available"):
            self._retry(job, token)
        return True

    def _retry(self, job: sqlite3.Row, token: str) -> None:
        with self.database.transaction() as conn:
            current = conn.execute("SELECT detail_snapshot_id FROM automatic_match_reports WHERE job_id=? AND claim_token=?",
                                   (job["job_id"], token)).fetchone()
            if current is None:
                return
            new_detail = current["detail_snapshot_id"] != job["detail_snapshot_id"]
            attempts = job["attempts"]
            state = "queued" if new_detail or attempts < len(RETRY_DELAYS) else "failed"
            delay = RETRY_DELAYS[attempts] if state == "queued" and not new_detail else 0
            conn.execute(
                """UPDATE automatic_match_reports SET state=?, ready_at=?, attempts=?, claim_token=NULL
                   WHERE job_id=? AND claim_token=?""",
                (state, time.time() + delay, 0 if new_detail else attempts + 1, job["job_id"], token),
            )
