"""Reconcile one verified save with consecutive career snapshots."""
from __future__ import annotations

import json
from decimal import Decimal

from .fc26_recovery_facts import read_ratings, read_side, require
from .match_stats import (
    MATCHSTATS_PLAYER_COLUMNS, MATCHSTATS_TEAM_COLUMNS, _recalculate_rates, normalize_recovered_stats,
)


def _only_fixture(conn, before, after, team, fixture_id):
    rows = conn.execute(
        """SELECT f.id FROM fixture_observations fo JOIN fixtures f ON f.id=fo.fixture_id
           WHERE fo.snapshot_id=? AND fo.is_completed=1 AND ? IN (f.home_team_ea_id,f.away_team_ea_id)
             AND NOT EXISTS (SELECT 1 FROM fixture_observations prior WHERE prior.fixture_id=f.id
                             AND prior.snapshot_id=? AND prior.is_completed=1) LIMIT 2""",
        (after, team, before)).fetchall()
    return len(rows) == 1 and rows[0][0] == fixture_id


def _states(conn, snapshot, team, competition):
    return {r["player_ea_id"]: dict(r) for r in conn.execute(
        """SELECT * FROM season_stat_states WHERE snapshot_id=? AND represented_team_ea_id=?
           AND competition_object_id=?""", (snapshot, team, competition))}


def _rating(stats, direct, old, new, ids):
    stats.update(game_rating=None, rating_provenance="unavailable")
    if direct is not None:
        stats.update(game_rating=direct, rating_provenance="mflp_last_match")
        return
    n, avg = new["appearances"], new["average_rating"]
    if avg is None or not 0 < avg <= 10:
        return
    if n == 1:
        stats.update(game_rating=avg, rating_provenance="season_stat_states_single_appearance")
        return
    prior = old.get("average_rating")
    if prior is None or not 0 < prior <= 10 or old.get("appearances") != n - 1:
        return
    estimate = Decimal(str(avg)) * n - Decimal(str(prior)) * (n - 1)
    if not 0 < estimate <= 10:
        return
    stats.update(game_rating=float(estimate),
                 rating_provenance="inferred_season_average_weighted_difference",
                 game_rating_inference={
                     "estimated": True, "method": "season_average_weighted_difference",
                     "source": "season_stat_states", "competitionObjectId": new["competition_object_id"],
                     "representedTeamEaId": new["represented_team_ea_id"],
                     "before": {"snapshotId": ids[0], "appearances": n - 1, "averageRating": prior},
                     "after": {"snapshotId": ids[1], "appearances": n, "averageRating": avg},
                     "formula": "after.averageRating * after.appearances - before.averageRating * before.appearances",
                     "limitation": "Rounded cumulative averages. Match rating is an estimate.",
                 })
    stats["inferred_fields"].append("game_rating")


def _derived(s):
    s.update(passes=s["passes_total"], shots=s["shots_total"], tackles=s.get("tackles_total"),
             crosses_delivered=s.get("crosses_completed"),
             passes_incomplete_derived=s["passes_total"] - s["passes_completed"],
             passes_intercepted_meaning="own_passes_intercepted_by_opponent")
    require(0 <= s["passes_intercepted"] <= s["passes_incomplete_derived"], "invalid passing totals")
    # MXIF +0x1C counts the receiver caught offside. It cannot debit the passer.
    s["passes_other"] = s["passes_incomplete_derived"] - s["passes_intercepted"]
    s["passes_other_provenance"] = "incomplete_minus_intercepted_includes_offside_passes"
    if "player_id" in s and s.get("key_passes") == 0 and s.get("expected_assists") is None:
        s.update(expected_assists=0.0,
                 expected_assists_provenance="inferred_zero_from_zero_key_passes")
        s["inferred_fields"].append("expected_assists")
    if "through_passes_completed" in s and "lobbed_through_passes_completed" in s:
        combined = s["through_passes_completed"] + s["lobbed_through_passes_completed"]
        if combined <= s["passes_completed"]:
            s["tracker_completed_through_passes_including_lobbed"] = combined
    if "shots_off_target" in s:
        s["shots_off_target_derived"] = s["shots_off_target"]
        s["shots_blocked"] = s["shots"] - s["shots_on_target"] - s["shots_off_target"]
        require(s["shots_blocked"] >= 0, "invalid shooting balance")
    if "dribbles_completed" in s:
        s["dribbles_failed_derived"] = s["dribbles"] - s["dribbles_completed"]
        if s["dribbles"]:
            s["inferred_fields"].extend(["dribbles_completed", "dribbles_failed_derived", "dribble_success_pct_derived"])
    rates = s.copy()
    _recalculate_rates(rates)
    s.update({k: v for k, v in rates.items() if k.endswith("_pct_derived") and v is not None})


def _roles(players, managed):
    if managed:
        return
    starters = [p for p in players if p["mxif_slot_index"] < 11]
    subs = [p for p in players if p["mxif_slot_index"] >= 11]
    if len(starters) != 11 or any((p["mxif_slot_index"] >= 11) != (p["player_fact_raw"] >= 10)
                                  for p in players):
        return
    duration = max(p["minutes_played"] for p in starters)
    outgoing = [p for p in starters if p["minutes_played"] < duration]
    if len(outgoing) != len(subs):
        return
    for p in players:
        p.update(role_provenance="inferred_mxif_slot_and_last_match_players",
                 role="substitute_entered" if p in subs else
                      "starter_substituted" if p in outgoing else "starter_finished")
        p["inferred_fields"].append("role")
    if len(subs) == 1 and subs[0]["actual_position"] and subs[0]["actual_position"] == outgoing[0]["actual_position"]:
        for p, key, other in ((subs[0], "replaced_player_id", outgoing[0]),
                              (outgoing[0], "replaced_by_player_id", subs[0])):
            p[key] = other["player_id"]
            p["pairing_method"] = "inferred_single_pair_same_position_no_event_time"
            p["inferred_fields"].append(key)


def _players(conn, ids, competition, team_id, side, slots, match, ratings, participation):
    old, new = (_states(conn, sid, team_id, competition) for sid in ids)
    history = [json.loads(r[0]) for r in conn.execute(
        """SELECT raw_json FROM generic_snapshot_rows WHERE snapshot_id=? AND file_name='last_match_players.csv'
           AND CAST(json_extract(raw_json,'$.team_id') AS INTEGER)=?""", (ids[1], team_id))]
    managed = team_id == match.participation.team_id
    ids_played = {int(row["player_id"]) for row in history}
    require(len(ids_played) == len(history) >= 11 and ids_played <= slots.keys(), "ambiguous last-match roster")
    if managed:
        require(ids_played == set(participation), "MFLP roster mismatch")
    require(not any(p["player_id"] not in ids_played and any(p.get(k) for k in
                    ("goals", "passes_total", "shots_total", "possessions_won", "tackles_total", "offsides"))
                    for p in slots.values()), "unattributed activity")
    players = []
    for row in history:
        pid = int(row["player_id"])
        s = slots[pid]
        minutes = int(row["minutes_played"])
        require(0 < minutes < 255, "invalid minutes")
        prior = old.get(pid, {})
        current = new.get(pid, {})
        require(prior.get("appearances", 0) is not None and
                current.get("appearances") == prior.get("appearances", 0) + 1, "ambiguous appearance delta")
        delta = {k: current[k] - prior.get(k, 0) for k in (
            "appearances", "goals", "assists", "saves", "goals_conceded", "clean_sheets",
            "man_of_the_match", "yellow_cards", "second_yellow_cards", "red_cards")
            if current[k] is not None and prior.get(k, 0) is not None}
        require(delta.get("goals") == s.get("goals") and all(v >= 0 for v in delta.values()), "season mismatch")
        s.update(team_index=side, minutes_played=minutes, player_name=current.get("display_name"),
                 actual_position=row.get("actual_position"),
                 actual_position_source="last_match_players.csv", player_fact_raw=int(row["player_fact_raw"]),
                 source="fc26_save_mxif", source_mxif_sha256=match.mxif_sha256,
                 minutes_provenance="last_match_players.csv", inferred_fields=[],
                 season_goals_conceded_delta=delta.get("goals_conceded"),
                 mxif_field_confidence={"crosses_attempted": "probable", "crosses_delivered": "probable",
                                        "aerial_duels_attempted": "high", "tackles_won": "high",
                                        "offsides": "high", "beaten_by_opponent": "high"},
                 interceptions=None, interceptions_status="unavailable_individual_attribution",
                 goals_derived=s["goals"], possession_won=s.get("possessions_won"),
                 aerial_duels_attempted=s.get("aerial_duels_total"),
                 career_snapshot_recovery={"source": "season_stat_states", "sourceSnapshotIds": ids,
                     "newCompletedFixtures": 1, "firstAppearance": current["appearances"] == 1,
                     "competitionObjectId": competition, "delta": delta})
        for field in ("assists", "clean_sheets", "yellow_cards", "second_yellow_cards", "red_cards", "man_of_the_match"):
            if field in delta:
                s[field] = delta[field]
        if all(delta.get(k) == 0 for k in ("yellow_cards", "second_yellow_cards", "red_cards")):
            s.update(yellow_card_events=0, red_dismissals=0, cards_provenance="inferred_zero_from_season_delta")
            s["inferred_fields"].extend(["yellow_card_events", "red_dismissals"])
        if managed:
            p = participation[pid]
            require(p["minutesPlayedInternal"] == minutes, "MFLP minutes mismatch")
            s.update(role=p["role"], role_provenance="fc26_save_mflp",
                     minutes_provenance="mflp+last_match_players.csv", entry_minute_internal=p["entryMinuteInternal"])
            if "replacedPlayerEaId" in p:
                s.update(replaced_player_id=p["replacedPlayerEaId"], pairing_method=p["pairingMethod"])
        _rating(s, ratings.get(pid) if managed else None, prior, current, ids)
        n, pct = s.get("dribbles_total"), s.get("dribble_success_pct")
        if n is not None and pct is not None:
            s["dribbles"] = n
            counts = [v for v in range(n + 1) if abs(100 * v - pct * n) * 2 <= n]
            if len(counts) == 1:
                s.update(dribbles_completed=counts[0], dribbles_provenance="unique_integer_from_rounded_pct")
        players.append(s)
    _roles(players, managed)
    return players


def reconstruct(conn, fixture_id, snapshot_id, match, blocks):
    row = conn.execute(
        """SELECT s.career_id,s.import_sequence,s.season_index,s.managed_team_ea_id,s.content_hash,s.external_snapshot_id,
                  f.fixture_key,f.competition_object_id FROM snapshots s JOIN fixtures f ON f.career_id=s.career_id
           WHERE s.id=? AND f.id=?""", (snapshot_id, fixture_id)).fetchone()
    require(row and row["managed_team_ea_id"] == match.participation.team_id, "wrong managed team")
    previous = conn.execute(
        """SELECT id,content_hash,season_index FROM snapshots WHERE career_id=? AND import_sequence<?
           ORDER BY import_sequence DESC,id DESC LIMIT 1""", (row["career_id"], row["import_sequence"])).fetchone()
    require(previous and previous["season_index"] == row["season_index"], "missing comparable snapshot")
    ids = [previous["id"], snapshot_id]
    state = conn.execute("SELECT * FROM fc26_save_participation WHERE fixture_id=?", (fixture_id,)).fetchone()
    require(state and state["mflp_sha256"] == match.participation.block_hash, "unconfirmed MFLP")
    participation = {int(k): v for k, v in json.loads(state["players_json"]).items()}
    ratings = read_ratings(blocks["mflp"])
    teams, players = [], []
    scores = [match.home_score, match.away_score]
    for i, team_id in enumerate((match.home_id, match.away_id)):
        require(_only_fixture(conn, *ids, team_id, fixture_id), "ambiguous fixture delta")
        team, slots = read_side(blocks["mxif"], i)
        group = _players(conn, ids, row["competition_object_id"], team_id, i, slots, match, ratings, participation)
        team.update(source="fc26_save_mxif", mxif_source_sha256=match.mxif_sha256, inferred_fields=[],
                    goals_derived=scores[i], goals_conceded=scores[1-i], team_index=i, team_ea_id=team_id,
                    interceptions_status="mxif_team_confirmed_by_opponent_passes_intercepted",
                    dribbles_provenance="sum_of_individual_counts", tackles_won_provenance="sum_player_tackles_won")
        for key in ("passes_total", "passes_completed", "shots_total", "shots_on_target", "goals_derived",
                    "tackles_total", "aerial_duels_won", "crosses_attempted", "crosses_completed",
                    "through_passes_completed", "lobbed_through_passes_completed"):
            require(sum(p[key] for p in group) == team[key], f"unreconciled {key}")
        for key in ("assists", "fouls_committed", "passes_intercepted", "offsides", "shots_off_target",
                    "key_passes",
                    "aerial_duels_attempted", "possession_won", "dribbles", "dribbles_completed", "tackles_won",
                    "yellow_card_events", "red_dismissals"):
            if all(p.get(key) is not None for p in group):
                team[key] = sum(p[key] for p in group)
                if key in ("offsides", "key_passes"):
                    team[key + "_provenance"] = "sum_player_" + key
                if key in ("yellow_card_events", "red_dismissals"):
                    team["inferred_fields"].append(key)
        _derived(team)
        teams.append(team)
        players.extend(group)
    require(len({p["player_id"] for p in players}) == len(players), "player appears on both sides")
    for i, team in enumerate(teams):
        opponent = teams[1-i]
        require(team["interceptions"] == opponent["passes_intercepted"], "unreconciled interceptions")
        team.update(shots_against=opponent["shots_total"], shots_against_provenance="opponent_shots_total",
                    derived_fields=["shots_against"])
        if "offsides" in opponent:
            team.update(offsides_caused=opponent["offsides"], offsides_caused_provenance="opponent_offsides")
            team["derived_fields"].append("offsides_caused")
        keepers = [p for p in players if p["team_index"] == i and p["actual_position"] == "GK"]
        duration = max(p["minutes_played"] for p in players if p["team_index"] == i)
        if len(keepers) == 1 and keepers[0]["minutes_played"] == duration and duration >= 90 and (
                team.get("saves") == opponent["shots_on_target"] - team["goals_conceded"]):
            keeper = keepers[0]
            delta = keeper["career_snapshot_recovery"]["delta"].get("saves")
            keeper.update(saves=team["saves"], goals_conceded=team["goals_conceded"],
                          shots_against=team["shots_against"],
                          shots_against_provenance="inferred_single_full_match_keeper_opponent_shots",
                          saves_provenance={"method": "inferred_single_keeper_mxif_team_saves",
                                            "seasonDelta": delta, "teamSaves": team["saves"],
                                            "opponentShotsOnTarget": opponent["shots_on_target"],
                                            "conflict": delta is not None and delta != team["saves"]})
            keeper["inferred_fields"].extend(["saves", "goals_conceded", "shots_against"])
    for player in players:
        _derived(player)
        if "saves" in player["inferred_fields"] and "save_success_pct_derived" in player:
            player["inferred_fields"].append("save_success_pct_derived")
    # The complete importer reads blank CSV cells as None. Preserve that same
    # distinction from measured and inferred zeros, including in stats_json.
    for records, columns in ((players, MATCHSTATS_PLAYER_COLUMNS), (teams, MATCHSTATS_TEAM_COLUMNS)):
        for stats in records:
            stats.update(snapshot_id=row["external_snapshot_id"], trigger="save_fallback")
            normalize_recovered_stats(stats)
            for key in columns:
                stats.setdefault(key, None)
    return {"fixtureKey": row["fixture_key"], "snapshotHashes": [previous["content_hash"], row["content_hash"]],
            "participants": players, "teams": teams}
