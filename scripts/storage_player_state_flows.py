"""Repeat real Atlas read journeys against the A/B/D research sidecars."""
from __future__ import annotations

import argparse
from contextlib import closing, nullcontext
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.db import ClosingConnection, SCHEMA_SQL
from scripts.storage_player_states_prototype import FIELDS, _peak_rss_bytes
from atlas.json_storage_codec import unpack_json_text


class ReadSidecar:
    connection_factory = ClosingConnection
    read_only = staticmethod(nullcontext)  # Connections already enforce query_only.

    def __init__(self, source, sidecar, variant, joined=False, dynamic_sidecar=None, roster_sidecar=None,
                 *, decode_dynamic=False):
        self.path, self.sidecar, self.variant = source, sidecar, variant
        self.joined = joined
        self.dynamic_sidecar = dynamic_sidecar
        self.roster_sidecar = roster_sidecar
        self.decode_dynamic = decode_dynamic

    def connect(self):
        conn = sqlite3.connect(self.path.as_uri() + "?mode=ro&immutable=1", uri=True, factory=self.connection_factory)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("ATTACH DATABASE ? AS experiment", (self.sidecar.as_uri() + "?mode=ro&immutable=1",))
            conn.create_function("bench_unpack", 1, unpack_json_text, deterministic=True)
            if self.dynamic_sidecar:
                conn.execute("ATTACH DATABASE ? AS dynamic_experiment",
                             (self.dynamic_sidecar.as_uri() + "?mode=ro&immutable=1",))
                columns = "*"
                if self.decode_dynamic:
                    from scripts.storage_codec_prototype import COLUMNS
                    columns = ",".join(f"bench_unpack({key}) AS {key}" if key in ("stats_json", "breakdown_json")
                                       else key for key in COLUMNS)
                conn.execute(f"CREATE TEMP VIEW player_dynamic_states AS SELECT {columns} FROM dynamic_experiment.states")
            if self.roster_sidecar:
                conn.execute("ATTACH DATABASE ? AS roster_experiment",
                             (self.roster_sidecar.as_uri() + "?mode=ro&immutable=1",))
                conn.execute("CREATE TEMP VIEW roster_states AS SELECT * FROM roster_experiment.roster_states")
            if self.variant == "A" or self.joined:
                payload = "bench_unpack(raw_json) AS raw_json" if self.variant == "D" else "raw_json"
                conn.execute(f"CREATE TEMP VIEW player_states AS SELECT snapshot_id,{','.join(FIELDS[:-1])},{payload} FROM experiment.player_states")
            else:
                # A joined view on the nullable side of a LEFT JOIN can force
                # SQLite to materialize all historical rows before applying keys.
                # Probe the version by primary key only after selecting observations.
                direct = {"ea_player_id", "display_name", "team_ea_id"}
                fields = []
                for field in FIELDS:
                    value = f"o.{field}" if field in direct else f"(SELECT v.{field} FROM experiment.versions v WHERE v.id=o.version_id)"
                    if field == "raw_json" and self.variant == "D":
                        value = f"bench_unpack({value})"
                    fields.append(f"{value} AS {field}")
                conn.execute(f"CREATE TEMP VIEW player_states AS SELECT o.snapshot_id,{','.join(fields)} FROM experiment.observations o")
            # The PERF-01 copy predates these views. Use the current read contract
            # with the empty Hub totals table the additive schema would create.
            if not conn.execute("SELECT 1 FROM main.sqlite_schema WHERE name='current_season_stat_states'").fetchone():
                start = SCHEMA_SQL.index("CREATE TABLE IF NOT EXISTS hub_season_stat_batches")
                end = SCHEMA_SQL.index("CREATE TABLE IF NOT EXISTS fc26_save_possession", start)
                conn.executescript(SCHEMA_SQL[start:end].replace("CREATE TABLE", "CREATE TEMP TABLE").replace("CREATE VIEW", "CREATE TEMP VIEW"))
            conn.execute("PRAGMA query_only=ON")
            return conn
        except BaseException:
            conn.close()
            raise


def worker(db, snapshot, first, second, *, stored_profile=False, competitions=False):
    from atlas.club_names import ClubNameService
    from atlas.commission import _briefing_facts
    from atlas.finance_core import FinanceCoreService
    from atlas.financial import FinancialService, PROFILE_FILE
    from atlas.manual_data import ManualDataService
    from atlas.media_identity import MediaIdentityMixin
    from atlas.player_dynamics import PlayerDynamicsService
    from atlas.player_finance import PlayerFinanceService
    from atlas.server_http import ApiHandler, AtlasHttpServer
    from atlas.settings import SettingsService
    from scripts import atlas_sports_mcp as mcp

    media = MediaIdentityMixin()
    media.database = db
    financial = FinancialService(db, ROOT / "reference/financial" / PROFILE_FILE)
    core, dynamics, settings = FinanceCoreService(db), PlayerDynamicsService(db), SettingsService(db)
    if (sealed_settings := getattr(db, "settings_payload", None)) is not None:
        settings._read_global_payload = lambda **_options: sealed_settings.copy()
    dynamics.world.settings, dynamics.world.media = settings, media

    def require_persisted(table, selected):
        with db.connect() as conn:
            if not conn.execute(f"SELECT 1 FROM {table} WHERE snapshot_id=? LIMIT 1", (selected,)).fetchone():
                raise ValueError(f"No precomputed state for {table} at snapshot {selected}")

    dynamics.ensure_snapshot = lambda selected: require_persisted("player_dynamic_states", selected)
    dynamics.world.ensure_snapshot = lambda selected: require_persisted("atlas_simulated_player_stats", selected)
    state = SimpleNamespace(database=db, media=media, financial=financial, finance_core=core,
                            player_dynamics=dynamics, player_finance=PlayerFinanceService(db, financial, core, dynamics),
                            settings=settings, manual=ManualDataService(db), club_names=ClubNameService(db),
                            static_dir=ROOT / "atlas/static")
    with db.connect() as conn:
        cut = conn.execute("SELECT career_id, season_index FROM snapshots WHERE id=?", (snapshot,)).fetchone()
    career, season = cut
    scope = {"workspace": "arm02", "career_id": career, "season_index": season, "snapshot_id": snapshot}
    tools = mcp.SportsTools(db.path, "arm02", career, snapshot, immutable=True)

    def open_sports(_database, cancelled, *, immutable):
        conn = db.connect()
        conn.set_authorizer(mcp._read_authorizer)
        conn.set_progress_handler(cancelled.is_set, 2000)
        conn.execute("BEGIN")
        return conn

    class Handler(ApiHandler):
        def _api_get(self, path, query):
            if path == "/api/bench/scouting":
                self._json(dynamics.scouting_board(snapshot, limit=300))
            elif path == "/api/bench/commission":
                with db.connect() as conn:
                    context, _ids, _scope = _briefing_facts(conn, career, snapshot, "player_form", None, first, "pt-BR", None)
                self._json(context)
            elif path == "/api/bench/sports":
                with patch.object(mcp, "open_read", open_sports):
                    self._json(tools.call("player_progress", {**scope, "player_id": first, "limit": 20}, threading.Event()))
            else:
                super()._api_get(path, query)

        @classmethod
        def _log_slow_request(cls, *args):
            pass

    base = f"/api/snapshots/{snapshot}"
    analysis = f"/api/careers/{career}/analysis?snapshot_id={snapshot}"
    routes = {
        "profile_with_attribute_history": f"{base}/players/{first}" + ("?derived=stored" if stored_profile else ""),
        "full_squad": f"{base}/squad?view=full",
        "comparison": f"{base}/player-comparison?first={first}&second={second}",
        "aggregate": f"{analysis}&view=overview",
        "all_seasons": f"{analysis}&view=seasons&season_index=-1",
        "scouting": "/api/bench/scouting",
        "commission_fact_preparation": "/api/bench/commission",
        "sports_mcp_player_progress": "/api/bench/sports",
    }
    if competitions:
        routes["competitions"] = f"{base}/competitions"
    return Handler, AtlasHttpServer, state, routes


def transfers():
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        counters = (ctypes.c_uint64 * 6)()
        kernel.GetProcessIoCounters.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        if kernel.GetProcessIoCounters(kernel.GetCurrentProcess(), ctypes.byref(counters)):
            return counters[3], counters[4]
    elif Path("/proc/self/io").exists():
        counters = dict(line.split(": ") for line in Path("/proc/self/io").read_text().splitlines())
        return int(counters["rchar"]), int(counters["wchar"])
    return None


def run_trial(db, snapshot, first, second, samples, timeout, excluded, *, only=None, **options):
    handler, server_class, state, routes = worker(db, snapshot, first, second, **options)
    http = server_class(("127.0.0.1", 0), state)
    http.RequestHandlerClass = handler
    thread = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    results = {}
    try:
        for name, path in routes.items():
            if name in excluded or (only is not None and name not in only):
                continue
            duration, cpu, io = [], [], []
            checksum = None
            for _ in range(samples + 1):
                started, cpu_started = time.monotonic(), time.process_time()
                io_started = transfers()
                try:
                    with urlopen(f"http://127.0.0.1:{http.server_port}{path}", timeout=timeout) as response:
                        status = response.status
                        payload = json.load(response)
                except HTTPError as exc:
                    with exc:
                        error = json.load(exc)
                    results[name] = {"error_status": exc.code, "error": error}
                    print(f"{name}: {exc.code} {error}", flush=True)
                    break
                except TimeoutError:
                    results[name] = {"error": "request_deadline_exceeded", "deadline_s": timeout}
                    print(f"{name}: deadline exceeded", flush=True)
                    break
                duration.append((time.monotonic() - started) * 1000)
                cpu.append((time.process_time() - cpu_started) * 1000)
                after = transfers()
                if io_started is not None and after is not None:
                    io.append([last - initial for initial, last in zip(io_started, after)])
                # Cursor signatures are process-local. Proofs and page contents remain compared.
                if name == "sports_mcp_player_progress":
                    payload["next_cursor"] = bool(payload["next_cursor"])
                content = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
                observed = hashlib.sha256(content).hexdigest()
                if checksum is not None and observed != checksum:
                    raise ValueError(f"Nondeterministic response for {name}")
                checksum = observed
            else:
                results[name] = {"status": status, "first_ms": duration[0], "warm_ms": duration[1:], "cpu_ms": cpu, "io_transfer_bytes": io,
                                 "sha256": checksum, "response_bytes": len(content)}
                if samples:
                    print(f"{name}: {statistics.median(duration[1:]):.0f} ms median", flush=True)
                else:
                    print(f"{name}: {duration[0]:.0f} ms first request", flush=True)
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
    return {"routes": results, "peak_process_rss_bytes": _peak_rss_bytes()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--sidecars", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshot", type=int, default=126)
    parser.add_argument("--first", type=int, default=266886)
    parser.add_argument("--second", type=int, default=70419)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--joined-view", action="store_true")
    args = parser.parse_args()
    if args.samples < 2:
        parser.error("at least two warm samples required")
    trials = []
    order = "ABDDAB"
    with tempfile.TemporaryDirectory(prefix="atlas-arm02-") as scratch:
        os.environ["LOCALAPPDATA"] = scratch
        os.environ["USERPROFILE"] = scratch
        for variant in order:
            sidecar = args.sidecars.resolve() / f"full-4KiB-{variant}" / "players.sqlite3"
            db = ReadSidecar(args.source.resolve(), sidecar, variant, joined=args.joined_view)
            print(f"Running {variant}", flush=True)
            trials.append({"variant": variant, "trial": run_trial(db, args.snapshot, args.first, args.second,
                                                                  args.samples, args.timeout, args.exclude)})
            args.output.write_text(json.dumps({"order": order, "trials": trials}, indent=2), encoding="utf-8")
    summary = {}
    for name in trials[0]["trial"]["routes"]:
        route_trials = [entry["trial"]["routes"][name] for entry in trials]
        if any("error" in result for result in route_trials):
            summary[name] = {"errors": sum("error" in result for result in route_trials)}
            continue
        values = {}
        for variant in "ABD":
            pair = [entry["trial"]["routes"][name] for entry in trials if entry["variant"] == variant]
            warm = [ms for trial in pair for ms in trial["warm_ms"]]
            values[variant] = {"p50_ms": statistics.median(warm), "p95_ms": statistics.quantiles(warm, n=100, method="inclusive")[94],
                               "parity": len({entry["trial"]["routes"][name]["sha256"] for entry in trials}) == 1}
        summary[name] = values
    args.output.write_text(json.dumps({"order": order, "trials": trials, "summary": summary}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
