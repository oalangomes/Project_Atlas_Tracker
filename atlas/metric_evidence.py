"""Shared, snapshot-scoped evidence contract for match indicators.

Values remain in their source tables. This module describes eligibility,
coverage and provenance at query time, so later imports cannot rewrite an
earlier snapshot's view of a fixture.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

from .fc26_save_comparison import (
    SHOOTING_DEFENDING_FALLBACK_METRICS, fixture_save_stat_sources,
    save_shooting_defending_fallback_enabled,
)
from .fc26_save_possession import (
    PASS_METRICS, PASS_RATE_METRICS, SOURCE as POSSESSION_SOURCE,
    snapshot_save_passes, snapshot_save_possession,
)
from .positions import trusted_actual_position


EVIDENCE_VERSION = "atlas-match-evidence-v1"
COMPLETE_EXPORT_STATUSES = frozenset({
    "complete_participant_export",
    "participant_export_complete_with_unresolved_nonparticipant",
})
METRICS = (
    ("npk_expected_goals", "NPK-xG", "goals", "direct", None, ()),
    ("expected_goals_derived", "Team xG", "goals", "derived",
     "NPK-xG + 0.7 × opponent penalties committed", ("npk_expected_goals", "opponent.penalties_committed")),
    ("expected_assists", "xA", "assists", "direct", None, ()),
    ("shots", "Shots", "shots", "direct", None, ()),
    ("shots_on_target", "Shots on target", "shots", "direct", None, ()),
    ("key_passes", "Key passes", "passes", "direct", None, ()),
    ("tracker_completed_through_passes_including_lobbed", "Completed through passes", "passes", "direct", None, ()),
    ("passes", "Passes", "passes", "direct", None, ()),
    ("passes_completed", "Completed passes", "passes", "direct", None, ()),
)


def saved_possession_pct(record: Mapping[str, Any] | None, team_id: int | None) -> int | None:
    if record and team_id is not None:
        for side in ("home", "away"):
            if record[f"{side}TeamEaId"] == team_id:
                return record[f"{side}Pct"]
    return None


def possession_summary(values: Iterable[int | None]) -> dict[str, Any]:
    percentages = list(values)
    known = [value for value in percentages if value is not None]
    return {"status": "available" if known else "unavailable", "source": POSSESSION_SOURCE,
            "averagePct": round(sum(known) / len(known), 2) if known else None,
            "coveredMatches": len(known), "totalMatches": len(percentages)}


def export_is_usable(export: Mapping[str, Any] | None) -> bool:
    return bool(export and export.get("linkage_status") == "linked"
                and export.get("export_status") in COMPLETE_EXPORT_STATUSES
                and (export.get("superseded_by_export_id") is None or export.get("asOfEligible")))


def fixture_evidence(snapshot: Mapping[str, Any], fixture_id: int,
                     detailed: Mapping[str, Any] | None = None,
                     performances: list[dict[str, Any]] | None = None,
                     candidate: Mapping[str, Any] | None = None,
                     event_date: str | None = None,
                     save_possession: Mapping[str, Any] | None = None,
                     save_passes: Mapping[str, Any] | None = None,
                     save_shooting_defending: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Describe the selected fixture; candidate may be partial or unlinked."""
    available = bool(detailed and detailed.get("available"))
    export_status = (detailed or {}).get("status") or (candidate or {}).get("export_status")
    linkage_status = (detailed or {}).get("linkageStatus") or (candidate or {}).get("linkage_status")
    if available:
        state, reason = "complete", None
    elif candidate:
        if export_status not in COMPLETE_EXPORT_STATUSES:
            state, reason = "partial", "export_incomplete"
        elif linkage_status != "linked":
            state, reason = "unlinked", "export_not_linked"
        else:
            state, reason = "partial", "missing_team_rows"
    else:
        state, reason = "absent", "no_eligible_matchstats_export"
    source_snapshot_id = (detailed or {}).get("snapshotId") or (candidate or {}).get("snapshot_id")
    export_id = (detailed or {}).get("exportId") or (candidate or {}).get("id")
    source = {"kind": "fc26_matchstats", "exportId": export_id,
              "sourceSnapshotId": source_snapshot_id, "exportStatus": export_status,
              "linkageStatus": linkage_status,
              "importedAt": (detailed or {}).get("importedAt") or (candidate or {}).get("imported_at"),
              "captureId": (detailed or {}).get("captureId") or (candidate or {}).get("pipeline_capture_id")}
    teams = []
    for team in (detailed or {}).get("teams", []) if available else []:
        stats = team.get("stats") or {}
        indicators = []
        for key, label, unit, origin, formula, inputs in METRICS:
            value = stats.get(key)
            indicators.append({
                "key": key, "label": label, "unit": unit, "value": value,
                "state": "available" if value is not None else "absent",
                "origin": origin if value is not None else "unavailable",
                "reason": None if value is not None else (
                    "missing_penalty_context" if key == "expected_goals_derived"
                    and stats.get("npk_expected_goals") is not None else "not_exported"),
                "formula": formula, "inputs": list(inputs), "source": source,
            })
        teams.append({"teamIndex": team.get("teamIndex"), "teamEaId": team.get("teamEaId"),
                      "indicators": indicators})
    save_match = save_possession or save_passes or save_shooting_defending
    if save_match:
        save_source = (save_match.get("source") or
                       {key: save_match[key] for key in ("kind", "sourceSnapshotId", "mxifSha256")})
        passing_source = {**save_source, "readerRevision": save_passes["readerRevision"]} if save_passes else None
        teams_by_id = {team["teamEaId"]: team for team in teams}
        for index, side in enumerate(("home", "away")):
            team_id = save_match[f"{side}TeamEaId"]
            team = teams_by_id.get(team_id)
            if team is None:
                team = {"teamIndex": index, "teamEaId": team_id, "indicators": []}
                teams.append(team)
            fields = []
            possession = saved_possession_pct(save_possession, team_id)
            if possession is not None:
                fields.append(("possession_pct", "Ball possession", "%", possession, save_source))
            passing = (save_passes or {}).get(side, {})
            fields.extend((key, label, "passes", passing[key], passing_source)
                          for key, label in PASS_METRICS if key in passing)
            if save_shooting_defending:
                stats = save_shooting_defending[side]
                fields.extend((key, label, unit, stats[key], save_shooting_defending["source"])
                              for key, label, unit in SHOOTING_DEFENDING_FALLBACK_METRICS if key in stats)
            for key, label, unit, value, field_source in fields:
                team["indicators"].append({
                    "key": key, "label": label, "unit": unit, "value": value,
                    "state": "available", "origin": "direct", "reason": None,
                    "formula": None, "inputs": [], "source": field_source,
                })
            for key, label, completed, attempted in PASS_RATE_METRICS:
                if key in passing:
                    team["indicators"].append({
                        "key": key, "label": label, "unit": "%", "value": passing[key],
                        "state": "available", "origin": "derived", "reason": None,
                        "formula": "100 × completed ÷ attempted", "inputs": [completed, attempted],
                        "source": passing_source,
                    })
    positions = []
    for player in performances or []:
        raw_observed = player.get("observedPosition") or player.get("actual_position")
        origin = player.get("observedPositionSource") or player.get("actual_position_source")
        observed = trusted_actual_position(raw_observed, origin)
        backfill = player.get("observedPositionBackfill")
        positions.append({
            "playerEaId": player.get("player_ea_id"),
            "observed": observed or None, "natural": player.get("primary_position"),
            "state": "observed" if observed else "absent",
            "origin": origin if observed else "no_trusted_match_position",
            "sourceSnapshotId": ((backfill or {}).get("snapshotId") if backfill else snapshot.get("id"))
                                if observed else None,
            "backfilledFromEarlierSnapshot": bool(backfill),
        })
    return {
        "version": EVIDENCE_VERSION,
        "careerId": snapshot.get("career_id"), "snapshotId": snapshot.get("id"),
        "seasonIndex": snapshot.get("season_index"), "fixtureId": fixture_id,
        "period": "fixture", "eventDate": event_date,
        "selectedSnapshotCareerDate": snapshot.get("career_date"),
        "state": state, "reason": reason,
        "source": source, "teams": teams, "positions": positions,
    }


def snapshot_fixture_evidence(conn: Any, snapshot: Mapping[str, Any], *,
                              exact_cut: bool = False) -> list[dict[str, Any]]:
    """One bounded query for every completed managed fixture in a snapshot."""
    fixture_scope = """AND fo.date=date(fo.date,'+0 days') AND fo.date<=:day AND EXISTS (
        SELECT 1 FROM fixtures f WHERE f.id=fo.fixture_id AND f.career_id=:career)""" if exact_cut else ""
    source_scope = """AND (source.import_sequence,source.id)<=(:sequence,:snapshot)
        AND source.career_date<=:day""" if exact_cut else ""
    successor_scope = """OR (successor_snapshot.import_sequence,successor_snapshot.id)>(:sequence,:snapshot)
        OR successor_snapshot.career_date>:day""" if exact_cut else ""
    rows = conn.execute(
        f"""SELECT fo.fixture_id,fo.date,fo.home_team_name,fo.away_team_name,
                  e.id export_id,e.snapshot_id source_snapshot_id,e.export_status,
                  e.linkage_status,e.superseded_by_export_id,e.imported_at,e.pipeline_capture_id,
                  t.team_index,t.team_ea_id,t.stats_json
           FROM fixture_observations fo
           LEFT JOIN match_stat_exports e ON e.id=(
               SELECT candidate.id FROM match_stat_exports candidate
               JOIN snapshots source ON source.id=candidate.snapshot_id
               WHERE candidate.fixture_id=fo.fixture_id AND candidate.career_id=:career
                 AND source.career_id=:career AND source.season_index=:season
                 AND source.import_sequence<=:sequence
                 {source_scope}
                 AND (candidate.superseded_by_export_id IS NULL OR EXISTS (
                     SELECT 1 FROM match_stat_exports successor
                     JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                     WHERE successor.id=candidate.superseded_by_export_id
                       AND (successor_snapshot.import_sequence>:sequence {successor_scope})))
               ORDER BY CASE WHEN candidate.linkage_status='linked' AND candidate.export_status IN
                    ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
                    THEN 0 ELSE 1 END,
                    source.import_sequence DESC,candidate.id DESC LIMIT 1)
           LEFT JOIN match_team_detailed_stats t ON t.export_id=e.id
           WHERE fo.snapshot_id=:snapshot AND fo.managed_team_involved=1 AND fo.is_completed=1
             {fixture_scope}
           ORDER BY fo.date,fo.fixture_id,t.team_index""",
        {"career": snapshot["career_id"], "season": snapshot["season_index"], "sequence": snapshot["import_sequence"],
         "snapshot": snapshot["id"], "day": snapshot["career_date"] if exact_cut else None},
    ).fetchall()
    by_fixture: dict[int, dict[str, Any]] = {}
    for row in rows:
        fixture_id = int(row["fixture_id"])
        item = by_fixture.setdefault(fixture_id, {
            "fixtureId": fixture_id, "date": row["date"],
            "homeTeamName": row["home_team_name"], "awayTeamName": row["away_team_name"],
            "candidate": None, "teams": [],
        })
        if row["export_id"] is not None:
            item["candidate"] = {"id": row["export_id"], "snapshot_id": row["source_snapshot_id"],
                                 "export_status": row["export_status"], "linkage_status": row["linkage_status"],
                                 "superseded_by_export_id": row["superseded_by_export_id"],
                                 "asOfEligible": True,
                                 "imported_at": row["imported_at"], "pipeline_capture_id": row["pipeline_capture_id"]}
        if row["team_index"] is not None:
            try:
                stats = json.loads(row["stats_json"] or "{}")
            except (TypeError, ValueError):
                stats = {}
            item["teams"].append({"teamIndex": row["team_index"], "teamEaId": row["team_ea_id"],
                                  "stats": stats if isinstance(stats, dict) else {}})
    result = []
    save_possession = snapshot_save_possession(conn, snapshot)
    save_passes = snapshot_save_passes(conn, snapshot)
    include_fallback = save_shooting_defending_fallback_enabled()
    if exact_cut and (save_possession or save_passes or include_fallback):
        eligible_save_snapshots = {row[0] for row in conn.execute("""SELECT id FROM snapshots
            WHERE career_id=? AND season_index=? AND (import_sequence,id)<=(?,?) AND career_date<=?""",
            (snapshot["career_id"], snapshot["season_index"], snapshot["import_sequence"],
             snapshot["id"], snapshot["career_date"]))}
        save_possession = {key: row for key, row in save_possession.items() if row["sourceSnapshotId"] in eligible_save_snapshots}
        save_passes = {key: row for key, row in save_passes.items() if row["sourceSnapshotId"] in eligible_save_snapshots}
    for item in by_fixture.values():
        candidate = item.pop("candidate")
        teams = item.pop("teams")
        if export_is_usable(candidate) and len(teams) == 2:
            from .match_stats import _add_team_expected_goals_from_opponent_penalty
            _add_team_expected_goals_from_opponent_penalty(teams[0]["stats"], teams[1]["stats"])
            _add_team_expected_goals_from_opponent_penalty(teams[1]["stats"], teams[0]["stats"])
            detailed = {"available": True, "exportId": candidate["id"],
                        "snapshotId": candidate["snapshot_id"], "status": candidate["export_status"],
                        "linkageStatus": candidate["linkage_status"],
                        "importedAt": candidate["imported_at"], "captureId": candidate["pipeline_capture_id"],
                        "teams": teams}
        else:
            detailed = None
        # Use the same two-team availability gate as detailed_match_teams.
        fallback = (fixture_save_stat_sources(conn, snapshot, item["fixtureId"], detailed)
                    .get("saveShootingDefendingFallback")) if include_fallback else None
        if exact_cut and fallback and fallback["source"]["sourceSnapshotId"] not in eligible_save_snapshots:
            fallback = None
        item["evidence"] = fixture_evidence(snapshot, item["fixtureId"], detailed, candidate=candidate,
                                            event_date=item["date"],
                                            save_possession=save_possession.get(item["fixtureId"]),
                                            save_passes=save_passes.get(item["fixtureId"]),
                                            save_shooting_defending=fallback)
        result.append(item)
    return result
