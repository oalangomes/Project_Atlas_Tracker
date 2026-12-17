"""Run the FC26 package importer under a private Storage V2 H authority."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from uuid import uuid4

from atlas.db import StaleGeneration
from atlas.fc26_save_cohort_import import import_fc26_cohort
from atlas.save_cohort_import import (
    initialize_cohort_witness, read_cohort_cut as _cut,
)
from atlas.fc26_save_writer import (
    RESOURCES as _RESOURCES, read_save_writer as _owner, transfer_save_writer,
)
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle9_authority import Authority
from atlas.ingestion_journal import read_journal as _read_journal, write_journal as _write_journal


PREFIX = "atlas-save-cohort-lab-"


def _check_root(root):
    if root != root.resolve(strict=True) or root.parent != Path(gettempdir()).resolve() or not root.name.startswith(PREFIX):
        raise ValueError("Expected a private temporary save cohort lab")


def initialize_save_cohort_lab(root):
    """Private bootstrap for a closed copy named generation-h.sqlite3."""
    _check_root(root)
    workspace = PREFIX + uuid4().hex
    authority = Authority(root)
    generation = authority.initialize(root / "generation-h.sqlite3", workspace_id=workspace, representation="H")
    (root / "journal").mkdir()
    _write_journal(root / "storage-authority.json", {"directory": str(root), "workspaceId": workspace})
    with authority.database(generation).transaction() as conn:
        initialize_cohort_witness(conn)
    return workspace, generation


@contextmanager
def create_save_cohort_lab(seed):
    with TemporaryDirectory(prefix=PREFIX) as directory:
        root = Path(directory).resolve()
        db = install_database(root / "generation-h.sqlite3")
        seed(db)
        workspace, generation = initialize_save_cohort_lab(root)
        yield root, workspace, generation


def _lab_database(root, workspace, epoch):
    _check_root(root)
    if not workspace.startswith(PREFIX):
        raise ValueError("Expected a private save cohort authority")
    binding = root / "storage-authority.json"
    if binding.is_symlink() or _read_journal(binding) != {"directory": str(root), "workspaceId": workspace}:
        raise ValueError("Unexpected save cohort authority binding")
    authority = Authority.for_workspace(root, workspace)
    generation = authority.current()
    if generation.epoch != epoch:
        raise StaleGeneration(f"Expected lab epoch {epoch}, found {generation.epoch}")
    if generation.format != "H" or generation.path != root / "generation-h.sqlite3":
        raise ValueError("Expected the lab Storage V2 H generation")
    journal = root / "journal"
    if journal.resolve(strict=True) != journal or not journal.is_dir():
        raise ValueError("Unexpected save cohort journal")
    return authority.database(generation), journal


def transfer_save_cohort_writer(root, workspace, *, epoch, expected, target, checkpoint=lambda _: None):
    db, _ = _lab_database(root, workspace, epoch)
    return transfer_save_writer(db, expected=expected, target=target, checkpoint=checkpoint)


def apply_save_cohort(root, workspace, *, epoch, career_id, cut, packages, checkpoint=lambda _: None):
    db, journal = _lab_database(root, workspace, epoch)
    return import_fc26_cohort(
        db, journal, workspace=workspace, epoch=epoch, career_id=career_id, cut=cut, packages=packages,
        read_owner=_owner, checkpoint=checkpoint,
    )
