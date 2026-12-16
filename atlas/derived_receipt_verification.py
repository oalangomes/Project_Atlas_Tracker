"""Read-only verification of recorded generation input/output and dependency graphs."""
from __future__ import annotations

import json
import re
import sqlite3

from .derived_receipts import (VERSION, historical_pending_available, receipt_storage_available,
                               output_fingerprint, output_issues)


def verify_generation_receipts(conn, snapshot_id, *, settings, include_inputs=False):
    """Verify the recorded dependency graph in one read; never generate or backfill."""
    return _read_receipts(conn, snapshot_id, settings, include_inputs)


def verify_generation_receipt_scope(conn, snapshot_ids, *, settings):
    """Inspect explicit cuts of one career, sharing dependency/input memoization."""
    ids = list(dict.fromkeys(snapshot_ids))
    if not ids or any(type(sid) is not int or sid <= 0 for sid in ids):
        raise ValueError('Receipt scope requires positive snapshot IDs')
    return _read_receipts(conn, ids[-1], settings, False, scope=ids)


def _read_receipts(conn, snapshot_id, settings, include_inputs, scope=None):
    if not isinstance(settings, dict):
        raise ValueError('Receipt verification requires explicit settings')
    factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    conn.execute('SAVEPOINT atlas_verify_generation_receipts')
    try:
        return _verify(conn, snapshot_id, dict(settings), include_inputs, scope)
    finally:
        conn.execute('RELEASE SAVEPOINT atlas_verify_generation_receipts')
        conn.row_factory = factory


def _status(statuses):
    statuses = set(statuses)
    return next((value for value in ('review', 'stale', 'incompatible') if value in statuses),
                'verified' if statuses == {'verified'} else 'pending')


def _verify(conn, snapshot_id, settings, include_inputs, scope):
    from .derived_inputs import VERSION as INPUT_VERSION, _value, derived_input_fingerprints, world_input_fingerprint
    from .player_dynamics import MODEL_ID as DYNAMIC_MODEL
    from .world_simulation import MODEL_ID as WORLD_MODEL
    from .settings import SettingsService
    root = conn.execute('SELECT career_id FROM snapshots WHERE id=?', (snapshot_id,)).fetchone()
    if root is None or snapshot_id <= 0:
        raise ValueError('Receipt verification requires an existing snapshot')
    if scope is not None:
        selected = conn.execute('SELECT id,career_id FROM snapshots WHERE id IN '
                                '(SELECT value FROM json_each(?))', (json.dumps(scope),)).fetchall()
        if len(selected) != len(scope) or any(row['career_id'] != root['career_id'] for row in selected):
            raise ValueError('Receipt scope requires existing snapshots of one career')
    context = SettingsService.world_context_from_payload(settings, WORLD_MODEL)
    available = receipt_storage_available(conn)
    pending = ({row[0] for row in conn.execute(
        'SELECT p.snapshot_id FROM derived_historical_pending p JOIN snapshots s ON s.id=p.snapshot_id '
        'WHERE s.career_id=?', (root['career_id'],))} if historical_pending_available(conn) else set())
    cache, nodes, visiting = {}, {}, set()
    if include_inputs:
        cache[snapshot_id] = derived_input_fingerprints(conn, snapshot_id, settings=settings)

    def fingerprints(sid, kind):
        if sid not in cache or kind not in cache[sid]:
            cache[sid] = (derived_input_fingerprints(conn, sid, settings=settings) if kind == 'dynamics' else
                          world_input_fingerprint(conn, sid, cache_context=context))
        return cache[sid]

    def load(sid, kind):
        return (conn.execute('SELECT * FROM derived_generation_receipts WHERE snapshot_id=? AND kind=?',
                             (sid, kind)).fetchone() if available else None)

    def sha(value):
        return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None

    def visit(sid, kind):
        key = sid, kind
        if key in nodes:
            return nodes[key]
        result = {'snapshotId': sid, 'kind': kind, 'status': 'missing', 'reasons': [], 'dependencies': []}
        if sid in pending:
            result['recoveryStatus'] = 'pending'
        row = load(sid, kind)
        if row is None:
            result['reasons'] = ['receipt_not_recorded' if available else 'receipt_storage_unavailable']
            nodes[key] = result
            return result
        if key in visiting:
            result.update(status='review', reasons=['cyclic_receipt_lineage'])
            return result
        visiting.add(key)
        model = WORLD_MODEL if kind == 'world' else DYNAMIC_MODEL
        try:
            if row['receipt_version'] != VERSION or row['input_version'] != INPUT_VERSION or row['model_version'] != model:
                result.update(status='incompatible', reasons=['unsupported_receipt_contract_or_model'])
                return result
            payload = json.loads(row['payload_json'])
            if (not isinstance(payload, dict) or not sha(row['receipt_sha256']) or
                    _value(payload)['sha256'] != row['receipt_sha256']):
                raise ValueError('Receipt payload hash mismatch')
            for name, expected in (('version', VERSION), ('inputVersion', INPUT_VERSION), ('snapshotId', sid),
                                   ('careerId', root['career_id']), ('kind', kind), ('modelVersion', model)):
                if payload.get(name) != expected:
                    raise ValueError('Receipt scope mismatch')
            if row['career_id'] != root['career_id'] or type(payload['snapshotId']) is not int or type(payload['careerId']) is not int:
                raise ValueError('Receipt career mismatch')
            for family in ('inputs', 'outputs'):
                part = payload[family]
                if (not isinstance(part, dict) or not isinstance(part['components'], dict) or
                        not sha(part['sha256']) or _value(part['components'])['sha256'] != part['sha256']):
                    raise ValueError('Receipt component hash mismatch')
            if not isinstance(payload['lineage'], dict) or not isinstance(payload['context'], dict):
                raise ValueError('Unreadable receipt metadata')
            result['receiptSha256'] = row['receipt_sha256']
            inputs = fingerprints(sid, kind)
            output = output_fingerprint(conn, sid, kind)
            matches = inputs[kind]['sha256'] == payload['inputs']['sha256'], output['sha256'] == payload['outputs']['sha256']
            result.update(inputMatches=matches[0], outputMatches=matches[1])
            for family, actual in (('inputs', inputs[kind]), ('outputs', output)):
                old_parts, new_parts = payload[family]['components'], actual['components']
                result['changed' + family.title() + 'Components'] = sorted(
                    name for name in old_parts.keys() | new_parts.keys() if old_parts.get(name) != new_parts.get(name))
            if not all(matches):
                result.update(status='stale', reasons=[name + '_changed' for name, match in zip(('inputs', 'outputs'), matches) if not match])
                return result
            issues = output_issues(conn, sid, kind, payload['context'])
            if issues:
                result.update(status='review', reasons=issues)
                return result
            expected = {}
            if kind == 'dynamics':
                expected['world'] = (sid, 'world')
                parent = inputs['predecessorSnapshotId']
                expected['predecessor'] = (parent, 'dynamics') if parent is not None else None
            if payload['lineage'].keys() != expected.keys():
                raise ValueError('Receipt lineage fields mismatch')
            for name, dependency in expected.items():
                reference = payload['lineage'][name]
                if dependency is None:
                    if reference is not None:
                        result['reasons'].append('lineage_scope_changed')
                    continue
                dsid, dkind = dependency
                if (not isinstance(reference, dict) or type(reference.get('snapshotId')) is not int or
                        reference.get('snapshotId') != dsid or reference.get('kind') != dkind):
                    result['reasons'].append('lineage_scope_changed')
                    continue
                captured = reference.get('receiptSha256')
                if captured is None:
                    result['dependencies'].append({'name': name, 'snapshotId': dsid, 'kind': dkind, 'status': 'missing_at_generation'})
                    continue
                if not sha(captured):
                    raise ValueError('Malformed dependency reference')
                current = load(dsid, dkind)
                if current is not None and current['receipt_sha256'] != captured:
                    result['reasons'].append('dependency_receipt_changed')
                    continue
                parent_result = visit(dsid, dkind)
                result['dependencies'].append({'name': name, 'snapshotId': dsid, 'kind': dkind, 'status': parent_result['status']})
            if result['reasons']:
                result['status'] = 'stale'
            elif any(item['status'] != 'verified' for item in result['dependencies']):
                result.update(status='dependencies_unverified', reasons=['dependency_evidence_not_verified'])
            elif sid in pending:
                result.update(status='stale', reasons=['historical_recovery_pending'])
            else:
                result['status'] = 'verified'
            return result
        except (KeyError, TypeError, ValueError, AttributeError, sqlite3.Error):
            result.update(status='review', reasons=['unreadable_or_inconsistent_receipt_evidence'])
            return result
        finally:
            visiting.discard(key)
            nodes[key] = result

    # Dynamics visits its world and predecessor. Memoization hashes each cut once.
    if scope is not None:
        cuts = []
        for sid in reversed(scope):
            dynamic, world = visit(sid, 'dynamics'), visit(sid, 'world')
            cut = {'snapshotId': sid, 'status': _status((dynamic['status'], world['status'])),
                   'world': world, 'dynamics': dynamic}
            if sid in pending:
                cut['recoveryStatus'] = 'pending'
            cuts.append(cut)
        by_id = {cut['snapshotId']: cut for cut in cuts}
        return {'version': VERSION, 'careerId': root['career_id'], 'status': _status(cut['status'] for cut in cuts),
                'checkedNodes': len(nodes), 'nodes': [nodes[key] for key in sorted(nodes)],
                'cuts': [by_id[sid] for sid in scope]}
    dynamic, world = visit(snapshot_id, 'dynamics'), visit(snapshot_id, 'world')
    status = _status((dynamic['status'], world['status']))
    report = {'version': VERSION, 'snapshotId': snapshot_id, 'careerId': root['career_id'], 'status': status,
            'meaning': 'recorded_input_output_and_dependency_concordance_not_model_calibration',
            'world': world, 'dynamics': dynamic, 'checkedNodes': len(nodes),
            'nodes': [nodes[key] for key in sorted(nodes)]}
    if include_inputs:
        report['currentInputs'] = cache[snapshot_id]
    if snapshot_id in pending:
        report['recoveryStatus'] = 'pending'
    return report
