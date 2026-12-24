"""Evidence-bounded professional commission analysis for Atlas careers."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import date
import urllib.error
import urllib.request
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable

from .commission_prompt_policy import (FORMATION_SLOTS, build_system_prompt, claim_signature, compatible_formations,
                                       is_generic_claim, report_focus, report_subject)
from .claim_binding import score_claim_bindings
from .commission_role_policy import (CROSS_ROLE_METRIC_FIELDS, goalkeeper_match_context,
                                     goalkeeper_opponent_xg_evidence, player_role,
                                     prompt_evidence, role_relevance_conflict)
from .positions import trusted_actual_position
from .metric_evidence import fixture_evidence, possession_summary, saved_possession_pct
from .fc26_save_possession import fixture_save_player_passes, snapshot_save_possession
from .pre_match_selection import APPROACHES, REASONS, fixture_calendar_source, selection_evidence, suggest_lineup, validate_lineup
from .llm_credentials import load_config
from .secret_protection import unprotect_secret
from .report_player_statistics import SAVE_PASS_FIELDS, player_statistics

MIN_USABLE_MINUTES = 300
MIN_USABLE_GAMES = 3
RELIABLE_MINUTES = 450
RELIABLE_GAMES = 5
METRIC_VERSION = 6
REPORT_VERSION = 37
MATCH_PLAYER_REPORT_CONTRACT = 9
MATCH_CONTEXT_REPORT_CONTRACT = 1
MATCH_REPORT_CONTRACT = 3
_MATCH_PLAYER_ADVICE_LANGUAGE = re.compile(
    r"\b(?:focar|foque|foco em|deve|devem|deveria|deveriam|precisa|precisam|"
    r"treinar|treine|priorizar|priorize|melhorar|melhore|evitar|aumentar|reduzir|"
    r"should|needs? to|need to|focus on|train|improve|prioriti[sz]e|"
    r"debería|deberían|debe|necesita|enfocarse|entrenar|mejorar|priorizar)\b",
    re.IGNORECASE,
)
try:
    _REPORT_WORKERS = max(1, min(6, int(os.environ.get("ATLAS_REPORT_WORKERS") or 3)))
except (TypeError, ValueError):
    _REPORT_WORKERS = 3
_REPORT_EXECUTOR = ThreadPoolExecutor(max_workers=_REPORT_WORKERS,
                                      thread_name_prefix="atlas-llm-report")
# Cloud providers tolerate parallel requests; a local GPU does not, so Ollama calls
# stay serialised even when several report jobs run at the same time.
_OLLAMA_REPORT_LOCK = Lock()
_REPORT_JOB_LOCK = Lock()
_REPORT_JOBS: dict[str, dict[str, Any]] = {}
_REPORT_JOB_KEYS: dict[str, str] = {}

STAT_FIELDS = (
    "npk_goals", "own_goals", "assists", "shots", "shots_on_target", "passes",
    "passes_completed", "tackles", "interceptions", "blocks", "clearances", "dribbles",
    "dribbles_completed", "crosses_attempted", "crosses_delivered", "key_passes",
    "possession_won", "possession_lost", "saves", "shots_against", "goals_conceded",
    "npk_expected_goals", "expected_assists", "game_rating", "man_of_the_match",
)

REPORT_TEAM_FIELDS = (
    "expected_goals_derived", "npk_expected_goals", "penalty_attempts_derived", "expected_assists",
    "shots", "shots_on_target", "xg_per_shot", "passes", "passes_completed", "pass_accuracy_pct_derived",
    "passes_under_pressure", "passes_completed_under_pressure", "pressure_pass_accuracy_pct", "key_passes",
    "tracker_completed_through_passes_including_lobbed", "dribbles", "dribbles_completed",
    "dribble_success_pct_derived", "crosses_attempted", "crosses_delivered", "cross_success_pct_derived",
    "possession_won", "possession_lost", "tackles", "interceptions", "blocks", "clearances",
    "defense_duels_attempted", "defense_duels_won", "defense_duel_success_pct_derived",
    "aerial_duels_attempted", "aerial_duels_won", "aerial_duel_success_pct_derived",
    "fouls_committed", "saves", "shots_against", "saving_shots_on_target", "goals_conceded",
)
REPORT_PLAYER_FIELDS = (
    "minutes_played", "game_rating", "goals_derived", "npk_goals", "assists", "npk_expected_goals",
    "expected_assists", "xg_plus_xa_per90", "xg_per_shot", "npk_finishing_delta", "shots",
    "shots_on_target", "key_passes", "passes", "passes_completed", "pass_accuracy_pct_derived",
    "passes_under_pressure", "passes_completed_under_pressure", "pressure_pass_accuracy_pct", "tracker_completed_through_passes_including_lobbed",
    "dribbles_completed", "possession_won", "possession_lost", "possession_balance", "tackles",
    "interceptions", "blocks", "clearances", "defense_duels_attempted", "defense_duels_won",
    "defense_duel_success_pct_derived", "aerial_duels_attempted", "aerial_duels_won",
    "aerial_duel_success_pct_derived", "fouls_committed", "saves", "shots_against", "goals_conceded",
)


def assess_sample(minutes: int, valid_games: int) -> dict[str, Any]:
    minutes, valid_games = max(0, int(minutes or 0)), max(0, int(valid_games or 0))
    usable = minutes >= MIN_USABLE_MINUTES and valid_games >= MIN_USABLE_GAMES
    reliable = minutes >= RELIABLE_MINUTES and valid_games >= RELIABLE_GAMES
    if reliable:
        code, label, scope = "confiavel", "Amostra confiável", "ranking_principal"
    elif usable:
        code, label, scope = "recorte_util", "Recorte utilizável", "ranking_principal"
    elif minutes <= 0:
        code, label, scope = "sem_minutagem", "Sem minutagem", "fora_de_ranking"
    elif minutes < 90:
        code, label, scope = "amostra_minima", "Amostra mínima (<90 min) — não conclusiva", "sinal_amostra_curta"
    elif minutes < 180:
        code, label, scope = "amostra_muito_curta", "Amostra muito curta (90–179 min) — não conclusiva", "sinal_amostra_curta"
    elif minutes < MIN_USABLE_MINUTES:
        code, label, scope = "amostra_curta", "Amostra curta (180–299 min) — ampliar teste", "sinal_amostra_curta"
    else:
        code, label, scope = "jogos_insuficientes", "Minutos suficientes, mas jogos válidos insuficientes", "sinal_amostra_curta"
    return {"usable": usable, "reliable": reliable, "code": code, "label": label, "scope": scope}


def _weighted_rating(rows: list[dict[str, Any]]) -> float | None:
    rated = [(float(r["rating"]), max(1, int(r.get("minutes_played", r.get("minutes")) or 0)))
             for r in rows if r.get("rating") is not None]
    total = sum(weight for _, weight in rated)
    return round(sum(rating * weight for rating, weight in rated) / total, 2) if total else None


def _sporting_order(row: dict[str, Any]) -> tuple[str, str, int, str]:
    """Fixture date/time and numeric id win over a lexical fixture key."""
    return (str(row.get("fixture_date") or row.get("date") or ""),
            str(row.get("fixture_time") or ""), int(row.get("fixture_id") or 0),
            str(row.get("fixture_key") or ""))


def _float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _compact_metrics(stats: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {key: stats[key] for key in fields if key in stats and stats[key] is not None}


def _mean_metric_rows(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> dict[str, Any]:
    means: dict[str, Any] = {}
    for field in fields:
        values = [_float((row.get("stats") or {}).get(field)) for row in rows]
        values = [value for value in values if value is not None]
        if values:
            means[field] = round(sum(values) / len(values), 3)
    return {"matches": len(rows), "metric_match_counts": {
        field: sum(_float((row.get("stats") or {}).get(field)) is not None for row in rows)
        for field in means
    }, "metrics_per_match": means}


def _normalize_report_clarifications(value: Any) -> list[dict[str, str]]:
    """Bound coach-supplied context before including it in a local LLM request."""
    if value in (None, []):
        return []
    if not isinstance(value, list):
        raise ValueError("Coach clarifications must be a list of question/answer pairs.")
    cleaned = []
    for item in value[:6]:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()[:280]
        answer = str(item.get("answer") or "").strip()[:1000]
        if question and answer:
            cleaned.append({"question": question, "answer": answer})
    if sum(len(item["answer"]) for item in cleaned) > 3600:
        raise ValueError("Coach clarifications exceed the 3,600 character limit.")
    return cleaned


def _coach_can_answer_information_request(question: str, reason: str) -> bool:
    """Only expose requests for qualitative context a coach can supply, not Atlas metrics."""
    text = f"{question} {reason}".casefold()
    question_text = str(question or "").casefold()
    atlas_data_terms = (
        "statistic", "statistics", "metric", "average", "last five", "last 5", "season average",
        "recent history", "recent record", "matches against", "performance in the last", "appearances",
        "minutes played", "goals", "xg", "expected goals", "shots", "passes", "tackles", "interceptions",
        "percentile", "rating", "média", "estatística", "métric", "últimas cinco", "últimos cinco",
        "últimas 5", "últimos 5", "média da temporada", "histórico recente", "desempenho nas últimas",
        "desempenho nos últimos", "partidas contra", "jogos contra", "minutos jogados", "gols", "remates",
        "finalizações", "passes", "desarmes", "interceptações", "nota média", "promedio", "estadística",
        "últimos cinco partidos", "últimas cinco partidas", "historial reciente", "rendimiento en los últimos",
        "minutos jugados", "goles", "tiros", "pases", "entradas", "intercepciones",
    )
    asks_about_recorded_coach_context = any(term in question_text for term in (
        "what was the intended", "what instruction did you", "what instructions did you",
        "instruction did you give", "what did you ask", "was the team instructed", "did you instruct", "did you ask the team",
        "qual era o plano", "qual instrução você", "qual instrucao voce", "que instrução você",
        "que instrucao voce", "o que você orientou", "o que voce orientou", "houve ajuste tático",
        "houve ajuste tatico", "qual foi o plano", "qué instrucción diste", "qué instrucciones diste",
        "cuál era el plan", "qué pediste al equipo", "se indicó al equipo"))
    return asks_about_recorded_coach_context and not any(term in text for term in atlas_data_terms)


def _prior_match_context(conn: Any, career_id: int, snapshot: Any, fixture_id: int,
                         managed_team_id: int, match_date: str) -> dict[str, Any]:
    """Build pre-match references from complete exports visible in this career snapshot only."""
    from .match_stats import detailed_match_teams, linked_match_export

    rows = conn.execute(
        """SELECT DISTINCT fo.fixture_id,fo.date,fo.home_team_name,fo.away_team_name,
                  fo.home_score,fo.away_score,f.home_team_ea_id,f.away_team_ea_id,
                  e.id export_id,e.snapshot_id export_snapshot_id
             FROM fixture_observations fo
             JOIN fixtures f ON f.id=fo.fixture_id
             JOIN match_stat_exports e ON e.fixture_id=f.id AND e.career_id=?
                  AND e.linkage_status='linked' AND e.export_status IN
                      ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
                  AND (e.superseded_by_export_id IS NULL OR EXISTS (
                      SELECT 1 FROM match_stat_exports successor
                      JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                      WHERE successor.id=e.superseded_by_export_id
                        AND successor_snapshot.import_sequence>?))
             JOIN snapshots source_snapshot ON source_snapshot.id=e.snapshot_id
             WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1
               AND fo.fixture_id<>? AND fo.date<?
               AND (f.home_team_ea_id=? OR f.away_team_ea_id=?)
               AND source_snapshot.career_id=? AND source_snapshot.season_index=?
               AND source_snapshot.import_sequence<=?
             ORDER BY fo.date DESC,fo.fixture_id DESC""",
        (career_id, int(snapshot["import_sequence"]), int(snapshot["id"]), fixture_id, match_date,
         managed_team_id, managed_team_id,
         career_id, int(snapshot["season_index"]), int(snapshot["import_sequence"])),
    ).fetchall()
    history: list[dict[str, Any]] = []
    for row in rows:
        export = linked_match_export(conn, int(row["fixture_id"]), career_id=career_id,
                                     as_of_import_sequence=int(snapshot["import_sequence"]),
                                     season_index=int(snapshot["season_index"]))
        if not export or export["id"] != row["export_id"]:
            continue
        teams = detailed_match_teams(conn, export["id"])
        own = next((team for team in teams if int(team.get("teamEaId") or -1) == managed_team_id), None)
        opponent = next((team for team in teams if team is not own), None)
        if not own or not opponent:
            continue
        home = int(row["home_team_ea_id"] or -1) == managed_team_id
        history.append({
            "fixture_id": int(row["fixture_id"]), "date": row["date"],
            "opponent": row["away_team_name"] if home else row["home_team_name"],
            "venue": "home" if home else "away",
            "score": [row["home_score"], row["away_score"]],
            "goals_for": row["home_score"] if home else row["away_score"],
            "goals_against": row["away_score"] if home else row["home_score"],
            "team_stats": _compact_metrics(own.get("stats") or {}, REPORT_TEAM_FIELDS),
            "opponent_stats": _compact_metrics(opponent.get("stats") or {}, REPORT_TEAM_FIELDS),
        })
    recent = history[:5]
    metric_fields = ("expected_goals_derived", "npk_expected_goals", "shots", "shots_on_target",
                     "expected_assists", "passes", "pass_accuracy_pct_derived", "key_passes",
                     "tracker_completed_through_passes_including_lobbed", "dribbles_completed",
                     "possession_won", "possession_lost", "tackles", "interceptions", "blocks", "clearances")
    own_rows = [{"stats": row["team_stats"]} for row in history]
    against_rows = [{"stats": row["opponent_stats"]} for row in history]
    splits: dict[str, Any] = {}
    for venue in ("home", "away"):
        split = [row for row in history if row["venue"] == venue]
        if split:
            splits[venue] = {"for": _mean_metric_rows([{"stats": row["team_stats"]} for row in split], metric_fields),
                             "against": _mean_metric_rows([{"stats": row["opponent_stats"]} for row in split], metric_fields)}
    def goals_mean(rows: list[dict[str, Any]], field: str) -> float | None:
        values = [float(row[field]) for row in rows if row.get(field) is not None]
        return round(sum(values) / len(values), 3) if values else None
    return {
        "lookback_matches": len(history),
        "recent_five": [{"fixture_id": row["fixture_id"], "date": row["date"], "opponent": row["opponent"],
                          "venue": row["venue"], "score": row["score"]} for row in recent],
        "season_to_date_reference": {"for": _mean_metric_rows(own_rows, metric_fields),
                                     "against": _mean_metric_rows(against_rows, metric_fields),
                                     "goals_for_per_match": goals_mean(history, "goals_for"),
                                     "goals_against_per_match": goals_mean(history, "goals_against")},
        "last_five_reference": {"for": _mean_metric_rows([{"stats": row["team_stats"]} for row in recent], metric_fields),
                                "against": _mean_metric_rows([{"stats": row["opponent_stats"]} for row in recent], metric_fields),
                                "goals_for_per_match": goals_mean(recent, "goals_for"),
                                "goals_against_per_match": goals_mean(recent, "goals_against")},
        "venue_splits": splits,
        "source_note": "Only completed linked exports dated before this fixture, from this career and available by the selected snapshot; missing metrics remain absent.",
    }


def _prior_player_context(conn: Any, career_id: int, snapshot: Any, fixture_id: int,
                          managed_team_id: int, match_date: str,
                          player_ids: list[int]) -> list[dict[str, Any]]:
    """Summarize each selected player's last five valid pre-match MatchStats rows."""
    if not player_ids:
        return []
    from .match_stats import aggregate_detailed_stats

    placeholders = ",".join("?" for _ in player_ids)
    rows = conn.execute(
        f"""SELECT d.player_ea_id,d.minutes_played,d.stats_json,fo.date,fo.fixture_id,
                   p.actual_position,p.actual_position_source,ps.display_name,ps.primary_position
              FROM match_stat_exports e
              JOIN snapshots source_snapshot ON source_snapshot.id=e.snapshot_id
              JOIN fixtures f ON f.id=e.fixture_id
              JOIN fixture_observations fo ON fo.snapshot_id=? AND fo.fixture_id=e.fixture_id
                   AND fo.is_completed=1 AND fo.date<?
              JOIN match_player_detailed_stats d ON d.export_id=e.id
              LEFT JOIN player_match_performances p ON p.snapshot_id=? AND p.fixture_key=f.fixture_key
                   AND p.player_ea_id=d.player_ea_id
              LEFT JOIN player_states ps ON ps.snapshot_id=e.snapshot_id AND ps.ea_player_id=d.player_ea_id
             WHERE e.career_id=? AND e.fixture_id<>? AND e.linkage_status='linked'
               AND e.export_status IN ('complete_participant_export',
                   'participant_export_complete_with_unresolved_nonparticipant')
               AND (e.superseded_by_export_id IS NULL OR EXISTS (
                   SELECT 1 FROM match_stat_exports successor
                   JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                   WHERE successor.id=e.superseded_by_export_id
                     AND successor_snapshot.import_sequence>?))
               AND source_snapshot.career_id=? AND source_snapshot.import_sequence<=?
               AND source_snapshot.season_index=?
               AND (e.team0_ea_id=? OR e.team1_ea_id=?)
               AND d.team_index=CASE WHEN e.team0_ea_id=? THEN 0 ELSE 1 END
               AND d.player_ea_id IN ({placeholders})
             ORDER BY fo.date DESC,e.fixture_id DESC""",
        (int(snapshot["id"]), match_date, int(snapshot["id"]), career_id, fixture_id,
         int(snapshot["import_sequence"]),
         career_id, int(snapshot["import_sequence"]), int(snapshot["season_index"]), managed_team_id, managed_team_id,
         managed_team_id, *player_ids),
    ).fetchall()
    grouped: dict[int, list[Any]] = defaultdict(list)
    for row in rows:
        player_id = int(row["player_ea_id"])
        if len(grouped[player_id]) >= 5:
            continue
        stats = json.loads(row["stats_json"] or "{}")
        minutes = int(row["minutes_played"] or stats.get("minutes_played") or 0)
        if minutes < 15 and not any(_float(stats.get(key)) and float(stats.get(key) or 0) > 0
                                    for key in ("goals_derived", "npk_goals", "own_goals", "pk_goals", "assists")):
            continue
        grouped[player_id].append({"date": row["date"], "fixture_id": int(row["fixture_id"]),
                                   "minutes": minutes, "stats": stats,
                                   "position": trusted_actual_position(row["actual_position"], row["actual_position_source"]),
                                   "registered_position": row["primary_position"], "name": row["display_name"]})
    result = []
    for player_id, appearances in grouped.items():
        stats = aggregate_detailed_stats([item["stats"] for item in appearances])
        position_minutes: dict[str, int] = defaultdict(int)
        for appearance in appearances:
            if appearance["position"]:
                position_minutes[str(appearance["position"]).upper()] += appearance["minutes"]
        result.append({"player_ea_id": player_id, "name": appearances[0]["name"],
                       "registered_position": appearances[0]["registered_position"],
                       "observed_position_minutes": dict(sorted(position_minutes.items())),
                       "valid_appearances": len(appearances), "minutes": stats.get("minutes_played"),
                       "rating": stats.get("average_rating"),
                       "stats": _compact_metrics(stats, REPORT_PLAYER_FIELDS),
                       "match_dates": [item["date"] for item in appearances]})
    return sorted(result, key=lambda item: str(item.get("name") or "").casefold())


def _sum_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    valid_games = 0
    for row in rows:
        stats = row.get("stats") or {}
        if int(row.get("minutes") or 0) >= 15 or any(int(stats.get(field) or 0) > 0 for field in ("npk_goals", "own_goals", "pk_goals", "assists")):
            valid_games += 1
        for field in STAT_FIELDS:
            value = stats.get(field)
            if value is None:
                continue
            if field == "man_of_the_match":
                totals[field] += int(bool(value))
            else:
                parsed = _float(value)
                if parsed is not None:
                    totals[field] += parsed
                    counts[field] += 1
    # xG/xA are not made zero where the source omitted them.
    out = {key: round(value, 3) if key in {"npk_expected_goals", "expected_assists"} else int(value) if value.is_integer() else round(value, 2)
           for key, value in totals.items()}
    for key in ("npk_expected_goals", "expected_assists"):
        if counts[key] == 0:
            out[key] = None
    mins = sum(int(r.get("minutes") or 0) for r in rows)
    for source, dest in (("npk_goals", "goals_per90"), ("assists", "assists_per90"),
                         ("npk_expected_goals", "xg_per90"), ("expected_assists", "xa_per90")):
        out[dest] = round(out[source] * 90 / mins, 2) if mins and out.get(source) is not None else None
    out["minutes"] = mins
    out["appearances"] = len(rows)
    # Reuse MatchStats' complete-component gate: marginal totals from different
    # appearances cannot support a rate, even when both sums happen to exist.
    from .match_stats import _recalculate_rates
    rates = {**out, "metricCoverage": dict(counts), "matches": len(rows)}
    _recalculate_rates(rates)
    out["pass_accuracy_pct"] = rates["pass_accuracy_pct_derived"]
    out["shot_accuracy_pct"] = rates["shot_accuracy_pct"]
    out["average_rating"] = round(sum(float(r["rating"]) for r in rows if r.get("rating") is not None) / len([r for r in rows if r.get("rating") is not None]), 2) if any(r.get("rating") is not None for r in rows) else None
    out["valid_games"] = valid_games
    out["sample"] = assess_sample(mins, valid_games)
    return out


def _position_group(pos: str | None) -> str:
    p = str(pos or "").upper().strip()
    if p == "GK": return "Goleiro"
    if p in {"CB", "LCB", "RCB", "SW"}: return "Zagueiro"
    if p in {"LB", "LWB"}: return "Corredor esquerdo defensivo"
    if p in {"RB", "RWB"}: return "Corredor direito defensivo"
    if p in {"LDM", "RDM", "CDM"}: return "Volante"
    if p in {"LCM", "RCM", "CM"}: return "Meio-campo central"
    if p in {"LAM", "RAM", "CAM"}: return "Meia ofensivo"
    if p in {"LM", "LW"}: return "Corredor esquerdo ofensivo"
    if p in {"RM", "RW"}: return "Corredor direito ofensivo"
    if p in {"LS", "RS", "ST", "CF", "LF", "RF"}: return "Atacante"
    return "N/D"


def _cohort_comparisons(players: list[dict[str, Any]], cohort_key: str) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for player in players:
        label = player.get(cohort_key) or "N/D"
        if label != "N/D" and player.get("detailed_stats"):
            groups[label].append(player)
    result = []
    for label, members in sorted(groups.items()):
        cohort = _sum_stats([row for p in members for row in p["detailed_stats"]])
        result.append({"position": label, "players": len(members), "matches": cohort["appearances"],
                       "minutes": cohort["minutes"], "goals_per90": cohort["goals_per90"],
                       "xg_per90": cohort["xg_per90"], "xa_per90": cohort["xa_per90"],
                       "average_rating": cohort["average_rating"], "sample": cohort["sample"]})
    return result


def _function_comparisons(detailed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in detailed:
        label = row.get("position")
        if label and label != "N/D" and row.get("match_position"):
            groups[label].append(row)
    result = []
    for label, rows in sorted(groups.items()):
        totals = _sum_stats(rows)
        result.append({"position": label, "players": len({int(r["player_ea_id"]) for r in rows}),
                       "matches": totals["appearances"], "minutes": totals["minutes"],
                       "goals_per90": totals["goals_per90"], "xg_per90": totals["xg_per90"],
                       "xa_per90": totals["xa_per90"], "average_rating": _weighted_rating(rows),
                       "sample": totals["sample"]})
    return result


def _season_date_bounds(conn: Any, career_id: int, season_index: int) -> tuple[str | None, str | None]:
    rows = conn.execute(
        "SELECT season_index,MIN(career_date) first_date FROM snapshots WHERE career_id=? GROUP BY season_index ORDER BY season_index",
        (career_id,),
    ).fetchall()
    starts = [(int(row["season_index"]), str(row["first_date"] or "")) for row in rows]
    start = next((value for index, value in starts if index == int(season_index)), None)
    following = next((value for index, value in starts if index > int(season_index)), None)
    return start, following


def analyze_team_identity(conn: Any, career_id: int, snapshot_id: int,
                          through_fixture_id: int | None = None) -> dict[str, Any]:
    """Describe the team's statistical profile without inventing possession or tactics."""
    snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if not snapshot:
        raise ValueError("Snapshot does not belong to the selected career.")
    team_id = int(snapshot["managed_team_ea_id"] or -1)
    season_start, next_season_start = _season_date_bounds(conn, career_id, int(snapshot["season_index"]))
    checkpoint_date = None
    if through_fixture_id is not None:
        checkpoint = conn.execute(
            "SELECT date FROM fixture_observations WHERE snapshot_id=? AND fixture_id=? AND managed_team_involved=1 AND is_completed=1",
            (snapshot_id, int(through_fixture_id)),
        ).fetchone()
        if not checkpoint or not checkpoint["date"]:
            raise ValueError("The selected team checkpoint has no reliable fixture date.")
        checkpoint_date = str(checkpoint["date"])
    available_tables = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    have_matchstats = {"match_stat_exports", "match_team_detailed_stats"}.issubset(available_tables)
    detail_columns = ("f.home_team_ea_id,f.away_team_ea_id,fo.home_score,fo.away_score,t.team_ea_id,t.stats_json"
                      if have_matchstats else
                      "NULL home_team_ea_id,NULL away_team_ea_id,NULL home_score,NULL away_score,NULL team_ea_id,NULL stats_json")
    export_join = """JOIN fixtures f ON f.id=fo.fixture_id
             LEFT JOIN match_stat_exports e ON e.id=(
                  SELECT candidate.id FROM match_stat_exports candidate
                  JOIN snapshots source_snapshot ON source_snapshot.id=candidate.snapshot_id
                  WHERE candidate.fixture_id=f.id AND candidate.career_id=f.career_id
                    AND source_snapshot.career_id=f.career_id AND source_snapshot.season_index=?
                    AND source_snapshot.import_sequence<=?
                    AND candidate.linkage_status='linked' AND candidate.export_status IN
                        ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
                    AND (candidate.superseded_by_export_id IS NULL OR EXISTS (
                        SELECT 1 FROM match_stat_exports successor
                        JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                        WHERE successor.id=candidate.superseded_by_export_id
                          AND successor_snapshot.import_sequence>?))
                  ORDER BY source_snapshot.import_sequence DESC,candidate.id DESC LIMIT 1)
             LEFT JOIN match_team_detailed_stats t ON t.export_id=e.id""" if have_matchstats else ""
    export_params = (snapshot["season_index"], snapshot["import_sequence"], snapshot["import_sequence"]) if have_matchstats else ()
    rows = conn.execute(
        f"""SELECT fo.fixture_id,fo.date,{detail_columns}
             FROM fixture_observations fo
             {export_join}
             WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1
               AND (? IS NULL OR fo.date>=?) AND (? IS NULL OR fo.date<?)
               AND (? IS NULL OR fo.date<? OR fo.fixture_id=?)
             ORDER BY fo.date,fo.fixture_id""",
        (*export_params, snapshot_id, season_start, season_start, next_season_start, next_season_start,
         checkpoint_date, checkpoint_date, int(through_fixture_id or -1)),
    ).fetchall()
    by_fixture: dict[int, dict[str, Any]] = {}
    for row in rows:
        fixture_id = int(row["fixture_id"])
        item = by_fixture.setdefault(fixture_id, {"fixture_id": fixture_id, "date": row["date"],
            "home_score": row["home_score"],
            "away_score": row["away_score"], "home_team_ea_id": row["home_team_ea_id"],
            "away_team_ea_id": row["away_team_ea_id"], "teams": {}})
        if row["team_ea_id"] is not None and row["stats_json"]:
            item["teams"][int(row["team_ea_id"])] = json.loads(row["stats_json"] or "{}")
    completed = list(by_fixture.values())
    detailed_rows: list[dict[str, Any]] = []
    for item in completed:
        own = item["teams"].get(team_id)
        opponent_id = item["away_team_ea_id"] if int(item["home_team_ea_id"] or -1) == team_id else item["home_team_ea_id"]
        opponent = item["teams"].get(int(opponent_id or -1))
        if not own:
            continue
        goals_for = item["home_score"] if int(item["home_team_ea_id"] or -1) == team_id else item["away_score"]
        goals_against = item["away_score"] if int(item["home_team_ea_id"] or -1) == team_id else item["home_score"]
        detailed_rows.append({"fixture_id": item["fixture_id"], "date": item["date"], "own": own, "opponent": opponent,
                              "goals_for": goals_for, "goals_against": goals_against})

    def average(field: str, source: str = "own") -> float | None:
        values = [_float((row.get(source) or {}).get(field)) for row in detailed_rows]
        values = [value for value in values if value is not None]
        return round(sum(values) / len(values), 2) if values else None

    def ratio(numerator: str, denominator: str, source: str = "own") -> float | None:
        paired = [(_float((row.get(source) or {}).get(numerator)),
                   _float((row.get(source) or {}).get(denominator))) for row in detailed_rows]
        paired = [(top, bottom) for top, bottom in paired if top is not None and bottom is not None]
        top = sum(value for value, _ in paired)
        bottom = sum(value for _, value in paired)
        return round(top * 100 / bottom, 1) if bottom else None

    saved = snapshot_save_possession(conn, snapshot)
    possession = possession_summary(saved_possession_pct(saved.get(fid), team_id) for fid in by_fixture)
    metrics = {
        "passes_per_match": average("passes"),
        "pass_accuracy_pct": ratio("passes_completed", "passes"),
        "dribbles_completed_per_match": average("dribbles_completed"),
        "crosses_attempted_per_match": average("crosses_attempted"),
        "through_passes_per_match": average("tracker_completed_through_passes_including_lobbed"),
        "shots_per_match": average("shots"),
        "npk_xg_per_match": average("npk_expected_goals"),
        "tackles_per_match": average("tackles"),
        "interceptions_per_match": average("interceptions"),
        "possession_share_pct": possession["averagePct"],
    }
    metric_coverage = {
        key: {"covered_matches": sum(
            _float((row.get("own") or {}).get(field)) is not None for row in detailed_rows),
              "fixture_ids": [row["fixture_id"] for row in detailed_rows
                              if _float(row["own"].get(field)) is not None],
              "zero_matches": sum(_float(row["own"].get(field)) == 0 for row in detailed_rows),
              "completed_matches": len(completed)}
        for key, field in (
            ("passes_per_match", "passes"), ("dribbles_completed_per_match", "dribbles_completed"),
            ("crosses_attempted_per_match", "crosses_attempted"),
            ("through_passes_per_match", "tracker_completed_through_passes_including_lobbed"),
            ("shots_per_match", "shots"), ("npk_xg_per_match", "npk_expected_goals"),
            ("tackles_per_match", "tackles"), ("interceptions_per_match", "interceptions"))
    }
    metric_coverage["pass_accuracy_pct"] = {
        "covered_matches": sum(
            _float(row["own"].get("passes_completed")) is not None
            and _float(row["own"].get("passes")) is not None for row in detailed_rows),
        "completed_matches": len(completed),
        "fixture_ids": [row["fixture_id"] for row in detailed_rows
                        if _float(row["own"].get("passes_completed")) is not None
                        and _float(row["own"].get("passes")) is not None],
        "numerator": sum(_float(row["own"].get("passes_completed")) for row in detailed_rows
                         if _float(row["own"].get("passes_completed")) is not None
                         and _float(row["own"].get("passes")) is not None),
        "denominator": sum(_float(row["own"].get("passes")) for row in detailed_rows
                           if _float(row["own"].get("passes_completed")) is not None
                           and _float(row["own"].get("passes")) is not None),
        "zero_matches": sum(_float(row["own"].get("passes_completed")) == 0
                            and (_float(row["own"].get("passes")) or 0) > 0 for row in detailed_rows),
    }
    metric_coverage["possession_share_pct"] = {"covered_matches": possession["coveredMatches"],
                                               "fixture_ids": [fid for fid in by_fixture
                                                               if saved_possession_pct(saved.get(fid), team_id) is not None],
                                               "zero_matches": sum(saved_possession_pct(saved.get(fid), team_id) == 0
                                                                   for fid in by_fixture),
                                               "completed_matches": len(completed), "source": possession["source"]}

    # Preserve the compact public coverage contract; the audit also needs the
    # actual paired fixture sample and ratio denominator from this producer.
    metric_samples = metric_coverage
    metric_coverage = {key: {name: value for name, value in sample.items()
                             if name in {"covered_matches", "completed_matches", "source"}}
                       for key, sample in metric_samples.items()}

    # Compare lower and upper thirds of the observed opposition shot-volume ranks.
    ranked = sorted((row for row in detailed_rows if row.get("opponent") and row["opponent"].get("shots") is not None),
                    key=lambda row: (float(row["opponent"]["shots"]), str(row.get("date") or ""), row["fixture_id"]))
    cohort_size = len(ranked) // 3
    cohorts = []
    if cohort_size >= 5:
        groups = [("Adversários com menor volume de finalizações", ranked[:cohort_size]),
                  ("Adversários com maior volume de finalizações", ranked[-cohort_size:])]
        for label, group in groups:
            points, goal_difference, xg_differences = [], [], []
            for row in group:
                own, opp = row["own"], row["opponent"]
                own_goals = int(row.get("goals_for") or 0)
                opp_goals = int(row.get("goals_against") or 0)
                points.append(3 if own_goals > opp_goals else 1 if own_goals == opp_goals else 0)
                goal_difference.append(own_goals - opp_goals)
                own_xg, opp_xg = _float(own.get("npk_expected_goals")), _float(opp.get("npk_expected_goals"))
                if own_xg is not None and opp_xg is not None:
                    xg_differences.append(own_xg - opp_xg)
            cohorts.append({"opponent_profile": label, "matches": len(group),
                            "points_per_match": round(sum(points) / len(points), 2),
                            "goal_difference_per_match": round(sum(goal_difference) / len(goal_difference), 2),
                            "xg_difference_per_match": round(sum(xg_differences) / len(xg_differences), 2) if xg_differences else None,
                            "opponent_shots_avg": round(sum(float(row["opponent"]["shots"]) for row in group) / len(group), 2)})
        cohorts.sort(key=lambda row: (row["points_per_match"], row["goal_difference_per_match"]))
        cohorts[0]["reading"] = "maior_dificuldade_observada"
        cohorts[-1]["reading"] = "maior_facilidade_observada"

    return {"career_id": int(career_id), "snapshot_id": int(snapshot_id),
            "season_index": int(snapshot["season_index"]), "team_name": snapshot["managed_team_name"],
            "completed_matches": len(completed), "detailed_matches": len(detailed_rows),
            "completed_fixture_ids": sorted(by_fixture),
            "coverage_pct": round(100 * len(detailed_rows) / len(completed), 1) if completed else None,
            "metrics": metrics, "metric_coverage": metric_coverage, "opponent_profiles": cohorts,
            "metric_samples": metric_samples,
            "style_sample_sufficient": len(detailed_rows) >= 5,
            "sample_note": "Amostra utilizável a partir de 5 partidas completas; sem isso, estilo e perfis ficam inconclusivos.",
            "unavailable": (["posse de bola percentual"] if not possession["coveredMatches"] else [])
                           + ["pressão alta", "altura da linha", "formação inicial, quando não exportada"],
            "as_of_fixture_id": int(through_fixture_id) if through_fixture_id is not None else None,
            "as_of_date": checkpoint_date or str(snapshot["career_date"] or ""),
            "same_day_order": "only the selected fixture is included on its date; other same-day fixtures have no inferred order" if checkpoint_date else None}


def analyze_players(players: list[dict[str, Any]], performances: list[dict[str, Any]], detailed: list[dict[str, Any]] | None = None, coverage: dict[str, Any] | None = None) -> dict[str, Any]:
    detailed = detailed or []
    coverage = coverage or {}
    by_player: dict[int, list[dict[str, Any]]] = defaultdict(list)
    detail_by_player: dict[int, list[dict[str, Any]]] = defaultdict(list)
    detail_by_player_fixture: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in performances:
        if row.get("player_ea_id") is not None:
            by_player[int(row["player_ea_id"])].append(row)
    for row in detailed:
        if row.get("player_ea_id") is not None:
            player_id = int(row["player_ea_id"])
            detail_by_player[player_id].append(row)
            if row.get("fixture_key"):
                detail_by_player_fixture[(player_id, str(row["fixture_key"]))].append(row)

    result = []
    total_appearances = 0
    for player in players:
        player_id = int(player["ea_player_id"])
        rows = sorted(by_player.get(player_id, []), key=_sporting_order)
        valid = []
        for row in rows:
            minutes = int(row.get("minutes_played") or 0)
            detail_stats = [item.get("stats") or {} for item in detail_by_player_fixture.get(
                (player_id, str(row.get("fixture_key") or "")), [])]
            recorded_contribution = any(
                _float(stats.get(field)) is not None and float(stats.get(field) or 0) > 0
                for stats in detail_stats for field in ("npk_goals", "own_goals", "pk_goals", "assists")
            )
            # Hub counts a starter, 15+ minutes, or a recorded goal/assist as a valid appearance.
            # Starter status is not exported by Atlas; use only available minutes and MatchStats events.
            if minutes >= 15 or recorded_contribution:
                valid.append(row)
        minutes = sum(max(0, int(r.get("minutes_played") or 0)) for r in rows)
        latest_five = valid[-5:]
        season_rating, recent_rating = _weighted_rating(valid), _weighted_rating(latest_five)
        sample = assess_sample(minutes, len(valid))
        delta = round(recent_rating - season_rating, 2) if recent_rating is not None and season_rating is not None else None
        if not sample["usable"]:
            moment = "Sinal insuficiente" if recent_rating is not None else "Sem dados de forma"
            recommendation = "Ampliar amostra antes de decidir" if recent_rating is not None else "Sem recomendação: faltam dados"
        elif delta is not None and delta >= 0.3:
            moment, recommendation = "Em alta", "Manter em observação competitiva"
        elif delta is not None and delta <= -0.3:
            moment, recommendation = "Em queda", "Acompanhar a recuperação da forma"
        else:
            moment, recommendation = "Estável", "Manter acompanhamento"
        detailed_rows = detail_by_player.get(player_id, [])
        detail_totals = _sum_stats(detailed_rows)
        # Each trusted position describes the entire appearance. Do not split an
        # appearance into phases when minutes by phase were not captured.
        role_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
        covered_fixtures: set[str] = set()
        for row in rows:
            position = trusted_actual_position(row.get("actual_position"), row.get("actual_position_source"))
            if position and _position_group(position) != "N/D":
                role_rows[_position_group(position)].append(row)
                if row.get("fixture_key"):
                    covered_fixtures.add(str(row["fixture_key"]))
        for row in detailed_rows:
            position = row.get("match_position")
            fixture_key = str(row.get("fixture_key") or "")
            if position and _position_group(position) != "N/D" and fixture_key not in covered_fixtures:
                role_rows[_position_group(position)].append({
                    "minutes_played": row.get("minutes"), "rating": row.get("rating"),
                    "date": row.get("date"), "fixture_key": fixture_key,
                })
                if fixture_key:
                    covered_fixtures.add(fixture_key)
        role_evidence = [{"position": label, "matches": len(items),
                          "minutes": sum(max(0, int(item.get("minutes_played") or 0)) for item in items),
                          "average_rating": _weighted_rating(items),
                          "source": "trusted match position"}
                         for label, items in role_rows.items()]
        role_evidence.sort(key=lambda item: (-item["minutes"], -item["matches"], item["position"]))
        dominant_role = role_evidence[0]["position"] if role_evidence else None
        registered_position = player.get("primary_position") or "N/D"
        total_appearances += len(rows)
        result.append({
            "player_ea_id": player_id, "display_name": player.get("display_name") or "N/D",
            "position": registered_position, "hierarchy": None, "hierarchy_label": "N/D — não registrada no Atlas",
            "appearances": len(rows), "valid_form_games": len(valid), "minutes": minutes,
            "season_rating": season_rating, "recent_rating": recent_rating, "recent_appearances": len(latest_five),
            "recent_delta": delta, "sample": sample, "moment": moment, "recommendation": recommendation,
            "goals": detail_totals.get("npk_goals"), "assists": detail_totals.get("assists"),
            "detailed_stats": detailed_rows, "metrics": detail_totals,
            "match_position": dominant_role, "observed_roles": role_evidence,
            "position_sample_source": "posição observada em atuação com origem confiável" if role_evidence else "sem posição observada confiável",
            "minutes_decision": {"status": "abstain", "reason": "hierarquia formal não registrada"},
            "recent_fixtures": [{"fixture_key": r.get("fixture_key"), "date": r.get("fixture_date") or r.get("date"),
                                 "time": r.get("fixture_time"), "minutes": r.get("minutes_played"), "rating": r.get("rating")}
                                for r in reversed(latest_five)],
            "latest_date": rows[-1].get("date") if rows else None,
            "source": "player_match_performances" if rows else None,
        })

    result.sort(key=lambda p: (p["recent_rating"] is None, -(p["recent_rating"] or 0), p["display_name"].casefold()))
    position_comparisons = _cohort_comparisons(result, "position")
    function_comparisons = _function_comparisons(detailed)
    for player in result:
        role = player.get("match_position")
        own = next((item for item in player["observed_roles"] if item["position"] == role), None)
        if not own or own["minutes"] < RELIABLE_MINUTES or own["matches"] < RELIABLE_GAMES:
            player["functional_rival"] = {"status": "insufficient_sample", "position": role,
                                          "minimum_minutes": RELIABLE_MINUTES, "minimum_matches": RELIABLE_GAMES}
            continue
        peers = [(candidate, next((item for item in candidate["observed_roles"] if item["position"] == role), None))
                 for candidate in result if candidate["player_ea_id"] != player["player_ea_id"] and candidate.get("match_position") == role]
        eligible = [(candidate, item) for candidate, item in peers if item and item["minutes"] >= RELIABLE_MINUTES
                    and item["matches"] >= RELIABLE_GAMES and item["average_rating"] is not None]
        if not eligible or own["average_rating"] is None:
            player["functional_rival"] = {"status": "no_eligible_rival", "position": role,
                                          "minimum_minutes": RELIABLE_MINUTES, "minimum_matches": RELIABLE_GAMES}
            continue
        rival, evidence = min(eligible, key=lambda pair: (abs(pair[1]["minutes"] - own["minutes"]),
                                                           -pair[1]["minutes"], pair[0]["player_ea_id"]))
        player["functional_rival"] = {"status": "comparable", "position": role,
                                      "player_ea_id": rival["player_ea_id"], "display_name": rival["display_name"],
                                      "minutes": evidence["minutes"], "matches": evidence["matches"],
                                      "average_rating": evidence["average_rating"],
                                      "rating_delta": round(own["average_rating"] - evidence["average_rating"], 2),
                                      "method": "observed role, trusted appearances, minutes-weighted rating"}
    for player in result:
        player.pop("detailed_stats", None)
    return {
        "metric_version": METRIC_VERSION, "players": result,
        "coverage": {**coverage, "squad_players": len(players),
                     "players_with_performances": sum(bool(by_player.get(int(p["ea_player_id"]), [])) for p in players),
                     "appearance_rows": total_appearances,
                     "ratings_and_minutes": "extraídos do histórico profissional de atuações; temporadas cumulativas",
                     "hierarchy": "indisponível; N/D", "youth_5x5": "escopo separado; nenhuma métrica profissional aplicada"},
        "position_comparisons": position_comparisons,
        "function_comparisons": function_comparisons,
    }


def get_ai_analysis(conn: Any, career_id: int, snapshot_id: int, model: str | None = None) -> dict[str, Any]:
    """High-level analysis of players and team identity."""
    snapshot, players, performances, detailed, coverage = _read_data(conn, career_id, snapshot_id)
    analysis = analyze_players(players, performances, detailed, coverage)
    identity = analyze_team_identity(conn, career_id, snapshot_id)
    return {"players": analysis, "team": identity}



def _read_data(conn: Any, career_id: int, snapshot_id: int) -> tuple[Any, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if not snapshot:
        raise ValueError("Snapshot does not belong to the selected career.")
    team_id = snapshot["managed_team_ea_id"]
    season_start, next_season_start = _season_date_bounds(conn, career_id, int(snapshot["season_index"]))
    snapshot_columns = set(snapshot.keys())
    snapshot_sequence = int(snapshot["import_sequence"]) if "import_sequence" in snapshot_columns else 2**31 - 1
    players = [dict(row) for row in conn.execute(
        "SELECT ea_player_id,display_name,primary_position FROM player_states WHERE snapshot_id=? AND team_ea_id=? ORDER BY display_name",
        (snapshot_id, team_id))]
    performances = [dict(row) for row in conn.execute(
        """SELECT p.player_ea_id,p.fixture_key,p.date,p.rating,p.minutes_played,p.actual_position,p.actual_position_source
           FROM player_match_performances p WHERE p.snapshot_id=? AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
             AND (? IS NULL OR p.date>=?) AND (? IS NULL OR p.date<?)
             AND (? IS NULL OR p.date<=?)
           ORDER BY p.date,p.fixture_key,p.player_ea_id""",
        (snapshot_id, team_id, season_start, season_start, next_season_start, next_season_start,
         snapshot["career_date"], snapshot["career_date"]))] if team_id is not None else []
    available_tables = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if performances and "fixture_observations" in available_tables:
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(fixture_observations)")}
        if {"fixture_key", "fixture_id", "date"}.issubset(columns):
            time_expression = "time" if "time" in columns else "NULL"
            fixture_order = {str(row["fixture_key"]): dict(row) for row in conn.execute(
                f"SELECT fixture_key,fixture_id,date,{time_expression} fixture_time FROM fixture_observations WHERE snapshot_id=?",
                (snapshot_id,))}
            for item in performances:
                fixture = fixture_order.get(str(item.get("fixture_key") or ""))
                if fixture:
                    item.update(fixture_date=fixture["date"], fixture_time=fixture["fixture_time"],
                                fixture_id=fixture["fixture_id"])
    fixture_rows = []
    if team_id is not None and {"match_stat_exports", "match_team_detailed_stats"}.issubset(available_tables):
        fixture_rows = conn.execute(
        """SELECT e.id,e.fixture_id,e.team0_ea_id,e.team1_ea_id,f.fixture_key,o.date,
                  d.player_ea_id,d.minutes_played,d.game_rating,d.stats_json,
                  CASE WHEN p.actual_position_source IN ('career_playermatchratinghistory_position','career_playerlastmatchhistory_latest_match') THEN p.actual_position ELSE NULL END match_position
           FROM match_stat_exports e JOIN snapshots es ON es.id=e.snapshot_id
           JOIN fixture_observations o ON o.snapshot_id=? AND o.fixture_id=e.fixture_id
           JOIN fixtures f ON f.id=e.fixture_id
           JOIN match_player_detailed_stats d ON d.export_id=e.id
           LEFT JOIN player_match_performances p ON p.snapshot_id=? AND p.fixture_key=f.fixture_key AND p.player_ea_id=d.player_ea_id
           WHERE e.career_id=? AND es.season_index=? AND e.linkage_status='linked'
             AND e.export_status IN ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
             AND (e.superseded_by_export_id IS NULL OR EXISTS (
                 SELECT 1 FROM match_stat_exports successor
                 JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                 WHERE successor.id=e.superseded_by_export_id
                   AND successor_snapshot.import_sequence>?))
             AND o.is_completed=1 AND o.managed_team_involved=1
             AND es.import_sequence<=? AND (? IS NULL OR o.date>=?) AND (? IS NULL OR o.date<?)
             AND (? IS NULL OR o.date<=?)
             AND (? IN (e.team0_ea_id,e.team1_ea_id))
             AND d.team_index=CASE WHEN e.team0_ea_id=? THEN 0 ELSE 1 END
           ORDER BY o.date,e.id,d.player_ea_id""",
            (snapshot_id, snapshot_id, career_id, int(snapshot["season_index"]), snapshot_sequence,
             snapshot_sequence,
             season_start, season_start, next_season_start, next_season_start,
             snapshot["career_date"], snapshot["career_date"], int(team_id or -1), int(team_id or -1))).fetchall()
    detailed = []
    export_ids: set[int] = set()
    for row in fixture_rows:
        item = dict(row)
        item["stats"] = json.loads(item.pop("stats_json") or "{}")
        item["minutes"] = item.get("minutes_played")
        item["rating"] = item.get("game_rating")
        item["position"] = _position_group(item.get("match_position"))
        detailed.append(item)
        export_ids.add(int(item["id"]))
    fixture_count = int(conn.execute(
        """SELECT COUNT(*) FROM fixture_observations WHERE snapshot_id=? AND managed_team_involved=1 AND is_completed=1
             AND (? IS NULL OR date>=?) AND (? IS NULL OR date<?) AND (? IS NULL OR date<=?)""",
        (snapshot_id, season_start, season_start, next_season_start, next_season_start,
         snapshot["career_date"], snapshot["career_date"])).fetchone()[0])
    stats_present = sum(bool(r.get("stats")) for r in detailed)
    coverage = {"detailed_matches": len(export_ids), "completed_team_matches": fixture_count,
                "detailed_match_coverage_pct": round(len(export_ids) * 100 / fixture_count, 1) if fixture_count else None,
                "detailed_player_rows": len(detailed), "players_with_detailed_stats": len({int(r["player_ea_id"]) for r in detailed if r.get("player_ea_id") is not None}),
                "metrics_from_matchstats": "gols, assistências, NPK-xG, xA, chutes, passes, desarmes, interceptações e ações registradas",
                "detailed_metric_scope": "somente partidas com exportação completa ligada; não representa temporada completa",
                "detailed_rows_with_stats": stats_present,
                "position_function": "função por atuação somente quando provenance é histórico de posição do rating ou histórico da última partida; sem inferência"}
    return snapshot, players, performances, detailed, coverage


def _ensure_cache(conn: Any) -> None:
    """Ensure the metric-level technical_commission_cache table exists."""
    conn.execute("""CREATE TABLE IF NOT EXISTS technical_commission_cache (
        career_id INTEGER NOT NULL REFERENCES careers(id),
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        metric_version INTEGER NOT NULL,
        source_hash TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(career_id, snapshot_id, metric_version))""")


def _commission_metric_source_hash(players: list[dict], performances: list[dict],
                                     detailed: list[dict], coverage: dict) -> str:
    return hashlib.sha256(json.dumps({"players": players, "performances": performances,
        "detailed": detailed, "coverage": coverage}, sort_keys=True, default=str).encode()).hexdigest()


def _store_commission_metrics(conn: Any, career_id: int, snapshot_id: int,
                              source_hash: str, payload: dict[str, Any]) -> None:
    conn.execute("""INSERT INTO technical_commission_cache(career_id,snapshot_id,metric_version,source_hash,payload_json)
        VALUES(?,?,?,?,?) ON CONFLICT(career_id,snapshot_id,metric_version) DO UPDATE SET source_hash=excluded.source_hash,
        payload_json=excluded.payload_json,generated_at=CURRENT_TIMESTAMP
        WHERE technical_commission_cache.source_hash<>excluded.source_hash""",
        (career_id, snapshot_id, METRIC_VERSION, source_hash, json.dumps(payload, ensure_ascii=False, sort_keys=True)))


def _commission_metrics(conn: Any, career_id: int, snapshot_id: int, *, persist: bool) -> tuple:
    if persist:
        _ensure_cache(conn)
    snapshot, players, performances, detailed, coverage = _read_data(conn, career_id, snapshot_id)
    source_hash = _commission_metric_source_hash(players, performances, detailed, coverage)
    exists = persist or conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_cache'").fetchone()
    cached = conn.execute("SELECT source_hash,payload_json FROM technical_commission_cache WHERE career_id=? AND snapshot_id=? AND metric_version=?",
                          (career_id, snapshot_id, METRIC_VERSION)).fetchone() if exists else None
    if cached and cached["source_hash"] == source_hash:
        payload = json.loads(cached["payload_json"])
    else:
        payload = analyze_players(players, performances, detailed, coverage)
        if persist:
            _store_commission_metrics(conn, career_id, snapshot_id, source_hash, payload)
    return snapshot, payload, source_hash


def get_commission(conn: Any, career_id: int, snapshot_id: int, *, _persist: bool = True) -> dict[str, Any]:
    """Connection-owned callers coordinate writes; fact readers opt out of persistence."""
    snapshot, payload, _ = _commission_metrics(conn, career_id, snapshot_id, persist=_persist)
    return _commission_payload(conn, career_id, snapshot_id, snapshot, payload)


def _commission_payload(conn: Any, career_id: int, snapshot_id: int,
                         snapshot: Any, payload: dict[str, Any]) -> dict[str, Any]:
    payload.update({"career_id": career_id, "snapshot_id": snapshot_id, "season_index": int(snapshot["season_index"]),
                    "career_date": snapshot["career_date"], "managed_team_name": snapshot["managed_team_name"],
                    "managed_completed_fixture_count": int(snapshot["managed_completed_fixture_count"] or 0)})
    from .media_utils import season_start_from_date
    season_rows = conn.execute(
        """WITH ranked AS (
               SELECT id,season_index,career_date,
                      ROW_NUMBER() OVER (PARTITION BY season_index ORDER BY import_sequence DESC,id DESC) rn
               FROM snapshots WHERE career_id=? AND import_sequence<=?)
           SELECT season_index,MIN(career_date) first_date,MAX(CASE WHEN rn=1 THEN id END) latest_snapshot_id
           FROM ranked GROUP BY season_index ORDER BY season_index""",
        (career_id, snapshot["import_sequence"]),
    ).fetchall()
    season_options = []
    for row in season_rows:
        index = int(row["season_index"])
        start_year = season_start_from_date(row["first_date"])
        season_options.append({"season_index": index,
                               "label": f"{start_year}/{str(start_year + 1)[-2:]}" if start_year is not None else f"Season {index + 1}",
                               "is_current": index == int(snapshot["season_index"]),
                               "latest_snapshot_id": int(row["latest_snapshot_id"])})
    payload["seasonOptions"] = season_options
    payload["selectedSeasonIndex"] = int(snapshot["season_index"])
    payload["selectedSeasonLabel"] = next((option["label"] for option in season_options if option["season_index"] == int(snapshot["season_index"])), f"Season {int(snapshot['season_index']) + 1}")
    observation_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(fixture_observations)").fetchall()}
    fixture_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(fixtures)").fetchall()}
    match_rows = []
    if {"snapshot_id", "fixture_id", "managed_team_involved", "is_completed"}.issubset(observation_columns) and {"id"}.issubset(fixture_columns):
        expressions = {name: f"fo.{name}" if name in observation_columns else "NULL" for name in
                       ("date", "competition_name", "home_team_name", "away_team_name", "home_score", "away_score", "is_completed")}
        match_rows = conn.execute(
            f"""SELECT f.id fixture_id,{expressions['date']} date,{expressions['competition_name']} competition_name,
                       {expressions['home_team_name']} home_team_name,{expressions['away_team_name']} away_team_name,
                       {expressions['home_score']} home_score,{expressions['away_score']} away_score,{expressions['is_completed']} is_completed,
                       EXISTS(SELECT 1 FROM match_stat_exports e
                              JOIN snapshots source_snapshot ON source_snapshot.id=e.snapshot_id
                              WHERE e.fixture_id=f.id AND e.career_id=?
                                AND source_snapshot.career_id=? AND source_snapshot.season_index=?
                                AND source_snapshot.import_sequence<=?
                                AND (e.superseded_by_export_id IS NULL OR EXISTS (
                                    SELECT 1 FROM match_stat_exports successor
                                    JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                                    WHERE successor.id=e.superseded_by_export_id
                                      AND successor_snapshot.import_sequence>?))
                                AND e.linkage_status='linked' AND e.export_status IN
                                    ('complete_participant_export',
                                     'participant_export_complete_with_unresolved_nonparticipant')) detailed_stats_available
                FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                WHERE fo.snapshot_id=? AND fo.managed_team_involved=1
                ORDER BY CASE WHEN fo.is_completed=1 THEN 0 ELSE 1 END,
                         CASE WHEN fo.is_completed=1 THEN fo.date END DESC,
                         CASE WHEN COALESCE(fo.is_completed,0)<>1 THEN fo.date END ASC,f.id LIMIT 80""",
            (career_id, career_id, int(snapshot["season_index"]), int(snapshot["import_sequence"]),
             int(snapshot["import_sequence"]), snapshot_id)).fetchall()
    payload["briefingOptions"] = {
        "matches": [{"fixture_id": int(row["fixture_id"]), "date": row["date"],
                     "competition": row["competition_name"], "home": row["home_team_name"],
                     "away": row["away_team_name"], "home_score": row["home_score"],
                     "away_score": row["away_score"], "detailed_stats_available": bool(row["detailed_stats_available"])}
                    for row in match_rows if row["is_completed"] == 1],
        "upcoming": [{"fixture_id": int(row["fixture_id"]), "date": row["date"],
                      "competition": row["competition_name"], "home": row["home_team_name"],
                      "away": row["away_team_name"]}
                     for row in match_rows if row["is_completed"] != 1],
    }
    payload["team_identity"] = analyze_team_identity(conn, career_id, snapshot_id)
    from .defense_context import build_defense_context, defense_context
    fixture_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(fixtures)").fetchall()}
    team_detail_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(match_team_detailed_stats)").fetchall()}
    if {"home_team_ea_id", "away_team_ea_id"}.issubset(fixture_columns) and "export_id" in team_detail_columns:
        payload["defenseContext"] = defense_context(
            conn, career_id, [int(snapshot["season_index"])], int(snapshot["managed_team_ea_id"] or -1),
            as_of_import_sequence=int(snapshot["import_sequence"]))
    else:
        payload["defenseContext"] = build_defense_context([])
    return payload


def get_commission_for_database(database: Any, career_id: int, snapshot_id: int) -> dict[str, Any]:
    """Read a coherent cut outside the writer guard; reconcile its metric cache before publishing."""
    with database.connect() as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        identity = _report_snapshot_identity(conn, career_id, snapshot_id)
        snapshot, metrics, source_hash = _commission_metrics(conn, career_id, snapshot_id, persist=False)
        result = _commission_payload(conn, career_id, snapshot_id, snapshot, deepcopy(metrics))
    # Close the old read transaction before waiting for a reset to replace the file.
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        if _report_snapshot_identity(conn, career_id, snapshot_id) != identity:
            raise ValueError("Commission snapshot changed. Refresh the selected cut.")
        _, players, performances, detailed, coverage = _read_data(conn, career_id, snapshot_id)
        if _commission_metric_source_hash(players, performances, detailed, coverage) != source_hash:
            raise ValueError("Commission metrics changed. Refresh the selected cut.")
        _ensure_cache(conn)
        _store_commission_metrics(conn, career_id, snapshot_id, source_hash, metrics)
    return result


def ollama_models(timeout: float = 2.0, *, base_url: str | None = None,
                  local_only: bool = False) -> dict[str, Any]:
    base = (base_url or os.environ.get("ATLAS_OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")
    request = urllib.request.Request(base + "/api/tags", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            models = json.loads(response.read().decode("utf-8"))
        return {"available": True, "models": [
            m["name"] for m in models.get("models", []) if m.get("name") and (
                not local_only or (int(m.get("size") or 0) > 0 and not m.get("remote_host") and not m.get("remote_model")
                                   and not m["name"].lower().endswith((":cloud", "-cloud")))
            )
        ]}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return {"available": False, "models": [], "message": f"Ollama offline ou indisponível: {exc.__class__.__name__}"}


def ollama_analysis(payload: dict[str, Any], model: str | None = None, timeout: float = 20.0) -> dict[str, Any]:
    """Optional local AI. Output is constrained and evidence-linked; never writes SQLite."""
    tags = ollama_models(timeout=2.0)
    selected = model or os.environ.get("ATLAS_OLLAMA_MODEL") or (tags["models"][0] if tags["models"] else None)
    if not tags["available"] or not selected:
        return {"available": False, "fallback": True, "message": "Análise local indisponível; leitura determinística do Atlas preservada.", "observations": []}
    metric_fields = ("npk_goals", "assists", "npk_expected_goals", "expected_assists", "shots",
                     "pass_accuracy_pct", "tackles", "interceptions", "saves", "goals_conceded")
    facts = [{"player_ea_id": p["player_ea_id"], "display_name": p["display_name"], "position": p["position"],
              "minutes": p["minutes"], "appearances": p["appearances"], "season_rating": p["season_rating"],
              "recent_rating": p["recent_rating"], "sample": p["sample"],
              "match_metrics": {key: (p.get("metrics") or {}).get(key) for key in metric_fields}}
             for p in payload.get("players", [])]
    body = {"model": selected, "stream": False, "format": "json", "think": False,
            "messages": [{"role": "system", "content": "Retorne um objeto JSON com observations, array de objetos {player_ea_id, signal}. signal deve ser um destes valores: form_up, form_down, goals, assists, goals_above_xg, xg_above_goals, reliable_sample, small_sample. Selecione no máximo oito sinais diretamente sustentados pelos valores JSON. Não inclua texto ou campos adicionais, não estime dados ausentes, não invente hierarquia nem recomende escalação. Se não houver sinal claro, retorne lista vazia."},
                         {"role": "user", "content": json.dumps({"coverage": payload.get("coverage"), "facts": facts}, ensure_ascii=False)}],
            "options": {"temperature": 0.1, "num_predict": 400}}
    base = os.environ.get("ATLAS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    req = urllib.request.Request(base + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = json.loads(result.get("message", {}).get("content", "{}"))
        observations = content.get("observations")
        if not isinstance(observations, list):
            raise ValueError("invalid schema")
        clean = []
        facts_by_id = {str(p["player_ea_id"]): p for p in facts}
        signal_fields = {"form_up": ["recent_rating", "season_rating"], "form_down": ["recent_rating", "season_rating"],
                         "goals": ["match_metrics.npk_goals"], "assists": ["match_metrics.assists"],
                         "goals_above_xg": ["match_metrics.npk_goals", "match_metrics.npk_expected_goals"],
                         "xg_above_goals": ["match_metrics.npk_goals", "match_metrics.npk_expected_goals"],
                         "reliable_sample": ["sample.reliable"], "small_sample": ["sample.usable"]}
        for note in observations:
            if not isinstance(note, dict) or not {"player_ea_id", "signal"}.issubset(note) or not set(note).issubset({"player_ea_id", "signal", "evidence"}):
                raise ValueError("invalid signal object")
            player_id = str(note.get("player_ea_id", ""))
            signal = note.get("signal")
            fact = facts_by_id.get(player_id)
            if not fact or signal not in signal_fields:
                raise ValueError("invalid evidence reference")
            metrics = fact.get("match_metrics") or {}
            if signal == "form_up" and (fact.get("recent_rating") is None or fact.get("season_rating") is None or fact["recent_rating"] < fact["season_rating"] + 0.3): continue
            if signal == "form_down" and (fact.get("recent_rating") is None or fact.get("season_rating") is None or fact["recent_rating"] > fact["season_rating"] - 0.3): continue
            if signal == "goals" and metrics.get("npk_goals") in (None, 0): continue
            if signal == "assists" and metrics.get("assists") in (None, 0): continue
            if signal == "goals_above_xg" and (metrics.get("npk_goals") is None or metrics.get("npk_expected_goals") is None or metrics["npk_goals"] <= metrics["npk_expected_goals"]): continue
            if signal == "xg_above_goals" and (metrics.get("npk_goals") is None or metrics.get("npk_expected_goals") is None or metrics["npk_expected_goals"] <= metrics["npk_goals"]): continue
            if signal == "reliable_sample" and not fact.get("sample", {}).get("reliable"): continue
            if signal == "small_sample" and fact.get("sample", {}).get("usable"): continue
            text_by_signal = {"form_up": f"Nota recente {fact['recent_rating']:.2f}, acima da média do período ({fact['season_rating']:.2f}).",
                              "form_down": f"Nota recente {fact['recent_rating']:.2f}, abaixo da média do período ({fact['season_rating']:.2f}).",
                              "goals": f"{metrics['npk_goals']} gols sem pênalti nas partidas com MatchStats.",
                              "assists": f"{metrics['assists']} assistências nas partidas com MatchStats.",
                              "goals_above_xg": f"Gols ({metrics['npk_goals']}) acima do NPK-xG registrado ({metrics['npk_expected_goals']:.2f}) no recorte coberto.",
                              "xg_above_goals": f"NPK-xG ({metrics['npk_expected_goals']:.2f}) acima dos gols ({metrics['npk_goals']}) no recorte coberto.",
                              "reliable_sample": f"Amostra confiável: {fact['minutes']} minutos e {fact['appearances']} atuações registradas.",
                              "small_sample": f"Amostra abaixo do patamar utilizável: {fact['minutes']} minutos e {fact['appearances']} atuações registradas."}
            clean.append({"player_ea_id": player_id, "signal": signal, "text": text_by_signal[signal], "evidence": signal_fields[signal]})
        return {"available": True, "fallback": False, "model": selected, "observations": clean}
    except (OSError, ValueError, KeyError, urllib.error.URLError, TimeoutError) as exc:
        detail = str(exc).replace("\n", " ")[:120]
        suffix = f": {detail}" if detail else ""
        return {"available": False, "fallback": True, "message": f"Análise local não validada; painel determinístico mantido ({exc.__class__.__name__}{suffix}).", "observations": []}


def get_ollama_analysis(conn: Any, career_id: int, snapshot_id: int, model: str | None = None) -> dict[str, Any]:
    conn.execute("""CREATE TABLE IF NOT EXISTS technical_commission_ai_cache (
        career_id INTEGER NOT NULL REFERENCES careers(id), snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        model TEXT NOT NULL, source_hash TEXT NOT NULL, payload_json TEXT NOT NULL,
        generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(career_id,snapshot_id,model))""")
    deterministic = get_commission(conn, career_id, snapshot_id)
    cache_model = model or os.environ.get("ATLAS_OLLAMA_MODEL") or "auto"
    chosen = cache_model
    source_hash = hashlib.sha256(json.dumps({"version": METRIC_VERSION, "coverage": deterministic.get("coverage"),
        "players": [{k: p.get(k) for k in ("player_ea_id", "position", "minutes", "appearances", "season_rating", "recent_rating", "sample", "goals", "assists", "metrics")} for p in deterministic.get("players", [])]},
        sort_keys=True, default=str).encode()).hexdigest()
    cached = conn.execute("SELECT source_hash,payload_json FROM technical_commission_ai_cache WHERE career_id=? AND snapshot_id=? AND model=?",
                          (career_id, snapshot_id, cache_model)).fetchone()
    if cached and cached["source_hash"] == source_hash:
        return json.loads(cached["payload_json"])
    try:
        timeout = min(180.0, max(5.0, float(os.environ.get("ATLAS_OLLAMA_TIMEOUT_SECONDS", "90"))))
    except ValueError:
        timeout = 90.0
    result = ollama_analysis(deterministic, None if chosen == "auto" else chosen, timeout=timeout)
    if result.get("available"):
        conn.execute("""INSERT INTO technical_commission_ai_cache(career_id,snapshot_id,model,source_hash,payload_json)
            VALUES(?,?,?,?,?) ON CONFLICT(career_id,snapshot_id,model) DO UPDATE SET source_hash=excluded.source_hash,
            payload_json=excluded.payload_json,generated_at=CURRENT_TIMESTAMP""",
            (career_id, snapshot_id, cache_model, source_hash, json.dumps(result, ensure_ascii=False, sort_keys=True)))
    return result


@dataclass(frozen=True)
class _FixtureBriefing:
    snapshot: sqlite3.Row
    fixture: sqlite3.Row
    facts: list[dict[str, Any]]
    detailed: dict[str, Any] | None
    observed_positions: dict[int, tuple[str, str]]


def _prepare_fixture_briefing(
    conn: Any, snapshot: sqlite3.Row, fixture_id: int, *, completed_match: bool, confirmed_matchstats: bool = False,
    scoped_export: sqlite3.Row | None = None,
) -> _FixtureBriefing:
    career_id = int(snapshot["career_id"])
    snapshot_id = int(snapshot["id"])
    team_id = int(snapshot["managed_team_ea_id"] or -1)
    facts: list[dict[str, Any]] = []

    def fact(key: str, label: str, value: Any, source: str) -> None:
        if value is not None:
            facts.append({"id": key, "label": label, "value": value, "source": source})

    observation_source = fixture_calendar_source(conn)
    row = conn.execute(
        f"""SELECT fo.*,f.fixture_key,f.home_team_ea_id,f.away_team_ea_id,f.competition_object_id
             FROM {observation_source} fo JOIN fixtures f ON f.id=fo.fixture_id
             WHERE fo.snapshot_id=? AND fo.fixture_id=? AND fo.managed_team_involved=1""",
        (snapshot_id, fixture_id),
    ).fetchone()
    if not row:
        raise ValueError("Selected match is not part of this career snapshot.")
    completed = row["is_completed"] == 1
    if completed_match and not completed:
        raise ValueError("Match reports are available only for completed matches.")
    if not completed_match and (completed or not row["date"] or row["date"] < snapshot["career_date"]):
        raise ValueError("Preparation reports require an upcoming match.")
    home_team_id = int(row["home_team_ea_id"] or -1)
    away_team_id = int(row["away_team_ea_id"] or -1)
    managed_is_home = home_team_id == team_id
    opponent_id = away_team_id if managed_is_home else home_team_id
    match = {"fixture_id": int(fixture_id), "date": row["date"], "competition": row["competition_name"],
             "home": row["home_team_name"], "away": row["away_team_name"], "completed": completed,
             "managed_team_side": "home" if managed_is_home else "away",
             "managed_team_ea_id": team_id, "opponent_ea_id": opponent_id,
             "opponent_specific_history_available": False,
             "event_timing_available": False}
    if completed:
        match["score"] = [row["home_score"], row["away_score"]]
        match["managed_score"] = row["home_score"] if managed_is_home else row["away_score"]
        match["opponent_score"] = row["away_score"] if managed_is_home else row["home_score"]
    hub_result = "result_source" in row.keys() and row["result_source"] == "fc26_hub"
    fact("match", "Fixture", match, "Verified FC26 Hub result" if hub_result else "Atlas fixture calendar")
    if row["date"] and opponent_id > 0:
        from .match_competitive_context import pre_match_competitive_context
        competitive = pre_match_competitive_context(
            conn, career_id, snapshot, str(row["date"]), team_id, opponent_id,
            row["raw_json"] if "raw_json" in row.keys() else None,
            allow_earlier_table=not completed_match)
        fact("pre_match_competitive_context", "Verified opponent context before this fixture",
             competitive, "same-career, same-season save snapshot strictly before fixture date; "
                          "available roster mean and league identity; table rank only from complete prior fixtures")
    if completed_match and opponent_id > 0:
        prior_snapshot = conn.execute(
            "SELECT id FROM snapshots WHERE career_id=? AND season_index=? AND import_sequence<=? ORDER BY import_sequence DESC,id DESC LIMIT 1",
            (career_id, int(snapshot["season_index"]), int(snapshot["import_sequence"])),
        ).fetchone()
        history_rows = []
        if prior_snapshot:
            history_rows = conn.execute(
                """SELECT DISTINCT f.id,fo.managed_team_result
                     FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                    WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1 AND f.id<>?
                      AND fo.date<?
                      AND (f.home_team_ea_id=? OR f.away_team_ea_id=?)""",
                (int(prior_snapshot["id"]), int(fixture_id), str(row["date"]), opponent_id, opponent_id),
            ).fetchall()
        fact("opponent_history", "Earlier recorded meetings with this opponent", {
            "opponent_ea_id": opponent_id, "previous_meetings": len(history_rows),
            "previous_wins": sum(1 for item in history_rows if str(item["managed_team_result"] or "").upper() == "W"),
        }, "completed Atlas fixtures in the latest snapshot available at the selected career date")
        if row["date"]:
            prior_team_context = _prior_match_context(conn, career_id, snapshot, fixture_id, team_id, str(row["date"]))
            prior_team_context["opponent_reference_scope"] = "pooled across the managed team's earlier opponents; not a history of the current named opponent"
            prior_team_context["current_opponent_specific_history_available"] = False
            fact("pre_match_team_context", "Team performance before this fixture",
                 prior_team_context,
                 "career-scoped linked MatchStats dated strictly before the selected fixture")
    detailed = None
    observed_positions: dict[int, tuple[str, str]] = {}
    if completed_match:
        from .match_stats import detailed_match, detailed_match_from_export, linked_match_export

        export_scope = {"career_id": career_id, "season_index": int(snapshot["season_index"]),
                        "as_of_import_sequence": int(snapshot["import_sequence"]), "confirmed_only": confirmed_matchstats}
        if hub_result:
            receipt = conn.execute("SELECT capture_id FROM hub_match_results WHERE snapshot_id=? AND fixture_id=?",
                                   (snapshot_id, fixture_id)).fetchone()
            if receipt is None:
                raise ValueError("The verified Hub receipt is unavailable.")
            export_scope.update(confirmed_only=False, hub_capture_id=receipt["capture_id"])
        export = scoped_export if scoped_export is not None else linked_match_export(conn, int(fixture_id), **export_scope)
        if hub_result and (not export or export["snapshot_id"] != snapshot_id):
            raise ValueError("A Hub report requires the complete MatchStats export from the same capture.")
        if export:
            detailed = (detailed_match_from_export(conn, export) if scoped_export is not None
                        else detailed_match(conn, int(fixture_id), **export_scope))
            if not detailed or int(detailed.get("exportId") or -1) != int(export["id"]):
                raise ValueError("The selected MatchStats export changed while the report context was being assembled.")
            teams = detailed.get("teams") or []
            team_names = {home_team_id: row["home_team_name"], away_team_id: row["away_team_name"]}
            team_sides = {home_team_id: "home", away_team_id: "away"}
            team_stats = [{"team_index": int(team["teamIndex"]), "team_ea_id": team.get("teamEaId"),
                           "team_name": team_names.get(int(team.get("teamEaId") or -1)),
                           "team_side": team_sides.get(int(team.get("teamEaId") or -1)),
                           "stats": _compact_metrics(team.get("stats") or {}, REPORT_TEAM_FIELDS)} for team in teams]
            fact("matchstats", "Linked FC26 match statistics", team_stats, "complete linked MatchStats export")
            observed_rows = conn.execute(
                """SELECT player_ea_id,actual_position,actual_position_source FROM player_match_performances
                     WHERE snapshot_id=? AND fixture_key=?
                       AND actual_position_source IN ('career_playermatchratinghistory_position','career_playerlastmatchhistory_latest_match')""",
                (snapshot_id, row["fixture_key"]),
            ).fetchall()
            observed_positions = {int(item["player_ea_id"]):
                                  (str(item["actual_position"]).upper(), str(item["actual_position_source"]))
                                  for item in observed_rows
                                  if trusted_actual_position(item["actual_position"], item["actual_position_source"])}
            from .goalkeeper_metrics import fixture_goalkeepers
            goalkeeper_evidence = fixture_goalkeepers(
                teams, detailed.get("players") or [],
                observed_positions={player_id: {"position": position, "source": source}
                                    for player_id, (position, source) in observed_positions.items()})
            fact("goalkeeper_evidence", "Goalkeeper attribution and contextual indicators",
                 goalkeeper_evidence, "linked FC26 MatchStats and trusted observed position when available")
        else:
            fact("matchstats_missing", "MatchStats coverage", "No complete linked export for this fixture", "Atlas linkage status")
        save = snapshot_save_possession(conn, snapshot, fixture_id).get(fixture_id)
        fact("match_evidence", "Match indicator evidence", fixture_evidence(
            dict(snapshot), int(fixture_id), detailed, save_possession=save),
            "same fixture evidence contract as Match Center and snapshot coverage")
    return _FixtureBriefing(snapshot, row, facts, detailed, observed_positions)


def _briefing_facts(conn: Any, career_id: int, snapshot_id: int, mode: str,
                    fixture_id: int | None, player_ea_id: int | None,
                    language_override: str | None = None,
                    clarifications: list[dict[str, str]] | None = None, *,
                    prepared_fixture: _FixtureBriefing | None = None,
                    confirmed_matchstats: bool = False) -> tuple[dict[str, Any], list[str], str]:
    """Assemble small, career-scoped fact packs for dynamic local reports."""
    if prepared_fixture is not None:
        snapshot = prepared_fixture.snapshot
        if (mode not in {"match", "match_player"} or int(snapshot["id"]) != snapshot_id
                or int(snapshot["career_id"]) != career_id or int(prepared_fixture.fixture["fixture_id"]) != fixture_id):
            raise ValueError("Prepared evidence does not match the selected career, snapshot and fixture.")
    else:
        snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if not snapshot:
        raise ValueError("Snapshot does not belong to the selected career.")
    team_id = int(snapshot["managed_team_ea_id"] or -1)
    facts: list[dict[str, Any]] = []
    report_player_rows: list[dict[str, Any]] = []

    def fact(key: str, label: str, value: Any, source: str) -> None:
        if value is not None:
            facts.append({"id": key, "label": label, "value": value, "source": source})

    if mode in {"match", "match_player", "next_match"}:
        if fixture_id is None:
            raise ValueError("Select a match from the current career calendar.")
        briefing = prepared_fixture or _prepare_fixture_briefing(
            conn, snapshot, fixture_id, completed_match=mode != "next_match", confirmed_matchstats=confirmed_matchstats,
        )
        row = briefing.fixture
        facts.extend(deepcopy(briefing.facts) if prepared_fixture is not None else briefing.facts)
        if mode in {"match", "match_player"}:
            detailed = briefing.detailed
            if detailed:
                teams = detailed.get("teams") or []
                teams_by_index = {team["teamIndex"]: team.get("teamEaId") for team in teams}
                home_team_id = int(row["home_team_ea_id"] or -1)
                away_team_id = int(row["away_team_ea_id"] or -1)
                team_names = {home_team_id: row["home_team_name"], away_team_id: row["away_team_name"]}
                team_sides = {home_team_id: "home", away_team_id: "away"}
                observed_positions = briefing.observed_positions
                player_facts = []
                for item in detailed.get("players") or []:
                    player_id = int(item["playerEaId"])
                    stats = item.get("stats") or {}
                    player_team_id = int(item.get("teamEaId") or -1)
                    metric_fields = REPORT_PLAYER_FIELDS
                    if mode == "match_player" and player_team_id == team_id:
                        metric_fields = tuple(dict.fromkeys((*REPORT_PLAYER_FIELDS, *CROSS_ROLE_METRIC_FIELDS)))
                    observed = observed_positions.get(player_id)
                    if mode == "match" or player_id == player_ea_id:
                        observed_team_id = teams_by_index.get(item.get("teamIndex"))
                        report_player_rows.append({
                            "playerEaId": player_id, "name": item.get("displayName"),
                            "teamEaId": observed_team_id, "team": team_names.get(observed_team_id),
                            "position": observed[0] if observed else None,
                            "fixtureId": int(fixture_id), "date": row["date"],
                            "minutes": stats.get("minutes_played"), "rating": stats.get("game_rating"),
                            "detail": stats,
                        })
                    player_facts.append({"player_ea_id": player_id, "name": item.get("displayName"),
                                         "team_ea_id": item.get("teamEaId"),
                                         "team_name": team_names.get(player_team_id),
                                         "team_side": team_sides.get(player_team_id),
                                         "registered_position": item.get("primaryPosition"),
                                         "observed_position": observed[0] if observed else None,
                                         "observed_position_source": observed[1] if observed else None,
                                         "team_index": item.get("teamIndex"),
                                         "minutes": stats.get("minutes_played"), "rating": stats.get("game_rating"),
                                         "stats": _compact_metrics(stats, metric_fields)})
                fact("match_players", "Player match performances and position evidence", player_facts,
                     "complete linked MatchStats export; observed positions only from trusted FC position exports (rating history or last-match history)")
                managed_players = [item for item in player_facts if int(item.get("team_ea_id") or -1) == team_id]
                context_players = ([item for item in managed_players if int(item["player_ea_id"]) == int(player_ea_id)]
                                   if mode == "match_player" and player_ea_id is not None else managed_players)
                if row["date"] and context_players:
                    prior_players = _prior_player_context(
                        conn, career_id, snapshot, fixture_id, team_id, str(row["date"]),
                        [int(item["player_ea_id"]) for item in context_players],
                    )
                    fact("pre_match_player_context", "Player performance before this fixture", prior_players,
                         "last five valid linked MatchStats appearances before the selected match; position minutes require trusted observed-position provenance")
                if mode == "match_player":
                    if player_ea_id is None:
                        raise ValueError("Select a player from the current match.")
                    participant = next((item for item in player_facts if int(item["player_ea_id"]) == int(player_ea_id)), None)
                    if not participant:
                        raise ValueError("Selected player has no linked performance in this match.")
                    player_team = next((team for team in teams if int(team.get("teamEaId") or -1) == team_id), None)
                    participant_row = next((item for item in detailed.get("players") or [] if int(item["playerEaId"]) == int(player_ea_id)), None)
                    if not player_team or not participant_row or int(participant_row["teamIndex"]) != int(player_team["teamIndex"]):
                        raise ValueError("Selected player did not appear for the managed club in this match.")
                    fact("selected_match_player", "Selected player in this match", participant, "complete linked MatchStats participant row")
                    scope = f"fixture:{fixture_id}:player:{player_ea_id}"
            else:
                if mode == "match_player":
                    if player_ea_id is None:
                        raise ValueError("Select a player from the current match.")
                    appearance = conn.execute(
                        """SELECT p.player_ea_id,p.display_name,p.date,p.rating,p.minutes_played,p.actual_position,
                                  p.join_status,p.fixture_key
                             FROM player_match_performances p JOIN fixtures f ON f.fixture_key=p.fixture_key AND f.career_id=?
                             WHERE p.snapshot_id=? AND f.id=? AND p.player_ea_id=?
                               AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
                               AND COALESCE(p.minutes_played,0)>0 ORDER BY p.date DESC LIMIT 1""",
                        (career_id, snapshot_id, fixture_id, player_ea_id, team_id),
                    ).fetchone()
                    if not appearance:
                        raise ValueError("No recorded managed-team appearance is linked to this player and match.")
                    fact("selected_match_player", "Selected player in this match", {
                        "player_ea_id": int(appearance["player_ea_id"]), "name": appearance["display_name"],
                        "minutes": appearance["minutes_played"], "rating": appearance["rating"],
                        "position": appearance["actual_position"], "fixture_key": appearance["fixture_key"],
                    }, "Atlas player match rating history; detailed MatchStats unavailable")
                    fact("match_player_stats_missing", "Detailed player metrics", "N/D — no linked MatchStats export for this fixture", "Atlas linkage status")
                    scope = f"fixture:{fixture_id}:player:{player_ea_id}"
        else:
            competitive = next((item["value"] for item in facts if item["id"] == "pre_match_competitive_context"), {})
            people, selection_context = selection_evidence(conn, snapshot, row, competitive)
            formations = compatible_formations(people)
            fact("squad", "Professional squad, saved lineup group, recorded minutes and recent ratings", people,
                 "roster and professional match rating history linked to completed fixtures at the selected cutoff")
            fact("selection_context", "Competition, stage, opponent rank and calendar for the lineup",
                 selection_context, "fixture calendar and verifiable standings in the career snapshot")
            fact("formation_options", "Shapes compatible with registered squad positions", formations,
                 "eleven distinct players in compatible registered positions")
            baseline = suggest_lineup(people, selection_context)
            if baseline:
                fact("atlas_lineup_baseline", "Atlas rules-based XI for review", {
                    "shape": baseline["shape"], "approach": baseline["approach"], "factor": baseline["factor"],
                    "players": [{"player_ea_id": player["player_ea_id"], "slot": player["slot"],
                                 "reason": player["reason"]} for player in baseline["players"]],
                }, "Atlas lineup suggestion from the same evidence")
            fact("opponent", "Upcoming opponent", row["away_team_name"] if int(row["home_team_ea_id"] or -1) == team_id else row["home_team_name"], "fixture calendar only; no opponent style inferred")
            for key, gap in (("previous_fixture", "days_since_previous_game"),
                             ("following_fixture", "days_until_following_game")):
                if selection_context[key]:
                    fact(key, "Adjacent fixture in the club calendar",
                         {**selection_context[key], "days_from_selected_fixture": selection_context[gap]},
                         "Atlas fixture calendar")
        if mode in {"match", "next_match"}:
            scope = f"fixture:{fixture_id}"
    elif mode == "youth_development":
        from .player_identity import player_identities
        from .youth_trajectory import professional_appearances

        if player_ea_id is None:
            raise ValueError("Select a player from the youth list.")
        youth = conn.execute(
            """SELECT y.snapshot_id,y.player_ea_id,y.display_name,y.overall,y.potential,y.primary_position,y.raw_json,
                      s.career_date,s.season_index,s.import_sequence
                 FROM youth_player_states y JOIN snapshots s ON s.id=y.snapshot_id
                WHERE s.career_id=? AND y.player_ea_id=? AND s.import_sequence<=?
                ORDER BY s.import_sequence,s.id""",
            (career_id, int(player_ea_id), int(snapshot["import_sequence"])),
        ).fetchall()
        if not youth:
            raise ValueError("Selected player is not in the youth export for this career.")
        identity = player_identities(conn, snapshot, [player_ea_id])[int(player_ea_id)]
        youth = [row for row in youth if identity.includes(row["snapshot_id"])]
        current = dict(youth[-1])
        if int(current["import_sequence"]) != int(snapshot["import_sequence"]):
            raise ValueError("Selected player is not in the chosen youth snapshot.")
        trajectory = [{"career_date": row["career_date"], "season_index": row["season_index"],
                       "overall": row["overall"], "potential": row["potential"],
                       "registered_position": row["primary_position"]} for row in youth]
        fact("youth_profile", "Youth profile at the selected snapshot", {
            "player_ea_id": int(current["player_ea_id"]), "display_name": current["display_name"],
            "registered_position": current["primary_position"], "overall": current["overall"],
            "potential": current["potential"], "snapshot_date": snapshot["career_date"],
            "identity": identity.public(),
        }, "FC26 youth export at the selected snapshot")
        fact("youth_trajectory", "Observed youth OVR/POT and registered-position path", trajectory,
             "career-scoped FC26 youth snapshots; this is not youth match performance")
        roster = conn.execute(
            """SELECT p.primary_position,p.overall,p.potential,r.jersey_number
                 FROM roster_states r LEFT JOIN player_states p
                   ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id
                WHERE r.snapshot_id=? AND r.team_ea_id=? AND r.player_ea_id=?
                  AND NOT EXISTS (SELECT 1 FROM youth_player_states y
                                  WHERE y.snapshot_id=r.snapshot_id AND y.player_ea_id=r.player_ea_id)""",
            (snapshot_id, team_id, int(player_ea_id)),
        ).fetchone()
        stats = conn.execute(
            """SELECT SUM(COALESCE(appearances,0)) appearances,SUM(COALESCE(goals,0)) goals,
                      SUM(COALESCE(assists,0)) assists,
                      CASE WHEN SUM(CASE WHEN average_rating IS NOT NULL AND appearances>0 THEN appearances ELSE 0 END)>0
                           THEN SUM(CASE WHEN average_rating IS NOT NULL AND appearances>0 THEN average_rating*appearances ELSE 0 END)
                                / SUM(CASE WHEN average_rating IS NOT NULL AND appearances>0 THEN appearances ELSE 0 END) END average_rating
                 FROM season_stat_states WHERE snapshot_id=? AND player_ea_id=? AND represented_team_ea_id=?""",
            (snapshot_id, int(player_ea_id), team_id),
        ).fetchone()
        appearances = professional_appearances(conn, snapshot, {int(player_ea_id): current},
                                               {int(player_ea_id): identity}).get(int(player_ea_id), [])
        observed_rows = list(reversed(appearances))[:10]
        observed = [{"position": trusted_actual_position(row["actual_position"], row["actual_position_source"]),
                     "source": row["actual_position_source"], "date": row["date"]}
                    for row in observed_rows
                    if trusted_actual_position(row["actual_position"], row["actual_position_source"])]
        fact("professional_evidence", "Professional squad, statistics and observed-position evidence", {
            "on_managed_club_roster": bool(roster),
            "registered_professional_position": roster["primary_position"] if roster else None,
            "professional_overall": roster["overall"] if roster else None,
            "professional_potential": roster["potential"] if roster else None,
            "first_captured_professional_appearance": appearances[0] if appearances else None,
            "season_statistics": dict(stats) if stats else None,
            "trusted_observed_positions": observed,
        }, "selected snapshot senior roster excluding academy registrations; professional cumulative statistics and linked match history with positive minutes when available")
        fact("academy_data_limitations", "Academy coverage boundary", {
            "youth_5v5_match_statistics": "unavailable", "youth_11v11_match_statistics": "unavailable",
            "youth_minutes": "unavailable", "automatic_position_change": "not supported",
        }, "Project Atlas does not receive academy 5v5/11v11 match exports or youth minutes")
        scope = f"youth_development:{player_ea_id}"
    elif mode in PLAYER_REPORT_MODES:
        if player_ea_id is None:
            raise ValueError("Select a player from the current professional squad.")
        checkpoint_date = None
        checkpoint_key = None
        if fixture_id is not None:
            checkpoint = conn.execute(
                """SELECT fo.date,f.fixture_key FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                     WHERE fo.snapshot_id=? AND fo.fixture_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1""",
                (snapshot_id, int(fixture_id)),
            ).fetchone()
            if not checkpoint or not checkpoint["date"]:
                raise ValueError("The selected player checkpoint has no reliable fixture date.")
            checkpoint_date, checkpoint_key = str(checkpoint["date"]), str(checkpoint["fixture_key"])
            fixture_context = conn.execute(
                """SELECT fo.date,fo.competition_name,fo.home_team_name,fo.away_team_name,fo.home_score,fo.away_score,
                          fo.fixture_id,f.fixture_key,p.actual_position,p.actual_position_source
                     FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
                     LEFT JOIN player_match_performances p ON p.snapshot_id=fo.snapshot_id
                          AND p.fixture_key=f.fixture_key AND p.player_ea_id=?
                    WHERE fo.snapshot_id=? AND fo.fixture_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1""",
                (int(player_ea_id), snapshot_id, int(fixture_id)),
            ).fetchone()
            if fixture_context:
                observed_position = trusted_actual_position(fixture_context["actual_position"],
                                                            fixture_context["actual_position_source"])
                fact("player_checkpoint", "Player evaluation checkpoint", {
                    "fixture_id": int(fixture_id), "date": fixture_context["date"],
                    "competition": fixture_context["competition_name"],
                    "home": fixture_context["home_team_name"], "away": fixture_context["away_team_name"],
                    "home_score": fixture_context["home_score"], "away_score": fixture_context["away_score"],
                    "observed_position": observed_position,
                    "observed_position_source": fixture_context["actual_position_source"] if observed_position else None,
                    "same_day_order": "unknown; other fixtures on this date are excluded from prior context",
                }, "selected completed fixture and player position only when provenance is trusted")
            snapshot, players, performances, detailed, coverage = _read_data(conn, career_id, snapshot_id)
            performances = [item for item in performances
                            if str(item.get("date") or "") < checkpoint_date or str(item.get("fixture_key") or "") == checkpoint_key]
            detailed = [item for item in detailed
                        if str(item.get("date") or "") < checkpoint_date or int(item.get("fixture_id") or -1) == int(fixture_id)]
            deterministic = analyze_players(players, performances, detailed, coverage)
        else:
            deterministic = get_commission(conn, career_id, snapshot_id, _persist=False)
        player = next((item for item in deterministic.get("players", []) if int(item["player_ea_id"]) == int(player_ea_id)), None)
        if not player:
            raise ValueError("Selected player is not in the current professional squad.")
        position_available_at_checkpoint = (checkpoint_date is None
                                             or str(snapshot["career_date"] or "") < checkpoint_date)
        player_fields = {key: player.get(key) for key in ("player_ea_id", "display_name", "minutes", "appearances",
                          "season_rating", "recent_rating", "recent_appearances", "sample", "moment", "recommendation", "metrics")}
        player_fields["position"] = player.get("position") if position_available_at_checkpoint else None
        fact("player_summary", "Current career performance", player_fields,
             "Atlas deterministic commission metrics; checkpoint position omitted when snapshot date is not strictly earlier")
        registered_group = _position_group(player.get("position")) if position_available_at_checkpoint else "N/D"
        peers = [item for item in deterministic.get("players", []) if position_available_at_checkpoint
                 if int(item.get("player_ea_id") or -1) != int(player_ea_id)
                 and item.get("position") and _position_group(item.get("position")) == registered_group]
        peer_rows = [{"player_ea_id": int(item["player_ea_id"]), "name": item.get("display_name"),
                      "registered_position": item.get("position"), "sample": item.get("sample"),
                      "appearances": item.get("appearances"), "minutes": item.get("minutes"),
                      "season_rating": item.get("season_rating"), "recent_rating": item.get("recent_rating"),
                      "metrics": {key: (item.get("metrics") or {}).get(key) for key in (
                          "goals_per90", "assists_per90", "xg_per90", "xa_per90", "npk_goals",
                          "assists", "shots", "key_passes", "tackles", "interceptions", "possession_won",
                          "possession_lost", "passes", "pass_accuracy_pct")
                                  if (item.get("metrics") or {}).get(key) is not None}}
                     for item in peers[:8]]
        fact("player_position_peers", "Same registered position-group peers in this squad", {
            "group": registered_group, "peer_count": len(peers), "players": peer_rows,
            "comparison_note": "Season MatchStats rows are partial and must be compared with minutes, appearance count and sample labels; registered position does not prove tactical function.",
        }, "existing Atlas Technical Commission career metrics and registered player positions")
        player_state = conn.execute(
            "SELECT * FROM player_states WHERE snapshot_id=? AND ea_player_id=?", (snapshot_id, player_ea_id)
        ).fetchone()
        growth = conn.execute(
            "SELECT * FROM player_growth_states WHERE snapshot_id=? AND player_ea_id=?", (snapshot_id, player_ea_id)
        ).fetchone()
        attribute_analysis = None
        if player_state and (checkpoint_date is None or str(snapshot["career_date"] or "") < checkpoint_date):
            try:
                from .server_query_entities import EntityQueryMixin
                from .server_utils import parse_raw
                player_context = dict(player_state)
                player_context["raw"] = parse_raw(player_context.pop("raw_json", None))
                attribute_analysis = EntityQueryMixin._player_analysis(
                    object.__new__(EntityQueryMixin), conn, snapshot, player_context, growth,
                    {"appearances": player.get("appearances"), "goals": player.get("goals"),
                     "assists": player.get("assists"), "average_rating": player.get("season_rating"), "clean_sheets": 0},
                )
            except (KeyError, TypeError, ValueError, sqlite3.Error):
                attribute_analysis = None
        if attribute_analysis:
            fact("player_attributes", "Registered attributes and role profile", {
                "position_group": attribute_analysis.get("position_group_label"),
                "primary_position": attribute_analysis.get("primary_position"),
                "strengths": attribute_analysis.get("strengths"),
                "development_areas": attribute_analysis.get("developmentAreas"),
                "roles": attribute_analysis.get("roles"),
                "position_comparisons": (attribute_analysis.get("comparison") or {}).get("categoryComparisons"),
                "peer_count": (attribute_analysis.get("comparison") or {}).get("peer_count"),
                "attribute_coverage": attribute_analysis.get("dataQuality"),
            }, "Atlas position-aware attribute analysis from the checkpoint snapshot; not proof of attributes at match kickoff")
        if checkpoint_date is not None:
            rows = [item for item in performances if int(item.get("player_ea_id") or -1) == int(player_ea_id)]
            rows.sort(key=lambda item: (str(item.get("date") or ""), str(item.get("fixture_key") or "")), reverse=True)
        else:
            rows = conn.execute(
            """SELECT p.date,p.fixture_key,p.rating,p.minutes_played,p.actual_position,p.actual_position_source,
                      fo.competition_name,fo.home_team_name,fo.away_team_name,fo.home_score,fo.away_score
                 FROM player_match_performances p LEFT JOIN fixtures f ON f.fixture_key=p.fixture_key
                 LEFT JOIN fixture_observations fo ON fo.snapshot_id=p.snapshot_id AND fo.fixture_id=f.id
                 WHERE p.snapshot_id=? AND p.player_ea_id=? AND p.date<=?
                 ORDER BY p.date DESC,p.fixture_key DESC LIMIT 10""",
            (snapshot_id, player_ea_id, snapshot["career_date"]),
            ).fetchall()
        recent_facts = [dict(item) for item in rows[:10]]
        for recent in recent_facts:
            if trusted_actual_position(recent.get("actual_position"), recent.get("actual_position_source")) is None:
                recent["actual_position"] = None
            recent["observed_position_source"] = (recent.get("actual_position_source")
                                                   if recent.get("actual_position") else None)
            recent.pop("actual_position_source", None)
        # Re-emit only positions whose provenance is trusted; nominal/unverified values stay N/D.
        fact("player_recent_matches", "Last recorded player appearances", recent_facts,
             "player match rating and last-match history; positions retained only with trusted position provenance")
        from .match_stats import detailed_player_matches
        detailed_rows = detailed_player_matches(conn, career_id, int(player_ea_id),
                                                 season_indices=[int(snapshot["season_index"])],
                                                 as_of_import_sequence=int(snapshot["import_sequence"]))
        if checkpoint_date is not None:
            detailed_rows = [item for item in detailed_rows
                             if str(item.get("date") or "") < checkpoint_date or int(item.get("fixtureId") or -1) == int(fixture_id)]
        # Keep role-relevant historical GK evidence. The previous all-player
        # metric list contained only outfield attacking indicators and ratings.
        player_match_keys = (("saves", "shots_against", "saving_shots_on_target",
                              "goals_conceded", "passes", "passes_completed",
                              "pass_accuracy_pct_derived", "clearances", "game_rating")
                             if registered_group == "Goleiro" else
                             ("npk_goals", "assists", "npk_expected_goals", "expected_assists",
                              "shots", "key_passes", "tackles", "interceptions", "game_rating"))
        compact_matches = [{"date": item.get("date"), "competition": item.get("competitionName"),
                            "home": item.get("homeTeamName"), "away": item.get("awayTeamName"),
                            "score": [item.get("homeScore"), item.get("awayScore")],
                            "stats": {key: (item.get("stats") or {}).get(key) for key in player_match_keys
                                      if (item.get("stats") or {}).get(key) is not None}}
                           for item in [row for row in detailed_rows if str(row.get("date") or "") <= str(snapshot["career_date"] or "")][:10]]
        if compact_matches:
            fact("player_matchstats", "Player detail from linked MatchStats", compact_matches, "complete linked MatchStats exports; partial season coverage")
        else:
            fact("player_matchstats_missing", "Player MatchStats", "No linked player MatchStats rows in this season", "Atlas linkage status")
        scope = f"player:{player_ea_id}" if mode == "player" else f"player:{player_ea_id}:{mode}"
    elif mode == "team_identity":
        identity = analyze_team_identity(conn, career_id, snapshot_id, through_fixture_id=fixture_id)
        fact("team_statistical_profile", "Team statistical profile from linked matches", {
            "detailed_matches": identity["detailed_matches"], "completed_matches": identity["completed_matches"],
            "coverage_pct": identity["coverage_pct"], "metrics": identity["metrics"],
            "metric_coverage": identity.get("metric_coverage", {}),
            "sample_sufficient": identity["style_sample_sufficient"],
            "unavailable": identity["unavailable"],
        }, "per-field samples from linked MatchStats and FC26 save possession for the managed side; "
           "only evidence available at the selection, excluding other same-day fixtures at a match checkpoint")
        fact("opponent_profiles", "Results against measured opponent shot-volume profiles",
             identity["opponent_profiles"], "ranked opponent team-shot counts and recorded match outcomes; association only")
        if fixture_id is None:
            from .rotation_analysis import rotation_continuity
            rotation = rotation_continuity(conn, career_id, snapshot, [int(snapshot["season_index"])])
            fact("rotation_continuity", "Starting XI continuity and whole-match outcomes", {
                "model_id": rotation["modelId"], "definition": rotation["definition"],
                "coverage": rotation["coverage"], "groups": rotation["groups"],
                "comparison_eligible": rotation["comparisonEligible"],
                "comparison_status": rotation["comparisonStatus"],
                "possession_share": rotation["possessionShare"],
            }, "Atlas deterministic as-of fixture comparison; group means are descriptive, not substitution impact or causation")
        scope = f"team_identity:season:{int(snapshot['season_index'])}"
    else:
        raise ValueError("Unsupported technical commission report type.")

    if mode == "match":
        fact_map = {str(item["id"]): item.get("value") for item in facts}
        match_fact = fact_map.get("match") or {}
        match_stats = fact_map.get("matchstats") or []
        history_context = fact_map.get("pre_match_team_context") or {}
        managed_stats = next((item.get("stats") or {} for item in match_stats
                              if int(item.get("team_ea_id") or -1) == team_id), {})
        season_ref = (history_context.get("season_to_date_reference") or {})
        recent_ref = (history_context.get("last_five_reference") or {})
        season_for = (season_ref.get("for") or {})
        recent_for = (recent_ref.get("for") or {})
        metric_specs = [
            ("Gols marcados", "goals_for", "gols por partida", match_fact.get("managed_score"),
             season_ref.get("goals_for_per_match"), recent_ref.get("goals_for_per_match"),
             (season_ref.get("for") or {}).get("matches", 0), (recent_ref.get("for") or {}).get("matches", 0)),
            ("Gols sofridos", "goals_against", "gols por partida", match_fact.get("opponent_score"),
             season_ref.get("goals_against_per_match"), recent_ref.get("goals_against_per_match"),
             (season_ref.get("for") or {}).get("matches", 0), (recent_ref.get("for") or {}).get("matches", 0)),
        ]
        for label, key, unit, field in (
            ("xG a favor", "expected_goals_derived", "xG na partida", "expected_goals_derived"),
            ("Finalizações", "shots", "tentativas na partida", "shots"),
            ("Finalizações no alvo", "shots_on_target", "tentativas na partida", "shots_on_target"),
            ("Passes", "passes", "tentativas na partida", "passes"),
            ("Precisão de passe", "pass_accuracy_pct_derived", "% na partida", "pass_accuracy_pct_derived"),
            ("Desarmes", "tackles", "eventos na partida", "tackles"),
            ("Interceptações", "interceptions", "eventos na partida", "interceptions"),
        ):
            current = _float(managed_stats.get(field))
            if current is None and key == "expected_goals_derived":
                current = _float(managed_stats.get("npk_expected_goals"))
                key = "npk_expected_goals" if current is not None else key
            if field == "expected_goals_derived":
                season_values = season_for.get("metrics_per_match") or {}
                recent_values = recent_for.get("metrics_per_match") or {}
                season_counts = season_for.get("metric_match_counts") or {}
                recent_counts = recent_for.get("metric_match_counts") or {}
                season_value = season_values.get(key)
                recent_value = recent_values.get(key)
                if current is None and key == "expected_goals_derived":
                    current = _float(managed_stats.get("npk_expected_goals"))
                    key = "npk_expected_goals" if current is not None else key
                season_value = season_values.get(key, season_value)
                recent_value = recent_values.get(key, recent_value)
            else:
                season_values = season_for.get("metrics_per_match") or {}
                recent_values = recent_for.get("metrics_per_match") or {}
                season_counts = season_for.get("metric_match_counts") or {}
                recent_counts = recent_for.get("metric_match_counts") or {}
                season_value, recent_value = season_values.get(key), recent_values.get(key)
            metric_specs.append((label, key, unit, current, season_value, recent_value,
                                 season_counts.get(key, season_for.get("matches", 0)),
                                 recent_counts.get(key, recent_for.get("matches", 0))))
        comparisons = []
        interpretation_directions = {"goals_for": "higher_is_favorable", "goals_against": "lower_is_favorable",
                                     "pass_accuracy_pct_derived": "higher_is_more_accurate",
                                     "expected_goals_derived": "chance_volume_not_conversion", "npk_expected_goals": "chance_volume_not_conversion",
                                     "shots": "attempt_volume_only", "shots_on_target": "attempt_volume_only",
                                     "passes": "pass_volume_only", "tackles": "event_count_only", "interceptions": "event_count_only"}
        for label, key, unit, current, season_value, recent_value, season_n, recent_n in metric_specs:
            if current is None:
                continue
            season_value, recent_value = _float(season_value), _float(recent_value)
            comparisons.append({"metric": label, "metric_key": key, "entity": snapshot["managed_team_name"],
                                "unit": unit, "current_match": round(float(current), 3),
                                "interpretation_direction": interpretation_directions.get(key, "numeric_difference_only"),
                                "season_average": season_value, "last_five_average": recent_value,
                                "difference_vs_season": round(float(current) - season_value, 3) if season_value is not None else None,
                                "difference_vs_last_five": round(float(current) - recent_value, 3) if recent_value is not None else None,
                                "reference_samples": {"season": int(season_n or 0), "last_five": int(recent_n or 0)}})
        current_goals = _float(match_fact.get("managed_score"))
        current_xg = _float(managed_stats.get("expected_goals_derived"))
        historical_xg_key = "expected_goals_derived"
        if current_xg is None:
            current_xg = _float(managed_stats.get("npk_expected_goals"))
            historical_xg_key = "npk_expected_goals"
        historical_xg_season = _float(season_for.get("metrics_per_match", {}).get(historical_xg_key))
        historical_xg_recent = _float(recent_for.get("metrics_per_match", {}).get(historical_xg_key))
        historical_goals_season = _float(season_ref.get("goals_for_per_match"))
        historical_goals_recent = _float(recent_ref.get("goals_for_per_match"))
        if current_goals is not None and current_xg is not None:
            current_delta = round(current_goals - current_xg, 3)
            season_delta = round(historical_goals_season - historical_xg_season, 3) if historical_goals_season is not None and historical_xg_season is not None else None
            recent_delta = round(historical_goals_recent - historical_xg_recent, 3) if historical_goals_recent is not None and historical_xg_recent is not None else None
            comparisons.append({"metric": "Gols menos xG (conversão observada)", "metric_key": "finishing_delta",
                                "entity": snapshot["managed_team_name"], "unit": "gols por partida",
                                "interpretation_direction": "scoring_minus_xg_only_not_player_skill",
                                "current_match": current_delta, "season_average": season_delta,
                                "last_five_average": recent_delta,
                                "difference_vs_season": round(current_delta - season_delta, 3) if season_delta is not None else None,
                                "difference_vs_last_five": round(current_delta - recent_delta, 3) if recent_delta is not None else None,
                                "reference_samples": {"season": int(season_for.get("matches", 0)),
                                                      "last_five": int(recent_for.get("matches", 0))}})
        if comparisons:
            facts.append({"id": "match_comparisons", "label": "Precalculated like-for-like comparisons",
                          "value": comparisons,
                          "source": "Atlas deterministic calculations; same team and metric, current match versus pre-match per-match averages"})
    if mode == "match_player":
        comparison = _match_player_team_comparison(facts, team_id)
        fact("match_player_team_comparison", "Selected player compared with team in this match", comparison,
             "Atlas calculations from linked player and team MatchStats rows; teammate averages exclude the selected player")
    clarifications = _normalize_report_clarifications(clarifications)
    if clarifications:
        fact("coach_context", "Contexto enviado pelo treinador; não verificado pelo Atlas", clarifications,
             "user-supplied narrative; not imported or independently verified")

    from .settings import application_language, normalize_language
    context = {"mode": mode, "career_id": int(career_id), "snapshot_id": int(snapshot_id),
               "career_date": snapshot["career_date"], "managed_team": snapshot["managed_team_name"],
               "managed_team_ea_id": team_id, "season_index": int(snapshot["season_index"]), "report_version": REPORT_VERSION,
               "language": normalize_language(language_override) if language_override else application_language(), "facts": facts}
    if mode == "next_match":
        options = next((item.get("value") for item in facts if item["id"] == "formation_options"), [])
        context["allowed_formations"] = options
    context["report_subject"] = report_subject(context)
    role = player_role(context)
    if role is not None:
        context["role_analysis"] = role
    context["analysis_focus"] = report_focus(context)
    if report_player_rows:
        context["_report_player_rows"] = report_player_rows
    return context, [str(item["id"]) for item in facts], scope


def _report_source_hash(context: dict[str, Any], career_id: int, mode: str, scope: str) -> str:
    # A later selected snapshot may point at the same immutable fixture export.
    # Keep the selected snapshot in the report context, but key reuse to source
    # evidence so the same match does not become stale solely due to navigation.
    stable_facts = []
    for item in context.get("facts", []):
        if item.get("id") == "match_evidence" and isinstance(item.get("value"), dict):
            item = {**item, "value": {key: value for key, value in item["value"].items()
                                       if key not in {"snapshotId", "selectedSnapshotCareerDate"}}}
        stable_facts.append(item)
    stable = {"career_id": int(career_id), "mode": mode, "scope_key": scope,
              "season_index": context.get("season_index"), "report_version": REPORT_VERSION,
              "language": context.get("language"),
              "facts": stable_facts, "allowed_formations": context.get("allowed_formations"),
              "role_analysis": context.get("role_analysis")}
    if mode == "match_player":
        stable["mode_contract_version"] = MATCH_PLAYER_REPORT_CONTRACT
    if mode in {"match", "match_player", "next_match"}:
        stable["match_context_contract_version"] = MATCH_CONTEXT_REPORT_CONTRACT
    if mode == "match":
        stable["match_report_contract_version"] = MATCH_REPORT_CONTRACT
    return hashlib.sha256(json.dumps(stable, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _report_fact_map(context: dict[str, Any]) -> dict[str, Any]:
    return {str(item.get("id")): item.get("value") for item in context.get("facts", []) if isinstance(item, dict)}


def _match_player_team_comparison(facts: list[dict[str, Any]], team_id: int) -> dict[str, Any] | None:
    """Precompute same-match player-versus-team signals for the technical analyst."""
    values = {str(item.get("id")): item.get("value") for item in facts if isinstance(item, dict)}
    selected = values.get("selected_match_player")
    if not isinstance(selected, dict):
        return None
    player_id = int(selected.get("player_ea_id") or -1)
    participants = [row for row in values.get("match_players", []) or []
                    if isinstance(row, dict) and int(row.get("team_ea_id") or -1) == int(team_id)
                    and _float(row.get("minutes")) is not None and float(row.get("minutes") or 0) > 0]
    own_stats = selected.get("stats") or {}
    peers = [row for row in participants if int(row.get("player_ea_id") or -1) != player_id]
    team_row = next((row for row in values.get("matchstats", []) or []
                     if isinstance(row, dict) and int(row.get("team_ea_id") or -1) == int(team_id)), {})
    team_stats = team_row.get("stats") or {}
    specs = {
        "npk_goals": "scoring", "goals_derived": "scoring", "assists": "chance_creation",
        "npk_expected_goals": "chance_quality_volume", "expected_assists": "chance_creation",
        "shots": "attempt_volume", "shots_on_target": "attempt_volume", "key_passes": "chance_creation",
        "passes": "pass_volume", "passes_completed": "pass_volume",
        "pass_accuracy_pct_derived": "passing_efficiency",
        "passes_under_pressure": "pressure_pass_volume",
        "passes_completed_under_pressure": "pressure_pass_volume",
        "pressure_pass_accuracy_pct": "pressure_pass_efficiency",
        "dribbles": "dribble_volume", "dribbles_completed": "dribble_volume",
        "dribble_success_pct_derived": "dribble_efficiency",
        "crosses_attempted": "cross_volume", "crosses_delivered": "cross_volume",
        "cross_success_pct_derived": "cross_efficiency", "tackles": "defensive_actions",
        "interceptions": "defensive_actions", "clearances": "defensive_actions", "blocks": "defensive_actions",
        "possession_won": "recoveries", "possession_lost": "turnovers",
        "offense_duels_won": "duel_outcomes", "defense_duels_won": "duel_outcomes",
        "aerial_duels_won": "duel_outcomes", "offense_duels_attempted": "duel_outcomes",
        "defense_duels_attempted": "duel_outcomes", "aerial_duels_attempted": "duel_outcomes",
        "offense_duel_success_pct_derived": "duel_efficiency",
        "defense_duel_success_pct_derived": "duel_efficiency",
        "aerial_duel_success_pct_derived": "duel_efficiency",
        "saves": "goalkeeping_outcomes", "saving_shots_on_target": "goalkeeping_outcomes",
        "goals_conceded": "goalkeeping_outcomes",
    }
    rate_metrics = {"pass_accuracy_pct_derived", "pressure_pass_accuracy_pct",
                    "dribble_success_pct_derived", "cross_success_pct_derived",
                    "offense_duel_success_pct_derived", "defense_duel_success_pct_derived",
                    "aerial_duel_success_pct_derived"}
    additive_metrics = {"npk_goals", "goals_derived", "assists", "shots", "shots_on_target",
                        "key_passes", "passes", "passes_completed", "passes_under_pressure",
                        "passes_completed_under_pressure", "dribbles", "dribbles_completed",
                        "crosses_attempted", "crosses_delivered", "tackles", "interceptions",
                        "clearances", "blocks", "possession_won", "possession_lost",
                        "offense_duels_won", "defense_duels_won", "aerial_duels_won",
                        "offense_duels_attempted", "defense_duels_attempted", "aerial_duels_attempted"}
    metrics: dict[str, dict[str, Any]] = {}
    player_minutes = _float(selected.get("minutes")) or 0.0
    for key, meaning in specs.items():
        player_value = _float(own_stats.get(key))
        if player_value is None:
            continue
        peer_values = [(row, _float((row.get("stats") or {}).get(key))) for row in peers]
        peer_values = [(row, value) for row, value in peer_values if value is not None]
        peer_average = sum(value for _, value in peer_values) / len(peer_values) if peer_values else None
        team_total = _float(team_stats.get(key))
        if key == "pass_accuracy_pct_derived" and team_total is None:
            team_passes = _float(team_stats.get("passes"))
            team_completed = _float(team_stats.get("passes_completed"))
            if team_passes and team_completed is not None:
                team_total = round(team_completed * 100 / team_passes, 3)
        ranked_values = [_float((row.get("stats") or {}).get(key)) for row in participants]
        ranked_values = [value for value in ranked_values if value is not None]
        rank = 1 + sum(value > player_value for value in ranked_values)
        minutes_values = [(row, _float(row.get("minutes")) or 0.0) for row, _ in peer_values]
        peer_per90 = [(_float((row.get("stats") or {}).get(key)) * 90 / mins)
                      for row, mins in minutes_values if mins > 0]
        metrics[key] = {
            "interpretation_type": meaning,
            "player_value": round(player_value, 3),
            "team_value": round(team_total, 3) if team_total is not None else None,
            "team_value_type": "collective_rate" if key in rate_metrics else "whole_team_match_total",
            "difference_vs_team": round(player_value - team_total, 3)
                if team_total is not None and key in rate_metrics else None,
            "team_share_pct": round(player_value * 100 / team_total, 1)
                if team_total and key in additive_metrics else None,
            "teammate_average_excluding_player": round(peer_average, 3) if peer_average is not None else None,
            "difference_vs_teammate_average": round(player_value - peer_average, 3) if peer_average is not None else None,
            "teammates_with_data": len(peer_values),
            "rank_among_exported_players": rank if ranked_values else None,
            "players_with_data": len(ranked_values),
            "player_per90": round(player_value * 90 / player_minutes, 3) if player_minutes > 0 else None,
            "teammate_average_per90": round(sum(peer_per90) / len(peer_per90), 3) if peer_per90 else None,
        }
    if not metrics:
        return None
    return {"player_ea_id": player_id, "player_name": selected.get("name"),
            "team_name": selected.get("team_name"), "position": selected.get("observed_position") or selected.get("registered_position"),
            "position_source": "observed" if selected.get("observed_position") else "registered only",
            "comparison_scope": "same completed match; exported managed-team participants only",
            "metrics": metrics,
            "interpretation_guard": "Counts are workload, not quality by themselves. Compare efficiency and role evidence; peer mean excludes the selected player. Missing values are not zero."}


def _commission_note(context: dict[str, Any]) -> dict[str, Any] | None:
    if context.get("mode") != "match":
        return None
    facts = _report_fact_map(context)
    match = facts.get("match") or {}
    if not match.get("completed") or match.get("managed_score") is None or match.get("opponent_score") is None:
        return None
    goals_for, goals_against = int(match["managed_score"]), int(match["opponent_score"])
    opponent = str(match.get("away") if match.get("managed_team_side") == "home" else match.get("home") or "adversário")
    language = context.get("language", "pt-BR")
    refs = ["match"]
    history = facts.get("opponent_history") or {}
    first_recorded_win = int(history.get("previous_wins") or 0) == 0
    if goals_for > goals_against and goals_for - goals_against >= 3:
        if first_recorded_win:
            refs.append("opponent_history")
            templates = {
                "pt-BR": f"Professor, essa entra para a história registrada da carreira: grande vitória por {goals_for}–{goals_against} contra {opponent}, primeiro triunfo registrado sobre o rival.",
                "en-GB": f"Professor, this goes into the career record: a great {goals_for}–{goals_against} win over {opponent}, the first recorded victory against this opponent.",
                "es-ES": f"Profesor, queda en la historia registrada de la carrera: gran victoria por {goals_for}–{goals_against} ante {opponent}, primer triunfo registrado frente al rival.",
            }
        else:
            templates = {
                "pt-BR": f"Grande vitória da equipe: {goals_for}–{goals_against} contra {opponent}.",
                "en-GB": f"A big team win: {goals_for}–{goals_against} against {opponent}.",
                "es-ES": f"Gran victoria del equipo: {goals_for}–{goals_against} ante {opponent}.",
            }
    elif goals_for > goals_against:
        templates = {"pt-BR": f"Vitória registrada: {goals_for}–{goals_against} contra {opponent}.",
                     "en-GB": f"Recorded win: {goals_for}–{goals_against} against {opponent}.",
                     "es-ES": f"Victoria registrada: {goals_for}–{goals_against} ante {opponent}."}
    elif goals_for == goals_against:
        templates = {"pt-BR": f"Empate registrado: {goals_for}–{goals_against} contra {opponent}.",
                     "en-GB": f"Recorded draw: {goals_for}–{goals_against} against {opponent}.",
                     "es-ES": f"Empate registrado: {goals_for}–{goals_against} ante {opponent}."}
    else:
        templates = {"pt-BR": f"Resultado da partida: derrota por {goals_for}–{goals_against} contra {opponent}.",
                     "en-GB": f"Match result: a {goals_for}–{goals_against} defeat against {opponent}.",
                     "es-ES": f"Resultado del partido: derrota por {goals_for}–{goals_against} ante {opponent}."}
    return {"text": templates.get(language, templates["pt-BR"]), "fact_refs": refs}


def _deterministic_match_summary(context: dict[str, Any]) -> dict[str, Any] | None:
    if context.get("mode") not in {"match", "match_player"}:
        return None
    match = _report_fact_map(context).get("match") or {}
    if match.get("managed_score") is None or match.get("opponent_score") is None:
        return None
    team = str(context.get("managed_team") or "Managed team")
    opponent = str(match.get("away") if match.get("managed_team_side") == "home" else match.get("home") or "opponent")
    gf, ga = int(match["managed_score"]), int(match["opponent_score"])
    language = context.get("language", "pt-BR")
    outcome = ("venceu" if gf > ga else "empatou com" if gf == ga else "perdeu para") if language == "pt-BR" else (
        "beat" if gf > ga else "drew with" if gf == ga else "lost to") if language == "en-GB" else (
        "venció a" if gf > ga else "empató con" if gf == ga else "perdió ante")
    if context.get("mode") == "match_player":
        player = _report_fact_map(context).get("selected_match_player") or {}
        name = str(player.get("name") or "Player")
        stats = player.get("stats") or {}
        rating = player.get("rating")
        minute = player.get("minutes")
        if language == "pt-BR":
            text = f"{name}: {minute if minute is not None else 'N/D'} min, nota {rating if rating is not None else 'N/D'}; {int(stats['npk_goals'])} gols e {int(stats['assists'])} assistências registrados." if stats.get("npk_goals") is not None and stats.get("assists") is not None else f"{name}: atuação individual baseada nos minutos, nota e estatísticas disponíveis nesta partida."
        elif language == "en-GB":
            text = f"{name}: {minute if minute is not None else 'N/D'} min, rating {rating if rating is not None else 'N/D'}; {int(stats['npk_goals'])} goals and {int(stats['assists'])} assists recorded." if stats.get("npk_goals") is not None and stats.get("assists") is not None else f"{name}: individual review based on the minutes, rating and statistics available for this match."
        else:
            text = f"{name}: {minute if minute is not None else 'N/D'} min, nota {rating if rating is not None else 'N/D'}; {int(stats['npk_goals'])} goles y {int(stats['assists'])} asistencias registrados." if stats.get("npk_goals") is not None and stats.get("assists") is not None else f"{name}: análisis individual basado en los minutos, la nota y las estadísticas disponibles en este partido."
        return {"text": text, "fact_refs": ["selected_match_player"]}
    score = f"{gf}–{ga}"
    comp = str(match.get("competition") or "")
    if language == "pt-BR":
        text = f"{team} {outcome} {opponent} por {score}{f' na {comp}' if comp else ''}."
    elif language == "en-GB":
        text = f"{team} {outcome} {opponent} {score}{f' in {comp}' if comp else ''}."
    else:
        text = f"{team} {outcome} {opponent} por {score}{f' en {comp}' if comp else ''}."
    return {"text": text, "fact_refs": ["match"]}


def _fact_number(value: Any, language: str, decimals: int = 1) -> str | None:
    number = _float(value)
    if number is None:
        return None
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    rendered = f"{number:.{decimals}f}".rstrip("0").rstrip(".")
    return rendered.replace(".", ",") if language in {"pt-BR", "es-ES"} else rendered


def _deterministic_match_player_summary(context: dict[str, Any]) -> dict[str, Any]:
    facts = _report_fact_map(context)
    player = facts.get("selected_match_player") or {}
    stats = player.get("stats") or {}
    language = str(context.get("language") or "pt-BR")
    name = str(player.get("name") or "Player")
    minutes = _fact_number(player.get("minutes"), language, 0) or "N/D"
    rating = _fact_number(player.get("rating"), language, 1) or "N/D"
    goals = stats.get("goals_derived")
    if goals is None:
        goals = stats.get("npk_goals")
    assists = stats.get("assists")
    goal_value = _fact_number(goals, language, 0)
    assist_value = _fact_number(assists, language, 0)
    if language == "en-GB":
        text = f"{name}: {minutes} min, rating {rating}"
        if goal_value is not None and assist_value is not None:
            text += f"; {goal_value} {('goal' if goal_value == '1' else 'goals')} and {assist_value} {('assist' if assist_value == '1' else 'assists')} recorded."
        else:
            text += "; match figures are incomplete."
    elif language == "es-ES":
        text = f"{name}: {minutes} min, nota {rating}"
        if goal_value is not None and assist_value is not None:
            text += f"; {goal_value} {('gol' if goal_value == '1' else 'goles')} y {assist_value} {('asistencia' if assist_value == '1' else 'asistencias')} registrados."
        else:
            text += "; las cifras del partido están incompletas."
    else:
        text = f"{name}: {minutes} min, nota {rating}"
        if goal_value is not None and assist_value is not None:
            text += f"; {goal_value} {('gol' if goal_value == '1' else 'gols')} e {assist_value} {('assistência' if assist_value == '1' else 'assistências')} registrados."
        else:
            text += "; os números da partida estão incompletos."
    return {"text": text, "kind": "fact", "limitations": "",
            "fact_refs": ["selected_match_player"], "model_generated": False}


def _technical_match_player_fallback_summary(context: dict[str, Any]) -> dict[str, Any]:
    """Give a bounded match verdict when every model verdict fails validation."""
    facts = _report_fact_map(context)
    player = facts.get("selected_match_player") or {}
    stats = player.get("stats") or {}
    comparison = (facts.get("match_player_team_comparison") or {}).get("metrics") or {}
    role = (context.get("role_analysis") or {}).get("role")
    language = str(context.get("language") or "pt-BR")
    rating = _float(player.get("rating"))
    rating_text = _fact_number(rating, language, 1) or "N/D"
    name = str(player.get("name") or "Jogador")
    labels = {
        "pt-BR": {"goal": ("gol", "gols"), "assist": ("assistência", "assistências"),
                  "shots": "chutes", "conceded": "gols sofridos", "saves": "defesas",
                  "opponent_xg": "xG adversário", "duels": "duelos defensivos",
                  "passes": "passes certos ante", "team": "do time", "rating": "nota",
                  "low": "atuação abaixo do esperado", "mixed": "atuação de resultado misto",
                  "positive": "atuação positiva", "decisive": "atuação decisiva",
                  "caveat": " O xG descreve as chances do adversário e não atribui sozinho os gols ao goleiro.",
                  "limit": "Uma partida isolada não confirma tendência."},
        "en-GB": {"goal": ("goal", "goals"), "assist": ("assist", "assists"),
                  "shots": "shots", "conceded": "goals conceded", "saves": "saves",
                  "opponent_xg": "opponent xG", "duels": "defensive duels",
                  "passes": "pass accuracy versus", "team": "for the team", "rating": "rating",
                  "low": "below-par display", "mixed": "mixed display",
                  "positive": "positive display", "decisive": "decisive display",
                  "caveat": " Opponent xG describes chance quality and cannot assign goals solely to the keeper.",
                  "limit": "One match does not establish a trend."},
        "es-ES": {"goal": ("gol", "goles"), "assist": ("asistencia", "asistencias"),
                  "shots": "tiros", "conceded": "goles encajados", "saves": "paradas",
                  "opponent_xg": "xG rival", "duels": "duelos defensivos",
                  "passes": "precisión de pase frente a", "team": "del equipo", "rating": "nota",
                  "low": "actuación por debajo de lo esperado", "mixed": "actuación mixta",
                  "positive": "actuación positiva", "decisive": "actuación decisiva",
                  "caveat": " El xG describe las ocasiones del rival y no atribuye los goles solo al portero.",
                  "limit": "Un partido no confirma una tendencia."},
    }.get(language, {})
    refs = ["selected_match_player"]
    signals: list[str] = []
    goals = _float(stats.get("goals_derived")) or _float(stats.get("npk_goals")) or 0
    assists = _float(stats.get("assists")) or 0
    if role == "goalkeeper":
        conceded = _float(stats.get("goals_conceded"))
        saves = _float(stats.get("saves"))
        opponent = (context.get("role_analysis") or {}).get("goalkeeper_match_context") or {}
        opponent_xg = _float(opponent.get("opponent_xg"))
        if conceded is not None:
            signals.append(f"{_fact_number(conceded, language, 0)} {labels['conceded']}")
        if saves is not None:
            signals.append(f"{_fact_number(saves, language, 0)} {labels['saves']}")
        if opponent_xg is not None:
            signals.append(f"{labels['opponent_xg']} {_fact_number(opponent_xg, language, 2)}")
            refs.append("matchstats")
        verdict = labels["low"] if rating is not None and rating < 6.5 else labels["mixed"]
        caveat = labels["caveat"] if opponent_xg is not None else ""
    else:
        if goals:
            signals.append(f"{_fact_number(goals, language, 0)} {labels['goal'][0 if goals == 1 else 1]}")
            shots = _float(stats.get("shots"))
            xg = _float(stats.get("npk_expected_goals"))
            if shots:
                signals.append(f"{_fact_number(shots, language, 0)} {labels['shots']}")
            if xg:
                signals.append(f"NPK-xG {_fact_number(xg, language, 2)}")
        if assists:
            signals.append(f"{_fact_number(assists, language, 0)} {labels['assist'][0 if assists == 1 else 1]}")
        attempts = _float(stats.get("defense_duels_attempted"))
        won = _float(stats.get("defense_duels_won"))
        if role in {"centre_back", "fullback", "defensive_midfielder"} and attempts and won is not None:
            signals.append(f"{_fact_number(won, language, 0)}/{_fact_number(attempts, language, 0)} {labels['duels']}")
        passing = comparison.get("pass_accuracy_pct_derived") or {}
        rate, team_rate = _float(passing.get("player_value")), _float(passing.get("team_value"))
        if rate is not None and team_rate is not None and abs(rate - team_rate) >= 12:
            signals.append(f"{_fact_number(rate, language, 1)}% {labels['passes']} {_fact_number(team_rate, language, 1)}% {labels['team']}")
            refs.append("match_player_team_comparison")
        if goals >= 2 or rating is not None and rating >= 8.5:
            verdict = labels["decisive"]
        elif rating is not None and rating < 6.5:
            verdict = labels["low"]
        elif goals or assists or rating is not None and rating >= 7.4:
            verdict = labels["positive"]
        else:
            verdict = labels["mixed"]
        caveat = ""
    if not signals:
        signals.append(f"{labels['rating']} {rating_text}")
    text = f"{name}: {verdict} ({labels['rating']} {rating_text}); " + ", ".join(signals[:3]) + "." + caveat
    return {"text": text, "kind": "inference", "limitations": labels["limit"],
            "fact_refs": list(dict.fromkeys(refs)), "model_generated": False}


def _deterministic_match_player_observations(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Select up to four concise, source-bound match facts without LLM ranking."""
    facts = _report_fact_map(context)
    player = facts.get("selected_match_player") or {}
    stats = player.get("stats") or {}
    language = str(context.get("language") or "pt-BR")
    role = (context.get("role_analysis") or {}).get("role", "unknown")
    observations: dict[str, dict[str, Any]] = {}

    def add(category: str, text: str, refs: list[str] | None = None) -> None:
        if text:
            observations[category] = {"text": text, "kind": "fact", "limitations": "",
                                      "fact_refs": refs or ["selected_match_player"]}

    goals = stats.get("goals_derived") if stats.get("goals_derived") is not None else stats.get("npk_goals")
    assists = _float(stats.get("assists"))
    shots = _float(stats.get("shots"))
    shots_on_target = _float(stats.get("shots_on_target"))
    xg = stats.get("npk_expected_goals")
    xa = stats.get("expected_assists")
    key_passes = _float(stats.get("key_passes"))
    goals_num = _float(goals)
    xg_num, xa_num = _float(xg), _float(xa)
    attack_parts: list[str] = []
    if goals_num is not None and goals_num > 0:
        shown = _fact_number(goals_num, language, 0)
        if language == "en-GB":
            attack_parts.append(f"{shown} {('goal' if goals_num == 1 else 'goals')}")
        elif language == "es-ES":
            attack_parts.append(f"{shown} {('gol' if goals_num == 1 else 'goles')}")
        else:
            attack_parts.append(f"{shown} {('gol' if goals_num == 1 else 'gols')}")
    if assists is not None and assists > 0:
        shown = _fact_number(assists, language, 0)
        attack_parts.append((f"{shown} {('assist' if assists == 1 else 'assists')}" if language == "en-GB"
                             else f"{shown} {('asistencia' if assists == 1 else 'asistencias')}" if language == "es-ES"
                             else f"{shown} {('assistência' if assists == 1 else 'assistências')}"))
    if shots is not None and shots > 0:
        shown = _fact_number(shots, language, 0)
        on_target = _fact_number(shots_on_target, language, 0)
        if language == "en-GB":
            attack_parts.append(f"{shown} shots" + (f", {on_target} on target" if on_target is not None else ""))
        elif language == "es-ES":
            attack_parts.append(f"{shown} tiros" + (f", {on_target} a puerta" if on_target is not None else ""))
        else:
            attack_parts.append(f"{shown} chutes" + (f", {on_target} no alvo" if on_target is not None else ""))
    if xg_num is not None and xg_num > 0:
        shown = _fact_number(xg_num, language, 2)
        attack_parts.append(f"NPK-xG {shown}" if language == "en-GB" else f"NPK-xG de {shown}")
    if xa_num is not None and xa_num > 0:
        shown = _fact_number(xa_num, language, 2)
        attack_parts.append(f"xA {shown}")
    if key_passes is not None and key_passes > 0:
        shown = _fact_number(key_passes, language, 0)
        attack_parts.append((f"{shown} {('key pass' if key_passes == 1 else 'key passes')}" if language == "en-GB" else
                             f"{shown} {('pase clave' if key_passes == 1 else 'pases clave')}" if language == "es-ES" else
                             f"{shown} {('passe-chave' if key_passes == 1 else 'passes-chave')}"))
    if attack_parts:
        lead = {"pt-BR": "Registrou", "en-GB": "Recorded", "es-ES": "Registró"}.get(language, "Registrou")
        add("attack", f"{lead} " + "; ".join(attack_parts) + ".")

    passes = _float(stats.get("passes"))
    completed = _float(stats.get("passes_completed"))
    pressure = _float(stats.get("passes_under_pressure"))
    pressure_completed = _float(stats.get("passes_completed_under_pressure"))
    if passes is not None and passes > 0 and completed is not None:
        accuracy = _float(stats.get("pass_accuracy_pct_derived"))
        ratio = f"{_fact_number(completed, language, 0)}/{_fact_number(passes, language, 0)}"
        if language == "en-GB":
            text = f"Completed {ratio} passes" + (f" ({_fact_number(accuracy, language)}%)" if accuracy is not None else "")
            if pressure is not None and pressure > 0 and pressure_completed is not None:
                text += f"; under pressure, { _fact_number(pressure_completed, language, 0)}/{_fact_number(pressure, language, 0)} completed"
            text += "."
        elif language == "es-ES":
            text = f"Completó {ratio} pases" + (f" ({_fact_number(accuracy, language)}%)" if accuracy is not None else "")
            if pressure is not None and pressure > 0 and pressure_completed is not None:
                text += f"; bajo presión, { _fact_number(pressure_completed, language, 0)}/{_fact_number(pressure, language, 0)} completados"
            text += "."
        else:
            text = f"Completou {ratio} passes" + (f" ({_fact_number(accuracy, language)}%)" if accuracy is not None else "")
            if pressure is not None and pressure > 0 and pressure_completed is not None:
                text += f"; sob pressão, { _fact_number(pressure_completed, language, 0)}/{_fact_number(pressure, language, 0)} completos"
            text += "."
        add("passing", text)

    dribbles = _float(stats.get("dribbles"))
    dribbles_completed = _float(stats.get("dribbles_completed"))
    crosses = _float(stats.get("crosses_attempted"))
    crosses_completed = _float(stats.get("crosses_delivered"))
    creation_parts: list[str] = []
    if dribbles is not None and dribbles > 0 and dribbles_completed is not None:
        pct = _float(stats.get("dribble_success_pct_derived"))
        if language == "en-GB":
            creation_parts.append(f"Dribbles completed: {_fact_number(dribbles_completed, language, 0)}/{_fact_number(dribbles, language, 0)}" + (f" ({_fact_number(pct, language)}%)" if pct is not None else ""))
        elif language == "es-ES":
            creation_parts.append(f"Regates completados: {_fact_number(dribbles_completed, language, 0)}/{_fact_number(dribbles, language, 0)}" + (f" ({_fact_number(pct, language)}%)" if pct is not None else ""))
        else:
            creation_parts.append(f"Dribles completos: {_fact_number(dribbles_completed, language, 0)}/{_fact_number(dribbles, language, 0)}" + (f" ({_fact_number(pct, language)}%)" if pct is not None else ""))
    if crosses is not None and crosses > 0 and crosses_completed is not None:
        creation_parts.append((f"crosses completed: {_fact_number(crosses_completed, language, 0)}/{_fact_number(crosses, language, 0)}" if language == "en-GB" else
                               f"centros completados: {_fact_number(crosses_completed, language, 0)}/{_fact_number(crosses, language, 0)}" if language == "es-ES" else
                               f"cruzamentos completados: {_fact_number(crosses_completed, language, 0)}/{_fact_number(crosses, language, 0)}"))
    if creation_parts:
        lead = {"pt-BR": "", "en-GB": "", "es-ES": ""}.get(language, "")
        add("creation", lead + "; ".join(creation_parts) + ".")

    duel_parts: list[str] = []
    for attempts_key, won_key, pt, en, es in (
        ("offense_duels_attempted", "offense_duels_won", "duelos ofensivos", "attacking duels", "duelos ofensivos"),
        ("defense_duels_attempted", "defense_duels_won", "duelos defensivos", "defensive duels", "duelos defensivos"),
        ("aerial_duels_attempted", "aerial_duels_won", "duelos aéreos", "aerial duels", "duelos aéreos"),
    ):
        attempts, won = _float(stats.get(attempts_key)), _float(stats.get(won_key))
        if attempts is not None and attempts > 0 and won is not None:
            label = en if language == "en-GB" else es if language == "es-ES" else pt
            duel_parts.append(f"{label} {_fact_number(won, language, 0)}/{_fact_number(attempts, language, 0)}")
    if duel_parts:
        lead = {"pt-BR": "Disputas registradas:", "en-GB": "Recorded duels:", "es-ES": "Duelos registrados:"}.get(language, "Disputas registradas:")
        add("duels", lead + " " + "; ".join(duel_parts) + ".")

    won_possession = _float(stats.get("possession_won"))
    lost_possession = _float(stats.get("possession_lost"))
    if ((won_possession is not None and won_possession > 0)
            or (lost_possession is not None and lost_possession > 0)):
        possession_parts = []
        if won_possession is not None:
            won_label = "possession won" if language == "en-GB" else "posesión recuperada" if language == "es-ES" else "posse recuperada"
            possession_parts.append(f"{won_label}: {_fact_number(won_possession, language, 0)}")
        if lost_possession is not None:
            lost_label = "possession lost" if language == "en-GB" else "posesión perdida" if language == "es-ES" else "posse perdida"
            possession_parts.append(f"{lost_label}: {_fact_number(lost_possession, language, 0)}")
        if language == "en-GB":
            text = "; ".join(possession_parts) + "."
        elif language == "es-ES":
            text = "; ".join(possession_parts) + "."
        else:
            text = "; ".join(possession_parts) + "."
        add("possession", text)
    for key, label_pt, label_en, label_es in (
        ("tackles", "desarmes", "tackles", "entradas"),
        ("interceptions", "interceptações", "interceptions", "intercepciones"),
        ("clearances", "cortes", "clearances", "despejes"),
        ("blocks", "bloqueios", "blocks", "bloqueos"),
    ):
        value = _float(stats.get(key))
        if value is not None and value > 0:
            label = label_en if language == "en-GB" else label_es if language == "es-ES" else label_pt
            add("defending", f"{_fact_number(value, language, 0)} {label} registrados." if language != "en-GB"
                else f"{_fact_number(value, language, 0)} {label} recorded.")
            break

    keeper_context = (context.get("role_analysis") or {}).get("goalkeeper_match_context") or {}
    if role == "goalkeeper":
        outcomes = keeper_context.get("goalkeeper_recorded_outcomes") or {}
        opponent = str(keeper_context.get("opponent_team_name") or "")
        xg = _fact_number(keeper_context.get("opponent_xg"), language, 2)
        xg_metric = keeper_context.get("opponent_xg_metric")
        opponent_shots = _fact_number(keeper_context.get("opponent_shots_on_target"), language, 0)
        parts: list[str] = []
        if xg is not None:
            is_total_xg = xg_metric == "expected_goals_derived"
            xg_label = (("opponent total xG (Atlas-derived)" if is_total_xg else "opponent NPK-xG (penalties excluded)") if language == "en-GB" else
                        ("xG total del rival (derivado por Atlas)" if is_total_xg else "NPK-xG del rival (sin penaltis)") if language == "es-ES" else
                        ("xG total do adversário (derivado pelo Atlas)" if is_total_xg else "NPK-xG do adversário (sem pênaltis)"))
            parts.append(f"{xg_label}: {xg}")
        if opponent_shots is not None:
            parts.append((f"{opponent_shots} opposition shots on target" if language == "en-GB" else
                          f"{opponent_shots} tiros a puerta del rival" if language == "es-ES" else
                          f"{opponent_shots} chutes do adversário no alvo"))
        saves = _fact_number(outcomes.get("saves"), language, 0)
        conceded = _fact_number(outcomes.get("goals_conceded"), language, 0)
        if saves is not None:
            parts.append((f"keeper saves: {saves}" if language == "en-GB" else
                          f"paradas del portero: {saves}" if language == "es-ES" else
                          f"defesas do goleiro: {saves}"))
        if conceded is not None:
            parts.append((f"goals conceded: {conceded}" if language == "en-GB" else
                          f"goles encajados: {conceded}" if language == "es-ES" else
                          f"gols sofridos: {conceded}"))
        if parts:
            add("goalkeeper", (opponent + ": " if opponent else "") + "; ".join(parts) + ".",
                ["matchstats", "selected_match_player"] if xg is not None else ["selected_match_player"])
        elif not keeper_context:
            # Keep the goalkeeper report useful when opponent xG/context is unavailable;
            # never imply a comparison that the source data cannot support.
            saves = _fact_number(stats.get("saves"), language, 0)
            shots_faced = _fact_number(stats.get("shots_faced"), language, 0)
            conceded = _fact_number(stats.get("goals_conceded"), language, 0)
            fallback_parts: list[str] = []
            if saves is not None:
                fallback_parts.append((f"saves: {saves}" if language == "en-GB" else
                                       f"paradas: {saves}" if language == "es-ES" else
                                       f"defesas: {saves}"))
            if shots_faced is not None:
                fallback_parts.append((f"shots faced: {shots_faced}" if language == "en-GB" else
                                       f"tiros enfrentados: {shots_faced}" if language == "es-ES" else
                                       f"chutes enfrentados: {shots_faced}"))
            if conceded is not None:
                fallback_parts.append((f"goals conceded: {conceded}" if language == "en-GB" else
                                       f"goles encajados: {conceded}" if language == "es-ES" else
                                       f"gols sofridos: {conceded}"))
            if fallback_parts:
                add("goalkeeper", "; ".join(fallback_parts) + ".")

    order = {
        "goalkeeper": ("goalkeeper", "passing", "defending", "possession"),
        "centre_back": ("defending", "duels", "passing", "possession", "attack", "creation"),
        "fullback": ("defending", "creation", "passing", "attack", "duels", "possession"),
        "defensive_midfielder": ("defending", "passing", "duels", "possession", "creation", "attack"),
        "central_midfielder": ("passing", "defending", "creation", "attack", "duels", "possession"),
        "attacking_midfielder": ("creation", "attack", "passing", "duels", "defending", "possession"),
        "winger": ("creation", "attack", "passing", "duels", "defending", "possession"),
        "striker": ("attack", "creation", "passing", "duels", "defending", "possession"),
        "unknown": ("attack", "creation", "passing", "duels", "defending", "possession"),
    }.get(role, ("attack", "creation", "passing", "duels", "defending", "possession"))
    return [observations[key] for key in order if key in observations][:4]


def _team_possession_standout(context: dict[str, Any]) -> dict[str, Any] | None:
    """Preserve a team-leading ball-recovery contribution regardless of outfield role."""
    role = (context.get("role_analysis") or {}).get("role")
    if not role or role == "goalkeeper":
        return None
    facts = _report_fact_map(context)
    selected = facts.get("selected_match_player") or {}
    value = _float((selected.get("stats") or {}).get("possession_won"))
    comparison = ((facts.get("match_player_team_comparison") or {}).get("metrics") or {}).get("possession_won") or {}
    rank = _float(comparison.get("rank_among_exported_players"))
    count = _float(comparison.get("players_with_data"))
    share = _float(comparison.get("team_share_pct"))
    total = _float(comparison.get("team_value"))
    if value is None or value < 4 or rank != 1 or count is None or count < 5 or share is None or share < 20:
        return None
    language = str(context.get("language") or "pt-BR")
    won = _fact_number(value, language, 0)
    team_total = _fact_number(total, language, 0)
    percentage = _fact_number(share, language, 1)
    cohort = _fact_number(count, language, 0)
    if language == "en-GB":
        text = f"Won possession {won} times ({percentage}% of the team's {team_total}); the highest count among {cohort} exported players. A standout defensive contribution in this match."
    elif language == "es-ES":
        text = f"Recuperó la posesión {won} veces ({percentage}% de las {team_total} del equipo); la cifra más alta entre {cohort} jugadores exportados. Un aporte defensivo destacado en este partido."
    else:
        text = f"Ganhou a posse {won} vezes ({percentage}% das {team_total} recuperações do time); maior marca entre {cohort} participantes. Foi um destaque defensivo nesta partida."
    return {"text": text, "kind": "inference", "limitations": "Comparação limitada a esta partida e aos participantes exportados.",
            "fact_refs": ["selected_match_player", "match_player_team_comparison"], "model_generated": False}


def _competitive_match_observation(context: dict[str, Any]) -> dict[str, Any] | None:
    """Make verified opponent strength, division, rank and phase visible in the team report."""
    fact = _report_fact_map(context).get("pre_match_competitive_context") or {}
    if not fact.get("available"):
        return None
    managed, opponent = fact.get("managed_team") or {}, fact.get("opponent") or {}
    gap = _float(fact.get("opponent_overall_gap"))
    own = _float(managed.get("squad_average_overall"))
    rival = _float(opponent.get("squad_average_overall"))
    material_gap = gap is not None and own is not None and rival is not None and abs(gap) >= 5
    own_level, rival_level = managed.get("league_level"), opponent.get("league_level")
    different_divisions = (fact.get("league_levels_comparable") and own_level is not None
                           and rival_level is not None and own_level != rival_level)
    phase = fact.get("competition_phase")
    rank = fact.get("opponent_table_position")
    table = opponent.get("league_table") or {}
    if not (material_gap or different_divisions or phase or rank):
        return None
    language = str(context.get("language") or "pt-BR")
    own_name = str(managed.get("team_name") or context.get("managed_team") or "equipe")
    opponent_name = str(opponent.get("team_name") or "adversário")
    own_value, rival_value = _fact_number(own, language, 1), _fact_number(rival, language, 1)
    difference = _fact_number(abs(gap), language, 1) if gap is not None else None
    own_league = str(managed.get("league_name") or "")
    rival_league = str(opponent.get("league_name") or "")
    parts: list[str] = []
    if language == "en-GB":
        if material_gap:
            parts.append(f"Before the match, {opponent_name}'s available squad averaged {rival_value} overall "
                         f"against {own_name}'s {own_value}, a gap of {difference} points")
        if different_divisions:
            parts.append(f"Recorded divisions: {rival_league} (level {rival_level}) and "
                         f"{own_league} (level {own_level})")
        if phase:
            parts.append(f"Recorded competition phase: {phase}")
        if rank:
            parts.append(f"From recorded prior league results, {opponent_name} ranked "
                         f"{rank} of {table['team_count']} after {table['matches_played']} matches")
        text = ". ".join(parts) + ". This is pre-match context, not a measure of performance on the pitch."
        limitations = "Context from the last prior snapshot; overall averages available squad players, not the starting XI."
    elif language == "es-ES":
        if material_gap:
            parts.append(f"Antes del partido, la plantilla disponible de {opponent_name} promediaba {rival_value} "
                         f"de overall frente a {own_value} de {own_name}, una diferencia de {difference} puntos")
        if different_divisions:
            parts.append(f"Divisiones registradas: {rival_league} (nivel {rival_level}) y "
                         f"{own_league} (nivel {own_level})")
        if phase:
            parts.append(f"Fase registrada de la competición: {phase}")
        if rank:
            parts.append(f"Según los resultados previos de liga, {opponent_name} ocupaba el "
                         f"puesto {rank} de {table['team_count']} tras {table['matches_played']} partidos")
        text = ". ".join(parts) + ". Es contexto previo, no una medida del rendimiento en el campo."
        limitations = "Contexto del último snapshot previo; el overall promedia la plantilla disponible, no el once inicial."
    else:
        if material_gap:
            parts.append(f"Antes da partida, o elenco disponível de {opponent_name} tinha overall médio "
                         f"{rival_value} contra {own_value} de {own_name}, diferença de {difference} pontos")
        if different_divisions:
            parts.append(f"Divisões registradas: {rival_league} (nível {rival_level}) e "
                         f"{own_league} (nível {own_level})")
        if phase:
            parts.append(f"Fase registrada da competição: {phase}")
        if rank:
            parts.append(f"Pelos resultados anteriores da liga, {opponent_name} ocupava a posição "
                         f"{rank} de {table['team_count']} após {table['matches_played']} jogos")
        text = ". ".join(parts) + ". É contexto pré-jogo, não medida da atuação em campo."
        limitations = "Contexto do último snapshot anterior; overall é média do elenco disponível, não do XI."
    return {"text": text, "kind": "fact", "limitations": limitations,
            "fact_refs": ["pre_match_competitive_context"], "model_generated": False}


def _conceded_goals_baseline_observation(context: dict[str, Any]) -> dict[str, Any] | None:
    """Preserve a clear defensive decline when goals conceded exceed usable baselines."""
    facts = _report_fact_map(context)
    match = facts.get("match") or {}
    rows = facts.get("match_comparisons") or []
    comparison = next((row for row in rows if row.get("metric_key") == "goals_against"), None)
    if not comparison or match.get("opponent_score") is None:
        return None
    current = _float(comparison.get("current_match"))
    if current is None or current != _float(match.get("opponent_score")):
        return None
    samples = comparison.get("reference_samples") or {}
    refs = []
    for key, sample_key in (("last_five_average", "last_five"), ("season_average", "season")):
        baseline = _float(comparison.get(key))
        if baseline is not None and current > baseline and int(samples.get(sample_key) or 0) >= 3:
            refs.append((key, baseline))
    if not refs:
        return None
    language = str(context.get("language") or "pt-BR")
    conceded = _fact_number(current, language, 0)
    labels = {"pt-BR": ("últimas cinco partidas", "temporada"),
              "en-GB": ("last five matches", "season"),
              "es-ES": ("últimos cinco partidos", "temporada")}.get(language, ("últimas cinco partidas", "temporada"))
    comparisons = [f"{_fact_number(value, language, 2)} ({labels[0 if key == 'last_five_average' else 1]})"
                   for key, value in refs]
    if language == "en-GB":
        text = f"The team conceded {conceded} goals, above its prior average of {' and '.join(comparisons)}. This was a defensive decline against those baselines."
    elif language == "es-ES":
        text = f"El equipo encajó {conceded} goles, por encima de la media previa de {' y '.join(comparisons)}. Fue un retroceso defensivo frente a esas referencias."
    else:
        text = f"A equipe sofreu {conceded} gols, acima da média anterior de {' e '.join(comparisons)}. Foi uma piora defensiva frente a essas referências."
    return {"text": text, "kind": "inference", "limitations": "Comparação somente com partidas anteriores registradas.",
            "fact_refs": ["match", "match_comparisons"], "model_generated": False}


def _deterministic_match_player_report(context: dict[str, Any],
                                       scope: str, source_hash: str) -> dict[str, Any]:
    summary = _deterministic_match_player_summary(context)
    report = {
        "summary": summary,
        "observations": _deterministic_match_player_observations(context),
        "recommendations": [], "strengths": [], "development_areas": [],
        "training_suggestions": [], "information_requests": [], "formation": None,
    }
    report["summary"]["model_generated"] = False
    return {
        "available": True, "fallback": False, "cached": False,
        "model": "Atlas · fatos determinísticos", "provider": "atlas", "mode": "match_player",
        "scope_key": scope, "report": report,
        "fact_catalog": context.get("facts", []), "coach_context_received": False,
        "source_hash": source_hash, "report_version": REPORT_VERSION,
        "coverage": _report_coverage(context),
        "validation": {"method": "deterministic source-bound match facts",
                       "accepted_claims": 1 + len(report["observations"]),
                       "rejected_claims": 0, "rejected_claim_details": [],
                       "accepted_score_bindings": [],
                       "interpretation_quality": "not applicable; no LLM interpretation"},
        "review_required": False,
    }


def _deterministic_report_summary(context: dict[str, Any]) -> dict[str, Any] | None:
    match_summary = _deterministic_match_summary(context)
    if match_summary:
        return match_summary
    facts = _report_fact_map(context)
    language = context.get("language", "pt-BR")
    if context.get("mode") == "team_identity":
        profile = facts.get("team_statistical_profile") or {}
        detailed, total, coverage = profile.get("detailed_matches"), profile.get("completed_matches"), profile.get("coverage_pct")
        if detailed is not None and total is not None:
            text = {"pt-BR": f"Leitura da equipe baseada em {detailed} de {total} partidas completas detalhadas ({coverage}% de cobertura).",
                    "en-GB": f"Team review based on {detailed} of {total} completed fixtures with detailed data ({coverage}% coverage).",
                    "es-ES": f"Análisis del equipo basado en {detailed} de {total} partidos completos con datos detallados ({coverage}% de cobertura)."}.get(language)
            return {"text": text, "fact_refs": ["team_statistical_profile"]}
    if context.get("mode") == "youth_development":
        youth = facts.get("youth_profile") or {}
        professional = facts.get("professional_evidence") or {}
        name = youth.get("display_name") or "Jogador"
        position = youth.get("registered_position") or "N/D"
        observed = professional.get("trusted_observed_positions") or []
        observed_text = observed[0].get("position") if observed else "N/D"
        text = {"pt-BR": f"{name}: posição cadastrada {position}, OVR {youth.get('overall') if youth.get('overall') is not None else 'N/D'} e POT {youth.get('potential') if youth.get('potential') is not None else 'N/D'}. Posição profissional observada: {observed_text}; não há estatísticas ou minutos de partidas da base.",
                "en-GB": f"{name}: registered position {position}, OVR {youth.get('overall') if youth.get('overall') is not None else 'N/D'} and POT {youth.get('potential') if youth.get('potential') is not None else 'N/D'}. Observed professional position: {observed_text}; academy match statistics and minutes are unavailable.",
                "es-ES": f"{name}: posición registrada {position}, OVR {youth.get('overall') if youth.get('overall') is not None else 'N/D'} y POT {youth.get('potential') if youth.get('potential') is not None else 'N/D'}. Posición profesional observada: {observed_text}; no hay estadísticas ni minutos de partidos de la cantera."}.get(language)
        return {"text": text, "fact_refs": ["youth_profile", "professional_evidence", "academy_data_limitations"]}
    if context.get("mode") in PLAYER_REPORT_MODES:
        player = facts.get("player_summary") or {}
        name, position = player.get("display_name") or "Player", player.get("position") or "N/D"
        minutes, appearances, rating = player.get("minutes"), player.get("appearances"), player.get("season_rating")
        sample = (player.get("sample") or {}).get("label") or "N/D"
        text = {"pt-BR": f"{name} ({position}): {minutes if minutes is not None else 'N/D'} min, {appearances if appearances is not None else 'N/D'} atuações, nota média {rating if rating is not None else 'N/D'}. Amostra: {sample}.",
                "en-GB": f"{name} ({position}): {minutes if minutes is not None else 'N/D'} min, {appearances if appearances is not None else 'N/D'} appearances, average rating {rating if rating is not None else 'N/D'}. Sample: {sample}.",
                "es-ES": f"{name} ({position}): {minutes if minutes is not None else 'N/D'} min, {appearances if appearances is not None else 'N/D'} apariciones, nota media {rating if rating is not None else 'N/D'}. Muestra: {sample}."}.get(language)
        return {"text": text, "fact_refs": ["player_summary"]}
    return None


def _claim_has_structural_conflict(context: dict[str, Any], mode: str, text: str) -> bool:
    """Reject only claims that contradict a known source boundary or explicit fixture fact."""
    folded = text.casefold()
    facts = _report_fact_map(context)
    absent = facts.get("matchstats_missing") or facts.get("match_player_stats_missing")
    if absent and any(term in folded for term in ("xg", "expected goals", "gols esperados", "goles esperados", "shots", "finalizações", "tiros", "passes", "tackles", "desarmes", "interceptions", "interceptações")):
        return True
    unsupported_metric_claims = (
        ("possession share", ("possession share", "possession percentage", "posse de bola", "porcentagem de posse", "posesión del balón")),
        ("pressing", ("high press", "pressing intensity", "collective pressing", "team pressing",
                      "pressure situations", "situações de pressão", "situaciones de presión", "pressão alta",
                      "pressão coletiva", "intensidade de pressão", "presión alta", "presión colectiva")),
        ("line height", ("defensive line height", "line height", "high defensive line", "low defensive line",
                         "altura da linha", "linha defensiva alta", "linha defensiva baixa", "altura de la línea",
                         "línea defensiva alta", "línea defensiva baja")),
        ("defensive posture", ("active defensive posture", "passive defensive posture", "postura defensiva ativa",
                               "postura defensiva passiva", "postura defensiva activa", "postura defensiva pasiva")),
        ("injury or availability", ("injury", "injured", "lesão", "lesões", "lesionado", "suspensão", "suspended", "availability", "disponibilidade", "disponible", "condição física", "carga física", "workload", "physical condition", "fitness")),
        ("starting XI", ("starting xi", "starting eleven", "titularidade", "titular", "equipe inicial", "alineación titular")),
    )
    source_boundary_disclaimer = ("não registra", "não temos dados", "não há dados", "não permite confirmar",
                                  "não é possível confirmar", "não comprova", "not recorded", "no data for",
                                  "cannot confirm", "cannot establish", "does not establish", "not available",
                                  "no se registra", "no permite confirmar", "no hay datos")
    is_disclaimer = any(phrase in folded for phrase in source_boundary_disclaimer)
    for category, phrases in unsupported_metric_claims:
        if any(phrase in folded for phrase in phrases):
            if category == "possession share":
                team_profile = facts.get("team_statistical_profile") or {}
                match_teams = (facts.get("match_evidence") or {}).get("teams") or []
                if (team_profile.get("metrics") or {}).get("possession_share_pct") is not None or any(
                        indicator.get("key") == "possession_pct" and indicator.get("state") == "available"
                        for team in match_teams for indicator in team.get("indicators", [])):
                    continue
            if category == "injury or availability" and any(term in folded for term in ("monitorar", "monitor", "workload", "carga física", "evitar lesões", "prevent injury", "improve fitness")):
                return True
            # Pressure-pass metrics support discussion of passes under pressure,
            # but not a team press; a hypothesis may state its limitation without
            # claiming the missing metric was observed.
            if is_disclaimer or any(phrase in folded for phrase in ("pode indicar", "pode ter", "hipótese", "hypothesis", "podría", "could", "may have")):
                continue
            return True
    match = facts.get("match") or {}
    if mode in {"match", "match_player"} and match:
        if score_claim_bindings(context, {"text": text, "fact_refs": ["match", "selected_match_player"]})[1]:
            return True
        if any(term in folded for term in ("queda recente", "declínio", "decline", "recent drop", "falling trend")) and any(term in folded for term in ("dados longitudinais insuficientes", "insufficient longitudinal", "trend cannot be established", "tendência clara", "clear trend")):
            return True
        if match.get("event_timing_available") is False:
            chronology_terms = (
                "first half", "second half", "half-time", "halftime", "after the break", "before the break",
                "in the opening minutes", "early in the match", "late in the match", "at minute", "minute ",
                "primeiro tempo", "segundo tempo", "intervalo", "início da partida", "inicio da partida",
                "no começo da partida", "no início do jogo", "no inicio do jogo", "aos minutos", "minuto ",
                "primera parte", "segunda parte", "descanso", "tras el descanso", "al inicio del partido",
                "en el minuto", "minuto ", "marcou o primeiro gol", "marcou o segundo gol", "marcou o terceiro gol",
                "scored the first goal", "scored the second goal", "scored the third goal",
                "anotó el primer gol", "anotó el segundo gol", "marcó el primer gol", "marcó el segundo gol",
            )
            if any(term in folded for term in chronology_terms):
                return True
        # A player ID is team-scoped. Reject a report that attaches the player's name to the other club.
        players = facts.get("match_players") or []
        common_suffixes = {"city", "united", "town", "county", "rovers", "wanderers", "athletic", "albion"}
        for player in players:
            name = str(player.get("name") or "").casefold().strip()
            if not name or name not in folded:
                continue
            correct_team = str(player.get("team_name") or "").casefold().strip()
            other_names = {str(match.get("home") or "").casefold().strip(), str(match.get("away") or "").casefold().strip()} - {correct_team}
            other_aliases = set(other_names)
            for other_name in other_names:
                parts = other_name.split()
                if parts and parts[-1] not in common_suffixes:
                    other_aliases.add(parts[-1])
            associated_with_other = False
            for alias in (item for item in other_aliases if item):
                if f"do {alias}" in folded or f"da {alias}" in folded or f"de {alias}" in folded or f"of {alias}" in folded or f"for {alias}" in folded or f"{alias}'s" in folded:
                    associated_with_other = True
                    break
                if any(f"{alias} {role}" in folded for role in ("goalkeeper", "keeper", "goleiro", "portero")):
                    associated_with_other = True
                    break
            if associated_with_other:
                return True
        # Preserve the fixture's home/away orientation when the report names a club.
        sides = {str(match.get("home") or "").casefold().strip(): "home",
                 str(match.get("away") or "").casefold().strip(): "away"}
        side_terms = {
            "home": ("home team", "at home", "mandante", "time da casa", "equipe da casa", "local", "locales"),
            "away": ("away team", "visiting team", "away", "visitante", "time visitante", "equipe visitante", "visitante"),
        }
        for club, actual_side in sides.items():
            if not club or club not in folded:
                continue
            incorrect_side = "away" if actual_side == "home" else "home"
            if any(term in folded for term in side_terms[incorrect_side]):
                return True
        if match.get("opponent_specific_history_available") is False:
            managed_side = match.get("managed_team_side")
            current_opponent = str(match.get("away") if managed_side == "home" else match.get("home") or "").casefold().strip()
            historical_claim = any(term in folded for term in ("média", "media", "average", "averaged", "promedio", "temporada", "season", "últimas cinco", "last five", "últimos cinco"))
            opponent_average_pattern = r"(?:teve|registrou|had|recorded|averaged|mantuvo|registró).{0,35}(?:média|media|average|promedio)"
            if current_opponent and current_opponent in folded and historical_claim and re.search(opponent_average_pattern, folded):
                return True
        if any(term in folded for term in ("pelas laterais", "explorar as laterais", "pelos flancos", "corredor direito", "corredor esquerdo", "right flank", "left flank", "wide areas", "down the wing")):
            return True
        if any(term in folded for term in ("em casa e fora", "casa e fora", "both home and away", "at home and away", "tanto de local como visitante")):
            return True
        managed_score, opponent_score = match.get("managed_score"), match.get("opponent_score")
        managed_name = str(context.get("managed_team") or "").casefold()
        opponent_name = str(match.get("away") if match.get("managed_team_side") == "home" else match.get("home") or "").casefold()
        win_terms = (" venceu ", " vitória ", " ganhou ", " won ", " victory ", " beat ", " venció ", " ganó ")
        loss_terms = (" perdeu ", " derrota ", " foi derrotad", " lost ", " defeat ", " beaten ", " perdió ", " derrota ante ")
        padded = f" {folded} "
        if managed_score is not None and opponent_score is not None and managed_name and managed_name in folded:
            if int(managed_score) > int(opponent_score) and any(term in padded for term in loss_terms):
                return True
            if int(managed_score) < int(opponent_score) and any(term in padded for term in win_terms):
                return True
        if managed_score is not None and opponent_score is not None and opponent_name and opponent_name in folded:
            if int(managed_score) > int(opponent_score) and any(term in padded for term in win_terms):
                return True
            if int(managed_score) < int(opponent_score) and any(term in padded for term in loss_terms):
                return True
    return False


def _report_item_metric_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """Check common named-team/player metric claims against the cited source rows."""
    text = str(item.get("text") or "").casefold()
    refs = set(item.get("fact_refs") or [])
    values = {str(fact.get("id")): fact.get("value") for fact in context.get("facts", []) if fact.get("id") in refs}
    teams = [row for row in (values.get("matchstats") or []) if isinstance(row, dict)]
    players = [row for row in (values.get("match_players") or []) if isinstance(row, dict)]
    if "selected_match_player" in refs:
        selected = _report_fact_map(context).get("selected_match_player")
        if isinstance(selected, dict) and selected not in players:
            players.append(selected)

    def mentions(name: Any) -> bool:
        return bool(name and str(name).casefold() in text)

    def mentions_team(name: Any) -> bool:
        if not name:
            return False
        normalized = str(name).casefold().strip()
        aliases = {normalized}
        parts = normalized.split()
        if parts:
            aliases.add(parts[0])
            common_suffixes = {"city", "united", "town", "county", "rovers", "wanderers", "athletic", "albion"}
            if parts[-1] not in common_suffixes:
                aliases.add(parts[-1])
        return any(re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text) for alias in aliases if len(alias) >= 4)

    def number_matches(claim: str, expected: Any) -> bool:
        if expected is None:
            return False
        try:
            expected_value = float(expected)
            numbers = [float(token.replace(",", ".")) for token in re.findall(r"(?<![\w])\d+(?:[.,]\d+)?", claim)]
        except (TypeError, ValueError):
            return False
        return any(abs(actual - expected_value) <= 0.051 for actual in numbers)

    def xg_matches(stats: dict[str, Any]) -> bool:
        if re.search(r"\b(?:npk.?xg|non.penalty xg|xg sem p[êe]naltis)\b", text):
            return number_matches(text, stats.get("npk_expected_goals"))
        if "xg total" in text or "total xg" in text:
            return number_matches(text, stats.get("expected_goals_derived"))
        return any(number_matches(text, stats.get(key)) for key in ("npk_expected_goals", "expected_goals_derived"))

    pass_accuracy_terms = ("precisão de passes", "precisão dos passes", "precisão de passe sob pressão", "precisão dos passes sob pressão", "pass accuracy", "pass completion", "acerto nos passes", "precisión de pase")
    pressure_accuracy_terms = ("precisão de passe sob pressão", "precisão dos passes sob pressão", "pass accuracy under pressure", "pressure pass accuracy")
    shots_target_terms = ("chutes no alvo", "chutes a gol", "finalizações no alvo", "finalizações certas", "shots on target", "shots on goal", "tiros a puerta")
    pressure_completion_terms = ("passes concluídos sob pressão", "passes completados bajo presión", "passes completed under pressure")
    pressure_attempt_terms = ("passes sob pressão", "passes under pressure", "passes bajo presión")
    shots_faced_terms = ("tentativas no alvo sofridas", "chutes no alvo sofridos", "shots on target faced", "shots on target against", "saving shots on target", "tiros a puerta recibidos")
    pass_count_terms = ("passes", "passes completados", "passos concluídos", "passes completed", "completed passes", "passes certos", "passes tentados", "passes attempted")
    has_pass_accuracy = any(term in text for term in pass_accuracy_terms)
    has_pressure_accuracy = any(term in text for term in pressure_accuracy_terms)
    has_shots_target = any(term in text for term in shots_target_terms)
    has_pressure_completion = any(term in text for term in pressure_completion_terms)
    has_pressure_attempts = any(term in text for term in pressure_attempt_terms)
    has_shots_faced = any(term in text for term in shots_faced_terms) or ("sofreu" in text and any(term in text for term in ("tentativas no alvo", "chutes no alvo", "shots on target")))
    has_completed_passes = any(term in text for term in ("completou", "completó", "completed ", "passes completados", "passes concluídos", "passes completed", "completed passes", "passes certos", "passos concluídos"))
    has_pass_count = any(term in text for term in pass_count_terms) and not has_pass_accuracy and not has_pressure_completion and not has_pressure_attempts
    has_xg = any(term in text for term in ("xg", "expected goals", "gols esperados", "goles esperados"))
    keeper_context = (goalkeeper_opponent_xg_evidence(context, text)
                      if {"matchstats", "selected_match_player"} <= refs else None)
    goal_text = text
    if keeper_context:
        conceded = r"(?:gols? sofridos?|goals? conceded|goles? encajados?)"
        patterns = (rf"\b{conceded}\s*[:=]\s*(\d+)\b", rf"(?<!\w)(\d+)\s+{conceded}\b")
        expected = _float(keeper_context["goalkeeper_recorded_outcomes"].get("goals_conceded"))
        for pattern in patterns:
            for value in re.findall(pattern, text):
                if expected is None or int(value) != expected:
                    return True
            goal_text = re.sub(pattern, "", goal_text)
    # Explicit score claims are checked against the subject's own fixture value.
    has_goals = bool(re.search(r"\b(?:goals?|gols?|goles?)\b", goal_text)) and not score_claim_bindings(context, item)[0]
    has_assists = any(term in text for term in ("assist", "assistência", "asistencia"))
    has_dribbles = any(term in text for term in ("dribble", "drible"))
    has_duels = any(term in text for term in ("duel", "duelo"))
    has_defensive_actions = any(term in text for term in ("tackle", "desarme", "interception", "intercepta"))
    if not (has_xg or has_goals or has_assists or has_dribbles or has_duels or has_defensive_actions
            or has_pass_accuracy or has_shots_target or has_pressure_completion or has_pressure_attempts or has_shots_faced or has_pass_count):
        return False
    surnames = [str(row.get("name") or "").casefold().split()[-1] for row in players if row.get("name")]
    matched_rows = [row for row in players if mentions(row.get("name")) or
                    (len(str(row.get("name") or "").split()) > 1 and
                     str(row.get("name") or "").casefold().split()[-1] in text and
                     surnames.count(str(row.get("name") or "").casefold().split()[-1]) == 1)]
    if matched_rows:
        for row in matched_rows:
            stats = row.get("stats") or {}
            if has_pass_accuracy and not number_matches(text, stats.get("pressure_pass_accuracy_pct" if has_pressure_accuracy else "pass_accuracy_pct_derived")):
                return True
            if has_shots_target and not number_matches(text, stats.get("shots_on_target")):
                return True
            if has_shots_faced and not number_matches(text, stats.get("saving_shots_on_target")):
                return True
            if has_pass_count and not number_matches(text, stats.get("passes_completed" if has_completed_passes else "passes")):
                return True
            if has_pressure_completion and not number_matches(text, stats.get("passes_completed_under_pressure")):
                return True
            if has_pressure_attempts and not has_pressure_completion and not number_matches(text, stats.get("passes_under_pressure")):
                return True
            if has_xg:
                if not (keeper_context and number_matches(text, keeper_context.get("opponent_xg"))) and not xg_matches(stats):
                    return True
            if has_goals and not number_matches(text, stats.get("goals_derived", stats.get("npk_goals"))):
                return True
            if has_assists and not number_matches(text, stats.get("assists")):
                return True
            if has_dribbles and not number_matches(text, stats.get("dribbles_completed" if any(term in text for term in ("completed", "completou", "completados")) else "dribbles")):
                return True
            if has_duels and not any(number_matches(text, stats.get(key)) for key in ("aerial_duels_won", "defense_duels_won", "offense_duels_won")):
                return True
            if has_defensive_actions and not any(number_matches(text, stats.get(key)) for key in ("tackles", "interceptions", "stand_tackles", "stand_tackles_won", "slide_tackles", "slide_tackles_won")):
                return True
        return False
    matched_teams = [row for row in teams if mentions_team(row.get("team_name"))]
    for row in matched_teams:
        stats = row.get("stats") or {}
        if has_pass_accuracy and not number_matches(text, stats.get("pressure_pass_accuracy_pct" if has_pressure_accuracy else "pass_accuracy_pct_derived")):
            return True
        if has_shots_target and not number_matches(text, stats.get("shots_on_target")):
            return True
        if has_shots_faced and not number_matches(text, stats.get("saving_shots_on_target")):
            return True
        if has_pass_count and not number_matches(text, stats.get("passes_completed" if has_completed_passes else "passes")):
            return True
        if has_pressure_completion and not number_matches(text, stats.get("passes_completed_under_pressure")):
            return True
        if has_pressure_attempts and not has_pressure_completion and not number_matches(text, stats.get("passes_under_pressure")):
            return True
        if has_xg and not xg_matches(stats):
            return True
        if has_goals and not number_matches(text, stats.get("goals_derived", stats.get("npk_goals"))):
            return True
        if has_assists and not number_matches(text, stats.get("assists")):
            return True
        if has_dribbles and not number_matches(text, stats.get("dribbles_completed" if any(term in text for term in ("completed", "completou", "completados")) else "dribbles")):
            return True
        if has_duels and not any(number_matches(text, stats.get(key)) for key in ("aerial_duels_won", "defense_duels_won", "offense_duels_won")):
            return True
        if has_defensive_actions and not any(number_matches(text, stats.get(key)) for key in ("tackles", "interceptions", "stand_tackles", "stand_tackles_won", "slide_tackles", "slide_tackles_won")):
            return True
        if has_pressure_accuracy and any(term in text for term in ("melhorar", "improve", "mejorar", "increase", "aumentar")):
            try:
                if float(stats.get("pressure_pass_accuracy_pct")) >= 95:
                    return True
            except (TypeError, ValueError):
                pass
    if has_xg:
        opponent_xg = goalkeeper_opponent_xg_evidence(context, text)
        if opponent_xg:
            expected_xg = _float(opponent_xg.get("opponent_xg"))
            if "matchstats" not in refs or expected_xg is None or not number_matches(text, expected_xg):
                return True
    return False


def _report_item_numeric_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """Require numeric claims to be present in the cited fact values, allowing ordinary rounding."""
    cited = set(item.get("fact_refs") or [])
    allowed: list[float] = []
    excluded_keys = {"fixture_id", "player_ea_id", "team_ea_id", "team_index", "export_id", "snapshot_id", "external_export_id"}

    def collect(value: Any, key: str = "") -> None:
        if key in excluded_keys or isinstance(value, bool):
            return
        if isinstance(value, (int, float)):
            allowed.append(float(value))
        elif isinstance(value, dict):
            for child_key, child in value.items():
                collect(child, str(child_key))
        elif isinstance(value, (list, tuple)):
            for child in value:
                collect(child)

    for fact in context.get("facts", []):
        if fact.get("id") in cited:
            collect(fact.get("value"))
            if fact.get("id") == "match_comparisons":
                for comparison in fact.get("value") or []:
                    if not isinstance(comparison, dict):
                        continue
                    for key in ("difference_vs_last_five", "difference_vs_season"):
                        difference = _float(comparison.get(key))
                        if difference is not None:
                            allowed.append(abs(difference))
    if (context.get("mode") == "match_player" and "selected_match_player" in cited
            and re.search(r"\bpasses?\s+(?:perdidos?|errados?|incompletos?|misplaced|incomplete)\b",
                          str(item.get("text") or "").casefold())):
        selected_stats = ((_report_fact_map(context).get("selected_match_player") or {}).get("stats") or {})
        attempts = _float(selected_stats.get("passes"))
        completed = _float(selected_stats.get("passes_completed"))
        if attempts is not None and completed is not None:
            allowed.append(attempts - completed)
    for raw in re.findall(r"(?<![\w])\d+(?:[.,]\d+)?", str(item.get("text") or "")):
        token = raw.replace(",", ".")
        try:
            number = float(token)
        except ValueError:
            return True
        precision = len(token.partition(".")[2]) if "." in token else 0
        tolerance = 0.5 * (10 ** -precision) + 1e-7
        if not any(abs(number - candidate) <= tolerance for candidate in allowed):
            return True
    return False


def _unverified_competitive_claim(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """Do not let a league level or match score masquerade as table rank or cup round."""
    fact = _report_fact_map(context).get("pre_match_competitive_context")
    if not isinstance(fact, dict):
        return False
    text = str(item.get("text") or "").casefold()
    table_rank = (r"\b\d+\s*[ºª°]?\s*(?:lugar|colocado|posição|place|position|puesto)\b|"
                  r"\b(?:posição|lugar|rank|place|position|puesto)\s+(?:na tabela\s+|in the table\s+)?\d+\b|"
                  r"\b(?:líder|leader)\s+(?:da tabela|do campeonato|of the league)\b")
    phase = (r"\b(?:oitavas|quartas|semifinal|semi-final|quarter-final|quarterfinal|"
             r"round of 16|octavos|cuartos|semifinales)\b|"
             r"\b(?:na|a|the|la)\s+final\s+(?:da|do|de|of the)\b")
    managed, opponent = fact.get("managed_team") or {}, fact.get("opponent") or {}
    club_names = [str(club.get("team_name") or "").casefold() for club in (managed, opponent)]
    rank_context = (any(term in text for term in ("tabela", "liga", "campeonato", "league", "standings",
                                               "classificação", "classification"))
                    or any(name and name in text for name in club_names))
    if rank_context and fact.get("opponent_table_position") is None and re.search(table_rank, text):
        return True
    if fact.get("competition_phase") is None and re.search(phase, text):
        return True
    if re.search(r"\b(?:overall médio|média de overall|average overall|squad overall)\b", text):
        if "pre_match_competitive_context" not in (item.get("fact_refs") or []):
            return True
    if re.search(r"\b(?:overall|ovr)\b", text):
        for club in (fact.get("managed_team") or {}, fact.get("opponent") or {}):
            name = str(club.get("team_name") or "").casefold()
            expected_overall = _float(club.get("squad_average_overall"))
            if not name:
                continue
            escaped = re.escape(name)
            patterns = (
                rf"\b{escaped}\b.{{0,45}}?\b(?:overall|ovr)\b[^\d]{{0,15}}(\d+(?:[.,]\d+)?)",
                rf"\b(?:overall|ovr)\b[^\d]{{0,15}}(\d+(?:[.,]\d+)?)\s+(?:de|do|da|of|for)\s+{escaped}\b",
            )
            for pattern in patterns:
                for value in re.findall(pattern, text):
                    if expected_overall is None or abs(float(value.replace(",", ".")) - expected_overall) > 0.051:
                        return True
    rank_values = re.finditer(
        r"\b(?:posição|lugar|rank|place|position|puesto)\s+(\d+)\b|"
        r"\b(\d+)\s*[ºª°]\s*(?:lugar|colocado|posição|place|position|puesto)\b", text)
    for claim in rank_values:
        if not rank_context:
            continue
        before = text[max(0, claim.start() - 100):claim.start()]
        own_name = str(managed.get("team_name") or "").casefold()
        rival_name = str(opponent.get("team_name") or "").casefold()
        own_index = before.rfind(own_name) if own_name else -1
        rival_index = before.rfind(rival_name) if rival_name else -1
        expected = ((managed.get("league_table") or {}).get("position") if own_index > rival_index
                    else fact.get("opponent_table_position"))
        if expected is None or int(claim.group(1) or claim.group(2)) != int(expected):
            return True
    return False


def _validate_report_item(context: dict[str, Any], mode: str, item: dict[str, Any], valid_ids: set[str],
                          section: str | None = None, rejection_reasons: list[str] | None = None) -> bool:
    def reject(reason: str) -> bool:
        if rejection_reasons is not None:
            rejection_reasons.append(reason)
        return False

    if not isinstance(item.get("text"), str) or not item["text"].strip():
        return reject("empty_text")
    refs = item.get("fact_refs")
    if not isinstance(refs, list) or not refs or not all(isinstance(ref, str) and ref in valid_ids for ref in refs):
        return reject("missing_or_invalid_fact_refs")
    if mode in {"match", "match_player", "next_match"} and _unverified_competitive_claim(context, item):
        return reject("unverified_competitive_context")
    if mode in {"match", "match_player"}:
        _, score_issues = score_claim_bindings(context, item)
        if score_issues:
            if rejection_reasons is not None:
                rejection_reasons.extend(score_issues)
            return False
    if mode == "match_player":
        facts = _report_fact_map(context)
        selected = facts.get("selected_match_player") or {}
        selected_name = str(selected.get("name") or "").strip().casefold()
        text = item["text"].casefold()
        historical_language = ("previous", "prior", "earlier", "last match", "last game", "previous match",
                               "última partida", "último jogo", "partida anterior", "jogo anterior", "actuación anterior",
                               "atuação anterior", "histórico", "historical", "temporada", "season")
        participants = facts.get("match_players") or []
        names_another_player = any(
            str(player.get("name") or "").strip().casefold() in text
            and str(player.get("name") or "").strip().casefold() != selected_name
            for player in participants if player.get("name")
        )
        if (selected_name and "selected_match_player" in valid_ids
                and not any(term in text for term in historical_language)
                and not names_another_player
                and set(refs) & {"matchstats", "match_players"}
                and "selected_match_player" not in refs):
            item["fact_refs"] = list(dict.fromkeys([*refs, "selected_match_player"]))
            refs = item["fact_refs"]
    kind = item.get("kind")
    if kind not in {"fact", "inference", "hypothesis"}:
        return reject("invalid_claim_kind")
    if mode == "match_player":
        if kind not in {"fact", "inference"}:
            return reject("match_player_fact_only")
        if section not in {None, "summary", "observations"}:
            return reject("match_player_fact_only")
        if _MATCH_PLAYER_ADVICE_LANGUAGE.search(item["text"]):
            return reject("match_player_advice_not_allowed")
        if not re.search(r"(?<!\w)\d+(?:[.,]\d+)?\s*%?", item["text"]):
            return reject("match_player_claim_needs_metrics")
        absolute_verdict = re.compile(
            r"\b(?:perfeito|perfeita|perfeitos|perfeitas|incrível|incríveis|impecável|impecáveis|"
            r"incredible|perfect|flawless|perfecto|perfecta|increíble|impecable)\b", re.IGNORECASE)
        if absolute_verdict.search(item["text"]):
            return reject("match_player_uncalibrated_absolute_verdict")
    if kind == "hypothesis" and (not isinstance(item.get("limitations"), str) or len(item["limitations"].strip()) < 12):
        return reject("hypothesis_missing_limitations")
    folded = item["text"].casefold()
    causal_or_tactical_language = ("consequência natural", "natural consequence", "natural result of", "devido ao ritmo", "due to the tempo", "higher tempo", "ritmo mais alto", "pressão ofensiva", "intense attacking pressure", "presión ofensiva", "intensidade na circulação", "maintain intensity in circulation", "intensidad de circulación", "vulnerável a ataques diretos", "vulnerable to direct attacks", "vulnerable to direct attack")
    if mode in {"match", "match_player"} and kind in {"fact", "inference"} and any(term in folded for term in causal_or_tactical_language):
        return reject("unsupported_causal_inference")
    if mode in {"match", "match_player"} and re.search(r"\b(?:ter[cç]o final|final third|[úu]ltimo tercio)\b", folded):
        # Shot and pass counts have no pitch coordinates. A reference to the
        # team's totals does not establish where these actions happened.
        return reject("unsupported_pitch_zone")
    if is_generic_claim(item["text"], section):
        return reject("generic_claim")
    if mode in PLAYER_REPORT_MODES | {"match_player"} and role_relevance_conflict(context, item["text"]):
        return reject("irrelevant_player_role_metric")
    if section == "recommendations" and _report_recommendation_target_conflict(context, mode, item["text"]):
        return reject("recommendation_targets_opponent")
    if section == "recommendations" and _report_unavailable_metric_recommendation_conflict(context, item):
        return reject("recommendation_uses_unavailable_metric")
    if mode in {"match", "match_player"} and _report_wrong_team_metric_conflict(context, item):
        return reject("wrong_team_metric_source")
    if mode in {"match", "match_player"} and _report_managed_team_role_conflict(context, item["text"]):
        return reject("wrong_managed_team_role")
    if mode == "match_player" and _report_selected_player_metric_conflict(context, item):
        return reject("selected_player_metric_conflict")
    if mode in PLAYER_REPORT_MODES and _report_accumulated_player_metric_conflict(context, item):
        return reject("player_summary_metric_conflict")
    if mode in {"match", "match_player"} and _report_missing_metric_source_conflict(context, item):
        return reject("metric_source_missing")
    if mode == "match" and _report_match_metric_ownership_conflict(context, item):
        return reject("match_metric_ownership_conflict")
    if mode == "team_identity" and _report_unfounded_team_style_conflict(context, item):
        return reject("unfounded_team_style")
    if mode in {"match", "match_player"} and _report_uncompared_dominance_conflict(context, item):
        return reject("uncompared_dominance")
    if section == "recommendations" and _report_recommendation_confuses_xg_and_finishing(context, item):
        return reject("xg_finishing_confusion")
    if _claim_has_structural_conflict(context, mode, item["text"]):
        return reject("structural_fact_conflict")
    if _report_item_numeric_conflict(context, item):
        return reject("numeric_fact_conflict")
    if _report_item_metric_conflict(context, item):
        return reject("entity_metric_conflict")
    if _report_item_comparison_direction_conflict(context, mode, item):
        return reject("comparison_direction_conflict")
    return True


def _report_recommendation_target_conflict(context: dict[str, Any], mode: str, text: str) -> bool:
    if mode not in {"match", "match_player", "next_match"}:
        return False
    facts = _report_fact_map(context)
    match = facts.get("match") or {}
    managed_id = int(match.get("managed_team_ea_id") or -1)
    folded = text.casefold()
    for player in facts.get("match_players") or []:
        if int(player.get("team_ea_id") or -1) != managed_id:
            name = str(player.get("name") or "").casefold().strip()
            if name and name in folded:
                return True
    home = str(match.get("home") or "").strip()
    away = str(match.get("away") or "").strip()
    opponent = home if match.get("managed_team_side") == "away" else away
    if opponent and re.search(r"(?<!\w)" + re.escape(opponent.casefold()) + r"(?!\w)", folded):
        escaped = re.escape(opponent.casefold())
        recommendation_target = (
            r"(?:the\s+)?" + escaped + r"\s+(?:should|must|needs? to|has to|ought to|can improve|should investigate)\b",
            r"(?:o|a|ao|a\s+equipe\s+do)?\s*" + escaped + r"\s+(?:deve|precisa|tem de|pode melhorar|deveria)\b",
            r"(?:el|la|al)?\s*" + escaped + r"\s+(?:debe|necesita|tiene que|podr[ií]a mejorar)\b",
            r"(?:investigate|improve|train|review|adjust|treinar|ajustar|revisar|melhorar|investigar|mejorar)\s+(?:the\s+)?" + escaped + r"\b",
            r"(?:review|improve|adjust|train|investigate|revisar|melhorar|ajustar|treinar|investigar)\b.{0,55}\b(?:the\s+|a\s+|o\s+|do\s+|da\s+|of\s+|de\s+|del\s+|de la\s+)?" + escaped + r"\b",
        )
        if any(re.search(pattern, folded) for pattern in recommendation_target):
            return True
    return False


def _report_wrong_team_metric_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """A named club's metrics must come from that club's row, not managed-team comparisons."""
    text = str(item.get("text") or "").casefold()
    metric_terms = ("xg", "expected goals", "gols esperados", "goles esperados", "finaliza", "shots", "chutes",
                    "tiros", "passes", "pass accuracy", "precisão", "tackles", "desarmes", "duels", "duelos",
                    "duelos", "interceptions", "interceptações", "intercepciones", "gols", "goals", "goles")
    performance_terms = metric_terms[:-3]
    if not any(term in text for term in metric_terms):
        return False
    refs = set(item.get("fact_refs") or [])
    facts = _report_fact_map(context)
    match = facts.get("match") or {}
    team_rows = facts.get("matchstats") if "matchstats" in refs else None
    team_rows = team_rows if isinstance(team_rows, list) else []
    for name in (str(match.get("home") or "").strip(), str(match.get("away") or "").strip()):
        aliases = {name.casefold(), name.casefold().split()[0] if name else ""}
        aliases.discard("")
        if not aliases:
            continue
        team_names = "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
        mentions = list(re.finditer(r"(?<!\w)(?:" + team_names + r")(?!\w)", text))
        # A club mentioned as the opponent in a result is not the subject of
        # the performance statement that follows.
        if not any(not re.search(
            r"\b(?:contra|against|frente a|venceu|enfrentou|derrotou|beat|defeated|venci[oó]|derrot[oó])"
            r"\s+(?:(?:o|a|al|el|la|the)\s+)?$",
            text[max(0, mention.start() - 28):mention.start()],
        ) for mention in mentions):
            continue
        row = next((item for item in team_rows if str(item.get("team_name") or "").casefold().strip() == name.casefold()), None)
        if row is None:
            # match_comparisons are for the managed club only.
            if "match_comparisons" in refs:
                comparison = next((fact.get("value") for fact in context.get("facts", [])
                                   if fact.get("id") == "match_comparisons"), [])
                entity = next((str(item.get("entity") or "").casefold() for item in comparison or []
                               if isinstance(item, dict)), "")
                if entity and entity != name.casefold():
                    return True
            # The fixture fact supports score and identity, not the named club's performance metrics.
            if ("match" in refs and not ({"matchstats", "match_players"} & refs)
                    and any(term in text for term in performance_terms)):
                return True
        else:
            stats = row.get("stats") or {}
            metric_keys = []
            if any(term in text for term in ("xg", "expected goals", "gols esperados", "goles esperados")):
                metric_keys.extend(("expected_goals_derived", "npk_expected_goals"))
            if any(term in text for term in ("shot", "finaliza", "chute", "tiro")):
                metric_keys.append("shots")
            if any(term in text for term in ("pass", "passe", "precisão", "precision")):
                metric_keys.extend(("passes", "pass_accuracy_pct_derived"))
            if any(term in text for term in ("duel", "duelo", "duelos")):
                metric_keys.extend(("offense_duels_won", "defense_duels_won", "aerial_duels_won"))
            if metric_keys and not any(stats.get(key) is not None for key in metric_keys):
                return True
            if "xg" in text or "expected goals" in text or "gols esperados" in text or "goles esperados" in text:
                xg_pairs = re.findall(
                    r"(?:xg|expected goals|gols esperados|goles esperados)\s*(?:de|of|=|:)?\s*(\d+(?:[.,]\d+)?)|(?<![\w])(\d+(?:[.,]\d+)?)\s*xg\b",
                    text)
                xg_values = [float(next(token for token in pair if token).replace(",", "."))
                             for pair in xg_pairs if any(pair)]
                available_xg = [value for value in (_float(stats.get("expected_goals_derived")), _float(stats.get("npk_expected_goals"))) if value is not None]
                if xg_values and available_xg and any(not any(abs(value - source) <= 0.051 for source in available_xg) for value in xg_values):
                    return True
    return False


def _report_managed_team_role_conflict(context: dict[str, Any], text: str) -> bool:
    facts = _report_fact_map(context)
    match = facts.get("match") or {}
    team = str(context.get("managed_team") or "").casefold().strip()
    if not team or not re.search(r"(?<!\w)" + re.escape(team) + r"(?!\w)", str(text).casefold()):
        return False
    folded = str(text).casefold()
    role_patterns = (r"(?:opponent|opposition|adversary|rival|adversário|oponente|adversario|rival)\s+(?:club\s+)?" + re.escape(team),
                     r"(?:o|a|the|el|la)\s+(?:adversário|oponente|adversary|opponent)\s+" + re.escape(team))
    return any(re.search(pattern, folded) for pattern in role_patterns)


def _report_selected_player_metric_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """Bind unlabelled player-performance statements to the selected participant's own row."""
    text = str(item.get("text") or "").casefold()
    score_bindings, _ = score_claim_bindings(context, item)
    if (score_bindings
            and all(binding["subject_side"] != "selected_player" for binding in score_bindings)
            and not any(term in text for term in ("assist", "xg", "pass", "passe", "shot", "chute",
                                                  "finaliza", "save", "defesa", "duel", "duelo",
                                                  "tackle", "desarme", "intercept", "dribble",
                                                  "drible", "cross", "cruzamento", "minute", "minuto"))):
        return False
    facts = _report_fact_map(context)
    selected = facts.get("selected_match_player") or {}
    player_name = str(selected.get("name") or "").casefold().strip()
    players = facts.get("match_players") or []
    explicitly_other = any(str(row.get("name") or "").casefold().strip() in text
                           and str(row.get("name") or "").casefold().strip() != player_name
                           for row in players if row.get("name"))
    if explicitly_other:
        return True
    if not player_name:
        return False
    metric_terms = ("goal", "gol", "gols", "goles", "assist", "xg", "expected goals", "passes", "pass", "passe",
                    "shot", "chute", "finaliza", "save", "defesa", "duel", "duelo", "tackle", "desarme",
                    "interception", "intercepta", "dribble", "drible", "cross", "cruzamento", "minute", "minuto")
    if not any(term in text for term in metric_terms):
        return False
    refs = set(item.get("fact_refs") or [])
    if not (refs & {"selected_match_player", "pre_match_player_context", "match_players"}):
        return True
    stats = selected.get("stats") or {}
    opponent = goalkeeper_opponent_xg_evidence(context, text) if "matchstats" in refs else None
    shot_noun = r"(?:chutes?|finaliza(?:ção|ções|cao|coes)|shots?|remates?|tiros?)"
    target_qualifier = r"(?:no alvo|a gol|on target|on goal|a puerta)"
    opponent_qualifier = r"(?:d[oa]s?|of the|del)\s+(?:advers[aá]rio|oponente|opponent|rival)"
    shot_patterns = (
        rf"(?<!\w)(?P<count>\d+)\s+{shot_noun}\b",
        rf"\b{shot_noun}(?:\s+(?P<target>{target_qualifier}))?\s*(?::|=|foram|were|de|of)?\s*(?P<count>\d+)\b",
    )
    for pattern in shot_patterns:
        for claim in re.finditer(pattern, text):
            before = text[max(0, claim.start() - 30):claim.start()]
            after = text[claim.end():claim.end() + 30]
            team_subject = (re.search(r"\b(?:time|equipe|team|equipo)\s+(?:fez|teve|registrou|realizou|"
                                      r"produziu|totalizou|had|recorded|attempted|took)?\s*$", before)
                            or re.match(r"\s+(?:do|da|pelo|pela|of the|for the)\s+(?:time|equipe|team|equipo)\b", after))
            if team_subject or re.match(r"\s+(?:sofridos?|recebidos?|faced|against)\b", after):
                continue
            on_target = bool(claim.groupdict().get("target") or re.match(
                rf"\s+(?:{opponent_qualifier}\s+)?{target_qualifier}\b", after))
            equal_opponent_attempt = bool(opponent and on_target and (
                re.search(r"\b(?:frente a|diante de|against|ante)\s*$", before)
                or re.match(rf"\s*(?:{target_qualifier}\s+)?{opponent_qualifier}\b", after)
            ))
            expected = (_float(opponent.get("opponent_shots_on_target")) if equal_opponent_attempt and opponent
                        else _float(stats.get("shots_on_target" if on_target else "shots")))
            if expected is None or int(claim.group("count")) != expected:
                return True
    for claim in re.finditer(r"(?<!\w)(\d+)\s+passes?\s+(?:perdidos?|errados?|incompletos?|"
                             r"misplaced|incomplete)\b", text):
        attempts, completed = _float(stats.get("passes")), _float(stats.get("passes_completed"))
        if attempts is None or completed is None or int(claim.group(1)) != attempts - completed:
            return True
    # A ratio is one claim about one metric. The denominator cannot be borrowed
    # from another stat merely because the same number occurs in the fact row.
    for match in re.finditer(r"(?<!\w)(\d+)\s+(?:de|dos|das|of|out of)\s+"
                             r"(?:(?:seus|suas|his|her)\s+)?(\d+)\s+(?:dribles|dribbles)\b", text):
        completed, attempted = int(match.group(1)), int(match.group(2))
        if (_float(stats.get("dribbles_completed")) != completed
                or _float(stats.get("dribbles")) != attempted):
            return True
    allowed: list[float] = []
    def add(*keys: str) -> None:
        for key in keys:
            value = _float(stats.get(key))
            if value is not None:
                allowed.append(value)
    if re.search(r"\b(?:goals?|gols?|goles?)\b", text):
        add("npk_goals", "goals_derived", "pk_goals", "own_goals", "assists", "goals_conceded")
    if "assist" in text or "assistência" in text or "asistencia" in text:
        add("assists", "secondary_assist")
    if any(term in text for term in ("xg", "expected goals", "gols esperados", "goles esperados")):
        add("npk_expected_goals", "expected_goals_derived")
        opponent_xg = goalkeeper_opponent_xg_evidence(context, text)
        if opponent_xg and "matchstats" in refs:
            value = _float(opponent_xg.get("opponent_xg"))
            if value is not None:
                allowed.append(value)
    if any(term in text for term in ("pass", "passe")):
        add("passes", "passes_completed", "passes_under_pressure", "passes_completed_under_pressure",
            "pass_accuracy_pct_derived", "pressure_pass_accuracy_pct")
        if re.search(r"\bpasses?\s+(?:perdidos?|errados?|incompletos?|misplaced|incomplete)\b", text):
            attempts, completed = _float(stats.get("passes")), _float(stats.get("passes_completed"))
            if attempts is not None and completed is not None:
                allowed.append(attempts - completed)
    if any(term in text for term in ("shot", "chute", "finaliza", "tiro")):
        add("shots", "shots_on_target", "shots_against", "saving_shots_on_target", "npk_finishing_delta")
        if opponent and (shots_on_target := _float(opponent.get("opponent_shots_on_target"))) is not None:
            allowed.append(shots_on_target)
    if any(term in text for term in ("save", "defesa", "defendeu")):
        add("saves", "saving_shots_on_target")
    if any(term in text for term in ("duel", "duelo")):
        add("aerial_duels_won", "aerial_duels_attempted", "defense_duels_won", "defense_duels_attempted",
            "offense_duels_won", "offense_duels_attempted")
    if any(term in text for term in ("tackle", "desarme")):
        add("tackles", "stand_tackles", "stand_tackles_won", "slide_tackles", "slide_tackles_won")
    if any(term in text for term in ("interception", "intercepta")):
        add("interceptions")
    if any(term in text for term in ("dribble", "drible")):
        add("dribbles", "dribbles_completed")
    if any(term in text for term in ("cross", "cruzamento")):
        add("crosses_attempted", "crosses_delivered")
    if any(term in text for term in ("minute", "minuto")):
        add("minutes_played")
    if any(term in text for term in ("rating", "nota", "avaliação", "nota")):
        add("game_rating")
    for fact in context.get("facts", []):
        if fact.get("id") != "pre_match_player_context" or fact.get("id") not in refs:
            continue
        previous = next((row for row in fact.get("value") or [] if int(row.get("player_ea_id") or -1) == int(selected.get("player_ea_id") or -2)), None)
        if previous:
            prev_stats = previous.get("stats") or {}
            for key in ("npk_goals", "goals_derived", "pk_goals", "assists", "npk_expected_goals",
                        "passes", "passes_completed", "pass_accuracy_pct_derived", "pressure_pass_accuracy_pct",
                        "shots", "shots_on_target", "saves", "saving_shots_on_target", "tackles",
                        "interceptions", "dribbles", "dribbles_completed", "aerial_duels_won",
                        "aerial_duels_attempted", "minutes_played"):
                value = _float(prev_stats.get(key))
                if value is not None:
                    allowed.append(value)
    if "match_player_team_comparison" in refs:
        comparison = facts.get("match_player_team_comparison") or {}
        for metric in (comparison.get("metrics") or {}).values():
            if not isinstance(metric, dict):
                continue
            for key in ("player_value", "team_value", "difference_vs_team", "team_share_pct",
                        "teammate_average_excluding_player", "difference_vs_teammate_average",
                        "rank_among_exported_players", "players_with_data", "player_per90",
                        "teammate_average_per90"):
                value = _float(metric.get(key))
                if value is not None:
                    allowed.append(value)
    # A sentence may combine several valid player metrics. The source-bound
    # numeric validator below checks each cited number; keep this guard from
    # rejecting a correct dribble or cross rate because the sentence also
    # mentions passing, goals, or the match rating.
    allowed.extend(value for raw in stats.values() if (value := _float(raw)) is not None)
    # Only compare explicit numeric claims; qualitative interpretation is handled by other checks.
    claims = [_float(token.replace(",", ".")) for token in re.findall(r"(?<![\w])\d+(?:[.,]\d+)?", text)]
    claims = [value for value in claims if value is not None]
    return bool(claims and allowed and any(not any(abs(value - expected) <= 0.051 for expected in allowed) for value in claims))


def _report_accumulated_player_metric_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    facts = _report_fact_map(context)
    summary = facts.get("player_summary") or {}
    metrics = summary.get("metrics") or {}
    refs = set(item.get("fact_refs") or [])
    terms = ("goal", "gol", "gols", "goles", "assist", "xg", "expected goals", "passes", "pass",
             "passe", "shot", "chute", "finaliza", "rating", "nota", "dribble", "drible",
             "tackle", "desarme", "interception", "intercepta", "key pass", "passes-chave",
             "possession won", "posse ganha", "duel", "duelo")
    if not any(term in text for term in terms):
        return False
    if "player_summary" not in refs and "player_matchstats" not in refs:
        return True
    values = dict(metrics)
    values.update(summary)
    relevant_keys = {
        "goals": ("npk_goals", "goals_derived", "pk_goals", "own_goals"),
        "assists": ("assists", "secondary_assist"),
        "xg": ("npk_expected_goals", "expected_goals_derived", "xg"),
        "passes": ("passes", "passes_completed"),
        "shots": ("shots", "shots_on_target"),
        "rating": ("season_rating", "recent_rating", "average_rating"),
        "dribbles": ("dribbles", "dribbles_completed"),
        "tackles": ("tackles", "stand_tackles", "slide_tackles"),
        "interceptions": ("interceptions",),
        "key_passes": ("key_passes",),
        "minutes": ("minutes",),
        "appearances": ("appearances", "recent_appearances"),
    }
    requested = []
    if re.search(r"\b(?:goals?|gols?|goles?)\b", text): requested.extend(relevant_keys["goals"])
    if "assist" in text or "assistência" in text or "asistencia" in text: requested.extend(relevant_keys["assists"])
    if any(term in text for term in ("xg", "expected goals", "gols esperados")): requested.extend(relevant_keys["xg"])
    if "pass" in text or "passe" in text: requested.extend(relevant_keys["passes"])
    if "shot" in text or "chute" in text or "finaliza" in text: requested.extend(relevant_keys["shots"])
    if "rating" in text or "nota" in text: requested.extend(relevant_keys["rating"])
    if "%" in text or "percent" in text or "precisión" in text or "precisão" in text:
        requested.extend(("shot_accuracy_pct", "pass_accuracy_pct", "pressure_pass_accuracy_pct",
                          "dribble_success_pct", "cross_success_pct"))
    if "dribble" in text or "drible" in text: requested.extend(relevant_keys["dribbles"])
    if "tackle" in text or "desarme" in text: requested.extend(relevant_keys["tackles"])
    if "interception" in text or "intercepta" in text: requested.extend(relevant_keys["interceptions"])
    if "key pass" in text or "passes-chave" in text: requested.extend(relevant_keys["key_passes"])
    if "minute" in text or "minuto" in text: requested.extend(relevant_keys["minutes"])
    if "appearance" in text or "match" in text or "atuação" in text or "jogo" in text or "partida" in text: requested.extend(relevant_keys["appearances"])
    allowed = [_float(values.get(key)) for key in requested]
    allowed = [value for value in allowed if value is not None]
    claims = [_float(token.replace(",", ".")) for token in re.findall(r"(?<![\w])\d+(?:[.,]\d+)?", text)]
    claims = [value for value in claims if value is not None]
    return bool(claims and allowed and any(not any(abs(value - expected) <= 0.051 for expected in allowed) for value in claims))


def _report_uncompared_dominance_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    dominance_terms = ("dominaram", "dominou", "domínio", "dominance", "dominated", "dominating",
                       "superioridade", "superior", "outplayed", "controlou", "controlled the match")
    if not any(term in text for term in dominance_terms):
        return False
    if any(term in text for term in ("does not establish", "doesn't establish", "cannot establish", "does not prove",
                                      "não estabelece", "não comprova", "não prova", "no demuestra", "no confirma")):
        return False
    refs = set(item.get("fact_refs") or [])
    rows = next((fact.get("value") for fact in context.get("facts", [])
                 if fact.get("id") == "matchstats" and fact.get("id") in refs), [])
    match = _report_fact_map(context).get("match") or {}
    managed_id = int(match.get("managed_team_ea_id") or -1)
    opponent_id = int(match.get("opponent_ea_id") or -1)
    managed = next((row.get("stats") or {} for row in rows or [] if int(row.get("team_ea_id") or -1) == managed_id), {})
    opponent = next((row.get("stats") or {} for row in rows or [] if int(row.get("team_ea_id") or -1) == opponent_id), {})
    comparative_metrics = ("shots", "shots_on_target", "passes", "possession_won", "offense_duels_won",
                           "defense_duels_won", "aerial_duels_won", "tackles", "interceptions")
    has_comparable = any(managed.get(key) is not None and opponent.get(key) is not None for key in comparative_metrics)
    explicit_comparison = any(term in text for term in ("mais que", "mais do que", "acima do", "superou", "more than",
                                                         "higher than", "outnumbered", "exceeded", "superior a", "más que"))
    return not (has_comparable and explicit_comparison)


def _report_missing_metric_source_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    refs = set(item.get("fact_refs") or [])
    if any(term in text for term in ("long passes", "long pass", "passes longos", "passe longo", "pases largos")):
        cited_text = json.dumps([fact.get("value") for fact in context.get("facts", []) if fact.get("id") in refs],
                                ensure_ascii=False).casefold()
        if not any(term in cited_text for term in ("long_pass", "passe_longo", "long ball")):
            return True
    groups = (
        (("xg", "expected goals", "gols esperados", "goles esperados", "chance volume", "volume de chances",
          "volume of chances", "oportunidades criadas", "chances created"), {"matchstats", "match_players", "selected_match_player", "player_matchstats", "match_comparisons", "pre_match_team_context", "pre_match_player_context"}),
        (("shot", "finaliza", "chute", "tiro", "shots"), {"matchstats", "match_players", "selected_match_player", "player_matchstats", "match_comparisons", "pre_match_team_context", "pre_match_player_context"}),
        (("pass", "passe", "circula", "circulation", "progressão", "progression", "criação"), {"matchstats", "match_players", "selected_match_player", "player_matchstats", "match_comparisons", "pre_match_team_context", "pre_match_player_context"}),
        (("duel", "duelo", "duelos", "tackle", "desarme", "recuperaç", "recoveries", "interception", "interceptação", "interceptações"), {"matchstats", "match_players", "selected_match_player", "player_matchstats", "match_comparisons", "pre_match_team_context", "pre_match_player_context"}),
    )
    for terms, allowed in groups:
        if any(term in text for term in terms) and not (refs & allowed):
            return True
    conversion_terms = ("conversion", "conversão", "conversión", "finishing", "finalização", "eficiência de finalização")
    if any(term in text for term in conversion_terms) and not (refs & {"matchstats", "match_players", "selected_match_player", "player_matchstats", "match_comparisons", "pre_match_team_context", "pre_match_player_context"}):
        return True
    return False


def _report_unfounded_team_style_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    style_terms = ("playing style", "style", "estilo de jogo", "estilo da equipe", "estilo del equipo",
                   "approach", "abordagem", "abordaje", "transitions", "transições", "transiciones",
                   "individuality", "individualismo", "individualidade", "circulation", "circulação",
                   "circulación", "depends on", "depende de", "relies on", "se apoia em", "build-up",
                   "construction of play", "construção de jogo", "construcción de juego", "vertical",
                   "defensive effort", "esforço defensivo", "esfuerzo defensivo", "intense", "intenso",
                   "tactical", "tático", "táctico", "circulação eficiente", "efficient circulation",
                   "indicating", "indicando", "indica")
    if not any(term in text for term in style_terms):
        if item.get("kind") == "fact":
            return False
    facts = _report_fact_map(context)
    profile = facts.get("team_statistical_profile") or {}
    no_sample = not bool(profile.get("sample_sufficient"))
    if no_sample:
        return item.get("kind") != "fact"
    unavailable = " ".join(str(value) for value in profile.get("unavailable") or []).casefold()
    if any(term in text for term in ("passes under pressure", "pass under pressure", "passes sob pressão",
                                      "passes sob pressao", "high press", "pressão alta", "pressao alta")):
        if "pressure" in unavailable or "pressão" in unavailable or "pressao" in unavailable:
            return True
    # With enough data, broad tactical style remains a hypothesis, not a measured fact.
    if any(term in text for term in style_terms):
        return item.get("kind") != "hypothesis"
    return False


def _report_recommendation_confuses_xg_and_finishing(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    cited = set(item.get("fact_refs") or [])
    comparisons = next((fact.get("value") for fact in context.get("facts", [])
                        if fact.get("id") == "match_comparisons" and fact.get("id") in cited), [])
    asks_for_more_volume = any(term in text for term in ("increase the volume", "increase chances", "more chances",
        "create more chances", "aumentar o volume", "mais chances", "criar mais oportunidades",
        "aumentar oportunidades", "aumentar o número de finalizações"))
    if asks_for_more_volume:
        xg = next((row for row in comparisons or [] if row.get("metric_key") in {"expected_goals_derived", "npk_expected_goals"}), None)
        finishing = next((row for row in comparisons or [] if row.get("metric_key") == "finishing_delta"), None)
        if xg and finishing:
            current_xg, average_xg = _float(xg.get("current_match")), _float(xg.get("season_average"))
            current_delta = _float(finishing.get("current_match"))
            if current_delta is not None and current_delta < -0.25 and current_xg is not None and (
                average_xg is None or current_xg >= average_xg
            ):
                return True
    asks_for_finishing = any(term in text for term in ("finaliza", "finishing", "conversion", "conversão", "conversión"))
    mentions_xg = any(term in text for term in ("xg", "gols esperados", "expected goals"))
    if not asks_for_finishing or not mentions_xg:
        return False
    delta = next((row for row in comparisons or [] if row.get("metric_key") == "finishing_delta"), None)
    finishing_language = ("gols menos xg", "goals minus xg", "marcou mais do que seu xg", "scored more than its xg",
                          "gols acima do esperado", "goals above expected", "conversão acima", "finishing delta")
    return delta is None or not any(term in text for term in finishing_language)


def _report_unavailable_metric_recommendation_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    text = str(item.get("text") or "").casefold()
    if any(term in text for term in ("under pressure", "passes sob pressão", "passes sob pressao",
                                      "pressão alta", "pressao alta", "high press")):
        facts = _report_fact_map(context)
        cited = set(item.get("fact_refs") or [])
        sources = [facts.get(key) for key in cited]
        evidence = json.dumps(sources, ensure_ascii=False).casefold()
        if "passes_under_pressure" not in evidence and "passes_completed_under_pressure" not in evidence:
            return True
    spatial_terms = ("outside the box", "outside-area", "fora da área", "fora da area", "right flank", "left flank",
                     "corredor direito", "corredor esquerdo", "pelos flancos", "byline", "linha de fundo")
    if any(term in text for term in spatial_terms):
        return True
    return False


def _report_item_comparison_direction_conflict(context: dict[str, Any], mode: str, item: dict[str, Any]) -> bool:
    """Check up/down and improvement claims against same-metric comparisons."""
    if mode != "match":
        return False
    comparison_fact = next((fact.get("value") for fact in context.get("facts", [])
                            if fact.get("id") == "match_comparisons"), None)
    if not isinstance(comparison_fact, list):
        return False
    text = str(item.get("text") or "").casefold()
    lower_terms = ("abaixo da média", "inferior à média", "menor que a média", "redução", "queda", "diminuição", "lower than average", "below the average", "below average", "less than average", "reduction", "decrease", "por debajo de la media", "inferior a la media")
    higher_terms = ("acima da média", "superior à média", "maior que a média", "aumento", "elevação", "higher than average", "above the average", "above average", "more than average", "increase", "por encima de la media", "superior a la media")
    has_lower, has_higher = any(term in text for term in lower_terms), any(term in text for term in higher_terms)
    direction = "lower" if has_lower and not has_higher else "higher" if has_higher and not has_lower else None
    positive = bool(re.search(
        r"\b(?:melhoria|melhora|melhorou|improvement|improved|mejora|mejoró|mejoro)\b|"
        r"\b(?:solidez defensiva|defesa mais sólida|defensive solidity)\b|"
        r"\b(?:desvio positivo|positive deviation|positive delta)\b", text))
    negative = bool(re.search(
        r"\b(?:piora|piorou|agravamento|worsened|deterioration|empeoró|empeoro)\b", text))
    has_pair = bool(re.search(r"\(\s*-?\d+(?:[.,]\d+)?\s+(?:vs\.?|versus)\s+-?\d+(?:[.,]\d+)?\s*\)", text))
    if direction is None and positive == negative and not has_pair:
        return False
    reference_keys = []
    if any(term in text for term in ("últimas cinco", "últimos cinco", "last five", "últimas 5", "últimos 5")):
        reference_keys.append("last_five_average")
    if any(term in text for term in ("temporada", "season")):
        reference_keys.append("season_average")
    if not reference_keys:
        return False
    metric_terms = (
        (("finalizações no alvo", "chutes no alvo", "shots on target", "tiros a puerta"), "shots_on_target"),
        (("gols sofridos", "sofreu", "concedeu", "concedido", "conceded", "goals conceded",
          "goals against", "encajó"), "goals_against"),
        (("xg", "gols esperados", "expected goals"), "expected_goals_derived"),
        (("gols marcados", "gols", "marcou", "goals scored", "scored"), "goals_for"),
        (("precisão de passe", "pass accuracy", "precisión de pase"), "pass_accuracy_pct_derived"),
        (("passe", "passes", "pass volume", "volume de passes"), "passes"),
        (("finalizações", "chutes", "shots", "tiros"), "shots"),
        (("desarmes", "tackles", "entradas"), "tackles"),
        (("interceptações", "interceptou", "interceptions", "interceptaciones"), "interceptions"),
    )
    metric_key = next((key for terms, key in metric_terms if any(term in text for term in terms)), None)
    if metric_key is None:
        return False
    comparison = next((row for row in comparison_fact if row.get("metric_key") == metric_key), None)
    if not comparison:
        return False
    current = _float(comparison.get("current_match"))
    if current is None:
        return False
    favorable = comparison.get("interpretation_direction")
    if favorable not in {"lower_is_favorable", "higher_is_favorable", "higher_is_more_accurate"}:
        favorable = ("lower_is_favorable" if metric_key == "goals_against" else
                     "higher_is_favorable" if metric_key == "goals_for" else None)
    for reference_key in reference_keys:
        reference = _float(comparison.get(reference_key))
        if reference is None:
            continue
        # Parenthetical comparisons in the report use current match vs prior
        # average. A reversed pair is misleading even if both values exist.
        pair = re.search(r"\(\s*(-?\d+(?:[.,]\d+)?)\s+(?:vs\.?|versus)\s+(-?\d+(?:[.,]\d+)?)\s*\)", text)
        if pair:
            first = float(pair.group(1).replace(",", "."))
            second = float(pair.group(2).replace(",", "."))
            if (abs(first - reference) <= 0.051 and abs(second - current) <= 0.051
                    and abs(current - reference) > 0.051):
                return True
        if direction == "lower" and current >= reference or direction == "higher" and current <= reference:
            return True
        if positive != negative and favorable:
            improved = current < reference if favorable == "lower_is_favorable" else current > reference
            if (positive and not improved) or (negative and improved) or current == reference:
                return True
    return False


def _report_match_metric_ownership_conflict(context: dict[str, Any], item: dict[str, Any]) -> bool:
    """Reject claims that turn recorded actions into actions suffered by the team."""
    text = str(item.get("text") or "").casefold()
    if re.search(r"\b(?:time|equipe|team|equipo)\b.{0,35}\b(?:sofreu|recebeu|concedeu|suffered|conceded)\s+\d+\s+"
                 r"(?:intercepta(?:ções|coes)|interceptions|intercepciones)\b", text):
        return True
    per_shot = re.search(
        r"\b(?:xg\s+(?:adversário|adversario|contra|opponent)|opponent\s+xg)\s*(?:foi\s+de|de|of|was|:)?\s*"
        r"(\d+(?:[.,]\d+)?)\s+(?:por\s+chute|per\s+shot)\b", text)
    keeper = None
    if per_shot is None and any(term in text for term in ("goleiro", "goalkeeper", "portero")):
        players = _report_fact_map(context).get("match_players") or []
        keeper = next((player for player in players if player.get("name")
                       and str(player["name"]).casefold() in text
                       and (player.get("observed_position") or player.get("registered_position")) == "GK"), None)
        if keeper:
            per_shot = re.search(r"\bxg\b.{0,60}?\b(\d+(?:[.,]\d+)?)\s+(?:por\s+chute|per\s+shot)\b", text)
    if per_shot:
        facts = _report_fact_map(context)
        match = facts.get("match") or {}
        opponent_id = (match.get("managed_team_ea_id") if keeper and keeper.get("team_ea_id") != match.get("managed_team_ea_id")
                       else match.get("opponent_ea_id"))
        if "matchstats" not in (item.get("fact_refs") or []):
            return True
        opponent = next((row for row in (facts.get("matchstats") or [])
                         if row.get("team_ea_id") == opponent_id), None)
        expected = _float((opponent or {}).get("stats", {}).get("xg_per_shot"))
        claimed = float(per_shot.group(1).replace(",", "."))
        if expected is None or abs(claimed - expected) > 0.001:
            return True
    return False


def _report_coverage(context: dict[str, Any]) -> dict[str, Any]:
    facts = _report_fact_map(context)
    match_players = facts.get("match_players") or []
    history = facts.get("pre_match_team_context") or {}
    return {
        "detailed_match_statistics": "linked" if "matchstats" in facts else "unavailable",
        "players_with_detailed_rows": len(match_players),
        "previous_linked_matches": int(history.get("lookback_matches") or 0),
        "previous_five_matches": len(history.get("recent_five") or []),
        "observed_positions": sum(bool(item.get("observed_position")) for item in match_players),
        "limitations": [item["value"] for item in context.get("facts", []) if item.get("id") in {"matchstats_missing", "match_player_stats_missing"}],
    }


OLLAMA_DEFAULT_MODEL = "qwen3.5:9b"
PLAYER_REPORT_MODES = {"player", "player_form", "player_season", "youth_development"}
CLOUD_DEFAULT_MODELS = {"gemini": "gemini-flash-latest", "groq": "llama-3.1-8b-instant"}
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_FALLBACK_MODELS = ("gemini-flash-latest", "gemini-3.6-flash", "gemini-3.8-flash",
                          "gemini-3.5-flash", "gemini-3.7-flash", "gemini-flash-lite-latest",
                          "gemini-3.1-flash-lite", "gemini-2.5-flash")
GROQ_FALLBACK_MODELS = ("llama-3.1-8b-instant", "llama-3.3-70b-versatile", "openai/gpt-oss-20b")


def read_llm_config(conn: Any) -> dict[str, Any]:
    """Read the provider saved by the Setup screen from app_settings."""
    config, _ = load_config(conn, migrate=False)
    provider = str(config.get("provider") or "ollama").strip().lower()
    if provider not in CLOUD_DEFAULT_MODELS and provider != "ollama":
        provider = "ollama"
    raw_keys = config.get("keys") if isinstance(config.get("keys"), dict) else {}
    return {
        "provider": provider,
        "model": str(config.get("model") or "").strip(),
        "keys": {str(name).lower(): unprotect_secret(str(value or "").strip()) for name, value in raw_keys.items()},
        "cloud_consent": config.get("cloud_consent") is True,
        "cloud_failover_consent": config.get("cloud_failover_consent") is True,
    }


def resolve_report_model(conn: Any, requested: str | None = None) -> tuple[str, str, str]:
    """Return the active provider, the model label to store, and its API key."""
    config = read_llm_config(conn)
    provider = config["provider"]
    if provider == "ollama":
        model = (requested or config["model"]
                 or os.environ.get("ATLAS_OLLAMA_MODEL") or OLLAMA_DEFAULT_MODEL)
        return provider, model, ""
    api_key = config["keys"].get(provider, "") if config["cloud_consent"] else ""
    requested_text = str(requested or "").strip()
    lowered = requested_text.lower()
    same_family = (
        (provider == "gemini" and "gemini" in lowered)
        or (provider == "groq" and any(tag in lowered for tag in ("llama", "groq", "mixtral")))
    )
    model = (requested_text if requested_text and same_family
             else config["model"] or CLOUD_DEFAULT_MODELS[provider])
    return provider, model, api_key


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _extract_json_object(value: str) -> dict[str, Any]:
    cleaned = str(value or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start:end + 1]
    parsed = json.loads(cleaned or "{}")
    if not isinstance(parsed, dict):
        raise ValueError("schema inválido")
    return parsed


def _cloud_budget() -> tuple[float, float]:
    """Return (total seconds for one report, seconds per HTTP attempt)."""
    def read(name: str, default: float) -> float:
        try:
            return max(5.0, float(os.environ.get(name) or default))
        except (TypeError, ValueError):
            return default
    return (
        read("ATLAS_CLOUD_REPORT_DEADLINE_SECONDS", 100.0),
        read("ATLAS_CLOUD_ATTEMPT_TIMEOUT_SECONDS", 25.0),
    )


# Models that answered 429 are skipped until the provider says they are usable
# again. Gemini's free tier is per model per day, so without this every report
# burns seconds retrying aliases that already know they are out of quota.
_CLOUD_MODEL_COOLDOWN: dict[str, float] = {}
_CLOUD_COOLDOWN_LOCK = Lock()
_QUOTA_RETRY = re.compile(r"retry in\s+(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*([\d.]+)\s*s",
                          re.IGNORECASE)


def _model_ready(name: str) -> bool:
    with _CLOUD_COOLDOWN_LOCK:
        until = _CLOUD_MODEL_COOLDOWN.get(name, 0.0)
        if until <= time.monotonic():
            _CLOUD_MODEL_COOLDOWN.pop(name, None)
            return True
        return False


def _cool_model(name: str, seconds: float) -> None:
    with _CLOUD_COOLDOWN_LOCK:
        _CLOUD_MODEL_COOLDOWN[name] = max(_CLOUD_MODEL_COOLDOWN.get(name, 0.0),
                                          time.monotonic() + max(30.0, seconds))


def _cooldown_seconds(detail: str) -> float:
    """How long a throttled model should be skipped before trying it again."""
    lowered = (detail or "").lower()
    match = _QUOTA_RETRY.search(lowered)
    if match:
        hours, minutes, seconds = (float(part or 0) for part in match.groups())
        total = hours * 3600 + minutes * 60 + seconds
        if total >= 30:
            return min(total, 86400.0)
    if "per day" in lowered or "daily" in lowered:
        return 3600.0
    return 60.0


def _cooldown_label() -> str:
    now = time.monotonic()
    with _CLOUD_COOLDOWN_LOCK:
        waiting = [until for until in _CLOUD_MODEL_COOLDOWN.values() if until > now]
    if not waiting:
        return "alguns instantes"
    seconds = max(0.0, min(waiting) - now)
    if seconds >= 3600:
        return f"~{seconds / 3600:.0f}h"
    return f"~{max(1, int(seconds / 60))}min"


def _cloud_report_payload(provider: str, api_key: str, model: str, system: str,
                          prompt_text: str, schema: dict[str, Any], _timeout: float,
                          deadline: float | None = None) -> tuple[dict[str, Any], str]:
    """Call Gemini or Groq in JSON mode and return (report, model that answered).

    Every report has a hard total deadline: cloud aliases rotate quickly and free tiers
    throttle, so the fallback chain must give up fast instead of queueing for minutes.
    Models that reported 429 are skipped until their quota window reopens.
    """
    budget, attempt_budget = _cloud_budget()
    # Cloud reports use their own budget; the Ollama timeout must not shrink it.
    budget = max(10.0, budget)
    started = time.monotonic()
    deadline = deadline if deadline is not None else started + budget
    schema_hint = (" Respond with a single valid JSON object and nothing else. "
                   "It must follow this JSON Schema: " + json.dumps(schema, ensure_ascii=False))

    def remaining() -> float:
        return deadline - time.monotonic()

    def attempt(name: str, url: str, body: dict[str, Any],
                headers: dict[str, str]) -> tuple[dict[str, Any] | None, str]:
        """One model call with a single retry, bounded by the shared deadline."""
        error = "sem resposta"
        for _ in range(2):
            left = remaining()
            if left <= 2.0:
                return None, "prazo esgotado"
            try:
                return _post_json(url, body, headers, max(5.0, min(attempt_budget, left))), ""
            except urllib.error.HTTPError as exc:
                error = f"HTTP {exc.code}"
                if exc.code not in {400, 404, 408, 429, 500, 502, 503, 504}:
                    # HTTPError includes the request URL, which contains the
                    # Gemini key. Never propagate its raw string to a report.
                    return None, error
                if exc.code == 429:
                    detail = ""
                    try:
                        detail = exc.read().decode("utf-8", "replace")
                    except (OSError, ValueError):
                        detail = ""
                    _cool_model(name, _cooldown_seconds(detail))
                    return None, "HTTP 429 (limite/quota)"
                if exc.code in {500, 502, 503, 504}:
                    pause = min(0.8, max(0.0, remaining() - 3.0))
                    if pause:
                        time.sleep(pause)
                continue
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                error = f"rede ({exc.__class__.__name__})"
                continue
        return None, error

    provider_label = {"gemini": "Gemini", "groq": "Groq"}.get(provider, provider)
    if provider == "gemini":
        chain = [model, *[item for item in GEMINI_FALLBACK_MODELS if item != model]]
    elif provider == "groq":
        chain = [model, *[item for item in GROQ_FALLBACK_MODELS if item != model]]
    else:
        raise ValueError(f"Provedor de IA desconhecido: {provider}")

    candidates = [item for item in chain if _model_ready(item)]
    if not candidates:
        raise ValueError(f"{provider_label}: todos os modelos estão em limite de quota. "
                         f"Nova tentativa possível em {_cooldown_label()}.")

    last_error = "sem resposta"
    for candidate in candidates:
        if remaining() <= 2.0:
            break
        if provider == "gemini":
            url = f"{GEMINI_ENDPOINT}/{candidate}:generateContent?key={api_key}"
            body = {
                "systemInstruction": {"parts": [{"text": system + schema_hint}]},
                "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json",
                                     "maxOutputTokens": 8192},
            }
            headers: dict[str, str] = {}
        else:
            url = GROQ_ENDPOINT
            body = {
                "model": candidate,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system + schema_hint},
                    {"role": "user", "content": prompt_text},
                ],
            }
            headers = {"Authorization": f"Bearer {api_key}"}
        data, error = attempt(candidate, url, body, headers)
        if data is None:
            last_error = f"{candidate}: {error}"
            continue
        if provider == "gemini":
            responses = data.get("candidates") or []
            content = (responses[0] if responses else {}).get("content") or {}
            parts = content.get("parts") or []
            text_out = "".join(str(part.get("text") or "") for part in parts
                               if isinstance(part, dict) and not part.get("thought"))
        else:
            choices = data.get("choices") or []
            message = (choices[0] if choices else {}).get("message") or {}
            text_out = str(message.get("content") or "")
        if not text_out.strip():
            last_error = f"{candidate}: resposta vazia"
            continue
        try:
            return _extract_json_object(text_out), candidate
        except ValueError:
            last_error = f"{candidate}: JSON inválido"
            continue

    window = int(max(5.0, deadline - started))
    if remaining() <= 2.0:
        raise ValueError(f"{provider_label} excedeu o prazo de {window}s ({last_error}).")
    if "429" in last_error:
        raise ValueError(f"{provider_label} sem quota disponível agora ({last_error}). "
                         f"Próxima tentativa em {_cooldown_label()}.")
    raise ValueError(f"{provider_label} não respondeu ({last_error}).")


CLOUD_PROVIDER_ORDER = ("gemini", "groq")
CLOUD_PROVIDER_LABELS = {"gemini": "Gemini", "groq": "Groq"}


def _cloud_provider_plan(conn: Any, provider: str, model: str,
                         api_key: str) -> list[tuple[str, str, str]]:
    """Configured provider first, then any other cloud provider with a saved key.

    Failover never changes the saved configuration: it only gives the current report
    a second chance when the primary provider is out of quota or unreachable. Ollama
    is intentionally excluded so a cloud outage never quietly loads the local GPU.
    """
    if provider not in CLOUD_PROVIDER_ORDER:
        return [(provider, model, api_key)]
    plan = [(provider, model, api_key)]
    config = read_llm_config(conn)
    if not config["cloud_failover_consent"]:
        return plan
    for name in CLOUD_PROVIDER_ORDER:
        if name == provider:
            continue
        key = str(config["keys"].get(name) or "")
        if key:
            plan.append((name, CLOUD_DEFAULT_MODELS[name], key))
    return plan


def _cloud_report_with_failover(plan: list[tuple[str, str, str]], system: str,
                                prompt_text: str, schema: dict[str, Any],
                                timeout: float) -> tuple[dict[str, Any], str, str]:
    """Try each provider in order and return (report, provider, model) of the winner.

    Time is reserved for the fallback provider so a primary that stalls on network
    errors cannot consume the whole deadline before the other provider is tried.
    """
    budget, _ = _cloud_budget()
    end = time.monotonic() + max(10.0, budget)
    errors: list[str] = []
    for index, (provider, model, api_key) in enumerate(plan):
        left = end - time.monotonic()
        if left <= 2.0:
            break
        backups = len(plan) - index - 1
        share = left if not backups else max(5.0, left / (backups + 1))
        if backups:
            # Always leave at least five seconds per remaining provider.
            share = min(share, max(5.0, left - 5.0 * backups))
        try:
            report, used_model = _cloud_report_payload(
                provider, api_key, model, system, prompt_text, schema, timeout,
                deadline=min(end, time.monotonic() + share))
            return report, provider, used_model
        except (ValueError, OSError) as exc:
            # ValueError covers quota/deadline/bad JSON; OSError covers auth errors
            # (403/401) and network failures raised outside the per-model retry loop.
            errors.append(str(exc))
    raise ValueError(" | ".join(errors) or "sem resposta")


def _provider_failover_note(primary: str, used: str, model: str, language: str = "pt-BR") -> str:
    """Short user-facing note when a report came from the backup provider."""
    primary_label = CLOUD_PROVIDER_LABELS.get(primary, primary)
    used_label = CLOUD_PROVIDER_LABELS.get(used, used)
    templates = {
        "pt-BR": "{p} indisponível; análise gerada por {u} ({m}).",
        "en-GB": "{p} unavailable; analysis generated by {u} ({m}).",
        "es-ES": "{p} no disponible; análisis generado por {u} ({m}).",
    }
    return templates.get(language, templates["pt-BR"]).format(p=primary_label, u=used_label, m=model)


def _report_cache_eligible(payload_json: Any, coach_requested: bool, *, expected_mode: str | None = None) -> bool:
    """Only reuse reports produced by the current report contract."""
    try:
        value = json.loads(payload_json)
    except (TypeError, ValueError):
        return False
    if not isinstance(value, dict):
        return False
    mode = value.get("mode")
    if not isinstance(mode, str) or mode not in PLAYER_REPORT_MODES | {"match", "match_player", "next_match", "team_identity"}:
        return False
    if expected_mode is not None and mode != expected_mode:
        return False
    facts = value.get("fact_catalog")
    if not isinstance(facts, list) or not facts or not all(
            isinstance(fact, dict) and isinstance(fact.get("id"), str)
            and fact["id"].strip() and "value" in fact for fact in facts):
        return False
    if len({fact["id"] for fact in facts}) != len(facts):
        return False
    if any(isinstance(fact, dict) and fact.get("id") == "coach_diary" for fact in facts):
        return False
    if not coach_requested and (value.get("coach_context_received") or any(
            isinstance(fact, dict) and fact.get("id") == "coach_context" for fact in facts)):
        return False
    try:
        if int(value.get("report_version") or 0) != REPORT_VERSION:
            return False
    except (TypeError, ValueError):
        return False
    # Stored claims can outlive a validation-policy fix within the same report
    # version. Recheck their original evidence before reuse; never rewrite the
    # cached payload or ask a model merely to read a report.
    report = value.get("report")
    if not isinstance(report, dict):
        return False
    match = next((fact.get("value") for fact in facts if fact["id"] == "match"), {}) or {}
    context = {"mode": value.get("mode", ""), "facts": facts,
               "managed_team": match.get(match.get("managed_team_side")) if isinstance(match, dict) else None}
    valid_ids = {str(fact["id"]) for fact in facts}
    claims = [("summary", report.get("summary"))]
    for section in ("observations", "recommendations", "strengths", "development_areas", "training_suggestions"):
        items = report.get(section)
        if items is not None and not isinstance(items, list):
            return False
        claims.extend((section, item) for item in items or [])
    for section, item in claims:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not item["text"].strip():
            return False
        if item.get("model_generated") is False:
            continue
        try:
            eligible = _validate_report_item(context, mode, item, valid_ids, section)
        except (TypeError, ValueError, AttributeError, KeyError):
            # Legacy nested facts may not satisfy the current validator's data
            # contract. Ignore that entry and keep looking; never repair it on read.
            return False
        if not eligible:
            return False
    return True


def _cached_report_row(conn: Any, career_id: int, snapshot_id: int, mode: str, scope: str,
                       source_hash: str | None = None) -> Any:
    """Newest persisted report for the same evidence, whatever provider made it.

    The cache primary key still includes the model, but lookups ignore it so that
    switching provider in Setup reuses existing analysis instead of regenerating
    every match and player report. The stored model travels inside the payload.
    """
    sql = """SELECT snapshot_id, scope_key, source_hash, payload_json, generated_at, model
               FROM technical_commission_report_cache
              WHERE career_id=? AND mode=? AND scope_key=?
                AND snapshot_id IN (
                    SELECT prior.id FROM snapshots prior JOIN snapshots selected ON selected.id=?
                    WHERE prior.career_id=selected.career_id AND prior.season_index=selected.season_index
                      AND prior.import_sequence<=selected.import_sequence)"""
    params: list[Any] = [career_id, mode, scope, snapshot_id]
    if source_hash is not None:
        sql += " AND source_hash=?"
        params.append(source_hash)
    sql += " ORDER BY generated_at DESC, snapshot_id DESC, rowid DESC"
    for row in conn.execute(sql, tuple(params)):
        if _report_cache_eligible(row["payload_json"], ":coach:" in scope, expected_mode=mode):
            return row
    return None


def _ensure_report_cache(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS technical_commission_report_cache (
        career_id INTEGER NOT NULL REFERENCES careers(id), snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        mode TEXT NOT NULL, scope_key TEXT NOT NULL, model TEXT NOT NULL, source_hash TEXT NOT NULL,
        payload_json TEXT NOT NULL, generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(career_id,snapshot_id,mode,scope_key,model))""")


def get_cached_commission_report(conn: Any, career_id: int, snapshot_id: int, mode: str,
                                 fixture_id: int | None = None, player_ea_id: int | None = None,
                                 model: str | None = None, language: str | None = None) -> dict[str, Any]:
    """Read a persisted report without contacting a provider; exact facts can reuse prior snapshots."""
    context, _, scope = _briefing_facts(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id, language)
    _, selected, _ = resolve_report_model(conn, model)
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_report_cache'").fetchone()
    if not exists:
        return {"state": "missing", "cached": False, "model": selected, "scope_key": scope}
    current_hash = _report_source_hash(context, career_id, mode, scope)
    row = _cached_report_row(conn, career_id, snapshot_id, mode, scope, current_hash)
    if row:
        value = _with_report_player_statistics(conn, context, json.loads(row["payload_json"]))
        return {"state": "ready", "cached": True, "model": str(row["model"] or selected),
                "scope_key": scope, "source_hash": current_hash,
                "snapshot_id": int(row["snapshot_id"]), "generated_at": row["generated_at"], "result": value}
    row = _cached_report_row(conn, career_id, snapshot_id, mode, scope)
    auto_key = f"auto:{career_id}:{mode}:{scope}:{current_hash}"
    with _REPORT_JOB_LOCK:
        job_id = _REPORT_JOB_KEYS.get(auto_key)
        job = _REPORT_JOBS.get(job_id) if job_id else None
    if not row:
        if job and job.get("status") in {"queued", "running"}:
            return {"state": job["status"], "cached": False, "model": selected, "scope_key": scope,
                    "source_hash": current_hash, "job_id": job_id}
        return {"state": "missing", "cached": False, "model": selected, "scope_key": scope, "source_hash": current_hash}
    value = json.loads(row["payload_json"])
    if str(row["source_hash"]) == current_hash:
        value = _with_report_player_statistics(conn, context, value)
        return {"state": "ready", "cached": True, "model": str(row["model"] or selected),
                "scope_key": scope, "source_hash": current_hash,
                "snapshot_id": int(row["snapshot_id"]), "generated_at": row["generated_at"], "result": value}
    return {"state": "stale", "cached": True, "model": str(row["model"] or selected), "scope_key": scope,
            "source_hash": current_hash, "snapshot_id": int(row["snapshot_id"]), "generated_at": row["generated_at"], "result": value}


def _apply_match_player_fact_contract(response_schema: dict[str, Any], claim_schema: dict[str, Any]) -> None:
    """Allow grounded technical inference while keeping the match report concise and non-prescriptive."""
    response_schema["properties"]["summary"]["properties"]["kind"]["enum"] = ["fact", "inference"]
    claim_schema["properties"]["kind"]["enum"] = ["fact", "inference"]
    response_schema["properties"]["observations"]["maxItems"] = 4
    for key in ("recommendations", "strengths", "development_areas",
                "training_suggestions", "information_requests"):
        response_schema["properties"][key]["maxItems"] = 0


def _rejected_report_item(section: str, item: Any, reasons: list[str]) -> dict[str, Any]:
    row = item if isinstance(item, dict) else {}
    references = row.get("fact_refs")
    return {"section": section, "text": str(row.get("text") or "")[:700],
            "kind": row.get("kind") if isinstance(row.get("kind"), str) else None,
            "limitations": str(row.get("limitations") or "")[:500],
            "fact_refs": references[:20] if isinstance(references, list) else None,
            "reasons": reasons or ["invalid_claim"]}


def _with_report_player_statistics(conn: Any, context: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    rows = context.get("_report_player_rows")
    if not rows:
        return result
    facts = _report_fact_map(context)
    match = facts["match"]
    keepers = {keeper["playerEaId"]: side
               for side in (facts.get("goalkeeper_evidence") or {}).get("sides", [])
               for keeper in side.get("keepers", [])}
    snapshot = conn.execute("SELECT import_sequence FROM snapshots WHERE id=?", (context["snapshot_id"],)).fetchone()
    saved = fixture_save_player_passes(conn, {**context, "import_sequence": snapshot[0]}, int(match["fixture_id"]))
    players = []
    for row in rows:
        passing = saved.get(row["playerEaId"], {})
        extras = {}
        if row["teamEaId"] is not None and passing.get("teamEaId") == row["teamEaId"]:
            extras = {key: passing[key] for key in SAVE_PASS_FIELDS if passing.get(key) is not None}
        stats = player_statistics([{**row, "saveStats": extras, "goalkeeperContext": keepers.get(row["playerEaId"])}])
        players.append({"playerEaId": row["playerEaId"], "name": row["name"], "teamEaId": row["teamEaId"],
                        "team": row["team"],
                        "minutes": stats["minutes"], "rating": stats["averageRating"], "position": row["position"],
                        "matchStats": stats["matchStats"], "careerFile": stats["careerFile"],
                        "goalkeeperContext": stats["goalkeeperContext"]})
    return {**result, "player_statistics": players}


@dataclass(frozen=True, repr=False)
class _ReportPreparation:
    context: dict[str, Any]
    fact_ids: list[str]
    scope: str
    provider: str
    model: str
    api_key: str
    source_hash: str
    cached: Any
    ollama_url: str | None = None


def _prepare_commission_report(conn: Any, career_id: int, snapshot_id: int, mode: str,
                               fixture_id: int | None, player_ea_id: int | None,
                               model: str | None, language: str | None,
                               clarifications: list[dict[str, str]] | None, *,
                               confirmed_matchstats: bool = False, local_model: str | None = None) -> _ReportPreparation:
    evidence_options = {"confirmed_matchstats": True} if confirmed_matchstats else {}
    context, fact_ids, scope = _briefing_facts(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                            language, clarifications, **evidence_options)
    clarifications = _normalize_report_clarifications(clarifications)
    if clarifications:
        suffix = hashlib.sha256(json.dumps(clarifications, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
        scope = f"{scope}:coach:{suffix}"
    provider, selected, api_key = ("ollama", local_model, "") if local_model else resolve_report_model(conn, model)
    _ensure_report_cache(conn)
    source_hash = _report_source_hash(context, career_id, mode, scope)
    cached = _cached_report_row(conn, career_id, snapshot_id, mode, scope, source_hash)
    return _ReportPreparation(deepcopy(context), fact_ids, scope, provider, selected, api_key, source_hash, cached,
                              "http://127.0.0.1:11434" if local_model else None)


def _store_commission_report(conn: Any, career_id: int, snapshot_id: int, mode: str,
                             prepared: _ReportPreparation, result: dict[str, Any]) -> dict[str, Any]:
    refreshed = "" if result.get("cached") else ",generated_at=CURRENT_TIMESTAMP"
    conn.execute(f"""INSERT INTO technical_commission_report_cache(career_id,snapshot_id,mode,scope_key,model,source_hash,payload_json)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(career_id,snapshot_id,mode,scope_key,model) DO UPDATE SET
        source_hash=excluded.source_hash,payload_json=excluded.payload_json{refreshed}""",
        (career_id, snapshot_id, mode, prepared.scope, result["model"], prepared.source_hash,
         json.dumps(result, ensure_ascii=False, sort_keys=True)))
    return _with_report_player_statistics(conn, prepared.context, result)


def _report_snapshot_identity(conn: Any, career_id: int, snapshot_id: int) -> tuple:
    row = conn.execute("""SELECT external_snapshot_id,content_hash,import_sequence,season_index,career_date_sort,managed_team_ea_id
                          FROM snapshots WHERE id=? AND career_id=?""", (snapshot_id, career_id)).fetchone()
    if row is None:
        raise ValueError("Snapshot not found for this career.")
    return tuple(row)


def get_commission_report_for_database(database: Any, career_id: int, snapshot_id: int, mode: str,
                                       fixture_id: int | None = None, player_ea_id: int | None = None,
                                       model: str | None = None, force_refresh: bool = False,
                                       language: str | None = None,
                                       clarifications: list[dict[str, str]] | None = None, *,
                                       _replay_scope: tuple[str, dict] | None = None,
                                       _publish: Callable[[Any, dict[str, Any]], bool] | None = None,
                                       _local_model: str | None = None) -> dict[str, Any]:
    """Prepare and publish under the writer guard; generate on a read-only connection."""
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        if _replay_scope is not None and not _replay_scope_exists(conn, career_id, *_replay_scope):
            raise _ReplayScopeRemoved()
        identity = _report_snapshot_identity(conn, career_id, snapshot_id)
        prepared = _prepare_commission_report(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                             model, language, clarifications, confirmed_matchstats=_publish is not None,
                                             local_model=_local_model)
    failure = None
    result: dict[str, Any] = {}
    with database.connect() as conn:
        conn.execute("PRAGMA query_only=ON")
        try:
            result = get_commission_report(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                           model, force_refresh, language, clarifications,
                                           _prepared=prepared, _persist=False)
        except Exception as exc:
            failure = exc

    def changed():
        messages = {
            "pt-BR": "Os dados do relatório mudaram durante a geração. Solicite uma nova análise.",
            "en-GB": "Report data changed during generation. Request a new analysis.",
            "es-ES": "Los datos del informe cambiaron durante la generación. Solicite un nuevo análisis.",
        }
        return {"available": False, "cached": False, "fallback": False, "state": "stale", "reason": "source_changed",
                "source_hash": prepared.source_hash,
                "message": messages.get(prepared.context.get("language"), messages["pt-BR"])}

    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        if _replay_scope is not None and not _replay_scope_exists(conn, career_id, *_replay_scope):
            raise _ReplayScopeRemoved()
        try:
            if _report_snapshot_identity(conn, career_id, snapshot_id) != identity:
                return changed()
            current = _prepare_commission_report(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                                model, language, clarifications, confirmed_matchstats=_publish is not None,
                                                local_model=_local_model)
        except ValueError:
            return changed()
        if current.scope != prepared.scope or current.source_hash != prepared.source_hash:
            return changed()
        if failure is not None:
            raise failure
        if not result.get("available"):
            return result
        if _publish is not None and not _publish(conn, result):
            return changed()
        return _store_commission_report(conn, career_id, snapshot_id, mode, current, result)


def get_commission_report(conn: Any, career_id: int, snapshot_id: int, mode: str,
                          fixture_id: int | None = None, player_ea_id: int | None = None,
                          model: str | None = None, force_refresh: bool = False,
                          language: str | None = None,
                          clarifications: list[dict[str, str]] | None = None, *,
                          _prepared: _ReportPreparation | None = None, _persist: bool = True) -> dict[str, Any]:
    """Generate a cited, cached report with the configured LLM provider."""
    prepared = _prepared or _prepare_commission_report(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                                     model, language, clarifications)
    context, fact_ids, scope = prepared.context, prepared.fact_ids, prepared.scope
    provider, selected, api_key = prepared.provider, prepared.model, prepared.api_key
    source_hash = prepared.source_hash
    clarifications = _normalize_report_clarifications(clarifications)

    def unavailable(message: str, reason: str = "") -> dict[str, Any]:
        summary = (_deterministic_match_player_summary(context) if mode == "match_player"
                   else _deterministic_report_summary(context))
        result = {"available": False, "fallback": True, "cached": False, "message": message,
                  "context": {key: value for key, value in context.items() if key != "_report_player_rows"}}
        if reason:
            result.update(reason=reason, model=selected, provider=provider, source_hash=source_hash)
        if summary:
            result["deterministic"] = _with_report_player_statistics(conn, context, {
                "available": True, "fallback": True, "provider": "atlas", "mode": mode, "scope_key": scope,
                "report": {"summary": {**summary, "kind": "fact", "model_generated": False}},
                "fact_catalog": context["facts"], "coverage": _report_coverage(context),
                "provider_note": message,
            })
        return result

    cached = prepared.cached
    if cached and not force_refresh:
        value = json.loads(cached["payload_json"])
        value["cached"] = True
        value.setdefault("source_hash", source_hash)
        # Keep the model that actually wrote the report; switching provider must not
        # relabel cached analysis or duplicate it under the new provider's namespace.
        cached_model = str(value.get("model") or cached["model"] or selected)
        value["model"] = cached_model
        return _store_commission_report(conn, career_id, snapshot_id, mode, prepared, value) if _persist else value
    if mode == "next_match" and not context.get("allowed_formations"):
        return {"available": False, "fallback": True, "cached": False,
                "message": "O elenco deste corte não preenche onze vagas em uma formação suportada."}
    if provider == "ollama":
        tags = (ollama_models(timeout=2.0, base_url=prepared.ollama_url, local_only=True)
                if prepared.ollama_url else ollama_models(timeout=2.0))
        if not tags.get("available"):
            return unavailable("Ollama indisponível.", "provider_unavailable")
        if selected not in tags.get("models", []):
            return unavailable("Modelo não instalado no Ollama.", "model_not_installed")
    elif not api_key:
        if not read_llm_config(conn)["cloud_consent"]:
            return unavailable("Envio para provedores cloud desativado em Configurações.")
        return unavailable(f"Nenhuma chave configurada para {provider}.")
    language = str(context.get("language") or "pt-BR")
    language_name = {"pt-BR": "Brazilian Portuguese", "en-GB": "British English", "es-ES": "Spanish"}.get(language, "Brazilian Portuguese")
    tasks = {
        "pt-BR": {
            "next_match": "Prepare a próxima partida com calendário, amostra de minutos e posições observadas. Sugira somente esquemas de allowed_formations. Separe adequação de elenco de escalação/disponibilidade.",
            "player": "Cruze radar e perfis de função já calculados com produção, eficiência por 90, recorte recente e pares da mesma posição no elenco. Compare amostras equivalentes; não infira hierarquia nem titularidade.",
            "player_form": "Avalie o momento de forma recente do jogador: últimas atuações, tendência de rating, eficiência por 90 e desvio em relação à própria média da temporada. Destaque picos, quedas e estabilidade, sem atribuir causas não observadas.",
            "player_season": "Faça uma leitura da temporada acumulada do jogador: volume, eficiência, contribuições por 90, participação nos resultados e evolução ao longo das rodadas. Compare com pares da mesma posição e mantenha conclusões individuais.",
            "youth_development": "Analise se a posição cadastrada do jovem parece adequada usando somente posição registrada, trajetória de OVR/POT e qualquer evidência profissional explícita. A base não possui dados de partidas 5x5/11x11, minutos ou estatísticas: declare isso e não invente desempenho. Só sugira uma posição alternativa de forma condicional, explique a evidência e nunca trate a mudança como confirmada ou automática.",
            "match_player": "Faça uma avaliação técnica concisa desta atuação, com opinião calibrada e sustentada pelos dados. Dê um veredito curto no resumo e até quatro observações que cruzem produção, eficiência, função/posição e comparação pré-calculada do jogador com o time e os colegas que atuaram. Destaque tanto méritos quanto limitações quando existirem; não enumere estatísticas sem explicar o que elas significam em conjunto. Interprete volume como volume, eficiência como eficiência; não trate todo número alto como qualidade. Evite elogios genéricos ou absolutos como 'perfeito', 'incrível' e 'consistente' sem evidência comparativa. Quando os dados sustentarem, diga claramente que um indicador ficou abaixo ou acima do padrão coletivo, sem inventar causas. Use posição observada somente com evidência; caso contrário identifique a posição como cadastrada. Não recomende treino nem desenvolvimento. Para goleiro, relacione o xG e os chutes no alvo do adversário com defesas e gols sofridos; avalie o resultado com cautela, sem confundir xG com defesas esperadas nem atribuir sozinho ao goleiro gols que também dependem da defesa. Se faltarem dados, qualifique a avaliação.",
            "team_identity": "Interprete tendências e recortes calculados pelo Atlas. Use rotation_continuity apenas para comparação descritiva do XI inicial e da partida inteira, citando amostra, cobertura e dificuldade rival; com comparison_eligible=false, não conclua efeito da rotação. Posse indisponível não indica estilo sem posse. Só proponha hipótese sobre estilo de jogo se sample_sufficient=true; caso contrário descreva apenas métricas observadas. Associação não prova causa nem instrução tática.",
            "match": "Contextualize resultado versus desempenho; compare criação/concessão, volume/qualidade, circulação, progressão e ações defensivas atuais com médias anteriores e últimas cinco partidas válidas. Compare atletas com a mesma posição observada quando registrada. Identifique desvio, padrão, impacto e acompanhamento útil, sem atribuir causa não observada.",
        },
        "en-GB": {
            "next_match": "Prepare the next fixture using the calendar, recorded minutes and observed positions. Recommend only shapes in allowed_formations. Separate squad fit from confirmed selection or availability.",
            "player": "Combine Atlas role and attribute profiles with production, per-90 efficiency, recent form and same-position squad peers. Compare samples fairly; do not infer hierarchy or starting status.",
            "player_form": "Assess the player's current form: recent appearances, rating trend, per-90 efficiency and deviation from their own season average. Highlight peaks, dips and stability without attributing unobserved causes.",
            "player_season": "Review the player's accumulated season: volume, efficiency, contributions per 90, involvement in results and progression across rounds. Compare with same-position peers and keep conclusions individual.",
            "youth_development": "Assess whether the youth player's registered position looks suitable using only registered position, OVR/POT trajectory and explicit professional evidence. Academy 5v5/11v11 match data, minutes and statistics are unavailable: state that boundary and do not invent performance. Any alternative position must be conditional, evidence-based and never presented as a confirmed or automatic change.",
            "match_player": "Give a concise technical assessment of this appearance, with a calibrated opinion grounded in the data. Give a short verdict in the summary and up to four observations that combine production, efficiency, role/position, and the precomputed comparison with the team and teammates who played. State both strengths and limitations when present; do not list statistics without explaining what they mean together. Treat volume as volume and efficiency as efficiency; a high count is not automatically good. Avoid generic or absolute praise such as 'perfect', 'incredible', or 'consistent' without comparative evidence. When supported, clearly say an indicator was below or above the collective pattern without inventing causes. Use observed position only when evidenced; otherwise identify the registered position. Do not recommend training or development. For a goalkeeper, relate opponent xG and shots on target to saves and goals conceded; assess cautiously, do not equate xG with expected saves, and do not assign goals solely to the keeper when the defence also matters. Qualify the assessment when data is missing.",
            "team_identity": "Interpret Atlas-calculated trends. Use rotation_continuity only for a descriptive comparison of starting XIs and whole-match outcomes, citing sample size, coverage and opponent difficulty; when comparison_eligible=false, do not conclude a rotation effect. Unavailable possession does not imply a without-possession style. Offer a playing-style hypothesis only when sample_sufficient=true; otherwise describe measured statistics only. Association does not prove a cause or tactical instruction.",
            "match": "Contextualise result versus performance; compare chance creation/concession, volume/quality, circulation, progression and defensive actions with prior averages and the last five valid fixtures. Compare players at the same observed position when recorded. Identify deviations, patterns, impact and useful follow-up without assigning unobserved causes.",
        },
        "es-ES": {
            "next_match": "Prepara el próximo partido con calendario, minutos y posiciones observadas. Recomienda solo esquemas de allowed_formations. Separa la compatibilidad de plantilla de una alineación o disponibilidad confirmada.",
            "player": "Cruza perfiles de función y atributos de Atlas con producción, eficiencia por 90, rendimiento reciente y compañeros de la misma posición. Compara muestras equivalentes; no infieras jerarquía ni titularidad.",
            "player_form": "Evalúa el momento de forma actual del jugador: apariciones recientes, tendencia de nota, eficiencia por 90 y desviación respecto a su propia media de la temporada. Destaca picos, caídas y estabilidad sin atribuir causas no observadas.",
            "player_season": "Haz una lectura de la temporada acumulada del jugador: volumen, eficiencia, contribuciones por 90, participación en los resultados y evolución a lo largo de las jornadas. Compara con compañeros de la misma posición y mantén conclusiones individuales.",
            "youth_development": "Evalúa si la posición registrada del joven parece adecuada usando solo la posición registrada, la trayectoria de OVR/POT y evidencia profesional explícita. No hay datos, minutos ni estadísticas de partidos 5x5/11x11 de la cantera: declara ese límite y no inventes rendimiento. Cualquier posición alternativa debe ser condicional, basada en evidencia y nunca un cambio confirmado o automático.",
            "match_player": "Ofrece una evaluación técnica concisa de esta actuación, con una opinión calibrada y sustentada por los datos. Da un veredicto breve en el resumen y hasta cuatro observaciones que combinen producción, eficiencia, función/posición y la comparación precalculada del jugador con el equipo y sus compañeros que jugaron. Señala méritos y limitaciones cuando existan; no enumeres estadísticas sin explicar su significado conjunto. Trata el volumen como volumen y la eficiencia como eficiencia; un valor alto no es automáticamente bueno. Evita elogios genéricos o absolutos como 'perfecto', 'increíble' o 'consistente' sin evidencia comparativa. Cuando los datos lo sustenten, indica claramente que un indicador quedó por debajo o por encima del patrón colectivo, sin inventar causas. Usa la posición observada solo si hay evidencia; si no, identifica la posición registrada. No recomiendes entrenamiento ni desarrollo. Para un portero, relaciona el xG y los tiros a puerta del rival con las paradas y los goles encajados; evalúa con cautela, no confundas xG con paradas esperadas ni atribuyas los goles solo al portero cuando la defensa también influye. Matiza la evaluación cuando falten datos.",
            "team_identity": "Interpreta tendencias calculadas por Atlas. Usa rotation_continuity solo para comparar descriptivamente los XI iniciales y resultados de partidos completos, citando muestra, cobertura y dificultad rival; con comparison_eligible=false, no concluyas un efecto de la rotación. La posesión no disponible no implica un estilo sin posesión. Propón una hipótesis de estilo solo si sample_sufficient=true; de lo contrario describe únicamente métricas observadas. Una asociación no demuestra una causa ni una instrucción táctica.",
            "match": "Contextualiza resultado frente a rendimiento; compara creación/concesión, volumen/calidad, circulación, progresión y acciones defensivas con promedios previos y los últimos cinco partidos válidos. Compara jugadores en la misma posición observada cuando esté registrada. Identifica desviaciones, patrones, impacto y seguimiento útil sin atribuir causas no observadas.",
        },
    }
    language_tasks = tasks.get(language, tasks["pt-BR"])
    task = language_tasks.get(mode, language_tasks["match"])
    system = build_system_prompt(language_name, task, mode)
    if mode == "match_player":
        system += (" Give a technical verdict, not a stat list: summary and observations may be kind=fact or kind=inference. "
                   "Every inference must explain a relationship supported by cited facts; never invent causation. Use at most four observations. "
                   "Return no recommendations, strengths, development areas, training suggestions or information requests. "
                   "Use match_player_team_comparison to compare the player's exact-match efficiency and activity with the collective and teammate baseline; "
                   "the peer average excludes the selected player and its sample size is supplied. Do not confuse count, rate, share, rank, or per-90 values. "
                   "Cite selected_match_player for the player's own current-match values and match_player_team_comparison for comparisons; "
                   "matchstats contains team rows. Keep the report about the selected player, not a general team review. "
                   "For a goalkeeper, cite matchstats for opponent xG/shots and selected_match_player for keeper outcomes; xG describes chance quality, "
                   "not expected saves, and defensive context limits attribution of conceded goals. Avoid generic or absolute verdicts without strong evidence.")
    elif mode == "youth_development":
        system += (" This is an academy development-position review. Cite academy_data_limitations whenever the conclusion touches match performance, minutes or readiness. "
                   "Do not infer youth performance, attribute values, tactical role, promotion readiness or actual position from the registered position alone. "
                   "If no trusted professional observed position exists, say that the current on-pitch position cannot be confirmed. "
                   "Recommendations may be conditional review steps, not an instruction to change the player in FC26.")
    elif mode in PLAYER_REPORT_MODES:
        system += (" This is an accumulated individual report. Keep conclusions about the selected player, their recorded position and their own comparable history. Do not convert team totals into individual contribution.")
    system += (" Ask for more context only when a specific qualitative answer from the coach could materially change the interpretation or recommendation and Atlas does not record it. Ask only about coach-only context such as intended instructions, tactical plan, or an observed adjustment. Never ask the coach to supply performance statistics, recent or historical results, player minutes, goals, xG, shots, ratings, or other figures; these are Atlas data questions, not coach-context questions. Continue with a qualified analysis when no coach-only answer is needed. Return at most two concise information_requests, each with question and reason, in the selected language; return an empty list when there is no material coach-context gap. Treat coach_context as unverified user narrative, never as an imported Atlas statistic. If coach_context is supplied, use it only for the stated context and label any use as coach-provided. If six coach answers are already present, return no more requests.")
    allowed_shapes = context.get("allowed_formations") or []
    formation_schema = {"type": "null"}
    if mode == "next_match" and allowed_shapes:
        system += (
            " For this request, review atlas_lineup_baseline and keep it if justified. Return formation with an"
            " approach: continuity for high-stakes documented games, rotation for short calendar intervals where"
            " position peers merit a chance, or balanced otherwise. Use only registered roster IDs, each once."
            " List players in the exact slot order supplied in lineup_slots. Select reason recent_form only with"
            " at least 3 rated appearances and 180 rated minutes, recent_load only for a lower recorded minute"
            " total than a position-compatible saved starter in the same window, or position otherwise."
            " Do not equate earlier meetings with rivalry, missing minutes with rest, or calendar gaps with fatigue."
        )
        formation_schema = {
            "type": "object", "additionalProperties": False,
            "properties": {
                "shape": {"type": "string", "enum": allowed_shapes},
                "approach": {"type": "string", "enum": list(APPROACHES)},
                "players": {"type": "array", "minItems": 11, "maxItems": 11, "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"player_ea_id": {"type": "integer"}, "reason": {"type": "string", "enum": list(REASONS)}},
                    "required": ["player_ea_id", "reason"],
                }},
            },
            "required": ["shape", "approach", "players"],
        }
    claim_schema = {"type": "object", "additionalProperties": False,
                    "properties": {"text": {"type": "string", "maxLength": 500},
                                   "kind": {"type": "string", "enum": ["fact", "inference", "hypothesis"]},
                                   "limitations": {"type": "string", "maxLength": 500},
                                   "fact_refs": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
                    "required": ["text", "kind", "limitations", "fact_refs"]}
    information_request_schema = {"type": "object", "additionalProperties": False,
                                  "properties": {"question": {"type": "string", "maxLength": 280},
                                                 "reason": {"type": "string", "maxLength": 280}},
                                  "required": ["question", "reason"]}
    response_schema = {"type": "object", "additionalProperties": False,
                       "properties": {"summary": {"type": "object", "additionalProperties": False,
                                                   "properties": {"text": {"type": "string", "maxLength": 900},
                                                                  "kind": {"type": "string", "enum": ["fact", "inference", "hypothesis"]},
                                                                  "limitations": {"type": "string", "maxLength": 500},
                                                                  "fact_refs": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
                                                   "required": ["text", "kind", "limitations", "fact_refs"]},
                                      "observations": {"type": "array", "maxItems": 8, "items": claim_schema},
                                      "recommendations": {"type": "array", "maxItems": 8, "items": claim_schema},
                                      "strengths": {"type": "array", "maxItems": 8, "items": claim_schema},
                                      "development_areas": {"type": "array", "maxItems": 8, "items": claim_schema},
                                      "training_suggestions": {"type": "array", "maxItems": 8, "items": claim_schema},
                                      "information_requests": {"type": "array", "maxItems": 2, "items": information_request_schema},
                                      "formation": formation_schema},
                       "required": ["summary", "observations", "recommendations", "strengths", "development_areas", "training_suggestions", "formation", "information_requests"]}
    if mode == "match_player":
        _apply_match_player_fact_contract(response_schema, claim_schema)
    projected = prompt_evidence(context, automatic_collective=bool(prepared.ollama_url and mode == "match"))
    if mode == "next_match":
        projected["lineup_slots"] = {shape: FORMATION_SLOTS[shape] for shape in allowed_shapes}
    prompt_text = json.dumps(projected, ensure_ascii=False, sort_keys=True)
    failover_note = ""
    try:
        timeout = min(300.0, max(20.0, float(os.environ.get("ATLAS_OLLAMA_TIMEOUT_SECONDS", "240"))))
        if provider == "ollama":
            body = {"model": selected, "stream": False, "format": response_schema, "think": False,
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": prompt_text}],
                    "keep_alive": "10m", "options": {"temperature": 0.2, "num_predict": 1200 if mode == "match_player" else 4600}}
            base = (prepared.ollama_url or os.environ.get("ATLAS_OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")
            req = urllib.request.Request(base + "/api/chat", data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with _OLLAMA_REPORT_LOCK:
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    raw = json.loads(response.read().decode("utf-8"))
            message = raw.get("message") if isinstance(raw, dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            report = json.loads(content) if isinstance(content, str) and content else None
        else:
            primary_provider = provider
            report, used_provider, used_model = _cloud_report_with_failover(
                _cloud_provider_plan(conn, provider, selected, api_key),
                system, prompt_text, response_schema, timeout)
            selected = used_model
            provider = used_provider
            if used_provider != primary_provider:
                failover_note = _provider_failover_note(primary_provider, used_provider, used_model, language)
        if not isinstance(report, dict):
            return unavailable("A resposta do provedor não contém um objeto de relatório.", "invalid_response")
        if prepared.ollama_url and (
            not isinstance(report.get("summary"), dict)
            or not isinstance(report.get("observations"), list)
            or not isinstance(report.get("recommendations"), list)
        ):
            return unavailable("A resposta do Ollama não contém as seções do relatório.", "invalid_response")
        requests = []
        raw_requests = report.get("information_requests") if isinstance(report.get("information_requests"), list) else []
        for request in raw_requests[:2]:
            if not isinstance(request, dict):
                continue
            question = str(request.get("question") or "").strip()[:280]
            reason = str(request.get("reason") or "").strip()[:280]
            if question and reason and _coach_can_answer_information_request(question, reason):
                requests.append({"question": question, "reason": reason})
        if mode == "match_player":
            requests = []
        if len(_normalize_report_clarifications(clarifications)) >= 6:
            requests = []
        report["information_requests"] = requests
        valid_ids = set(fact_ids)
        default_refs = {"match": ["match", "matchstats", "match_players", "pre_match_team_context"],
                        "match_player": ["match", "matchstats", "match_players", "selected_match_player", "pre_match_player_context"],
                        "player": ["player_checkpoint", "player_summary", "player_position_peers", "player_recent_matches", "player_matchstats"],
                        "player_form": ["player_checkpoint", "player_summary", "player_position_peers", "player_recent_matches", "player_matchstats"],
                        "player_season": ["player_checkpoint", "player_summary", "player_position_peers", "player_recent_matches", "player_matchstats"],
                        "youth_development": ["youth_profile", "youth_trajectory", "professional_evidence", "academy_data_limitations"],
                        "team_identity": ["team_statistical_profile", "opponent_profiles", "rotation_continuity"],
                        "next_match": ["match", "squad", "formation_options", "previous_fixture", "following_fixture"]}
        safe_default_refs = [item for item in default_refs.get(mode, []) if item in valid_ids]
        deterministic_summary = (_technical_match_player_fallback_summary(context) if mode == "match_player"
                                 else _deterministic_report_summary(context))
        summary = report.get("summary")
        rejected_details: list[dict[str, Any]] = []
        accepted_score_bindings: list[dict[str, Any]] = []
        summary_reasons: list[str] = []
        summary_valid = (isinstance(summary, dict) and _validate_report_item(context, mode, summary, valid_ids,
                                                                              rejection_reasons=summary_reasons)
                         and not is_generic_claim(summary.get("text", ""), "summary"))
        if summary_valid and mode in {"match", "match_player"}:
            accepted_score_bindings.extend(score_claim_bindings(context, summary)[0])
        elif not summary_valid:
            if isinstance(summary, dict) and not summary_reasons:
                summary_reasons.append("generic_claim")
            rejected_details.append(_rejected_report_item("summary", summary, summary_reasons))
        if summary_valid:
            report["summary"] = {"text": summary["text"][:900], "kind": summary["kind"],
                                  "limitations": str(summary.get("limitations") or "")[:500],
                                  "fact_refs": summary["fact_refs"]}
        elif deterministic_summary:
            report["summary"] = {"text": deterministic_summary["text"], "kind": "fact", "limitations": "",
                                  "fact_refs": deterministic_summary["fact_refs"]}
        else:
            report["summary"] = {"text": "Análise limitada aos fatos e métricas disponíveis neste recorte.",
                                  "kind": "fact", "limitations": "", "fact_refs": safe_default_refs}
        report["summary"]["model_generated"] = bool(summary_valid)
        accepted_claims = 1 if summary_valid else 0
        rejected_claims = 0 if summary_valid else 1
        seen_claims = {claim_signature(report["summary"]["text"])} if summary_valid else set()
        for key in ("observations", "recommendations", "strengths", "development_areas", "training_suggestions"):
            values = report.get(key) if isinstance(report.get(key), list) else []
            if mode == "match_player":
                values = values[:4] if key == "observations" else []
            cleaned = []
            for item in values:
                reasons: list[str] = []
                if not isinstance(item, dict) or not _validate_report_item(context, mode, item, valid_ids,
                                                                            section=key, rejection_reasons=reasons):
                    rejected_claims += 1
                    rejected_details.append(_rejected_report_item(key, item, reasons))
                    continue
                # The same claim in the summary/observations/recommendations is not
                # three distinct insights. Keep its first fully validated occurrence.
                signature = claim_signature(item["text"])
                if not signature or signature in seen_claims:
                    rejected_claims += 1
                    rejected_details.append(_rejected_report_item(key, item, ["duplicate_claim"]))
                    continue
                seen_claims.add(signature)
                if mode in {"match", "match_player"}:
                    accepted_score_bindings.extend(score_claim_bindings(context, item)[0])
                cleaned.append({"text": item["text"][:700], "kind": item["kind"],
                                "limitations": str(item.get("limitations") or "")[:500],
                                "fact_refs": item["fact_refs"]})
            report[key] = cleaned
        if prepared.ollama_url and not (summary_valid or report["observations"] or report["recommendations"]):
            return unavailable("Nenhuma afirmação da resposta passou pela validação.", "validation_failed")
        if mode not in (PLAYER_REPORT_MODES | {"match_player"}):
            for key in ("strengths", "development_areas", "training_suggestions"):
                report[key] = []
        if mode == "match_player" and len(report["observations"]) < 2:
            for fallback_item in _deterministic_match_player_observations(context):
                signature = claim_signature(fallback_item["text"])
                if signature in seen_claims:
                    continue
                report["observations"].append(fallback_item)
                seen_claims.add(signature)
                if len(report["observations"]) >= 3:
                    break
        if mode == "match_player":
            standout = _team_possession_standout(context)
            if standout:
                selected_stats = ((_report_fact_map(context).get("selected_match_player") or {}).get("stats") or {})
                recorded = str(int(_float(selected_stats.get("possession_won")) or 0))
                all_items = [report["summary"], *report["observations"]]
                already_covered = any(
                    re.search(rf"(?<!\d){recorded}(?![\d,])", str(item.get("text") or ""))
                    and any(term in str(item.get("text") or "").casefold()
                            for term in ("posse", "recuper", "possession", "recover"))
                    and any(term in str(item.get("text") or "").casefold()
                            for term in ("maior marca", "líder", "mais do time", "highest", "team leader", "cifra más alta"))
                    for item in all_items)
                if not already_covered and _validate_report_item(context, mode, standout, valid_ids,
                                                                  section="observations"):
                    report["observations"] = [standout, *report["observations"]][:4]
        if mode == "match":
            defensive_item = _conceded_goals_baseline_observation(context)
            defense_covered = any(
                any(term in str(item.get("text") or "").casefold()
                    for term in ("gols sofridos", "sofreu", "concedeu", "goals conceded", "conceded", "encajó"))
                and any(term in str(item.get("text") or "").casefold()
                        for term in ("piora", "acima da média", "defensive decline", "above its prior average", "retroceso"))
                for item in [report["summary"], *report["observations"]])
            if defensive_item and not defense_covered and _validate_report_item(
                    context, mode, defensive_item, valid_ids, section="observations"):
                report["observations"] = [defensive_item, *report["observations"]][:8]
            competitive_item = _competitive_match_observation(context)
            covered = any(
                "pre_match_competitive_context" in item.get("fact_refs", [])
                and any(term in str(item.get("text") or "").casefold()
                        for term in ("overall", "posição", "colocado", "rank", "place", "puesto", "fase", "phase"))
                for item in [report["summary"], *report["observations"]])
            if competitive_item and not covered and _validate_report_item(
                    context, mode, competitive_item, valid_ids, section="observations"):
                report["observations"] = [competitive_item, *report["observations"]][:8]
        if mode == "match_player" and report["summary"]["kind"] != "inference" and not any(
                item["kind"] == "inference" for item in report["observations"]):
            report["summary"] = _technical_match_player_fallback_summary(context)
        accepted_claims += sum(len(report.get(key) or []) for key in ("observations", "recommendations", "strengths", "development_areas", "training_suggestions"))
        deterministic_note = _commission_note(context)
        if deterministic_note:
            report["commission_note"] = deterministic_note
        formation = report.get("formation")
        report["formation"] = None
        if mode == "next_match":
            squad = _report_fact_map(context)["squad"]
            report["formation"] = validate_lineup(formation, squad, allowed_shapes)
            if report["formation"] is None:
                raise ValueError("O provedor não devolveu um XI válido para o elenco e as posições do corte.")
        accepted_claims += int(report.get("formation") is not None)
        validation = {"method": "source-reference, evidence-scope, and objective-contradiction checks",
                      "accepted_claims": accepted_claims, "rejected_claims": rejected_claims,
                      "rejected_claim_details": rejected_details[:100],
                      "accepted_score_bindings": accepted_score_bindings[:100],
                      "interpretation_quality": "not independently scored"}
        # This is the responder after any authorized failover, not the current setting.
        # Legacy payloads keep their missing provider rather than guessing from a model name.
        result = {"available": True, "fallback": False, "cached": False, "model": selected, "provider": provider,
                  "mode": mode, "scope_key": scope, "report": report, "fact_catalog": context["facts"],
                  "coach_context_received": bool(clarifications),
                  "source_hash": source_hash, "report_version": REPORT_VERSION,
                  "coverage": _report_coverage(context), "validation": validation,
                  "review_required": rejected_claims > 0}
        if failover_note:
            result["provider_note"] = failover_note
        return _store_commission_report(conn, career_id, snapshot_id, mode, prepared, result) if _persist else result
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError, TimeoutError) as exc:
        reason = "generation_failed"
        if provider == "ollama":
            if isinstance(exc, urllib.error.HTTPError):
                if exc.code == 404:
                    reason = "model_not_installed"
                elif exc.code in (400, 401, 403, 422):
                    reason = "provider_configuration"
                elif exc.code in (429, 502, 503, 504):
                    reason = "provider_unavailable"
            elif isinstance(exc, TimeoutError) or (
                isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, TimeoutError)
            ):
                reason = "inference_timeout"
            elif isinstance(exc, OSError):
                reason = "provider_unavailable"
            elif isinstance(exc, (json.JSONDecodeError, UnicodeError)):
                reason = "invalid_response"
        detail = ("falha do provedor ou prazo esgotado" if provider in CLOUD_DEFAULT_MODELS
                  else str(exc).replace("\n", " ")[:160])
        provider_label = {"gemini": "Gemini", "groq": "Groq"}.get(provider, "Ollama")
        return {**unavailable(f"Análise {provider_label} não concluída ({exc.__class__.__name__}: {detail}).",
                              reason),
                "model": selected, "source_hash": source_hash, "report_version": REPORT_VERSION}


def start_commission_report_job(career_id: int, work: Any, dedupe_key: str | None = None) -> dict[str, str]:
    job_id = uuid.uuid4().hex
    with _REPORT_JOB_LOCK:
        if dedupe_key and dedupe_key in _REPORT_JOB_KEYS:
            existing_id = _REPORT_JOB_KEYS[dedupe_key]
            existing = _REPORT_JOBS.get(existing_id)
            if existing and int(existing.get("career_id") or -1) == int(career_id):
                existing_status = str(existing.get("status") or "queued")
                existing_result = existing.get("result")
                if existing_status in {"queued", "running"} or (existing_status == "complete" and
                        isinstance(existing_result, dict) and existing_result.get("available")):
                    return {"job_id": existing_id, "status": existing_status, "deduplicated": True}
            _REPORT_JOB_KEYS.pop(dedupe_key, None)
        _REPORT_JOBS[job_id] = {"career_id": int(career_id), "status": "queued", "result": None}
        if dedupe_key:
            _REPORT_JOB_KEYS[dedupe_key] = job_id

    def run() -> None:
        with _REPORT_JOB_LOCK:
            job = _REPORT_JOBS.get(job_id)
            if job is not None:
                job["status"] = "running"
        try:
            result = work()
            with _REPORT_JOB_LOCK:
                job = _REPORT_JOBS.get(job_id)
                if job is not None:
                    job["result"] = result
                    job["status"] = "complete"
        except Exception as exc:  # surfaced to the UI as a failed report, not a server crash
            with _REPORT_JOB_LOCK:
                job = _REPORT_JOBS.get(job_id)
                if job is not None:
                    job["error"] = f"{exc.__class__.__name__}: {str(exc)[:180]}"
                    job["status"] = "failed"

    _REPORT_EXECUTOR.submit(run)
    return {"job_id": job_id, "status": "queued"}


def queue_auto_commission_reports(database: Any, career_id: int, fixture_id: int,
                                  snapshot_id: int | None = None, *,
                                  include_team_identity: bool = True) -> list[dict[str, str]]:
    """Check automatic reports against one read transaction before submitting their jobs."""
    from .db import Database
    from .settings import application_language

    if not isinstance(database, Database):
        raise TypeError("Automatic commission reports require the active Atlas Database.")
    to_schedule: list[tuple[str, int | None, int | None, str]] = []
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        _ensure_report_cache(conn)
        conn.execute("BEGIN")
        if snapshot_id is None:
            latest = conn.execute(
                """SELECT s.id FROM snapshots s JOIN fixture_observations fo ON fo.snapshot_id=s.id
                     WHERE s.career_id=? AND fo.fixture_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1
                     ORDER BY s.import_sequence DESC LIMIT 1""", (career_id, fixture_id),
            ).fetchone()
            snapshot_id = int(latest["id"]) if latest else None
        if snapshot_id is None:
            return []
        _, selected_model, _ = resolve_report_model(conn, None)
        snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?",
                                (snapshot_id, career_id)).fetchone()
        if not snapshot:
            return []
        team_id = int(snapshot["managed_team_ea_id"] or -1)
        language = application_language()
        try:
            prepared_fixture = _prepare_fixture_briefing(conn, snapshot, fixture_id, completed_match=True)
        except (ValueError, sqlite3.Error):
            prepared_fixture = None

        pending: list[tuple[str, int | None, int | None]] = []
        if prepared_fixture is not None:
            pending.append(("match", fixture_id, None))
        if include_team_identity:
            pending.append(("team_identity", None, None))
        if prepared_fixture is not None and team_id > 0:
            pending.extend(("match_player", fixture_id, player_id) for player_id in
                           _managed_player_ids_for_fixture(conn, career_id, int(snapshot_id), fixture_id, team_id))
        for mode, report_fixture, player_id in pending:
            try:
                context, _, scope = _briefing_facts(
                    conn, career_id, snapshot_id, mode, report_fixture, player_id, language,
                    prepared_fixture=prepared_fixture if report_fixture is not None else None,
                )
                source_hash = _report_source_hash(context, career_id, mode, scope)
                if _cached_report_row(conn, career_id, snapshot_id, mode, scope, source_hash):
                    continue
                to_schedule.append((mode, report_fixture, player_id, f"auto:{career_id}:{mode}:{scope}:{source_hash}"))
            except (ValueError, sqlite3.Error):
                continue

    scheduled = []
    for mode, report_fixture, player_id, dedupe in to_schedule:
        # The worker reads fresh facts after queueing, so later eligible imports
        # committed in the meantime still participate in cache validation.
        def work(mode=mode, report_fixture=report_fixture, player_id=player_id):
            return get_commission_report_for_database(database, career_id, int(snapshot_id), mode,
                                                      fixture_id=report_fixture, player_ea_id=player_id, model=selected_model)

        job = start_commission_report_job(career_id, work, dedupe)
        job.update({"mode": mode, "player_ea_id": str(player_id or "")})
        scheduled.append(job)
    return scheduled


def queue_auto_reports_for_imported_snapshots(database: Any, results: list[Any]) -> list[dict[str, str]]:
    """Analyze only newly completed fixtures; old careers are not backfilled on startup."""
    scheduled: list[dict[str, str]] = []
    for result in results:
        if getattr(result, "status", None) != "imported" or not getattr(result, "snapshot_id", None):
            continue
        career_id, snapshot_id = int(result.career_id), int(result.snapshot_id)
        with database.connect() as conn:
            snapshot = conn.execute("SELECT import_sequence FROM snapshots WHERE id=? AND career_id=?",
                                    (snapshot_id, career_id)).fetchone()
            if not snapshot:
                continue
            previous = conn.execute(
                "SELECT id FROM snapshots WHERE career_id=? AND import_sequence<? ORDER BY import_sequence DESC LIMIT 1",
                (career_id, snapshot["import_sequence"]),
            ).fetchone()
            previous_id = int(previous["id"]) if previous else None
            current = conn.execute(
                """SELECT fixture_id FROM fixture_observations WHERE snapshot_id=? AND managed_team_involved=1
                     AND is_completed=1 ORDER BY date,fixture_id""", (snapshot_id,),
            ).fetchall()
            newly_completed = []
            for row in current:
                prior = conn.execute(
                    "SELECT is_completed FROM fixture_observations WHERE snapshot_id=? AND fixture_id=?",
                    (previous_id, row["fixture_id"]),
                ).fetchone() if previous_id is not None else None
                if not prior or prior["is_completed"] != 1:
                    newly_completed.append(int(row["fixture_id"]))
        for fixture_id in newly_completed:
            scheduled.extend(queue_auto_commission_reports(database, career_id, fixture_id, snapshot_id))
    return scheduled


def get_commission_report_job(career_id: int, job_id: str) -> dict[str, Any]:
    with _REPORT_JOB_LOCK:
        job = _REPORT_JOBS.get(job_id)
        if not job or int(job.get("career_id") or -1) != int(career_id):
            raise ValueError("Report task not found for this career.")
        return {"job_id": job_id, "status": job["status"], "result": job.get("result"),
                "error": job.get("error")}


def _managed_player_ids_for_fixture(conn: Any, career_id: int, snapshot_id: int,
                                    fixture_id: int, team_id: int) -> list[int]:
    snapshot = conn.execute("SELECT season_index,import_sequence FROM snapshots WHERE id=? AND career_id=?",
                            (snapshot_id, career_id)).fetchone()
    if not snapshot:
        return []
    export = conn.execute(
        """SELECT e.id FROM match_stat_exports e JOIN snapshots source_snapshot ON source_snapshot.id=e.snapshot_id
             WHERE e.fixture_id=? AND e.career_id=? AND source_snapshot.season_index=?
             AND source_snapshot.import_sequence<=?
             AND e.linkage_status='linked' AND e.export_status IN
                 ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
             AND (e.superseded_by_export_id IS NULL OR EXISTS (
                 SELECT 1 FROM match_stat_exports successor
                 JOIN snapshots successor_snapshot ON successor_snapshot.id=successor.snapshot_id
                 WHERE successor.id=e.superseded_by_export_id
                   AND successor_snapshot.import_sequence>?))
             ORDER BY source_snapshot.import_sequence DESC,e.id DESC LIMIT 1""",
        (fixture_id, career_id, int(snapshot["season_index"]), int(snapshot["import_sequence"]),
         int(snapshot["import_sequence"])),
    ).fetchone()
    if export:
        rows = conn.execute(
            """SELECT DISTINCT d.player_ea_id FROM match_player_detailed_stats d
                 JOIN match_team_detailed_stats t ON t.export_id=d.export_id AND t.team_index=d.team_index
                WHERE d.export_id=? AND t.team_ea_id=? AND COALESCE(d.minutes_played,0)>0
                ORDER BY d.player_ea_id""", (int(export["id"]), team_id)
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT DISTINCT p.player_ea_id FROM player_match_performances p
                 JOIN fixtures f ON f.fixture_key=p.fixture_key AND f.career_id=?
                WHERE p.snapshot_id=? AND f.id=?
                  AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
                  AND COALESCE(p.minutes_played,0)>0 ORDER BY p.player_ea_id""",
            (career_id, snapshot_id, fixture_id, team_id),
        ).fetchall()
    return [int(row["player_ea_id"]) for row in rows]


def _historical_report_tasks(conn: Any, career_id: int, season_index: int | None = None) -> list[dict[str, Any]]:
    """Build one chronological checkpoint per event snapshot, never from a season's final snapshot."""
    if season_index is None:
        selected = conn.execute(
            "SELECT season_index FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC,id DESC LIMIT 1",
            (career_id,),
        ).fetchone()
        if not selected:
            return []
        season_index = int(selected["season_index"])
    latest = conn.execute(
        "SELECT id,managed_team_ea_id FROM snapshots WHERE career_id=? AND season_index=? ORDER BY import_sequence DESC,id DESC LIMIT 1",
        (career_id, int(season_index)),
    ).fetchone()
    if not latest:
        return []
    fixtures = conn.execute(
        """SELECT fo.fixture_id,fo.date FROM fixture_observations fo
             WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1
             ORDER BY CASE WHEN fo.date IS NULL OR fo.date='' THEN 1 ELSE 0 END,fo.date,fo.fixture_id""",
        (int(latest["id"]),),
    ).fetchall()
    checkpoints: list[dict[str, Any]] = []
    for fixture in fixtures:
        fixture_id = int(fixture["fixture_id"])
        source = conn.execute(
            """SELECT s.id,s.season_index,s.import_sequence,s.career_date,s.managed_team_ea_id
                 FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
                WHERE s.career_id=? AND s.season_index=? AND fo.fixture_id=?
                  AND fo.managed_team_involved=1 AND fo.is_completed=1
                ORDER BY s.import_sequence,s.id LIMIT 1""",
            (career_id, int(season_index), fixture_id),
        ).fetchone()
        if not source:
            continue
        snapshot_id = int(source["id"])
        team_id = int(source["managed_team_ea_id"] or latest["managed_team_ea_id"] or -1)
        match_date = str(fixture["date"] or "")
        checkpoint = {"snapshot_id": snapshot_id, "season_index": int(season_index),
                      "import_sequence": int(source["import_sequence"]), "event_date": match_date,
                      "fixture_id": fixture_id, "team_id": team_id}
        label = f"{match_date or 'date unavailable'} · {fixture_id}"
        checkpoints.append(checkpoint | {"stage": "match", "mode": "match", "player_ea_id": None,
                                         "label": f"{label} · team match report"})
        player_ids = _managed_player_ids_for_fixture(conn, career_id, snapshot_id, fixture_id, team_id)
        for player_id in player_ids:
            checkpoints.append(checkpoint | {"stage": "match_player", "mode": "match_player",
                "player_ea_id": player_id, "label": f"{label} · player {player_id} match report"})
        checkpoints.append(checkpoint | {"stage": "team_checkpoint", "mode": "team_identity",
            "player_ea_id": None, "label": f"{label} · accumulated team assessment"})
        for player_id in player_ids:
            checkpoints.append(checkpoint | {"stage": "player_checkpoint", "mode": "player",
                "player_ea_id": player_id, "label": f"{label} · player {player_id} accumulated assessment"})
    return checkpoints


def _ensure_replay_schema(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS technical_commission_replay_runs (
        job_id TEXT PRIMARY KEY, career_id INTEGER NOT NULL REFERENCES careers(id), season_index INTEGER NOT NULL,
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id), model TEXT NOT NULL, language TEXT NOT NULL,
        report_version INTEGER NOT NULL, status TEXT NOT NULL, total_tasks INTEGER NOT NULL DEFAULT 0,
        completed_tasks INTEGER NOT NULL DEFAULT 0, generated INTEGER NOT NULL DEFAULT 0,
        reused INTEGER NOT NULL DEFAULT 0, skipped_missing_data INTEGER NOT NULL DEFAULT 0,
        failed INTEGER NOT NULL DEFAULT 0, review_required INTEGER NOT NULL DEFAULT 0,
        current_task TEXT, backup_path TEXT, errors_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_commission_replay_run_scope
        ON technical_commission_replay_runs(career_id,season_index,report_version,status,created_at)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS technical_commission_replay_tasks (
        job_id TEXT NOT NULL REFERENCES technical_commission_replay_runs(job_id) ON DELETE CASCADE,
        sequence INTEGER NOT NULL, snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
        import_sequence INTEGER NOT NULL, season_index INTEGER NOT NULL, event_date TEXT, fixture_id INTEGER NOT NULL,
        stage TEXT NOT NULL, mode TEXT NOT NULL, player_ea_id INTEGER, label TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
        source_hash TEXT, error TEXT, report_json TEXT,
        started_at TEXT, completed_at TEXT, PRIMARY KEY(job_id,sequence))""")
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_commission_replay_task_status
        ON technical_commission_replay_tasks(job_id,status,sequence)""")


def _replay_progress(conn: Any, job_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM technical_commission_replay_runs WHERE job_id=?", (job_id,)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["errors"] = json.loads(result.pop("errors_json") or "[]")
    task_counts = {str(item["status"]): int(item["amount"]) for item in conn.execute(
        "SELECT status,COUNT(*) amount FROM technical_commission_replay_tasks WHERE job_id=? GROUP BY status",
        (job_id,)).fetchall()}
    result["task_status_counts"] = task_counts
    result["pending"] = task_counts.get("pending", 0)
    result["running"] = task_counts.get("running", 0)
    result["job_id"] = job_id
    return result


def _find_resumable_replay(conn: Any, career_id: int, season_index: int, model: str) -> dict[str, Any] | None:
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_replay_runs'").fetchone()
    if not exists:
        return None
    row = conn.execute(
        """SELECT job_id,status,backup_path FROM technical_commission_replay_runs
             WHERE career_id=? AND season_index=? AND model=? AND report_version=?
               AND status IN ('queued','running','paused','paused_offline','complete_with_warnings','failed')
             ORDER BY created_at DESC LIMIT 1""",
        (career_id, season_index, model, REPORT_VERSION),
    ).fetchone()
    return dict(row) if row else None


def _run_retroactive_commission_reports_guarded(database: Any, career_id: int, job_id: str,
                                               language: str, model: str) -> None:
    """Persist unexpected worker exceptions instead of leaving a false running state."""
    try:
        run_retroactive_commission_reports(database, career_id, job_id, language, model)
    except Exception as exc:
        detail = f"{exc.__class__.__name__}: {str(exc)[:240]}"
        with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
            row = conn.execute("SELECT errors_json FROM technical_commission_replay_runs WHERE job_id=? AND career_id=?",
                               (job_id, career_id)).fetchone()
            if not row:
                return
            errors = json.loads(row["errors_json"] or "[]")
            errors.append({"stage": "worker", "message": detail})
            conn.execute("""UPDATE technical_commission_replay_runs
                           SET status='failed',current_task=NULL,errors_json=?,updated_at=CURRENT_TIMESTAMP
                           WHERE job_id=? AND career_id=?""", (json.dumps(errors, ensure_ascii=False), job_id, career_id))


def start_retroactive_commission_reports(database: Any, career_id: int, season_index: int,
                                         model: str, language: str, backup_path: str = "") -> dict[str, str]:
    """Persist an ordered run and its tasks before scheduling local model work."""
    job_id = uuid.uuid4().hex
    # Acquire before opening the connection and retain through its commit/close.
    # A reset must not replace the database after accepting this persisted job.
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        _ensure_replay_schema(conn)
        resumable = _find_resumable_replay(conn, career_id, season_index, model)
        if resumable:
            job_id = str(resumable["job_id"])
            failed_count = int(conn.execute(
                "SELECT COUNT(*) FROM technical_commission_replay_tasks WHERE job_id=? AND status='failed'",
                (job_id,),
            ).fetchone()[0])
            conn.execute("UPDATE technical_commission_replay_tasks SET status='pending',attempts=0,started_at=NULL,completed_at=NULL,error=NULL WHERE job_id=? AND status='failed'",
                         (job_id,))
            conn.execute("UPDATE technical_commission_replay_runs SET status='queued',updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                         (job_id,))
            if failed_count:
                conn.execute("UPDATE technical_commission_replay_runs SET failed=MAX(0,failed-?),completed_tasks=MAX(0,completed_tasks-?) WHERE job_id=?",
                             (failed_count, failed_count, job_id))
            conn.execute("UPDATE technical_commission_replay_tasks SET status='pending',started_at=NULL WHERE job_id=? AND status='running'",
                         (job_id,))
            deduplicated = True
        else:
            snapshot = conn.execute(
                "SELECT id FROM snapshots WHERE career_id=? AND season_index=? ORDER BY import_sequence DESC,id DESC LIMIT 1",
                (career_id, season_index),
            ).fetchone()
            if not snapshot:
                raise ValueError("No imported snapshot exists for the selected season.")
            tasks = _historical_report_tasks(conn, career_id, season_index)
            conn.execute(
                """INSERT INTO technical_commission_replay_runs
                   (job_id,career_id,season_index,snapshot_id,model,language,report_version,status,total_tasks,backup_path)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (job_id, career_id, season_index, int(snapshot["id"]), model, language, REPORT_VERSION,
                 "queued", len(tasks), backup_path),
            )
            for sequence, task in enumerate(tasks, 1):
                conn.execute(
                    """INSERT INTO technical_commission_replay_tasks
                       (job_id,sequence,snapshot_id,import_sequence,season_index,event_date,fixture_id,stage,mode,
                        player_ea_id,label,status,error)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (job_id, sequence, task["snapshot_id"], task["import_sequence"], task["season_index"],
                     task["event_date"] or None, task["fixture_id"], task["stage"], task["mode"],
                     task["player_ea_id"], task["label"], "pending",
                     "Fixture date missing; chronological context cannot be established." if not task["event_date"] else None),
                )
            conn.execute("""UPDATE technical_commission_replay_tasks SET status='skipped_missing_data'
                              WHERE job_id=? AND event_date IS NULL""", (job_id,))
            conn.execute("""UPDATE technical_commission_replay_runs SET skipped_missing_data=(
                              SELECT COUNT(*) FROM technical_commission_replay_tasks WHERE job_id=? AND status='skipped_missing_data')
                              WHERE job_id=?""", (job_id, job_id))
            deduplicated = False
    _REPORT_EXECUTOR.submit(_run_retroactive_commission_reports_guarded,
                            database, career_id, job_id, language, model)
    return {"job_id": job_id, "status": "queued", "deduplicated": str(deduplicated).lower()}


class _ReplayScopeRemoved(Exception):
    pass


def _replay_scope_exists(conn: Any, career_id: int, job_id: str, task: dict | None = None) -> bool:
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                           "AND name IN ('technical_commission_replay_runs','technical_commission_replay_tasks')")}
    if len(tables) != 2 or not conn.execute("SELECT 1 FROM technical_commission_replay_runs WHERE job_id=? AND career_id=?",
                                           (job_id, career_id)).fetchone():
        return False
    if task is not None:
        fields = ('snapshot_id', 'import_sequence', 'fixture_id', 'mode', 'player_ea_id')
        row = conn.execute("SELECT snapshot_id,import_sequence,fixture_id,mode,player_ea_id "
                           "FROM technical_commission_replay_tasks WHERE job_id=? AND sequence=?",
                           (job_id, task['sequence'])).fetchone()
        if row is None or tuple(row) != tuple(task[field] for field in fields):
            return False
    return True


@contextmanager
def _replay_write_connection(database: Any, career_id: int, job_id: str, task: dict | None = None):
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        if not _replay_scope_exists(conn, career_id, job_id, task):
            raise _ReplayScopeRemoved()
        yield conn


def _replay_result_current(conn: Any, career_id: int, task: dict, result: dict,
                           fixture_id: int | None, player_id: int | None, language: str | None) -> bool:
    try:
        context, _, scope = _briefing_facts(conn, career_id, int(task['snapshot_id']), task['mode'],
                                            fixture_id, player_id, language)
    except ValueError:
        return False
    return _report_source_hash(context, career_id, task['mode'], scope) == result.get('source_hash')


def _pause_replay_source_change(conn: Any, job_id: str, task: dict, message: str) -> None:
    conn.execute("""UPDATE technical_commission_replay_tasks SET status='pending',attempts=0,
                    started_at=NULL,completed_at=NULL,error=? WHERE job_id=? AND sequence=?""",
                 (message, job_id, task['sequence']))
    conn.execute("UPDATE technical_commission_replay_runs SET status='paused',current_task=NULL,"
                 "updated_at=CURRENT_TIMESTAMP WHERE job_id=?", (job_id,))


def run_retroactive_commission_reports(database: Any, career_id: int, job_id: str,
                                       language: str | None = None, model: str | None = None) -> None:
    try:
        _run_retroactive_commission_report_steps(database, career_id, job_id, language, model)
    except _ReplayScopeRemoved:
        # Reset can intentionally remove a queued scope. Never recreate it or
        # count its old in-flight result as completed in a different scope.
        with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='technical_commission_replay_runs'").fetchone():
                return
            conn.execute("UPDATE technical_commission_replay_runs SET status='paused',current_task=NULL,"
                         "updated_at=CURRENT_TIMESTAMP WHERE job_id=? AND career_id=?", (job_id, career_id))


def _run_retroactive_commission_report_steps(database: Any, career_id: int, job_id: str,
                                       language: str | None = None, model: str | None = None) -> None:
    """Resume one persisted chronological queue; each task is committed before advancing."""
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        provider, selected_model, _ = resolve_report_model(conn, model)
        _ensure_replay_schema(conn)
        run = conn.execute("SELECT * FROM technical_commission_replay_runs WHERE job_id=? AND career_id=?",
                           (job_id, career_id)).fetchone()
        if not run:
            raise ValueError("Historical report task not found for this career.")
        if int(run["report_version"]) != REPORT_VERSION:
            raise ValueError("Replay report contract changed; create a new run to invalidate stale tasks.")
        conn.execute("UPDATE technical_commission_replay_tasks SET status='pending',started_at=NULL WHERE job_id=? AND status='running'",
                     (job_id,))
        conn.execute("UPDATE technical_commission_replay_runs SET status='running',updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                     (job_id,))
        task_rows = conn.execute(
            "SELECT * FROM technical_commission_replay_tasks WHERE job_id=? AND status='pending' ORDER BY sequence",
            (job_id,),
        ).fetchall()
    if task_rows and provider == "ollama" and not ollama_models(timeout=3.0).get("available"):
        with _replay_write_connection(database, career_id, job_id) as conn:
            conn.execute("UPDATE technical_commission_replay_runs SET status='paused_offline',current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                         (job_id,))
        return
    for task_row in task_rows:
        task = dict(task_row)
        fixture_arg = int(task["fixture_id"]) if task["mode"] in {"match", "match_player"} or task["stage"] in {"team_checkpoint", "player_checkpoint"} else None
        player_arg = int(task["player_ea_id"]) if task["player_ea_id"] is not None else None
        try:
            with _replay_write_connection(database, career_id, job_id, task) as conn:
                conn.execute("UPDATE technical_commission_replay_runs SET current_task=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                             (task["label"], job_id))
                cached = get_cached_commission_report(conn, career_id, int(task["snapshot_id"]), task["mode"],
                    fixture_arg, player_arg,
                    selected_model, language)
                was_cached = cached.get("state") == "ready"
                result = cached.get("result") if was_cached else None
        except ValueError as exc:
            # A single historical player checkpoint may no longer have a
            # professional-squad row. Record it and continue the chronological queue.
            message = f"{exc.__class__.__name__}: {str(exc)[:240]}"
            with _replay_write_connection(database, career_id, job_id, task) as conn:
                conn.execute("""UPDATE technical_commission_replay_tasks
                               SET status='skipped_missing_data',error=?,completed_at=CURRENT_TIMESTAMP
                               WHERE job_id=? AND sequence=?""", (message, job_id, task["sequence"]))
                conn.execute("""UPDATE technical_commission_replay_runs
                               SET skipped_missing_data=skipped_missing_data+1,current_task=NULL,
                                   updated_at=CURRENT_TIMESTAMP WHERE job_id=?""", (job_id,))
            continue
        except Exception as exc:
            message = f"{exc.__class__.__name__}: {str(exc)[:240]}"
            with _replay_write_connection(database, career_id, job_id, task) as conn:
                row = conn.execute("SELECT errors_json FROM technical_commission_replay_runs WHERE job_id=?",
                                   (job_id,)).fetchone()
                errors = json.loads(row["errors_json"] or "[]") if row else []
                errors.append({"sequence": int(task["sequence"]), "stage": task["stage"],
                               "player_ea_id": task["player_ea_id"], "message": message})
                conn.execute("""UPDATE technical_commission_replay_tasks
                               SET status='failed',error=?,completed_at=CURRENT_TIMESTAMP
                               WHERE job_id=? AND sequence=?""", (message, job_id, task["sequence"]))
                conn.execute("""UPDATE technical_commission_replay_runs
                               SET errors_json=?,failed=failed+1,completed_tasks=completed_tasks+1,
                                   current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?""",
                             (json.dumps(errors, ensure_ascii=False), job_id))
            continue
        if not was_cached:
            result = None
            message = "Report unavailable"
            for attempt in range(int(task.get("attempts") or 0) + 1, 3):
                with _replay_write_connection(database, career_id, job_id, task) as conn:
                    conn.execute("""UPDATE technical_commission_replay_tasks SET status='running',attempts=?,
                                      started_at=COALESCE(started_at,CURRENT_TIMESTAMP),error=NULL WHERE job_id=? AND sequence=?""",
                                 (attempt, job_id, task["sequence"]))
                try:
                    result = get_commission_report_for_database(database, career_id, int(task["snapshot_id"]), task["mode"],
                        fixture_arg, player_arg, selected_model, language=language, force_refresh=False,
                        _replay_scope=(job_id, task))
                except _ReplayScopeRemoved:
                    raise
                except Exception as exc:
                    result = {"available": False, "message": f"{exc.__class__.__name__}: {str(exc)[:180]}"}
                if result and result.get("reason") == "source_changed":
                    with _replay_write_connection(database, career_id, job_id, task) as conn:
                        _pause_replay_source_change(conn, job_id, task, result["message"])
                    return
                if result and result.get("available"):
                    break
                message = str((result or {}).get("message") or "Report unavailable")[:300]
                with _replay_write_connection(database, career_id, job_id, task):
                    pass
                if not ollama_models(timeout=2.0).get("available"):
                    with _replay_write_connection(database, career_id, job_id, task) as conn:
                        conn.execute("UPDATE technical_commission_replay_tasks SET status='pending',error=? WHERE job_id=? AND sequence=?",
                                     (message, job_id, task["sequence"]))
                        conn.execute("UPDATE technical_commission_replay_runs SET status='paused_offline',current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                                     (job_id,))
                    return
            if not result or not result.get("available"):
                errors = []
                with _replay_write_connection(database, career_id, job_id, task) as conn:
                    conn.execute("UPDATE technical_commission_replay_tasks SET status='failed',error=?,completed_at=CURRENT_TIMESTAMP WHERE job_id=? AND sequence=?",
                                 (message, job_id, task["sequence"]))
                    row = conn.execute("SELECT errors_json FROM technical_commission_replay_runs WHERE job_id=?", (job_id,)).fetchone()
                    errors = json.loads(row["errors_json"] or "[]")
                    errors.append({"sequence": int(task["sequence"]), "fixture_id": task["fixture_id"],
                                   "stage": task["stage"], "player_ea_id": task["player_ea_id"], "message": message})
                    conn.execute("""UPDATE technical_commission_replay_runs SET errors_json=?,failed=failed+1,
                                      completed_tasks=completed_tasks+1,current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?""",
                                 (json.dumps(errors, ensure_ascii=False), job_id))
                continue
        with _replay_write_connection(database, career_id, job_id, task) as conn:
            if not _replay_result_current(conn, career_id, task, result, fixture_arg, player_arg, language):
                _pause_replay_source_change(conn, job_id, task, "Report source changed before queue publication.")
                return
            status = "reused" if was_cached or result.get("cached") else "completed"
            conn.execute("""UPDATE technical_commission_replay_tasks SET status=?,source_hash=?,report_json=?,
                              completed_at=CURRENT_TIMESTAMP,error=NULL WHERE job_id=? AND sequence=?""",
                         (status, result.get("source_hash"), json.dumps(result, ensure_ascii=False, sort_keys=True),
                          job_id, task["sequence"]))
            conn.execute("""UPDATE technical_commission_replay_runs SET completed_tasks=completed_tasks+1,
                              generated=generated+?,reused=reused+?,review_required=review_required+?,
                              current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?""",
                         (int(status == "completed"), int(status == "reused"), int(bool(result.get("review_required"))), job_id))
    with _replay_write_connection(database, career_id, job_id) as conn:
        counts = {str(row["status"]): int(row["amount"]) for row in conn.execute(
            "SELECT status,COUNT(*) amount FROM technical_commission_replay_tasks WHERE job_id=? GROUP BY status",
            (job_id,)).fetchall()}
        pending = counts.get("pending", 0) + counts.get("running", 0)
        failed = counts.get("failed", 0)
        skipped = counts.get("skipped_missing_data", 0)
        final = "paused" if pending else "complete" if not failed and not skipped else "complete_with_warnings"
        conn.execute("UPDATE technical_commission_replay_runs SET status=?,current_task=NULL,updated_at=CURRENT_TIMESTAMP WHERE job_id=?",
                     (final, job_id))


def get_retroactive_commission_report_job(database: Any, career_id: int, job_id: str) -> dict[str, Any]:
    with getattr(database, "write_guard", nullcontext)(), database.connect() as conn:
        _ensure_replay_schema(conn)
        result = _replay_progress(conn, job_id)
    if not result or int(result.get("career_id") or -1) != int(career_id):
        raise ValueError("Historical report task not found for this career.")
    return result


def backfill_commission(conn: Any, career_id: int) -> int:
    snapshots = conn.execute("SELECT id FROM snapshots WHERE career_id=? ORDER BY import_sequence", (career_id,)).fetchall()
    for row in snapshots:
        get_commission(conn, career_id, int(row["id"]))
    return len(snapshots)
