from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import socket
from subprocess import Popen, TimeoutExpired
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from atlas.remote_web import RemoteHandler, RemoteWebServer, scope_for_request
from atlas.server import AppState, AtlasHttpServer
from atlas.sports_read_identity import HEADER as SPORTS_READ_HEADER
from scripts.atlas_layout_a_retirement import publish_workspace_h


class RemoteWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        area = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.enterClassContext(patch.dict(os.environ, {"LOCALAPPDATA": area, "APPDATA": area}))
        authority = publish_workspace_h(Path(area), "test-web")
        cls.database = authority.database()
        with cls.database.transaction() as conn:
            for number in (1, 2):
                conn.execute("INSERT INTO careers VALUES(?,?,?,?,'manager',1,'club','now','now')",
                             (number, f"public{number}", f"fingerprint{number}", f"Career {number}"))
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                    season_index,career_date,career_date_sort,exported_at_utc,content_hash,import_status,
                    source_path,imported_at,managed_team_ea_id,managed_team_name)
                    VALUES(?,?,?,'1',0,'2026-01-01',20260101,'now',?,'imported',?,'now',1,'Club')""",
                    (number, number, f"cut{number}", f"hash{number}", "C:/private/snapshot"))
                conn.execute("INSERT INTO entities VALUES(?,?,'club','1',?,?)", (number, number, number, number))
                conn.execute("""INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,raw_json)
                    VALUES(?,?,1,'Club','{}')""", (number, number))
        cls.static = Path(__file__).resolve().parents[1] / "atlas/static"
        state = AppState(cls.database, SimpleNamespace(thread_running=True), cls.static, threading.Event(),
                         reference=SimpleNamespace())
        cls.enterClassContext(patch("atlas.remote_web.workspace_record", return_value={"name": "Test H", "path": "C:/secret"}))
        cls.enterClassContext(patch("atlas.remote_web.current_workspace_id", return_value="test-web"))
        cls.desktop = AtlasHttpServer(("127.0.0.1", 0), state)
        cls.addClassCleanup(cls.desktop.server_close)
        cls.token = secrets.token_urlsafe(32)
        cls.origin = "http://127.0.0.1:8877"
        cls.remote = RemoteWebServer(0, cls.desktop, cls.token, {cls.origin})
        thread = threading.Thread(target=cls.remote.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.remote.server_close)
        cls.addClassCleanup(cls.remote.shutdown)

    def call(self, path, *, method="GET", payload=None, token=True, origin=None, key=None):
        headers = {"Authorization": f"Bearer {self.token if token is True else token}"} if token else {}
        if method == "POST":
            headers |= {"Origin": origin or self.origin, "Content-Type": "application/json", "X-Atlas-Intent": "write",
                        "Idempotency-Key": key or str(uuid.uuid4())}
        with closing(HTTPConnection("127.0.0.1", self.remote.server_port, timeout=5)) as client:
            client.request(method, path, body=json.dumps(payload) if payload is not None else None, headers=headers)
            response = client.getresponse()
            raw = response.read()
            payload = raw if response.headers["Content-Type"].startswith("image/") else json.loads(raw)
            return response.status, dict(response.getheaders()), payload

    def test_read_scope_and_private_response(self):
        self.assertEqual(self.call("/api/status", token=False)[0], 401)
        self.assertEqual(self.call("/api/status", token="bad")[0], 401)
        status, headers, payload = self.call("/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        self.assertEqual(payload["snapshotCount"], 2)
        self.assertNotIn("path", json.dumps(payload).lower())
        status, _, payload = self.call("/api/careers/1/snapshots")
        self.assertEqual(status, 200)
        self.assertEqual(payload[0]["id"], 1)
        self.assertNotIn("C:/private", json.dumps(payload))
        self.assertEqual(self.call("/api/careers/1/chronology?snapshot_id=2")[0], 400)
        self.assertEqual(self.call("/api/careers/1/clock?snapshot_id=1&snapshot_id=2")[0], 400)
        self.assertEqual(self.call("/api/careers/1/compare?from=1&to=2")[0], 400)
        self.assertEqual(self.call("/api/snapshots/1/matches/99")[0], 400)
        finance_status, _, finance = self.call("/api/careers/1/finance")
        self.assertEqual(finance_status, 200, finance)
        self.assertFalse(finance["configured"])
        self.assertEqual(self.call("/api/llm/config")[0], 404)
        self.assertEqual(self.call("/api/backups")[0], 404)

    def test_sports_identity_header_follows_authorized_response(self):
        route = "/api/careers/1/sporting-reports?season_index=0&snapshot_id=1"
        with patch("atlas.server_http.runtime_build", return_value="a" * 64):
            status, headers, payload = self.call(route)
        self.assertEqual(status, 200, payload)
        identity = json.loads(headers[SPORTS_READ_HEADER])
        self.assertEqual(identity["build"], "a" * 64)
        self.assertIsNotNone(identity["scope"])
        self.assertRegex(identity["data"], r"^[0-9a-f]{64}$")
        self.assertIsNone(identity["policy"])
        self.assertNotIn("read_identity", payload)
        for path, token in ((route, False), (route.replace("snapshot_id=1", "snapshot_id=2"), True)):
            status, headers, _ = self.call(path, token=token)
            self.assertGreaterEqual(status, 400)
            self.assertNotIn(SPORTS_READ_HEADER, headers)

    def test_report_get_scope_check_is_read_only(self):
        route = "/api/careers/1/sporting-reports{}?view=snapshot&season_index=0&snapshot_id="
        observed = []

        def checked_scope(conn, path, query, payload):
            observed.append(conn.execute("PRAGMA query_only").fetchone()[0])
            return scope_for_request(conn, path, query, payload)

        def admitted(handler, _path, _query):
            return handler._json({"admitted": True}, apply_presentation=False)

        with (patch("atlas.remote_web.scope_for_request", side_effect=checked_scope),
              patch.object(RemoteHandler, "_api_get", admitted)):
            for suffix in ("", "/attributes"):
                self.assertEqual(self.call(route.format(suffix) + "1")[0], 200)
                self.assertEqual(self.call(route.format(suffix) + "2")[0], 400)
        self.assertEqual(observed, [1, 1, 1, 1])

    def test_writes_require_origin_scope_and_are_idempotent(self):
        path = "/api/careers/1/manual-data/seasons/save"
        payload = {"seasonIndex": 0, "startYear": 2026, "endYear": 2027}
        key = str(uuid.uuid4())
        self.assertEqual(self.call(path, method="POST", payload=payload, origin="https://other.example")[0], 403)
        self.assertEqual(self.call(path, method="POST", payload={**payload, "careerId": 2})[0], 400)
        self.assertEqual(self.call("/api/shutdown", method="POST", payload={})[0], 404)
        original = self.call(path, method="POST", payload=payload, key=key)
        repeated = self.call(path, method="POST", payload=payload, key=key)
        self.assertEqual(original[0], 200, original)
        self.assertEqual(original[2], repeated[2])
        self.assertEqual(self.call(path, method="POST", payload={**payload, "seasonIndex": 1}, key=key)[0], 409)
        with closing(self.database.connect()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM manual_seasons WHERE career_id=1").fetchone()[0], 1)

    def test_media_stays_private_and_active_document_types_are_rejected(self):
        with tempfile.TemporaryDirectory() as area:
            file = Path(area) / "small.png"
            file.write_bytes(bytes.fromhex("89504e470d0a1a0a"))
            with patch.object(self.desktop.state.media, "file_path", return_value=(file, "image/png")):
                self.assertEqual(self.call("/api/media/files/1/thumb", token=False)[0], 401)
                code, headers, payload = self.call("/api/media/files/1/thumb")
                self.assertEqual(code, 200)
                self.assertEqual(headers["Cache-Control"], "private, no-store")
                self.assertEqual(payload, file.read_bytes())
            with patch.object(self.desktop.state.media, "file_path", return_value=(file, "image/svg+xml")):
                self.assertEqual(self.call("/api/media/files/1/thumb")[0], 415)

    def test_finance_and_commercial_can_materialize_on_a_writable_h(self):
        code, _, setup = self.call("/api/careers/2/finance/setup", method="POST", payload={"openingBalance": 1000})
        self.assertEqual(code, 200, setup)
        code, _, finance = self.call("/api/careers/2/finance")
        self.assertEqual(code, 200, finance)
        self.assertTrue(finance["configured"])
        self.assertEqual(finance["cashMinor"], 100000)
        code, _, commercial = self.call("/api/careers/2/commercial?snapshotId=2")
        self.assertEqual(code, 200, commercial)
        self.assertEqual(commercial["context"]["snapshotId"], 2)

    def test_remote_job_reuses_request_and_returns_result(self):
        submitted = threading.Event()
        release = threading.Event()

        def complete(handler, path, payload):
            submitted.set()
            self.assertTrue(release.wait(5))
            handler._json({"fixture": "result"}, apply_presentation=False)

        path, key = "/api/careers/1/commission/ollama", str(uuid.uuid4())
        with patch.object(RemoteHandler, "_api_post", autospec=True, side_effect=complete) as worker:
            try:
                reply = self.call(path, method="POST", payload={"snapshot_id": 1}, key=key)
                self.assertEqual(reply[0], 202, reply)
                self.assertTrue(submitted.wait(5))
                job = "/api/web/jobs/" + reply[2]["remoteJobId"]
                self.assertEqual(self.call(job)[0], 202)
                self.assertEqual(self.call(path, method="POST", payload={"snapshot_id": 1}, key=key)[2], reply[2])
            finally:
                release.set()
            deadline = time.monotonic() + 5
            while (result := self.call(job))[0] == 202 and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertEqual(result[2], {"fixture": "result"})
            self.assertEqual(worker.call_count, 1)


class RemoteWebLauncherTests(unittest.TestCase):
    def test_launcher_serves_h_on_two_ports_and_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as area:
            with socket.socket() as first, socket.socket() as second:
                first.bind(("127.0.0.1", 0))
                second.bind(("127.0.0.1", 0))
                desktop, remote = first.getsockname()[1], second.getsockname()[1]
            token = secrets.token_urlsafe(32)
            root = Path(__file__).resolve().parents[1]
            env = dict(os.environ, LOCALAPPDATA=area, APPDATA=area, USERPROFILE=area,
                       ATLAS_WEB_TOKEN=token, ATLAS_WEB_ORIGINS="http://127.0.0.1:8877",
                       ATLAS_AUTO_MATCH_ANALYSIS="0")
            log_path = Path(area) / "runtime.log"
            with log_path.open("wb") as log, Popen(
                [sys.executable, "-B", "run.py", "--port", str(desktop), "--private-web-port", str(remote), "--no-browser"],
                cwd=root, env=env, stdout=log, stderr=log,
            ) as process:
                def call(port, method, path, headers=None):
                    with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as conn:
                        conn.request(method, path, headers=headers or {})
                        response = conn.getresponse()
                        return response.status, json.loads(response.read())

                try:
                    deadline = time.monotonic() + 30
                    while True:
                        try:
                            code, status = call(remote, "GET", "/api/status", {"Authorization": f"Bearer {token}"})
                            break
                        except OSError:
                            if process.poll() is not None or time.monotonic() > deadline:
                                self.fail(log_path.read_text(encoding="utf-8", errors="replace"))
                            time.sleep(.15)
                    self.assertEqual(code, 200, status)
                    self.assertTrue(status["remote"])
                    desktop_status = call(desktop, "GET", "/api/status")[1]
                    self.assertEqual(desktop_status["storageAuthority"]["format"], "H")
                    self.assertRegex(desktop_status["sportsReadIdentity"]["build"], r"^[0-9a-f]{64}$")
                    self.assertEqual(call(remote, "GET", "/api/status")[0], 401)
                    self.assertEqual(call(desktop, "POST", "/api/shutdown")[0], 200)
                    self.assertEqual(process.wait(timeout=15), 0)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
