"""Writable B/TEXT + ATJ/zlib within one disposable Atlas SQLite database."""
from contextlib import closing, contextmanager
from hashlib import sha256
from itertools import zip_longest
import sqlite3

from atlas.db import Database, SCHEMA_VERSION
from atlas.derived_legacy_review import preserve_legacy_review_revision
from atlas.importer import SnapshotImporter
from atlas.json_storage_codec import pack_json_text, unpack_json_text
from scripts.atlas_cycle5_publication import Publication
from scripts.storage_codec_prototype import COLUMNS
from scripts.storage_player_states_prototype import (
    FIELDS, READ_CUT, RecentVersions, _schema, _source_cut, append_identity_batches, cut_identities,
    load_identity_checkpoint, save_identity_checkpoint,
)


def _views(conn):
    conn.create_function("atlas_unpack", 1, unpack_json_text, deterministic=True)
    direct = {"ea_player_id", "display_name", "team_ea_id"}
    fields = ",".join(f"o.{field}" if field in direct else
                      f"(SELECT v.{field} FROM main.versions v WHERE v.id=o.version_id) AS {field}"
                      for field in FIELDS)
    conn.execute(f"CREATE TEMP VIEW player_states AS SELECT o.snapshot_id,{fields} FROM main.observations o")
    fields = ",".join(f"atlas_unpack({field}) AS {field}" if field in ("stats_json", "breakdown_json")
                      else field for field in COLUMNS)
    conn.execute(f"CREATE TEMP VIEW player_dynamic_states AS SELECT {fields} FROM main.player_dynamic_states")


def install_database(path, *, source=None, static=None, packed=None):
    """Create H at a new path, using staged artifacts or converting one native copy."""
    if (static is None) != (packed is None) or (static is not None and source is None):
        raise ValueError("Both staged artifacts require the same native source.")
    direct = source is not None and static is None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    if source is not None:
        with closing(sqlite3.connect(source.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as original:
            if original.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
                raise ValueError("Only a native Layout A source can be converted to H.")
            with closing(sqlite3.connect(path)) as target:
                original.backup(target)
    if direct or source is None:
        # The legacy source remains intact during an offline conversion.
        Database(path, backup_before_schema_upgrade=not direct)
    with closing(sqlite3.connect(path.as_uri(), uri=True)) as dest:
        if static is not None:
            dest.execute("ATTACH DATABASE ? AS staged", (static.as_uri() + "?mode=ro&immutable=1",))
            dest.execute("ATTACH DATABASE ? AS encoded", (packed.as_uri() + "?mode=ro&immutable=1",))
        dest.execute("PRAGMA journal_mode=WAL")
        dest.execute("PRAGMA foreign_keys=ON")
        dest.execute("BEGIN IMMEDIATE")
        with dest, preserve_legacy_review_revision(dest):
            dest.execute("CREATE UNIQUE INDEX hybrid_snapshot_scope ON snapshots(id,career_id)")
            _schema(dest, True, False, integrated=True)
            dest.execute("CREATE TABLE hybrid_writes (id INTEGER PRIMARY KEY CHECK(id=1), epoch INTEGER NOT NULL)")
            dest.execute("INSERT INTO hybrid_writes VALUES(1,0)")
            original_signature = None
            if direct:
                original_signature = _logical_signatures(dest)
                _convert_native_rows(dest)
            if static is not None:
                dest.execute("INSERT INTO cuts SELECT snapshot_id,career_id,sequence,complete_rows FROM staged.cuts")
                dest.execute("INSERT INTO versions SELECT * FROM staged.versions")
                dest.execute("INSERT INTO observations SELECT * FROM staged.observations")
                dest.execute("INSERT INTO experiment SELECT * FROM staged.experiment WHERE key LIKE 'identity-prefix-v1:%'")
                dest.execute("""UPDATE main.player_dynamic_states
                    SET (stats_json,breakdown_json)=(SELECT stats_json,breakdown_json FROM encoded.states WHERE id=player_dynamic_states.id)""")
                _views(dest)
                pairs = (("player_states", "snapshot_id,ea_player_id"), ("player_dynamic_states", "id"))
                with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
                    for table, order in pairs:
                        statement = f"SELECT * FROM {table} ORDER BY {order}"
                        if any(before != after for before, after in zip_longest(original.execute(statement), dest.execute(statement))):
                            raise ValueError(f"Writable conversion differs in {table}")
                dest.execute("DROP VIEW temp.player_states")
                dest.execute("DROP VIEW temp.player_dynamic_states")
            if source is not None:
                trigger = dest.execute("SELECT sql FROM sqlite_schema WHERE name='immutable_player_states_delete'").fetchone()
                if trigger:
                    dest.execute("DROP TRIGGER immutable_player_states_delete")
                dest.execute("DELETE FROM main.player_states")
                if trigger:
                    dest.execute(trigger[0])
            # Keep an empty canonical schema for generation fingerprints. The
            # trigger makes a missed adapter fail rather than create a second copy.
            dest.execute("""CREATE TRIGGER hybrid_no_plain_static BEFORE INSERT ON main.player_states
                BEGIN SELECT RAISE(ABORT,'Use the hybrid static writer'); END""")
            for event in ("INSERT", "UPDATE"):
                dest.execute(f"""CREATE TRIGGER hybrid_dynamic_{event.lower()} BEFORE {event} ON main.player_dynamic_states
                    WHEN typeof(NEW.stats_json)<>'blob' OR typeof(NEW.breakdown_json)<>'blob'
                    BEGIN SELECT RAISE(ABORT,'Use the hybrid dynamic codec'); END""")
            if direct:
                _views(dest)
                if _logical_signatures(dest) != original_signature:
                    raise ValueError("Single-file conversion differs from the upgraded native data")
                dest.execute("DROP VIEW temp.player_states")
                dest.execute("DROP VIEW temp.player_dynamic_states")
            if dest.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("Writable conversion has foreign key violations")
        if source is not None:
            dest.execute("VACUUM")
    return HybridDatabase(path)


def _logical_signatures(conn):
    excluded = {"cuts", "versions", "observations", "experiment", "hybrid_writes"}
    tables = conn.execute("SELECT name FROM main.sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    hashes = {}
    for (table,) in tables:
        if table in excluded:
            continue
        quoted = '"' + table.replace('"', '""') + '"'
        keys = sorted((r[5], r[1]) for r in conn.execute(f"PRAGMA main.table_info({quoted})") if r[5])
        order = ",".join('"' + name.replace('"', '""') + '"' for _, name in keys) or "rowid"
        digest = sha256()
        for row in conn.execute(f"SELECT * FROM {quoted} ORDER BY {order}"):
            digest.update(repr(tuple(row)).encode("utf-8") + b"\n")
        hashes[table] = digest.hexdigest()
    return hashes


def _convert_native_rows(conn):
    identities, versions = {}, RecentVersions()
    scopes = {}
    for snapshot, career, sequence, content_hash in conn.execute(
        "SELECT id,career_id,import_sequence,content_hash FROM snapshots ORDER BY career_id,import_sequence,id"
    ):
        conn.execute("INSERT INTO cuts VALUES(?,?,?,0)", (snapshot, career, sequence))
        rows = _source_cut(conn, snapshot, career, identities, True)
        counters = dict(hashes=0, versionLookups=0, newVersions=0, unchanged=0)
        count = append_identity_batches(conn, rows, snapshot, career, versions, counters)
        conn.execute("UPDATE cuts SET complete_rows=? WHERE snapshot_id=?", (count, snapshot))
        scopes.setdefault(career, []).append((snapshot, content_hash))
    for career, prefix in scopes.items():
        save_identity_checkpoint(conn, career, prefix, identities)
    conn.create_function("atlas_pack", 1, pack_json_text, deterministic=True)
    conn.execute("""UPDATE main.player_dynamic_states
                     SET stats_json=atlas_pack(stats_json), breakdown_json=atlas_pack(breakdown_json)""")


class HybridDatabase(Database):
    encode_dynamic_payload = staticmethod(pack_json_text)
    authority = None

    def initialize(self):
        # The constructor can only reopen a prepared experimental database.
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            marker = conn.execute("SELECT epoch FROM hybrid_writes WHERE id=1").fetchone()
            version = conn.execute("SELECT value FROM app_meta WHERE key='schema_version'").fetchone()
            if marker is None or version is None or int(version[0]) != SCHEMA_VERSION:
                raise ValueError("The hybrid generation must use the current Atlas schema.")

    def connect(self):
        conn = super().connect()
        try:
            read_only = conn.execute("PRAGMA query_only").fetchone()[0]
            if read_only:
                conn.execute("PRAGMA query_only=OFF")
            # SQLite resolves functions used by a trigger before evaluating
            # its WHEN predicate. Ordinary H writers must resolve the guard,
            # even when the row is outside the save cohort's resources.
            conn.create_function("atlas_save_cohort_writer", 0, lambda: 0)
            _views(conn)
            if read_only:
                conn.execute("PRAGMA query_only=ON")
            return conn
        except BaseException:
            conn.close()
            raise

    @contextmanager
    def write_guard(self):
        with super().write_guard():
            if self.authority is not None and self.authority.active is not self:
                raise RuntimeError("Hybrid generation no longer accepts writers")
            yield

    @contextmanager
    def transaction(self):
        with super().transaction() as conn:
            yield conn
            conn.execute("UPDATE hybrid_writes SET epoch=epoch+1 WHERE id=1")


class HybridImporter(SnapshotImporter):
    def __init__(self, database, validator, *, profile_database=None):
        super().__init__(database, validator, profile_database=profile_database)
        self.cached_prefix = {}
        self.last_write = []

    def _persist_player_states(self, conn, career_id, snapshot_id, players):
        if len({row[2] for row in players}) != len(players):
            raise sqlite3.IntegrityError("Duplicate EA ID in hybrid snapshot")
        scope = [(row["id"], row["content_hash"]) for row in self._chronological_snapshots(conn, career_id)]
        start = next(index for index, (sid, _) in enumerate(scope) if sid == snapshot_id)
        prefix, suffix = scope[:start], scope[start:]
        cached, identities, recent = self.cached_prefix.pop(career_id, (None, {}, RecentVersions()))
        # The cache is disposable. In particular, an aborted commit cannot
        # match the committed prefix on the next transaction.
        if cached != prefix:
            identities, recent = load_identity_checkpoint(conn, career_id, prefix), RecentVersions()
            if identities is None:
                identities = {}
                for sid, _ in prefix:
                    for _ in _source_cut(conn, sid, career_id, identities, True):
                        pass
        self.last_write = []
        for seq, (sid, _) in enumerate(suffix, start=start + 1):
            if sid == snapshot_id:
                conn.execute("INSERT INTO cuts VALUES(?,?,?,0)", (sid, career_id, seq))
                youth = {row[0]: (row[1], row[2]) for row in conn.execute(
                    "SELECT player_ea_id,display_name,raw_json FROM youth_player_states WHERE snapshot_id=?", (sid,))}
                rows = cut_identities(sorted(players, key=lambda row: row[2]), sid, career_id, identities, youth)
            else:
                historical = list(_source_cut(conn, sid, career_id, identities, True))
                conn.execute("DELETE FROM observations WHERE snapshot_id=?", (sid,))
                rows = iter(historical)
            counters = dict(hashes=0, versionLookups=0, newVersions=0, unchanged=0)
            count = append_identity_batches(conn, rows, sid, career_id, recent, counters)
            conn.execute("UPDATE cuts SET sequence=?,complete_rows=? WHERE snapshot_id=?", (seq, count, sid))
            self.last_write.append({"snapshot": sid, "rows": count, **counters})
        if len(suffix) > 1:
            conn.execute("DELETE FROM versions WHERE career_id=? AND id NOT IN (SELECT version_id FROM observations)", (career_id,))
            recent = RecentVersions()
        save_identity_checkpoint(conn, career_id, scope, identities)
        self.cached_prefix[career_id] = scope, identities, recent


class DirectPublication(Publication):
    """Route a disposable journal to its writable generation across restarts."""

    def _restore_publication(self):
        if self.record.get("writer") != "hybrid" or self.record["state"] != "published":
            return super()._restore_publication()
        self._attach(HybridDatabase(self.directory / self.record["generation"] / "direct.sqlite3"))

    def _attach(self, candidate):
        candidate._write_lock = self.database._write_lock
        candidate.authority = self
        self.active = candidate

    def _prepare_candidate(self, candidate, directory, static, packed):
        direct = install_database(directory / "direct.sqlite3", source=candidate.path, static=static, packed=packed)
        direct.settings_payload = candidate.settings_payload
        with direct.connect() as conn:
            self._verify_receipts(conn, direct.settings_payload)
        return direct, {"writer": "hybrid"}

    def _activate(self, candidate):
        self._attach(candidate)

    def before_writer(self):
        if self.active is not None:
            raise RuntimeError("Source A is retired while the hybrid generation is authoritative")
        super().before_writer()

    def rollback(self):
        with self.database._write_lock:
            if self.active is not None:
                with self.active.connect() as conn:
                    if conn.execute("SELECT epoch FROM hybrid_writes WHERE id=1").fetchone()[0]:
                        raise RuntimeError("Reversal requires reconciliation of committed hybrid writes")
                # Previously admitted readers may finish. Stale writer handles
                # use the same guard and also check that authority is current.
            super().rollback()
