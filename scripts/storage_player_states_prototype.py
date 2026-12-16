"""Physical player_states benchmark on an existing checkpointed Atlas copy."""
from __future__ import annotations

import argparse
from collections import OrderedDict
from contextlib import closing
import ctypes
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import struct
import time
from itertools import islice, zip_longest

from atlas import json_storage_codec
from atlas.player_identity import _fingerprint


FIELDS = ("entity_id", "ea_player_id", "display_name", "team_ea_id", "team_name", "overall",
          "potential", "primary_position", "nationality_id", "contract_valid_until", "height", "weight",
          "preferred_foot_id", "raw_json")
FIELD_TYPES = ("INTEGER NOT NULL", "INTEGER NOT NULL", "TEXT NOT NULL", "INTEGER", "TEXT",
               "INTEGER", "INTEGER", "TEXT", "INTEGER", "TEXT", "INTEGER", "INTEGER", "INTEGER")
ROW = "snapshot_id," + ",".join(FIELDS)
READ_CUT = f"SELECT {ROW} FROM player_states WHERE snapshot_id=? ORDER BY ea_player_id"
VARIANTS = {"A": (False, False), "B": (True, False), "C": (False, True), "D": (True, True)}
FORMAT = 2


class ZstdCodec:
    """Optional, explicitly located native library. This envelope is experimental."""
    header = struct.Struct(">4sI32s")
    magic = b"ATZ\x01"

    def __init__(self, path):
        self._library = ctypes.CDLL(str(path.resolve(strict=True)))
        size, ptr = ctypes.c_size_t, ctypes.c_void_p
        for name, result, args in (
            ("compressBound", size, [size]), ("compress", size, [ptr, size, ptr, size, ctypes.c_int]),
            ("decompress", size, [ptr, size, ptr, size]), ("findFrameCompressedSize", size, [ptr, size]),
            ("isError", ctypes.c_uint, [size]), ("versionString", ctypes.c_char_p, []),
        ):
            function = getattr(self._library, f"ZSTD_{name}")
            function.argtypes, function.restype = args, result
            setattr(self, name, function)
        self.version = self.versionString().decode("ascii")

    def pack_json_text(self, text):
        raw = text.encode()
        if len(raw) > json_storage_codec.MAX_RAW_BYTES:
            raise ValueError("Raw Zstandard payload exceeds the codec limit.")
        dest = ctypes.create_string_buffer(self.compressBound(len(raw)))
        size = self.compress(dest, len(dest), raw, len(raw), 6)
        if self.isError(size):
            raise ValueError("Zstandard compression failed.")
        return self.header.pack(self.magic, len(raw), hashlib.sha256(raw).digest()) + dest.raw[:size]

    def unpack_json_text(self, value):
        if len(value) < self.header.size:
            raise ValueError("Truncated Zstandard payload.")
        magic, expected, digest = self.header.unpack_from(value)
        frame = value[self.header.size:]
        if (magic != self.magic or expected > json_storage_codec.MAX_RAW_BYTES
                or self.findFrameCompressedSize(frame, len(frame)) != len(frame)):
            raise ValueError("Invalid Zstandard frame.")
        dest = ctypes.create_string_buffer(expected)
        size = self.decompress(dest, expected, frame, len(frame))
        if size != expected or hashlib.sha256(dest.raw).digest() != digest:
            raise ValueError("Invalid Zstandard payload checksum or length.")
        return dest.raw.decode()


def _peak_rss_bytes():
    if os.name != "nt":
        import resource
        import sys
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD), ("peak", ctypes.c_size_t),
                    ("remaining", ctypes.c_size_t * 7)]

    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    read = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    read.restype = wintypes.BOOL
    return counters.peak if read(wintypes.HANDLE(-1), ctypes.byref(counters), counters.size) else None


def state_hash(state: tuple) -> bytes:
    return hashlib.sha256(json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode()).digest()


def sample_signature(path: Path) -> tuple[int, int]:
    if any(side.exists() and side.stat().st_size for side in
           (Path(str(path) + "-wal"), Path(str(path) + "-journal"))):
        raise ValueError("Use a checkpointed copy with no pending WAL or journal.")
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def _schema(conn, dedup, compact, *, integrated=False):
    payload_type = "BLOB" if compact else "TEXT"
    fields = ",".join(f"{name} {kind}" for name, kind in zip(FIELDS, (*FIELD_TYPES, f"{payload_type} NOT NULL")))
    # Execute individually so integrated migration can keep DDL and data in one transaction.
    snapshot_fk = ",FOREIGN KEY(snapshot_id,career_id) REFERENCES snapshots(id,career_id)" if integrated else ""
    schema = f"""
        CREATE TABLE experiment(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE cuts(snapshot_id INTEGER PRIMARY KEY, career_id INTEGER NOT NULL, sequence INTEGER NOT NULL,
                          complete_rows INTEGER NOT NULL{snapshot_fk});
    """
    if dedup:
        entity_fk = ",FOREIGN KEY(entity_id) REFERENCES entities(id)" if integrated else ""
        schema += f"""
            CREATE UNIQUE INDEX cuts_scope ON cuts(snapshot_id,career_id);
            CREATE TABLE versions(id INTEGER PRIMARY KEY, career_id INTEGER NOT NULL, incarnation INTEGER NOT NULL,
                                  fingerprint BLOB NOT NULL,{fields},UNIQUE(id,career_id,ea_player_id,incarnation){entity_fk});
            CREATE INDEX versions_lookup ON versions(career_id,incarnation,ea_player_id,fingerprint);
            CREATE TABLE observations(snapshot_id INTEGER NOT NULL,career_id INTEGER NOT NULL,
                                      ea_player_id INTEGER NOT NULL,incarnation INTEGER NOT NULL,
                                      display_name TEXT NOT NULL, team_ea_id INTEGER, version_id INTEGER NOT NULL,
                                      FOREIGN KEY(snapshot_id,career_id) REFERENCES cuts(snapshot_id,career_id),
                                      FOREIGN KEY(version_id,career_id,ea_player_id,incarnation)
                                          REFERENCES versions(id,career_id,ea_player_id,incarnation),
                                      PRIMARY KEY(snapshot_id,ea_player_id));
        """
        if not integrated:
            schema += f"""CREATE VIEW player_states AS
                SELECT o.snapshot_id,v.entity_id,o.ea_player_id,o.display_name,o.team_ea_id,
                       {",".join("v." + key for key in FIELDS[4:])}
                FROM observations o JOIN versions v ON v.id=o.version_id;
            """
    else:
        conn.execute(f"""CREATE TABLE player_states(snapshot_id INTEGER NOT NULL REFERENCES cuts(snapshot_id),{fields},
                         PRIMARY KEY(snapshot_id,ea_player_id))""")
    table = "observations" if dedup else "player_states"
    schema += f"""
        CREATE INDEX player_team ON {table}(snapshot_id,team_ea_id);
        CREATE INDEX player_name ON {table}(snapshot_id,display_name);
        CREATE INDEX player_assignment ON {table}(snapshot_id,ea_player_id,team_ea_id);
    """
    for statement in schema.split(";"):
        if statement.strip():
            conn.execute(statement)


@lru_cache(maxsize=32768)
def _fingerprint_cached(name, nation, raw, youth_name, youth_raw):
    return _fingerprint({"display_name": name, "nationality_id": nation, "raw_json": raw},
                        {"display_name": youth_name, "raw_json": youth_raw})


def _observe_identity(previous, career, ea_id, snapshot, fingerprint):
    key = (career, ea_id)
    start, known = previous.setdefault(key, (snapshot, {}))
    if any(k in known and known[k] != value for k, value in fingerprint.items()):
        start, known = snapshot, {}
        previous[key] = start, known
    known.update(fingerprint)
    return start


def save_identity_checkpoint(conn, career, scope, identities):
    rows = [(ea_id, start, known) for (owner, ea_id), (start, known) in identities.items() if owner == career]
    payload = json.dumps({"scope": scope, "identities": rows}, separators=(",", ":"))
    conn.execute("INSERT OR REPLACE INTO experiment VALUES(?,?)", (f"identity-prefix-v1:{career}", payload))


def load_identity_checkpoint(conn, career, scope):
    row = conn.execute("SELECT value FROM experiment WHERE key=?", (f"identity-prefix-v1:{career}",)).fetchone()
    if row is None:
        return None
    document = json.loads(row[0])
    if [tuple(item) for item in document["scope"]] != scope:
        return None
    return {(career, ea_id): (start, known) for ea_id, start, known in document["identities"]}


def _dec(row, codec):
    return (*row[:-1], codec.unpack_json_text(row[-1])) if codec else row


def _enc(row, codec):
    return (*row[:-1], codec.pack_json_text(row[-1])) if codec else row


VERSION_LOOKUP = f"""SELECT id,{','.join(FIELDS)} FROM versions
        WHERE career_id=? AND incarnation=? AND ea_player_id=? AND fingerprint=?"""
INSERT_VERSION = "INSERT INTO versions VALUES(NULL," + ",".join("?" for _ in range(len(FIELDS) + 3)) + ")"
INSERT_NUMBERED_VERSION = "INSERT INTO versions VALUES(" + ",".join("?" for _ in range(len(FIELDS) + 4)) + ")"
INSERT_OBSERVATION = "INSERT INTO observations VALUES(?,?,?,?,?,?,?)"


def _observe_version(conn, scope, state, codec, cache, fingerprint_of, counters=None):
    career, incarnation = scope
    ea_id = state[1]
    fingerprint = fingerprint_of(state)
    key = (career, incarnation, ea_id, fingerprint)
    hit = cache.get(key) if cache is not None else None
    if hit is not None and hit[0] == state:
        cache.move_to_end(key)
        return hit[1]
    if counters is not None:
        counters["versionLookups"] += 1
    rows = conn.execute(VERSION_LOOKUP, key)
    for version_id, *candidate in rows:
        if _dec(tuple(candidate), codec) == state:
            break
    else:
        if counters is not None:
            counters["newVersions"] += 1
        version_id = conn.execute(INSERT_VERSION, (career, incarnation, fingerprint, *_enc(state, codec))).lastrowid
    if cache is not None:
        cache[key] = state, version_id
        cache.move_to_end(key)
        if len(cache) > 32768:
            cache.popitem(last=False)
    return version_id


class RecentVersions:
    """Bounded reuse of a version established by exact equality in this transaction history."""

    def __init__(self):
        self.rows = OrderedDict()

    def resolve(self, conn, career, incarnation, state, fingerprint_of, counters):
        key = (career, incarnation, state[1])
        hit = self.rows.get(key)
        if hit is not None and hit[0] == state:
            counters["unchanged"] += 1
            self.rows.move_to_end(key)
            return hit[1]
        counters["hashes"] += 1
        # The fallback still checks every candidate with the same digest, including
        # versions older than the previous observation and forced collisions.
        version = _observe_version(conn, (career, incarnation), state, None, None, fingerprint_of, counters)
        self.remember(key, state, version)
        return version

    def remember(self, key, state, version):
        self.rows[key] = state, version
        self.rows.move_to_end(key)
        if len(self.rows) > 32768:
            self.rows.popitem(last=False)


def _source_cut(source, snapshot, career, identities, has_youth):
    youth = {row[0]: tuple(row)[1:] for row in source.execute(
        "SELECT player_ea_id,display_name,raw_json FROM youth_player_states WHERE snapshot_id=?", (snapshot,)
    )} if has_youth and identities is not None else {}
    yield from cut_identities(source.execute(READ_CUT, (snapshot,)), snapshot, career, identities, youth)


def cut_identities(rows, snapshot, career, identities, youth):
    if identities is None:
        yield from ((tuple(row), None) for row in rows)
        return
    for record in rows:
        row = tuple(record)
        _, _, ea_id, name, *_ = row
        youth_name, youth_raw = youth.pop(ea_id, (None, None))
        fp = _fingerprint_cached(name, row[9], row[-1], youth_name, youth_raw)
        yield row, _observe_identity(identities, career, ea_id, snapshot, fp)
    for ea_id, (name, raw) in youth.items():
        _observe_identity(identities, career, ea_id, snapshot, _fingerprint_cached(None, None, None, name, raw))


def append_observations(conn, rows, snapshot, career, recent, fingerprint_of, counters, *, fail_after=None):
    count = 0
    # The caller has acquired the write transaction, and the source cut has a
    # unique row per EA ID. An empty version table has no candidate to compare.
    empty = conn.execute("SELECT 1 FROM versions LIMIT 1").fetchone() is None
    while batch := list(islice(rows, 512)):
        if empty:
            versions, observations = [], []
            for version, (row, incarnation) in enumerate(batch, start=count + 1):
                state = row[1:]
                versions.append((version, career, incarnation, fingerprint_of(state), *state))
                observations.append((snapshot, career, row[2], incarnation, row[3], row[4], version))
                recent.remember((career, incarnation, row[2]), state, version)
            conn.executemany(INSERT_NUMBERED_VERSION, versions)
            counters["hashes"] += len(batch)
            counters["newVersions"] += len(batch)
        else:
            observations = [(snapshot, career, row[2], incarnation, row[3], row[4],
                             recent.resolve(conn, career, incarnation, row[1:], fingerprint_of, counters))
                            for row, incarnation in batch]
        conn.executemany(INSERT_OBSERVATION, observations)
        count += len(batch)
        if fail_after is not None and count >= fail_after:
            raise RuntimeError("Injected interruption inside a cut.")
    return count


def append_identity_batches(conn, rows, snapshot, career, recent, counters, *, fail_after=None):
    """Try B with a bounded identity lookup and exact comparison, without hashing JSON."""
    count = 0
    last_id = conn.execute("SELECT COALESCE(max(id),0) FROM versions").fetchone()[0]
    empty = last_id == 0
    while batch := list(islice(rows, 512)):
        incoming = [(row[1:], incarnation) for row, incarnation in batch]
        known, pending = {}, {}
        for state, incarnation in incoming:
            identity = (incarnation, state[1])
            key = (career, *identity)
            hit = recent.rows.get(key)
            if hit is not None and hit[0] == state:
                counters["unchanged"] += 1
                known[identity] = hit[1]
            else:
                pending[identity] = state
        if pending and not empty:
            pairs = ",".join("(?,?)" for _ in pending)
            bindings = (*[part for identity in pending for part in identity], career)
            candidates = conn.execute(f"""WITH wanted(incarnation,ea_id) AS (VALUES {pairs})
                SELECT v.id,v.incarnation,{','.join('v.' + field for field in FIELDS)}
                FROM wanted w CROSS JOIN versions v
                WHERE v.career_id=? AND v.incarnation=w.incarnation AND v.ea_player_id=w.ea_id""",
                bindings)
            counters["versionLookups"] += 1
            for version, incarnation, *state in candidates:
                identity = (incarnation, state[1])
                if pending[identity] == tuple(state):
                    known.setdefault(identity, version)
        versions, observations = [], []
        for state, incarnation in incoming:
            identity = (incarnation, state[1])
            version = known.get(identity)
            if version is None:
                last_id += 1
                version = last_id
                # The experiment is tagged separately. No consumer of its versions uses digest lookup.
                versions.append((version, career, incarnation, b"", *state))
            recent.remember((career, *identity), state, version)
            observations.append((snapshot, career, state[1], incarnation, state[2], state[3], version))
        conn.executemany(INSERT_NUMBERED_VERSION, versions)
        conn.executemany(INSERT_OBSERVATION, observations)
        counters["newVersions"] += len(versions)
        count += len(batch)
        if fail_after is not None and count >= fail_after:
            raise RuntimeError("Injected interruption inside a cut.")
    return count


def _sizes(conn, path):
    files = (path, Path(str(path) + "-wal"), Path(str(path) + "-shm"))
    main, wal, shm = [p.stat().st_size if p.exists() else 0 for p in files]
    return dict(main=main, wal=wal, shm=shm, total=main + wal + shm,
                pages=conn.execute("PRAGMA page_count").fetchone()[0],
                freelist=conn.execute("PRAGMA freelist_count").fetchone()[0])


def _median_ms(operation):
    operation()
    samples = []
    for _ in range(5):
        start = time.perf_counter()
        operation()
        samples.append(round((time.perf_counter() - start) * 1000, 3))
    return {"p50": statistics.median(samples), "samples": samples}


def _read_benchmark(conn, snapshot, codec):
    team_id = conn.execute("""SELECT team_ea_id FROM player_states WHERE snapshot_id=? AND team_ea_id>0
        GROUP BY team_ea_id ORDER BY COUNT(*) DESC,team_ea_id LIMIT 1""", (snapshot,)).fetchone()
    player_id = conn.execute("""SELECT ea_player_id FROM player_states WHERE snapshot_id=?
        ORDER BY ea_player_id LIMIT 1 OFFSET 10""", (snapshot,)).fetchone()
    if player_id is None:
        player_id = conn.execute("SELECT MIN(ea_player_id) FROM player_states WHERE snapshot_id=?",
                                 (snapshot,)).fetchone()

    def point():
        row = conn.execute(f"SELECT {ROW} FROM player_states WHERE snapshot_id=? AND ea_player_id=?",
                           (snapshot, player_id[0])).fetchone()
        if row:
            _dec(row, codec)

    def roster():
        if team_id:
            return conn.execute("""SELECT ea_player_id,overall,potential,primary_position FROM player_states
                WHERE snapshot_id=? AND team_ea_id=? ORDER BY ea_player_id""", (snapshot, team_id[0])).fetchall()

    def history():
        career = conn.execute("SELECT career_id FROM cuts WHERE snapshot_id=?", (snapshot,)).fetchone()[0]
        return list(conn.execute("""SELECT c.sequence,p.overall,p.potential FROM cuts c
            CROSS JOIN player_states p ON p.snapshot_id=c.snapshot_id WHERE c.career_id=? AND p.ea_player_id=?
            ORDER BY c.sequence,c.snapshot_id""", (career, player_id[0])))

    return {key: _median_ms(operation) for key, operation in
            (("pointFullMs", point), ("rosterScalarsMs", roster), ("historyScalarsMs", history))}


def run(source_path: Path, directory: Path, variant: str, *, page_size=4096, cuts=None, resume=False,
        fail_after=None, fingerprint_of=state_hash, zstd_library=None, incremental=False, io_counters=None,
        identity_batches=False, write_profile=None) -> dict:
    """Resume only from the original checkpointed source/configuration."""
    source_path = source_path.resolve(strict=True)
    source_signature = sample_signature(source_path)
    directory = directory.resolve()
    if directory == source_path or directory in source_path.parents:
        raise ValueError("Output must be a dedicated directory outside the source.")
    if page_size not in (4096, 8192, 16384) or (cuts is not None and cuts < 1):
        raise ValueError("Unsupported page size or empty cut count.")
    target = directory / "players.sqlite3"
    dedup, compact = VARIANTS[variant]
    if incremental and variant != "B":
        raise ValueError("Incremental version reuse is implemented for TEXT variant B.")
    if identity_batches and not incremental:
        raise ValueError("Batched identity lookup requires incremental B.")
    if zstd_library is not None and not compact:
        raise ValueError("Zstandard only applies to compact variants.")
    codec = ZstdCodec(zstd_library) if zstd_library is not None else json_storage_codec if compact else None
    codec_id = f"zstd-{codec.version}-level6" if zstd_library is not None else "ATJ-zlib-level6" if compact else "TEXT"
    with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro&immutable=1", uri=True)) as source:
        source.execute("PRAGMA query_only=ON")
        source.execute("BEGIN")
        scope = source.execute("""SELECT id,career_id,import_sequence,content_hash FROM snapshots
            ORDER BY career_id,import_sequence,id LIMIT ?""", (-1 if cuts is None else cuts,)).fetchall()
        if not scope:
            raise ValueError("No snapshots in source.")
        config = json.dumps([FORMAT, str(source_path), source_signature, variant, codec_id, page_size, scope])
        if identity_batches:
            config = json.dumps([config, "identity-batches"])
        if not resume:
            # Reserve room for the variant, indexes, and a transient WAL. The
            # estimate intentionally ignores prospective compaction savings.
            max_rows = sum(source.execute("SELECT COUNT(*) FROM player_states WHERE snapshot_id=?",
                                          (snapshot,)).fetchone()[0] for snapshot, *_ in scope)
            estimate = max_rows * 2600 + 256 * 1024 ** 2
            if shutil.disk_usage(directory.parent).free < estimate:
                raise ValueError(f"Not enough space for the isolated variant ({estimate} bytes preflight).")
            directory.mkdir(exist_ok=False)
        elif not target.is_file() or target.is_symlink():
            raise ValueError("Missing isolated experiment file.")
        with closing(sqlite3.connect(target)) as conn:
            if not resume:
                conn.execute(f"PRAGMA page_size={page_size}")
                _schema(conn, dedup, compact)
                with conn:
                    conn.execute("INSERT INTO experiment VALUES('config',?)", (config,))
            elif conn.execute("SELECT value FROM experiment WHERE key='config'").fetchone() != (config,):
                raise ValueError("Experiment configuration or source changed.")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA foreign_keys=ON")
            completed = {snapshot: (career, sequence) for snapshot, career, sequence in
                         conn.execute("SELECT snapshot_id,career_id,sequence FROM cuts")}
            expected_scope = {snapshot: (career, sequence) for snapshot, career, sequence, _ in scope}
            if any(expected_scope.get(snapshot) != values for snapshot, values in completed.items()):
                raise ValueError("Checkpoint cut is outside the source scope.")
            identities = {} if dedup else None
            cache = OrderedDict()
            recent = RecentVersions()
            has_youth = bool(source.execute("SELECT 1 FROM sqlite_master WHERE name='youth_player_states'").fetchone())
            _fingerprint_cached.cache_clear()
            wall, cpu = time.perf_counter(), time.process_time()
            peak_wal, peak_total, written = 0, 0, 0
            cut_writes = []
            previous_file_size = target.stat().st_size
            io_before = io_counters() if io_counters else None
            for snapshot, career, seq, _ in scope:
                rows = _source_cut(source, snapshot, career, identities, has_youth)
                if snapshot in completed:
                    if dedup:
                        for _ in rows:
                            pass  # Rebuild the identity timeline from the same source.
                    continue
                if write_profile:
                    profiler = write_profile(snapshot)
                    profiler.enable()
                begin = time.perf_counter()
                counters = dict(hashes=0, versionLookups=0, newVersions=0, unchanged=0)
                with conn:
                    conn.execute("INSERT INTO cuts VALUES(?,?,?,0)", (snapshot, career, seq))
                    if incremental:
                        remaining = None if fail_after is None else fail_after - written
                        if identity_batches:
                            count = append_identity_batches(conn, rows, snapshot, career, recent, counters,
                                                            fail_after=remaining)
                        else:
                            count = append_observations(conn, rows, snapshot, career, recent, fingerprint_of, counters,
                                                        fail_after=remaining)
                        written += count
                    else:
                        count = 0
                        for row, incarnation in rows:
                            if dedup:
                                counters["hashes"] += 1
                                version = _observe_version(conn, (career, incarnation), row[1:], codec, cache, fingerprint_of, counters)
                                conn.execute(INSERT_OBSERVATION,
                                             (snapshot, career, row[2], incarnation, row[3], row[4], version))
                            else:
                                conn.execute("INSERT INTO player_states VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", _enc(row, codec))
                            count += 1
                            written += 1
                            if written == fail_after:
                                raise RuntimeError("Injected interruption inside a cut.")
                    conn.execute("UPDATE cuts SET complete_rows=? WHERE snapshot_id=?", (count, snapshot))
                transaction_s = time.perf_counter() - begin
                sizes = _sizes(conn, target)
                peak_wal, peak_total = max(peak_wal, sizes["wal"]), max(peak_total, sizes["total"])
                checkpoint = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if write_profile:
                    profiler.disable()
                file_size = target.stat().st_size
                cut_writes.append({"snapshot": snapshot, "rows": count, "database_growth_bytes": file_size - previous_file_size,
                                   "database_bytes": file_size, "wal_before_checkpoint_bytes": sizes["wal"],
                                   "transaction_s": transaction_s, "checkpoint": checkpoint, **counters})
                previous_file_size = file_size
            if incremental:
                with conn:
                    for career in {item[1] for item in scope}:
                        prefix = [(snapshot, stamp) for snapshot, owner, _, stamp in scope if owner == career]
                        save_identity_checkpoint(conn, career, prefix, identities)
            elapsed, cpu_seconds = time.perf_counter() - wall, time.process_time() - cpu
            io_after = io_counters() if io_counters else None
            peak_write_rss = _peak_rss_bytes()
            if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",) or conn.execute("PRAGMA foreign_key_check").fetchone():
                raise AssertionError("Integrity or foreign key check failed.")
            checked = 0
            started = time.perf_counter()
            counts = dict(conn.execute("SELECT snapshot_id,complete_rows FROM cuts"))
            for snapshot, *_ in scope:
                original, rebuilt = source.execute(READ_CUT, (snapshot,)), conn.execute(READ_CUT, (snapshot,))
                cut_count = 0
                for left, right in zip_longest(original, rebuilt):
                    if right is None or left != _dec(right, codec):
                        raise AssertionError(f"Reconstruction differs at snapshot {snapshot}.")
                    cut_count += 1
                if counts.get(snapshot) != cut_count:
                    raise AssertionError(f"Checkpoint row count differs at snapshot {snapshot}.")
                checked += cut_count
            verify_seconds = time.perf_counter() - started
            reads = _read_benchmark(conn, scope[-1][0], codec)
            unique = conn.execute("SELECT COUNT(*) FROM versions").fetchone()[0] if dedup else None
            final = _sizes(conn, target)
    if sample_signature(source_path) != source_signature:
        raise RuntimeError("Source metadata changed during benchmark.")
    result = dict(variant=variant, codec=codec_id, pageSize=page_size, snapshots=len(scope), rows=checked, versions=unique,
                  rowsWritten=written, sizeAfterClose=target.stat().st_size, finalOpen=final, peakWal=peak_wal,
                  cutWrites=cut_writes,
                  incremental=incremental, identityBatches=identity_batches,
                  writeProcessIoBytes=[b - a for a, b in zip(io_before, io_after)] if io_before and io_after else None,
                  peakFilesAtCommit=peak_total, writeSeconds=round(elapsed, 3), writeCpuSeconds=round(cpu_seconds, 3),
                  peakWriteRssBytes=peak_write_rss, peakProcessRssBytes=_peak_rss_bytes(),
                  verifySeconds=round(verify_seconds, 3), reads=reads)
    (directory / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--page-size", type=int, choices=(4096, 8192, 16384), default=4096)
    parser.add_argument("--cuts", type=int, help="Use the first N cuts in canonical career order.")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--incremental", action="store_true")
    parser.add_argument("--zstd-library", type=Path, help="Use an existing Zstandard library for C or D.")
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.directory, args.variant, page_size=args.page_size,
                         cuts=args.cuts, resume=args.resume, zstd_library=args.zstd_library,
                         incremental=args.incremental), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
