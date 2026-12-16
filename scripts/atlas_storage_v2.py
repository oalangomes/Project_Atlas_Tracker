"""Prepare and verify Atlas Storage v2 in a dedicated, non-operational directory."""

from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager
import hashlib
import os
from pathlib import Path
import json
import shutil
import sqlite3
import tempfile
from threading import Event, Thread
from time import perf_counter

from atlas.derived_legacy_review import legacy_review_revision, restore_legacy_review_revision
from scripts.atlas_cycle5_publication import Publication
from scripts.atlas_cycle6_hybrid import HybridDatabase, install_database
from scripts.atlas_cycle8_reconciliation import copy_database, materialize, read_only, verification_files
from scripts.atlas_cycle9_authority import Authority, Generation
from scripts.atlas_recovery_rehearsal import digest, readonly, receipt_inventory
from scripts.storage_codec_prototype import copy_all, create_variant
from scripts.storage_player_state_migration import atomic_json, stage


GIB = 1024 ** 3
ARGILA_WORKSPACE = "ws_f5151a33099c"


def allocated(path):
    if os.name != "nt":
        return path.stat().st_blocks * 512
    import ctypes as c
    from ctypes import wintypes as w

    class StandardInfo(c.Structure):
        _fields_ = [("allocated", c.c_longlong), ("size", c.c_longlong), ("links", w.DWORD),
                    ("delete_pending", w.BOOLEAN), ("directory", w.BOOLEAN)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    kernel.CreateFileW.restype = w.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = (w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
    kernel.GetFileInformationByHandleEx.restype = w.BOOL
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    handle = kernel.CreateFileW(str(path), 128, 7, None, 3, 0, None)
    if handle == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        info = StandardInfo()
        if not kernel.GetFileInformationByHandleEx(handle, 1, c.byref(info), c.sizeof(info)):
            raise c.WinError(c.get_last_error())
        return info.allocated
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def observe_volumes(directories, evidence):
    paths = {path.stat().st_dev: path for path in directories}
    stop = Event()
    phase = ["initial"]
    peaks = {}

    def observe():
        while not stop.is_set():
            minimum = peaks.setdefault(phase[0], {})
            for path in paths.values():
                try:
                    free = shutil.disk_usage(path).free
                except FileNotFoundError:
                    if os.name != "nt" or not Path(path.anchor).is_dir():
                        raise
                    free = shutil.disk_usage(path.anchor).free
                name = str(path)
                minimum[name] = min(minimum.get(name, free), free)
            stop.wait(2)

    thread = Thread(target=observe, daemon=True)
    thread.start()
    try:
        yield lambda name: phase.__setitem__(0, name)
    finally:
        stop.set()
        thread.join()
        atomic_json(evidence, peaks)


def require_space(directory, required):
    available = shutil.disk_usage(directory).free
    if available < required:
        raise ValueError(f"{directory}: {available} bytes free, {required} required")


def _checkpoint_sidecars(path):
    return [sidecar for ext in ("-wal", "-journal")
            if (sidecar := Path(str(path) + ext)).exists() and sidecar.stat().st_size]


def checkpoint_existing(path, *, reader=None):
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=30)) as conn:
        busy, logged, checkpointed = conn.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
        if busy or logged != checkpointed:
            raise ValueError(f"SQLite could not finish the checkpoint for {path.name}.")
        if reader is not None:
            reader.close()


def restore_checkpoint(source, target):
    before = source.stat()
    if _checkpoint_sidecars(source):
        raise ValueError("The checkpoint contains an unmerged journal.")
    written = hashlib.sha256()
    with source.open("rb") as origin, target.open("xb") as destination:
        for block in iter(lambda: origin.read(8 * 1024 ** 2), b""):
            destination.write(block)
            written.update(block)
        destination.flush()
        os.fsync(destination.fileno())
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or _checkpoint_sidecars(source):
        raise ValueError("The sealed source changed during restore.")
    proof = written.hexdigest()
    if digest(target) != proof:
        raise ValueError("The restored file differs from the independent backup.")
    return proof


def checkpoint(path, *, immutable=False):
    stat = path.stat()
    if immutable and _checkpoint_sidecars(path):
        raise ValueError("The source has uncheckpointed pages.")
    mode = "?mode=ro&immutable=1" if immutable else "?mode=ro"
    with closing(sqlite3.connect(path.as_uri() + mode, uri=True)) as conn:
        conn.execute("BEGIN")
        page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        size = page_size * conn.execute("PRAGMA page_count").fetchone()[0]
        snapshots = conn.execute("SELECT id FROM snapshots ORDER BY import_sequence,id").fetchall()
        rows = conn.execute("SELECT count(*) FROM player_states").fetchone()[0]
        receipts = receipt_inventory(conn)
    after = path.stat()
    if immutable and ((stat.st_size, stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns)
                      or _checkpoint_sidecars(path)):
        raise ValueError("The source changed during checkpoint inspection.")
    return {"bytes": size, "snapshots": len(snapshots), "lastSnapshot": snapshots[-1][0],
            "staticRows": rows, "receipts": receipts}


def budget(source, static_rows):
    margin = max(GIB, source // 10)
    static = static_rows * 2600 + GIB // 4
    compact = source + margin
    conversion = 2 * (source + static) + margin
    # Installation can retain the original allocation and append static pages.
    # Reserve its journal on the destination and the VACUUM temp file separately.
    return {"backup": source + margin, "intake": source + margin, "staging": static + 2 * compact,
            "conversion": conversion, "sqliteTemp": source + static + margin,
            "targetIncludingIntake": source + conversion, "margin": margin}


def require_volumes(*reservations):
    by_volume = {}
    for directory, amount in reservations:
        device = directory.stat().st_dev
        path, accumulated = by_volume.get(device, (directory, 0))
        by_volume[device] = (path, accumulated + amount)
    for directory, required in by_volume.values():
        require_space(directory, required)


def sealed_copy(source, destination):
    if source.stat().st_dev == destination.parent.stat().st_dev or destination.exists():
        raise ValueError("Use a new backup file on a separate volume.")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as origin:
        # Pin one WAL snapshot for the duration of the incremental SQLite
        # backup. Otherwise a background writer can restart a long backup.
        origin.execute("BEGIN")
        page_size = origin.execute("PRAGMA page_size").fetchone()[0]
        size = page_size * origin.execute("PRAGMA page_count").fetchone()[0]
        require_space(destination.parent, size + max(GIB, size // 10))
        destination.touch(exist_ok=False)
        with closing(sqlite3.connect(destination)) as target:
            next_notice = 0

            def progress(status, remaining, total):
                nonlocal next_notice
                if total and (percent := 100 * (total - remaining) // total) >= next_notice:
                    print(f"backup {percent}%", flush=True)
                    next_notice = percent + 10

            origin.backup(target, pages=16384, progress=progress)
            origin.rollback()
            target.execute("PRAGMA journal_mode=DELETE")
            target.execute("PRAGMA cache_size=-131072")
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Backup failed integrity_check. Preserve the file for inspection.")
            if target.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Backup failed foreign_key_check. Preserve the file for inspection.")


def prepare(backup, work, stages, temp_dir, settings, *, resume_static=False):
    baseline = checkpoint(backup, immutable=True)
    if not baseline["receipts"] or baseline["receipts"]["rows"] < 60:
        raise ValueError("Use the ARGILA checkpoint with the completed historical repair.")
    reserve = budget(baseline["bytes"], baseline["staticRows"])
    target_reserve = reserve["conversion"] if resume_static else reserve["targetIncludingIntake"]
    require_volumes((work.parent, target_reserve),
                    (stages.parent, reserve["staging"]), (temp_dir, reserve["sqliteTemp"]))
    if backup.stat().st_dev == work.parent.stat().st_dev:
        raise ValueError("Keep the independent backup on a separate volume.")
    if resume_static:
        evidence = _read_static_resume(work, stages, backup, baseline, settings)
    else:
        if work.exists() or stages.exists() or work == stages:
            raise ValueError("Each working directory must be new.")
        work.mkdir()
        stages.mkdir()
        evidence = None
    capacity_log = "capacity-resume-observed.json" if resume_static else "capacity-observed.json"
    with observe_volumes((work, stages, temp_dir), work / capacity_log) as phase:
        return _convert(backup, work, stages, temp_dir, settings, baseline, reserve, phase, evidence)


def _read_static_resume(work, stages, backup, baseline, settings):
    evidence = json.loads((work / "qualification.json").read_text(encoding="utf-8"))
    if (evidence.get("baseline") != baseline or evidence.get("backup") != str(backup)
            or set(evidence["stages"]) != {"reserved", "restored", "static_ready"}
            or (work / "direct.sqlite3").exists()
            or settings != json.loads((work / "qualification-settings.json").read_text(encoding="utf-8"))):
        raise ValueError("The recorded checkpoint, configuration or unfinished stage differs.")
    static = stages / "static" / "stage" / "players.sqlite3"
    receipt = json.loads((stages / "static" / "published.json").read_text(encoding="utf-8"))
    expected = evidence["stages"]["restored"]["sha256"]
    source, sidecar = receipt["source"], receipt["sidecar"]
    intake = work / "intake.sqlite3"
    if (source["sha256"] != expected or Path(source["path"]) != intake
            or intake.stat().st_size != baseline["bytes"] or _checkpoint_sidecars(intake)
            or Path(sidecar["path"]) != static or sidecar["bytes"] != static.stat().st_size
            or sidecar["sha256"] != digest(static)):
        raise ValueError("The completed static stage does not match the restored checkpoint.")
    return evidence


def _convert(backup, work, stages, temp_dir, settings, baseline, reserve, phase, evidence=None):
    resuming = evidence is not None
    if evidence is None:
        evidence = {"baseline": baseline, "reservation": reserve, "backup": str(backup), "stages": {}}
        atomic_json(work / "qualification-settings.json", settings)
    elapsed_before = evidence["stages"].get("static_ready", {}).get("elapsedSeconds", 0)
    t0 = perf_counter()

    def record(name, **values):
        evidence["stages"][name] = {"elapsedSeconds": round(elapsed_before + perf_counter() - t0, 3), **values}
        atomic_json(work / "qualification.json", evidence)
        print(name, flush=True)

    intake = work / "intake.sqlite3"
    if resuming:
        static = stages / "static" / "stage" / "players.sqlite3"
        record("static_reused", bytes=static.stat().st_size)
    else:
        record("reserved")
        # The restored A serves as both the stage source and the rollback control.
        phase("restore")
        checksum = restore_checkpoint(backup, intake)
        record("restored", sha256=checksum)
        phase("static_stage")
        static = stage(intake, stages / "static")
        record("static_ready", bytes=static.stat().st_size)
    packed = stages / ("dynamic-sequential.sqlite3" if resuming else "dynamic.sqlite3")
    packed.touch(exist_ok=False)
    phase("dynamic_stage")
    with readonly(intake) as source, closing(create_variant(packed, True)) as target:
        count, seconds = copy_all(source, target, compressed=True)
        if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("The dynamic sidecar failed integrity_check.")
    record("dynamic_ready", bytes=packed.stat().st_size, rows=count, durationSeconds=seconds)
    require_volumes((work, reserve["conversion"]), (temp_dir, reserve["sqliteTemp"]))
    hybrid_path = work / "direct.sqlite3"
    phase("conversion")
    hybrid = install_database(hybrid_path, source=intake, static=static, packed=packed)
    a_bytes = allocated(intake)
    h_bytes = allocated(hybrid_path)
    reduction = 1 - h_bytes / a_bytes
    record("converted", aAllocatedBytes=a_bytes, hAllocatedBytes=h_bytes, reduction=reduction)
    _qualify_h(work, hybrid, settings, baseline, reserve, phase, record)
    return evidence


def check_integrity(conn):
    findings = [row[0] for row in conn.execute("PRAGMA integrity_check")]
    if findings != ["ok"]:
        raise ValueError(f"SQLite integrity_check failed: {findings[:5]}")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite foreign_key_check failed.")


def _qualify_h(work, hybrid, settings, baseline, reserve, phase, record):
    intake = work / "intake.sqlite3"
    hybrid_path = hybrid.path
    a_bytes, h_bytes = allocated(intake), allocated(hybrid_path)
    if h_bytes * 10 > a_bytes * 7:
        raise ValueError(f"Storage saving {1 - h_bytes / a_bytes:.2%} is below the approved 30%.")
    phase("verification")
    with hybrid.connect() as conn:
        conn.execute("PRAGMA cache_size=-131072")
        check_integrity(conn)
        record("hybrid_integrity_verified", integrityCheck="ok", foreignKeyViolations=0)
        receipts = Publication._verify_receipts(conn, settings)
        if receipt_inventory(conn) != baseline["receipts"]:
            raise ValueError("Receipt inventory differs from the independent backup.")
    record("hybrid_receipts_verified", receipts=receipts)
    phase("rehearsal_copy")
    require_space(work, h_bytes + reserve["margin"])
    rehearsal = work / "rehearsal-h.sqlite3"
    h_checksum = restore_checkpoint(hybrid_path, rehearsal)
    authority = Authority(work)
    initial = authority.initialize(intake, workspace_id=ARGILA_WORKSPACE)
    phase("publish_rehearsal")
    generation = authority.switch(initial, lambda _: rehearsal)
    record("hybrid_qualified", receipts=receipts, epoch=generation.epoch, sealedCandidate=str(hybrid_path),
           sealedCandidateSha256=h_checksum)


def resume_converted(work):
    evidence_path = work / "qualification.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    settings = json.loads((work / "qualification-settings.json").read_text(encoding="utf-8"))
    paths = (work / "intake.sqlite3", work / "direct.sqlite3")
    completed = evidence["stages"]["converted"]
    if ((work / "authority.sqlite3").exists() or (work / "rehearsal-h.sqlite3").exists()
            or any(_checkpoint_sidecars(path) for path in paths)
            or tuple(allocated(path) for path in paths)
            != (completed["aAllocatedBytes"], completed["hAllocatedBytes"])):
        raise ValueError("The completed candidate or its rehearsal state has changed.")
    t0 = perf_counter()

    def record(name, **values):
        evidence["stages"][name] = {"elapsedSeconds": round(completed["elapsedSeconds"] + perf_counter() - t0, 3),
                                    **values}
        atomic_json(evidence_path, evidence)
        print(name, flush=True)

    temp_dir = Path(tempfile.gettempdir()).resolve(strict=True)
    size = evidence["baseline"]["bytes"]
    margin = evidence["reservation"]["margin"]
    require_volumes((work, 2 * (size + completed["hAllocatedBytes"]) + margin),
                    (temp_dir, size + margin))
    with observe_volumes((work, temp_dir), work / "capacity-validation-observed.json") as phase:
        _qualify_h(work, HybridDatabase(paths[1]), settings, evidence["baseline"], evidence["reservation"],
                   phase, record)
    _run_rehearsal(work, settings)


def resume_publication(work):
    evidence_path = work / "qualification.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    settings = json.loads((work / "qualification-settings.json").read_text(encoding="utf-8"))
    authority = Authority(work)
    initial = authority.current()
    intake, clean, rehearsal = (work / name for name in ("intake.sqlite3", "direct.sqlite3", "rehearsal-h.sqlite3"))
    stages = evidence["stages"]
    baseline, physical = evidence["baseline"], stages["converted"]
    if (initial != Generation(1, "A", intake) or "hybrid_qualified" in stages
            or stages["hybrid_integrity_verified"]["integrityCheck"] != "ok"
            or stages["hybrid_receipts_verified"]["receipts"] != baseline["receipts"]["rows"]
            or any(_checkpoint_sidecars(path) for path in (intake, clean, rehearsal))
            or allocated(intake) != physical["aAllocatedBytes"]
            or any(allocated(path) != physical["hAllocatedBytes"] for path in (clean, rehearsal))):
        raise ValueError("The unpublished rehearsal does not match the sealed qualification record.")
    temp_dir = Path(tempfile.gettempdir()).resolve(strict=True)
    size, margin = baseline["bytes"], evidence["reservation"]["margin"]
    require_volumes((work, 2 * size + physical["hAllocatedBytes"] + margin), (temp_dir, size + margin))
    with closing(read_only(intake)) as origin:
        revision = legacy_review_revision(origin)
    for path in (clean, rehearsal):
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            with conn:
                if conn.execute("SELECT epoch FROM hybrid_writes WHERE id=1").fetchone() != (0,):
                    raise ValueError("The hybrid candidate received application writes.")
                restore_legacy_review_revision(conn, revision)
    stages["legacy_review_revision_preserved"] = {"revision": revision[0] if revision else None}
    atomic_json(evidence_path, evidence)
    print("legacy_review_revision_preserved", flush=True)
    normalized = digest(clean, logical=True)
    if digest(rehearsal, logical=True) != normalized:
        raise ValueError("The compact rehearsal differs from the clean candidate.")
    with observe_volumes((work, temp_dir), work / "capacity-publication-observed.json") as phase:
        phase("publish_rehearsal")
        generation = authority.switch(initial, lambda _: rehearsal)
    stages["hybrid_qualified"] = {"epoch": generation.epoch, "receipts": baseline["receipts"]["rows"],
                                  "sealedCandidate": str(clean), "normalizedPagesSha256": normalized}
    atomic_json(evidence_path, evidence)
    print("hybrid_qualified", flush=True)
    _run_rehearsal(work, settings)


def _run_rehearsal(work, settings):
    # Isolate profile and save discovery from the installed Atlas.
    os.environ.update(LOCALAPPDATA=str(work / "local"), USERPROFILE=str(work / "user"),
                      ATLAS_AUTO_MATCH_ANALYSIS="0")
    from atlas.paths import global_settings_path

    atomic_json(global_settings_path(), settings)
    consumers(work)
    reconcile(work, settings)


def consumers(work):
    from scripts.atlas_cycle8_reconciliation import publish_control_report
    from scripts.atlas_sports_mcp import SportsTools
    from scripts.storage_player_state_flows import run_trial

    authority = Authority(work)
    generation = authority.current()
    if generation.format != "H":
        raise ValueError("Start the consumer checks on the qualified H rehearsal.")
    hybrid = authority.database(generation)
    # Open the restored A through the same fenced read path without switching
    # back to it or admitting writes to the retired generation.
    initial = authority.database(Generation(1, "A", work / "intake.sqlite3"))
    settings = json.loads((work / "qualification-settings.json").read_text(encoding="utf-8"))
    initial.settings_payload = hybrid.settings_payload = settings
    with initial.connect() as conn:
        cut, career, season = conn.execute("""SELECT id,career_id,season_index FROM snapshots
                ORDER BY import_sequence DESC,id DESC LIMIT 1""").fetchone()
        first, second = [row[0] for row in conn.execute("""SELECT p.ea_player_id FROM player_states p
            JOIN snapshots s ON s.id=p.snapshot_id AND s.managed_team_ea_id=p.team_ea_id
            WHERE s.id=? ORDER BY p.overall DESC,p.ea_player_id LIMIT 2""", (cut,))]
        fixture = conn.execute("""SELECT fixture_id FROM fixture_observations WHERE snapshot_id=?
            AND is_completed=1 AND managed_team_involved=1 ORDER BY date DESC,fixture_id DESC LIMIT 1""",
                               (cut,)).fetchone()[0]
    scope = {"workspace": ARGILA_WORKSPACE, "career_id": career, "season_index": season, "snapshot_id": cut}
    tools_a = SportsTools(initial.path, ARGILA_WORKSPACE, career, cut, immutable=True)
    tools_h = SportsTools(hybrid.path, ARGILA_WORKSPACE, career, cut, immutable=True)
    checked = []
    for name, arguments in (("career_context", {}), ("data_coverage", {}), ("recent_form", {}),
                            ("match_stats", {"fixture_id": fixture}), ("player_progress", {"player_id": first})):
        left, right = (client.call(name, {**scope, **arguments}, Event()) for client in (tools_a, tools_h))
        left["next_cursor"], right["next_cursor"] = bool(left["next_cursor"]), bool(right["next_cursor"])
        if left != right or not left["items"]:
            raise ValueError(f"The live Sports MCP contract differs for {name}.")
        reference = left["items"][0]["evidence_refs"][0]
        proofs = [client.call("verify_evidence", {**scope, "reference": reference}, Event())
                  for client in (tools_a, tools_h)]
        if proofs[0] != proofs[1] or not proofs[0]["verified"]:
            raise ValueError(f"Sports MCP could not rematerialize the proof for {name}.")
        checked.append(name)
    evidence = {"cut": cut, "sportsMcp": [*checked, "verify_evidence"]}
    atomic_json(work / "consumers.json", evidence)
    a_routes, h_routes = [run_trial(db, cut, first, second, 1, 180, set(), stored_profile=True)["routes"]
                         for db in (initial, hybrid)]
    evidence.update(a=a_routes, h=h_routes)
    atomic_json(work / "consumers.json", evidence)
    for name, left in a_routes.items():
        if "sha256" not in left or left["sha256"] != h_routes[name].get("sha256"):
            raise ValueError(f"The consumer comparison failed for {name}.")
    # The inference response is controlled, and publication passes through the
    # real Commission writer. Keep this write confined to the rehearsal fork.
    publish_control_report(hybrid, force_refresh=True)
    with hybrid.connect() as conn:
        control = conn.execute("""SELECT snapshot_id,scope_key,source_hash
            FROM technical_commission_report_cache WHERE model='cycle8-control' AND snapshot_id=?""",
                               (cut,)).fetchone()
    if control is None:
        raise ValueError("The controlled Commission report was not committed on H.")
    evidence["controlledCommissionReportPublished"] = dict(control)
    atomic_json(work / "consumers.json", evidence)


def reconcile(work, settings, *, resume=False):
    with ExitStack() as opened:
        _reconcile(work, settings, resume=resume, opened=opened)


def reversal_receipt_proof(hybrid, restored, settings, receipts, pending):
    files = {}
    for path in (hybrid, restored):
        for entry in (path, *_checkpoint_sidecars(path)):
            stat = entry.stat()
            files[str(entry)] = [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]
    return {"files": files, "settings": settings, "receipts": receipts, "pendingCuts": sorted(pending)}


def _reconcile(work, settings, *, resume, opened):
    authority = Authority(work)
    generation = authority.current()
    restored = work / "reconciled.sqlite3"
    published = resume and generation.format == "A" and generation.path == restored
    if published:
        # The registry commits only after cross-format verification. Recover the
        # evidence file if the process stopped immediately after that commit.
        with closing(authority._connect(read_only=True)) as registry:
            previous = registry.execute("SELECT format,path FROM generations WHERE epoch=?",
                                        (generation.epoch - 1,)).fetchone()
        if not previous or previous[0] != "H":
            raise ValueError("The published A has no H rehearsal predecessor.")
        hybrid_path = authority._database_path(previous[1])
    elif generation.format == "H":
        hybrid_path = generation.path
    else:
        raise ValueError("The qualified rehearsal must be using H.")
    evidence = json.loads((work / "qualification.json").read_text(encoding="utf-8"))
    consumer_path = work / "consumers.json"
    control = (json.loads(consumer_path.read_text(encoding="utf-8")).get("controlledCommissionReportPublished")
               if consumer_path.is_file() else None)

    def has_control(conn):
        if control is None:
            return False
        return conn.execute("""SELECT 1 FROM technical_commission_report_cache
            WHERE model='cycle8-control' AND snapshot_id=? AND scope_key=? AND source_hash=?""",
                            (control["snapshot_id"], control["scope_key"], control["source_hash"])).fetchone() is not None

    with closing(read_only(hybrid_path)) as conn:
        writes = conn.execute("SELECT epoch FROM hybrid_writes WHERE id=1").fetchone()[0]
        receipts = receipt_inventory(conn)
        pending = {row[0] for row in conn.execute("SELECT snapshot_id FROM derived_historical_pending")}
        control_preserved = has_control(conn)
    if control is not None and not control_preserved:
        raise ValueError("The committed Commission control was not found on H.")
    if not writes and not control_preserved:
        raise ValueError("Exercise a committed H import or report before testing reversal.")
    size = evidence["baseline"]["bytes"]
    margin = max(GIB, size // 10)
    temp_dir = Path(tempfile.gettempdir()).resolve(strict=True)
    if resume:
        authority._database_path(restored)
        print("opening_existing_reversal", flush=True)
        # Retain the WAL index across admission and the writable checkpoint.
        candidate_reader = opened.enter_context(closing(read_only(restored)))
        if candidate_reader.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
            raise ValueError("The existing reversal has no committed A materialization.")
        page_size = candidate_reader.execute("PRAGMA page_size").fetchone()[0]
        materialized_size = page_size * candidate_reader.execute("PRAGMA page_count").fetchone()[0]
        growth = max(0, materialized_size - restored.stat().st_size)
        print(json.dumps({"reversalDataGrowthBytes": growth, "reversalMarginBytes": margin,
                          "sqliteTempBytes": size + margin, "work": str(work), "temp": str(temp_dir)}), flush=True)
        if not published:
            require_volumes((work, growth + margin), (temp_dir, size + margin))
    else:
        require_volumes((work, 2 * size + hybrid_path.stat().st_size + margin), (temp_dir, size + margin))

    def verify_a():
        print("checking_reversal_receipts_and_report", flush=True)
        with closing(read_only(restored)) as conn:
            conn.row_factory = sqlite3.Row
            if receipt_inventory(conn) != receipts:
                raise ValueError("The reconciled receipt inventory has changed.")
            if control_preserved and not has_control(conn):
                raise ValueError("The reconciled A lost the Commission control report.")
            if not published:
                path = work / "reversal-receipts-verified.json"
                proof = reversal_receipt_proof(hybrid_path, restored, settings, receipts, pending)
                previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
                if previous != proof:
                    Publication._verify_receipts(conn, settings, pending_cuts=pending)
                    atomic_json(path, proof)
                else:
                    print("reusing_verified_reversal_receipts", flush=True)

    def prepare_a(current):
        if not resume:
            copy_database(current.path, restored)
            materialize(restored)
        elif _checkpoint_sidecars(restored):
            # Let SQLite finish folding the committed WAL. Leave recovery to
            # SQLite if interrupted here, before publishing any new authority.
            print("checkpointing_existing_reversal_wal", flush=True)
            checkpoint_existing(restored, reader=candidate_reader)
        verify_a()
        print("checking_reversal_parity_and_integrity", flush=True)
        return restored

    if published:
        verify_a()
        result = generation
    else:
        with observe_volumes((work, temp_dir), work / "reversal-capacity-observed.json") as phase:
            phase("resume-reconciliation" if resume else "reconcile")
            result = authority.switch(generation, prepare_a,
                                      verify_progress=lambda table: print(f"reversal_checking {table}", flush=True),
                                      verify_audit=work / "reversal-audit.json")
    atomic_json(work / "reversal.json", {"committedHybridWrites": writes, "receipts": receipts,
                                        "commissionControlPreserved": control_preserved,
                                        "epoch": result.epoch, "database": str(result.path)})


def reversal_reservations(hybrid_size, estimated_a_size):
    # The rollback journal saves each original page once. Allow record headers
    # and sector padding in addition to the original hybrid database size.
    journal = hybrid_size + hybrid_size // 100 + 1024 ** 2
    plain = estimated_a_size + max(GIB, estimated_a_size // 10)
    return {"stagingBytes": plain + journal, "closedABytes": plain, "temporaryBytes": plain}


def prepare_reversal(source, target, estimated_a_size):
    if estimated_a_size <= 0:
        raise ValueError("Supply a positive size estimate for the materialized A.")
    temp = Path(tempfile.gettempdir()).resolve(strict=True)
    required = reversal_reservations(source.stat().st_size, estimated_a_size)
    require_volumes((target.parent, required["stagingBytes"]), (temp, required["temporaryBytes"]))
    before = verification_files(source)
    if len(before) != 1:
        raise ValueError("Checkpoint the H source after stopping writers before preparing a reversal.")
    with readonly(source) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
            raise ValueError("The reversal source is not a hybrid Atlas database.")
    copy_database(source, target)
    materialize(target, rollback_journal=True)
    if before != verification_files(source):
        raise ValueError("The source H changed while staging the reversal. Preserve the isolated output.")
    print(json.dumps({"candidate": str(target), "bytes": target.stat().st_size, **required}), flush=True)


def measure_first_profile(work):
    from scripts.storage_player_state_flows import run_trial

    launcher = work / "reversal-launcher.json"
    if not launcher.is_file() or json.loads(launcher.read_text(encoding="utf-8-sig")).get("format") != "A":
        # The A audit reads the same disk as H, which would skew the one
        # requested first-open measurement.
        raise ValueError("Complete the isolated A launcher check before timing the Profile.")
    seal = json.loads((work / "catch-up.json").read_text(encoding="utf-8"))
    evidence = work / "first-profile.json"
    if evidence.is_file():
        recorded = json.loads(evidence.read_text(encoding="utf-8"))
        print(json.dumps(recorded))
        if recorded["candidateSha256"] != seal["hybridSha256"] or "first_ms" not in recorded["profile"]:
            raise ValueError("The recorded Profile request did not pass for this candidate.")
        return
    candidate = work / "direct.sqlite3"
    if _checkpoint_sidecars(candidate):
        raise ValueError("The Profile check needs the closed, qualified H candidate.")
    qualifications = json.loads((work / "qualification.json").read_text(encoding="utf-8"))
    cut = qualifications["baseline"]["lastSnapshot"]
    with readonly(work / "intake.sqlite3") as conn:
        first, second = [row[0] for row in conn.execute("""SELECT p.ea_player_id FROM player_states p
            JOIN snapshots s ON s.id=p.snapshot_id AND s.managed_team_ea_id=p.team_ea_id
            WHERE s.id=? ORDER BY p.overall DESC,p.ea_player_id LIMIT 2""", (cut,))]
    authority = Authority(work)
    db = authority.database(Generation(authority.current().epoch + 1, "H", candidate))
    db.settings_payload = json.loads((work / "qualification-settings.json").read_text(encoding="utf-8"))
    route = "profile_with_attribute_history"
    # No preliminary HTTP call. The system file cache is left as-is.
    trial = run_trial(db, cut, first, second, 0, 180, set(), only={route}, stored_profile=True)
    result = trial["routes"][route]
    proof = {"candidateCut": seal["cut"], "candidateSha256": seal["hybridSha256"], "profileCut": cut,
             "playerId": first, "cache": "new Atlas process; Windows file cache unmodified", "profile": result}
    atomic_json(evidence, proof)
    print(json.dumps(proof), flush=True)
    if "first_ms" not in result:
        raise ValueError("The controlled first Profile request did not complete.")


def operational_preflight(work, active):
    def read_json(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))

    def read_evidence(name):
        path = work / name
        return read_json(path) if path.is_file() and path.stat().st_size else {}

    seal = read_json(work / "catch-up.json")
    reversal = read_evidence("reversal.json")
    launcher = read_evidence("reversal-launcher.json")
    profile = read_evidence("first-profile.json")
    audit = read_evidence("catch-up-audit.json")
    hybrid = work / "direct.sqlite3"
    backup = Path(seal["sourceBackup"])
    reference = Path(seal.get("sourceReference", seal["sourceBackup"]))
    backup_proof = read_json(backup.parent / "integrity-proof.json")
    faults = []
    if (launcher.get("format"), launcher.get("epoch"), launcher.get("receipts")) != (
            "A", reversal.get("epoch"), reversal.get("receipts", {}).get("rows")) or not reversal.get(
            "commissionControlPreserved"):
        faults.append("The launcher evidence does not confirm the validated A reversal.")
    profile_result = profile.get("profile", {})
    measured_hash = profile.get("candidateSha256")
    measured_generation = seal.get("profileHybridSha256", seal.get("previousHybridSha256", ""))
    if measured_hash not in {seal["hybridSha256"], measured_generation} or profile_result.get("status") != 200:
        faults.append("The first Profile request lacks a successful response for this H candidate.")
    if (backup_proof["IntegrityCheck"] != "ok" or backup_proof["ForeignKeyViolations"]
            or backup_proof["SHA256"].casefold() != seal.get("backupSha256", seal["sourceSha256"]).casefold()):
        faults.append("The independent backup has no matching integrity evidence.")
    inputs = {"files": verification_files(hybrid, reference), "checkHybrid": True}
    if (audit.get("inputs") != inputs or not audit.get("parityComplete")
            or _checkpoint_sidecars(hybrid) or _checkpoint_sidecars(backup)):
        faults.append("The H candidate or the backup changed after verification.")

    before = verification_files(active)
    active_info = None
    active_hash = None
    if len(before) == 1:
        with readonly(active) as conn:
            active_info = conn.execute("""SELECT count(*),
                (SELECT id FROM snapshots ORDER BY import_sequence DESC,id DESC LIMIT 1) FROM snapshots""").fetchone()
        if active_info == (seal["snapshots"], seal["cut"]):
            if active == reference and audit.get("inputs") == inputs and audit.get("parityComplete"):
                active_hash = seal["sourceSha256"]
            else:
                active_hash = digest(active)
    if before != verification_files(active) or active_hash != seal["sourceSha256"].lower():
        faults.append("The operational A differs from the independent backup. Seal and apply the remaining delta.")
    if (active.parent / "storage-authority.json").exists() or (active.parent / "authority.sqlite3").exists():
        faults.append("The operational workspace already has a storage binding or registry.")
    a_bytes = active.stat().st_size
    h_bytes = hybrid.stat().st_size
    temp = Path(tempfile.gettempdir()).resolve(strict=True)
    reservations = {active.parent.stat().st_dev: (active.parent, h_bytes + max(GIB, h_bytes // 10))}
    device = temp.stat().st_dev
    directory, required = reservations.get(device, (temp, 0))
    reservations[device] = (directory, required + a_bytes + max(GIB, a_bytes // 10))
    capacity = {}
    for directory, required in reservations.values():
        available = shutil.disk_usage(directory).free
        capacity[str(directory)] = {"freeBytes": available, "requiredBytes": required}
        if available < required:
            faults.append(f"{directory}: {available} bytes available, {required} bytes required.")
    qualification = read_json(work / "qualification.json")
    earlier_a = (work / "reconciled.sqlite3").stat().st_size
    estimated_reversal = earlier_a + max(0, a_bytes - qualification["baseline"]["bytes"])
    rollback = reversal_reservations(h_bytes, estimated_reversal)
    staging_free = shutil.disk_usage(work).free
    free_after_transfer = shutil.disk_usage(active.parent).free - h_bytes
    if work.stat().st_dev == active.parent.stat().st_dev:
        staging_free = free_after_transfer
    after_transfer = active.parent.stat().st_dev
    for directory, required_bytes in ((work, rollback["stagingBytes"]), (active.parent, rollback["closedABytes"])):
        volumes = {}
        for path, amount in ((directory, required_bytes), (temp, rollback["temporaryBytes"])):
            device = path.stat().st_dev
            previous_path, previous_bytes = volumes.get(device, (path, 0))
            volumes[device] = (previous_path, previous_bytes + amount)
        for device, (path, amount) in volumes.items():
            remaining = shutil.disk_usage(path).free - (h_bytes if device == after_transfer else 0)
            if remaining < amount:
                faults.append(f"Post-write reversal at {directory} needs {amount} bytes on {path}; {remaining} available.")
    proof = {"cut": seal["cut"], "snapshots": seal["snapshots"], "receipts": seal["receipts"]["rows"],
             "activeCut": active_info[1] if active_info else None,
             "activeSnapshots": active_info[0] if active_info else None,
             "reversalEpoch": reversal.get("epoch"), "profileFirstMs": profile_result.get("first_ms"),
             "profileCandidateCut": profile.get("candidateCut"), "sourceReference": str(reference),
             "independentBackupCut": seal.get("independentBackupCut", seal["cut"]),
             "a": str(active), "h": str(hybrid), "backup": str(backup), "hSha256": seal["hybridSha256"],
             "aAllocatedBytes": seal["baselineBytes"], "hAllocatedBytes": seal["hybridBytes"],
             "reduction": seal["reduction"], "temporaryDirectory": str(temp), "capacity": capacity,
             "rollback": {**rollback, "estimatedABytes": estimated_reversal, "stagingFreeBytes": staging_free,
                          "operationalFreeAfterTransferBytes": free_after_transfer},
             "blockers": faults}
    atomic_json(work / "operational-preflight.json", proof)
    print(json.dumps(proof), flush=True)
    if faults:
        raise ValueError("The operational preflight found blockers. See operational-preflight.json.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    estimate = sub.add_parser("budget")
    estimate.add_argument("source", type=Path)
    estimate.add_argument("--checkpoint-estimate", action="store_true",
                          help="Estimate from stable checkpoint pages when read-only WAL access is unavailable.")
    backup = sub.add_parser("backup")
    backup.add_argument("source", type=Path)
    backup.add_argument("destination", type=Path)
    conversion = sub.add_parser("prepare")
    conversion.add_argument("backup", type=Path)
    conversion.add_argument("work", type=Path)
    conversion.add_argument("stages", type=Path)
    conversion.add_argument("settings", type=Path, help="Explicit generation settings exported read-only from the source.")
    qualification = sub.add_parser("qualify")
    qualification.add_argument("backup", type=Path)
    qualification.add_argument("work", type=Path)
    qualification.add_argument("stages", type=Path)
    qualification.add_argument("settings", type=Path)
    qualification.add_argument("--resume-static", action="store_true",
                               help="Reuse a complete static stage before the first H conversion.")
    reversal = sub.add_parser("reconcile")
    reversal.add_argument("work", type=Path)
    reversal.add_argument("settings", type=Path)
    reversal.add_argument("--resume", action="store_true",
                          help="Verify and publish the existing materialized A, including its SQLite WAL.")
    checks = sub.add_parser("consumers")
    checks.add_argument("work", type=Path)
    resumed = sub.add_parser("resume-converted")
    resumed.add_argument("work", type=Path)
    publication = sub.add_parser("resume-publication")
    publication.add_argument("work", type=Path)
    incremental = sub.add_parser("catch-up")
    incremental.add_argument("work", type=Path)
    incremental.add_argument("backup", type=Path)
    incremental.add_argument("captures", type=Path)
    frozen = sub.add_parser("sync-frozen-a")
    frozen.add_argument("work", type=Path)
    frozen.add_argument("active", type=Path)
    frozen.add_argument("captures", type=Path)
    frozen.add_argument("--cut", type=int, required=True)
    frozen.add_argument("--verified-baseline", type=Path,
                        help="Independent backup matching the already qualified H revision.")
    profile = sub.add_parser("first-profile")
    profile.add_argument("work", type=Path)
    preflight = sub.add_parser("preflight")
    preflight.add_argument("work", type=Path)
    preflight.add_argument("active", type=Path)
    staging = sub.add_parser("prepare-reversal")
    staging.add_argument("source", type=Path)
    staging.add_argument("target", type=Path)
    staging.add_argument("--estimated-a-bytes", type=int, required=True)
    args = parser.parse_args()
    if args.command == "budget":
        info = checkpoint(args.source.resolve(strict=True), immutable=args.checkpoint_estimate)
        print(json.dumps({"source": info, "reservation": budget(info["bytes"], info["staticRows"])}))
    elif args.command == "backup":
        sealed_copy(args.source.resolve(strict=True), args.destination.resolve())
    elif args.command in {"prepare", "qualify"}:
        settings = json.loads(args.settings.read_text(encoding="utf-8"))
        work = args.work.resolve()
        prepare(args.backup.resolve(strict=True), work, args.stages.resolve(),
                Path(tempfile.gettempdir()).resolve(strict=True), settings,
                resume_static=getattr(args, "resume_static", False))
        if args.command == "qualify":
            _run_rehearsal(work, settings)
    elif args.command == "consumers":
        consumers(args.work.resolve(strict=True))
    elif args.command == "resume-converted":
        resume_converted(args.work.resolve(strict=True))
    elif args.command == "resume-publication":
        resume_publication(args.work.resolve(strict=True))
    elif args.command in {"catch-up", "sync-frozen-a"}:
        from scripts.atlas_storage_v2_delta import catch_up, sync_frozen_a

        work = args.work.resolve(strict=True)
        temp = Path(tempfile.gettempdir()).resolve(strict=True)
        # Hold a separate SQLite write lock for the H candidate. Its update may
        # run alongside the reversal audit, which holds the rehearsal registry.
        with closing(sqlite3.connect(work / "catch-up-lock.sqlite3", timeout=7200)) as lease:
            lease.execute("BEGIN IMMEDIATE")
            captures = args.captures.resolve(strict=True)
            if args.command == "sync-frozen-a":
                baseline = args.verified_baseline.resolve(strict=True) if args.verified_baseline else None
                with observe_volumes((work, temp), work / "frozen-sync-capacity-observed.json") as phase:
                    sync_frozen_a(work, args.active.resolve(strict=True), captures, args.cut, phase=phase,
                                  verified_baseline=baseline)
                return
            backup = args.backup.resolve(strict=True)
            evidence = work / "catch-up.json"
            existing = json.loads(evidence.read_text(encoding="utf-8")) if evidence.is_file() else {}
            if existing.get("sourceBackup") == str(backup):
                # A second invocation for the sealed cut must leave its peak
                # space measurements available to the operational preflight.
                catch_up(work, backup, captures)
            else:
                with observe_volumes((work, temp), work / "catch-up-capacity-observed.json") as phase:
                    catch_up(work, backup, captures, phase=phase)
    elif args.command == "first-profile":
        measure_first_profile(args.work.resolve(strict=True))
    elif args.command == "preflight":
        operational_preflight(args.work.resolve(strict=True), args.active.resolve(strict=True))
    elif args.command == "prepare-reversal":
        prepare_reversal(args.source.resolve(strict=True), args.target.resolve(), args.estimated_a_bytes)
    else:
        reconcile(args.work.resolve(strict=True), json.loads(args.settings.read_text(encoding="utf-8")),
                  resume=args.resume)


if __name__ == "__main__":
    main()
