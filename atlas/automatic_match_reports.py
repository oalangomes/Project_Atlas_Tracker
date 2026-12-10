from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from typing import Any

from .db import ClosingConnection, Database
from .metric_evidence import COMPLETE_EXPORT_STATUSES

LOGGER = logging.getLogger(__name__)
WAIT_FOR_MATCHSTATS_SECONDS = 60
RETRY_DELAYS = (15, 60)
# A short provider outage can outlast the inference retry budget.
PROVIDER_RETRY_DELAYS = (15, 60, 120, 300)
NON_RETRYABLE_FAILURES = {"model_not_installed", "provider_configuration", "evidence_unavailable"}
ACTIVATION_KEY = "automatic_match_reports_activated_at"
LOCAL_MODEL_KEY = "automatic_match_reports_local_model"


def automatic_match_reports_enabled() -> bool:
    return os.environ.get("ATLAS_AUTO_MATCH_ANALYSIS", "").lower() in {"1", "true", "on"}


def activate_automatic_match_reports(database: Database, *, local_model: str | None = None,
                                     fixture_id: int | None = None) -> None:
    with database.connect() as conn:
        saved_model = conn.execute("SELECT value FROM app_meta WHERE key=?", (LOCAL_MODEL_KEY,)).fetchone()
    if local_model or (saved_model and "ATLAS_AUTO_MATCH_ANALYSIS" not in os.environ):
        os.environ["ATLAS_AUTO_MATCH_ANALYSIS"] = "1"
    if not automatic_match_reports_enabled():
        return
    previous_failure = None
    with database.transaction() as conn:
        if local_model:
            if local_model.lower().endswith((":cloud", "-cloud")):
                raise ValueError("The automatic local model cannot be an Ollama cloud model.")
            conn.execute("INSERT INTO app_meta(key,value) VALUES(?,?) ON CONFLICT(key) "
                         "DO UPDATE SET value=excluded.value", (LOCAL_MODEL_KEY, local_model))
        conn.execute("INSERT OR IGNORE INTO app_meta(key,value) VALUES(?,?)", (ACTIVATION_KEY, str(int(time.time()))))
        if fixture_id is not None:
            linked = conn.execute(
                """SELECT e.id, a.job_id, a.attempts, a.state
                   FROM match_stat_exports e JOIN snapshots s ON s.id=e.snapshot_id
                   LEFT JOIN automatic_match_reports a ON a.career_id=e.career_id AND a.fixture_id=e.fixture_id
                   WHERE e.fixture_id=? AND e.linkage_status='linked' AND e.superseded_by_export_id IS NULL
                   ORDER BY s.import_sequence DESC,e.id DESC LIMIT 1""", (fixture_id,),
            ).fetchone()
            if linked is None or not record_complete_matchstats(conn, linked["id"], enqueue_existing=True):
                raise ValueError("The selected fixture has no eligible complete MatchStats export.")
            if linked["state"] == "failed":
                previous_failure = linked["job_id"], linked["attempts"]
    if previous_failure:
        LOGGER.info("automatic_report_requeued job=%s fixture=%s previous_attempts=%s",
                    previous_failure[0], fixture_id, previous_failure[1])


def record_completed_matches(conn: ClosingConnection, career_id: int, snapshot_id: int) -> None:
    """Record newly confirmed managed fixtures in the snapshot transaction."""
    if not automatic_match_reports_enabled():
        return
    # A career's first snapshot is its baseline. Use sporting order for the
    # previous cut and export time for activation; import_sequence can be resequenced.
    insert = conn.execute(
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
    if insert.rowcount:
        conn.automatic_reports_changed = True


def record_complete_matchstats(conn: ClosingConnection, export_id: int, *, enqueue_existing: bool = False) -> bool:
    """Release complete evidence and queue verified live Hub matches."""
    if not automatic_match_reports_enabled():
        return False
    source = conn.execute(
        """SELECT e.career_id,e.fixture_id,e.snapshot_id,e.linkage_method,e.imported_at,
                  s.import_sequence,s.season_index,fo.result_source
           FROM match_stat_exports e JOIN snapshots s ON s.id=e.snapshot_id AND s.career_id=e.career_id
           JOIN current_fixture_observations fo ON fo.snapshot_id=s.id AND fo.fixture_id=e.fixture_id
           WHERE e.id=? AND e.linkage_status='linked' AND e.superseded_by_export_id IS NULL
             AND e.export_status IN (?,?) AND fo.managed_team_involved=1 AND fo.is_completed=1
             AND fo.home_score>=0 AND fo.away_score>=0 AND (
               (fo.result_source IS NULL AND e.linkage_method IS NOT 'hub_fixture_verified')
               OR (fo.result_source='fc26_hub' AND e.linkage_method='hub_fixture_verified' AND EXISTS (
                 SELECT 1 FROM hub_match_results h WHERE h.snapshot_id=s.id AND h.fixture_id=e.fixture_id
                   AND h.capture_id=e.pipeline_capture_id
               ))
             )""", (export_id, *sorted(COMPLETE_EXPORT_STATUSES)),
    ).fetchone()
    if source is None:
        return False
    now = time.time()
    if enqueue_existing or source["result_source"] == "fc26_hub":
        insert = conn.execute(
            """INSERT OR IGNORE INTO automatic_match_reports
               (career_id,fixture_id,snapshot_id,detail_snapshot_id,ready_at)
               SELECT ?,?,?,?,? WHERE ? OR EXISTS (
                  SELECT 1 FROM app_meta WHERE key=? AND unixepoch(?)>=CAST(value AS INTEGER)
               )""", (source["career_id"], source["fixture_id"], source["snapshot_id"], source["snapshot_id"], now,
                       enqueue_existing, ACTIVATION_KEY, source["imported_at"]),
        )
        if insert.rowcount:
            conn.automatic_reports_changed = True
    job = conn.execute(
        """SELECT a.*,s.import_sequence AS origin_sequence,s.season_index AS origin_season,
                  target.import_sequence AS detail_sequence
           FROM automatic_match_reports a JOIN snapshots s ON s.id=a.snapshot_id
           LEFT JOIN snapshots target ON target.id=a.detail_snapshot_id
           WHERE a.career_id=? AND a.fixture_id=?""", (source["career_id"], source["fixture_id"]),
    ).fetchone()
    if job and not job["result_complete"] and source["season_index"] == job["origin_season"]:
        if job["detail_sequence"] is None or source["import_sequence"] > job["detail_sequence"] or (
            enqueue_existing and job["state"] == "failed"
        ):
            cut = source["snapshot_id"] if source["import_sequence"] > job["origin_sequence"] else job["snapshot_id"]
            update = conn.execute(
                """UPDATE automatic_match_reports SET detail_snapshot_id=?,
                      state=CASE WHEN state='running' THEN 'running' ELSE 'queued' END,
                      attempts=CASE WHEN state='running' THEN attempts ELSE 0 END, ready_at=?
                   WHERE job_id=?""", (cut, now, job["job_id"]),
            )
            if update.rowcount:
                conn.automatic_reports_changed = True
    return job is not None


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
        # The live Hub view expires when a newer full cut arrives. Reuse its
        # report only at a cut that still proves the same completed result.
        if conn.execute(
            """SELECT 1 FROM hub_match_results hub WHERE hub.snapshot_id=? AND hub.fixture_id=?
               AND NOT EXISTS (
                   SELECT 1 FROM current_fixture_observations observed
                   WHERE observed.snapshot_id=? AND observed.fixture_id=hub.fixture_id AND observed.is_completed=1
                   AND observed.home_score=hub.home_score AND observed.away_score=hub.away_score
                   AND observed.home_penalties IS hub.home_penalties AND observed.away_penalties IS hub.away_penalties
               )""", (published_cut, fixture_id, snapshot_id),
        ).fetchone():
            return {"state": "missing"}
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
        self._wake = database.automatic_reports_wake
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
                   WHERE a.result_complete=0 AND export.superseded_by_export_id IS NULL
                     AND export.linkage_status='linked'"""
            ).fetchall():
                record_complete_matchstats(conn, row["id"])
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="automatic-match-reports", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.notify()
        if self._thread:
            self._thread.join(timeout=2)

    def notify(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                if self.run_once():
                    continue
                with self.database.connect() as conn:
                    ready_at = conn.execute(
                        "SELECT MIN(ready_at) FROM automatic_match_reports WHERE state='queued'"
                    ).fetchone()[0]
                delay = max(0, ready_at - time.time()) if ready_at is not None else None
            except Exception:
                LOGGER.exception("Automatic match report worker failed to process the queue")
                delay = 2
            if not self._stop.is_set():
                self._wake.wait(delay)

    def run_once(self) -> bool:
        from .commission import get_commission_report_for_database

        with self.database.connect() as conn:
            job = conn.execute(
                """SELECT a.*, (SELECT pipeline_capture_id FROM match_stat_exports
                         WHERE career_id=a.career_id AND fixture_id=a.fixture_id
                           AND snapshot_id=COALESCE(a.detail_snapshot_id,a.snapshot_id) AND linkage_status='linked'
                           AND superseded_by_export_id IS NULL ORDER BY id DESC LIMIT 1) AS capture_id
                   FROM automatic_match_reports a WHERE state='queued' AND ready_at<=? ORDER BY ready_at LIMIT 1""",
                (time.time(),),
            ).fetchone()
            local_model = conn.execute("SELECT value FROM app_meta WHERE key=?", (LOCAL_MODEL_KEY,)).fetchone()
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
        requested_model = local_model["value"] if local_model else None
        correlation = (job["job_id"], job["career_id"], job["fixture_id"], snapshot_id,
                       job["capture_id"], job["attempts"] + 1)
        started = time.monotonic()
        LOGGER.info("automatic_report_started job=%s career=%s fixture=%s snapshot=%s capture=%s attempt=%s "
                    "requested_model=%s ready_wait_s=%.3f", *correlation, requested_model,
                    max(0, time.time() - job["ready_at"]))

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
                                                        fixture_id=job["fixture_id"], _publish=publish,
                                                        _local_model=requested_model)
        except ValueError:
            LOGGER.exception("Automatic match evidence unavailable for job %s", job["job_id"])
            result = {"reason": "evidence_unavailable"}
        except Exception:
            LOGGER.exception("Automatic match report failed for job %s", job["job_id"])
            result = {"reason": "processing_failed"}
        duration = time.monotonic() - started
        if not result.get("available"):
            reason = result.get("reason") or "generation_failed"
            state, delay = self._retry(job, token, reason)
            LOGGER.warning("automatic_report_unsuccessful job=%s career=%s fixture=%s snapshot=%s capture=%s attempt=%s "
                           "reason=%s state=%s retry_s=%s duration_s=%.3f revision=%s provider=%s model=%s",
                           *correlation, reason, state, delay, duration, result.get("source_hash"),
                           result.get("provider"), result.get("model"))
        else:
            LOGGER.info("automatic_report_published job=%s career=%s fixture=%s snapshot=%s capture=%s attempt=%s "
                        "duration_s=%.3f revision=%s provider=%s model=%s cached=%s",
                        *correlation, duration, result.get("source_hash"), result.get("provider"), result.get("model"),
                        result.get("cached"))
        return True

    def _retry(self, job: sqlite3.Row, token: str, reason: str) -> tuple[str, int]:
        with self.database.transaction() as conn:
            current = conn.execute("SELECT detail_snapshot_id FROM automatic_match_reports WHERE job_id=? AND claim_token=?",
                                   (job["job_id"], token)).fetchone()
            if current is None:
                return "claim_released", 0
            new_detail = current["detail_snapshot_id"] != job["detail_snapshot_id"]
            attempts = job["attempts"]
            delays = PROVIDER_RETRY_DELAYS if reason == "provider_unavailable" else RETRY_DELAYS
            retry = reason not in NON_RETRYABLE_FAILURES and attempts < len(delays)
            state = "queued" if new_detail or retry else "failed"
            delay = delays[attempts] if retry and not new_detail else 0
            conn.execute(
                """UPDATE automatic_match_reports SET state=?, ready_at=?, attempts=?, claim_token=NULL
                   WHERE job_id=? AND claim_token=?""",
                (state, time.time() + delay, 0 if new_detail else attempts + 1, job["job_id"], token),
            )
        return state, delay
