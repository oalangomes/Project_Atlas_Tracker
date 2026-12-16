"""Captured professional evidence, kept separate from academy registration."""
from __future__ import annotations

import json
from typing import Any, Mapping

from .player_identity import compatible_player_record
from .positions import trusted_actual_position
from .server_utils import as_int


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


def academy_journey(conn: Any, snapshot: Any, player: Any, identity: Any) -> dict[str, Any] | None:
    """Describe observed stages; absence or conflicting club registrations never prove promotion."""
    player_id = int(player['ea_player_id'])
    scope = (snapshot['career_id'], player_id, snapshot['import_sequence'],
             snapshot['import_sequence'], snapshot['id'], snapshot['career_date'])
    cutoff = """s.career_id=? AND p.{player_column}=?
        AND (s.import_sequence<? OR (s.import_sequence=? AND s.id<=?)) AND s.career_date<=?"""
    academy = conn.execute(
        """SELECT p.snapshot_id,p.overall,p.potential,p.primary_position,
                  s.career_date,s.import_sequence,s.season_index,s.managed_team_ea_id
           FROM youth_player_states p JOIN snapshots s ON s.id=p.snapshot_id WHERE """
        + cutoff.format(player_column='player_ea_id') + " ORDER BY s.import_sequence,s.id", scope,
    ).fetchall()
    academy = [dict(row) for row in academy if identity.includes(row['snapshot_id'])]
    if not academy:
        return None
    senior = conn.execute(
        """SELECT p.snapshot_id,p.overall,p.potential,p.primary_position,
                  s.career_date,s.import_sequence,s.season_index,s.managed_team_ea_id
           FROM player_states p JOIN snapshots s ON s.id=p.snapshot_id
           JOIN roster_states r ON r.snapshot_id=p.snapshot_id AND r.player_ea_id=p.ea_player_id
             AND r.team_ea_id=s.managed_team_ea_id
           WHERE """ + cutoff.format(player_column='ea_player_id') + """
             AND (p.team_ea_id IS NULL OR p.team_ea_id=s.managed_team_ea_id)
             AND NOT EXISTS (SELECT 1 FROM youth_player_states y
                             WHERE y.snapshot_id=p.snapshot_id AND y.player_ea_id=p.ea_player_id)
           ORDER BY s.import_sequence,s.id""", scope,
    ).fetchall()
    senior = [dict(row) for row in senior if identity.includes(row['snapshot_id'])]

    def points(rows: list[dict[str, Any]], stage: str) -> list[dict[str, Any]]:
        # Keep the latest import on each career date, without counting two saves
        # of the same day as two dated development observations.
        dated = {row['career_date']: row for row in rows if row['career_date']}
        result = []
        previous = None
        for row in sorted(dated.values(), key=lambda item: (item['import_sequence'],item['snapshot_id'])):
            point = {key:row[key] for key in ('snapshot_id','career_date','season_index','overall',
                                              'potential','primary_position','managed_team_ea_id')}
            point['stage'] = stage
            point['delta'] = {field:(as_int(row[field])-as_int(previous[field])
                if previous is not None and as_int(row[field]) is not None and as_int(previous[field]) is not None
                else None) for field in ('overall','potential')}
            result.append(point)
            previous = row
        return result

    first_senior = next((row for row in senior if any(
        (point['import_sequence'],point['snapshot_id']) < (row['import_sequence'],row['snapshot_id'])
        for point in academy)), None)
    transition = None
    if first_senior is not None:
        last_academy = max((row for row in academy if
            (row['import_sequence'],row['snapshot_id']) < (first_senior['import_sequence'],first_senior['snapshot_id'])),
            key=lambda row:(row['import_sequence'],row['snapshot_id']))
        transition = {'last_academy':{'snapshot_id':last_academy['snapshot_id'],'date':last_academy['career_date']},
                      'first_senior':{'snapshot_id':first_senior['snapshot_id'],'date':first_senior['career_date']},
                      'exact_promotion_date':None}
    matches = professional_appearances(conn,snapshot,{player_id:player},{player_id:identity}).get(player_id,[])
    current = ('academy' if any(row['snapshot_id']==snapshot['id'] for row in academy)
               else 'professional' if any(row['snapshot_id']==snapshot['id'] for row in senior)
               else 'outside_observed_stages')
    return {'state':current,'academy':points(academy,'academy'),'professional':points(senior,'professional'),
            'transition':transition,'first_captured_appearance':matches[0] if matches else None,
            'appearance_scope':'selected_snapshot_history','identity':identity.public()}
