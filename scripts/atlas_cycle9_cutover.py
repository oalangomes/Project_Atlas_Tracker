"""Rehearse A → H → A with independent processes and retained native packages."""

from contextlib import closing, redirect_stdout
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch
from uuid import uuid4

from atlas.importer import SnapshotImporter
from atlas.derived_receipts import historical_pending_available
from atlas.derived_recovery import plan_derived_recovery
from atlas.derived_recovery_execution import recover_derived_states
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.player_dynamics import PlayerDynamicsService
from atlas.repair_database import RepairDatabase
from atlas.settings import SettingsService
from atlas.watcher import HotFolderWatcher
from scripts.atlas_cycle5_publication import Publication
from scripts.atlas_cycle6_hybrid import DirectPublication, HybridImporter
from scripts.atlas_cycle8_reconciliation import (
    copy_database, ingest_paired_capture, materialize, publish_control_report, verify,
)
from scripts.atlas_cycle9_authority import Authority, StaleGeneration
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_state_flows import run_trial


def await_file(path, timeout=240, child=None):
    until = time.monotonic() + timeout
    while not path.exists():
        if child is not None and child.poll() is not None:
            _, error = child.communicate()
            raise RuntimeError(f"Worker {child.pid} exited before {path.name}: {error[-2500:]}")
        if time.monotonic() > until:
            raise TimeoutError(path.name)
        time.sleep(0.04)


def output(**value):
    print(json.dumps({"pid": os.getpid(), **value}), flush=True)


def counts(conn):
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    return tuple(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] if table in tables else 0 for table in (
        "snapshots", "player_states", "player_dynamic_states", "derived_generation_receipts",
        "technical_commission_report_cache", "match_stat_exports", "hub_season_stat_batches",
    ))


def verify_followup_import(database, cut):
    settings = SettingsService(database)._read_global_payload(migrate=False)
    with database.connect() as conn:
        imported = conn.execute("SELECT career_id,import_sequence FROM snapshots WHERE id=?", (cut,)).fetchone()
        newest, = conn.execute("""SELECT id FROM snapshots WHERE career_id=?
            ORDER BY import_sequence DESC LIMIT 1""", (imported["career_id"],)).fetchone()
        plan = plan_derived_recovery(conn, imported["career_id"], newest, settings=settings)
        db_bytes = conn.execute("PRAGMA page_size").fetchone()[0] * conn.execute("PRAGMA page_count").fetchone()[0]
        before = counts(conn)
    info = {"id": newest, "status": plan["status"], "generation": plan["generation"],
            "proof_statuses": {str(p["snapshotId"]): {
                kind: {key: p[kind].get(key) for key in ("status", "changedInputsComponents", "dependencies")}
                for kind in ("world", "dynamics")} for p in plan["generationReceipts"]["cuts"]}}
    required = 3 * db_bytes + max(1024**3, db_bytes // 10)
    parent = database.path.parent
    free = shutil.disk_usage(parent).free
    info["recovery_budget"] = {"required_bytes": required, "available_bytes": free}
    (parent / "historical-derivation-preview.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    if plan["status"] == "recovery_required":
        if free < required:
            raise RuntimeError(f"Derived recovery needs {required} bytes on the laboratory volume.")
        with database.write_guard():
            repair = RepairDatabase(database.path)
            info["recovery"] = recover_derived_states(
                repair, imported["career_id"], newest, settings=settings, apply=True,
                expected_plan_sha256=plan["planSha256"], archive_path=parent / "historical-undo.sqlite3",
            )
    with database.connect() as conn:
        checked = Publication._verify_receipts(conn, settings)
        after = counts(conn)
    if after[0] != before[0] or after[1] != after[2] or checked != 2 * after[0] or after[4:] != before[4:]:
        raise AssertionError("Historical insertion did not converge to a fully derived generation.")
    return {"before": before, "after": after, "receipts_verified": checked, "historical": info}


def worker(authority, action, arguments):
    lab = authority.directory
    generation = authority.current()
    db = authority.database(generation)
    if action == "read":
        with closing(db.connect()) as conn:
            conn.execute("BEGIN")
            before = counts(conn)
            (lab / "reader-ready").touch()
            await_file(lab / "reader-release")
            after = counts(conn)
            if after != before:
                raise AssertionError("Pinned reader changed generation.")
        try:
            with db.transaction():
                raise AssertionError("A retired writer was admitted.")
        except StaleGeneration:
            output(epoch=generation.epoch, counts=before, stale_rejected=True)
    elif action == "watch":
        root = lab / "watch"
        ready = root / "ready"
        ready.mkdir(parents=True, exist_ok=True)
        package = Path(arguments[0])
        target = ready / package.name
        shutil.copytree(package, target)
        validator = SnapshotValidator(SnapshotContract(CONTRACT))
        kind = HybridImporter if generation.format == "H" else SnapshotImporter
        watcher = HotFolderWatcher(kind(db, validator))
        with patch("atlas.watcher.read_snapshot_root", return_value=root), patch.object(
            watcher.save_possession, "scan_once", return_value=[]
        ):
            results = watcher.scan_once(read_save=False)
        if len(results) != 1 or results[0].status != "imported":
            raise RuntimeError(f"Watcher did not import: {[item.status for item in results]}")
        cut = results[0].database_snapshot_id
        if arguments[1:] == ["derive"]:
            PlayerDynamicsService(db).ensure_snapshot(cut)
        output(epoch=generation.epoch, cut=cut, status=results[0].status)
    elif action == "paired":
        record = ingest_paired_capture(db, lab / "paired", *(Path(p) for p in arguments))
        output(epoch=generation.epoch, record=record)
    elif action == "report":
        if arguments:
            def wait_for_publication():
                (lab / "report-ready").touch()
                await_file(lab / "report-release")

            try:
                publish_control_report(db, before_result=wait_for_publication)
            except StaleGeneration:
                output(epoch=generation.epoch, stale_report_rejected=True)
            else:
                raise AssertionError("In-flight report wrote to a retired generation.")
        else:
            publish_control_report(db)
            output(epoch=generation.epoch, report_published=True)
    elif action == "publish":
        staging = lab / "publication"
        staging.mkdir()
        publication = DirectPublication(staging, database=db)

        def prepare(current):
            return publication.publish().path

        authority.switch(generation, prepare,
                         checkpoint=lambda phase: os._exit(73) if phase == "after_commit" else None)
        raise AssertionError("Publisher should have exited after the authority commit.")
    elif action == "reconcile":
        if generation.format != "H":
            raise ValueError("Reconciliation to A requires a published hybrid generation.")
        candidate = lab / "reconciled.sqlite3"
        if candidate.exists():
            candidate = lab / f"reconciled-{uuid4().hex}.sqlite3"
        validation = {}

        def prepare(current):
            copy_database(current.path, candidate)
            materialize(candidate)
            validation["tables"] = verify(current.path, candidate)
            settings = SettingsService(db)._read_global_payload(migrate=False)
            with closing(db.connect()) as conn:
                pending = ({row[0] for row in conn.execute("SELECT snapshot_id FROM derived_historical_pending")}
                           if historical_pending_available(conn) else set())
                validation["receipts"] = Publication._verify_receipts(conn, settings, pending_cuts=pending)
                if pending:
                    validation["historical_recovery_pending"] = sorted(pending)
            return candidate

        next_generation = authority.switch(generation, prepare)
        output(epoch=next_generation.epoch, validation=validation)
    elif action == "http":
        with closing(db.connect()) as conn:
            cut = conn.execute("SELECT max(id) FROM snapshots").fetchone()[0]
            players = [row[0] for row in conn.execute("""SELECT p.ea_player_id FROM player_states p
                JOIN snapshots s ON s.id=p.snapshot_id AND s.managed_team_ea_id=p.team_ea_id
                WHERE s.id=? ORDER BY p.overall DESC,p.ea_player_id LIMIT 2""", (cut,))]
        with redirect_stdout(sys.stderr):
            routes = run_trial(db, cut, *players, 1, 30,
                               {"sports_mcp_player_progress"}, stored_profile=True)["routes"]
        output(epoch=generation.epoch, cut=cut, routes=routes)
    elif action == "probe":
        with closing(db.connect()) as conn:
            output(epoch=generation.epoch, format=generation.format, counts=counts(conn))
    elif action == "followup":
        output(epoch=generation.epoch, **verify_followup_import(db, int(arguments[0])))
    else:
        raise ValueError(action)


def main(lab, *, resume_initial=False, resume_final=False):
    root = Path(__file__).resolve().parents[1] / "artifacts"
    area = root / "atlas-cycle9-2026-12-10"
    if lab.parent != area or (lab.exists() and not (resume_initial or resume_final)):
        raise ValueError("Use a new subdirectory under the Cycle 9 artifacts directory.")
    six = root / "atlas-cycle6-2026-12-09" / "direct-native"
    eight = root / "atlas-cycle8-2026-12-10" / "reconciliacao-captura"
    intake = six / "intake.sqlite3"
    packages = {
        "first": six / "snapshot_20261207_121533_4d317c5f",
        "predecessor": eight / "snapshot_20261210_125701_c56b0507",
        "paired": eight / "snapshot_20261210_144817_3f32c488",
        "matchstats": next((eight / "MatchStats" / "imported").rglob("FC26_MatchStats_*")),
        "hub": eight / "MatchStats" / "hub-results",
        "final": eight / "snapshot_20261207_174659_6032c096",
    }
    raw_bytes = sum(p.stat().st_size for source in packages.values() for p in source.rglob("*") if p.is_file())
    budget = 12 * intake.stat().st_size + raw_bytes + 512 * 1024**2
    if budget > 8 * 1024**3 or shutil.disk_usage(area).free < budget:
        raise RuntimeError(f"Cutover disk preflight refused {budget} bytes.")
    if resume_initial or resume_final:
        authority = Authority(lab)
        evidence = json.loads((lab / "cutover.json").read_text(encoding="utf-8"))
        if resume_initial and (authority.current().epoch != 1 or "watcher_a" not in evidence or (lab / "publication").exists()):
            raise ValueError("Only a completed initial watch before publication can be resumed.")
        if resume_final and (authority.current().epoch != 3 or "restarted_watcher_a" not in evidence
                             or not all(evidence.get("http_parity", {}).values()) or "followup" in evidence):
            raise ValueError("Only a successful prior cutover with a final import can resume verification.")
    else:
        lab.mkdir()
        copy_database(intake, lab / "intake.sqlite3")
        Authority(lab).initialize("intake.sqlite3")
        evidence = {"budget_bytes": budget, "packages": {k: str(p.relative_to(root)) for k, p in packages.items()}}
    env = {**os.environ, "LOCALAPPDATA": str(lab / "local"), "USERPROFILE": str(lab / "user"),
           "SQLITE_TMPDIR": str(lab), "ATLAS_AUTO_MATCH_ANALYSIS": "0"}
    children = []

    def start(action, *arguments):
        child = subprocess.Popen(
            [sys.executable, "-B", "-m", "scripts.atlas_cycle9_cutover", str(lab), action, *map(str, arguments)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        children.append(child)
        return child

    def record(key, child, expected=0):
        stdout, stderr = child.communicate(timeout=300)
        if child.returncode != expected:
            raise RuntimeError(f"{key} returned {child.returncode}: {stderr[-2500:]}")
        evidence[key] = json.loads(stdout) if stdout else {"pid": child.pid, "exit_code": expected}
        (lab / "cutover.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(key, flush=True)

    def check_followup():
        before, after = evidence["reopened_a"]["counts"], evidence["end"]["counts"]
        if after[0] != before[0] + 1 or after[4:] != before[4:]:
            raise AssertionError("The new import did not preserve native match and report evidence.")
        # The retained package is a historical insertion. Its later cuts must
        # get new dynamic receipts, while source observations survive resequencing.
        record("followup", start("followup", evidence["restarted_watcher_a"]["cut"]))

    try:
        if resume_final:
            if "end" not in evidence:
                record("end", start("probe"))
            check_followup()
            return
        if not resume_initial:
            record("watcher_a", start("watch", packages["first"], "derive"))
        record("before_switch", start("probe"))
        reader = start("read")
        await_file(lab / "reader-ready", child=reader)
        report = start("report", "hold")
        await_file(lab / "report-ready", child=report)
        record("publisher_killed_after_commit", start("publish"), expected=73)
        record("reopened_h", start("probe"))
        if evidence["reopened_h"]["epoch"] != 2 or evidence["before_switch"]["counts"] != evidence["reopened_h"]["counts"]:
            raise AssertionError("The new reader did not see the committed hybrid with the original counts.")
        (lab / "reader-release").touch()
        (lab / "report-release").touch()
        record("old_reader", reader)
        record("old_report", report)
        record("native_hybrid_write", start("paired", *(packages[k] for k in ("predecessor", "paired", "matchstats", "hub"))))
        record("report_on_h", start("report"))
        record("before_reconciliation", start("probe"))
        record("http_h", start("http"))
        record("reconciliation", start("reconcile"))
        record("reopened_a", start("probe"))
        if evidence["reopened_a"]["epoch"] != 3 or evidence["reopened_a"]["counts"] != evidence["before_reconciliation"]["counts"]:
            raise AssertionError("The reconciled generation lost committed rows.")
        record("http_a", start("http"))
        routes_h = evidence["http_h"]["routes"]
        routes_a = evidence["http_a"]["routes"]
        http_parity = {route: bool(result.get("sha256")) and result["sha256"] == routes_a[route].get("sha256")
                       for route, result in routes_h.items()}
        evidence["http_parity"] = http_parity
        (lab / "cutover.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        if not http_parity or not all(http_parity.values()):
            raise AssertionError(f"HTTP parity failed: {http_parity}")
        record("restarted_watcher_a", start("watch", packages["final"]))
        record("end", start("probe"))
        check_followup()
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("action", nargs="?")
    parser.add_argument("arguments", nargs="*")
    resume = parser.add_mutually_exclusive_group()
    resume.add_argument("--resume-initial", action="store_true")
    resume.add_argument("--resume-final", action="store_true")
    args = parser.parse_args()
    if args.action:
        worker(Authority(args.lab), args.action, args.arguments)
    else:
        main(args.lab.resolve(), resume_initial=args.resume_initial, resume_final=args.resume_final)
