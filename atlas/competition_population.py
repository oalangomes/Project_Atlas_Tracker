"""Observed league membership at one cut; never a certificate of full capture."""
from __future__ import annotations

from typing import Any

from .fixture_identity import parse_fixture_integer


def captured_league_population(conn: Any, snapshot_id: int, league_id: int | None) -> dict[str, Any]:
    """Cross-check available registries without borrowing another cut or league."""
    population: dict[str, Any] = {
        'status': 'unavailable', 'source': 'captured_league_registry',
        'snapshotId': snapshot_id, 'leagueEaId': league_id, 'teamIds': [], 'registrySources': [],
        'reason': 'league_identity_unverified',
    }
    league_id = parse_fixture_integer(league_id)
    if league_id is None or league_id <= 0:
        return population
    present = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('team_states','team_league_states')")}
    memberships = []
    for table, team_column in (('team_states', 'ea_team_id'), ('team_league_states', 'team_ea_id')):
        if table not in present:
            continue
        if not conn.execute(f'SELECT 1 FROM {table} WHERE snapshot_id=? LIMIT 1', (snapshot_id,)).fetchone():
            continue
        rows = conn.execute(f'SELECT {team_column} FROM {table} WHERE snapshot_id=? AND league_ea_id=?',
                            (snapshot_id, league_id)).fetchall()
        ids = [parse_fixture_integer(row[0]) for row in rows]
        population['registrySources'].append(table)
        if any(value is None or value <= 0 for value in ids):
            population['reason'] = 'invalid_registry_team'
            return population
        memberships.append(set(ids))
    if not memberships:
        population['reason'] = 'registry_unavailable'
    elif any(ids != memberships[0] for ids in memberships[1:]):
        population['reason'] = 'registries_disagree'
    elif not memberships[0]:
        population['reason'] = 'league_membership_missing'
    else:
        population.update(status='available', reason=None, teamIds=sorted(memberships[0]))
    return population
