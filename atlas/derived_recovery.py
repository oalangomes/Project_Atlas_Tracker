"""Read-only recovery preview; generation remains owned by the existing models."""
from __future__ import annotations

import json
import sqlite3

from .derived_inputs import _value, VERSION as INPUT_VERSION
from .derived_receipt_verification import verify_generation_receipt_scope
from .derived_receipts import exclude_historical_pending, historical_pending_available, receipt_storage_available
from .derived_state import dependent_dynamic_cuts, previous_dynamic_snapshot
from .team_strength import SQUAD_RANK_POLICY_ID
from .world_simulation import LEAGUE_NAME_POLICY_ID, OBSERVED_LEAGUE_POLICY_ID

VERSION = 'atlas-derived-recovery-plan-v1'
WORLD_TABLES = ('atlas_league_simulations', 'atlas_simulated_player_stats', 'atlas_world_simulation_runs')


def plan_derived_recovery(conn, career_id, snapshot_id, *, settings):
    """Preview canonical prerequisites and every potentially invalidated stored cut.

    A preview is not permission to apply an old plan. A future writer must repeat
    it under its write lock, back up the scoped derivatives and verify recovery.
    """
    if type(career_id) is not int or career_id <= 0 or type(snapshot_id) is not int or snapshot_id <= 0:
        raise ValueError('Recovery preview requires positive career and snapshot IDs')
    if not isinstance(settings, dict):
        raise ValueError('Recovery preview requires explicit settings')
    factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    conn.execute('SAVEPOINT atlas_derived_recovery_plan')
    try:
        return _plan(conn, career_id, snapshot_id, dict(settings))
    finally:
        conn.execute('RELEASE SAVEPOINT atlas_derived_recovery_plan')
        conn.row_factory = factory


def _plan(conn, career_id, snapshot_id, settings):
    from .player_dynamics import MODEL_ID as DYNAMIC_MODEL
    from .world_simulation import MODEL_ID as WORLD_MODEL

    target = conn.execute('SELECT * FROM snapshots WHERE id=? AND career_id=?', (snapshot_id, career_id)).fetchone()
    if target is None:
        raise ValueError('Recovery target must belong to the explicit career')
    chain, current = [], target
    while current is not None:
        chain.append(current)
        parent = previous_dynamic_snapshot(conn, current)
        current = conn.execute('SELECT * FROM snapshots WHERE id=?', (parent['id'],)).fetchone() if parent else None
    chain.reverse()
    ids = [row['id'] for row in chain]
    players = _counts(conn, 'player_states', ids)
    teams = _counts(conn, 'team_states', ids)
    verification = verify_generation_receipt_scope(conn, ids, settings=settings)
    evidence = {cut['snapshotId']: cut for cut in verification['cuts']}
    world, dynamics, cuts, predecessor_rebuilt = [], [], [], False
    for row in chain:
        sid = row['id']
        proof = evidence[sid]
        world_reasons = [] if proof['world']['status'] == 'verified' else ['world_evidence_' + proof['world']['status']]
        dynamic_reasons = [] if proof['dynamics']['status'] == 'verified' else ['dynamic_evidence_' + proof['dynamics']['status']]
        if world_reasons:
            world.append(sid)
            dynamic_reasons.append('world_recovery')
        if predecessor_rebuilt:
            dynamic_reasons.append('predecessor_recovery')
        if dynamic_reasons:
            dynamics.append(sid)
        predecessor_rebuilt = bool(dynamic_reasons)
        cuts.append({**_cut(row), 'observedPlayers': players.get(sid, 0), 'observedTeams': teams.get(sid, 0),
                     'worldReasons': world_reasons, 'dynamicReasons': dynamic_reasons})

    # Use the same suffix rule as actual invalidation, including season_index
    # dependencies outside the canonical predecessor chain. Never hide these.
    historical = (conn.execute(
        'SELECT * FROM derived_historical_pending WHERE snapshot_id IN (SELECT value FROM json_each(?)) '
        'ORDER BY snapshot_id', (json.dumps(world),)).fetchall() if historical_pending_available(conn) else [])
    affected = exclude_historical_pending(conn, dependent_dynamic_cuts(conn, dynamics))
    affected.extend(row['snapshot_id'] for row in historical)
    affected_rows = conn.execute('SELECT * FROM snapshots WHERE id IN (SELECT value FROM json_each(?)) '
                                 'ORDER BY import_sequence,id', (json.dumps(affected),)).fetchall()
    affected = [row['id'] for row in affected_rows]
    available = receipt_storage_available(conn)
    scopes = {table: world for table in WORLD_TABLES}
    scopes['player_dynamic_states'] = affected
    counts = {table: _counts(conn, table, sids) for table, sids in scopes.items()}
    receipts = {kind: (_counts(conn, 'derived_generation_receipts', sids, kind=kind) if available else {})
                for kind, sids in (('world', world), ('dynamics', affected))}
    outside = []
    for row in affected_rows:
        sid = row['id']
        if sid not in ids:
            outside.append({**_cut(row), 'dynamicRows': counts['player_dynamic_states'].get(sid, 0),
                            'dynamicReceipts': receipts['dynamics'].get(sid, 0)})
    report = {
        'version': VERSION, 'careerId': career_id, 'snapshotId': snapshot_id,
        'execution': 'preview_only', 'status': 'recovery_required' if dynamics else 'no_recovery_needed',
        'meaning': 'scoped_regeneration_impact_not_recovery_or_restore_validation',
        'models': {'world': WORLD_MODEL, 'dynamics': DYNAMIC_MODEL},
        'inputVersion': INPUT_VERSION, 'squadRankPolicy': SQUAD_RANK_POLICY_ID, 'leagueNamePolicy': LEAGUE_NAME_POLICY_ID,
        'observedLeaguePolicy': OBSERVED_LEAGUE_POLICY_ID,
        'settingsPayloadSha256': _value(settings)['sha256'], 'receiptStorageAvailable': available,
        'cutsWithoutObservedPlayers': [sid for sid in ids if not players.get(sid)],
        'prerequisites': cuts, 'generation': {'world': world, 'dynamics': dynamics},
        'replacementScope': {'world': world, 'dynamics': affected},
        'storedRowsToBackUp': {table: sum(rows.values()) for table, rows in counts.items()},
        'storedReceiptsToBackUp': {kind: sum(rows.values()) for kind, rows in receipts.items()},
        'outsidePrerequisites': outside,
        'outsideStoredCuts': sum(bool(row['dynamicRows'] or row['dynamicReceipts']) for row in outside),
        'generationReceipts': verification,
    }
    if historical:
        report['historicalPending'] = [dict(row) for row in historical]
    report['planSha256'] = _value(report)['sha256']
    return report


def _cut(row):
    return {'snapshotId': row['id'], 'careerDate': row['career_date'], 'importSequence': row['import_sequence'],
            'seasonIndex': row['season_index'], 'externalSnapshotId': row['external_snapshot_id'],
            'contentHash': row['content_hash']}


def _counts(conn, table, snapshot_ids, *, kind=None):
    # Table names are closed constants above; IDs and receipt kind remain bound.
    suffix, params = (' AND kind=?', [kind]) if kind is not None else ('', [])
    return {row[0]: row[1] for row in conn.execute(
        f'SELECT snapshot_id,COUNT(*) FROM {table} WHERE snapshot_id IN (SELECT value FROM json_each(?))'
        + suffix + ' GROUP BY snapshot_id', [json.dumps(snapshot_ids), *params])}


def derived_recovery_markdown(report):
    lines = ['# Prévia de recuperação dos derivados', '',
             f"Carreira {report['careerId']} · corte {report['snapshotId']} · `{report['status']}`", '',
             f"Contrato de entradas: `{report['inputVersion']}`; desempate: `{report['squadRankPolicy']}`; nomes de liga: `{report['leagueNamePolicy']}`; observações: `{report['observedLeaguePolicy']}`.", '',
             'Somente leitura. Esta prévia não aplica, não faz backup e não comprova restauração.', '',
             f"Comprovantes: `{report['generationReceipts']['status']}`; "
             f"{report['generationReceipts']['checkedNodes']} nós conferidos.", '',
             '| Corte | Data | Jogadores observados | Times observados | Recuperar mundo | Recuperar dinâmica |',
             '| --- | --- | ---: | ---: | --- | --- |']
    for cut in report['prerequisites']:
        lines.append(f"| {cut['snapshotId']} | {cut['careerDate']} | {cut['observedPlayers']} | {cut['observedTeams']} | "
                     f"{', '.join(cut['worldReasons']) or 'não'} | {', '.join(cut['dynamicReasons']) or 'não'} |")
    lines += ['', '## Linhas armazenadas no escopo de substituição', '', '| Tabela | Linhas |', '| --- | ---: |']
    lines += [f'| `{table}` | {count} |' for table, count in report['storedRowsToBackUp'].items()]
    lines += [f"| comprovantes `{kind}` | {count} |" for kind, count in report['storedReceiptsToBackUp'].items()]
    lines += ['', '## Impacto fora dos pré-requisitos', '',
              f"{len(report['outsidePrerequisites'])} cortes potencialmente invalidados; "
              f"{report['outsideStoredCuts']} com dinâmica ou comprovantes armazenados.", '',
              '| Corte | Data | Dinâmicas | Comprovantes de dinâmica |', '| --- | --- | ---: | ---: |']
    lines += [f"| {cut['snapshotId']} | {cut['careerDate']} | {cut['dynamicRows']} | {cut['dynamicReceipts']} |"
              for cut in report['outsidePrerequisites']]
    lines += ['', 'Uma aplicação futura precisa reconferir o plano sob a trava de escrita, preservar os derivados '
              'substituídos e validar a geração e a reversão. O plano não certifica o legado nem autoriza um lote.', '',
              'Cortes sem observações de jogadores: '
              + (', '.join(map(str, report['cutsWithoutObservedPlayers'])) or 'nenhum')
              + '. Ausência de observações não é prova de corrupção ou de geração concluída.', '',
              f"Assinatura da prévia: `{report['planSha256']}`.", '']
    return '\n'.join(lines)
