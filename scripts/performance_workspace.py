"""Prepare and serve a disposable, consistent Atlas copy for local measurements.

Source SQLite is read-only; all runtime paths belong to a newly created directory.
No watcher or media scan is started. HTTP mutations other than shutdown are denied.
"""
from __future__ import annotations

import argparse
import cProfile
from contextlib import closing
from datetime import datetime, timezone
import json
import os
import pstats
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import time
from urllib.parse import urlparse
from uuid import uuid4

WORKSPACE_ID = "ws_706572663031"
FORMAT = "atlas-performance-copy-v1"


def copy_database(source: Path, directory: Path, settings: dict | None = None,
                  progress=None) -> dict:
    source = source.resolve(strict=True)
    directory = directory.resolve()
    if not source.is_file() or directory == source or directory in source.parents:
        raise ValueError("Source must be an existing database outside the new directory")
    if directory.exists():
        raise ValueError("Performance directory must be new; existing data is never overwritten")
    parent = directory.parent
    if not parent.is_dir():
        raise ValueError("The parent directory must already exist")
    if shutil.disk_usage(parent).free < source.stat().st_size * 1.25 + 256 * 1024**2:
        raise ValueError("Insufficient free space for the database copy and runtime")
    directory.mkdir(exist_ok=False)
    base = directory / "local" / "ProjectAtlasTracker"
    target = base / "workspaces" / WORKSPACE_ID / "atlas_tracker.sqlite3"
    target.parent.mkdir(parents=True)
    started = time.perf_counter()
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=30)) as src:
        src.execute("PRAGMA query_only=ON")
        src.execute("BEGIN")
        source_snapshots = src.execute(
            "SELECT id,career_id,career_date,season_index,import_sequence FROM snapshots ORDER BY id").fetchall()
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst, pages=4096, progress=progress, sleep=0.05)
            copied_snapshots = dst.execute(
                "SELECT id,career_id,career_date,season_index,import_sequence FROM snapshots ORDER BY id").fetchall()
            if copied_snapshots != source_snapshots:
                raise RuntimeError("Copied snapshot context does not match the consistent source read")
            # The benchmark has no reason to retain a usable provider credential.
            if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'").fetchone():
                dst.execute("DELETE FROM app_settings WHERE key='llm_config'")
            dst.commit()
    snapshot_root = directory / "inputs" / "Snapshots"
    snapshot_root.mkdir(parents=True)
    registry = {"schemaVersion": 3, "activeWorkspaceId": WORKSPACE_ID, "workspaces": [{
        "id": WORKSPACE_ID, "name": "PERF01 isolado", "kind": "sandbox",
        "dataDir": f"workspaces/{WORKSPACE_ID}", "snapshotRoot": str(snapshot_root),
        "sourceWorkspaceId": None, "careerFingerprint": None, "archived": False,
    }]}
    (base / "workspaces.json").write_text(json.dumps(registry, indent=2), encoding="utf-8")
    settings = settings or {}
    public_settings = {"language": settings.get("language", "pt-BR"),
                       "hideWomensFootball": bool(settings.get("hideWomensFootball", False))}
    (base / "global_settings.json").write_text(json.dumps(public_settings), encoding="utf-8")
    manifest = {"version": FORMAT, "createdAt": datetime.now(timezone.utc).isoformat(),
                "source": str(source), "sourceSizeBytes": source.stat().st_size,
                "database": str(target), "directory": str(directory),
                "workspaceId": WORKSPACE_ID, "snapshotCount": len(source_snapshots),
                "snapshots": source_snapshots, "copySeconds": time.perf_counter() - started,
                "method": "SQLite online backup from mode=ro, explicit read transaction",
                "providerConfigurationRemoved": True, "watcherStarted": False}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def validate_copy(directory: Path) -> dict:
    directory = directory.resolve(strict=True)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    expected = directory / "local" / "ProjectAtlasTracker" / "workspaces" / WORKSPACE_ID / "atlas_tracker.sqlite3"
    if (manifest.get("version") != FORMAT or Path(manifest.get("directory", "")).resolve() != directory
            or Path(manifest.get("database", "")).resolve() != expected.resolve()
            or expected.resolve() == Path(manifest.get("source", "")).resolve()):
        raise ValueError("Invalid isolation manifest or database path")
    if not expected.is_file():
        raise ValueError("Copied database is missing")
    return manifest


def trace_derived_services(state, directory: Path) -> None:
    """Opt-in timings around the real services, including nested pending snapshots."""
    path = directory / "derived-events.jsonl"
    lock = threading.Lock()

    def record(event):
        with lock, path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")

    def instrument(service, phase):
        original = service.ensure_snapshot

        def measured(snapshot_id, *args, **kwargs):
            identifier, started = uuid4().hex, time.perf_counter()
            event = {"callId": identifier, "phase": phase, "snapshotId": int(snapshot_id)}
            record({**event, "event": "started", "atUtc": datetime.now(timezone.utc).isoformat()})
            outcome = "ready"
            try:
                return original(snapshot_id, *args, **kwargs)
            except BaseException as error:
                outcome = type(error).__name__
                raise
            finally:
                record({**event, "event": "finished", "outcome": outcome,
                        "elapsedMs": (time.perf_counter() - started) * 1000,
                        "atUtc": datetime.now(timezone.utc).isoformat()})

        service.ensure_snapshot = measured

    instrument(state.player_dynamics, "dynamics")
    instrument(state.player_dynamics.world, "world")


def serve_copy(directory: Path, port: int, *, trace_derived: bool = False) -> None:
    manifest = validate_copy(directory)
    directory = Path(manifest["directory"])
    # Configure this process before importing Atlas; never switch the user's registry.
    os.environ["LOCALAPPDATA"] = str(directory / "local")
    os.environ["USERPROFILE"] = str(directory / "profile")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from atlas.paths import initialize_workspace_context
    initialize_workspace_context(WORKSPACE_ID, sync_export_config=False)
    from atlas.db import Database
    from atlas.importer import SnapshotImporter
    from atlas.manifest import SnapshotContract, SnapshotValidator
    from atlas.watcher import HotFolderWatcher
    from atlas.server import AppState, AtlasHttpServer
    from atlas.server_http import ApiHandler

    class MeasurementState(AppState):
        def status(self):
            result = super().status()
            result.update(watcherActive=False, benchmarkIsolation={
                "version": FORMAT, "sourceDatabase": manifest["source"],
                "watcherStarted": False, "automaticImport": False})
            return result

    class MeasurementHandler(ApiHandler):
        def do_GET(self):
            if self.headers.get("X-Atlas-Profile") != "1":
                return super().do_GET()
            # Optional calibration only. Browser baseline requests do not send this header.
            profiler = cProfile.Profile()
            started = time.perf_counter()
            try:
                with profiler:
                    super().do_GET()
            finally:
                profiles = directory / "profiles"
                profiles.mkdir(exist_ok=True)
                identifier = uuid4().hex
                profiler.dump_stats(profiles / f"{identifier}.prof")
                stats = pstats.Stats(profiler).stats
                sql = [entry for (_, _, name), entry in stats.items()
                       if "sqlite3" in name and any(word in name for word in ("execute", "fetch"))]
                summary = {"path": urlparse(self.path).path, "seconds": time.perf_counter() - started,
                           "sqliteCalls": sum(entry[1] for entry in sql),
                           "sqliteOwnSeconds": sum(entry[2] for entry in sql),
                           "scope": "request thread, sqlite execute/fetch builtins; profiled calibration, not baseline"}
                (profiles / f"{identifier}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        def do_POST(self):
            if self.path == "/api/shutdown":
                return super().do_POST()
            self._json({"error": "Mutations disabled in the measurement instance"}, 405,
                       apply_presentation=False)

        def do_PUT(self):
            self._json({"error": "Mutations disabled in the measurement instance"}, 405,
                       apply_presentation=False)

        do_DELETE = do_PUT
        do_PATCH = do_PUT

    db = Database(Path(manifest["database"]))
    contract = SnapshotContract(root / "schemas" / "FC26_CareerTracker_Snapshot_Contract_v1.2.0.json")
    watcher = HotFolderWatcher(SnapshotImporter(db, SnapshotValidator(contract)))
    stopped = threading.Event()
    state = MeasurementState(db, watcher, root / "atlas" / "static", stopped)
    if trace_derived:
        trace_derived_services(state, directory)
    server = AtlasHttpServer(("127.0.0.1", port), state)
    server.RequestHandlerClass = MeasurementHandler
    threading.Thread(target=server.serve_forever, daemon=True).start()
    runtime = {"url": f"http://127.0.0.1:{server.server_address[1]}/", "pid": os.getpid(),
               "database": manifest["database"], "watcherStarted": False,
               "traceDerived": trace_derived,
               "startedAt": datetime.now(timezone.utc).isoformat()}
    (directory / "runtime.json").write_text(json.dumps(runtime, indent=2), encoding="utf-8")
    print(json.dumps(runtime), flush=True)
    try:
        stopped.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--source", type=Path, required=True)
    prepare.add_argument("--directory", type=Path, required=True)
    prepare.add_argument("--settings-file", type=Path)
    serve = sub.add_parser("serve")
    serve.add_argument("--directory", type=Path, required=True)
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--trace-derived", action="store_true", help="Append real world/dynamics timings per snapshot to derived-events.jsonl.")
    args = parser.parse_args()
    if args.command == "serve":
        serve_copy(args.directory, args.port, trace_derived=args.trace_derived)
        return
    settings = json.loads(args.settings_file.read_text(encoding="utf-8")) if args.settings_file else {}
    last = [0.0]

    def progress(status, remaining, total):
        now = time.monotonic()
        if now - last[0] >= 5 or not remaining:
            print(json.dumps({"phase": "backup", "remainingPages": remaining, "totalPages": total}), flush=True)
            last[0] = now

    manifest = copy_database(args.source, args.directory, settings, progress)
    print(json.dumps({k: v for k, v in manifest.items() if k != "snapshots"}), flush=True)


if __name__ == "__main__":
    main()
