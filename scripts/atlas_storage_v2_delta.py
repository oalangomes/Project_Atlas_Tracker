"""Apply a sealed, append-only ARGILA update to its qualified H candidate."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

from atlas.json_storage_codec import pack_json_text
from atlas.manifest import SnapshotContract, SnapshotValidator
from scripts.atlas_cycle6_hybrid import HybridDatabase, HybridImporter, _views
from scripts.atlas_cycle8_reconciliation import HYBRID_TABLES, quote, schema, verification_files, verify
from scripts.atlas_recovery_rehearsal import CONTRACT, digest, receipt_inventory, readonly
from scripts.storage_player_state_migration import atomic_json


def _sync_table(conn, name, *, last_cut, immutable):
    table = quote(name)
    fields = list(conn.execute(f"PRAGMA latest.table_info({table})"))
    columns = [quote(field[1]) for field in fields]
    keys = [column for _, column in sorted((field[5], quote(field[1])) for field in fields if field[5])]
    if not keys:
        raise ValueError(f"The incremental scope needs a primary key in {name}.")
    insert = f"INSERT INTO main.{table} ({','.join(columns)})"
    if immutable and '"snapshot_id"' in columns:
        # The normal A writer cannot change a historical row in these tables.
        # The final canonical comparison still covers their entire history.
        conn.execute(f"{insert} SELECT * FROM latest.{table} WHERE snapshot_id>?", (last_cut,))
        return

    key_match = " AND ".join(f"old.{key} IS new.{key}" for key in keys)
    conn.execute(f"""DELETE FROM main.{table} AS old
        WHERE NOT EXISTS (SELECT 1 FROM latest.{table} AS new WHERE {key_match})""")
    payload = [column for column in columns if column not in keys]
    comparison = " AND ".join(f"old.{col} IS new.{col} AND typeof(old.{col})=typeof(new.{col})"
                              for col in payload) or "1"
    expressions = [f"new.{column}" for column in columns]
    reference = "main"
    if name == "player_dynamic_states":
        # H still holds the untouched dynamics from cut 157. Compare the two
        # plain checkpoints, then encode only the changed JSON values.
        reference = "baseline"
        packed = {'"stats_json"', '"breakdown_json"'}
        expressions = [f"atlas_pack(new.{column})" if column in packed else f"new.{column}" for column in columns]
    update = ("DO UPDATE SET " + ",".join(f"{col}=excluded.{col}" for col in payload)) if payload else "DO NOTHING"
    conn.execute(f"""{insert} SELECT {','.join(expressions)} FROM latest.{table} AS new
        WHERE NOT EXISTS (SELECT 1 FROM {reference}.{table} AS old WHERE {key_match} AND {comparison})
        ON CONFLICT ({','.join(keys)}) {update}""")


def catch_up(work, backup, capture_root, *, phase=lambda _: None, frozen_cut=None, verified_baseline=None):
    from scripts.atlas_storage_v2 import _checkpoint_sidecars, allocated, checkpoint_existing, require_volumes

    baseline = work / "intake.sqlite3"
    hybrid_path = work / "direct.sqlite3"
    qualification = json.loads((work / "qualification.json").read_text(encoding="utf-8"))
    verified = work / "catch-up.json"
    previous = json.loads(verified.read_text(encoding="utf-8")) if verified.is_file() else None
    if frozen_cut is None:
        control = json.loads((backup.parent / "copy-proof.json").read_text(encoding="utf-8-sig"))
    else:
        if previous is None:
            raise ValueError("A frozen update needs an already verified H baseline.")
        with readonly(backup) as source:
            count, cut = source.execute("""SELECT count(*),
                (SELECT id FROM snapshots ORDER BY import_sequence DESC,id DESC LIMIT 1) FROM snapshots""").fetchone()
            receipts = receipt_inventory(source)
        if cut != frozen_cut or receipts is None:
            raise ValueError(f"The closed operational source is at cut {cut}; expected {frozen_cut}.")
        print("sealing_frozen_A_source", flush=True)
        control = {"Path": backup, "Bytes": backup.stat().st_size, "Cut": cut,
                   "Snapshots": count, "Receipts": receipts["rows"], "SHA256": digest(backup)}
        if previous.get("sourceReference") == str(backup) and previous["sourceSha256"] == control["SHA256"]:
            if _checkpoint_sidecars(hybrid_path) or previous["hybridSha256"] != digest(hybrid_path):
                raise ValueError("The previously verified H candidate changed.")
            print(json.dumps(previous), flush=True)
            return
    extend_previous = previous is not None and previous["sourceSha256"] != control["SHA256"]
    if extend_previous:
        if verified_baseline is None:
            baseline = Path(previous["sourceBackup"]).resolve(strict=True)
            previous_backup_sha = previous.get("backupSha256", previous["sourceSha256"])
            baseline_cut = previous.get("independentBackupCut", previous["cut"])
        else:
            baseline = verified_baseline
            proof = json.loads((baseline.parent / "integrity-proof.json").read_text(encoding="utf-8-sig"))
            if (not baseline.samefile(proof["Path"]) or proof["IntegrityCheck"] != "ok"
                    or proof["ForeignKeyViolations"] or proof.get("SourceSHA256") != previous["sourceSha256"]
                    or proof["Snapshots"] != previous["snapshots"] or proof["Cut"] != previous["cut"]):
                raise ValueError("The independent baseline does not prove the current H revision.")
            previous_backup_sha = proof["SHA256"]
            baseline_cut = proof["Cut"]
        if digest(baseline).lower() != previous_backup_sha.lower():
            raise ValueError("The previous operational backup does not match the verified H cut.")
    if (not backup.samefile(control["Path"]) or backup.stat().st_size != control["Bytes"]
            or any(_checkpoint_sidecars(path) for path in (baseline, backup))
            or hybrid_path.resolve() != hybrid_path or hybrid_path.stat().st_nlink != 1):
        raise ValueError("Use the sealed operational backup and the original isolated H candidate.")
    last_cut = previous["cut"] if extend_previous else qualification["baseline"]["lastSnapshot"]
    earlier_count = previous["snapshots"] if extend_previous else qualification["baseline"]["snapshots"]
    with readonly(backup) as source, readonly(baseline) as earlier:
        snapshots = source.execute("SELECT * FROM snapshots ORDER BY import_sequence,id").fetchall()
        old_snapshots = earlier.execute("SELECT * FROM snapshots ORDER BY import_sequence,id").fetchall()
        receipts = receipt_inventory(source)
        reference_schema = schema(source)
    if (not receipts or not snapshots or len(snapshots) != control["Snapshots"] or receipts["rows"] != control["Receipts"]
            or snapshots[-1][0] != control["Cut"] or len(old_snapshots) != earlier_count
            or old_snapshots != snapshots[:earlier_count]
            or any(row[0] <= last_cut for row in snapshots[earlier_count:])):
        raise ValueError("The sealed operational cut is not an exact append to the qualified snapshot history.")

    database = HybridDatabase(hybrid_path)
    with database.read_only(), closing(database.connect()) as candidate:
        current = [tuple(row) for row in candidate.execute("SELECT * FROM snapshots ORDER BY import_sequence,id")]
        canonical = {tuple(item) for item in schema(candidate)
                     if item[2] not in HYBRID_TABLES and not item[1].startswith("hybrid_")}
        materialized = (candidate.execute("PRAGMA page_count").fetchone()[0]
                        * candidate.execute("PRAGMA page_size").fetchone()[0])
    if canonical != reference_schema or current not in (old_snapshots, snapshots):
        raise ValueError("The H schema or its snapshot history differs from the sealed sources.")
    if previous is not None:
        if (current == snapshots and not _checkpoint_sidecars(hybrid_path)
                and previous["sourceSha256"] == control["SHA256"]
                and previous["hybridSha256"] == digest(hybrid_path)):
            print(json.dumps(previous), flush=True)
            return

    bytes_a = control["Bytes"]
    growth = max(0, bytes_a - baseline.stat().st_size)
    margin = bytes_a // 10
    temp = Path(tempfile.gettempdir()).resolve(strict=True)
    physical = hybrid_path.stat().st_size
    pending = _checkpoint_sidecars(hybrid_path)
    reserve = 0
    if pending:
        reserve = max(0, materialized - physical) + margin
    if current == old_snapshots:
        reserve = max(0, materialized - physical) + 2 * (max(physical, materialized) + growth) + margin
    require_volumes((work, reserve), (temp, bytes_a + margin))
    print(json.dumps({"candidateReserveBytes": reserve, "sqliteTempBytes": bytes_a + margin,
                      "cut": snapshots[-1][0], "addedSnapshots": len(snapshots) - earlier_count}), flush=True)

    if pending:
        phase("incremental-checkpoint")
        checkpoint_existing(hybrid_path)
    if current == old_snapshots:
        phase("incremental-write")
        expected = (previous["hybridSha256"] if extend_previous else
                    qualification["stages"]["hybrid_qualified"]["normalizedPagesSha256"])
        if _checkpoint_sidecars(hybrid_path) or digest(hybrid_path, logical=not extend_previous) != expected:
            raise ValueError("The original H candidate changed before the incremental update.")
        validator = SnapshotValidator(SnapshotContract(CONTRACT))
        importer = HybridImporter(database, validator)
        with readonly(backup) as conn:
            added = conn.execute("""SELECT id,career_id,external_snapshot_id,content_hash,source_path
                FROM snapshots WHERE import_sequence>? ORDER BY import_sequence,id""", (earlier_count,)).fetchall()
        for sid, career, snapshot_id, content, archived_from in added:
            package = validator.validate(capture_root / "imported" / str(career) / Path(archived_from).name)
            if (package.snapshot_id, package.content_hash) != (snapshot_id, content):
                raise ValueError(f"The archived package differs from the original import for cut {sid}.")

        print("applying_operational_delta", flush=True)
        with closing(sqlite3.connect(hybrid_path.as_uri() + "?mode=rw", uri=True, timeout=30)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("BEGIN IMMEDIATE")
            _views(conn)
            conn.execute("PRAGMA defer_foreign_keys=ON")
            conn.execute("PRAGMA cache_size=-131072")
            conn.create_function("atlas_pack", 1, pack_json_text, deterministic=True)
            for alias, path in (("baseline", baseline), ("latest", backup)):
                conn.execute(f"ATTACH DATABASE ? AS {alias}", (path.as_uri() + "?mode=ro&immutable=1",))
                conn.execute(f"PRAGMA {alias}.cache_size=-131072")
            for sid, career, *_ in added:
                conn.execute("INSERT INTO main.snapshots SELECT * FROM latest.snapshots WHERE id=?", (sid,))
                conn.execute("INSERT INTO main.youth_player_states SELECT * FROM latest.youth_player_states WHERE snapshot_id=?",
                             (sid,))
                rows = [tuple(row) for row in conn.execute(
                    "SELECT * FROM latest.player_states WHERE snapshot_id=? ORDER BY ea_player_id", (sid,))]
                importer._persist_player_states(conn, career, sid, rows)
            triggers = {name for kind, name, _, _ in reference_schema if kind == "trigger"}
            for kind, name, _, _ in sorted(reference_schema, key=lambda item: (item[1] == "app_meta", item[1])):
                if kind != "table" or name in {"player_states", "snapshots", "youth_player_states", "sqlite_sequence"}:
                    continue
                immutable = f"immutable_{name}_update" in triggers
                try:
                    _sync_table(conn, name, last_cut=last_cut, immutable=immutable)
                except sqlite3.Error as error:
                    raise ValueError(f"Could not preserve the exact rows of {name}: {error}") from error
            # Deleted IDs are part of the operational state that a later insert
            # relies on, so preserve the original high-water marks and order.
            conn.execute("DELETE FROM main.sqlite_sequence")
            conn.execute("INSERT INTO main.sqlite_sequence SELECT * FROM latest.sqlite_sequence ORDER BY rowid")
            # The transaction enforces deferred foreign keys at commit. The
            # final audit checks the full database, including untouched rows.
            conn.execute("UPDATE hybrid_writes SET epoch=epoch+1 WHERE id=1")

    phase("incremental-verification")
    print("checking_incremental_parity_and_integrity", flush=True)
    counts = verify(hybrid_path, backup, check_hybrid=True,
                    progress=lambda table: print(f"catch_up_checking {table}", flush=True),
                    audit_path=work / "catch-up-audit.json")
    with closing(database.connect()) as conn:
        if receipt_inventory(conn) != receipts:
            raise ValueError("The updated H receipt inventory differs from the operational backup.")
    if _checkpoint_sidecars(hybrid_path):
        raise ValueError("Checkpoint H before sealing the updated candidate.")
    h_bytes = allocated(hybrid_path)
    a_bytes = allocated(backup)
    if h_bytes * 10 > a_bytes * 7:
        raise ValueError("The updated H database falls below the approved 30% physical saving.")
    evidence = {"cut": control["Cut"], "snapshots": len(snapshots), "receipts": receipts, "tables": counts,
                "sourceBackup": str(backup), "sourceSha256": control["SHA256"], "hybridSha256": digest(hybrid_path),
                "hybridBytes": h_bytes, "baselineBytes": a_bytes, "reduction": 1 - h_bytes / a_bytes}
    if frozen_cut is not None:
        evidence.update(sourceReference=str(backup), sourceBackup=str(baseline),
                        backupSha256=previous_backup_sha, independentBackupCut=baseline_cut,
                        previousHybridSha256=previous["hybridSha256"],
                        profileHybridSha256=previous.get("profileHybridSha256",
                                                        previous.get("previousHybridSha256", previous["hybridSha256"])))
    atomic_json(verified, evidence)
    print(json.dumps(evidence), flush=True)


def sync_frozen_a(work, active, capture_root, expected_cut, *, phase, verified_baseline=None):
    from atlas.instance_lock import SingleInstanceLock
    from scripts.atlas_storage_v2 import _checkpoint_sidecars, operational_preflight

    if active.parent.name != "ws_f5151a33099c" or active.name != "atlas_tracker.sqlite3":
        raise ValueError("The frozen source must be the operational ARGILA A file.")
    if (active.parent / "storage-authority.json").exists() or (active.parent / "authority.sqlite3").exists():
        raise ValueError("The operational ARGILA workspace has an authority binding.")
    if _checkpoint_sidecars(active):
        raise ValueError("The operational A journal is still pending after stopping Atlas.")
    with SingleInstanceLock(), closing(sqlite3.connect(active.as_uri() + "?mode=rw", uri=True, timeout=2)) as guard:
        guard.execute("BEGIN IMMEDIATE")
        if _checkpoint_sidecars(active):
            raise ValueError("A nonempty operational journal appeared before the writer lock.")
        if guard.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
            raise ValueError("The operational source is not in A.")
        before = verification_files(active)
        catch_up(work, active, capture_root, phase=phase, frozen_cut=expected_cut,
                 verified_baseline=verified_baseline)
        if before != verification_files(active):
            raise ValueError("The operational A changed during synchronization.")
        operational_preflight(work, active)
