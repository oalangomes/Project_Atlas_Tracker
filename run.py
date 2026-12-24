from __future__ import annotations

import argparse
import atexit
import base64
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from atlas.sports_read_identity import start_runtime

if __name__ == "__main__":
    start_runtime()

from atlas import __version__
from atlas.db import Database
from atlas.instance_lock import SingleInstanceLock, AtlasAlreadyRunning
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.paths import app_data_dir, database_path, log_dir, read_snapshot_root, initialize_workspace_context, write_snapshot_root
from atlas.server import AppState, AtlasHttpServer
from atlas.media import MediaLibrary, MediaWatcher
from atlas.reference import ReferenceImporter
from atlas.watcher import HotFolderWatcher
from atlas.match_stats_importer import MatchStatsImporter
from atlas.automatic_match_reports import AutomaticMatchReportWorker, activate_automatic_match_reports

PROJECT_ROOT = Path(__file__).resolve().parent
CONTRACT_PATH = PROJECT_ROOT / "schemas" / "FC26_CareerTracker_Snapshot_Contract_v1.2.0.json"
STATIC_DIR = PROJECT_ROOT / "atlas" / "static"


def available_port(preferred: int) -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("No available local port was found.")


def build_core(authority, *, allow_legacy_lab: bool = False) -> tuple[Database, SnapshotImporter]:
    contract = SnapshotContract(CONTRACT_PATH)
    validator = SnapshotValidator(contract)
    from scripts.atlas_cycle6_hybrid import HybridImporter

    db = authority.database()
    if db.generation.format != "H" and not allow_legacy_lab:
        raise ValueError("The operational runtime requires Layout H.")
    db.profile_database = database_path()
    importer_type = HybridImporter if db.generation.format == "H" else SnapshotImporter
    return db, importer_type(db, validator, profile_database=db.profile_database)


def build_cohort_save_reader(database, career_id: int | None = None, *, required: bool = False):
    """Attach the sole supported save producer to a previously admitted H."""
    from atlas.fc26_save_cohort_reader import FC26SaveCohortReader
    from atlas.fc26_save_writer import read_save_writer
    from atlas.save_cohort_import import RECEIPTS, read_cohort_cut
    from atlas.save_file import fc26_save_directory

    if getattr(getattr(database, "generation", None), "format", None) != "H":
        if required:
            raise ValueError("Save ingestion requires an authoritative H generation.")
        return None

    base = database.registry.directory / "save-ingestion"
    journal = base / "journal"
    spool = base / "packages"
    settings = base / "career.json"
    for path in (base, journal, spool, settings):
        if path.resolve() != path:
            raise ValueError("Save ingestion paths cannot redirect outside the storage authority.")
    with database.write_guard(), database.connect() as conn:
        if read_save_writer(conn) != "package":
            if required:
                raise ValueError("The H package writer has not been admitted.")
            return None
        source = fc26_save_directory()
        if source is None:
            raise ValueError("A local FC26 save directory could not be resolved.")
        conn.execute(f"SELECT import_id FROM {RECEIPTS} LIMIT 0")
        if settings.is_file():
            config = json.loads(settings.read_text(encoding="utf-8"))
            configured_id = config.get("careerId") if isinstance(config, dict) else None
            if type(configured_id) is not int or configured_id <= 0:
                raise ValueError("save-ingestion/career.json requires a positive integer careerId.")
            if career_id is not None and configured_id != career_id:
                raise ValueError("--save-career-id conflicts with save-ingestion/career.json.")
            career_id = configured_id
        if career_id is None:
            careers = conn.execute("SELECT DISTINCT career_id FROM snapshots ORDER BY career_id LIMIT 2").fetchall()
            if len(careers) != 1:
                raise ValueError("Select a career in save-ingestion/career.json when H has zero or multiple careers.")
            career_id = careers[0][0]
        read_cohort_cut(conn, career_id)
        journal.mkdir(parents=True, exist_ok=True)
        spool.mkdir(exist_ok=True)
    return FC26SaveCohortReader(database, source, spool, journal, workspace=database.registry.workspace_id(),
                                career_id=career_id, read_owner=read_save_writer)


def find_edge() -> Path | None:
    candidates: list[Path] = []
    for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        raw = os.environ.get(variable)
        if raw:
            candidates.append(Path(raw) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    found = shutil.which("msedge") or shutil.which("microsoft-edge")
    if found:
        candidates.append(Path(found))
    return next((path for path in candidates if path.is_file()), None)


def request_shutdown(url: str) -> None:
    try:
        request = urllib.request.Request(
            f"{url}api/shutdown",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(request, timeout=3).read()
    except Exception:
        pass


def launch_desktop(url: str, log) -> subprocess.Popen | None:
    edge = find_edge()
    if not edge:
        log("Microsoft Edge was not found; opening the default browser.")
        webbrowser.open(url)
        return None
    profile = app_data_dir() / "desktop_profile"
    profile.mkdir(parents=True, exist_ok=True)
    args = [
        str(edge),
        f"--app={url}",
        "--start-maximized",
        "--no-first-run",
        "--disable-session-crashed-bubble",
        "--disable-background-mode",
        "--disable-extensions",
        f"--user-data-dir={profile}",
    ]
    log(f"Opening desktop window: {edge}")
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write_runtime_state(url: str, pid: int) -> None:
    path = app_data_dir() / "runtime_state.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps({"url": url, "pid": pid, "startedAt": datetime.now().isoformat()}, ensure_ascii=False),
        encoding="utf-8",
    )
    os.replace(temp, path)


def register_hub_launcher(directory: Path) -> None:
    def quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    # The generated file contains local installation paths only. Encode the
    # command so cmd.exe need not interpret path characters or Unicode names.
    run_path = quote(f'"{PROJECT_ROOT / "run.py"}"')
    script = (
        f"Start-Process -FilePath {quote(sys.executable)} "
        f"-WorkingDirectory {quote(str(PROJECT_ROOT))} -WindowStyle Hidden "
        f"-ArgumentList @({run_path}, "
        "'--no-browser', '--ensure-running')"
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    path = directory / "atlas-hub-launch.cmd"
    temp = path.with_suffix(".tmp")
    temp.write_text(f"@echo off\npowershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand {encoded}\n",
                    encoding="ascii")
    os.replace(temp, path)


def running_atlas_url(directory: Path) -> str | None:
    try:
        url = json.loads((directory / "runtime_state.json").read_text(encoding="utf-8"))["url"]
        if isinstance(url, str) and re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/", url):
            return url
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Project Atlas Tracker")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--private-web-port", type=int, help="Enable the separate loopback listener for private web access")
    parser.add_argument("--desktop", action="store_true", help="Open the interface in a dedicated Edge app window")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--ensure-running", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--scan", action="store_true", help="Scan the hot folder once and exit")
    parser.add_argument("--import-snapshot", type=Path, help="Validate and import one snapshot without moving it")
    parser.add_argument("--workspace", help="Workspace ID for this run only")
    parser.add_argument("--verify-storage", action="store_true",
                        help="Verify the bound storage generation offline without starting writers")
    parser.add_argument("--authority-lab", type=Path, help="Use an initialized authority register in an isolated lab")
    parser.add_argument("--enable-auto-match-analysis", metavar="LOCAL_MODEL",
                        help="Enable automatic collective reports with an installed local Ollama model")
    parser.add_argument("--enqueue-auto-match", type=int, metavar="FIXTURE_ID",
                        help="Also request the report for one already-linked match")
    parser.add_argument("--save-reader", choices=("legacy", "cohort"), help=argparse.SUPPRESS)
    parser.add_argument("--save-career-id", type=int, help="Atlas career ID for unified save ingestion on H")
    args = parser.parse_args()
    if args.private_web_port is not None and (not 1 <= args.private_web_port <= 65535
            or args.private_web_port == args.port or args.verify_storage or args.scan or args.import_snapshot):
        parser.error("--private-web-port requires a distinct port and the normal server mode")
    if args.save_reader == "legacy":
        parser.error("The legacy save writer has been retired. Use an admitted H workspace.")
    if args.save_career_id is not None and args.save_career_id <= 0:
        parser.error("--save-career-id must be positive")
    explicit_save_ingestion = args.save_reader == "cohort" or args.save_career_id is not None
    if explicit_save_ingestion and (args.verify_storage or args.import_snapshot):
        parser.error("Save ingestion options require a watcher session or scan")
    if args.save_reader == "cohort":
        print("--save-reader cohort is deprecated. Admitted H workspaces use unified save ingestion automatically.",
              file=sys.stderr, flush=True)
    if args.enqueue_auto_match is not None and not args.enable_auto_match_analysis:
        parser.error("--enqueue-auto-match requires --enable-auto-match-analysis")
    if args.verify_storage and (args.authority_lab or args.scan or args.import_snapshot or args.desktop
                                or args.ensure_running or args.enable_auto_match_analysis):
        parser.error("--verify-storage is an offline workspace check")
    authority = None
    if args.authority_lab is not None:
        from scripts.atlas_cycle9_authority import Authority

        if args.workspace:
            parser.error("--authority-lab selects its own workspace")
        try:
            authority = Authority.in_artifacts(args.authority_lab)
            authority.current()
        except (OSError, RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        lab = authority.directory
        for name in ("local", "user", "watch"):
            if (lab / name).resolve() != lab / name:
                parser.error("Authority laboratory directories may not redirect outside the laboratory")
        if args.import_snapshot and not args.import_snapshot.resolve(strict=True).is_relative_to(lab):
            parser.error("The snapshot package must belong to the authority laboratory")
        os.environ.update(LOCALAPPDATA=str(lab / "local"), USERPROFILE=str(lab / "user"), SQLITE_TMPDIR=str(lab),
                          ATLAS_AUTO_MATCH_ANALYSIS="0")

    instance_lock = SingleInstanceLock()
    try:
        instance_lock.acquire(workspace_id=args.workspace)
    except AtlasAlreadyRunning as exc:
        if args.ensure_running:
            return 0
        if args.desktop:
            url = running_atlas_url(app_data_dir())
            if url:
                launch_desktop(url, lambda message: print(message, flush=True))
                return 0
        print(str(exc), file=sys.stderr, flush=True)
        return 2
    atexit.register(instance_lock.release)

    workspace_id = initialize_workspace_context(args.workspace, sync_export_config=False)
    if authority is not None:
        write_snapshot_root(authority.directory / "watch")
    else:
        from scripts.atlas_cycle9_authority import Authority

        authority = Authority.for_workspace(database_path().parent, workspace_id)
    if args.verify_storage:
        if authority is None:
            parser.error("The workspace has no bound storage authority.")
        database = authority.database()
        with database.connect() as conn:
            snapshots, latest = conn.execute("""SELECT count(*),
                (SELECT id FROM snapshots ORDER BY import_sequence DESC,id DESC LIMIT 1) FROM snapshots""").fetchone()
            receipts = conn.execute("SELECT count(*) FROM derived_generation_receipts").fetchone()[0]
            conn.execute("SELECT 1 FROM player_states LIMIT 1").fetchone()
        print(json.dumps({"workspaceId": workspace_id, "format": database.generation.format,
                          "epoch": database.generation.epoch, "path": str(database.path),
                          "snapshotRoot": str(read_snapshot_root()), "snapshots": snapshots,
                          "lastSnapshotId": latest, "receipts": receipts}))
        return 0
    session = datetime.now().strftime("%Y%m%d%H%M%S")
    log_path = log_dir() / f"atlas_start_{session}.log"
    report_logger = logging.getLogger("atlas.automatic_match_reports")
    previous_level = report_logger.level
    try:
        report_handler = logging.FileHandler(log_path, encoding="utf-8")
    except OSError:
        report_handler = None
    if report_handler is not None:
        report_handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s %(message)s"))
        report_logger.addHandler(report_handler)
        report_logger.setLevel(logging.INFO)

    def log(message: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {message}"
        try:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass
        if sys.stdout:
            print(line, flush=True)

    snapshot_worker = None
    try:
        log(f"Project Atlas Tracker v{__version__}")
        log(f"Workspace: {workspace_id}")
        log(f"Python: {sys.version.split()[0]} · {sys.executable}")
        if args.authority_lab is None:
            profile_db = database_path()
            if authority is None:
                if profile_db.exists():
                    raise ValueError("Layout A is offline. Migrate with "
                                     f"python -m scripts.atlas_layout_a_retirement --workspace {workspace_id} --offline")
                from scripts.atlas_layout_a_retirement import publish_workspace_h

                authority = publish_workspace_h(profile_db.parent, workspace_id)
            if authority.current().format != "H":
                raise ValueError("The operational runtime requires Layout H. Migrate the A authority with Storage V2.")
            initialize_workspace_context(workspace_id)
        db, importer = build_core(authority, allow_legacy_lab=args.authority_lab is not None)
        scan_guard = db.write_guard if authority is not None else nullcontext
        save_reader = (None if args.import_snapshot else
                       build_cohort_save_reader(db, args.save_career_id, required=explicit_save_ingestion))
        activate_automatic_match_reports(db, local_model=args.enable_auto_match_analysis,
                                         fixture_id=args.enqueue_auto_match)
        if args.import_snapshot:
            with scan_guard():
                result = importer.import_folder(args.import_snapshot, move_after=False)
            log(str(result))
            return 0 if result.status in {"imported", "duplicate"} else 1
        if save_reader is None:
            log("Binary save ingestion inactive: workspace has no admitted H package writer.")
        else:
            log(f"Unified save ingestion active for career {save_reader.career_id}, epoch {db.generation.epoch}.")
        if authority is not None and args.authority_lab is None and db.generation.format == "H" and not args.scan:
            from atlas.storage_import_worker import StorageImportWorker

            snapshot_worker = StorageImportWorker(db, workspace_id, CONTRACT_PATH)
        watcher = HotFolderWatcher(importer, scan_guard=scan_guard, save_reader=save_reader,
                                  snapshot_scan=snapshot_worker.scan if snapshot_worker else None)
        if args.scan:
            watcher.match_stats_importer = MatchStatsImporter(db)
            results = watcher.scan_once(strict_save=save_reader is not None)
            for result in results:
                log(str(result))
            return 0 if all(r.status != "failed" for r in results) else 1

        shutdown_event = threading.Event()
        reference_importer = ReferenceImporter(db)
        seeded = reference_importer.ensure_builtin()
        log("Bundled EA FC reference data loaded." if seeded else "EA FC reference data already available.")
        media_library = MediaLibrary(db)
        media_watcher = MediaWatcher(media_library)
        state = AppState(db, watcher, STATIC_DIR, shutdown_event, media_library, reference_importer,
                         authority_lab=authority.directory if args.authority_lab is not None else None)

        def reconcile_media_after_snapshot(results) -> None:
            if any(result.status == "imported" for result in results):
                media_library.reconcile_assignments(limit=100000)

        watcher.on_results = reconcile_media_after_snapshot
        port = available_port(args.port)
        server = AtlasHttpServer(("127.0.0.1", port), state)
        remote_server = None
        if args.private_web_port is not None:
            from atlas.remote_web import RemoteWebServer
            origins = {item.strip() for item in os.environ.get("ATLAS_WEB_ORIGINS", "").split(",") if item.strip()}
            try:
                remote_server = RemoteWebServer(args.private_web_port, server, os.environ.get("ATLAS_WEB_TOKEN", ""), origins)
            except (OSError, ValueError):
                server.server_close()
                raise
        automatic_reports = AutomaticMatchReportWorker(db)
        automatic_reports.start()
        watcher.start()
        media_watcher.start()
        if remote_server is not None:
            remote_thread = threading.Thread(target=remote_server.serve_forever, name="atlas-private-web", daemon=True)
            remote_thread.start()
            log(f"Private web listener active on 127.0.0.1:{args.private_web_port}.")
        url = f"http://127.0.0.1:{port}/"
        write_runtime_state(url, os.getpid())
        if os.name == "nt":
            try:
                register_hub_launcher(app_data_dir())
            except OSError as exc:
                log(f"Could not register the Hub launcher: {exc}")
        log(f"Local server: {url}")
        root = read_snapshot_root()
        log(f"Snapshot root: {root if root else 'not configured yet'}")

        desktop_process: subprocess.Popen | None = None
        if args.desktop:
            def open_desktop() -> None:
                nonlocal desktop_process
                desktop_process = launch_desktop(url, log)
                if desktop_process:
                    # Edge can hand an app URL to an already running browser
                    # instance and exit immediately. That is not a closed UI;
                    # only tie Atlas lifetime to a process that stayed attached.
                    try:
                        rc = desktop_process.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        rc = desktop_process.wait()
                        log(f"Desktop window closed (code {rc}).")
                        request_shutdown(url)
                    else:
                        log(f"Desktop URL handed to an existing browser instance (code {rc}); Atlas remains available.")
            threading.Thread(target=open_desktop, daemon=True).start()
        elif not args.no_browser:
            threading.Timer(0.7, lambda: webbrowser.open(url)).start()

        try:
            server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            log("Stopped by user.")
        finally:
            if remote_server is not None:
                remote_server.shutdown()
                remote_server.server_close()
                remote_thread.join()
            watcher.stop()
            automatic_reports.stop()
            media_watcher.stop()
            media_library.stop()
            server.server_close()
            log("Project Atlas Tracker stopped.")
        return 0
    except Exception as exc:
        log(f"ERROR: {type(exc).__name__}: {exc}")
        try:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(traceback.format_exc())
        except OSError:
            pass
        return 1
    finally:
        if snapshot_worker is not None:
            snapshot_worker.stop()
        if report_handler is not None:
            report_logger.removeHandler(report_handler)
            report_handler.close()
            report_logger.setLevel(previous_level)


if __name__ == "__main__":
    raise SystemExit(main())
