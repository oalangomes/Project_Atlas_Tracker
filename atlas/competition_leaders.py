"""Read-only season leaders for one competition at one snapshot.

Callers resolve/filter the competition first. Captured club partitions take
precedence over estimates for the same player and represented club. Different
represented clubs are disjoint season partitions, including after a transfer.
"""
from collections import defaultdict
import math

from .fixture_identity import parse_fixture_integer


def aggregate_competition_players(observed, simulated=(), *, aliases=None):
    aliases = aliases or {}
    parts = {}
    # Each input source has at most one row per player/represented club in this
    # competition (the database keys enforce this). Captured facts win overlap.
    for rows, source in ((simulated, 'atlas_simulation'), (observed, 'fc26')):
        for raw in rows:
            player = parse_fixture_integer(raw.get('player_ea_id'))
            team = parse_fixture_integer(raw.get('represented_team_ea_id'))
            if player is None or player <= 0 or team is None or team <= 0:
                continue
            row = dict(raw, source=source)
            row['represented_team_name'] = aliases.get(team) or row.get('represented_team_name') or f'Club {team}'
            parts[player, team] = row

    players = defaultdict(list)
    for (player, team), row in sorted(parts.items()):
        players[player].append(row)
    result = []
    for player, rows in players.items():
        row = dict(rows[0])
        hub_rows = [part for part in rows if part.get('stats_origin') == 'fc26_hub']
        names = sorted({str(part['display_name']) for part in hub_rows or rows if part.get('display_name')},
                       key=lambda name: (name.casefold(), name))
        if hub_rows or names:
            row['display_name'] = names[0] if names else None
        row.pop('stats_origin', None)
        if len(rows) > 1:
            for field in ('appearances', 'goals', 'assists', 'clean_sheets'):
                values = [parse_fixture_integer(part.get(field)) for part in rows]
                row[field] = sum(values) if all(value is not None and value >= 0 for value in values) else None
            row['represented_team_ea_id'] = None
            row['represented_team_name'] = ' · '.join(part['represented_team_name'] for part in rows)
        rated = [(float(part['average_rating']), parse_fixture_integer(part.get('appearances')) or 0)
                 for part in rows if part.get('average_rating') is not None
                 and math.isfinite(float(part['average_rating'])) and 0 < float(part['average_rating']) <= 10
                 and (parse_fixture_integer(part.get('appearances')) or 0) > 0]
        row['ratedAppearances'] = sum(apps for _, apps in rated)
        row['average_rating'] = (round(math.fsum(rating * apps for rating, apps in rated) / row['ratedAppearances'], 2)
                                 if len(rows) > 1 else rated[0][0]) if rated else None
        sources = {part['source'] for part in rows}
        row['source'] = next(iter(sources)) if len(sources) == 1 else 'mixed'
        row['representedTeams'] = [
            {'team_ea_id': part['represented_team_ea_id'], 'team_name': part['represented_team_name'],
             'source': part['source'], **{field: part.get(field) for field in
                                        ('appearances', 'goals', 'assists', 'average_rating')}}
            for part in rows]
        result.append(row)
    return result


def competition_leaders(players, *, hub_overlay=False, limit=5):
    """Rank known counters independently, retaining zero after participation."""
    def identity(row):
        player_id = int(row['player_ea_id'])
        # Live Hub rows can arrive without identity metadata. Keep the
        # display label out of exact ties in that projection.
        if hub_overlay:
            return (player_id,)
        return (str(row.get('display_name') or ''), player_id)

    def count(row, field):
        value = parse_fixture_integer(row.get(field))
        return value if value is not None and value >= 0 else None

    def counter_leaders(primary, secondary):
        ranked = []
        for row in players:
            value = count(row, primary)
            # Unknown appearances are not a recorded zero. A known primary
            # counter remains usable even when the other counter is absent.
            if value is None or count(row, 'appearances') == 0:
                continue
            other = count(row, secondary)
            ranked.append(((-value, other is None, -(other or 0), *identity(row)), row))
        ranked.sort(key=lambda item: item[0])
        return [row for _, row in ranked[:limit]]

    scorers = counter_leaders('goals', 'assists')
    assists = counter_leaders('assists', 'goals')
    maximum = max((count(row, 'appearances') or 0 for row in players), default=0)
    minimum = max(3, round(maximum * .25)) if maximum else 3
    rated = [row for row in players if row['ratedAppearances'] >= minimum and (row.get('average_rating') or 0) > 0]
    ratings = sorted(rated, key=lambda row: (-row['average_rating'], -row['ratedAppearances'], *identity(row)))[:limit]
    return scorers, assists, ratings, minimum
