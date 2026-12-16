"""Publish coherent, disposable Atlas read generations while A owns all writes."""
from __future__ import annotations

from contextlib import closing, contextmanager
from itertools import zip_longest
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from atlas.db import Database
from atlas.derived_receipts import output_fingerprint
from atlas.derived_receipt_verification import verify_generation_receipt_scope
from atlas.settings import SettingsService
from scripts.atlas_recovery_rehearsal import receipt_inventory, validate
from scripts.storage_codec_prototype import SELECT_COLUMNS, copy_selected, create_variant, decode_row
from scripts.storage_player_state_flows import ReadSidecar
from scripts.storage_player_state_migration import atomic_json, identify, published_sidecar, stage


class SourceChanged(RuntimeError):
    pass


class LaboratoryDatabase(Database):
    """Only the disposable coordinator can attach to this Atlas writer."""

    def __init__(self, path):
        self.publication = None
        super().__init__(path)

    @contextmanager
    def write_guard(self):
        with super().write_guard():
            if self.publication is not None:
                self.publication.before_writer()
            yield


class Publication:
    """Readers pin one sealed generation. Withdrawal precedes the next guarded write."""

    def __init__(self, directory: Path, *, database=None):
        self.directory = directory.resolve(strict=True)
        self.journal = self.directory / "publication.json"
        self.revision = 0
        self.active = None
        self._publishing = False
        self.database = database if database is not None else LaboratoryDatabase(self.directory / "intake.sqlite3")
        self.record = json.loads(self.journal.read_text(encoding="utf-8")) if self.journal.exists() else None
        if self.record:
            if self.record.get("protocol") != 1:
                raise ValueError("Unsupported laboratory publication journal")
            self._restore_publication()
        if database is None:
            self.database.publication = self

    def _restore_publication(self):
        if self.record.get("writer") == "hybrid" and self.record["state"] == "published":
            raise RuntimeError("Open writable publication with its direct coordinator")
        state = self.record["state"]
        if state in ("published", "reversal_pending"):
            # Across process lifetimes there is no proof of exclusive ownership.
            self._record("reversal_pending", reason="restart")
            self._record("reverted")
        elif state not in ("reverted", "recoverable_failure"):
            self._record("recoverable_failure", reason="interrupted:" + state)

    def _prepare_candidate(self, candidate, directory, static, packed):
        return candidate, {}

    def _activate(self, candidate):
        self.active = candidate

    def _record(self, state, **fields):
        record = {**self.record, **fields, "state": state}
        atomic_json(self.journal, record)
        self.record = record

    def _advance(self, state, **fields):
        with self.database._write_lock:
            if self.record["state"] == "reverted":
                raise SourceChanged("The pending publication was withdrawn")
            self._record(state, **fields)

    def before_writer(self):
        self.revision += 1
        if self.active is not None:
            self._record("reversal_pending", reason="writer_admission")
            self.active = None
            self._record("reverted")

    def reader(self):
        with self.database._write_lock:
            return self.active or self.database

    def rollback(self):
        with self.database._write_lock:
            if self.record is not None and self.record["state"] != "reverted":
                self.revision += 1
                self._record("reversal_pending", reason="operator")
                self.active = None
                self._record("reverted")

    def publish(self, *, checkpoint=lambda _state: None, verify_readers=None):
        with self.database._write_lock:
            if self.active is not None or self._publishing:
                raise RuntimeError("A publication is already running or active")
            generation = self.directory / f"generation-{uuid4().hex}"
            generation.mkdir()
            self.record = {"protocol": 1, "generation": generation.name}
            self._record("planned")
            self._publishing = True
        sealed = generation / "source.sqlite3"
        packed = generation / "dynamic.sqlite3"
        try:
            with closing(sqlite3.connect(self.database.path, timeout=30)) as live:
                self._advance("preparing_source")
                checkpoint("preparing_source")
                with self.database._write_lock:
                    revision = self.revision
                    data_version = live.execute("PRAGMA data_version").fetchone()[0]
                    settings = SettingsService(self.database)._read_global_payload(migrate=False)
                    with closing(sqlite3.connect(sealed)) as destination:
                        live.backup(destination)
                        destination.execute("PRAGMA journal_mode=DELETE")

                self._advance("migrating")
                checkpoint("migrating")
                static = stage(sealed, generation / "static")
                with closing(sqlite3.connect(sealed.as_uri() + "?mode=ro&immutable=1", uri=True)) as original, \
                        closing(create_variant(packed, True)) as destination:
                    cuts = tuple(row[0] for row in original.execute("SELECT id FROM snapshots ORDER BY id"))
                    rows, write_s = copy_selected(original, destination, cuts, None, True)

                self._advance("validating")
                origin = validate(sealed)
                with closing(sqlite3.connect(sealed.as_uri() + "?mode=ro&immutable=1", uri=True)) as original, \
                        closing(sqlite3.connect(packed.as_uri() + "?mode=ro&immutable=1", uri=True)) as target:
                    if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise ValueError("Dynamic sidecar integrity check failed")
                    before = original.execute(f"SELECT {SELECT_COLUMNS} FROM player_dynamic_states ORDER BY id")
                    after = target.execute(f"SELECT {SELECT_COLUMNS} FROM states ORDER BY id")
                    for old, new in zip_longest(before, after):
                        if new is None or old != decode_row(new, True):
                            raise ValueError("Dynamic sidecar differs from its authoritative source")

                if static != published_sidecar(generation / "static", sealed):
                    raise ValueError("Static sidecar has no valid publication")
                candidate = ReadSidecar(sealed, static, "B", dynamic_sidecar=packed, decode_dynamic=True)
                candidate.settings_payload = settings
                with candidate.connect() as conn:
                    if origin["derived_receipt_inventory"] != receipt_inventory(conn):
                        raise ValueError("Receipt inventory differs")
                    verified = self._verify_receipts(conn, settings)
                candidate, write_policy = self._prepare_candidate(candidate, generation, static, packed)
                readers = verify_readers(candidate) if verify_readers else {}
                if verify_readers and (not readers or not all(readers.values())):
                    raise ValueError("Reader compatibility gate failed")
                checkpoint("validating")
                self._advance("ready", source=identify(sealed), static=identify(static), dynamic=identify(packed),
                              validation=origin, dynamic_rows=rows, dynamic_write_s=write_s, receipt_outputs=verified,
                              reader_compatibility=readers, **write_policy)
                with self.database._write_lock, live:
                    live.execute("BEGIN IMMEDIATE")
                    if self.revision != revision or live.execute("PRAGMA data_version").fetchone()[0] != data_version:
                        raise SourceChanged("Origin changed during migration")
                    self._record("publishing")
                    checkpoint("before_manifest")
                    self._record("published")
                    self._activate(candidate)
                    checkpoint("after_manifest")
                return candidate
        except Exception:
            with self.database._write_lock:
                if self.record["state"] not in ("published", "reverted"):
                    self._record("recoverable_failure", reason=self.record["state"])
            raise
        finally:
            with self.database._write_lock:
                self._publishing = False

    @staticmethod
    def _verify_receipts(conn, settings, *, pending_cuts=()):
        count = 0
        careers = {}
        for snapshot, career, kind, payload in conn.execute(
                "SELECT snapshot_id,career_id,kind,payload_json FROM derived_generation_receipts ORDER BY snapshot_id,kind"):
            if snapshot in pending_cuts:
                continue
            expected = json.loads(payload)["outputs"]
            if output_fingerprint(conn, snapshot, kind) != expected:
                raise ValueError(f"Invalid published {kind} output receipt for cut {snapshot}")
            careers.setdefault(career, {}).setdefault(snapshot, []).append(kind)
            count += 1
        for cuts in careers.values():
            report = verify_generation_receipt_scope(conn, cuts, settings=settings)
            for cut in report["cuts"]:
                for kind in cuts[cut["snapshotId"]]:
                    if cut[kind]["status"] != "verified":
                        raise ValueError(f"Unverified receipt for cut {cut['snapshotId']} ({kind}): {cut[kind]['status']}")
        return count
