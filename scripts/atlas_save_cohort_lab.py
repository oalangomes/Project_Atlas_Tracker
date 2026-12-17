"""Run the FC26 package importer under a private Storage V2 H authority."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from uuid import uuid4

from atlas.db import StaleGeneration
from atlas.fc26_save_extraction import read_save_package
from atlas.fc26_save_possession import SavePossessionImporter, persist_linked_save_observations
from atlas.fc26_save_transfer_fees import EVENT_TYPE, SOURCE
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_possession_lab import _digest, _read_journal, _write_journal


PREFIX = "atlas-save-cohort-lab-"
REVISION = "save-cohort-lab-v1"
_RECEIPTS = "lab_save_cohort_receipts"
_RESOURCES = (
    "fc26_save_possession", "fc26_save_passes", "fc26_save_player_passes",
    "fc26_save_passing_comparison", "fc26_save_participation", "fc26_save_career_feed",
    "fc26_save_career_setup", "transfer_market_events",
)


def _fee_condition(event):
    return " OR ".join(f"({row}.source='{SOURCE}' AND {row}.event_type='{EVENT_TYPE}')"
                       for row in {"INSERT": ("NEW",), "UPDATE": ("OLD", "NEW"), "DELETE": ("OLD",)}[event])


def _gate(table, event):
    name = f"lab_save_cohort_{table}_{event.lower()}"
    condition = f"({_fee_condition(event)}) AND " if table == "transfer_market_events" else ""
    return name, (f"CREATE TRIGGER {name} BEFORE {event} ON {table} "
                  f"WHEN {condition}atlas_save_cohort_writer() IS NOT 1 "
                  f"BEGIN SELECT RAISE(ABORT, 'Save cohort belongs to the package importer'); END")


_GATES = dict(_gate(table, event) for table in (*_RESOURCES, _RECEIPTS)
              for event in ("INSERT", "UPDATE", "DELETE"))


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
        # A filesystem journal cannot atomically commit with rows in several
        # resources. This private witness is committed in the same transaction.
        conn.execute(f"""CREATE TABLE {_RECEIPTS} (
            import_id TEXT PRIMARY KEY, receipt_json TEXT NOT NULL CHECK(json_valid(receipt_json))
        ) STRICT""")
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


def _owner(conn):
    gates = dict(conn.execute("SELECT name,sql FROM sqlite_schema WHERE type='trigger' "
                              "AND name GLOB 'lab_save_cohort_*'"))
    if gates == _GATES:
        return "package"
    if not gates:
        return "legacy"
    raise ValueError("The save cohort writer gates are incomplete or modified")


def transfer_save_cohort_writer(root, workspace, *, epoch, expected, target, checkpoint=lambda _: None):
    if {expected, target} != {"legacy", "package"}:
        raise ValueError("Expected a transfer between the two save cohort writers")
    db, _ = _lab_database(root, workspace, epoch)
    with db.transaction() as conn:
        if _owner(conn) != expected:
            raise ValueError("Unexpected save cohort writer")
        if target == "package":
            for ddl in _GATES.values():
                conn.execute(ddl)
        else:
            for name in _GATES:
                conn.execute(f"DROP TRIGGER {name}")
        if _owner(conn) != target:
            raise RuntimeError("Save cohort writer transfer did not take effect")
        checkpoint("before_transfer_commit")
    return target


def _cut(conn, career_id):
    row = conn.execute(
        """SELECT id,import_sequence,content_hash FROM snapshots WHERE career_id=?
           ORDER BY import_sequence DESC,id DESC LIMIT 1""", (career_id,),
    ).fetchone()
    if row is None:
        raise ValueError("The requested career has no visible cut")
    return tuple(row)


def apply_save_cohort(root, workspace, *, epoch, career_id, cut, packages, checkpoint=lambda _: None):
    """Import all packages selected for one scan as a unit at the supplied cut."""
    return _apply_cohort(root, workspace, epoch=epoch, career_id=career_id, cut=cut, packages=packages,
                         read_package=read_save_package, checkpoint=checkpoint)


def _apply_cohort(root, workspace, *, epoch, career_id, cut, packages, read_package, checkpoint=lambda _: None):
    decoded = {}
    flags = set()
    for path in packages:
        package, match, mtime, selection = read_package(path)
        decoded[package.manifest["package_id"]] = (package.manifest, match, mtime)
        flags.add(selection)
    if len(flags) != 1:
        raise ValueError("Expected a nonempty cohort with one comparison selection")
    scope = {"workspace_id": workspace, "epoch": epoch, "career_id": career_id,
             "cut": list(cut), "importer": REVISION, "package_ids": sorted(decoded)}
    import_id = _digest(scope)
    db, journal = _lab_database(root, workspace, epoch)
    intent = journal / f"{import_id}.intent.json"
    receipt_file = journal / f"{import_id}.receipt.json"

    # Preserve registry admission through publication of the filesystem receipt.
    # Retrying a committed import reads the durable witness without a new SQL commit.
    with db.write_guard(), db.connect() as conn:
        if _owner(conn) != "package":
            raise ValueError("Save cohort package writer is not admitted")
        old_intent = _read_journal(intent)
        old_receipt = _read_journal(receipt_file)
        committed = conn.execute(f"SELECT receipt_json FROM {_RECEIPTS} WHERE import_id=?", (import_id,)).fetchone()
        if old_intent is not None and old_intent != scope:
            raise ValueError("Save cohort intent diverges from the import request")
        if committed is not None:
            receipt = json.loads(committed[0])
            if old_receipt is not None and old_receipt != receipt:
                raise ValueError("Save cohort receipt diverges from its committed witness")
            if old_intent is None:
                _write_journal(intent, scope)
            if old_receipt is None:
                _write_journal(receipt_file, receipt)
            return receipt
        if old_receipt is not None:
            raise ValueError("Save cohort receipt has no committed witness")
        if _cut(conn, career_id) != tuple(cut):
            raise StaleGeneration("Save cohort cut changed before import")
        if old_intent is None:
            _write_journal(intent, scope)
        checkpoint("before_transaction")

        with db.transaction() as writer:
            writer.create_function("atlas_save_cohort_writer", 0, lambda: 1)
            links = {}
            observed_at = {}
            decisions = {}
            linked_fixtures = {}
            for package_id, (manifest, match, mtime) in sorted(decoded.items()):
                link = SavePossessionImporter._linked_observation(writer, match)
                if link is not None:
                    linked_career = writer.execute("SELECT career_id FROM snapshots WHERE id=?", (link[1],)).fetchone()[0]
                    if linked_career != career_id:
                        link = None
                links[match] = link
                observed_at[match] = max(mtime, observed_at.get(match, 0))
                decisions[package_id] = {"source_sha256": manifest["source_sha256"],
                                         "producer_version": manifest["producer_version"],
                                         "extraction_id": manifest["extraction_id"], "link": list(link) if link else None}
                if link:
                    linked_fixtures[package_id] = link[0]
            changed = persist_linked_save_observations(writer, links, observed_at)
            for package_id, fixture_id in linked_fixtures.items():
                decisions[package_id]["fixture_changed_in_cohort"] = fixture_id in changed
            receipt = {"scope": scope, "import_id": import_id,
                       "changed_fixtures": sorted(changed), "decisions": decisions}
            writer.execute(f"INSERT INTO {_RECEIPTS} VALUES (?,?)",
                           (import_id, json.dumps(receipt, allow_nan=False, sort_keys=True)))
            checkpoint("before_commit")
        checkpoint("after_commit")
        _write_journal(receipt_file, receipt)
        checkpoint("after_receipt")
        return receipt
