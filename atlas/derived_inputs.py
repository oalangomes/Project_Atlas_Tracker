"""Fingerprint current generator inputs offline, without claiming cache freshness.

These digests alone are not generation receipts. Complete generators capture
them under the writer transaction; the separate receipt ledger binds their
outputs and dependencies. Source tables are streamed in primary-key order,
conservatively including unused source columns; raw player payloads are not emitted.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from .derived_state import previous_dynamic_snapshot
from .match_stats import MODEL_ID as DELTA_MODEL, _season_snapshots, linked_match_exports
from .player_dynamics import IDENTITY_VERSION, MODEL_ID as DYNAMIC_MODEL, NOISE_SEED_ID, PlayerDynamicsService
from .settings import SettingsService, VISIBILITY_CACHE_VERSION
from .tracker_context import development_capabilities
from .team_strength import SQUAD_RANK_POLICY_ID
from .world_simulation import MODEL_ID as WORLD_MODEL, LEAGUE_NAME_POLICY_ID, OBSERVED_LEAGUE_POLICY_ID

VERSION = 'atlas-derived-inputs-v4'
PREVIOUS_VERSION = 'atlas-derived-inputs-v3'
SECOND_VERSION = 'atlas-derived-inputs-v2'
LEGACY_VERSION = 'atlas-derived-inputs-v1'
SOURCE_TABLES = ('team_states', 'league_states', 'player_states', 'roster_states',
                 'competition_states', 'season_stat_states', 'team_league_states')
TABLES = (*SOURCE_TABLES, 'fixture_observations', 'player_match_performances',
          'atlas_league_simulations', 'atlas_simulated_player_stats', 'player_dynamic_states')


def _encoded(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise ValueError('Input fingerprints require readable finite SQLite scalar values') from exc


def _value(value):
    return {'sha256': hashlib.sha256(_encoded(value)).hexdigest()}


def _rows(conn, sql, params=()):
    cursor = conn.execute(sql, params)
    columns = [item[0] for item in cursor.description]
    digest = hashlib.sha256(_encoded(columns) + b'\n')
    count = 0
    for row in cursor:
        digest.update(_encoded(list(row)) + b'\n')
        count += 1
    return {'sha256': digest.hexdigest(), 'rows': count, 'columns': columns}


def _table(conn, table, snapshot_ids, *, exclude=(), order_by=None):
    assert table in TABLES  # Internal SQL identifiers, never CLI/user input.
    # A verified read adapter may shadow the table with a TEMP view. The main
    # schema still defines the signed column order and primary key.
    schema = conn.execute(f'PRAGMA main.table_info({table})').fetchall()
    # Generation timestamps are output metadata, not inputs to the models.
    columns = [row['name'] for row in schema if row['name'] not in ('created_at', 'updated_at', *exclude)]
    order = order_by or [row['name'] for row in sorted(schema, key=lambda row: row['pk']) if row['pk']]
    assert set(order) <= {row['name'] for row in schema}
    return _rows(conn, f"SELECT {','.join(columns)} FROM {table} "
                 f"WHERE snapshot_id IN (SELECT value FROM json_each(?)) ORDER BY {','.join(order)}",
                 (json.dumps(sorted(snapshot_ids)),))


def _model(components):
    return {'sha256': _value(components)['sha256'], 'components': components}


def settings_from_cache_context(context: tuple[str, bool]) -> dict:
    """Reproduce the context actually captured by a generator, without rereading preferences."""
    version, hidden = context
    settings = {'hideWomensFootball': hidden}
    if version != WORLD_MODEL:
        settings[VISIBILITY_CACHE_VERSION] = 1
    if SettingsService.world_context_from_payload(settings, WORLD_MODEL) != context:
        raise ValueError('Unsupported captured world context')
    return settings


def derived_input_fingerprints(conn: sqlite3.Connection, snapshot_id: int, *, settings: dict | None = None,
                               cache_context: tuple[str, bool] | None = None) -> dict:
    """One consistent, explicit-settings read; preserve the caller's transaction."""
    if cache_context is not None:
        if settings is not None:
            raise ValueError('Pass settings or a captured context, not both')
        settings = settings_from_cache_context(cache_context)
    if not isinstance(settings, dict):
        raise ValueError('Input fingerprints require an explicit settings object')
    factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    conn.execute('SAVEPOINT atlas_derived_inputs')
    try:
        return _fingerprints(conn, snapshot_id, settings)
    finally:
        conn.execute('RELEASE SAVEPOINT atlas_derived_inputs')
        conn.row_factory = factory


def _recovery_input_fingerprints(conn, snapshot_id, *, settings, input_version):
    """Reproduce an archived guard, never certify or generate a legacy receipt."""
    if input_version not in (VERSION, PREVIOUS_VERSION, SECOND_VERSION, LEGACY_VERSION):
        raise ValueError('Unsupported archived input contract')
    result = derived_input_fingerprints(conn, snapshot_id, settings=settings)
    if input_version != VERSION:
        # Undo reproduces the archived contract; verification never certifies it.
        world = dict(result['world']['components'])
        world.pop('observed-league-policy')
        if input_version in (SECOND_VERSION, LEGACY_VERSION):
            world.pop('league-name-policy')
        if input_version == LEGACY_VERSION:
            world.pop('squad-rank-policy')
        result['world'] = _model(world)
        dynamics = dict(result['dynamics']['components'])
        if input_version == LEGACY_VERSION:
            dynamics.pop('squad-rank-policy')
        dynamics['world-inputs'] = _value({'sha256': result['world']['sha256']})
        result['dynamics'] = _model(dynamics)
        result['version'] = input_version
    return result


def _world_inputs(conn, snapshot_id, context, hidden):
    cut = conn.execute('SELECT * FROM snapshots WHERE id=?', (snapshot_id,)).fetchone()
    if cut is None or snapshot_id <= 0:
        raise ValueError('Input fingerprints require an existing snapshot')
    world = {table: _table(conn, table, [snapshot_id]) for table in SOURCE_TABLES}
    world['snapshot'] = _value(dict(cut))
    world['context'] = _value({'model': WORLD_MODEL, 'cacheVersion': context, 'hideWomensFootball': hidden})
    world['squad-rank-policy'] = _value(SQUAD_RANK_POLICY_ID)
    world['league-name-policy'] = _value(LEAGUE_NAME_POLICY_ID)
    world['observed-league-policy'] = _value(OBSERVED_LEAGUE_POLICY_ID)
    world['aliases'] = _rows(conn, 'SELECT ea_team_id,display_name FROM team_name_overrides '
                            'WHERE career_id=? ORDER BY ea_team_id', (cut['career_id'],))
    # The competition catalog and hidden-ID reader consume shared fixture IDs.
    # Stadium/media fields are presentation inputs, not inputs to either model.
    fixture_columns = 'f.id,f.fixture_key,f.competition_object_id,f.home_team_ea_id,f.away_team_ea_id'
    world['fixture-identities'] = _rows(conn, f'SELECT {fixture_columns} FROM fixtures f '
                                       'JOIN fixture_observations fo ON fo.fixture_id=f.id '
                                       'WHERE fo.snapshot_id=? ORDER BY f.id', (snapshot_id,))
    return cut, _model(world)


def world_input_fingerprint(conn, snapshot_id, *, cache_context):
    settings = settings_from_cache_context(cache_context)
    context, hidden = SettingsService.world_context_from_payload(settings, WORLD_MODEL)
    cut, world = _world_inputs(conn, snapshot_id, context, hidden)
    return {'version': VERSION, 'snapshotId': snapshot_id, 'careerId': cut['career_id'],
            'worldContext': {'cacheVersion': context, 'hideWomensFootball': hidden,
                             'tracked': settings.get(VISIBILITY_CACHE_VERSION) == 1},
            'world': world}


def _fingerprints(conn, snapshot_id, settings):
    context, hidden = SettingsService.world_context_from_payload(settings, WORLD_MODEL)
    cut, world_result = _world_inputs(conn, snapshot_id, context, hidden)
    if cut['import_sequence'] is None:
        raise ValueError('Input fingerprints require an existing ordered snapshot')
    world = world_result['components']
    fixture_columns = 'f.id,f.fixture_key,f.competition_object_id,f.home_team_ea_id,f.away_team_ea_id'

    season = _season_snapshots(conn, snapshot_id)
    season_ids = [row['id'] for row in season]
    previous = previous_dynamic_snapshot(conn, cut)
    previous_id = previous['id'] if previous else None
    dynamics = {table: world[table] for table in ('player_states', 'roster_states', 'team_states', 'team_league_states', 'season_stat_states')}
    dynamics['snapshot'] = world['snapshot']
    dynamics['squad-rank-policy'] = world['squad-rank-policy']
    dynamics['model'] = _value({'model': DYNAMIC_MODEL, 'noiseSeed': NOISE_SEED_ID,
                               'identity': IDENTITY_VERSION, 'delta': DELTA_MODEL,
                               'capabilities': development_capabilities(conn, cut['career_id']),
                               'tacticalRoles': PlayerDynamicsService._tactical_role_assignments(conn, cut['career_id'])})
    dynamics['season-order'] = _value([dict(row) for row in season])
    for table in ('fixture_observations', 'season_stat_states', 'player_match_performances'):
        dynamics['season-' + table] = _table(conn, table, season_ids)
    dynamics['season-fixture-identities'] = _rows(conn, f'SELECT DISTINCT {fixture_columns} FROM fixtures f '
                                                'JOIN fixture_observations fo ON fo.fixture_id=f.id '
                                                'WHERE fo.snapshot_id IN (SELECT value FROM json_each(?)) ORDER BY f.id',
                                                (json.dumps(season_ids),))
    for table in ('atlas_league_simulations', 'atlas_simulated_player_stats'):
        dynamics[table] = _table(conn, table, [snapshot_id])
    dynamics['world-inputs'] = _value({'sha256': world_result['sha256']})
    dynamics['world-marker'] = _rows(conn, 'SELECT model_version,league_row_count,player_row_count '
                                   'FROM atlas_world_simulation_runs WHERE snapshot_id=?', (snapshot_id,))
    # Persisted predecessor values really enter smoothing. A current input hash
    # cannot certify that the predecessor itself was generated from fresh inputs.
    dynamics['predecessor'] = _value(dict(previous) if previous else None)
    dynamics['predecessor-rosters'] = _table(conn, 'roster_states', [previous_id] if previous else [])
    dynamics['predecessor-values'] = _rows(conn,
        'SELECT ds.player_ea_id,ds.dynamic_delta,ds.breakdown_json,p.display_name,p.nationality_id,p.raw_json '
        'FROM player_dynamic_states ds JOIN player_states p ON p.snapshot_id=ds.snapshot_id AND p.ea_player_id=ds.player_ea_id '
        'WHERE ds.snapshot_id=? AND ds.model_version=? ORDER BY ds.player_ea_id', (previous_id, DYNAMIC_MODEL))
    identities = PlayerDynamicsService._academy_identities(conn, cut)
    dynamics['academy-identities'] = _value({str(pid): {**identity.public(), 'startSequence': identity.start_sequence,
                                                       'snapshotIds': sorted(identity.snapshot_ids)}
                                             for pid, identity in sorted(identities.items())})
    exports = linked_match_exports(conn, cut['career_id'], cut['season_index'], cut['import_sequence'])
    export_ids = sorted(row['id'] for row in exports.values())
    # Hash the eligible selection, not future/pending exports or confidence notes.
    selected = [{key: row[key] for key in ('id', 'content_hash', 'career_id', 'fixture_id', 'snapshot_id',
                                          'team0_ea_id', 'team1_ea_id')} for row in sorted(exports.values(), key=lambda row: row['id'])]
    dynamics['selected-exports'] = _value(selected)
    dynamics['selected-player-details'] = _rows(conn,
        'SELECT export_id,player_ea_id,team_index,minutes_played,game_rating,stats_json FROM match_player_detailed_stats '
        'WHERE export_id IN (SELECT value FROM json_each(?)) ORDER BY export_id,player_ea_id,team_index', (json.dumps(export_ids),))
    dynamics['selected-export-context'] = _rows(conn,
        'SELECT mse.id export_id,s.id source_snapshot_id,s.career_id,s.season_index,s.import_sequence,fo.date '
        'FROM match_stat_exports mse JOIN snapshots s ON s.id=mse.snapshot_id '
        'LEFT JOIN fixture_observations fo ON fo.snapshot_id=mse.snapshot_id AND fo.fixture_id=mse.fixture_id '
        'WHERE mse.id IN (SELECT value FROM json_each(?)) ORDER BY mse.id', (json.dumps(export_ids),))
    return {'version': VERSION, 'meaning': 'current_inputs_only_not_generation_receipt',
            'generationReceipt': 'not_available',
            'snapshotId': snapshot_id, 'careerId': cut['career_id'], 'importSequence': cut['import_sequence'],
            'worldContext': {'cacheVersion': context, 'hideWomensFootball': hidden,
                             'tracked': settings.get(VISIBILITY_CACHE_VERSION) == 1},
            'predecessorSnapshotId': previous_id, 'selectedExportIds': export_ids,
            'world': world_result, 'dynamics': _model(dynamics)}
