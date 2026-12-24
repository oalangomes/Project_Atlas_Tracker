"""Opt-in HTTP boundary for the owner of one running H workspace."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .db import StaleGeneration
from .derived_receipts import HistoricalRecoveryPending
from .paths import current_workspace_id, workspace_record
from .server_http import ApiHandler

LOG = logging.getLogger(__name__)
MAX_BODY = 1024 * 1024
MAX_INT = 2**63 - 1
CAREER = r"/api/careers/[0-9]+"
SNAPSHOT = r"/api/snapshots/[0-9]+"
INTELLIGENCE = r"/api/intelligence"
MEDIA = re.compile(r"/api/media/files/([0-9]+)/(cache|thumb|original)")
JOB = re.compile(r"/api/web/jobs/([a-f0-9-]{36})")
SLOW_WRITES = re.compile(CAREER + r"/commission/(?:ollama|player-analyst|report)")
READ = re.compile("|".join((
    r"/api/(?:status|careers|settings|search|imports|indicators/catalog|ollama/models)",
    r"/api/media/(?:status|progress|assets|competition-mappings)", MEDIA.pattern, JOB.pattern,
    CAREER + r"(?:/(?:clock|snapshots|finance|commercial|manual-data|club-names|players/search|compare|chronology|capture-diagnostics|coverage-audit|analysis(?:/rotation)?|sporting-reports(?:/semester|/attributes)?|matches/[0-9]+/diary|commission(?:/report-cache|/automatic-matches/[0-9]+|/(?:report-jobs|retroactive-report-jobs)/[a-f0-9]{32})?))?",
    SNAPSHOT + r"/(?:dashboard|coverage|squad|matches(?:/[0-9]+)?|player-comparison|players/[0-9]+|clubs/[0-9]+(?:/squad)?|competitions(?:/[0-9]+)?|world-leagues/[0-9]+|contracts|loans|transfers|youth)",
    INTELLIGENCE + r"(?:/[a-f0-9]{32})?",
)))
WRITE = re.compile("|".join((
    CAREER + r"/matches/[0-9]+/diary/(?:save|invalidate)",
    CAREER + r"/club-names/(?:save|delete)",
    CAREER + r"/manual-data/(?:(?:seasons|competitions|stats|transactions|league-finishes|development|youth-plans|awards)/(?:save|delete)|season-report/save)",
    CAREER + r"/finance/(?:setup|journal/(?:post|reverse)|commitments/(?:save|settle)|recurring/(?:save|run)|budgets/adjust|forecasts/save|unresolved/resolve|periods/close|revenue/(?:config|post|post-due|ignore|override))",
    CAREER + r"/commercial/(?:contracts/(?:existing|cancel)|offers/(?:generate|accept|decline))",
    CAREER + r"/commission/(?:ollama|player-analyst|report|report-jobs|match-analysis-jobs|retroactive-report-jobs)",
    INTELLIGENCE + r"(?:/[a-f0-9]{32}/(?:cancel|review))?",
    r"/api/media/(?:assign|competition-mappings(?:/rebuild)?)",
)))
PRIVATE_KEY = re.compile(r"(?:path|directory|root|folder|token|secret|apikey|credential)$", re.I)
ABSOLUTE_PATH = re.compile(r"(?:[a-zA-Z]:[\\/]|\\\\|file://|/(?:home|Users|tmp|mnt|var)/)")
MEDIA_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/avif", "image/bmp", "image/x-icon", "image/vnd.microsoft.icon"}


def public_value(value):
    if isinstance(value, dict):
        return {key: public_value(item) for key, item in value.items() if not PRIVATE_KEY.search(str(key).replace("_", ""))}
    if isinstance(value, (list, tuple)):
        return [public_value(item) for item in value]
    if isinstance(value, str) and ABSOLUTE_PATH.search(value):
        return None
    return value


def positive_id(value):
    if (type(value) is not int and (not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,19}", value))) \
            or not 0 < int(value) <= MAX_INT:
        raise ValueError("invalid_id")
    return int(value)


def scope_for_request(conn, path, query, payload):
    target = re.match(r"/api/(careers|snapshots)/([0-9]+)(?:/|$)", path)
    scopes = [query, payload, payload.get("context", {})]
    careers, snapshots = set(), set()
    if target:
        (careers if target[1] == "careers" else snapshots).add(positive_id(target[2]))
    for scope in scopes:
        if not isinstance(scope, dict):
            raise ValueError("invalid_context")
        for key, value in scope.items():
            if value is None or value == "":
                continue
            if key in ("career_id", "careerId"):
                careers.add(positive_id(value))
            if key in ("snapshot_id", "snapshotId") or (path.endswith("/compare") and key in ("from", "to")):
                snapshots.add(positive_id(value))
    for snapshot in snapshots:
        row = conn.execute("SELECT career_id FROM snapshots WHERE id=?", (snapshot,)).fetchone()
        if not row:
            raise ValueError("snapshot_scope")
        careers.add(int(row[0]))
    if len(careers) > 1 or any(not conn.execute("SELECT 1 FROM careers WHERE id=?", (career,)).fetchone()
                              for career in careers):
        raise ValueError("career_scope")
    fixture = re.search(r"/(?:matches|automatic-matches)/([0-9]+)(?:/|$)", path)
    if fixture and careers:
        fixture_id = positive_id(fixture[1])
        if target and target[1] == "snapshots":
            found = conn.execute("SELECT 1 FROM fixture_observations WHERE snapshot_id=? AND fixture_id=?",
                                 (positive_id(target[2]), fixture_id)).fetchone()
        else:
            found = conn.execute("""SELECT 1 FROM fixture_observations fo JOIN snapshots s
                ON s.id=fo.snapshot_id WHERE fo.fixture_id=? AND s.career_id=? LIMIT 1""",
                (fixture_id, next(iter(careers)))).fetchone()
        if not found:
            raise ValueError("fixture_scope")


class RemoteHandler(ApiHandler):
    remote_request = True
    server_version = "Atlas"
    sys_version = ""
    timeout = 8

    def do_GET(self):
        self._remote_request(write=False)

    def do_POST(self):
        self._remote_request(write=True)

    def send_error(self, code, message=None, explain=None):
        self._json({"error": "request_rejected"}, code, apply_presentation=False)

    def _reject(self, status, code):
        self._json({"error": code}, status, apply_presentation=False)

    def _remote_request(self, *, write):
        expected = self.server.authorization
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        if self.client_address[0] != "127.0.0.1" or not secrets.compare_digest(supplied, expected):
            return self._reject(401, "authentication_required")
        if not self.server.slots.acquire(blocking=False):
            return self._reject(429, "origin_busy")
        self.request_id = secrets.token_hex(12)
        try:
            self._dispatch_remote(write)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except (HistoricalRecoveryPending, StaleGeneration) as exc:
            self._reject(409, "recovery_pending" if isinstance(exc, HistoricalRecoveryPending) else "stale_generation")
        except (ValueError, sqlite3.IntegrityError, UnicodeError, TimeoutError):
            self._reject(400, "invalid_request")
        except Exception:
            LOG.exception("Remote Atlas request %s failed", self.request_id)
            self._reject(500, "atlas_error")
        finally:
            self.server.slots.release()

    def _dispatch_remote(self, write):
        url = urlsplit(self.path)
        if (url.scheme or url.netloc or url.fragment or len(self.path) > 8192
                or not (WRITE if write else READ).fullmatch(url.path)):
            return self._reject(404, "remote_route_unavailable")
        generation = self.state.database.generation
        if self.state.database.registry.current() != generation:
            return self._reject(503, "storage_restart_required")
        query = parse_qs(url.query, max_num_fields=64, keep_blank_values=True)
        if any(len(values) != 1 for values in query.values()):
            return self._reject(400, "duplicate_parameter")
        payload = {}
        if write:
            if (self.headers.get("X-Atlas-Intent") != "write" or self.headers.get_content_type() != "application/json"
                    or not self.headers.get("Origin") in self.server.origins or self.headers.get("Transfer-Encoding")):
                return self._reject(403, "write_origin_rejected")
            length = int(self.headers.get("Content-Length", "0"))
            limit = 8192 if url.path.startswith(INTELLIGENCE) or url.path.endswith("/player-analyst") else MAX_BODY
            if not 0 < length <= limit:
                return self._reject(413, "request_size")
            body = self.rfile.read(length)
            payload = json.loads(body)
            if not isinstance(payload, dict):
                return self._reject(400, "expected_json_object")
        job = JOB.fullmatch(url.path)
        if job:
            return self._job_status(job[1])
        if write:
            with closing(self.state.database.connect()) as conn:
                scope_for_request(conn, url.path, {}, payload)
            if query:
                return self._reject(400, "unexpected_query")
            return self._write_once(url.path, payload, body)
        if url.path == "/api/status":
            return self._json(self._remote_status(), apply_presentation=False)
        database = self.state.database
        report_scope = url.path.endswith(("/sporting-reports", "/sporting-reports/attributes"))
        read_guard = database.read_only() if report_scope else nullcontext()
        with read_guard, closing(database.connect()) as conn:
            scope_for_request(conn, url.path, {key: values[0] for key, values in query.items()}, payload)
        media = MEDIA.fullmatch(url.path)
        if media:
            return self._remote_media(positive_id(media[1]), media[2])
        self._api_get(url.path, query)

    def _remote_status(self):
        with closing(self.state.database.connect()) as conn:
            careers = conn.execute("SELECT COUNT(*) FROM careers").fetchone()[0]
            snapshots, latest = conn.execute("SELECT COUNT(*),MAX(imported_at) FROM snapshots").fetchone()
        workspace = workspace_record()
        match_stats = self.state.match_stats.status()
        return {
            "version": __version__, "remote": True, "watcherActive": self.state.watcher.thread_running,
            "careerCount": careers, "snapshotCount": snapshots, "lastImportAt": latest, "readyCount": 0,
            "workspace": {"name": workspace.get("name"), "kind": workspace.get("kind"),
                          "currentWorkspaceId": current_workspace_id()},
            "matchStats": {key: match_stats.get(key) for key in ("revision", "exports", "linked", "pending", "lastImportAt")},
            "settings": self.state.settings.get(),
        }

    def _remote_media(self, asset_id, kind):
        file, content_type = self.state.media.file_path(asset_id, kind)
        if content_type not in MEDIA_TYPES:
            return self._reject(415, "unsupported_media")
        with file.open("rb") as source:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(os.fstat(source.fileno()).st_size))
            self._private_headers()
            self.end_headers()
            shutil.copyfileobj(source, self.wfile)

    def _write_once(self, path, payload, body):
        key = self.headers.get("Idempotency-Key", "")
        if not re.fullmatch(r"[a-f0-9-]{36}", key):
            return self._reject(400, "idempotency_key_required")
        digest = hashlib.sha256(path.encode() + b"\0" + body).digest()
        background = bool(SLOW_WRITES.fullmatch(path))
        with self.server.writes_lock:
            now = time.monotonic()
            writes = self.server.writes
            for old_key, (_, deadline, _) in list(writes.items()):
                if deadline < now:
                    del writes[old_key]
            previous = writes.get(key)
            if previous:
                if previous[0] != digest or (previous[2] is None and not background):
                    return self._reject(409, "write_conflict")
                if background:
                    return self._accepted_job(key)
                return self._send_json(*previous[2])
            if len(writes) >= 512 or (background and not self.server.job_slots.acquire(blocking=False)):
                return self._reject(429, "write_limit")
            writes[key] = (digest, float("inf"), None)
        if background:
            self.server.jobs.submit(self._perform_write, key, digest, path, payload, background)
            return self._accepted_job(key)
        result = self._perform_write(key, digest, path, payload, background)
        self._send_json(*result)

    def _accepted_job(self, key):
        self._send_json(json.dumps({"remoteJobId": key}).encode(), 202)

    def _job_status(self, key):
        with self.server.writes_lock:
            entry = self.server.writes.get(key)
        if entry is None or entry[1] < time.monotonic():
            return self._reject(404, "remote_job_expired")
        if entry[2] is None:
            return self._accepted_job(key)
        self._send_json(*entry[2])

    def _perform_write(self, key, digest, path, payload, background):
        self._capture = True
        try:
            self._api_post(path, payload)
            result = self._captured_json
        except (HistoricalRecoveryPending, StaleGeneration):
            result = (b'{"error":"recovery_pending"}', 409)
        except (ValueError, sqlite3.IntegrityError):
            result = (b'{"error":"invalid_request"}', 400)
        except Exception:
            LOG.exception("Remote Atlas write %s failed", self.request_id)
            result = (b'{"error":"write_outcome_unknown"}', 500)
        finally:
            self._capture = False
            if background:
                self.server.job_slots.release()
        with self.server.writes_lock:
            self.server.writes[key] = (digest, time.monotonic() + 600, result)
        return result

    def _json(self, payload, status=HTTPStatus.OK, *, apply_presentation=True):
        if apply_presentation:
            payload = self._presentation_payload(payload)
        data = json.dumps(public_value(payload), ensure_ascii=False, default=str).encode("utf-8")
        if getattr(self, "_capture", False):
            self._captured_json = (data, int(status))
        else:
            self._send_json(data, int(status))

    def _private_headers(self):
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Atlas-Remote", "1")
        if hasattr(self, "request_id"):
            self.send_header("X-Request-ID", self.request_id)

    def _send_json(self, data, status):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._private_headers()
        self._send_sports_read_header(status)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)


class RemoteWebServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port, desktop, token, origins):
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
            raise ValueError("ATLAS_WEB_TOKEN needs a random value of at least 32 URL-safe characters.")
        invalid_origin = any(not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?|http://127\.0\.0\.1:[0-9]+", origin)
                             for origin in origins)
        if not origins or invalid_origin:
            raise ValueError("ATLAS_WEB_ORIGINS needs exact HTTPS origins or a local loopback test origin.")
        if getattr(getattr(desktop.state.database, "generation", None), "format", None) != "H":
            raise ValueError("Private web access requires an attached H workspace.")
        self.state = desktop.state
        self.intelligence_service = desktop.intelligence_service
        self.authorization = f"Bearer {token}".encode()
        self.origins = frozenset(origins)
        self.slots = threading.BoundedSemaphore(8)
        self.writes_lock = threading.Lock()
        self.writes = {}
        self.job_slots = threading.BoundedSemaphore(4)
        self.jobs = ThreadPoolExecutor(max_workers=2, thread_name_prefix="atlas-web-job")
        super().__init__(("127.0.0.1", port), RemoteHandler)

    def server_close(self):
        self.jobs.shutdown(wait=True, cancel_futures=True)
        super().server_close()
