"""Database-free FC26 last-match observations shared by both ingestion paths."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping

from .fc26_save_career_setup import SavedCareerSetup, read_saved_career_setup
from .fc26_save_feed import SavedCareerFeed, read_saved_career_feed
from .fc26_save_match import read_saved_possession_match
from .fc26_save_participation import SavedParticipation, read_saved_participation
from .fc26_save_transfer_fees import (
    SavedTransferNegotiations, TransferNegotiationEvidence, read_save_transfer_negotiations,
)
from .fc26_save_comparison import collect_comparable_passing, collect_comparable_shooting_defending

PASS_METRICS = (
    ("through_passes_attempted", "Ground through pass attempts"),
    ("through_passes_completed", "Completed ground through passes"),
    ("lobbed_through_passes_attempted", "Lobbed through pass attempts"),
    ("lobbed_through_passes_completed", "Completed lobbed through passes"),
    ("line_breaking_passes", "Line-breaking passes"),
    ("wing_passes", "Wide passes"),
    ("one_two_attempted", "One-two attempts"),
    ("one_two_completed", "Completed one-twos"),
    ("lobbed_passes_attempted", "Lobbed pass attempts"),
    ("lobbed_passes_completed", "Completed lobbed passes"),
    ("set_piece_passes_attempted", "Set-piece pass attempts"),
    ("set_piece_passes_completed", "Completed set-piece passes"),
)
PASS_RATE_METRICS = (
    ("through_passes_accuracy_pct", "Ground through pass accuracy", "through_passes_completed", "through_passes_attempted"),
    ("lobbed_through_passes_accuracy_pct", "Lobbed through pass accuracy", "lobbed_through_passes_completed", "lobbed_through_passes_attempted"),
    ("lobbed_passes_accuracy_pct", "Lobbed pass accuracy", "lobbed_passes_completed", "lobbed_passes_attempted"),
    ("set_piece_passes_accuracy_pct", "Set-piece pass accuracy", "set_piece_passes_completed", "set_piece_passes_attempted"),
    ("one_two_success_pct", "One-two success rate", "one_two_completed", "one_two_attempted"),
)
TEAM_COMPLETIONS_REQUIRING_PLAYER_SUM = ("lobbed_passes_completed", "set_piece_passes_completed")
PLAYER_PASS_KEYS = ("through_passes_completed", "lobbed_through_passes_completed",
                    *TEAM_COMPLETIONS_REQUIRING_PLAYER_SUM)


@dataclass(frozen=True)
class SavedPlayerPassing:
    player_id: int
    team_id: int
    stats: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class SavedMatchPossession:
    match_date: str
    home_id: int
    away_id: int
    home_score: int
    away_score: int
    home_pct: int
    away_pct: int
    home_players: frozenset[int]
    away_players: frozenset[int]
    mxif_sha256: str
    home_passes: tuple[tuple[str, int], ...] = ()
    away_passes: tuple[tuple[str, int], ...] = ()
    player_passes: tuple[SavedPlayerPassing, ...] = ()
    comparison_json: str | None = None
    participation: SavedParticipation | None = None
    career_feed: SavedCareerFeed | None = None
    career_setup: SavedCareerSetup | None = None
    transfer_negotiations: SavedTransferNegotiations | TransferNegotiationEvidence | None = None


def decode_save_possession(data: bytes, *, compare_passing: bool = False,
                           compare_shooting_defending: bool = False) -> SavedMatchPossession | None:
    fixture = read_saved_possession_match(data, compare_passing=compare_passing,
                                          compare_shooting_defending=compare_shooting_defending)
    if fixture is None:
        return None
    home, away = fixture.home, fixture.away
    home_pct, away_pct = home.fields["possession_pct"], away.fields["possession_pct"]
    home_players = frozenset(player["player_id"] for player in home.players)
    away_players = frozenset(player["player_id"] for player in away.players)
    unique_players = len(home_players | away_players) == len(home.players) + len(away.players)
    home_passes, home_individual = _passing(home.fields, home.players if unique_players else [], home.team_id)
    away_passes, away_individual = _passing(away.fields, away.players if unique_players else [], away.team_id)
    comparisons: dict[str, Any] = {}
    if compare_passing:
        sides = {}
        for name, side, passes, individuals in (("home", home, home_passes, home_individual),
                                                ("away", away, away_passes, away_individual)):
            team, players = collect_comparable_passing(side, unique_players, dict(passes),
                                                       {player.player_id: dict(player.stats) for player in individuals})
            sides[name] = {"team": team, "players": players}
        if any(side["team"] or side["players"] for side in sides.values()):
            comparisons.update(sides)
    if compare_shooting_defending:
        shooting_defending = {name: collect_comparable_shooting_defending(side, unique_players)
                              for name, side in (("home", home), ("away", away))}
        if any(side["team"] or side["players"] for side in shooting_defending.values()):
            comparisons["shootingAndDefending"] = shooting_defending
    return SavedMatchPossession(fixture.day.isoformat(), home.team_id, away.team_id, home.goals, away.goals,
                                home_pct, away_pct, home_players, away_players,
                                fixture.facts_sha256, home_passes, away_passes,
                                home_individual + away_individual, json.dumps(comparisons, sort_keys=True) if comparisons else None,
                                read_saved_participation(data, fixture), read_saved_career_feed(data),
                                read_saved_career_setup(data, (home.team_id, away.team_id)),
                                read_save_transfer_negotiations(data))


def _passing(fields: Mapping[str, Any], players: list[dict[str, Any]], team_id: int
             ) -> tuple[tuple[tuple[str, int], ...], tuple[SavedPlayerPassing, ...]]:
    total = fields["passes_total"]
    limits = {
        "through_passes_completed": min(total, fields["through_passes_attempted"]),
        "lobbed_through_passes_completed": min(total, fields["lobbed_through_passes_attempted"]),
        "lobbed_passes_completed": min(fields["passes_completed"], fields["lobbed_passes_attempted"]),
        "set_piece_passes_completed": min(fields["passes_completed"], fields["set_piece_passes_attempted"]),
        "one_two_completed": fields["one_two_attempted"],
    }
    if total == 0xFFFFFFFF or fields["passes_completed"] > total:
        return (), ()
    team = {key: fields[key] for key, _ in PASS_METRICS if fields[key] <= min(total, limits.get(key, total))}
    one_two_attempts = team.get("one_two_attempted")
    if "one_two_completed" in team:
        expected_rate = 100 * team["one_two_completed"] // one_two_attempts if one_two_attempts else 0
        if one_two_attempts is None or fields["one_two_reported_success_pct"] != expected_rate:
            team.pop("one_two_completed")
    # Reconcile the complete roster before publishing individual data or team
    # completion counts whose binary mapping still needs a cross-check.
    complete_roster = sum(player["passes_completed"] for player in players) == fields["passes_completed"]
    keys = tuple(key for key in PLAYER_PASS_KEYS if players and key in team
                 and (key not in TEAM_COMPLETIONS_REQUIRING_PLAYER_SUM or complete_roster)
                 and all(player[key] <= player["passes_completed"] <= player["passes_total"] < 0xFFFFFFFF
                         for player in players)
                 and sum(player[key] for player in players) == team[key])
    for key in TEAM_COMPLETIONS_REQUIRING_PLAYER_SUM:
        if key not in keys:
            team.pop(key, None)
    individual = []
    for player in sorted(players, key=lambda item: item["player_id"]):
        stats = {key: player[key] for key in keys}
        if complete_roster and player["ground_passes_completed"] <= player["passes_completed"] <= player["passes_total"] < 0xFFFFFFFF:
            stats["ground_passes_completed"] = player["ground_passes_completed"]
        if stats:
            individual.append(SavedPlayerPassing(player["player_id"], team_id, tuple(stats.items())))
    return tuple(team.items()), tuple(individual)
