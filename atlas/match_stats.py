from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from .media_utils import season_start_from_date
from .metric_evidence import COMPLETE_EXPORT_STATUSES
from .report_rates import FOUNDATION, SAVE_PASS_FIELDS, rate_record
from .server_utils import as_int


MODEL_ID = "atlas-match-stat-reconstruction-v1"

COUNT_FIELDS = (
    "appearances",
    "man_of_the_match",
    "goals",
    "assists",
    "yellow_cards",
    "second_yellow_cards",
    "red_cards",
    "saves",
    "goals_conceded",
    "clean_sheets",
)


def _season_snapshots(conn: sqlite3.Connection, snapshot_id: int) -> list[sqlite3.Row]:
    current = conn.execute(
        "SELECT id,career_id,career_date,import_sequence,managed_team_ea_id FROM snapshots WHERE id=?",
        (snapshot_id,),
    ).fetchone()
    if not current:
        return []
    season = season_start_from_date(str(current["career_date"] or ""))
    rows = conn.execute(
        "SELECT id,career_id,career_date,import_sequence,managed_team_ea_id FROM snapshots "
        "WHERE career_id=? AND import_sequence<=? ORDER BY import_sequence",
        (current["career_id"], current["import_sequence"]),
    ).fetchall()
    return [row for row in rows if season_start_from_date(str(row["career_date"] or "")) == season]


def _new_completed_fixture(
    conn: sqlite3.Connection, previous_snapshot_id: int, current_snapshot_id: int,
) -> sqlite3.Row | None:
    rows = conn.execute(
        "SELECT f.fixture_key,f.id fixture_id,f.competition_object_id,fo.date,fo.competition_name "
        "FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id "
        "WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1 "
        "AND NOT EXISTS(SELECT 1 FROM fixture_observations old "
        "WHERE old.snapshot_id=? AND old.fixture_id=fo.fixture_id AND old.is_completed=1)",
        (current_snapshot_id, previous_snapshot_id),
    ).fetchall()
    # Snapshot deltas are only attributable when exactly one managed match became
    # complete. Missing exports are deliberately reported as unknown, never guessed.
    return rows[0] if len(rows) == 1 else None


def _competition_totals(
    conn: sqlite3.Connection, snapshot_id: int, team_id: int, competition_id: int | None,
) -> dict[int, dict[str, int]]:
    if competition_id is None:
        return {}
    columns = ",".join(f"COALESCE({field},0) {field}" for field in COUNT_FIELDS)
    rows = conn.execute(
        f"SELECT player_ea_id,{columns} FROM season_stat_states "
        "WHERE snapshot_id=? AND represented_team_ea_id=? AND competition_object_id=?",
        (snapshot_id, team_id, competition_id),
    ).fetchall()
    result: dict[int, dict[str, int]] = {}
    for row in rows:
        result[int(row["player_ea_id"])] = {field: as_int(row[field]) or 0 for field in COUNT_FIELDS}
    return result


def reconstruct_match_stats(
    conn: sqlite3.Connection, snapshot_id: int, *, player_id: int | None = None,
) -> dict[str, dict[int, dict[str, Any]]]:
    """Reconstruct managed-team match counts from consecutive cumulative snapshots.

    FC exposes these statistics cumulatively per player, competition and season. The
    auto-exporter normally creates one snapshot after each completed managed match.
    We only attribute a delta when one—and exactly one—new completed fixture exists.
    """

    snapshots = _season_snapshots(conn, snapshot_id)
    reconstructed: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for previous, current in zip(snapshots, snapshots[1:]):
        previous_team = as_int(previous["managed_team_ea_id"])
        current_team = as_int(current["managed_team_ea_id"])
        if current_team is None or previous_team != current_team:
            continue
        fixture = _new_completed_fixture(conn, int(previous["id"]), int(current["id"]))
        if not fixture or not fixture["fixture_key"]:
            continue
        competition_id = as_int(fixture["competition_object_id"])
        before = _competition_totals(conn, int(previous["id"]), current_team, competition_id)
        after = _competition_totals(conn, int(current["id"]), current_team, competition_id)
        participant_rows = conn.execute(
            "SELECT player_ea_id,rating,minutes_played,actual_position FROM player_match_performances "
            "WHERE snapshot_id=? AND fixture_key=?",
            (current["id"], fixture["fixture_key"]),
        ).fetchall()
        participants = {int(row["player_ea_id"]): row for row in participant_rows}
        candidate_ids = set(participants) | set(after)
        if player_id is not None:
            candidate_ids &= {int(player_id)}
        rows_for_fixture: dict[int, dict[str, Any]] = {}
        invalid_fixture = False
        for candidate_id in candidate_ids:
            current_values = after.get(candidate_id, {})
            previous_values = before.get(candidate_id, {})
            delta = {
                field: int(current_values.get(field, 0)) - int(previous_values.get(field, 0))
                for field in COUNT_FIELDS
            }
            if any(value < 0 for value in delta.values()) or delta["appearances"] > 1:
                invalid_fixture = True
                break
            performance = participants.get(candidate_id)
            if performance is None and not any(delta.values()):
                continue
            shots_on_target_faced = delta["saves"] + delta["goals_conceded"]
            rows_for_fixture[candidate_id] = {
                "modelId": MODEL_ID,
                "source": "consecutive_snapshot_delta",
                "sourceLabel": "Aus aufeinanderfolgenden Snapshots rekonstruiert",
                "confidence": 1.0,
                "snapshotId": int(current["id"]),
                "fixtureId": as_int(fixture["fixture_id"]),
                "fixtureKey": str(fixture["fixture_key"]),
                "date": fixture["date"],
                "competitionObjectId": competition_id,
                "competitionName": fixture["competition_name"],
                "playerEaId": candidate_id,
                "rating": float(performance["rating"]) if performance and performance["rating"] is not None else None,
                "minutesPlayed": as_int(performance["minutes_played"]) if performance else None,
                "actualPosition": performance["actual_position"] if performance else None,
                **delta,
                "shots_on_target_faced": shots_on_target_faced,
                "save_percentage": (
                    round(delta["saves"] / shots_on_target_faced, 4)
                    if shots_on_target_faced > 0 else None
                ),
            }
        if not invalid_fixture:
            reconstructed[str(fixture["fixture_key"])] = rows_for_fixture
    return dict(reconstructed)


def reconstructed_player_matches(
    conn: sqlite3.Connection, snapshot_id: int, player_id: int,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for rows in reconstruct_match_stats(conn, snapshot_id, player_id=player_id).values():
        item = rows.get(int(player_id))
        if item:
            result.append(item)
    return sorted(result, key=lambda item: (str(item.get("date") or ""), str(item.get("fixtureKey") or "")), reverse=True)

# ---------------------------------------------------------------------------
# FC26 detailed match-stat integration (validated v0.41 wide export)
# ---------------------------------------------------------------------------
DETAILED_MODEL_ID = "atlas-fc26-match-stats-v2"

# Keep the FC26 wide-file order for both the importer and the recovery writer.
_DETAIL_METADATA_FIELDS = (
    "snapshot_id", "tracker_capture_id", "trigger", "team_index", "array_index",
    "selector_signed", "player_id", "player_name", "binding_source", "tracker_participant",
)
_RATE_FIELDS = (
    "pass_accuracy_pct_derived", "dribble_success_pct_derived", "cross_success_pct_derived",
    "stand_tackle_success_pct_derived", "slide_tackle_success_pct_derived",
    "offense_duel_success_pct_derived", "defense_duel_success_pct_derived",
    "aerial_duel_success_pct_derived", "save_success_pct_derived",
)
_WIDE_COUNTERS = (
    "npk_goals", "own_goals", "assists", "secondary_assist", "yellow_card_events", "red_dismissals",
    "minutes_played", "shots", "shots_on_target", "pk_goals", "passes", "passes_completed",
    "fouls_committed", "saves", "tackles", "interceptions", "goals_conceded", "offsides",
    "dribbles", "dribbles_completed", "fouls_won", "shootout_goals", "blocks", "clearances",
    "fk_goals", "crosses_attempted", "crosses_delivered", "crosses_blocked", "punches", "dives_at_feet",
    "stand_tackles", "slide_tackles", "key_passes", "penalties_committed", "skillmove_beats",
    "possession_won", "possession_lost", "shots_against", "penalty_saves", "shootout_saves",
    "stand_tackles_won", "slide_tackles_won", "penalties_won", "beaten_by_opponent",
    "beaten_in_defensive_third", "beaten_in_box", "saving_shots_on_target", "shootout_goals_conceded",
    "penalty_goals_conceded", "passes_intercepted", "nutmegs", "knock_ons", "shots_blocked",
    "offside_passes", "tackled_by_opponent", "beat_with_pass", "offense_duels_attempted",
    "offense_duels_won", "defense_duels_attempted", "defense_duels_won", "aerial_duels_attempted",
    "aerial_duels_won", "passes_under_pressure", "passes_completed_under_pressure", "offsides_caused",
    "corners_won", "assists_from_shots", "assists_from_dummy", "save_punch_to_clearance", "saving_crosses",
    "npk_expected_goals", "expected_assists",
    "tracker_completed_through_passes_including_lobbed", "tracker_non_set_piece_shots",
    "goals_derived", "shots_off_target_derived",
    "passes_incomplete_derived", "dribbles_failed_derived",
)
MATCHSTATS_PLAYER_COLUMNS = (*_DETAIL_METADATA_FIELDS, *_WIDE_COUNTERS, *_RATE_FIELDS,
                            "man_of_the_match", "game_rating")
MATCHSTATS_TEAM_COLUMNS = ("snapshot_id", "trigger", "team_index", *_WIDE_COUNTERS, *_RATE_FIELDS)
_SUM_FIELDS = {
    *_WIDE_COUNTERS, "expected_goals_derived", "penalty_attempts_derived",
    *SAVE_PASS_FIELDS,
}


def _json_object(value: Any) -> dict[str, Any]:
    import json
    try:
        parsed = json.loads(str(value or "{}"))
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def _num(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pct(num: float, den: float) -> float | None:
    return round(num / den * 100.0, 1) if den > 0 else None


def _recalculate_rates(stats: dict[str, Any]) -> None:
    pairs = {
        "pass_accuracy_pct_derived": ("passes_completed", "passes"),
        "dribble_success_pct_derived": ("dribbles_completed", "dribbles"),
        "cross_success_pct_derived": ("crosses_delivered", "crosses_attempted"),
        "stand_tackle_success_pct_derived": ("stand_tackles_won", "stand_tackles"),
        "slide_tackle_success_pct_derived": ("slide_tackles_won", "slide_tackles"),
        "offense_duel_success_pct_derived": ("offense_duels_won", "offense_duels_attempted"),
        "defense_duel_success_pct_derived": ("defense_duels_won", "defense_duels_attempted"),
        "aerial_duel_success_pct_derived": ("aerial_duels_won", "aerial_duels_attempted"),
    }
    coverage = stats.get("metricCoverage")

    def comparable(*fields: str) -> bool:
        if not isinstance(coverage, dict):
            return all(_num(stats.get(field)) is not None for field in fields)
        return all(coverage.get(field) == stats.get("matches") for field in fields)
    for field, (won, attempted) in pairs.items():
        stats[field] = (_pct(float(stats[won]), float(stats[attempted]))
                        if comparable(won, attempted) else None)
    # FC26 validation uses saves/(saves + conceded) for the visible save-success surface.
    stats["save_success_pct_derived"] = (_pct(float(stats["saves"]), float(stats["saves"]) + float(stats["goals_conceded"]))
                                          if comparable("saves", "goals_conceded") else None)
    stats["pressure_pass_accuracy_pct"] = (_pct(float(stats["passes_completed_under_pressure"]), float(stats["passes_under_pressure"]))
                                           if comparable("passes_completed_under_pressure", "passes_under_pressure") else None)
    stats["shot_accuracy_pct"] = (_pct(float(stats["shots_on_target"]), float(stats["shots"]))
                                  if comparable("shots_on_target", "shots") else None)


def _safe_ratio(numerator: Any, denominator: Any, *, scale: float = 1.0, digits: int = 2) -> float | None:
    num = _num(numerator)
    den = _num(denominator)
    if num is None or den is None or den <= 0:
        return None
    return round(num / den * scale, digits)


def _evidence_class(matches: int, minutes: float) -> dict[str, Any]:
    if matches >= 8 and minutes >= 540:
        key, label, confidence = "established", "reliable sample", 1.0
    elif matches >= 3 and minutes >= 180:
        key, label, confidence = "developing", "wachsende Stichprobe", 0.72
    else:
        key, label, confidence = "small_sample", "kleine Stichprobe", 0.38
    return {
        "key": key, "label": label, "confidence": confidence,
        "matches": matches, "minutes": round(minutes, 1),
        "minimumPer90SampleMet": matches >= 3 and minutes >= 180,
        "minimumLeaderboardSampleMet": matches >= 5 and minutes >= 300,
    }


PER90_FIELDS = (
    "goals_derived", "npk_goals", "assists", "shots", "shots_on_target", "key_passes",
    "dribbles_completed", "possession_won", "possession_lost", "interceptions", "tackles",
    "clearances", "aerial_duels_won", "fouls_committed", "saves", "goals_conceded",
)
REPORT_RATE_FIELDS = tuple(field for field in FOUNDATION if field in _SUM_FIELDS)
REPORT_COMPOSITES = {
    "xg_plus_xa": ("npk_expected_goals", "expected_assists", 1),
    "npk_finishing_delta": ("npk_goals", "npk_expected_goals", -1),
    "possession_balance": ("possession_won", "possession_lost", -1),
}


def _add_context_metrics(stats: dict[str, Any], *, matches: int | None = None,
                         metric_minutes: dict[str, float] | None = None) -> None:
    """Add interpretation-friendly metrics without changing the raw FC26 surface."""
    minutes = float(stats.get("minutes_played") or 0)
    for field in PER90_FIELDS:
        value = _num(stats.get(field))
        denominator = metric_minutes.get(field, 0.0) if metric_minutes is not None else minutes
        if value is not None and denominator > 0:
            stats[f"{field}_per90"] = round(value * 90.0 / denominator, 2)
    coverage = stats.get("metricCoverage")

    def comparable(*fields: str) -> bool:
        return (all(_num(stats.get(field)) is not None for field in fields)
                and (not isinstance(coverage, dict)
                     or all(coverage.get(field) == matches for field in fields)))

    stats["xg_per_shot"] = (_safe_ratio(stats.get("npk_expected_goals"), stats.get("shots"), digits=3)
                            if comparable("npk_expected_goals", "shots") else None)
    stats["shot_on_target_pct"] = (_safe_ratio(stats.get("shots_on_target"), stats.get("shots"), scale=100.0, digits=1)
                                    if comparable("shots_on_target", "shots") else None)
    stats["pressure_pass_accuracy_pct"] = (
        _safe_ratio(stats.get("passes_completed_under_pressure"), stats.get("passes_under_pressure"), scale=100.0, digits=1)
        if comparable("passes_completed_under_pressure", "passes_under_pressure") else None
    )
    stats["npk_finishing_delta"] = (
        round(float(stats["npk_goals"]) - float(stats["npk_expected_goals"]), 2)
        if comparable("npk_goals", "npk_expected_goals") else None
    )
    both_available = comparable("npk_expected_goals", "expected_assists")
    stats["xg_plus_xa"] = (round(float(stats["npk_expected_goals"]) + float(stats["expected_assists"]), 3)
                           if both_available else None)
    if minutes > 0 and stats["xg_plus_xa"] is not None and (
        not isinstance(coverage, dict) or coverage.get("minutes_played") == matches
    ):
        stats["xg_plus_xa_per90"] = round(float(stats["xg_plus_xa"]) * 90.0 / minutes, 2)
    won, lost = _num(stats.get("possession_won")), _num(stats.get("possession_lost"))
    stats["possession_balance"] = int(won - lost) if comparable("possession_won", "possession_lost") else None
    duel_won_fields = ("offense_duels_won", "defense_duels_won", "aerial_duels_won")
    duel_attempted_fields = ("offense_duels_attempted", "defense_duels_attempted", "aerial_duels_attempted")
    stats["combined_duel_success_pct"] = (
        _pct(sum(float(stats[key]) for key in duel_won_fields),
             sum(float(stats[key]) for key in duel_attempted_fields))
        if comparable(*(duel_won_fields + duel_attempted_fields)) else None
    )
    if matches and matches > 0:
        for field in (
            "npk_expected_goals", "expected_goals_derived", "penalty_attempts_derived", "expected_assists", "shots", "shots_on_target", "passes", "key_passes",
            "dribbles_completed", "possession_won", "possession_lost", "interceptions", "tackles",
            "aerial_duels_won", "fouls_committed", "goals_derived", "npk_goals", "assists",
        ):
            value = _num(stats.get(field))
            covered = coverage.get(field, 0) if isinstance(coverage, dict) else matches
            if value is not None and covered > 0:
                stats[f"{field}_per_match"] = round(value / covered, 2)


def _team_single_match_metrics(stats: dict[str, Any]) -> dict[str, Any]:
    result = dict(stats)
    _recalculate_rates(result)
    _add_context_metrics(result, matches=1)
    return result


def _add_team_expected_goals_from_opponent_penalty(stats: dict[str, Any], opponent: dict[str, Any]) -> None:
    """Add project-level team xG when the opponent's committed-penalty count is known.

    The validated FC26 surface directly exposes NPK-xG. At team level, each
    opponent penalty committed represents one awarded penalty attempt in the
    integration model, so Atlas can apply the documented project rule
    `xG = NPK-xG + 0.7 * penalty_attempts`. Player-level total xG remains NPK-only
    because a missed penalty cannot yet be assigned safely to a shooter.
    """
    npk = _num(stats.get("npk_expected_goals"))
    committed = _num(opponent.get("penalties_committed"))
    if npk is None or committed is None:
        return
    attempts = max(0, int(round(committed)))
    stats["penalty_attempts_derived"] = attempts
    stats["expected_goals_derived"] = round(npk + 0.7 * attempts, 3)


def _rolling_mean(items: list[dict[str, Any]], key: str, window: int = 5) -> list[float | None]:
    out: list[float | None] = []
    for idx in range(len(items)):
        values = [_num(row.get(key)) for row in items[max(0, idx - window + 1):idx + 1]]
        clean = [value for value in values if value is not None]
        out.append(round(sum(clean) / len(clean), 3) if clean else None)
    return out


def aggregate_detailed_stats(rows: list[dict[str, Any]], *, precise: bool = False,
                             include_denominators: bool = False, include_rates: bool = False,
                             report_appearances: int | None = None) -> dict[str, Any]:
    """Aggregate player/team detailed rows without averaging pre-computed percentages."""
    aggregate: dict[str, Any] = {}
    ratings: list[float] = []
    appearances = 0
    motm = 0
    field_counts: dict[str, int] = defaultdict(int)
    field_minutes: dict[str, float] = defaultdict(float)
    field_minutes_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        if not row:
            continue
        appearances += 1
        rating = _num(row.get("game_rating"))
        if rating is not None and rating > 0:
            ratings.append(rating)
        motm += 1 if row.get("man_of_the_match") in (True, 1, "1", "true", "True") else 0
        for key, value in row.items():
            if key not in _SUM_FIELDS:
                continue
            number = _num(value)
            if number is not None:
                aggregate[key] = float(aggregate.get(key) or 0) + number
                field_counts[key] += 1
                played = _num(row.get("minutes_played"))
                if played is not None and 0 < played < float("inf"):
                    field_minutes[key] += played
                    field_minutes_counts[key] += 1
    paired_minutes = {field: value for field, value in field_minutes.items()
                      if field_minutes_counts[field] == field_counts[field]}
    if include_rates:
        # Preserve the original sums for both units before rounding published totals.
        population = report_appearances if report_appearances is not None else appearances
        rates = {field: rate_record(field, aggregate[field], minutes, field_counts[field], population)
                 for field in REPORT_RATE_FIELDS if (minutes := paired_minutes.get(field))}
        # As for the native totals, both operands must cover the same complete source sample.
        for field, (left, right, sign) in REPORT_COMPOSITES.items():
            if all(k in rates and field_counts[k] == appearances for k in (left, right)):
                rates[field] = rate_record(field, aggregate[left] + sign * aggregate[right],
                                           paired_minutes[left], appearances, population)
    for key, value in list(aggregate.items()):
        # Comparisons subtract/compose source sums before presentation rounding.
        # Existing report callers retain their original rounded public contract.
        if precise:
            continue
        if abs(value - round(value)) < 1e-9 and key not in {"npk_expected_goals", "expected_assists"}:
            aggregate[key] = int(round(value))
        elif key in {"npk_expected_goals", "expected_assists"}:
            aggregate[key] = round(float(value), 3)
    aggregate["matches"] = appearances
    aggregate["metricCoverage"] = dict(sorted(field_counts.items()))
    aggregate["man_of_the_match"] = motm
    aggregate["average_game_rating"] = round(sum(ratings) / len(ratings), 2) if ratings else None
    minute_count = field_counts.get("minutes_played", 0)
    aggregate["minutes_per_match"] = (round(float(aggregate["minutes_played"]) / minute_count, 1)
                                       if minute_count else None)
    aggregate["evidence"] = _evidence_class(appearances, float(aggregate.get("minutes_played") or 0))
    _recalculate_rates(aggregate)
    minutes = float(aggregate.get("minutes_played") or 0)
    for field, result_key in (("npk_expected_goals", "npk_xg_per90"),
                              ("expected_assists", "xa_per90"),
                              ("shots", "shots_per90"),
                              ("key_passes", "key_passes_per90")):
        denominator = field_minutes.get(field, 0.0) if field_minutes_counts[field] == field_counts[field] else 0.0
        value = _num(aggregate.get(field))
        aggregate[result_key] = round(value * 90 / denominator, 2) if value is not None and denominator > 0 else None
    _add_context_metrics(aggregate, matches=appearances, metric_minutes=paired_minutes)
    if include_rates:
        aggregate["rates"] = rates
    if include_denominators:
        aggregate["pairedMinutes"] = paired_minutes
    return aggregate


def _match_events(players: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build an event summary without inventing chronology.

    The validated wide surface exposes event counts but no trustworthy event clock.
    NPK goals and penalty goals are split to avoid double-counting `goals_derived`.
    """
    events: list[dict[str, Any]] = []
    definitions = (
        ("own_goals", "own_goal", "Eigentor"),
        ("assists", "assist", "Vorlage"),
        ("yellow_card_events", "yellow_card", "Gelbe Karte"),
        ("red_dismissals", "red_card", "Platzverweis"),
        ("penalties_committed", "penalty_committed", "Elfmeter verursacht"),
        ("penalties_won", "penalty_won", "Elfmeter herausgeholt"),
        ("penalty_saves", "penalty_save", "Elfmeter gehalten"),
    )
    for player in players:
        stats = player.get("stats") or {}
        npk = _num(stats.get("npk_goals"))
        penalties = int(_num(stats.get("pk_goals")) or 0)
        if npk is None:
            # Compatibility fallback for synthetic/older compatible exports.
            npk_count = max(0, int(_num(stats.get("goals_derived")) or 0) - penalties)
        else:
            npk_count = max(0, int(npk))
        if npk_count:
            events.append({
                "type": "goal", "label": "Tor", "count": npk_count,
                "playerEaId": player.get("playerEaId"), "displayName": player.get("displayName"),
                "teamIndex": player.get("teamIndex"), "minute": None,
            })
        if penalties:
            events.append({
                "type": "penalty_goal", "label": "Elfmetertor", "count": penalties,
                "playerEaId": player.get("playerEaId"), "displayName": player.get("displayName"),
                "teamIndex": player.get("teamIndex"), "minute": None,
            })
        for field, event_type, label in definitions:
            count = int(_num(stats.get(field)) or 0)
            if count > 0:
                events.append({
                    "type": event_type, "label": label, "count": count,
                    "playerEaId": player.get("playerEaId"), "displayName": player.get("displayName"),
                    "teamIndex": player.get("teamIndex"), "minute": None,
                })
        if stats.get("man_of_the_match") in (True, 1, "1", "true", "True"):
            events.append({
                "type": "motm", "label": "Man of the Match", "count": 1,
                "playerEaId": player.get("playerEaId"), "displayName": player.get("displayName"),
                "teamIndex": player.get("teamIndex"), "minute": None,
            })
    priority = {"goal": 0, "own_goal": 1, "penalty_goal": 2, "yellow_card": 3, "red_card": 4, "penalty_save": 5, "motm": 6, "assist": 7}
    return sorted(events, key=lambda item: (priority.get(str(item.get("type")), 20), str(item.get("displayName") or "")))


def _linked_export_scope(career_id: int | None, season_index: int | None,
                         as_of_import_sequence: int | None,
                         include_partial_recovery: bool = False, *,
                         snapshot_cut: tuple[int, str] | None = None) -> tuple[list[str], list[Any]]:
    statuses = [*sorted(COMPLETE_EXPORT_STATUSES)]
    if include_partial_recovery:
        statuses.append("partial_save_recovery")
    clauses = ["mse.linkage_status='linked'", f"mse.export_status IN ({','.join('?' for _ in statuses)})"]
    params: list[Any] = statuses
    if snapshot_cut is not None:
        snapshot_id, career_date = snapshot_cut
        clauses.extend((
            "(source_snapshot.import_sequence,source_snapshot.id)<=(?,?) AND source_snapshot.career_date<=?",
            "source_snapshot.career_id=mse.career_id",
            "NOT EXISTS (SELECT 1 FROM match_stat_exports successor "
            "JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id "
            "WHERE successor.id=mse.superseded_by_export_id "
            "AND successor_snapshot.career_id=source_snapshot.career_id "
            "AND successor_snapshot.season_index=source_snapshot.season_index "
            "AND (successor_snapshot.import_sequence,successor_snapshot.id)<=(?,?) "
            "AND successor_snapshot.career_date<=?)",
        ))
        params.extend((as_of_import_sequence, snapshot_id, career_date) * 2)
    elif as_of_import_sequence is None:
        clauses.append("mse.superseded_by_export_id IS NULL")
    else:
        clauses.append("(mse.superseded_by_export_id IS NULL OR EXISTS ("
                       "SELECT 1 FROM match_stat_exports successor "
                       "JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id "
                       "WHERE successor.id=mse.superseded_by_export_id "
                       "AND successor_snapshot.import_sequence>?))")
        params.append(int(as_of_import_sequence))
    if career_id is not None:
        clauses.append("mse.career_id=?")
        params.append(int(career_id))
    if season_index is not None:
        clauses.append("source_snapshot.season_index=?")
        params.append(int(season_index))
    if as_of_import_sequence is not None and snapshot_cut is None:
        clauses.append("source_snapshot.import_sequence<=?")
        params.append(int(as_of_import_sequence))
    return clauses, params


def linked_match_export(conn: sqlite3.Connection, fixture_id: int, *, career_id: int | None = None,
                        as_of_import_sequence: int | None = None,
                        season_index: int | None = None,
                        include_partial_recovery: bool = False, confirmed_only: bool = False,
                        hub_capture_id: str | None = None,
                        snapshot_cut: tuple[int, str] | None = None) -> sqlite3.Row | None:
    """For a snapshot cut, bind both the export and its successor by import order and career date."""
    clauses, params = _linked_export_scope(career_id, season_index, as_of_import_sequence,
                                           include_partial_recovery=include_partial_recovery,
                                           snapshot_cut=snapshot_cut)
    clauses.append("mse.fixture_id=?")
    if confirmed_only:
        clauses.append("mse.linkage_method IS NOT 'hub_fixture_verified'")
    params.append(fixture_id)
    if hub_capture_id is not None:
        clauses.extend(("mse.linkage_method='hub_fixture_verified'", "mse.pipeline_capture_id=?"))
        params.append(hub_capture_id)
    snapshot_order = "source_snapshot.id DESC," if snapshot_cut is not None else ""
    return conn.execute(
        "SELECT mse.* FROM match_stat_exports mse LEFT JOIN snapshots source_snapshot ON source_snapshot.id=mse.snapshot_id WHERE "
        + " AND ".join(clauses) + f" ORDER BY source_snapshot.import_sequence DESC,{snapshot_order}mse.id DESC LIMIT 1",
        tuple(params)
    ).fetchone()


def linked_match_exports(conn: sqlite3.Connection, career_id: int, season_index: int,
                         as_of_import_sequence: int) -> dict[int, sqlite3.Row]:
    """Select one eligible export per fixture with the single-match cutoff rules."""
    clauses, params = _linked_export_scope(career_id, season_index, as_of_import_sequence)
    clauses.append("mse.fixture_id IS NOT NULL")
    rows = conn.execute(
        "WITH ranked AS (SELECT mse.*,ROW_NUMBER() OVER (PARTITION BY mse.fixture_id "
        "ORDER BY source_snapshot.import_sequence DESC,mse.id DESC) rn "
        "FROM match_stat_exports mse JOIN snapshots source_snapshot ON source_snapshot.id=mse.snapshot_id WHERE "
        + " AND ".join(clauses) + ") SELECT * FROM ranked WHERE rn=1", tuple(params)).fetchall()
    return {int(row["fixture_id"]): row for row in rows}


# Older recoveries used MXIF names and wrapped team counters in stats/derived.
# Only map equivalent quantities. Total xG cannot stand in for non-penalty xG.
_RECOVERY_ALIASES = {
    "passes_total": "passes", "shots_total": "shots", "goals": "goals_derived",
    "possessions_won": "possession_won", "tackles_total": "tackles",
    "aerial_duels_total": "aerial_duels_attempted", "crosses_completed": "crosses_delivered",
    "dribbles_total": "dribbles", "shots_off_target": "shots_off_target_derived",
}


def normalize_recovered_stats(stats: dict[str, Any]) -> None:
    """Use one MatchStats value per metric and one list of estimated field names."""
    flags = list(stats.get("inferred_fields") or [])
    for old, key in _RECOVERY_ALIASES.items():
        value = stats.pop(old, None)
        if stats.get(key) is None and value is not None:
            stats[key] = value
    if stats.get("shots_total_detail") == stats.get("shots"):
        stats.pop("shots_total_detail", None)
    estimated_rating = _num(stats.pop("game_rating_inferred", None))
    if stats.get("game_rating") is None and estimated_rating is not None:
        stats["game_rating"] = estimated_rating
    if (stats.pop("rating_is_inferred", False) or (stats.get("game_rating_inference") or {}).get("estimated")
            or (estimated_rating is not None and _num(stats.get("game_rating")) == estimated_rating)):
        flags.append("game_rating")
    for key in ("expected_assists", "dribbles_completed", "role", "saves", "shots_against"):
        if stats.pop(key + "_inferred", False):
            flags.append(key)
    names = (_RECOVERY_ALIASES.get(name, name) for name in flags)
    stats["inferred_fields"] = list(dict.fromkeys(name for name in names if stats.get(name) is not None))


def detailed_match_teams(conn: sqlite3.Connection, export_id: int, *, partial_recovery: bool = False) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM match_team_detailed_stats WHERE export_id=? ORDER BY team_index", (export_id,)
    ).fetchall()
    if len(rows) != 2:
        return []
    teams = []
    for row in rows:
        raw = _json_object(row["stats_json"])
        if partial_recovery and raw.get("source") == "fc26_save_mxif" and isinstance(raw.get("stats"), dict):
            stats = dict(raw.get("stats") or {})
            for field, value in (raw.get("derived") or {}).items():
                stats.setdefault(field, value)
            stats.update({
                "source": raw.get("source"),
                "mxif_source_sha256": raw.get("source_sha256"),
                "mxif_field_confidence": raw.get("field_confidence") or {},
                "mxif_raw_slots": raw.get("raw_slots") or {},
            })
        else:
            stats = raw
        if partial_recovery:
            normalize_recovered_stats(stats)
        teams.append({"teamIndex": int(row["team_index"]), "teamEaId": row["team_ea_id"],
                      "stats": _team_single_match_metrics(stats)})
    _add_team_expected_goals_from_opponent_penalty(teams[0]["stats"], teams[1]["stats"])
    _add_team_expected_goals_from_opponent_penalty(teams[1]["stats"], teams[0]["stats"])
    return teams


def detailed_match(conn: sqlite3.Connection, fixture_id: int, *, career_id: int | None = None,
                   as_of_import_sequence: int | None = None,
                   season_index: int | None = None,
                   include_partial_recovery: bool = False, confirmed_only: bool = False,
                   hub_capture_id: str | None = None) -> dict[str, Any] | None:
    export = linked_match_export(conn, fixture_id, career_id=career_id,
                                 as_of_import_sequence=as_of_import_sequence, season_index=season_index,
                                 include_partial_recovery=include_partial_recovery, confirmed_only=confirmed_only,
                                 hub_capture_id=hub_capture_id)
    if not export:
        return None
    return detailed_match_from_export(conn, export)


def detailed_match_from_export(conn: sqlite3.Connection, export: sqlite3.Row) -> dict[str, Any] | None:
    fixture_id = int(export["fixture_id"])
    partial_recovery = export["export_status"] == "partial_save_recovery"
    teams = detailed_match_teams(conn, export["id"], partial_recovery=partial_recovery)
    if not teams:
        return None
    player_rows = conn.execute(
        """SELECT d.*,p.display_name,p.primary_position,p.team_ea_id,p.overall AS participant_overall
           FROM match_player_detailed_stats d
           LEFT JOIN player_states p ON p.snapshot_id=? AND p.ea_player_id=d.player_ea_id
           WHERE d.export_id=? ORDER BY d.team_index,d.game_rating DESC,d.minutes_played DESC""",
        (export["snapshot_id"], export["id"]),
    ).fetchall()
    players: list[dict[str, Any]] = []
    for row in player_rows:
        stats = _json_object(row["stats_json"])
        if export["export_status"] == "partial_save_recovery":
            stats.setdefault("minutes_played", row["minutes_played"])
            stats.setdefault("game_rating", row["game_rating"])
            if "man_of_the_match" in row.keys():
                stats.setdefault("man_of_the_match", bool(row["man_of_the_match"]))
            normalize_recovered_stats(stats)
        _recalculate_rates(stats)
        _add_context_metrics(stats, matches=1)
        players.append({
            "playerEaId": int(row["player_ea_id"]),
            "displayName": row["display_name"],
            "primaryPosition": row["primary_position"],
            "overall": row["participant_overall"],
            "teamEaId": row["team_ea_id"],
            "teamIndex": int(row["team_index"]),
            "stats": stats,
        })
    from .goalkeeper_metrics import fixture_goalkeepers
    goalkeeper_evidence = fixture_goalkeepers(teams, players)
    return {
        "modelId": DETAILED_MODEL_ID,
        "available": True,
        "exportId": int(export["id"]),
        "externalExportId": export["external_export_id"],
        "importedAt": export["imported_at"] if "imported_at" in export.keys() else None,
        "captureId": export["pipeline_capture_id"] if "pipeline_capture_id" in export.keys() else None,
        "status": export["export_status"],
        "partialRecovery": export["export_status"] == "partial_save_recovery",
        "linkageStatus": export["linkage_status"],
        "linkageConfidence": export["linkage_confidence"],
        "snapshotId": export["snapshot_id"],
        "teams": teams,
        "players": players,
        "goalkeeperEvidence": goalkeeper_evidence,
        "events": _match_events(players),
        "eventChronologyAvailable": False,
        "eventTimingAvailable": False,
        "eventTimingNote": "FC26 does not provide confirmed event minutes in this validated export surface. The event view is intentionally non-chronological and shows only exported types and counts.",
        "xgMode": "team_total_when_penalty_context_available",
        "xgNote": ("MXIF xG is retained as exported; this recovery does not separate penalty xG."
                   if partial_recovery else
                   "FC26 provides NPK-xG directly. Total team xG is additionally derived as NPK-xG + 0.7 × opponent penalties conceded only when penalty context exists; player xG remains NPK-xG without a reliably attributable missed penalty."),
    }


def detailed_player_matches(
    conn: sqlite3.Connection, career_id: int, player_id: int, *, season_indices: list[int] | None = None,
    as_of_import_sequence: int | None = None,
    identity: Any = None, profile_snapshot_id: int | None = None,
) -> list[dict[str, Any]]:
    params: list[Any] = [career_id, player_id]
    season_filter = ""
    if season_indices:
        placeholders = ",".join("?" for _ in season_indices)
        season_filter = f" AND s.season_index IN ({placeholders})"
        params.extend(int(v) for v in season_indices)
    if as_of_import_sequence is not None:
        season_filter += " AND s.import_sequence<=?"
        params.append(int(as_of_import_sequence))
    supersession_filter = ("mse.superseded_by_export_id IS NULL" if as_of_import_sequence is None else
        "(mse.superseded_by_export_id IS NULL OR EXISTS (SELECT 1 FROM match_stat_exports successor "
        "JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id "
        "WHERE successor.id=mse.superseded_by_export_id AND successor_snapshot.import_sequence>?))")
    if as_of_import_sequence is not None:
        params.append(int(as_of_import_sequence))
    fixture_source = "fixture_observations"
    result_source = "NULL"
    participant_fields = "NULL AS minutes_played, NULL AS game_rating, NULL AS pipeline_capture_id"
    home_score, away_score = "fo.home_score", "fo.away_score"
    home_penalties, away_penalties = "fo.home_penalties", "fo.away_penalties"
    confirmed_result_join = ""
    join_params = []
    allowed_statuses = sorted(COMPLETE_EXPORT_STATUSES)
    profile_filter = ""
    official_hub_capture = None
    official_hub_team = None
    if profile_snapshot_id is not None:
        # The fixture view applies Hub results only at the career's latest snapshot.
        fixture_source = "current_fixture_observations"
        result_source = "fo.result_source"
        participant_fields = "mpds.minutes_played,mpds.game_rating,mse.pipeline_capture_id"
        batch = conn.execute(
            "SELECT h.capture_id,s.managed_team_ea_id FROM current_hub_season_stats h "
            "JOIN snapshots s ON s.id=h.snapshot_id WHERE h.snapshot_id=?", (profile_snapshot_id,),
        ).fetchone()
        if batch:
            official_hub_capture, official_hub_team = batch
        # A full snapshot can already confirm the score before the watcher
        # moves the Hub export to it. The selected raw observation is proof.
        confirmed_result_join = """LEFT JOIN hub_match_results hub ON hub.fixture_id=mse.fixture_id
                                     AND hub.snapshot_id=mse.snapshot_id AND mse.linkage_method='hub_fixture_verified'
                                   LEFT JOIN fixture_observations confirmed ON confirmed.snapshot_id=?
                                     AND confirmed.fixture_id=hub.fixture_id AND confirmed.is_completed=1
                                     AND confirmed.home_score=hub.home_score AND confirmed.away_score=hub.away_score"""
        join_params.append(profile_snapshot_id)
        home_score = "COALESCE(confirmed.home_score,fo.home_score)"
        away_score = "COALESCE(confirmed.away_score,fo.away_score)"
        home_penalties = "COALESCE(confirmed.home_penalties,fo.home_penalties)"
        away_penalties = "COALESCE(confirmed.away_penalties,fo.away_penalties)"
        allowed_statuses.append("partial_save_recovery")
        profile_filter = """AND (mse.linkage_method IS NOT 'hub_fixture_verified'
                                  OR (mse.snapshot_id=? AND fo.result_source='fc26_hub')
                                  OR confirmed.fixture_id IS NOT NULL)
                            AND (mse.export_status!='partial_save_recovery' OR fo.is_completed=1)"""
    params.extend(allowed_statuses)
    if profile_snapshot_id is not None:
        params.append(profile_snapshot_id)
    rows = conn.execute(
        f"""SELECT mse.id export_id,mse.fixture_id,mse.snapshot_id,mse.linkage_confidence,
                   mse.export_status,{result_source} result_source,{participant_fields},
                   mpds.team_index,mpds.stats_json,s.season_index,s.career_date,
                   f.fixture_key,fo.date,fo.competition_name,fo.home_team_name,fo.away_team_name,
                   {home_score} home_score,{away_score} away_score,
                   {home_penalties} home_penalties,{away_penalties} away_penalties,
                   f.home_team_ea_id,f.away_team_ea_id
            FROM match_player_detailed_stats mpds
            JOIN match_stat_exports mse ON mse.id=mpds.export_id
            JOIN snapshots s ON s.id=mse.snapshot_id
            JOIN fixtures f ON f.id=mse.fixture_id
            LEFT JOIN {fixture_source} fo ON fo.snapshot_id=mse.snapshot_id AND fo.fixture_id=mse.fixture_id
            {confirmed_result_join}
            WHERE mse.career_id=? AND mpds.player_ea_id=? {season_filter}
              AND {supersession_filter}
              AND mse.linkage_status='linked' AND mse.export_status IN ({','.join('?' for _ in allowed_statuses)})
              {profile_filter}
            ORDER BY COALESCE(fo.date,s.career_date) DESC,mse.id DESC""",
        tuple(join_params + params),
    ).fetchall()
    result: list[dict[str, Any]] = []
    profile_matches: dict[int, dict[str, Any]] = {}
    for row in rows:
        if identity is not None and (not identity.includes(row["snapshot_id"])
                                    or (identity.reused and (row["date"] or "") < identity.start_date)):
            continue
        stats = _json_object(row["stats_json"])
        match = {
            "exportId": int(row["export_id"]), "fixtureId": int(row["fixture_id"]), "fixtureKey": row["fixture_key"],
            "snapshotId": int(row["snapshot_id"]), "seasonIndex": int(row["season_index"]),
            "date": row["date"] or row["career_date"], "competitionName": row["competition_name"],
            "homeTeamName": row["home_team_name"], "awayTeamName": row["away_team_name"],
            "homeScore": row["home_score"], "awayScore": row["away_score"],
            "homePenalties": row["home_penalties"], "awayPenalties": row["away_penalties"],
            "homeTeamEaId": row["home_team_ea_id"], "awayTeamEaId": row["away_team_ea_id"],
            "teamIndex": int(row["team_index"]), "linkageConfidence": row["linkage_confidence"], "stats": stats,
        }
        if profile_snapshot_id is None:
            result.append(match)
            continue
        partial = row["export_status"] == "partial_save_recovery"
        if partial:
            stats.setdefault("minutes_played", row["minutes_played"])
            stats.setdefault("game_rating", row["game_rating"])
            normalize_recovered_stats(stats)
        match.update(partialRecovery=partial, resultSource=row["result_source"],
                     postSnapshot=(not partial and row["result_source"] == "fc26_hub"
                                   and row["minutes_played"] is not None and row["minutes_played"] > 0))
        represented_team = row["home_team_ea_id"] if row["team_index"] == 0 else row["away_team_ea_id"]
        match["countedInOfficialStats"] = bool(
            match["postSnapshot"] and official_hub_capture and row["pipeline_capture_id"]
            and represented_team == official_hub_team
            and row["pipeline_capture_id"] <= official_hub_capture
        )
        previous = profile_matches.get(match["fixtureId"])
        if previous is None or (previous["partialRecovery"] and not partial):
            profile_matches[match["fixtureId"]] = match
    if profile_snapshot_id is not None:
        return sorted(profile_matches.values(), key=lambda match: (match["date"] or "", match["exportId"]), reverse=True)
    return result



def _official_player_appearances(
    conn: sqlite3.Connection, career_id: int, player_id: int, season_indices: list[int],
    *, as_of_import_sequence: int | None = None, identity: Any = None, use_hub_totals: bool = False,
) -> int | None:
    total = 0
    found = False
    for season_index in season_indices:
        snap = conn.execute(
            "SELECT id FROM snapshots WHERE career_id=? AND season_index=?"
            + (" AND import_sequence<=?" if as_of_import_sequence is not None else "")
            + " ORDER BY import_sequence DESC LIMIT 1",
            (career_id, season_index, as_of_import_sequence) if as_of_import_sequence is not None
            else (career_id, season_index),
        ).fetchone()
        if not snap or (identity is not None and not identity.includes(snap["id"])):
            continue
        source = "current_season_stat_states" if use_hub_totals else "season_stat_states"
        rows = conn.execute(
            f"SELECT COALESCE(appearances,0) appearances FROM {source} WHERE snapshot_id=? AND player_ea_id=?",
            (snap["id"], player_id),
        ).fetchall()
        if rows:
            found = True
            total += sum(int(row["appearances"] or 0) for row in rows)
    return total if found else None


def _player_team_context(conn: sqlite3.Connection, matches: list[dict[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for item in matches:
        row = conn.execute(
            "SELECT stats_json FROM match_team_detailed_stats WHERE export_id=? AND team_index=?",
            (item["exportId"], item["teamIndex"]),
        ).fetchone()
        if row:
            rows.append(_json_object(row["stats_json"]))
    return aggregate_detailed_stats(rows) if rows else {}


def _player_team_share(player: dict[str, Any], team: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in ("npk_expected_goals", "expected_assists", "shots", "key_passes", "possession_won", "interceptions"):
        value = _num(player.get(key)); total = _num(team.get(key))
        comparable = (player.get("metricCoverage", {}).get(key) == player.get("matches")
                      and team.get("metricCoverage", {}).get(key) == team.get("matches"))
        result[key] = round(value / total * 100.0, 1) if comparable and value is not None and total and total > 0 else None
    return result


def _player_match_coverage(matches: list[dict[str, Any]], official: int | None) -> dict[str, Any]:
    covered = len({int(item["fixtureId"]) for item in matches})
    live = len({int(item["fixtureId"]) for item in matches
                if item.get("postSnapshot") and not item.get("countedInOfficialStats")})
    known = official + live if official is not None else None
    return {
        "matchesCovered": covered, "officialAppearances": official,
        "postSnapshotAppearances": live, "knownAppearances": known,
        "coveragePct": round(covered / known * 100.0, 1) if known and covered <= known else None,
    }


def detailed_player_season_history(conn: sqlite3.Connection, career_id: int, player_id: int,
                                   *, as_of_import_sequence: int | None = None, identity: Any = None,
                                   matches: list[dict[str, Any]] | None = None,
                                   use_hub_totals: bool = False) -> list[dict[str, Any]]:
    if matches is None:
        matches = detailed_player_matches(conn, career_id, player_id, as_of_import_sequence=as_of_import_sequence,
                                          identity=identity)
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    grouped_matches: dict[int, list[dict[str, Any]]] = defaultdict(list)
    competitions: dict[int, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for item in matches:
        if item.get("partialRecovery"):
            continue
        season_index = int(item.get("seasonIndex") or 0)
        stats = item.get("stats") or {}
        grouped[season_index].append(stats)
        grouped_matches[season_index].append(item)
        competitions[season_index][str(item.get("competitionName") or "Unknown competition")].append(stats)
    result: list[dict[str, Any]] = []
    for season_index in sorted(grouped, reverse=True):
        aggregate = aggregate_detailed_stats(grouped[season_index])
        official = _official_player_appearances(conn, career_id, player_id, [season_index],
                                               as_of_import_sequence=as_of_import_sequence, identity=identity,
                                               use_hub_totals=use_hub_totals)
        team = _player_team_context(conn, grouped_matches[season_index])
        result.append({
            "seasonIndex": season_index,
            **_player_match_coverage(grouped_matches[season_index], official),
            "aggregate": aggregate,
            "teamShare": _player_team_share(aggregate, team),
            "competitions": [
                {"competitionName": name, "stats": aggregate_detailed_stats(rows)}
                for name, rows in sorted(competitions[season_index].items())
            ],
        })
    return result


def detailed_player_season_summary(
    conn: sqlite3.Connection, career_id: int, player_id: int, *, season_indices: list[int] | None = None,
    as_of_import_sequence: int | None = None,
    identity: Any = None, matches: list[dict[str, Any]] | None = None, use_hub_totals: bool = False,
) -> dict[str, Any]:
    if matches is None:
        matches = detailed_player_matches(conn, career_id, player_id, season_indices=season_indices,
                                          as_of_import_sequence=as_of_import_sequence, identity=identity)
    matches = [item for item in matches if not item.get("partialRecovery")
               and (not season_indices or item["seasonIndex"] in season_indices)]
    aggregate = aggregate_detailed_stats([item["stats"] for item in matches])
    competitions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in matches:
        competitions[str(item.get("competitionName") or "Unknown competition")].append(item["stats"])
    resolved_seasons = season_indices or sorted({int(item.get("seasonIndex") or 0) for item in matches})
    official = (_official_player_appearances(conn, career_id, player_id, [int(value) for value in resolved_seasons],
                                            as_of_import_sequence=as_of_import_sequence, identity=identity,
                                            use_hub_totals=use_hub_totals)
                if resolved_seasons else None)
    team = _player_team_context(conn, matches)
    return {
        "modelId": DETAILED_MODEL_ID,
        "available": bool(matches),
        **_player_match_coverage(matches, official),
        "aggregate": aggregate,
        "teamShare": _player_team_share(aggregate, team),
        "competitions": [
            {"competitionName": name, "stats": aggregate_detailed_stats(rows)}
            for name, rows in sorted(competitions.items())
        ],
    }


@dataclass(frozen=True)
class ManagedFixtureScope:
    """Request-local candidates and any-eligible-observation coverage, never latest-result rows."""
    career_id: int
    seasons: tuple[int, ...]
    sequence: int | None
    fixture_ids: tuple[int, ...]
    completed_matches: int
    completed_by_season: tuple[tuple[int, int], ...]

    def matches(self, career_id: int, season_indices: list[int], sequence: int | None) -> bool:
        return (self.career_id == career_id and self.seasons == tuple(sorted(set(season_indices)))
                and self.sequence == sequence)


def managed_fixture_scope(conn: sqlite3.Connection, career_id: int, season_indices: list[int],
                          *, as_of_import_sequence: int | None = None) -> ManagedFixtureScope:
    """Read managed candidates once for ranking and coverage with distinct eligibility rules."""
    seasons = tuple(sorted(set(season_indices)))
    candidates: set[int] = set()
    completed: set[int] = set()
    by_season: dict[int, int] = defaultdict(int)
    if seasons:
        marks = ",".join("?" for _ in seasons)
        for row in conn.execute(
            f"""SELECT s.season_index,fo.fixture_id,
                       MAX(CASE WHEN fo.is_completed=1 THEN 1 ELSE 0 END) completed
                FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
                WHERE s.career_id=? AND s.season_index IN ({marks})
                  AND (? IS NULL OR s.import_sequence<=?)
                  AND fo.managed_team_involved=1 AND fo.fixture_id IS NOT NULL
                GROUP BY s.season_index,fo.fixture_id""",
            (career_id, *seasons, as_of_import_sequence, as_of_import_sequence),
        ):
            fixture_id = row["fixture_id"]
            candidates.add(fixture_id)
            if row["completed"]:
                completed.add(fixture_id)
                by_season[int(row["season_index"])] += 1
    return ManagedFixtureScope(career_id, seasons, as_of_import_sequence, tuple(sorted(candidates)),
                               len(completed), tuple(sorted(by_season.items())))


def _completed_managed_match_counts(conn: sqlite3.Connection, career_id: int, season_indices: list[int],
                                    *, as_of_import_sequence: int | None = None,
                                    fixture_scope: ManagedFixtureScope | None = None) -> tuple[int, dict[int, int]]:
    """Read denominator identities once for both the union and season groups.

    Preserve the existing any-eligible-observation rule. The union cannot be a
    sum of season counts: a fixture can be observed on both sides of a season
    boundary. No snapshot/model cache is shared beyond this call.
    """
    if not season_indices:
        return 0, {}
    if fixture_scope is not None and fixture_scope.matches(career_id, season_indices, as_of_import_sequence):
        return fixture_scope.completed_matches, dict(fixture_scope.completed_by_season)
    placeholders = ",".join("?" for _ in season_indices)
    fixtures: set[int] = set()
    by_season: dict[int, set[int]] = defaultdict(set)
    for row in conn.execute(
        f"""SELECT DISTINCT s.season_index,fo.fixture_id
            FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
            WHERE s.career_id=? AND s.season_index IN ({placeholders})
              AND fo.is_completed=1 AND fo.managed_team_involved=1 AND fo.fixture_id IS NOT NULL
              AND (? IS NULL OR s.import_sequence<=?)""",
        (career_id, *season_indices, as_of_import_sequence, as_of_import_sequence),
    ):
        fixtures.add(row["fixture_id"])
        by_season[int(row["season_index"])].add(row["fixture_id"])
    return len(fixtures), {index: len(values) for index, values in by_season.items()}


def detailed_analysis(
    conn: sqlite3.Connection, career_id: int, season_indices: list[int], managed_team_id: int | None,
    *, as_of_import_sequence: int | None = None, fixture_scope: ManagedFixtureScope | None = None,
) -> dict[str, Any]:
    if not season_indices:
        return {"modelId": DETAILED_MODEL_ID, "available": False, "matchesCovered": 0, "coveragePct": 0.0}
    placeholders = ",".join("?" for _ in season_indices)
    supersession_filter = ("mse.superseded_by_export_id IS NULL" if as_of_import_sequence is None else
        "(mse.superseded_by_export_id IS NULL OR EXISTS (SELECT 1 FROM match_stat_exports successor "
        "JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id "
        "WHERE successor.id=mse.superseded_by_export_id AND successor_snapshot.import_sequence>?))")
    exports = conn.execute(
        f"""SELECT mse.*,s.season_index,s.career_date,f.home_team_ea_id,f.away_team_ea_id,
                   fo.date,fo.competition_name,fo.home_team_name,fo.away_team_name,fo.home_score,fo.away_score
            FROM match_stat_exports mse
            JOIN snapshots s ON s.id=mse.snapshot_id
            JOIN fixtures f ON f.id=mse.fixture_id
            LEFT JOIN fixture_observations fo ON fo.snapshot_id=mse.snapshot_id AND fo.fixture_id=mse.fixture_id
            WHERE mse.career_id=? AND s.season_index IN ({placeholders}) AND mse.fixture_id IS NOT NULL
              AND {supersession_filter} AND mse.linkage_status='linked'
              AND mse.export_status IN ('complete_participant_export',
                  'participant_export_complete_with_unresolved_nonparticipant')
              AND (? IS NULL OR s.import_sequence<=?)
            ORDER BY COALESCE(fo.date,s.career_date),mse.id""",
        (career_id, *season_indices,
         *((as_of_import_sequence,) if as_of_import_sequence is not None else ()),
         as_of_import_sequence, as_of_import_sequence),
    ).fetchall()
    team_for_rows: list[dict[str, Any]] = []
    team_against_rows: list[dict[str, Any]] = []
    trends: list[dict[str, Any]] = []
    player_rows: dict[int, list[dict[str, Any]]] = defaultdict(list)
    player_context: dict[int, tuple[str | None, str | None]] = {}
    season_for_rows: dict[int, list[dict[str, Any]]] = defaultdict(list)
    season_against_rows: dict[int, list[dict[str, Any]]] = defaultdict(list)
    home_for_rows: list[dict[str, Any]] = []
    home_against_rows: list[dict[str, Any]] = []
    away_for_rows: list[dict[str, Any]] = []
    away_against_rows: list[dict[str, Any]] = []
    competition_for: dict[str, list[dict[str, Any]]] = defaultdict(list)
    competition_against: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for export in exports:
        local_managed = managed_team_id
        if export["snapshot_id"] is not None:
            snap = conn.execute("SELECT managed_team_ea_id FROM snapshots WHERE id=?", (export["snapshot_id"],)).fetchone()
            if snap and snap[0] is not None:
                local_managed = as_int(snap[0])
        teams = conn.execute(
            "SELECT team_index,team_ea_id,stats_json FROM match_team_detailed_stats WHERE export_id=? ORDER BY team_index",
            (export["id"],),
        ).fetchall()
        parsed_teams = [
            {"teamIndex": int(r["team_index"]), "teamEaId": as_int(r["team_ea_id"]), "stats": _json_object(r["stats_json"])}
            for r in teams
        ]
        own = next((r for r in parsed_teams if local_managed is not None and r["teamEaId"] == local_managed), None)
        opp = next((r for r in parsed_teams if own is not None and r["teamIndex"] != own["teamIndex"]), None)
        if own and opp:
            own_stats = dict(own["stats"]); opp_stats = dict(opp["stats"])
            _add_team_expected_goals_from_opponent_penalty(own_stats, opp_stats)
            _add_team_expected_goals_from_opponent_penalty(opp_stats, own_stats)
            team_for_rows.append(own_stats); team_against_rows.append(opp_stats)
            season_index = int(export["season_index"])
            season_for_rows[season_index].append(own_stats)
            season_against_rows[season_index].append(opp_stats)
            competition = str(export["competition_name"] or "Unknown competition")
            competition_for[competition].append(own_stats); competition_against[competition].append(opp_stats)
            is_home = as_int(export["home_team_ea_id"]) == local_managed
            (home_for_rows if is_home else away_for_rows).append(own_stats)
            (home_against_rows if is_home else away_against_rows).append(opp_stats)
            own_metric = _team_single_match_metrics(own_stats); opp_metric = _team_single_match_metrics(opp_stats)
            trends.append({
                "fixtureId": int(export["fixture_id"]), "date": export["date"] or export["career_date"],
                "competitionName": export["competition_name"], "homeTeamName": export["home_team_name"], "awayTeamName": export["away_team_name"],
                "homeScore": export["home_score"], "awayScore": export["away_score"], "venue": "home" if is_home else "away",
                "npkXgFor": own_metric.get("npk_expected_goals"), "npkXgAgainst": opp_metric.get("npk_expected_goals"),
                "totalXgFor": own_metric.get("expected_goals_derived"), "totalXgAgainst": opp_metric.get("expected_goals_derived"),
                "xgDiff": (round(float(own_metric["npk_expected_goals"]) - float(opp_metric["npk_expected_goals"]), 3)
                           if _num(own_metric.get("npk_expected_goals")) is not None
                           and _num(opp_metric.get("npk_expected_goals")) is not None else None),
                "xAFor": own_metric.get("expected_assists"), "xAAgainst": opp_metric.get("expected_assists"),
                "shotsFor": own_metric.get("shots"), "shotsAgainst": opp_metric.get("shots"),
                "shotQualityFor": own_metric.get("xg_per_shot"), "shotQualityAgainst": opp_metric.get("xg_per_shot"),
                "possessionBalanceFor": own_metric.get("possession_balance"),
            })
        prows = conn.execute(
            "SELECT player_ea_id,team_index,stats_json FROM match_player_detailed_stats WHERE export_id=?",
            (export["id"],),
        ).fetchall()
        for prow in prows:
            pid = int(prow["player_ea_id"]); stats = _json_object(prow["stats_json"])
            pteam = int(prow["team_index"])
            if own is not None and pteam != own["teamIndex"]:
                continue
            player_rows[pid].append(stats)
            if pid not in player_context:
                ctx = conn.execute(
                    "SELECT display_name,primary_position FROM player_states WHERE snapshot_id=? AND ea_player_id=?",
                    (export["snapshot_id"], pid),
                ).fetchone()
                player_context[pid] = (ctx["display_name"], ctx["primary_position"]) if ctx else (None, None)
    rolling_for = _rolling_mean(trends, "npkXgFor")
    rolling_against = _rolling_mean(trends, "npkXgAgainst")
    rolling_diff = _rolling_mean(trends, "xgDiff")
    for idx, trend in enumerate(trends):
        trend["rolling5NpkXgFor"] = rolling_for[idx]
        trend["rolling5NpkXgAgainst"] = rolling_against[idx]
        trend["rolling5XgDiff"] = rolling_diff[idx]
    player_summaries: list[dict[str, Any]] = []
    for pid, rows in player_rows.items():
        agg = aggregate_detailed_stats(rows)
        name, pos = player_context.get(pid, (None, None))
        player_summaries.append({"playerEaId": pid, "displayName": name, "primaryPosition": pos, "stats": agg, "evidence": agg.get("evidence")})
    total_completed, completed_by_season = _completed_managed_match_counts(
        conn, career_id, season_indices, as_of_import_sequence=as_of_import_sequence, fixture_scope=fixture_scope)
    matches_covered = len({int(item["fixtureId"]) for item in trends})
    season_payload = []
    for season_index in sorted(season_for_rows):
        total_season = completed_by_season.get(season_index, 0)
        covered = len(season_for_rows[season_index])
        season_payload.append({
            "seasonIndex": season_index,
            "matchesCovered": covered,
            "totalCompletedMatches": total_season,
            "coveragePct": round(covered / total_season * 100.0, 1) if total_season else None,
            "for": aggregate_detailed_stats(season_for_rows[season_index]),
            "against": aggregate_detailed_stats(season_against_rows[season_index]),
        })
    return {
        "modelId": DETAILED_MODEL_ID,
        "available": bool(team_for_rows),
        "matchesCovered": matches_covered,
        "totalCompletedMatches": total_completed,
        "coveragePct": round(matches_covered / total_completed * 100.0, 1) if total_completed else None,
        "team": {"for": aggregate_detailed_stats(team_for_rows), "against": aggregate_detailed_stats(team_against_rows)},
        "trends": trends,
        "players": player_summaries,
        "splits": {
            "venue": {
                "home": {"matches": len(home_for_rows), "for": aggregate_detailed_stats(home_for_rows), "against": aggregate_detailed_stats(home_against_rows)},
                "away": {"matches": len(away_for_rows), "for": aggregate_detailed_stats(away_for_rows), "against": aggregate_detailed_stats(away_against_rows)},
            },
            "competitions": [
                {"competitionName": name, "matches": len(competition_for[name]), "for": aggregate_detailed_stats(competition_for[name]), "against": aggregate_detailed_stats(competition_against[name])}
                for name in sorted(competition_for)
            ],
        },
        "bySeason": season_payload,
        "xgMode": "team_total_when_penalty_context_available",
        "xgNote": "NPK-xG comes directly from FC26. Total team xG is supplemented only when penalty context exists, using NPK-xG + 0.7 × penalty attempts; player values remain NPK-xG.",
    }
