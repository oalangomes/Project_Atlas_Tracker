"""Read-only explanation of captured facts, eligible detail and operational packages."""
from __future__ import annotations

from collections import Counter
import json
import sqlite3
from pathlib import PureWindowsPath, PurePosixPath
from typing import Any

from .metric_evidence import snapshot_fixture_evidence


def _object(raw: Any) -> dict:
    try:
        value = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def capture_diagnostics(conn, career_id: int, snapshot_id: int, *, include_operational: bool = True) -> dict:
    previous_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        if conn.in_transaction:
            return _capture_diagnostics(conn, career_id, snapshot_id, include_operational=include_operational)
        conn.execute("SAVEPOINT atlas_capture_diagnostics")
        try:
            return _capture_diagnostics(conn, career_id, snapshot_id, include_operational=include_operational)
        finally:
            conn.execute("RELEASE SAVEPOINT atlas_capture_diagnostics")
    finally:
        conn.row_factory = previous_factory


def _capture_diagnostics(conn, career_id: int, snapshot_id: int, *, include_operational: bool) -> dict:
    row = conn.execute(
        "SELECT id,career_id,career_date,season_index,import_sequence FROM snapshots WHERE id=? AND career_id=?",
        (snapshot_id, career_id)).fetchone()
    if not row:
        raise ValueError("Snapshot does not belong to the selected career")
    snapshot = dict(row)
    observations = {int(row["fixture_id"]): dict(row) for row in conn.execute(
        """SELECT fixture_id,home_score,away_score FROM fixture_observations
           WHERE snapshot_id=? AND managed_team_involved=1 AND is_completed=1""", (snapshot_id,))}
    performances = {str(row["fixture_key"]): dict(row) for row in conn.execute(
        """SELECT fixture_key,COUNT(*) recorded_rows,
                  COUNT(minutes_played) rows_with_minutes,COUNT(rating) rows_with_rating
           FROM player_match_performances WHERE snapshot_id=?
           AND (? OR date IS NULL OR date='' OR date<=?)
           GROUP BY fixture_key""", (snapshot_id, include_operational, snapshot["career_date"]))}
    keys = {int(row["id"]): str(row["fixture_key"]) for row in conn.execute(
        "SELECT id,fixture_key FROM fixtures WHERE career_id=?", (career_id,))}
    fixtures = []
    selected_exports = {}
    for item in snapshot_fixture_evidence(conn, snapshot, exact_cut=not include_operational):
        evidence = item["evidence"]
        source = evidence["source"]
        fixture_id = item["fixtureId"]
        if source.get("exportId") is not None:
            selected_exports[int(source["exportId"])] = evidence["state"]
        fixtures.append({
            "fixtureId": fixture_id, "date": item["date"],
            "homeTeamName": item["homeTeamName"], "awayTeamName": item["awayTeamName"],
            "state": evidence["state"], "reason": evidence["reason"], "source": source,
            "basicResult": {"source": "fixture_observations", "snapshotId": snapshot_id,
                            "homeScore": observations[fixture_id]["home_score"],
                            "awayScore": observations[fixture_id]["away_score"]},
            "recordedPerformances": {"source": "player_match_performances", "snapshotId": snapshot_id,
                                     "recorded_rows": 0, "rows_with_minutes": 0, "rows_with_rating": 0,
                                     **{key: value for key, value in performances.get(keys.get(fixture_id), {}).items()
                                        if key != "fixture_key"}},
            "availableIndicators": [{"teamEaId": team["teamEaId"],
                                     "keys": [metric["key"] for metric in team["indicators"]
                                              if metric["state"] == "available"],
                                     "values": [{key: metric[key] for key in ("key", "value", "unit", "origin", "source")}
                                                for metric in team["indicators"] if metric["state"] == "available"]}
                                    for team in evidence["teams"]],
        })
    report = {"version": "atlas-capture-diagnostics-v1", "careerId": career_id, "snapshotId": snapshot_id,
              "careerDate": snapshot["career_date"], "importSequence": snapshot["import_sequence"],
              "fixtureCount": len(fixtures), "evidenceStates": dict(Counter(item["state"] for item in fixtures)),
              "fixtures": fixtures,
              "limitations": ["Basic result and recorded performances remain available independently of MatchStats",
                              "No linkage, import or recovery is performed by this diagnostic"]}
    if not include_operational:
        return report
    # This operational list describes the current workspace, not a historical fixture universe.
    # Null-career packages are kept explicitly unassigned, never attributed by proximity.
    exports = conn.execute(
        """SELECT id,career_id,fixture_id,snapshot_id,export_status,linkage_status,
                  superseded_by_export_id,pipeline_capture_id,participant_rows,team_rows,imported_at
           FROM match_stat_exports WHERE career_id=? OR career_id IS NULL
           ORDER BY CASE WHEN fixture_id IS NULL AND superseded_by_export_id IS NULL THEN 0 ELSE 1 END,id DESC
           LIMIT 101""", (career_id,)).fetchall()
    packages = []
    for export in exports[:100]:
        state = "superseded" if export["superseded_by_export_id"] is not None else export["linkage_status"]
        packages.append({"exportId": export["id"], "state": state,
                         "careerId": export["career_id"], "fixtureId": export["fixture_id"],
                         "sourceSnapshotId": export["snapshot_id"], "exportStatus": export["export_status"],
                         "linkageStatus": export["linkage_status"], "successorExportId": export["superseded_by_export_id"],
                         "captureId": export["pipeline_capture_id"], "participantRows": export["participant_rows"],
                         "teamRows": export["team_rows"], "importedAt": export["imported_at"],
                         "scope": "linked_career" if export["career_id"] is not None else "workspace_unassigned",
                         "selectedStateAtCutoff": selected_exports.get(export["id"]),
                         "includedDetailedAtCutoff": selected_exports.get(export["id"]) == "complete"})
    failures = []
    for event in conn.execute(
            """SELECT id,occurred_at,code,message,details_json FROM import_events
               WHERE code='match_stats_import_failed' ORDER BY id DESC LIMIT 50"""):
        details = _object(event["details_json"])
        path = str(details.get("path") or "")
        name = (PureWindowsPath(path) if "\\" in path else PurePosixPath(path)).name
        failures.append({"eventId": event["id"], "occurredAt": event["occurred_at"],
                         "code": event["code"], "message": event["message"], "fileName": name or None})
    report["operational"] = {"asOfSnapshot": False,
                             "scope": "current_workspace_unassigned_and_selected_career", "exports": packages,
                             "exportsTruncated": len(exports) > 100, "exportLimit": 100, "failures": failures,
                             "failureLimit": 50}
    report["limitations"].insert(0, "Operational packages and errors are current, not historical sporting totals")
    return report
