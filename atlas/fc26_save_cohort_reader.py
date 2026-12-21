"""Explicit watcher-compatible reader for complete FC26 save selections."""
from __future__ import annotations

import re
from pathlib import Path

from .fc26_save_cohort_import import fc26_proof_revision, import_fc26_cohort
from .fc26_save_comparison import (
    save_passing_comparison_enabled, save_shooting_defending_comparison_enabled,
    save_shooting_defending_fallback_enabled,
)
from .fc26_save_extraction import UnsupportedSave, extract_save_package
from .fc26_save_package import SAVE_PACKAGE_PRODUCER
from .ingestion_journal import digest_journal, read_journal, write_journal
from .save_cohort_import import RECEIPTS, StaleCohort, read_cohort_cut, require_cohort_binding
from .save_file import MAX_SAVE_BYTES, SaveCohortDeferred, stable_save_signature


_PACKAGE_ID = re.compile(r"[0-9a-f]{64}")


class FC26SaveCohortReader:
    """Freeze and replay selections under the workspace's H writer admission."""

    def __init__(self, database, root: Path, spool: Path, journal: Path, *,
                 workspace: str, career_id: int, read_owner, checkpoint=lambda _: None):
        require_cohort_binding(database, workspace, database.generation.epoch)
        self.database = database
        self.root = root
        self.spool = spool
        self.journal = journal
        self.workspace = workspace
        self.career_id = career_id
        self.read_owner = read_owner
        self.checkpoint = checkpoint
        self._binding = {"workspace": workspace, "epoch": database.generation.epoch, "career_id": career_id}
        self._state = journal / f"scan-{digest_journal(self._binding)}.json"
        self._cache = {}
        self.confirmed_matches = {}

    def _signatures(self):
        files = {}
        for path in sorted(self.root.glob("CmMgr*")):
            if path.suffix.casefold() == ".csv" or not path.is_file():
                continue
            size = path.stat().st_size
            if not 0 < size <= MAX_SAVE_BYTES:
                continue
            signature = stable_save_signature(path)
            if signature is None:
                raise SaveCohortDeferred("A career save in the selection is still settling")
            files[path] = signature
        return files

    def _extract(self, signatures, flags):
        updated = {}
        for path, signature in signatures.items():
            cache_key = (*signature, *flags, *SAVE_PACKAGE_PRODUCER)
            cached = self._cache.get(path)
            if cached and cached[0] == cache_key:
                package = cached[1]
            else:
                try:
                    package = extract_save_package(path, self.spool, signature=signature,
                                                   compare_passing=flags[0], compare_shooting_defending=flags[1])
                except UnsupportedSave:
                    package = None
            updated[path] = (cache_key, package)
        self._cache = updated
        return [package.name for _, package in updated.values() if package is not None]

    def _finish(self, plan):
        package_ids = plan["package_ids"]
        if not package_ids or any(not _PACKAGE_ID.fullmatch(package_id) for package_id in package_ids):
            raise ValueError("Invalid package identity in a frozen cohort")
        receipt = import_fc26_cohort(
            self.database, self.journal, **self._binding, cut=plan["cut"], read_owner=self.read_owner,
            packages=[self.spool / "ready" / package_id for package_id in package_ids],
            checkpoint=self.checkpoint, proof_revision=plan["proof_revision"],
        )
        if plan["status"] != "confirmed":
            write_journal(self._state, {**plan, "status": "confirmed"})
        self.confirmed_matches = receipt["decisions"]
        return len(receipt["changed_fixtures"])

    def has_pending_selection(self) -> bool:
        plan = read_journal(self._state)
        return plan is not None and plan["status"] == "pending"

    def status(self, conn) -> dict:
        plan = read_journal(self._state)
        return {
            "state": plan["status"] if plan else "idle",
            "careerId": self.career_id,
            "epoch": self._binding["epoch"],
            "selectionPackageCount": len(plan["package_ids"]) if plan else 0,
            "retainedPackageCount": sum(1 for path in (self.spool / "ready").glob("*")
                                        if _PACKAGE_ID.fullmatch(path.name) and (path / "READY").is_file()),
            "workspaceReceiptCount": conn.execute(f"SELECT count(*) FROM {RECEIPTS}").fetchone()[0],
        }

    def scan_once(self) -> int:
        self.confirmed_matches = {}
        with self.database.write_guard(), self.database.connect() as conn:
            if self.read_owner(conn) != "package":
                raise ValueError("Save cohort package writer is not admitted")
            prior = read_journal(self._state)
            changed = 0
            if prior is not None and prior["status"] == "pending":
                try:
                    changed = self._finish(prior)
                except StaleCohort:
                    rejection = {**prior, "status": "superseded"}
                    write_journal(self.journal / f"{digest_journal(rejection)}.selection.json", rejection)
                    write_journal(self._state, rejection)
                prior = read_journal(self._state)
            cut = list(read_cohort_cut(conn, self.career_id))
            revision = fc26_proof_revision(conn)
            flags = (save_passing_comparison_enabled(), save_shooting_defending_comparison_enabled()
                     or save_shooting_defending_fallback_enabled())
            try:
                signatures = self._signatures()
                selection = digest_journal({
                    "producer": SAVE_PACKAGE_PRODUCER, "flags": flags,
                    "files": [(path.name, signature) for path, signature in signatures.items()],
                })
                same_sources = prior is not None and prior["source_selection"] == selection
                if (same_sources and prior["status"] == "confirmed"
                        and prior["cut"] == cut and prior["proof_revision"] == revision):
                    self._finish(prior)
                    return changed
                package_ids = prior["package_ids"] if same_sources else self._extract(signatures, flags)
                if signatures != self._signatures():
                    raise SaveCohortDeferred("The source selection changed during extraction")
            except OSError as error:
                raise SaveCohortDeferred("The source selection could not be frozen") from error
            if not package_ids:
                self.confirmed_matches = {}
                return changed
            plan = {"cut": cut, "proof_revision": revision, "source_selection": selection,
                    "package_ids": sorted(package_ids), "status": "pending"}
            write_journal(self._state, plan)
            return changed + self._finish(plan)
