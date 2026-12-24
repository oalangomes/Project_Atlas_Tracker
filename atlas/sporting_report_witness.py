"""Attest the SQLite inputs consumed by the native performance report."""

from hashlib import sha256
import json
import sqlite3


MAX_WITNESS_BYTES = 32 * 1024 * 1024


class _ObservedCursor:
    def __init__(self, cursor, witness, digest):
        self._cursor, self._witness, self._digest = cursor, witness, digest

    def _observe(self, row):
        self._witness.record(self._digest, None if row is None else tuple(row))
        return row

    def fetchone(self):
        return self._observe(self._cursor.fetchone())

    def fetchall(self):
        rows = self._cursor.fetchall()
        for row in rows:
            self._observe(row)
        self._observe(None)
        return rows

    def __iter__(self):
        return self

    def __next__(self):
        try:
            row = next(self._cursor)
        except StopIteration:
            self._observe(None)
            raise
        return self._observe(row)


def _blob(value):
    if isinstance(value, bytes):
        return {"blob_sha256": sha256(value).hexdigest(), "bytes": len(value)}
    raise TypeError("unsupported SQLite source value")


class _ObservedConnection:
    """Expose only the operations audited for this report and its SQL readers."""

    def __init__(self, conn):
        self._conn = conn
        self._queries = []
        self._remaining = MAX_WITNESS_BYTES
        self._complete = True

    @property
    def row_factory(self):
        return self._conn.row_factory

    @row_factory.setter
    def row_factory(self, factory):
        self._conn.row_factory = factory

    def execute(self, sql, parameters=()):
        statement = sql.lstrip().split(maxsplit=1)[0].upper()
        if statement != "SELECT":
            raise ValueError("unsupported performance source statement")
        try:
            cursor = self._conn.execute(sql, parameters)
        except sqlite3.Error:
            self._complete = False
            raise
        digest = sha256()
        self.record(digest, (sql, parameters, cursor.description))
        if self._complete:
            self._queries.append(digest)
        return _ObservedCursor(cursor, self, digest)

    def record(self, digest, value):
        if self._complete:
            try:
                encoder = json.JSONEncoder(ensure_ascii=True, separators=(",", ":"), sort_keys=True,
                                           allow_nan=False, default=_blob)
                for chunk in encoder.iterencode(value):
                    self._remaining -= len(chunk)
                    if self._remaining < 0:
                        self._complete = False
                        return
                    digest.update(chunk.encode("ascii"))
                digest.update(b"\n")
            except (TypeError, ValueError):
                self._complete = False

    def fingerprint(self, options):
        if not self._complete or not self._queries or not self._conn.in_transaction:
            return None
        digest = sha256()
        self.record(digest, ("performance-sql-input/v1", options,
                             sorted(query.hexdigest() for query in self._queries)))
        return digest.hexdigest() if self._complete else None


def performance_options():
    from .fc26_save_comparison import (save_passing_comparison_enabled, save_shooting_defending_comparison_enabled,
                                      save_shooting_defending_fallback_enabled)

    return {"save_passing_comparison": save_passing_comparison_enabled(),
            "save_shooting_defending_comparison": save_shooting_defending_comparison_enabled(),
            "save_shooting_defending_fallback": save_shooting_defending_fallback_enabled()}


def witnessed_performance_report(conn, career, season, snapshot):
    """Return the report, first monitored date and the digest of their SQL inputs."""
    from .monthly_reports import build_season_report

    options = performance_options()
    observed = _ObservedConnection(conn) if conn.in_transaction else None
    source = observed if observed is not None else conn
    report = build_season_report(source, career, season, snapshot)
    first = source.execute("""SELECT MIN(s.career_date) FROM snapshots s JOIN snapshots cut ON cut.id=?
                        WHERE s.career_id=cut.career_id AND s.season_index=cut.season_index
                        AND s.managed_team_ea_id=cut.managed_team_ea_id
                        AND (s.import_sequence,s.id)<=(cut.import_sequence,cut.id)
                        AND s.career_date<=cut.career_date""", (snapshot,)).fetchone()[0]
    witness = observed.fingerprint(options) if observed is not None and options == performance_options() else None
    return report, first, witness
