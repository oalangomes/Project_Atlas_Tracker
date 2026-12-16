"""Read committed package references before optional reset file cleanup.

This never repairs the registry or initializes another workspace database.
Identity alone does not confer ownership of a shared export package.
"""
from contextlib import closing
from pathlib import Path
import json
import re
import sqlite3

from .paths import _registry_valid, _safe_workspace_data_dir, workspace_registry_path


TABLES = {'Snapshots': 'snapshots', 'MatchStats': 'match_stat_exports'}


def package_candidates(kind, raw, root, career_id):
    name = Path(raw).name
    candidates = [Path(raw), root / 'ready' / name, root / 'imported' / name]
    if kind == 'Snapshots':
        candidates.append(root / 'imported' / str(career_id) / name)
    return candidates


def package_root(snapshot_root, kind):
    snapshot_root = Path(snapshot_root)
    shared = snapshot_root.parent if snapshot_root.name.casefold() == 'snapshots' else snapshot_root
    return snapshot_root if kind == 'Snapshots' else shared / 'MatchStats'


class RawPackageUsage:
    """A per-operation inventory of physical references, including archived saves."""
    def __init__(self, database_path, snapshot_root, items):
        self.references = {}
        self.issues = []
        self.resolved_paths = {}
        families = {kind for kind, row, _ in items if kind in TABLES
                    and re.fullmatch('[a-fA-F0-9]{64}', str(row.get('content_hash') or ''))}
        if not families:
            return
        current = Path(database_path).resolve()
        records = [(current, 'current workspace', snapshot_root)]
        publications = []
        try:
            from scripts.atlas_cycle9_authority import Authority

            registry_path = workspace_registry_path()
            registry = json.loads(registry_path.read_text(encoding='utf-8-sig'))
            if not _registry_valid(registry):
                raise ValueError('invalid registry')
            seen = set()
            for record in registry['workspaces']:
                if not isinstance(record, dict) or not record.get('id') or record['id'] in seen:
                    raise ValueError('invalid workspace record')
                if record['id'] != 'main' and not re.fullmatch('ws_[0-9a-f]{12}', str(record['id'])):
                    raise ValueError('invalid workspace ID')
                seen.add(record['id'])
                workspace_id = record['id']
                profile = _safe_workspace_data_dir(record, base=registry_path.parent)
                try:
                    authority = Authority.for_workspace(profile, workspace_id)
                    if authority is None:
                        path = (profile / 'atlas_tracker.sqlite3').resolve()
                    else:
                        generation = authority.current()
                        publications.append((workspace_id, authority, generation))
                        path = generation.path
                except (OSError, sqlite3.Error, ValueError, RuntimeError):
                    self.issues.append(f'package usage could not be verified in {workspace_id}')
                    continue
                if path != current:
                    records.append((path, workspace_id, record.get('snapshotRoot')))
        except (OSError, ValueError, TypeError, RuntimeError):
            self.issues.append('workspace registry could not be verified')
            return

        visited = set()
        for path, label, root in records:
            if path in visited:
                continue
            visited.add(path)
            try:
                with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)) as conn:
                    conn.row_factory = sqlite3.Row
                    conn.execute('PRAGMA query_only=ON')
                    conn.execute('BEGIN')
                    for kind, table in TABLES.items():
                        if kind not in families or not conn.execute(
                                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                            continue
                        # A recorded physical path remains a reference even if
                        # its bytes/hash have subsequently changed. Read only
                        # package metadata, never player payloads or other facts.
                        for row in conn.execute(f'SELECT content_hash,source_path,career_id FROM {table} '
                                                'ORDER BY rowid'):
                            self.references.setdefault(kind, []).append(
                                (label, root, row['source_path'], row['career_id'], row['content_hash']))
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                self.issues.append(f'package usage could not be verified in {label}')

        for workspace_id, authority, generation in publications:
            try:
                if authority.current() == generation:
                    continue
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                pass
            self.issues.append(f'package usage could not be verified in {workspace_id}')

    def preservation_reason(self, kind, row, source):
        if self.issues:
            return '; '.join(self.issues)
        for label, snapshot_root, raw, career_id, digest in self.references.get(kind, []):
            same_hash = str(digest or '').lower() == str(row.get('content_hash') or '').lower()
            if not raw:
                if same_hash:
                    return f'package location is unknown in {label}'
                continue
            try:
                raw_path = Path(raw)
                if not raw_path.is_absolute() and same_hash:
                    return f'package location is relative in {label}'
                candidates = [raw_path]
                if snapshot_root:
                    candidates = package_candidates(kind, raw, package_root(snapshot_root, kind), career_id)
                for candidate in candidates:
                    if candidate.anchor.casefold() != source.anchor.casefold():
                        continue
                    if candidate not in self.resolved_paths:
                        self.resolved_paths[candidate] = candidate.resolve()
                    if self.resolved_paths[candidate] == source:
                        return f'package path is still referenced by {label}'
                if not snapshot_root and same_hash:
                    return f'package fallback location is unknown in {label}'
            except (OSError, TypeError, ValueError, RuntimeError):
                return f'package location could not be verified in {label}'
        return None
