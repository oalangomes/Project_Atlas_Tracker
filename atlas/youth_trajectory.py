"""Captured professional evidence, kept separate from academy registration."""
from __future__ import annotations

import json
from typing import Any, Mapping

from .player_identity import compatible_player_record
from .positions import trusted_actual_position


def professional_appearances(
    conn: Any, snapshot: Any, players: Mapping[int, Any], identities: Mapping[int, Any],
) -> dict[int, list[dict[str, Any]]]:
    """Read the selected export's linked senior match history, never academy minutes.

    The earliest captured appearance is not necessarily the player's absolute debut.
    Rating history can be partial; absence here is not evidence of zero appearances.
    """
    if not players:
        return {}
    rows = conn.execute(
        """SELECT p.player_ea_id,p.display_name,p.raw_json,p.snapshot_id,p.minutes_played,
                  p.actual_position,p.actual_position_source,f.id fixture_id,
                  fo.date,fo.home_team_name,fo.away_team_name
           FROM player_match_performances p
           JOIN fixtures f ON f.career_id=? AND f.fixture_key=p.fixture_key
           JOIN fixture_observations fo ON fo.snapshot_id=p.snapshot_id AND fo.fixture_id=f.id
           WHERE p.snapshot_id=? AND p.join_status='joined_by_date'
             AND fo.date<>'' AND fo.date<=? AND p.date=fo.date
             AND fo.is_completed=1 AND fo.managed_team_involved=1 AND p.minutes_played>0
             AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
             AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)
                 IN (f.home_team_ea_id,f.away_team_ea_id)
             AND p.player_ea_id IN (SELECT value FROM json_each(?))
           ORDER BY fo.date,f.id,p.artificial_key""",
        (snapshot['career_id'], snapshot['id'], snapshot['career_date'],
         snapshot['managed_team_ea_id'], json.dumps(list(players))),
    )
    result: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        player_id = int(row['player_ea_id'])
        identity = identities.get(player_id)
        if (identity is None or not identity.includes(row['snapshot_id'])
                or (identity.reused and row['date'] < identity.start_date)
                or not compatible_player_record(row, players[player_id])):
            continue
        item = dict(row)
        item.pop('raw_json')
        item['actual_position'] = trusted_actual_position(row['actual_position'], row['actual_position_source'])
        if item['actual_position'] is None:
            item['actual_position_source'] = None
        item['source'] = 'managed_team_match_players'
        result.setdefault(player_id, []).append(item)
    return result
