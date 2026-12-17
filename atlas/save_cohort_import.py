"""Run a sealed, ordered cohort under the Storage V2 writer admission.

The adapter supplies the domain transaction and the storage binding supplies
writer admission. The witness and its filesystem receipt share one identity.
"""
from __future__ import annotations

import json
from pathlib import Path

from .db import StaleGeneration
from .ingestion_journal import digest_journal, read_journal, write_journal


COHORT_IMPORT_REVISION = "save-cohort-lab-v1"
RECEIPTS = "lab_save_cohort_receipts"


def initialize_cohort_witness(conn):
    # The witness must commit in the transaction that applies domain effects.
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {RECEIPTS} (
        import_id TEXT PRIMARY KEY, receipt_json TEXT NOT NULL CHECK(json_valid(receipt_json))
    ) STRICT""")


def read_cohort_cut(conn, career_id):
    row = conn.execute(
        """SELECT id,import_sequence,content_hash FROM snapshots WHERE career_id=?
           ORDER BY import_sequence DESC,id DESC LIMIT 1""", (career_id,),
    ).fetchone()
    if row is None:
        raise ValueError("The requested career has no visible cut")
    return tuple(row)


class StaleCohort(StaleGeneration):
    """The planned observations or cut changed before this cohort committed."""


def require_cohort_binding(db, workspace: str, epoch: int):
    if db.generation.format != "H" or db.generation.epoch != epoch:
        raise StaleGeneration("Save cohorts require the admitted H generation")
    if db.registry.workspace_id() != workspace:
        raise ValueError("Save cohort belongs to another storage workspace")


def commit_cohort(
    db, journal: Path, *, workspace: str, epoch: int, career_id: int, cut,
    package_ids, read_owner, apply_changes, checkpoint=lambda _: None,
    proof_revision=None, read_proof_revision=None,
):
    """Commit already validated packages or recover their previous receipt."""
    require_cohort_binding(db, workspace, epoch)
    if not package_ids:
        raise ValueError("Expected a nonempty cohort")
    scope = {"workspace_id": workspace, "epoch": epoch, "career_id": career_id,
             "cut": list(cut), "importer": COHORT_IMPORT_REVISION, "package_ids": sorted(package_ids)}
    if (proof_revision is None) != (read_proof_revision is None):
        raise ValueError("Expected both the planned revision and its verifier")
    if proof_revision is not None:
        scope["proof_revision"] = proof_revision
    import_id = digest_journal(scope)
    intent = journal / f"{import_id}.intent.json"
    receipt_file = journal / f"{import_id}.receipt.json"

    # Preserve registry admission through publication of the filesystem receipt.
    # Retrying a committed import reads the durable witness without a new SQL commit.
    with db.write_guard(), db.connect() as conn:
        if read_owner(conn) != "package":
            raise ValueError("Save cohort package writer is not admitted")
        old_intent = read_journal(intent)
        old_receipt = read_journal(receipt_file)
        committed = conn.execute(f"SELECT receipt_json FROM {RECEIPTS} WHERE import_id=?", (import_id,)).fetchone()
        if old_intent is not None and old_intent != scope:
            raise ValueError("Save cohort intent diverges from the import request")
        if committed is not None:
            receipt = json.loads(committed[0])
            if old_receipt is not None and old_receipt != receipt:
                raise ValueError("Save cohort receipt diverges from its committed witness")
            if old_intent is None:
                write_journal(intent, scope)
            if old_receipt is None:
                write_journal(receipt_file, receipt)
            return receipt
        if old_receipt is not None:
            raise ValueError("Save cohort receipt has no committed witness")
        if read_cohort_cut(conn, career_id) != tuple(cut):
            raise StaleCohort("Save cohort cut changed before import")
        if read_proof_revision is not None and read_proof_revision(conn) != proof_revision:
            raise StaleCohort("Fixture evidence changed before the save cohort committed")
        if old_intent is None:
            write_journal(intent, scope)
        checkpoint("before_transaction")

        with db.transaction() as writer:
            writer.create_function('atlas_save_cohort_writer', 0, lambda: 1)
            changes = apply_changes(writer)
            receipt = {**changes, "scope": scope, "import_id": import_id}
            writer.execute(f"INSERT INTO {RECEIPTS} VALUES (?,?)",
                           (import_id, json.dumps(receipt, allow_nan=False, sort_keys=True)))
            checkpoint("before_commit")
        checkpoint("after_commit")
        write_journal(receipt_file, receipt)
        checkpoint("after_receipt")
        return receipt
