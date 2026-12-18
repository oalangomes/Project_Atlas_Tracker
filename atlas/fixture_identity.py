"""Fixture identity checks and observation-scoped metadata, without data repairs."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import json
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import sqlite3

KEY_FIELDS = ('competition_object_id', 'date_raw', 'home_team_id', 'away_team_id', 'match_group_id', 'fixture_id')
SHARED_FIELDS = {'competition_object_id': 'competition_object_id',
                 'home_team_ea_id': 'home_team_id', 'away_team_ea_id': 'away_team_id'}


def _key_components(key: Any) -> dict[str, int | None] | None:
    if not isinstance(key, str) or not re.fullmatch(r'\d+:\d+:\d+:\d+:(?:-?\d+)?:(?:-?\d+)?', key):
        return None
    try:
        values = [int(part) if part else None for part in key.split(':')]
    except ValueError:
        return None
    return dict(zip(KEY_FIELDS, values))


def canonical_fixture_identity(key: Any) -> dict[str, int | None] | None:
    """Mirror make_fixture_key; incomplete or unfamiliar keys remain unverified.

    Competition, raw date and both teams must be positive integers. The last two
    slots may be empty or signed integers, including the exporter's zero fixture ID.
    This is a format/identity check, not calendar-date or event validation.
    """
    values = _key_components(key)
    if values is None or any(values[field] is None or values[field] <= 0 for field in KEY_FIELDS[:4]):
        return None
    return values


def unverified_fixture_key_reason(key: Any) -> str:
    values = _key_components(key)
    if values is None:
        return 'unrecognized_format'
    if values['competition_object_id'] <= 0:
        return 'unresolved_competition'
    if values['date_raw'] <= 0:
        return 'unresolved_date'
    if values['home_team_id'] <= 0 or values['away_team_id'] <= 0:
        return 'unresolved_teams'
    return 'resolved'


def parse_fixture_integer(value: Any) -> int | None:
    """Parse an exact SQLite integer for fixture IDs or scores, without truncation."""
    try:
        if _missing(value):
            return None
        number = Decimal(str(value).strip())
        if (not number.is_finite() or number < -(2**63) or number > 2**63 - 1
                or number != number.to_integral_value()):
            return None
        return int(number)
    except (TypeError, ValueError, InvalidOperation, OverflowError):
        return None


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _check_components(identity: Mapping | None, values: Mapping) -> tuple[dict | None, list[dict]]:
    if identity is None:
        return None, []
    normalized = {}
    result = []
    for field in KEY_FIELDS:
        value = values.get(field)
        number = None if _missing(value) else parse_fixture_integer(value)
        normalized[field] = number
        if not _missing(value):
            if number is None or number != identity[field]:
                result.append({'field': field, 'expected': identity[field], 'actual': number})
    return normalized, result


def check_fixture_identity(key: Any, values: Mapping) -> tuple[dict | None, list[dict]]:
    """Return exact provided values and conflicts; unfamiliar keys yield (None, []).

    Missing columns remain None. No value is borrowed from the key or from another
    observation, including when the key contains unresolved team slots.
    """
    return _check_components(_key_components(key), values)


def observed_fixture_metadata(raw: Any) -> dict[str, int | None]:
    """Read only the selected observation; shared upserts can contain later values.

    Neither missing fields nor malformed legacy payloads certify a shared value.
    Keep absence explicit and preserve the presentation's separate club fallback.
    """
    values = raw if isinstance(raw, Mapping) else {}
    return {'static_competition_id': parse_fixture_integer(values.get('competition_id')),
            'stadium_ea_id': parse_fixture_integer(values.get('stadium_id'))}


def audit_fixture_identity(conn: sqlite3.Connection, career_id: int | None = None) -> dict:
    """Read bounded batches in the caller's read transaction; never generate models."""
    if career_id is not None:
        if career_id <= 0 or not conn.execute('SELECT 1 FROM careers WHERE id=?', (career_id,)).fetchone():
            raise ValueError('Career not found')
    counts = Counter({key: 0 for key in ('fixtures', 'canonicalFixtureKeys', 'unverifiedFixtureKeys',
                                        'observations', 'canonicalObservations', 'unverifiedObservations')})
    conflicts = Counter()
    missing = Counter()
    unverified = Counter()
    examples = []
    unverified_examples = []
    metadata = defaultdict(set)
    identities = {}

    def issue(kind, fixture, snapshot=None, field=None):
        conflicts[kind] += 1
        if len(examples) < 10:
            examples.append({'kind': kind, 'fixtureId': fixture, 'snapshotId': snapshot, 'field': field})

    fixtures = conn.execute(
        'SELECT id,fixture_key,competition_object_id,home_team_ea_id,away_team_ea_id FROM fixtures '
        + ('WHERE career_id=? ' if career_id is not None else '') + 'ORDER BY id',
        (career_id,) if career_id is not None else (),
    )
    while batch := fixtures.fetchmany(500):
        for row in batch:
            counts['fixtures'] += 1
            identity = _key_components(row['fixture_key'])
            identities[row['id']] = identity
            resolved = canonical_fixture_identity(row['fixture_key']) is not None
            counts['canonicalFixtureKeys' if resolved else 'unverifiedFixtureKeys'] += 1
            if not resolved:
                reason = unverified_fixture_key_reason(row['fixture_key'])
                unverified[reason] += 1
                if len(unverified_examples) < 10:
                    unverified_examples.append({'fixtureId': row['id'], 'reason': reason})
            if identity:
                for column, key in SHARED_FIELDS.items():
                    if row[column] is not None and row[column] != identity[key]:
                        issue('shared_identity_mismatch', row['id'], field=column)
                    elif row[column] is None:
                        missing['shared.' + column] += 1

    observations = conn.execute(
        'SELECT fo.fixture_id,fo.snapshot_id,fo.fixture_key,fo.raw_json,s.career_id observed_career,'
        'f.career_id fixture_career,f.fixture_key shared_key FROM fixture_observations fo '
        'LEFT JOIN snapshots s ON s.id=fo.snapshot_id LEFT JOIN fixtures f ON f.id=fo.fixture_id '
        + ('WHERE s.career_id=? ' if career_id is not None else '') + 'ORDER BY fo.snapshot_id,fo.fixture_id',
        (career_id,) if career_id is not None else (),
    )
    while batch := observations.fetchmany(500):
        for row in batch:
            counts['observations'] += 1
            fid, sid = row['fixture_id'], row['snapshot_id']
            if row['fixture_career'] is None or row['observed_career'] is None:
                issue('missing_parent', fid, sid)
            elif row['fixture_career'] != row['observed_career']:
                issue('career_mismatch', fid, sid)
            if row['fixture_key'] != row['shared_key']:
                issue('observation_key_mismatch', fid, sid)
            identity = (identities[fid] if fid in identities and row['fixture_key'] == row['shared_key']
                        else _key_components(row['fixture_key']))
            resolved = identity is not None and all(identity[field] is not None and identity[field] > 0 for field in KEY_FIELDS[:4])
            counts['canonicalObservations' if resolved else 'unverifiedObservations'] += 1
            try:
                raw = json.loads(row['raw_json'])
            except (TypeError, ValueError):
                issue('unreadable_payload', fid, sid)
                continue
            if not isinstance(raw, dict):
                issue('invalid_payload_shape', fid, sid)
                continue
            if identity:
                for field in KEY_FIELDS:
                    value = raw.get(field)
                    if _missing(value):
                        missing['observed.' + field] += 1
                for conflict in _check_components(identity, raw)[1]:
                    issue('observed_identity_mismatch', fid, sid, conflict['field'])
            for field in ('competition_id', 'stadium_id'):
                seen = metadata[(fid, field)]
                if len(seen) < 2:
                    seen.add(parse_fixture_integer(raw.get(field)))

    variations = {field: sum(len(values) > 1 for (fid, column), values in metadata.items() if column == field)
                  for field in ('competition_id', 'stadium_id')}
    status = ('review' if conflicts else 'partial' if counts['unverifiedFixtureKeys'] or counts['unverifiedObservations']
              or (counts['fixtures'] and not counts['observations'])
              else 'consistent' if counts['fixtures'] else 'empty')
    return {'version': 'atlas-fixture-identity-audit-v1', 'careerId': career_id, 'status': status,
            'meaning': 'identity_consistency_only_not_derived_freshness', 'catalogSource': 'fixtures', 'counts': dict(counts),
            'conflicts': dict(conflicts), 'missingFields': dict(missing), 'examples': examples,
            'unverifiedReasons': dict(unverified), 'unverifiedExamples': unverified_examples,
            'exampleLimit': 10, 'metadataVariationFixtures': variations,
            'limitations': ['Chaves incompletas ou desconhecidas permanecem sem comprovação.',
                            'Times zero ficam sem identificação; esse estado, por si só, não é conflito.',
                            'Campos ausentes são separados; uma chave completa ainda pode conter a identidade.',
                            'Variações de competição estática/estádio são observações, não conflitos de identidade.',
                            'A auditoria não valida placares, eventos, exports, entradas de modelos ou caches derivados.']}


def fixture_identity_markdown(report: dict) -> str:
    lines = ['# Conferência de identidade de fixtures', '',
             f"Estado: **{report['status']}** · carreira: **{report['careerId'] if report['careerId'] is not None else 'todas'}**.", '',
             'Confere identidade e coerência das fontes; não comprova a validade dos derivados.', '',
             '| Medida | Quantidade |', '| --- | ---: |']
    for key, value in report['counts'].items():
        lines.append(f'| {key} | {value} |')
    lines += ['', '## Conflitos', '']
    if report['conflicts']:
        lines += [f'- {key}: {value}' for key, value in report['conflicts'].items()]
    else:
        lines.append('Nenhum conflito encontrado no escopo lido.')
    if report['examples']:
        lines += ['', '## Exemplos (até 10)', '', '| Tipo | Fixture | Corte | Campo |', '| --- | ---: | ---: | --- |']
        for item in report['examples']:
            lines.append(f"| {item['kind']} | {item['fixtureId']} | {item['snapshotId'] if item['snapshotId'] is not None else '—'} | {item['field'] or '—'} |")
    lines += ['', '## Campos ausentes', '']
    lines += ([f'- {key}: {value}' for key, value in report['missingFields'].items()]
              or ['Nenhum campo ausente nos registros com chave reconhecida.'])
    lines += ['', '## Identidades sem comprovação', '']
    lines += ([f'- {key}: {value}' for key, value in report['unverifiedReasons'].items()]
              or ['Nenhuma chave incompleta ou desconhecida no escopo.'])
    if report['unverifiedExamples']:
        lines += ['', 'Exemplos (IDs): ' + ', '.join(str(item['fixtureId']) for item in report['unverifiedExamples']) + '.']
    lines += ['', '## Variações de metadados por fixture', '']
    lines += [f'- {key}: {value}' for key, value in report['metadataVariationFixtures'].items()]
    lines += ['', '## Limites', '', *[f'- {item}' for item in report['limitations']], '']
    return '\n'.join(lines)
