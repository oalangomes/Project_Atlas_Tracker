from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .media_utils import competition_name_key, season_start_from_date
from .automatic_match_reports import automatic_match_reports_enabled
from .fixture_identity import observed_fixture_metadata
from .match_stats import reconstruct_match_stats, detailed_match
from .match_lineups import match_lineup_phases, save_match_formation_estimates
from .goalkeeper_metrics import fixture_goalkeepers
from .fc26_save_comparison import fixture_save_stat_sources
from .fc26_save_participation import fixture_save_participation
from .pre_match_selection import fixture_calendar_source, selection_evidence, suggest_lineup
from .fc26_save_possession import fixture_save_player_passes, snapshot_save_passes, snapshot_save_possession
from .metric_evidence import fixture_evidence, snapshot_fixture_evidence
from .positions import trusted_actual_position
from .server_utils import (
    age_on_date, aggregate_standings, annotate_knockout_progress, as_int, clean_raw,
    competition_format_info, contract_role_label, fixture_group_value, parse_fc_date,
    parse_raw, rows_to_dicts, subtract_months, youth_potential_range,
)


def historical_observed_positions(conn: sqlite3.Connection, snapshot: sqlite3.Row,
                                  fixture_key: str) -> dict[int, dict[str, Any]]:
    """Recover trusted in-match positions from earlier snapshots of this fixture.

    The exporter stamps the position actually used in a match (including
    substitutes) via career_playerlastmatchhistory only in the snapshot taken
    right after that match. Later snapshots re-export the rating history alone,
    so the line-up slot disappears for substitutes. The most recent snapshot
    still holding a trusted position for this fixture is therefore the most
    faithful record, and later snapshots never override it.
    """

    result: dict[int, dict[str, Any]] = {}
    selected_sequence = snapshot["import_sequence"]
    selected_id = int(snapshot["id"])
    career_id = snapshot["career_id"]
    if selected_sequence is None:
        # An ID is not a substitute for a missing canonical import sequence.
        return result
    eligibility = ("s.career_id=? AND s.import_sequence IS NOT NULL "
                   "AND (s.import_sequence < ? "
                   "OR (s.import_sequence = ? AND s.id < ?))")
    params: tuple[Any, ...] = (career_id, selected_sequence, selected_sequence, selected_id)
    rows = conn.execute(
        f"""SELECT pmp.player_ea_id,pmp.actual_position,pmp.actual_position_source,pmp.snapshot_id,s.import_sequence
             FROM player_match_performances pmp JOIN snapshots s ON s.id=pmp.snapshot_id
            WHERE {eligibility} AND pmp.fixture_key=? AND COALESCE(pmp.actual_position,'')<>''
            ORDER BY s.import_sequence DESC, s.id DESC""",
        (*params, fixture_key),
    ).fetchall()
    for row in rows:
        position = trusted_actual_position(row["actual_position"], row["actual_position_source"])
        if not position:
            continue
        player_id = as_int(row["player_ea_id"])
        if player_id is None or player_id in result:
            continue
        result[player_id] = {
            "position": position,
            "source": str(row["actual_position_source"]),
            "snapshot_id": int(row["snapshot_id"]),
            "import_sequence": row["import_sequence"],
        }
    return result


def apply_historical_observed_positions(rows: list[dict[str, Any]],
                                        trusted: dict[int, dict[str, Any]]) -> int:
    """Fill missing observed positions without overwriting a present one."""

    filled = 0
    for item in rows:
        player_id = as_int(item.get("player_ea_id"))
        if player_id is None or str(item.get("actual_position") or "").strip():
            continue
        trusted_row = trusted.get(player_id)
        if not trusted_row:
            continue
        item["actual_position"] = trusted_row["position"]
        item["actual_position_source"] = trusted_row["source"]
        item["observedPositionBackfill"] = {
            "snapshotId": trusted_row["snapshot_id"],
            "importSequence": trusted_row["import_sequence"],
        }
        filled += 1
    return filled


def pre_match_history(conn: sqlite3.Connection, snapshot: sqlite3.Row, fixture: sqlite3.Row) -> dict[str, Any]:
    """List results that can be opened in the selected calendar, in home/away order."""
    home, away = fixture["home_team_ea_id"], fixture["away_team_ea_id"]
    managed = snapshot["managed_team_ea_id"]
    is_managed_match = managed is not None and managed in (home, away)
    team = managed if is_managed_match else home
    opponent = away if team == home else home
    calendar_source = fixture_calendar_source(conn)
    results = conn.execute(
        f"""SELECT fo.fixture_id,fo.date,fo.competition_name,fo.home_team_name,fo.away_team_name,
                  fo.home_score,fo.away_score,fo.home_penalties,fo.away_penalties,
                  f.home_team_ea_id,f.away_team_ea_id
           FROM {calendar_source} fo JOIN fixtures f ON f.id=fo.fixture_id
           WHERE fo.snapshot_id=? AND f.career_id=? AND fo.fixture_id<>? AND fo.is_completed=1
             AND fo.home_score IS NOT NULL AND fo.away_score IS NOT NULL
             AND fo.date<>'' AND fo.date<? AND fo.date<=?
             AND (f.home_team_ea_id IN (?,?) OR f.away_team_ea_id IN (?,?))
           ORDER BY fo.date DESC,fo.time DESC,fo.fixture_id DESC""",
        (snapshot["id"], snapshot["career_id"], fixture["fixture_id"], fixture["date"],
         snapshot["career_date"], home, away, home, away),
    ).fetchall()
    pair = {home, away}
    meetings = [dict(row) for row in results if None not in pair and {row["home_team_ea_id"], row["away_team_ea_id"]} == pair]
    def form(club_id: int | None) -> list[dict[str, Any]]:
        if club_id is None:
            return []
        return [dict(row) for row in results if club_id in (row["home_team_ea_id"], row["away_team_ea_id"])][:5]

    history: dict[str, Any] = {"meetings": meetings, "recent": form(team), "opponentRecent": form(opponent)}
    if is_managed_match:
        history["savedSquad"] = rows_to_dicts(conn.execute(
            """SELECT r.teamsheet_slot_raw,r.player_ea_id ea_player_id,p.display_name
               FROM roster_states r
               LEFT JOIN player_states p ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id
               WHERE r.snapshot_id=? AND r.team_ea_id=? ORDER BY r.player_ea_id""",
            (snapshot["id"], managed),
        ).fetchall())
    return history


class MatchQueryMixin:
    def _matches(self, snapshot_id: int) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            snap = self._snapshot(conn, snapshot_id)
            rows = self._fixture_rows(conn, snapshot_id, managed_only=True)
            per_comp = conn.execute(
                """SELECT f.competition_object_id,fo.competition_name,
                          COUNT(*) total,SUM(CASE WHEN fo.is_completed=1 THEN 1 ELSE 0 END) completed
                   FROM current_fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                   WHERE fo.snapshot_id=? AND fo.managed_team_involved=1
                   GROUP BY f.competition_object_id,fo.competition_name ORDER BY fo.competition_name""",
                (snapshot_id,),
            ).fetchall()
            evidence_by_fixture = {item["fixtureId"]: item["evidence"]
                                   for item in snapshot_fixture_evidence(conn, dict(snap))}
        season_start = self._season_start(snap)
        rows = self._enrich_fixtures(rows, season_start, snapshot_id)
        for item in rows:
            item["detailedStatsAvailable"] = (
                item.get("result_source") == "fc26_hub"
                or evidence_by_fixture.get(int(item.get("fixture_id") or 0), {}).get("state") == "complete"
            )
        completed = [row for row in rows if row.get("is_completed")]
        upcoming = [row for row in rows if not row.get("is_completed")]
        competition_items = rows_to_dicts(per_comp)
        for item in competition_items:
            competition_id = as_int(item.get("competition_object_id"))
            if competition_id is not None:
                item["identity"] = self.state.media.competition_identity(competition_id, snapshot_id=snapshot_id, competition_name=item.get("competition_name"))
        return {
            "snapshot": dict(snap),
            "matches": rows,
            "completed": completed,
            "upcoming": upcoming,
            "competitions": competition_items,
        }

    def _match_detail(self, snapshot_id: int, fixture_id: int) -> dict[str, Any]:
        with self.state.database.connect() as conn:
            snap = self._snapshot(conn, snapshot_id)
            row = conn.execute(
                """SELECT fo.*,f.id fixture_id,f.home_team_ea_id,f.away_team_ea_id,
                          f.competition_object_id
                   FROM current_fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                   WHERE fo.snapshot_id=? AND f.id=?""",
                (snapshot_id, fixture_id),
            ).fetchone()
            if not row:
                raise ValueError("Match not found in the selected snapshot.")
            row = dict(row)
            row.update(observed_fixture_metadata(parse_raw(row.get("raw_json"))))
            pre_match = pre_match_history(conn, snap, row) if not row["is_completed"] else None
            if pre_match is not None and "savedSquad" in pre_match and row["date"] and row["date"] >= snap["career_date"]:
                squad, selection_context = selection_evidence(conn, snap, row)
                pre_match["selectionContext"] = selection_context
                pre_match["suggestedLineup"] = suggest_lineup(squad, selection_context)
            save_possession = snapshot_save_possession(conn, dict(snap), fixture_id).get(fixture_id)
            save_passes = snapshot_save_passes(conn, dict(snap), fixture_id).get(fixture_id)
            player_save_passes = fixture_save_player_passes(conn, dict(snap), fixture_id)
            participation = fixture_save_participation(conn, snap, fixture_id)
            performances = conn.execute(
                """SELECT pmp.*,ps.overall,ps.potential,ps.primary_position,rs.jersey_number,
                          ps.team_ea_id,ps.team_name
                   FROM player_match_performances pmp
                   LEFT JOIN player_states ps ON ps.snapshot_id=pmp.snapshot_id AND ps.ea_player_id=pmp.player_ea_id
                   LEFT JOIN roster_states rs ON rs.snapshot_id=pmp.snapshot_id AND rs.player_ea_id=pmp.player_ea_id
                   WHERE pmp.snapshot_id=? AND pmp.fixture_key=?
                   ORDER BY pmp.rating DESC,pmp.minutes_played DESC,pmp.display_name""",
                (snapshot_id, row["fixture_key"]),
            ).fetchall()
            competition = conn.execute(
                "SELECT * FROM competition_states WHERE snapshot_id=? AND competition_object_id=?",
                (snapshot_id, row["competition_object_id"]),
            ).fetchone()
            history = conn.execute(
                """SELECT s.id snapshot_id,s.career_date,s.import_sequence,fo.is_completed,
                          fo.home_score,fo.away_score,fo.home_penalties,fo.away_penalties
                   FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
                   WHERE s.career_id=? AND fo.fixture_key=?
                     AND (s.import_sequence<? OR (s.import_sequence=? AND s.id<=?))
                   ORDER BY s.import_sequence,s.id""",
                (snap["career_id"], row["fixture_key"], snap["import_sequence"],
                 snap["import_sequence"], snap["id"]),
            ).fetchall()
            reconstructed = reconstruct_match_stats(conn, snapshot_id).get(str(row["fixture_key"] or ""), {})
            detailed = detailed_match(conn, fixture_id, career_id=int(snap["career_id"]),
                                      as_of_import_sequence=int(snap["import_sequence"]),
                                      season_index=int(snap["season_index"]),
                                      include_partial_recovery=True) if row["is_completed"] else None
            prior_context = None
            if detailed and row["managed_team_involved"] and snap["managed_team_ea_id"] is not None:
                from .commission import _prior_match_context
                prior_context = _prior_match_context(conn, snap["career_id"], snap, fixture_id,
                                                     snap["managed_team_ea_id"], row["date"])
            save_stat_sources = fixture_save_stat_sources(conn, snap, fixture_id, detailed)
            fallback = save_stat_sources.get("saveShootingDefendingFallback")
            fallback_players = fallback.pop("players") if fallback else {}
            lineup_phases = (match_lineup_phases(conn, detailed, fixture_id)
                             if detailed and not detailed.get("partialRecovery") else None)
            candidate_row = conn.execute(
                """SELECT e.* FROM match_stat_exports e JOIN snapshots source ON source.id=e.snapshot_id
                   WHERE e.fixture_id=? AND e.career_id=? AND source.career_id=?
                     AND source.season_index=? AND source.import_sequence<=?
                     AND (e.superseded_by_export_id IS NULL OR EXISTS (
                         SELECT 1 FROM match_stat_exports successor
                         JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                         WHERE successor.id=e.superseded_by_export_id
                           AND successor_snapshot.import_sequence>?))
                   ORDER BY source.import_sequence DESC,e.id DESC LIMIT 1""",
                (fixture_id, snap["career_id"], snap["career_id"], snap["season_index"],
                 snap["import_sequence"], snap["import_sequence"]),
            ).fetchone()
            if row["fixture_key"]:
                historical_observed = historical_observed_positions(conn, snap, row["fixture_key"])
            else:
                historical_observed = {}
        if lineup_phases:
            expected = len(lineup_phases["teams"])
            with self.state.database.connect() as conn:
                saved = conn.execute(
                    "SELECT COUNT(*) FROM match_formation_estimates "
                    "WHERE source_export_id=? AND model_id=? AND validity='active'",
                    (lineup_phases["sourceExportId"], lineup_phases["modelId"]),
                ).fetchone()[0]
            if saved < expected:
                with self.state.database.transaction() as conn:
                    save_match_formation_estimates(conn, lineup_phases)
        season_start = self._season_start(snap)
        match_item = dict(row)
        self._enrich_fixtures([match_item], season_start, snapshot_id)
        home_identity = self.state.media.team_identity(int(row["home_team_ea_id"]), season_start=season_start) if row["home_team_ea_id"] is not None else None
        away_identity = self.state.media.team_identity(int(row["away_team_ea_id"]), season_start=season_start) if row["away_team_ea_id"] is not None else None
        stadium_id = row["stadium_ea_id"]
        stadium_source = "fixture"
        stadium = self.state.media.stadium_by_id(stadium_id) if stadium_id is not None else None
        if stadium is None and home_identity and home_identity.get("stadiums"):
            stadium = home_identity["stadiums"][0]
            stadium_source = "home_team_fallback"
        raw_base_performances = rows_to_dicts(performances)

        # FC26's career_playermatchratinghistory can retain duplicate rows for the
        # same footballer/date. The snapshot exporter preserves that raw table for
        # auditability, but a match view must never render one footballer twice.
        # Keep the strongest row per player and merge any missing fields from the
        # duplicate so legacy snapshots are repaired at query time as well.
        def performance_quality(item: dict[str, Any]) -> tuple[int, int, int, float]:
            actual = 1 if str(item.get("actual_position") or "").strip() else 0
            joined = 1 if str(item.get("join_status") or "") in {"joined_by_date", "resolved", "detailed_export"} else 0
            minutes = as_int(item.get("minutes_played")) or 0
            try:
                rating = float(item.get("rating")) if item.get("rating") not in (None, "") else -1.0
            except (TypeError, ValueError):
                rating = -1.0
            return actual, joined, minutes, rating

        base_by_player: dict[int, dict[str, Any]] = {}
        for candidate in raw_base_performances:
            player_id = as_int(candidate.get("player_ea_id"))
            if player_id is None:
                continue
            current = base_by_player.get(player_id)
            if current is None:
                base_by_player[player_id] = candidate
                continue
            preferred, alternate = (candidate, current) if performance_quality(candidate) > performance_quality(current) else (current, candidate)
            merged = dict(preferred)
            for key, value in alternate.items():
                if merged.get(key) in (None, "") and value not in (None, ""):
                    merged[key] = value
            base_by_player[player_id] = merged
        base_performances = list(base_by_player.values())
        suppressed_snapshot_duplicates = max(0, len(raw_base_performances) - len(base_performances))
        historical_backfill_count = apply_historical_observed_positions(base_performances, historical_observed)

        detailed_by_player = {int(item.get("playerEaId")): item for item in (detailed or {}).get("players", []) if item.get("playerEaId") is not None}
        detailed_team_ids = {int(item.get("teamIndex")): as_int(item.get("teamEaId")) for item in (detailed or {}).get("teams", []) if item.get("teamIndex") is not None}
        existing_ids = {as_int(item.get("player_ea_id")) for item in base_performances}
        for player_id, detail in detailed_by_player.items():
            if player_id in existing_ids:
                continue
            stats = detail.get("stats") or {}
            team_index = as_int(detail.get("teamIndex"))
            base_performances.append({
                "player_ea_id": player_id,
                "display_name": detail.get("displayName") or f"Player {player_id}",
                "primary_position": detail.get("primaryPosition"),
                "actual_position": detail.get("primaryPosition"),
                "team_ea_id": detail.get("teamEaId"),
                "match_team_ea_id": detailed_team_ids.get(team_index) if team_index is not None else None,
                "match_team_index": team_index,
                "minutes_played": stats.get("minutes_played"),
                "rating": stats.get("game_rating"),
                "join_status": "detailed_export",
            })
        performance_items = self._enrich_players(base_performances)
        home_team_id = as_int(row["home_team_ea_id"]); away_team_id = as_int(row["away_team_ea_id"])
        managed_team_id = as_int(dict(snap).get("managed_team_ea_id"))
        for item in performance_items:
            player_id = as_int(item.get("player_ea_id")) or -1
            event = reconstructed.get(player_id)
            if event:
                item["reconstructedStats"] = event
            detail = detailed_by_player.get(player_id)
            if detail:
                item["detailedStats"] = detail.get("stats") or {}
                team_index = as_int(detail.get("teamIndex"))
                item["match_team_index"] = team_index
                item["match_team_ea_id"] = detailed_team_ids.get(team_index) if team_index is not None else None
            else:
                # player_states identifies the club at the snapshot, which can change after this fixture.
                item["match_team_ea_id"] = None
                item["match_team_index"] = None
            observed_team = item.get("match_team_ea_id") if detail else None
            if not detail and item.get("join_status") == "joined_by_date" and (as_int(item.get("minutes_played")) or 0) > 0:
                observed_team = managed_team_id
            passing = player_save_passes.get(player_id)
            player_state = participation["players"].get(str(player_id)) if participation and observed_team == participation["teamEaId"] else None
            saved_stats = fallback_players.get(str(player_id))
            if passing and observed_team == passing["teamEaId"]:
                item["savePasses"] = passing
            if player_state:
                item["saveParticipation"] = {**player_state, "source": participation["source"]}
            if saved_stats and observed_team == saved_stats["teamEaId"]:
                item["saveShootingDefending"] = {**saved_stats["stats"], "source": fallback["source"]}
            if not detail and ("savePasses" in item or player_state or "saveShootingDefending" in item):
                item["match_team_ea_id"] = observed_team
                item["match_team_index"] = 0 if observed_team == home_team_id else 1
        if detailed:
            observed_positions = {}
            for item in performance_items:
                position = trusted_actual_position(item.get("actual_position"), item.get("actual_position_source"))
                player_id = as_int(item.get("player_ea_id"))
                if position and player_id is not None:
                    observed_positions[player_id] = {"position": position, "source": item["actual_position_source"]}
            detailed["goalkeeperEvidence"] = fixture_goalkeepers(
                detailed["teams"], detailed["players"], observed_positions=observed_positions)
        capabilities = parse_raw(snap["capabilities_json"])
        capabilities["reconstructedMatchStats"] = bool(reconstructed)
        capabilities["detailedPlayerMatchStats"] = bool(detailed)
        diary_service = getattr(self.state, "diary", None)
        diary = diary_service.get(int(snap["career_id"]), fixture_id, snapshot_id) if diary_service else None
        return {
            "snapshot": dict(snap),
            "coachDiary": diary,
            "automaticMatchAnalysis": automatic_match_reports_enabled(),
            "priorMatchContext": prior_context,
            "preMatch": pre_match,
            "match": match_item,
            "performances": performance_items,
            "performanceDiagnostics": {
                "suppressedSnapshotDuplicates": suppressed_snapshot_duplicates,
                "historicalObservedPositionsBackfilled": historical_backfill_count,
            },
            "competition": clean_raw(competition),
            "competitionIdentity": self.state.media.competition_identity(int(row["competition_object_id"]), snapshot_id=snapshot_id, competition_name=match_item.get("competition_name")) if row["competition_object_id"] is not None else None,
            "homeIdentity": home_identity,
            "awayIdentity": away_identity,
            "stadium": stadium,
            "stadiumSource": stadium_source if stadium else None,
            "history": rows_to_dicts(history),
            "capabilities": capabilities,
            "reconstruction": {
                "available": bool(reconstructed),
                "sourceLabel": "Aus aufeinanderfolgenden Snapshots rekonstruiert" if reconstructed else "Cannot be reconstructed reliably",
            },
            "detailedStats": detailed or {"available": False, "modelId": "atlas-fc26-match-stats-v1"},
            "savePossession": save_possession,
            "savePasses": save_passes,
            "saveParticipationTeamId": participation["teamEaId"] if participation else None,
            **save_stat_sources,
            "lineupPhases": lineup_phases,
            "evidence": fixture_evidence(dict(snap), fixture_id, detailed, performance_items,
                                         dict(candidate_row) if candidate_row else None,
                                         event_date=row["date"] if "date" in row.keys() else None,
                                         save_possession=save_possession, save_passes=save_passes,
                                         save_shooting_defending=fallback),
        }
