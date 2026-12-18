"""Fixture proof shared by FC26 package reconciliation and the historical possession lab."""
from __future__ import annotations

from dataclasses import dataclass
import sqlite3


@dataclass(frozen=True)
class PossessionEvidence:
    match_date: str
    home_id: int
    away_id: int
    home_score: int
    away_score: int
    home_players: frozenset[int]
    away_players: frozenset[int]


@dataclass(frozen=True)
class PossessionLink:
    fixture_id: int
    snapshot_id: int
    source: str
    observation: tuple
    participant_ids: tuple[tuple[int, ...], ...]


def resolve_possession_link(conn: sqlite3.Connection, match: PossessionEvidence) -> PossessionLink | None:
    candidates = {row[0] for row in conn.execute(
        """SELECT DISTINCT f.id FROM fixtures f JOIN fixture_observations fo ON fo.fixture_id=f.id
           JOIN snapshots s ON s.id=fo.snapshot_id AND s.career_id=f.career_id
           WHERE fo.date=? AND f.home_team_ea_id=? AND f.away_team_ea_id=?
             AND fo.managed_team_involved=1 AND s.managed_team_ea_id IN (?,?)""",
        (match.match_date,match.home_id,match.away_id,match.home_id,match.away_id))}
    if len(candidates) != 1:
        return None
    rows = conn.execute(
        """SELECT s.id snapshot_id,s.managed_team_ea_id,fo.fixture_id,fo.fixture_key
           FROM snapshots s JOIN fixture_observations fo ON fo.snapshot_id=s.id
           JOIN fixtures f ON f.id=fo.fixture_id AND f.career_id=s.career_id
           WHERE fo.date=? AND f.home_team_ea_id=? AND f.away_team_ea_id=?
             AND fo.home_score=? AND fo.away_score=? AND fo.is_completed=1
             AND fo.managed_team_involved=1 AND s.managed_team_ea_id IN (?,?)
           ORDER BY s.import_sequence,s.id""",
        (match.match_date, match.home_id, match.away_id, match.home_score, match.away_score,
         match.home_id, match.away_id),
    ).fetchall()
    hubs = conn.execute(
        """SELECT s.id snapshot_id,s.managed_team_ea_id,fo.fixture_id,fo.fixture_key,e.id export_id,e.pipeline_capture_id,e.content_hash,e.export_status
           FROM hub_match_results h JOIN current_fixture_observations fo
             ON fo.snapshot_id=h.snapshot_id AND fo.fixture_id=h.fixture_id AND fo.result_source='fc26_hub'
           JOIN snapshots s ON s.id=fo.snapshot_id
           JOIN fixtures f ON f.id=fo.fixture_id AND f.career_id=s.career_id
           JOIN match_stat_exports e ON e.pipeline_capture_id=h.capture_id
             AND e.career_id=s.career_id AND e.fixture_id=f.id AND e.snapshot_id=s.id
             AND e.linkage_status='linked' AND e.superseded_by_export_id IS NULL
             AND e.export_status IN ('complete_participant_export','participant_export_complete_with_unresolved_nonparticipant')
           WHERE fo.date=? AND f.home_team_ea_id=? AND f.away_team_ea_id=?
             AND h.home_score=? AND h.away_score=? AND fo.managed_team_involved=1
             AND s.managed_team_ea_id IN (?,?)
             AND (EXISTS(SELECT 1 FROM match_team_detailed_stats t WHERE t.export_id=e.id AND t.team_ea_id=f.home_team_ea_id)
              AND EXISTS(SELECT 1 FROM match_team_detailed_stats t WHERE t.export_id=e.id AND t.team_ea_id=f.away_team_ea_id))
             AND NOT (EXISTS(SELECT 1 FROM fixture_observations raw WHERE raw.snapshot_id=s.id AND raw.fixture_id=f.id
                      AND raw.is_completed=1 AND (raw.home_score<>h.home_score OR raw.away_score<>h.away_score)))
           ORDER BY s.import_sequence,s.id,e.id""",
        (match.match_date,match.home_id,match.away_id,match.home_score,match.away_score,match.home_id,match.away_id),
    ).fetchall()
    if len({row["fixture_id"] for row in [*rows,*hubs]}) != 1:
        return None
    for row in rows:
        observed = match.home_players if row["managed_team_ea_id"] == match.home_id else match.away_players
        participants = frozenset(result[0] for result in conn.execute(
            """SELECT player_ea_id FROM player_match_performances
               WHERE snapshot_id=? AND fixture_key=? AND minutes_played>0 AND join_status='joined_by_date'""",
            (row["snapshot_id"], row["fixture_key"]),
        ))
        # mxif includes unused substitutes, while ratings list appearances.
        if len(participants) >= 11 and participants <= observed:
            return PossessionLink(row["fixture_id"], row["snapshot_id"], "snapshot",
                                  tuple(row), (tuple(sorted(participants)),))
    for row in hubs:
        valid = True
        proof_players = []
        for team, observed in ((match.home_id,match.home_players),(match.away_id,match.away_players)):
            participants = [r[0] for r in conn.execute(
                """SELECT p.player_ea_id FROM match_player_detailed_stats p
                   JOIN match_team_detailed_stats t ON t.export_id=p.export_id AND t.team_index=p.team_index
                   WHERE p.export_id=? AND t.team_ea_id=? AND p.minutes_played>0""", (row["export_id"],team))]
            minimum = 11 if team == row["managed_team_ea_id"] else 7
            if len(set(participants)) != len(participants) or len(participants)<minimum or not set(participants)<=observed:
                valid = False
                break
            proof_players.append(tuple(sorted(participants)))
        if valid:
            return PossessionLink(row["fixture_id"], row["snapshot_id"], "hub_matchstats",
                                  tuple(row), tuple(proof_players))
    return None
