"""Serve read journeys of the indexed installation on a private loopback port."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.db import ClosingConnection
from scripts.storage_player_state_flows import worker


class IndexedReader:
    def __init__(self, path):
        self.path = path.resolve(strict=True)

    def connect(self):
        conn = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, factory=ClosingConnection)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        return conn


def serve(args):
    db = IndexedReader(args.source)
    with db.connect() as conn:
        if not conn.execute("PRAGMA index_info(idx_player_states_assignment)").fetchall():
            raise ValueError("This database does not contain the installed assignment index")
        snapshot = conn.execute("SELECT id FROM snapshots ORDER BY import_sequence DESC LIMIT 1").fetchone()[0]
        players = conn.execute("""SELECT p.ea_player_id FROM player_states p JOIN snapshots s ON s.id=p.snapshot_id
            WHERE p.snapshot_id=? AND p.team_ea_id=s.managed_team_ea_id ORDER BY p.overall DESC,p.ea_player_id LIMIT 2""",
                               (snapshot,)).fetchall()
    handler, server_class, state, routes = worker(db, snapshot, players[0][0], players[1][0])
    state.status = lambda: {"version": "1.2.7", "settings": state.settings.get(), "readyCount": 0,
                            "watcherActive": False, "workspace": {"currentWorkspaceId": "perf03", "displayName": "PERF-03"}}

    class TimedReads(handler):
        def _api_get(self, path, query):
            self.started = time.perf_counter()
            self.backend_ms = None
            super()._api_get(path, query)

        def _json(self, *args, **kwargs):
            self.backend_ms = (time.perf_counter() - self.started) * 1000
            super()._json(*args, **kwargs)

        def end_headers(self):
            if getattr(self, "backend_ms", None) is not None:
                self.send_header("Server-Timing", f"atlas;dur={self.backend_ms:.3f}")
            super().end_headers()

        def do_POST(self):
            self.send_error(403)

    with server_class(("127.0.0.1", 0), state) as server:
        server.RequestHandlerClass = TimedReads
        port = server.server_address[1]
        args.address.write_text(json.dumps({"host": f"http://127.0.0.1:{port}", "snapshot": snapshot, "routes": routes,
                                           "pid": os.getpid()}), encoding="utf-8")
        server.serve_forever(poll_interval=0.15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--address", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="atlas-perf03-") as scratch:
        os.environ["USERPROFILE"] = scratch
        os.environ["LOCALAPPDATA"] = scratch
        serve(args)
