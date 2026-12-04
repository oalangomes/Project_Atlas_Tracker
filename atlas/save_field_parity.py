"""Read-only per-field audit; never enables comparison or fallback in the app."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
import sqlite3

from .fc26_save_comparison import (
    SHOOTING_DEFENDING_FALLBACK_METRICS, save_passing_comparison_enabled,
    save_shooting_defending_comparison_enabled, save_shooting_defending_fallback_enabled,
)
from .fc26_save_match import READER_REVISION, read_saved_match
from .fc26_save_participation import _ROLES
from .fc26_save_possession import decode_save_possession
from .match_stats import detailed_match


VERSION = "atlas-save-field-parity-v1"
PASSING = {
    "passes": "passes", "passes_completed": "passes", "pass_accuracy_pct_derived": "percent",
    "passes_intercepted": "passes", "offside_passes": "passes", "key_passes": "passes",
    "crosses_attempted": "crosses", "crosses_delivered": "crosses", "cross_success_pct_derived": "percent",
    "tracker_completed_through_passes_including_lobbed": "passes",
}
SHOOTING = {field: unit for field, _, unit in SHOOTING_DEFENDING_FALLBACK_METRICS}
SCHEMAS = {
    "passing": {"team": PASSING, "player": PASSING},
    "shootingAndDefending": {"team": SHOOTING | {"saves": "saves"},
                             "player": SHOOTING | {"shots_off_target_derived": "shots",
                                                    "shots_blocked": "shots", "aerial_duels_attempted": "duels"}},
}


def _numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _field(group, scope, team, player, key, unit, saved, live, *, comparable=True, reason=None):
    invalid = [source for source, value in (("save", saved), ("matchstats", live))
               if value is not None and (comparable or unit == "minutes") and not _numeric(value)]
    if invalid:
        state = "invalid_value"
    elif saved is None and live is None:
        state = "missing_both"
    elif saved is None:
        state = "missing_save"
    elif live is None:
        state = "missing_matchstats" if comparable else "no_counterpart"
    elif not comparable:
        state = "not_comparable"
    else:
        state = "equal" if saved == live else "different"
    difference = saved - live if _numeric(saved) and _numeric(live) else None
    def safe(value):
        return None if isinstance(value, float) and not math.isfinite(value) else value

    return {"group": group, "scope": scope, "teamEaId": team, "playerEaId": player,
            "field": key, "unit": unit, "savedValue": safe(saved), "matchStatsValue": safe(live), "state": state,
            "invalidSources": invalid,
            "comparableDefinition": comparable, "reason": reason, "numericDifference": difference,
            "differenceUnit": "percentage_points" if unit == "percent" else unit}


def audit_saved_fields(conn: sqlite3.Connection, career_id: int, snapshot_id: int, data: bytes) -> dict:
    previous = conn.row_factory
    conn.execute("SAVEPOINT atlas_save_field_parity")
    try:
        conn.row_factory = sqlite3.Row
        return _audit(conn, career_id, snapshot_id, data)
    finally:
        conn.row_factory = previous
        conn.execute("RELEASE SAVEPOINT atlas_save_field_parity")


def _audit(conn, career_id, snapshot_id, data):
    snapshot = conn.execute(
        "SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if snapshot is None:
        raise ValueError("Snapshot does not belong to selected career")
    result = {"version": VERSION, "careerId": career_id, "selectedSnapshotId": snapshot_id,
              "seasonIndex": snapshot["season_index"], "importSequence": snapshot["import_sequence"],
              "careerDate": snapshot["career_date"], "saveSha256": hashlib.sha256(data).hexdigest(),
              "readerRevision": READER_REVISION, "status": "unavailable", "reason": None, "fields": [],
              "featureFlags": {"passingComparison": save_passing_comparison_enabled(),
                               "shootingDefendingComparison": save_shooting_defending_comparison_enabled(),
                               "shootingDefendingFallback": save_shooting_defending_fallback_enabled()},
              "xgEquivalenceEstablished": False, "cumulativeCounterDeltasUsed": False}
    # Explicit decoder arguments apply to this audit only; no process flag,
    # persistent collector, importer or API fallback is changed.
    match = read_saved_match(data, compare_passing=True, compare_shooting_defending=True)
    if match is None:
        return {**result, "reason": "unsupported_or_unreconciled_save_structure"}
    result["savedFixture"] = {"date": match.day.isoformat(), "homeTeamEaId": match.home.team_id,
                              "awayTeamEaId": match.away.team_id, "homeScore": match.home.goals,
                              "awayScore": match.away.goals, "mxifSha256": match.facts_sha256}
    raw_players = [p["player_id"] for side in (match.home, match.away) for p in side.players]
    if len(raw_players) != len(set(raw_players)):
        return {**result, "reason": "duplicate_save_player_identity"}
    saved = decode_save_possession(data, compare_passing=True, compare_shooting_defending=True)
    if saved is None:
        return {**result, "reason": "save_possession_not_reconciled"}
    fixtures = conn.execute(
        """SELECT f.id FROM fixtures f JOIN fixture_observations fo ON fo.fixture_id=f.id
           WHERE f.career_id=? AND fo.snapshot_id=? AND fo.date=? AND fo.is_completed=1
             AND fo.managed_team_involved=1 AND f.home_team_ea_id=? AND f.away_team_ea_id=?
             AND fo.home_score=? AND fo.away_score=?""",
        (career_id, snapshot_id, saved.match_date, saved.home_id, saved.away_id,
         saved.home_score, saved.away_score)).fetchall()
    result["fixtureCandidates"] = [row[0] for row in fixtures]
    if len(fixtures) != 1:
        return {**result, "reason": "ambiguous_fixture" if fixtures else "no_matching_fixture_at_cutoff"}
    fixture_id = fixtures[0][0]
    result["fixtureId"] = fixture_id
    detail = detailed_match(conn, fixture_id, career_id=career_id, season_index=snapshot["season_index"],
                            as_of_import_sequence=snapshot["import_sequence"])
    live_teams, live_players = {}, {}
    if detail:
        team_map = {team["teamIndex"]: team["teamEaId"] for team in detail["teams"]}
        if len(team_map) != 2 or set(team_map.values()) != {saved.home_id, saved.away_id}:
            return {**result, "reason": "conflicting_matchstats_team_identity"}
        identifiers = [p["playerEaId"] for p in detail["players"]]
        if len(identifiers) != len(set(identifiers)):
            return {**result, "reason": "duplicate_matchstats_player_identity"}
        for tid, saved_ids in ((saved.home_id, saved.home_players), (saved.away_id, saved.away_players)):
            players = [p for p in detail["players"] if team_map.get(p["teamIndex"]) == tid]
            if len(players) < 11 or not {p["playerEaId"] for p in players} <= saved_ids:
                return {**result, "reason": "participant_identity_not_reconciled"}
            live_players[tid] = {p["playerEaId"]: p["stats"] for p in players}
        if sum(map(len, live_players.values())) != len(detail["players"]):
            return {**result, "reason": "unknown_matchstats_player_team"}
        live_teams = {t["teamEaId"]: t["stats"] for t in detail["teams"]}
        result["matchStatsSource"] = {"exportId": detail["exportId"], "snapshotId": detail["snapshotId"]}
    comparisons = json.loads(saved.comparison_json or "{}")
    for group, schema in SCHEMAS.items():
        values = comparisons if group == "passing" else comparisons.get(group, {})
        for side, tid in (("home", saved.home_id), ("away", saved.away_id)):
            saved_side = values.get(side, {})
            for key, unit in schema["team"].items():
                result["fields"].append(_field(group, "team", tid, None, key, unit,
                    saved_side.get("team", {}).get(key), live_teams.get(tid, {}).get(key)))
            # MXIF also contains unused bench slots. Only eligible MatchStats
            # participants receive player comparison rows.
            for pid, live in live_players.get(tid, {}).items():
                for key, unit in schema["player"].items():
                    result["fields"].append(_field(group, "player", tid, pid, key, unit,
                        saved_side.get("players", {}).get(str(pid), {}).get(key), live.get(key)))
    result["participantCoverage"] = {
        "matchStatsPlayers": sum(map(len, live_players.values())),
        "unconfirmedSaveSlotIds": sorted(set(raw_players) - {pid for players in live_players.values() for pid in players}),
        "saveOnlySlotsAreNotAppearances": True}
    _participation(result, saved.participation, snapshot["managed_team_ea_id"], live_players)
    result["fieldStates"] = dict(Counter(row["state"] for row in result["fields"]))
    result["comparableFieldStates"] = dict(Counter(row["state"] for row in result["fields"] if row["comparableDefinition"]))
    return {**result, "status": "compared" if detail else "save_only",
            "reason": None if detail else "no_eligible_matchstats"}


def _participation(result, participation, managed_team, live_players):
    if participation is None or participation.team_id != managed_team:
        result["participation"] = {"state": "missing_or_unreconciled_mflp", "teamEaId": managed_team}
        return
    result["participation"] = {"state": "direct_mflp", "teamEaId": managed_team,
                               "mflpSha256": participation.block_hash, "players": len(participation.players),
                               "minutesBasis": "save_internal_minutes_not_normalized_to_matchstats_clock"}
    saved_players = {player.player_id: player for player in participation.players}
    observed_players = live_players.get(managed_team, {})
    if observed_players and saved_players.keys() != observed_players.keys():
        result["participation"].update(state="participant_sets_differ",
            saveOnlyPlayerIds=sorted(saved_players.keys() - observed_players.keys()),
            matchStatsOnlyPlayerIds=sorted(observed_players.keys() - saved_players.keys()))
    for pid in sorted(saved_players.keys() | observed_players.keys()):
        player = saved_players.get(pid)
        live = observed_players.get(pid, {})
        for field, unit, value, counterpart, reason in (
            ("minutes_played", "minutes", player.minutes if player else None, live.get("minutes_played"), "different_clock_basis"),
            ("role", "direct_status", _ROLES[player.status] if player else None, None, "no_matchstats_role_counterpart"),
            ("position_code", "recorded_position_code", player.position_code if player else None, None, "registered_position_is_not_recorded_match_position"),
            ("entry_minute", "internal_minute", player.entry_minute if player and player.status == 16 else None, None, "no_matchstats_entry_counterpart"),
        ):
            row = _field("participation", "player", managed_team, pid, field, unit, value,
                         counterpart, comparable=False, reason=reason)
            if field == "entry_minute" and player and player.status != 16:
                row["state"], row["reason"] = "not_applicable", "starter_has_no_entry_minute"
            result["fields"].append(row)


def parity_markdown(report: dict) -> str:
    from html import escape

    def cell(value):
        return "—" if value is None else escape(str(value), quote=False).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    lines = ["# Conferência de campos entre save e MatchStats", "",
             "Auditoria somente leitura. Flags preservadas; xG e relógios de minutos não são declarados equivalentes."]
    for item in report["observations"]:
        lines += ["", f"## {cell(item['fileName'])}", "",
                  f"Carreira {item['careerId']} · corte {item['selectedSnapshotId']} · fixture {cell(item.get('fixtureId'))}", "",
                  f"Estado: {item['status']}; motivo: {cell(item['reason'])}.", "",
                  f"SHA-256: {item['saveSha256']}", "",
                  f"MatchStats: {cell(item.get('matchStatsSource'))}. Flags observadas: {cell(item['featureFlags'])}.", ""]
        if not item["fields"]:
            lines += ["Nenhum campo comparado neste arquivo; o motivo acima permanece explícito."]
            continue
        lines += [f"Estados dos campos: {cell(item['fieldStates'])}.", "",
                  f"Participação: {cell(item['participation'])}.", "",
                  "| Grupo | Equipe | Jogador | Campo | Save | MatchStats | Estado | Diferença numérica | Unidade da diferença |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in item["fields"]:
            lines.append("| " + " | ".join(cell(row[key]) for key in (
                "group", "teamEaId", "playerEaId", "field", "savedValue", "matchStatsValue", "state",
                "numericDifference", "differenceUnit")) + " |")
        lines += ["", "Cobertura, fontes e motivos por campo constam integralmente no JSON."]
    return "\n".join(lines) + "\n"
