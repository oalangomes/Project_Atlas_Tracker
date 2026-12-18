"""Coordinate cooperating Atlas writers across local SQLite generations."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from threading import local

from atlas.db import Database, SCHEMA_VERSION, StaleGeneration
from scripts.atlas_cycle6_hybrid import HybridDatabase
from scripts.atlas_cycle8_reconciliation import verify


@dataclass(frozen=True)
class Generation:
    epoch: int
    format: str
    path: Path


class Authority:
    """Use the registry's writer slot for admission and publication across processes."""

    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        self.registry = self.directory / "authority.sqlite3"

    @classmethod
    def in_artifacts(cls, directory):
        """Open the opt-in operational entry points only inside repository artifacts."""
        area = (Path(__file__).resolve().parents[1] / "artifacts").resolve(strict=True)
        lab = cls(directory)
        if lab.directory == area or not lab.directory.is_relative_to(area):
            raise ValueError("The authority registry must be inside an isolated artifacts directory.")
        if lab.registry.resolve(strict=True) != lab.registry or lab.registry.stat().st_nlink != 1:
            raise ValueError("The isolated registry must own its SQLite file.")
        return lab

    @classmethod
    def for_workspace(cls, profile, workspace_id):
        binding = profile / "storage-authority.json"
        try:
            document = json.loads(binding.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if binding.is_symlink():
                raise ValueError("The workspace storage binding is broken.")
            return None
        if binding.is_symlink() or not isinstance(document, dict) or document.get("workspaceId") != workspace_id:
            raise ValueError("The storage binding does not belong to this workspace.")
        value = document.get("directory")
        if not isinstance(value, str):
            raise ValueError("The workspace storage binding needs a directory.")
        directory = Path(value)
        if not directory.is_absolute():
            raise ValueError("The workspace storage directory must be absolute.")
        authority = cls(directory)
        if directory != authority.directory:
            raise ValueError("The workspace storage directory cannot redirect.")
        authority._check_registry_file()
        with closing(authority._connect(read_only=True)) as conn:
            scoped = conn.execute("SELECT workspace_id FROM workspace_scope WHERE id=1").fetchone()
            if scoped != (workspace_id,):
                raise ValueError("The storage registry does not belong to this workspace.")
        return authority

    def _check_registry_file(self):
        if self.registry.resolve(strict=True) != self.registry or self.registry.stat().st_nlink != 1:
            raise ValueError("The authority directory must own its SQLite registry.")

    def _connect(self, *, read_only=False):
        mode = "ro" if read_only else "rw"
        conn = sqlite3.connect(self.registry.as_uri() + "?mode=" + mode, uri=True, timeout=180)
        if not read_only:
            conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _database_path(self, path):
        relative = Path(path)
        if relative.is_absolute():
            relative = relative.relative_to(self.directory)
        candidate = self.directory / relative
        if (not relative.parts or relative.anchor or ".." in relative.parts
                or candidate.resolve(strict=True) != candidate
                or not candidate.is_file() or candidate == self.registry):
            raise ValueError("Every generation needs a distinct local file without redirects.")
        info = candidate.stat()
        if info.st_dev != self.directory.stat().st_dev:
            raise ValueError("The registry and all generations must use the same local volume.")
        if info.st_nlink != 1:
            raise ValueError("A generation may not be shared through a hard link.")
        return candidate

    def initialize(self, path, *, workspace_id=None, representation="A"):
        candidate = self._database_path(path)
        if representation not in ("A", "H"):
            raise ValueError("Unknown initial storage representation.")
        if representation == "H":
            # Bind a closed, pre-existing H generation. This is not a format switch.
            HybridDatabase(candidate)
        self.registry.touch(exist_ok=False)
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("""CREATE TABLE generations(
                    epoch INTEGER PRIMARY KEY,
                    format TEXT NOT NULL CHECK(format IN ('A','H')),
                    path TEXT NOT NULL UNIQUE) STRICT""")
                conn.execute("INSERT INTO generations VALUES(1,?,?)",
                             (representation, candidate.relative_to(self.directory).as_posix()))
                if workspace_id is not None:
                    conn.execute("""CREATE TABLE workspace_scope(
                        id INTEGER PRIMARY KEY CHECK(id=1), workspace_id TEXT NOT NULL) STRICT""")
                    conn.execute("INSERT INTO workspace_scope VALUES(1,?)", (workspace_id,))
        return self.current()

    def _current(self, conn):
        row = conn.execute("SELECT epoch,format,path FROM generations ORDER BY epoch DESC LIMIT 1").fetchone()
        if row is None:
            raise RuntimeError("No authoritative generation has been published.")
        epoch, representation, path = row
        return Generation(epoch, representation, self._database_path(path))

    def current(self):
        with closing(self._connect(read_only=True)) as conn:
            return self._current(conn)

    def workspace_id(self) -> str:
        """Return the immutable scoped identity of an admitted workspace registry."""
        with closing(self._connect(read_only=True)) as conn:
            if conn.execute("SELECT 1 FROM sqlite_schema WHERE name='workspace_scope'").fetchone():
                row = conn.execute("SELECT workspace_id FROM workspace_scope WHERE id=1").fetchone()
                if row:
                    return row[0]
        raise ValueError("The storage registry has no workspace binding")

    @contextmanager
    def writer(self, expected):
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = self._current(conn)
            if current != expected:
                raise StaleGeneration(f"Epoch {expected.epoch} is retired. Reopen epoch {current.epoch}.")
            yield
            # No registry update is needed for a data commit. Closing releases
            # admission after the data connection has committed and closed.

    def switch(self, expected, prepare, *, checkpoint=lambda _: None, verify_progress=lambda _: None,
               verify_audit=None):
        """Publish a previously closed and validated candidate supplied by prepare."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            current = self._current(conn)
            if current != expected:
                raise StaleGeneration("Authority changed before publication.")
            with closing(sqlite3.connect(current.path.as_uri() + "?mode=rw", uri=True, timeout=30)) as source:
                version = source.execute("PRAGMA data_version").fetchone()[0]
                checkpoint("admitted")
                candidate = self._database_path(prepare(current))
                source.execute("BEGIN IMMEDIATE")
                if source.execute("PRAGMA data_version").fetchone()[0] != version:
                    raise StaleGeneration("The source changed while the candidate was being prepared.")
                # Paths stay reserved even after their retired files are archived.
                # Live candidates have one link and cannot be symlinks or junctions.
                if any(candidate == self.directory / path
                       for (path,) in conn.execute("SELECT path FROM generations")):
                    raise ValueError("A published generation file cannot be reused.")
                next_format = "H" if current.format == "A" else "A"
                with closing(sqlite3.connect(candidate.as_uri() + "?mode=rw", uri=True, timeout=30)) as probe:
                    probe.execute("BEGIN IMMEDIATE")
                    marker = probe.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone()
                    if bool(marker) != (next_format == "H"):
                        raise ValueError("The candidate has the wrong storage format.")
                    if next_format == "H":
                        verify(candidate, current.path, progress=verify_progress, audit_path=verify_audit)
                    else:
                        verify(current.path, candidate, progress=verify_progress, audit_path=verify_audit)
                    checkpoint("candidate_validated")
                    conn.execute("INSERT INTO generations VALUES(?,?,?)",
                                 (current.epoch + 1, next_format, candidate.relative_to(self.directory).as_posix()))
                    checkpoint("before_commit")
                    conn.commit()
                    checkpoint("after_commit")
        return self.current()

    def database(self, generation=None):
        generation = self.current() if generation is None else generation
        kind = FencedHybrid if generation.format == "H" else FencedA
        return kind(self, generation)


class FencedDatabase:
    def __init__(self, authority, generation):
        self.registry = authority
        self.generation = generation
        self.lease = local()
        super().__init__(generation.path)

    def connect(self):
        if not hasattr(self.lease, "connections"):
            with self.read_only():
                return super().connect()
        conn = super().connect()
        self.lease.connections.append(conn)
        return conn

    @contextmanager
    def write_guard(self):
        with super().write_guard():
            if hasattr(self.lease, "connections"):
                yield
                return
            with self.registry.writer(self.generation):
                self.lease.connections = []
                try:
                    yield
                finally:
                    connections = self.lease.connections
                    del self.lease.connections
                    for conn in connections:
                        conn.close()


class FencedA(FencedDatabase, Database):
    def initialize(self):
        # A generation arrives with its schema already initialized by the builder.
        with self.connect() as conn:
            version = conn.execute("SELECT value FROM app_meta WHERE key='schema_version'").fetchone()
            if version is None or int(version[0]) != SCHEMA_VERSION:
                raise ValueError("The candidate must use the current Atlas schema.")


class FencedHybrid(FencedDatabase, HybridDatabase):
    pass
