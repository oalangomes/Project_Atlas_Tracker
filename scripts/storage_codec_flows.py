"""ARM-01 research: real read flows against temporary TEXT/BLOB sidecars.

No production reader is enabled. The adapted module exists only in worker memory;
the source and attached sidecars are read-only during HTTP requests. Startup,
watchers, UI rendering and generation of pending snapshots are excluded.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.json_storage_codec import MAX_RAW_BYTES, pack_json_text, unpack_json_text
from scripts.storage_codec_prototype import copy_selected, create_variant, verify_lossless


def adapted_source(source: str) -> str:
    """Fail on reader drift rather than silently testing an incomplete adaptation."""
    replacements = (
        ('json.loads(item.pop("stats_json") or "{}")', '_storage_research_json(item.pop("stats_json"))', 1),
        ('json.loads(item.pop("breakdown_json") or "{}")', '_storage_research_json(item.pop("breakdown_json"))', 1),
        ('json.loads(stats_by_id[item["player_ea_id"]] or "{}")', '_storage_research_json(stats_by_id[item["player_ea_id"]])', 1),
        ('json.loads(item["breakdown_json"] or "{}")', '_storage_research_json(item["breakdown_json"])', 1),
        ('json.loads(row["breakdown_json"] or "{}")', '_storage_research_json(row["breakdown_json"])', 1),
        ('parse_raw(row["breakdown_json"])', '_storage_research_json(row["breakdown_json"], tolerant_legacy=True)', 1),
        # ARM-01 has no production TEXT receipt contract. Invalidate metadata
        # before experimental writes; never mint a production receipt for BLOBs.
        ('if targets is None and receipt_storage_available(conn):',
         "if targets is None:\n                invalidate_generation_receipts(conn, dependent_dynamic_cuts(conn, [snapshot_id]), kind='dynamics')\n            if False:  # ARM-01: generation receipts are not part of the codec experiment", 1),
    )
    for old, new, expected in replacements:
        if source.count(old) != expected:
            raise ValueError(f"Reader changed: expected {expected} occurrences of {old}")
        source = source.replace(old, new)
    marker = '\nMODEL_ID = '
    if source.count(marker) != 1:
        raise ValueError("Dynamic module insertion point changed")
    helper = '''
from .json_storage_codec import load_json_payload


def _storage_research_json(value, *, tolerant_legacy=False):
    if tolerant_legacy and not isinstance(value, (bytes, bytearray, memoryview)):
        return parse_raw(value)
    return load_json_payload(value)

'''
    return source.replace(marker, helper + marker)


def load_adapted_module(name: str = "atlas._storage_research_dynamics") -> ModuleType:
    path = ROOT / "atlas/player_dynamics.py"
    module = ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = "atlas"
    exec(compile(adapted_source(path.read_text(encoding="utf-8")), str(path) + "<ARM-01>", "exec"), module.__dict__)
    return module


class ReadOnlyFlowDatabase:
    def __init__(self, source: Path, sidecar: Path):
        self.path, self.sidecar = source.resolve(), sidecar.resolve()

    def connect(self):
        from atlas.db import ClosingConnection
        conn = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, factory=ClosingConnection)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("ATTACH DATABASE ? AS codec_subset", (self.sidecar.as_uri() + "?mode=ro",))
            conn.execute("CREATE TEMP VIEW player_dynamic_states AS SELECT * FROM codec_subset.states")
            conn.execute("PRAGMA query_only=ON")
            return conn
        except BaseException:
            conn.close()
            raise

    def transaction(self):
        raise RuntimeError("Unexpected generation/write in read-only ARM-01 flow")


def run_worker(config: dict) -> dict:
    # These environment paths belong to TemporaryDirectory, never the user's app.
    os.environ["LOCALAPPDATA"] = str(Path(config["scratch"]) / "local")
    os.environ["USERPROFILE"] = str(Path(config["scratch"]) / "profile")
    if config["adapted"]:
        if "atlas.player_dynamics" in sys.modules:
            raise RuntimeError("Adaptation must precede imports of product consumers")
        sys.modules["atlas.player_dynamics"] = load_adapted_module("atlas.player_dynamics")
    from atlas.paths import initialize_workspace_context, global_settings_path
    initialize_workspace_context("main", sync_export_config=False)
    global_settings_path().write_text(json.dumps(config["settings"]), encoding="utf-8")
    from atlas.server_http import ApiHandler, AtlasHttpServer
    from atlas.media_identity import MediaIdentityMixin
    from atlas.player_dynamics import PlayerDynamicsService
    from atlas.player_finance import PlayerFinanceService
    from atlas.financial import FinancialService, PROFILE_FILE
    from atlas.finance_core import FinanceCoreService
    from atlas.settings import SettingsService
    from atlas.manual_data import ManualDataService
    from atlas.club_names import ClubNameService

    db = ReadOnlyFlowDatabase(Path(config["source"]), Path(config["sidecar"]))
    media = MediaIdentityMixin()
    media.database = db
    financial = FinancialService(db, ROOT / "reference/financial" / PROFILE_FILE)
    core, dynamics, settings = FinanceCoreService(db), PlayerDynamicsService(db), SettingsService(db)
    dynamics.world.settings, dynamics.world.media = settings, media
    state = SimpleNamespace(
        database=db, media=media, financial=financial, finance_core=core, player_dynamics=dynamics,
        player_finance=PlayerFinanceService(db, financial, core, dynamics), settings=settings,
        manual=ManualDataService(db), club_names=ClubNameService(db), static_dir=ROOT / "atlas/static",
    )
    snapshot, first, second = config["snapshot"], config["first"], config["second"]
    base = f"/api/snapshots/{snapshot}"

    class ResearchHandler(ApiHandler):
        # Preserve actual HTTP dispatch, presentation and error handling. Only the
        # research-only services below get an extra transport; they are not UI APIs.
        def _api_get(self, path, query):
            if path == "/api/research/storage/analysis":
                self._json(self.state.player_dynamics.analyze_many(snapshot, [first, second]))
            elif path == "/api/research/storage/board":
                self._json(self.state.player_dynamics.scouting_board(
                    snapshot, position=query.get("position", ["all"])[0],
                    query=query.get("q", [""])[0], limit=300))
            elif path == "/api/research/storage/identity":
                with self.state.database.connect() as conn:
                    cut = conn.execute("SELECT * FROM snapshots WHERE id=?", (snapshot,)).fetchone()
                    identities = self.state.player_dynamics._academy_identities(conn, cut)
                    pending = self.state.player_dynamics._pending_identity_estimates(conn, snapshot, identities)
                    self._json({"identities": len(identities), "pending": sorted(pending)})
            else:
                super()._api_get(path, query)

        def _api_post(self, *args):
            raise RuntimeError("Research server is read-only")

        @classmethod
        def _log_slow_request(cls, *args):
            pass  # Exclude operational logging; no watcher/worker is started.

    server = AtlasHttpServer(("127.0.0.1", 0), state)
    server.RequestHandlerClass = ResearchHandler
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    paths = {
        "profile": base + f"/players/{first}",
        "comparison_finance": base + f"/player-comparison?first={first}&second={second}",
        "squad_finance": base + "/squad",
        "analysis_research": "/api/research/storage/analysis",
        "board_research": "/api/research/storage/board",
        "board_filtered_research": "/api/research/storage/board?position=attack&q=Plymouth",
        "identity_research": "/api/research/storage/identity",
    }
    if config.get("corruption"):
        paths = {"profile": paths["profile"]}
    result = {}
    try:
        for name, path in paths.items():
            samples, expected = [], None
            for iteration in range(config["samples"] + 1):
                started = time.perf_counter()
                try:
                    response = urlopen(f"http://127.0.0.1:{server.server_port}{path}", timeout=120)
                except HTTPError as exc:
                    response = exc
                with response:
                    status, payload = response.status, json.load(response)
                elapsed = (time.perf_counter() - started) * 1000
                if config.get("corruption"):
                    if status != 500 or payload.get("type") != "JsonStorageCodecError":
                        raise AssertionError(f"Corruption was not explicit: {status} {payload}")
                elif status != 200:
                    raise AssertionError(f"Flow {name} failed: {status} {payload}")
                canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                if expected is not None and digest != expected:
                    raise AssertionError(f"Unstable full JSON response: {name}")
                expected = digest
                if iteration:
                    samples.append(round(elapsed, 3))
            result[name] = {"path": path, "status": status, "sha256": expected,
                            "json_bytes": len(canonical.encode("utf-8")), "samples_ms": samples,
                            "median_ms": round(statistics.median(samples), 3)}
        return result
    finally:
        server.shutdown()
        thread.join(timeout=6)
        server.server_close()
        if thread.is_alive():
            raise RuntimeError("Research HTTP server did not stop")


def _worker(config: dict, directory: Path) -> dict:
    config_path = directory / "worker-input.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    completed = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", str(config_path)],
                               capture_output=True, text=True, encoding="utf-8", timeout=900)
    if completed.returncode:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def run_flows(source_path: Path, snapshots: tuple[int, ...], first: int, second: int,
              *, samples: int = 3, settings: dict | None = None) -> dict:
    if (not snapshots or any(s <= 0 for s in snapshots) or len(set(snapshots)) != len(snapshots)
            or samples < 1 or first <= 0 or second <= 0 or first == second):
        raise ValueError("Positive unique snapshots, distinct players and positive samples required")
    # Check adaptation before expensive data preparation, even for baseline runs.
    source_code = (ROOT / "atlas/player_dynamics.py").read_text(encoding="utf-8")
    candidate_code = adapted_source(source_code)
    source_path = source_path.resolve()
    before = (source_path.stat().st_size, source_path.stat().st_mtime_ns)
    started = time.perf_counter()
    with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source:
        source.execute("PRAGMA query_only=ON")
        source.execute("BEGIN")
        selected_bytes = 0
        for snapshot in snapshots:
            count = 0
            for row in source.execute("SELECT stats_json,breakdown_json FROM player_dynamic_states WHERE snapshot_id=?", (snapshot,)):
                sizes = [len(unpack_json_text(value).encode("utf-8")) for value in row]
                if max(sizes) > MAX_RAW_BYTES:
                    raise ValueError("Selected JSON exceeds the codec size limit")
                selected_bytes += sum(sizes) + 512
                count += 1
            if not count:
                raise ValueError(f"Snapshot {snapshot} has no dynamic rows")
        required = selected_bytes * 4 + 256 * 1024**2
        free = shutil.disk_usage(tempfile.gettempdir()).free
        if free < required:
            raise ValueError("Insufficient free space for read-flow sidecars")
        with tempfile.TemporaryDirectory(prefix="atlas_codec_flows_") as temporary:
            directory = Path(temporary)
            plain_path, packed_path = directory / "plain.sqlite3", directory / "packed.sqlite3"
            with closing(create_variant(plain_path, False)) as plain, closing(create_variant(packed_path, True)) as packed:
                copy_selected(source, plain, snapshots, None, False)
                copy_selected(source, packed, snapshots, None, True)
                verified = verify_lossless(plain, packed)
                config = {"source": str(source_path), "snapshot": snapshots[-1], "first": first, "second": second,
                          "samples": samples, "scratch": str(directory / "scratch"),
                          "settings": settings or {"language": "pt-BR", "hideWomensFootball": True}}
                variants = {}
                for name, sidecar, adapted in (("legacy", plain_path, False), ("adapted_text", plain_path, True),
                                                ("packed", packed_path, True)):
                    variants[name] = _worker(config | {"sidecar": str(sidecar), "adapted": adapted}, directory)
                # Mixed fields in one row, at every selected cut, not only whole-TEXT rows.
                for snapshot in snapshots:
                    row_id, value = packed.execute(
                        "SELECT id,stats_json FROM states WHERE snapshot_id=? ORDER BY (player_ea_id=?) DESC,id LIMIT 1",
                        (snapshot, first)).fetchone()
                    packed.execute("UPDATE states SET stats_json=? WHERE id=?", (unpack_json_text(value), row_id))
                packed.commit()
                verify_lossless(plain, packed)
                variants["mixed"] = _worker(config | {"sidecar": str(packed_path), "adapted": True}, directory)
                for variant in ("adapted_text", "packed", "mixed"):
                    for case, baseline in variants["legacy"].items():
                        if variants[variant][case]["sha256"] != baseline["sha256"]:
                            raise AssertionError(f"Full response differs: {variant}/{case}")
                corruptions = {}
                for column in ("stats_json", "breakdown_json"):
                    value = packed.execute(f"SELECT {column} FROM states WHERE snapshot_id=? AND player_ea_id=?",
                                           (snapshots[-1], first)).fetchone()[0]
                    packed.execute(f"UPDATE states SET {column}=? WHERE snapshot_id=? AND player_ea_id=?",
                                   (pack_json_text(unpack_json_text(value))[:-1], snapshots[-1], first))
                    packed.commit()
                    corruptions[column] = _worker(config | {"sidecar": str(packed_path), "adapted": True,
                                                            "corruption": True, "samples": 1}, directory)
                    packed.execute(f"UPDATE states SET {column}=? WHERE snapshot_id=? AND player_ea_id=?",
                                   (value, snapshots[-1], first))
                    packed.commit()
                verify_lossless(plain, packed)
                sizes = {"plain": plain_path.stat().st_size, "mixed_packed": packed_path.stat().st_size}
        source.rollback()
    after = (source_path.stat().st_size, source_path.stat().st_mtime_ns)
    if before != after:
        raise AssertionError("Source size or mtime changed")
    return {"production_enabled": False, "source_size_mtime_preserved": True, "rows_verified": verified,
            "snapshots": snapshots, "variants": variants, "corruptions": corruptions,
            "sidecar_bytes": sizes, "temporary_space": {"estimated_bytes": required, "free_bytes_before": free},
            "reader_source_sha256": hashlib.sha256(source_code.encode()).hexdigest(),
            "adapted_source_sha256": hashlib.sha256(candidate_code.encode()).hexdigest(),
            "seconds": round(time.perf_counter() - started, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--snapshots", type=int, nargs="+")
    parser.add_argument("--players", type=int, nargs=2)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--settings", type=Path, help="Optional JSON settings, copied into temporary app data")
    args = parser.parse_args()
    if args.worker:
        result = run_worker(json.loads(args.worker.read_text(encoding="utf-8")))
    else:
        if not args.database or not args.snapshots or not args.players:
            parser.error("--database, --snapshots and --players are required")
        settings = json.loads(args.settings.read_text(encoding="utf-8")) if args.settings else None
        result = run_flows(args.database, tuple(args.snapshots), *args.players, samples=args.samples, settings=settings)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
