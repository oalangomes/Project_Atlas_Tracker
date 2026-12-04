"""Read structural evidence and explicitly verify recorded generations, without writes."""
from __future__ import annotations

from collections import Counter
import re
import sqlite3

from .player_dynamics import MODEL_ID as DYNAMIC_MODEL, PlayerDynamicsService
from .world_simulation import MODEL_ID as WORLD_MODEL
from .settings import SettingsService, VISIBILITY_CACHE_VERSION
from .indicator_catalog import VERSION as CATALOG_VERSION

VERSION = 'atlas-derived-state-audit-v1'
EXAMPLE_LIMIT = 10


def audit_derived_states(conn: sqlite3.Connection, career_id: int | None = None,
                         snapshot_id: int | None = None, *, settings: dict | None = None,
                         include_inputs: bool = False, verify_receipts: bool = False) -> dict:
    """Use a consistent read and restore the caller's factory/transaction boundary."""
    previous_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    conn.execute('SAVEPOINT atlas_derived_state_audit')
    try:
        if (include_inputs or verify_receipts) and (snapshot_id is None or settings is None):
            raise ValueError('Input fingerprints require one snapshot and explicit settings')
        report = _audit(conn, career_id, snapshot_id, settings)
        if verify_receipts:
            from .derived_receipt_verification import verify_generation_receipts
            receipts = verify_generation_receipts(conn, snapshot_id, settings=settings, include_inputs=include_inputs)
            if include_inputs:
                report['inputFingerprints'] = receipts.pop('currentInputs')
            report['generationReceipts'] = receipts
        elif include_inputs:
            from .derived_inputs import derived_input_fingerprints
            report['inputFingerprints'] = derived_input_fingerprints(conn, snapshot_id, settings=settings)
        return report
    finally:
        conn.execute('RELEASE SAVEPOINT atlas_derived_state_audit')
        conn.row_factory = previous_factory


def _versions(conn, table, snapshot_id):
    # Table names are internal constants, never CLI/user input.
    return {row['model_version']: row['n'] for row in conn.execute(
        f'SELECT model_version,COUNT(*) n FROM {table} WHERE snapshot_id=? GROUP BY model_version', (snapshot_id,))}


def _audit(conn, career_id, snapshot_id, settings):
    if career_id is not None and (career_id <= 0 or not conn.execute('SELECT 1 FROM careers WHERE id=?', (career_id,)).fetchone()):
        raise ValueError('Career not found')
    if snapshot_id is not None and (snapshot_id <= 0 or not conn.execute(
            'SELECT 1 FROM snapshots WHERE id=?' + (' AND career_id=?' if career_id is not None else ''),
            (snapshot_id, career_id) if career_id is not None else (snapshot_id,)).fetchone()):
        raise ValueError('Snapshot not found in selected career')
    if settings is not None and not isinstance(settings, dict):
        raise ValueError('Settings must be a JSON object')
    context = (SettingsService.world_context_from_payload(settings, WORLD_MODEL)[0]
               if settings is not None else None)
    context_status = ('not_provided' if settings is None else
                      'tracked' if settings.get(VISIBILITY_CACHE_VERSION) == 1 else 'legacy_untracked')
    clauses, params = [], []
    if career_id is not None:
        clauses.append('career_id=?')
        params.append(career_id)
    if snapshot_id is not None:
        clauses.append('id=?')
        params.append(snapshot_id)
    cuts = conn.execute('SELECT * FROM snapshots' + (' WHERE ' + ' AND '.join(clauses) if clauses else '')
                        + ' ORDER BY career_id,import_sequence,id', params).fetchall()
    items = []
    counts = Counter({key: 0 for key in ('snapshots', 'dynamicAlignedCuts', 'worldAlignedCuts', 'reviewCuts',
                                         'pendingCuts', 'sourcePlayerRows', 'dynamicRows', 'currentDynamicPlayerRows',
                                         'missingCurrentPlayers', 'unexpectedDynamicRows', 'wrongCareerRows', 'identityPendingPlayers',
                                         'worldLeagueRows', 'worldPlayerRows')})
    for cut in cuts:
        sid = cut['id']
        players = conn.execute('SELECT COUNT(*) FROM player_states WHERE snapshot_id=?', (sid,)).fetchone()[0]
        versions = _versions(conn, 'player_dynamic_states', sid)
        total = sum(versions.values())
        missing_query = ('FROM player_states p WHERE p.snapshot_id=? AND NOT EXISTS ('
                         'SELECT 1 FROM player_dynamic_states d WHERE d.snapshot_id=p.snapshot_id '
                         'AND d.player_ea_id=p.ea_player_id AND d.career_id=? AND d.model_version=?)')
        missing_params = (sid, cut['career_id'], DYNAMIC_MODEL)
        missing = conn.execute('SELECT COUNT(*) ' + missing_query, missing_params).fetchone()[0]
        missing_examples = [row[0] for row in conn.execute('SELECT p.ea_player_id ' + missing_query
                                                         + ' ORDER BY p.ea_player_id LIMIT ?', (*missing_params, EXAMPLE_LIMIT))] if missing else []
        unexpected_query = ('FROM player_dynamic_states d WHERE d.snapshot_id=? AND NOT EXISTS ('
                            'SELECT 1 FROM player_states p WHERE p.snapshot_id=d.snapshot_id AND p.ea_player_id=d.player_ea_id)')
        unexpected = conn.execute('SELECT COUNT(*) ' + unexpected_query, (sid,)).fetchone()[0]
        unexpected_examples = [row[0] for row in conn.execute('SELECT d.player_ea_id ' + unexpected_query
                                                            + ' ORDER BY d.player_ea_id LIMIT ?', (sid, EXAMPLE_LIMIT))] if unexpected else []
        wrong_career = conn.execute('SELECT COUNT(*) FROM player_dynamic_states WHERE snapshot_id=? AND career_id<>?',
                                    (sid, cut['career_id'])).fetchone()[0]
        wrong_career_examples = [row[0] for row in conn.execute(
            'SELECT player_ea_id FROM player_dynamic_states WHERE snapshot_id=? AND career_id<>? ORDER BY player_ea_id LIMIT ?',
            (sid, cut['career_id'], EXAMPLE_LIMIT))] if wrong_career else []
        pending, identity_error = set(), None
        if cut['import_sequence'] is None:
            identity_error = 'missing_import_sequence'
        elif total:
            try:
                identities = PlayerDynamicsService._academy_identities(conn, cut)
                pending = PlayerDynamicsService._pending_identity_estimates(conn, sid, identities)
            except (TypeError, ValueError, AttributeError):
                identity_error = 'unreadable_identity_evidence'
        dynamic_status = ('review' if unexpected or wrong_career else 'empty' if not players and not total else
                          'absent' if not total else 'identity_unverified' if identity_error else
                          'identity_pending' if pending else 'aligned' if not missing else
                          'outdated' if not versions.get(DYNAMIC_MODEL) else 'partial')
        dynamic = {'status': dynamic_status, 'sourcePlayers': players, 'rowsByVersion': versions,
                   'currentPlayerRows': players - missing, 'missingCurrentPlayers': missing,
                   'missingPlayerExamples': missing_examples, 'unexpectedRows': unexpected,
                   'unexpectedPlayerExamples': unexpected_examples, 'wrongCareerRows': wrong_career,
                   'wrongCareerExamples': wrong_career_examples,
                   'identityPendingPlayers': len(pending), 'identityPlayerExamples': sorted(pending)[:EXAMPLE_LIMIT],
                   'identityUnverifiedReason': identity_error}
        league_versions = _versions(conn, 'atlas_league_simulations', sid)
        player_versions = _versions(conn, 'atlas_simulated_player_stats', sid)
        leagues, world_players = sum(league_versions.values()), sum(player_versions.values())
        marker = conn.execute('SELECT model_version,league_row_count,player_row_count FROM atlas_world_simulation_runs '
                              'WHERE snapshot_id=?', (sid,)).fetchone()
        marker = dict(marker) if marker else None
        issues = []
        if marker:
            if marker['league_row_count'] != leagues:
                issues.append('league_row_count_mismatch')
            if marker['player_row_count'] != world_players:
                issues.append('player_row_count_mismatch')
        row_versions = {*league_versions, *player_versions}
        if marker and any(version != marker['model_version'].split('|')[0] for version in row_versions):
            issues.append('world_row_marker_model_mismatch')
        model_match = bool(marker and re.fullmatch(re.escape(WORLD_MODEL) + r'(?:\|visibility-v1:[01])?', marker['model_version']))
        context_match = (marker['model_version'] == context if marker else False) if context is not None else None
        world_status = ('review' if issues else 'unmarked' if not marker and (leagues or world_players) else
                        'absent' if not marker else 'outdated' if not model_match or context_match is False
                        or any(version != WORLD_MODEL for version in row_versions) else 'aligned')
        world = {'status': world_status, 'marker': marker, 'modelMatches': model_match,
                 'contextMatches': context_match, 'leagueRowsByVersion': league_versions,
                 'playerRowsByVersion': player_versions, 'issues': issues}
        review = dynamic_status == 'review' or world_status == 'review'
        pending_cut = not review and (dynamic_status not in ('aligned', 'empty') or world_status != 'aligned')
        counts.update(snapshots=1, dynamicAlignedCuts=int(dynamic_status == 'aligned'),
                      worldAlignedCuts=int(world_status == 'aligned'), reviewCuts=int(review), pendingCuts=int(pending_cut),
                      sourcePlayerRows=players, dynamicRows=total, currentDynamicPlayerRows=players - missing,
                      missingCurrentPlayers=missing, unexpectedDynamicRows=unexpected, wrongCareerRows=wrong_career,
                      identityPendingPlayers=len(pending),
                      worldLeagueRows=leagues, worldPlayerRows=world_players)
        items.append({'careerId': cut['career_id'], 'snapshotId': sid, 'importSequence': cut['import_sequence'],
                      'careerDate': cut['career_date'], 'dynamics': dynamic, 'world': world})
    status = ('empty' if not cuts else 'review' if counts['reviewCuts'] else 'pending' if counts['pendingCuts'] else 'unverified')
    return {'version': VERSION, 'status': status, 'meaning': 'structure_and_versions_only_not_input_freshness',
            'careerId': career_id, 'snapshotId': snapshot_id,
            'models': {'dynamics': DYNAMIC_MODEL, 'world': WORLD_MODEL},
            'worldContext': {'status': context_status, 'expectedVersion': context},
            'inputFingerprint': 'not_available', 'catalogVersion': CATALOG_VERSION, 'catalogSources': ['dynamics', 'world'],
            'counts': dict(counts), 'cuts': items, 'exampleLimit': EXAMPLE_LIMIT,
            'limitations': ['Alinhamento estrutural não comprova atualidade dos derivados.',
                            'A conferência estrutural isolada não certifica entradas, predecessores, aliases ou exports; comprovantes exigem verificação explícita.',
                            'Configuração de visibilidade ausente ou legada, isoladamente, não comprova a opção usada na geração.',
                            'Contagens de mundo são linhas de clubes/jogadores, não ligas nem pessoas únicas.',
                            'A verificação de identidade reutiliza o gate atual de IDs reciclados; não inspeciona todo JSON do cache.',
                            'Somente snapshots existentes no escopo são examinados; registros sem snapshot pai não são atribuídos a uma carreira.',
                            'Nenhum modelo, importação, reparo ou migração de configurações é executado.']}


def derived_state_markdown(report: dict) -> str:
    lines = ['# Conferência dos estados derivados', '', f"Estado: **{report['status']}**.", '',
             'Versão/estrutura alinhadas não comprovam atualidade das entradas.', '',
             f"Contexto de visibilidade: `{report['worldContext']['status']}`; comprovantes da geração "
             + ('conferidos separadamente abaixo.' if report.get('generationReceipts') else 'não conferidos nesta consulta.'), '',
             '| Medida | Quantidade |', '| --- | ---: |']
    lines += [f'| {key} | {value} |' for key, value in report['counts'].items()]
    lines += ['', '## Cortes', '', '| Carreira | Corte | Data | Dinâmica | Atuais / fonte | Mundo | Problemas do mundo |',
              '| ---: | ---: | --- | --- | ---: | --- | --- |']
    for cut in report['cuts']:
        dynamic, world = cut['dynamics'], cut['world']
        lines.append(f"| {cut['careerId']} | {cut['snapshotId']} | {cut['careerDate']} | {dynamic['status']} | "
                     f"{dynamic['currentPlayerRows']} / {dynamic['sourcePlayers']} | {world['status']} | {', '.join(world['issues']) or '—'} |")
    lines += ['', '## Exemplos de jogadores (até 10 por tipo/corte)', '',
              '| Carreira | Corte | Motivo | IDs EA |', '| ---: | ---: | --- | --- |']
    for cut in report['cuts']:
        for field in ('missingPlayerExamples', 'unexpectedPlayerExamples', 'wrongCareerExamples', 'identityPlayerExamples'):
            if cut['dynamics'][field]:
                lines.append(f"| {cut['careerId']} | {cut['snapshotId']} | {field} | "
                             + ', '.join(str(pid) for pid in cut['dynamics'][field]) + ' |')
    if inputs := report.get('inputFingerprints'):
        lines += ['', '## Assinaturas das entradas atuais', '',
                  'Calculadas somente leitura. Não comprovam as entradas usadas na geração do cache.', '',
                  f"Contrato: `{inputs['version']}`; predecessor: `{inputs['predecessorSnapshotId']}`.", '',
                  '| Modelo / componente | SHA-256 | Linhas |', '| --- | --- | ---: |']
        for model in ('world', 'dynamics'):
            lines.append(f"| {model} (total) | `{inputs[model]['sha256']}` | — |")
            for name, component in inputs[model]['components'].items():
                lines.append(f"| {model} / {name} | `{component['sha256']}` | {component.get('rows', '—')} |")
    if receipts := report.get('generationReceipts'):
        lines += ['', '## Comprovantes da geração', '',
                  f"Estado da conferência: **{receipts['status']}**; nós conferidos: {receipts['checkedNodes']}.", '',
                  'Concordância de entradas, saídas e dependências registradas não calibra o modelo nem transforma estimativas em fatos do FC26.', '',
                  '| Corte | Modelo | Estado | Motivos |', '| ---: | --- | --- | --- |']
        lines += [f"| {node['snapshotId']} | {node['kind']} | {node['status']} | {', '.join(node['reasons']) or '—'} |"
                  for node in receipts['nodes']]
    lines += ['', '## Limites', '', *[f'- {value}' for value in report['limitations']], '']
    return '\n'.join(lines)
