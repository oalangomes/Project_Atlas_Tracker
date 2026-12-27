from __future__ import annotations

import json
import mimetypes
import os
import re
import sqlite3
import subprocess
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing, contextmanager, nullcontext
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .server_queries import QueryApiMixin
from .server_query_management import loan_event_summary, transfer_event_summary
from .server_state import AppState
from .media_utils import season_start_from_date
from .server_utils import as_int, career_clock, input_bool, latest_snapshot, parse_raw, rows_to_dicts
from .llm_credentials import public_config, update_config
from .paths import write_snapshot_root, log_dir
from .derived_receipts import HistoricalRecoveryPending
from .db import StaleGeneration, open_logical_read
from .sports_read_identity import HEADER as SPORTS_READ_HEADER, SourceBinding, public_identity, read_policy, runtime_build


TYPED_SPORTING_PATH = re.compile(r"/api/careers/\d+/sporting-reports/(?!attributes$|semester$)[a-z-]+")


class ApiHandler(QueryApiMixin, BaseHTTPRequestHandler):
    server_version = f"ProjectAtlas/{__version__}"
    remote_request = False

    @property
    def state(self) -> AppState:
        return self.server.state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        return

    _performance_log_lock = threading.Lock()

    @classmethod
    def _log_slow_request(cls, method: str, path: str, elapsed: float) -> None:
        if elapsed < 0.75:
            return
        try:
            target = log_dir() / "atlas_performance.log"
            line = f"{datetime.now().isoformat(timespec='milliseconds')}\t{method}\t{elapsed:.3f}s\t{path}\n"
            with cls._performance_log_lock:
                with target.open("a", encoding="utf-8") as handle:
                    handle.write(line)
        except OSError:
            pass

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        started = time.perf_counter()
        try:
            media_match = re.fullmatch(r"/api/media/files/(\d+)/(cache|thumb|original)", parsed.path)
            if media_match:
                try:
                    self._serve_media(int(media_match.group(1)), media_match.group(2))
                except ValueError as exc:
                    self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                return
            if parsed.path.startswith("/api/"):
                typed_sporting = bool(TYPED_SPORTING_PATH.fullmatch(parsed.path))
                try:
                    self._api_get(parsed.path, parse_qs(parsed.query, keep_blank_values=typed_sporting))
                except HistoricalRecoveryPending as exc:
                    self._json({"error": str(exc), "status": "recovery_pending", "snapshotId": exc.snapshot_id},
                               HTTPStatus.CONFLICT, apply_presentation=not typed_sporting)
                except StaleGeneration as exc:
                    self._json({"error": str(exc), "status": "stale_generation"}, HTTPStatus.CONFLICT,
                               apply_presentation=not typed_sporting)
                except ValueError as exc:
                    self._json({"error": str(exc), "type": type(exc).__name__}, HTTPStatus.NOT_FOUND,
                               apply_presentation=not typed_sporting and not parsed.path.startswith("/api/intelligence"))
                except Exception as exc:  # pragma: no cover - defensive boundary
                    error = "sporting_read_failed" if typed_sporting else str(exc)
                    self._json({"error": error, "type": type(exc).__name__}, HTTPStatus.INTERNAL_SERVER_ERROR,
                               apply_presentation=not typed_sporting)
                return
            self._serve_static(parsed.path)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        finally:
            if parsed.path.startswith("/api/"):
                self._log_slow_request("GET", parsed.path, time.perf_counter() - started)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        started = time.perf_counter()
        try:
            try:
                if (parsed.path.startswith("/api/intelligence") or
                        re.fullmatch(r"/api/careers/\d+/commission/player-analyst", parsed.path)):
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 <= length <= 8192:
                        self._json({"error": "request_size"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                                   apply_presentation=False)
                        return
                self._api_post(parsed.path, self._read_json())
            except HistoricalRecoveryPending as exc:
                self._json({"error": str(exc), "status": "recovery_pending", "snapshotId": exc.snapshot_id},
                           HTTPStatus.CONFLICT)
            except StaleGeneration as exc:
                self._json({"error": str(exc), "status": "stale_generation"}, HTTPStatus.CONFLICT)
            except Exception as exc:
                self._json({"error": str(exc), "type": type(exc).__name__}, HTTPStatus.BAD_REQUEST,
                           apply_presentation=not parsed.path.startswith("/api/intelligence"))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        finally:
            if parsed.path.startswith("/api/"):
                self._log_slow_request("POST", parsed.path, time.perf_counter() - started)

    def _intelligence(self, path, *, query=None, payload=None):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if not self.remote_request and (self.client_address[0] not in {"127.0.0.1", "::1"}
                or not re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?", host, re.I)
                or (origin and origin != "http://" + host)):
            self._json({"error": "local_only"}, HTTPStatus.FORBIDDEN, apply_presentation=False)
            return
        route = re.fullmatch(r"/api/intelligence(?:/([0-9a-f]{32})(?:/(review|cancel|decision))?)?", path)
        if not route:
            raise ValueError("invalid_route")
        key, action = route.groups()
        service = self.server.intelligence_service()
        if query is not None:
            career = as_int((query.get("career_id") or [None])[0])
            if not career or career <= 0 or action:
                raise ValueError("invalid_context")
            data = service.detail(key, career) if key else service.catalog(career)
        else:
            if self.headers.get_content_type() != "application/json" or not isinstance(payload, dict):
                raise ValueError("expected_json")
            career = payload.get("career_id")
            if type(career) is not int or career <= 0:
                raise ValueError("invalid_context")
            if not key:
                data = service.submit(payload)
            elif action == "cancel":
                data = service.cancel(key, career)
            elif action == "review":
                data = service.review(key, career, payload.get("decision"), payload.get("reviewer"), payload.get("note"))
            elif action == "decision" and set(payload) == {"career_id", "text"}:
                data = service.confirm_decision(key, career, payload["text"])
            else:
                raise ValueError("invalid_route")
        self._json(data, apply_presentation=False)

    def _api_get(self, path: str, query: dict[str, list[str]]) -> None:
        if path.startswith("/api/intelligence"):
            return self._intelligence(path, query=query)
        if path == "/api/indicators/catalog":
            if query:
                raise ValueError("Indicator catalogue describes definitions, not career or snapshot coverage; no filters are supported")
            from .indicator_catalog import indicator_catalog
            self._json(indicator_catalog(), apply_presentation=False)
            return
        if path == "/api/status":
            self._json(self.state.status())
            return
        if path == "/api/workspaces":
            self._json(self.state.workspaces.overview())
            return
        if path == "/api/settings":
            self._json(self.state.settings.get())
            return
        if path == "/api/llm/config":
            # This GET may migrate legacy keys. It must not write into the old
            # live database while a reset is preparing its replacement copy.
            with getattr(self.state.database, "write_guard", nullcontext)():
                with self.state.database.connect() as conn:
                    response = public_config(conn)
            self._json(response)
            return
        if path == "/api/media/status":
            self._json(self.state.media.status())
            return
        if path == "/api/media/progress":
            self._json(self.state.media.progress())
            return
        if path == "/api/media/assets":
            status = (query.get("status") or [None])[0]
            media_type = (query.get("type") or [None])[0]
            limit = as_int((query.get("limit") or [500])[0]) or 500
            self._json(self.state.media.assets(status=status, media_type=media_type, limit=limit))
            return
        if path == "/api/media/competition-mappings":
            snapshot_id = as_int((query.get("snapshotId") or [None])[0])
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            self._json(self.state.media.competition_mappings(snapshot_id))
            return
        if path == "/api/reference/status":
            self._json(self.state.reference.status())
            return
        if path == "/api/ollama/models":
            from .commission import ollama_models
            self._json(ollama_models())
            return
        match = re.fullmatch(r"/api/careers/(\d+)/commission/automatic-matches/(\d+)", path)
        if match:
            from .automatic_match_reports import automatic_match_status
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            known = str((query.get("known") or [""])[0])
            with self.state.database.connect() as conn:
                response = automatic_match_status(conn, int(match.group(1)), int(match.group(2)), snapshot_id, known)
            self._json(response)
            return
        match = re.fullmatch(r"/api/careers/(\d+)/commission/report-cache", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int((query.get("snapshot_id") or query.get("snapshotId") or [None])[0])
            mode = str((query.get("mode") or [""])[0])
            fixture_id = as_int((query.get("fixture_id") or query.get("fixtureId") or [None])[0])
            player_ea_id = as_int((query.get("player_ea_id") or query.get("playerEaId") or [None])[0])
            model = str((query.get("model") or [""])[0]).strip() or None
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            from .commission import get_cached_commission_report
            with self.state.database.connect() as conn:
                pending = None
                if mode == "match" and fixture_id is not None and model is None:
                    from .automatic_match_reports import pending_automatic_match_job
                    pending = pending_automatic_match_job(conn, career_id, fixture_id, snapshot_id)
                response = ({**pending, "state": pending["status"], "cached": False} if pending else
                            get_cached_commission_report(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id, model))
            self._json(response)
            return
        match = re.fullmatch(r"/api/careers/(\d+)/commission/report-jobs/([a-f0-9]{32})", path)
        if match:
            career_id, job_id = int(match.group(1)), match.group(2)
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            if snapshot_id is not None:
                from .automatic_match_reports import automatic_match_job
                with self.state.database.connect() as conn:
                    job = automatic_match_job(conn, career_id, job_id, snapshot_id)
                if job is not None:
                    self._json(job)
                    return
            from .commission import get_commission_report_job
            self._json(get_commission_report_job(career_id, job_id))
            return
        match = re.fullmatch(r"/api/careers/(\d+)/commission/retroactive-report-jobs/([a-f0-9]{32})", path)
        if match:
            from .commission import get_retroactive_commission_report_job
            self._json(get_retroactive_commission_report_job(self.state.database, int(match.group(1)), match.group(2)))
            return
        if path == "/api/careers":
            with self.state.database.connect() as conn:
                rows = conn.execute(
                    """SELECT c.*,COUNT(s.id) snapshot_count,MAX(s.import_sequence) latest_sequence
                       FROM careers c LEFT JOIN snapshots s ON s.career_id=c.id
                       GROUP BY c.id ORDER BY c.updated_at DESC"""
                ).fetchall()
                result: list[dict[str, Any]] = []
                for row in rows:
                    item = dict(row)
                    latest = latest_snapshot(conn, row["id"])
                    item["latestSnapshot"] = dict(latest) if latest else None
                    result.append(self.state.club_names.apply_payload(item, int(row["id"])))
            self._json(result)
            return

        match = re.fullmatch(r"/api/careers/(\d+)", path)
        if match:
            career_id = int(match.group(1))
            with self.state.database.connect() as conn:
                career = conn.execute("SELECT * FROM careers WHERE id=?", (career_id,)).fetchone()
                if not career:
                    raise ValueError("Career not found.")
                latest = latest_snapshot(conn, career_id)
            self._json({"career": dict(career), "latestSnapshot": dict(latest) if latest else None})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/clock", path)
        if match:
            career_id = int(match.group(1))
            view = (query.get("view") or ["full"])[0]
            if view not in {"full", "summary"}:
                raise ValueError("Unsupported career clock view.")
            with self.state.database.connect() as conn:
                latest = latest_snapshot(conn, career_id)
                if not latest:
                    if not conn.execute("SELECT 1 FROM careers WHERE id=?", (career_id,)).fetchone():
                        raise ValueError("Career not found.")
                    clock = {"careerDate": None, "source": None, "snapshotDate": None, "pulseDate": None, "stalenessDays": 0}
                    if view == "full":
                        clock["recentPulses"] = []
                else:
                    clock = career_clock(conn, career_id, snapshot=latest)
                    if view == "full":
                        clock["pulseCount"] = int(conn.execute(
                            "SELECT COUNT(*) FROM transfer_pulses WHERE career_id=?", (career_id,),
                        ).fetchone()[0])
                        clock["recentPulses"] = rows_to_dicts(conn.execute(
                            "SELECT id,public_id,career_date,season_index,managed_team_ea_id,player_count,loan_count,generated_at_utc,imported_at "
                            "FROM transfer_pulses WHERE career_id=? ORDER BY career_date_sort DESC,id DESC LIMIT 20",
                            (career_id,),
                        ).fetchall())
            # The summary consists of dates and IDs. Applying presentation filters
            # here would load world rosters on each poll when hiding women's football.
            self._json(clock, apply_presentation=view == "full")
            return

        match = re.fullmatch(r"/api/careers/(\d+)/snapshots", path)
        if match:
            career_id = int(match.group(1))
            with self.state.database.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC",
                    (career_id,),
                ).fetchall()
                season_numbers = self._career_season_numbers(conn, career_id)
            items = rows_to_dicts(rows)
            for item in items:
                start_year = season_start_from_date(item.get("career_date"))
                item["season_start_year"] = start_year
                item["season_label"] = f"{start_year}/{str(start_year + 1)[-2:]}" if start_year is not None else "Unknown season"
                item["career_season_number"] = season_numbers.get(start_year) if start_year is not None else None
                item["ea_season_index"] = item.get("season_index")
            self._json(items)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/finance", path)
        if match:
            period_id = as_int((query.get("period_id") or [None])[0])
            self._json(self.state.finance_core.overview(int(match.group(1)), period_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/club-names", path)
        if match:
            self._json(self.state.club_names.list(int(match.group(1))))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commercial", path)
        if match:
            snapshot_id = as_int((query.get("snapshotId") or [None])[0])
            self._json(self.state.commercial.overview(int(match.group(1)), snapshot_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/manual-data", path)
        if match:
            self._json(self.state.manual.overview(int(match.group(1))))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/matches/(\d+)/diary", path)
        if match:
            snapshot_id = as_int((query.get("snapshotId") or [None])[0])
            self._json(self.state.diary.get(int(match.group(1)), int(match.group(2)), snapshot_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/players/search", path)
        if match:
            text = (query.get("q") or [""])[0].strip()
            limit = as_int((query.get("limit") or [40])[0]) or 40
            self._json(self.state.manual.search_players(int(match.group(1)), text, limit))
            return

        if path == "/api/backups":
            self._json(self.state.database.list_backups())
            return

        match = re.fullmatch(r"/api/careers/(\d+)/compare", path)
        if match:
            from_id = as_int((query.get("from") or [None])[0])
            to_id = as_int((query.get("to") or [None])[0])
            if from_id is None or to_id is None:
                raise ValueError("Two snapshot IDs are required for comparison.")
            self._json(self._compare(int(match.group(1)), from_id, to_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/chronology", path)
        if match:
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            self._json(self._chronology(int(match.group(1)), snapshot_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/attributes", path)
        if match:
            from .player_attribute_reports import build_attribute_report
            from .player_attribute_markdown import attribute_markdown_download
            from .save_playstyles_report import attach_save_playstyles, snapshot_player_identity_evidence
            from .sporting_report_queries import ATTRIBUTE_LANGUAGES, snapshot_attributes
            raw_season = (query.get("season_index") or [None])[0]
            raw_snapshot = (query.get("snapshot_id") or [None])[0]
            if not all(raw is not None and re.fullmatch(r"\d+", str(raw)) for raw in (raw_season, raw_snapshot)) or int(raw_snapshot) == 0:
                raise ValueError("A non-negative season index and positive snapshot ID are required")
            output_format = (query.get("format") or ["json"])[0]
            language = (query.get("language") or ["pt-BR"])[0]
            if output_format not in {"json", "markdown"} or language not in ATTRIBUTE_LANGUAGES:
                raise ValueError("Unsupported attribute report format or language")
            view = (query.get("view") or ["ui"])[0]
            if view not in {"ui", "snapshot"}:
                raise ValueError("Unsupported attribute report view.")
            if view == "snapshot" and "private_fields" in query:
                raise ValueError("The snapshot view does not grant access to private finance fields.")
            scope = (int(match.group(1)), int(raw_season), int(raw_snapshot))
            if view == "snapshot":
                self._require_raw_sporting_presentation(scope[0])
            filters = {
                "scope": (query.get("scope") or ["professional"])[0],
                "search": (query.get("q") or [""])[0],
                "month": (query.get("month") or [None])[0],
                "start_month": (query.get("start_month") or [None])[0],
                "end_month": (query.get("end_month") or [None])[0],
            }
            binding = self._sports_source_binding()
            with closing(open_logical_read(self.state.database.path)) as conn:
                conn.execute("BEGIN")
                if view == "snapshot":
                    report = snapshot_attributes(conn, *scope, **filters)
                else:
                    report = build_attribute_report(conn, *scope, **filters, finance=self.state.player_finance)
                    save_reader = getattr(self.state, "save_playstyles_reader", None)
                    career_manager = conn.execute("SELECT manager_name FROM careers WHERE id=?", (scope[0],)).fetchone() if save_reader else None
                    save_player_identities = snapshot_player_identity_evidence(report, conn) if save_reader else {}
                self._record_sporting_read(conn, binding, *scope)
            # Apply the same aliases/visibility before either rendering path;
            # filtering only the JSON would leak hidden players into Markdown.
            if view == "ui":
                attach_save_playstyles(report, career_manager[0] if career_manager else "", save_reader, save_player_identities)
                report = self._presentation_payload(report)
                report["playerCount"] = len(report["players"])
            self._json(attribute_markdown_download(report, language) if output_format == "markdown" else report,
                       apply_presentation=False)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/collective", path)
        if match:
            from .collective_reports import (COLLECTIVE_FIELDS, collective_calendar, normalize_collective,
                                             project_collective)
            from .sporting_query_facts import require_native_history_cut
            from .sporting_report_witness import performance_options, witnessed_performance_report

            career = int(match.group(1))
            selection = self._typed_sporting_arguments(query, COLLECTIVE_FIELDS,
                                                        integers={"semester", "player_id", "other_player_id"})
            season, snapshot = selection.pop("season_index"), selection.pop("snapshot_id")
            selection = normalize_collective(selection)
            binding = self._sports_source_binding()
            with self._typed_sporting_cut(career, season, snapshot) as (conn, cut):
                policy, witness = None, None
                if cut["managed_team_ea_id"] is None:
                    result = project_collective(None, selection)
                else:
                    require_native_history_cut(conn, cut)
                    options, build = performance_options(), runtime_build()
                    report, first, witness = witnessed_performance_report(conn, career, season, snapshot)
                    result = project_collective(report, selection, calendar=collective_calendar(
                        report, first, cut["career_date"]))
                    if options == performance_options() and build == runtime_build():
                        policy = read_policy(career=career, ceiling=snapshot, private_fields=False, player=None,
                                             presentation="raw", options=options)
                self._record_sporting_read(conn, binding, career, season, snapshot,
                                           policy=policy, data=witness if policy else None)
            self._json(result, apply_presentation=False)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/indicator-catalog", path)
        if match:
            from .sporting_domain_reads import indicator_definitions

            self._typed_sporting_page(int(match.group(1)), query, {"family"}, indicator_definitions)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/career-context", path)
        if match:
            from .sporting_domain_reads import career_context

            self._typed_sporting_page(int(match.group(1)), query, (), career_context)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/snapshot-catalog", path)
        if match:
            from .sporting_domain_reads import snapshots

            self._typed_sporting_page(int(match.group(1)), query, {"from_date", "through_date", "target_season"},
                                      snapshots, integers={"target_season"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/capture-quality", path)
        if match:
            from .sporting_domain_reads import capture_quality

            self._typed_sporting_page(int(match.group(1)), query, (), capture_quality)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/coverage-summary", path)
        if match:
            from .sporting_domain_reads import coverage_summary

            self._typed_sporting_page(int(match.group(1)), query, (), coverage_summary)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-search", path)
        if match:
            from .sporting_domain_reads import search_players

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"query", "team_id", "position", "minimum_potential"},
                                      search_players, integers={"team_id", "minimum_potential"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/comparison-facets", path)
        if match:
            from .sporting_domain_reads import comparison_facets

            self._typed_sporting_page(int(match.group(1)), query, (), comparison_facets)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/club-summary", path)
        if match:
            from .sporting_domain_reads import club_summary

            self._typed_sporting_page(int(match.group(1)), query, {"team_id"}, club_summary,
                                      integers={"team_id"}, required={"team_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-profile", path)
        if match:
            from .sporting_domain_reads import player_profile

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "section"}, player_profile,
                                      integers={"player_id"}, required={"player_id"},
                                      enums={"section": {"profile", "attributes", "fit", "roles", "feet"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-analysis", path)
        if match:
            from .sporting_domain_reads import player_analysis

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "section"}, player_analysis,
                                      integers={"player_id"}, required={"player_id"},
                                      enums={"section": {"commission", "monthly", "monthly_summary", "defense", "keeper"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-history", path)
        if match:
            from .sporting_domain_reads import player_history

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"player_id", "section", "from_date", "through_date"}, player_history,
                                      integers={"player_id"}, required={"player_id"},
                                      enums={"section": {"profile", "attributes", "development"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-performance", path)
        if match:
            from .sporting_domain_reads import player_performance

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"player_id", "section", "competition_id", "from_date", "through_date"},
                                      player_performance, integers={"player_id", "competition_id"},
                                      required={"player_id"}, enums={"section": {"summary", "appearances"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-comparison", path)
        if match:
            from .sporting_domain_reads import compare_players

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"player_id", "other_player_id", "competition_id", "from_date", "through_date"},
                                      compare_players, integers={"player_id", "other_player_id", "competition_id"},
                                      required={"player_id", "other_player_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-periods", path)
        if match:
            from .sporting_domain_reads import compare_player_periods

            required = {"player_id", "left_from_date", "left_through_date", "right_from_date", "right_through_date"}
            self._typed_sporting_page(int(match.group(1)), query,
                                      {"competition_id", "player_id", "left_from_date", "left_through_date",
                                       "right_from_date", "right_through_date"}, compare_player_periods,
                                      integers={"player_id", "competition_id"}, required=required)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/player-snapshot-delta", path)
        if match:
            from .sporting_domain_reads import compare_snapshots

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "earlier_snapshot_id", "metric"},
                                      compare_snapshots, integers={"player_id", "earlier_snapshot_id"},
                                      required={"player_id", "earlier_snapshot_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/squad-registrations", path)
        if match:
            from .sporting_domain_reads import squad_registrations

            self._typed_sporting_page(int(match.group(1)), query, {"team_id", "position", "player_id", "section"},
                                      squad_registrations, integers={"team_id", "player_id"},
                                      enums={"section": {"registrations", "composition", "depth"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/squad-context", path)
        if match:
            from .sporting_domain_reads import squad_context

            self._typed_sporting_page(int(match.group(1)), query, {"team_id", "section"}, squad_context,
                                      integers={"team_id"}, required={"section"},
                                      enums={"section": {"commission", "team_identity", "pools", "tactics", "planning", "sectors"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/team-performance", path)
        if match:
            from .sporting_domain_reads import team_performance

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"team_id", "other_team_id", "competition_id", "from_date", "through_date"},
                                      team_performance, integers={"team_id", "other_team_id", "competition_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/team-periods", path)
        if match:
            from .sporting_domain_reads import compare_team_periods

            dates = {"left_from_date", "left_through_date", "right_from_date", "right_through_date"}
            self._typed_sporting_page(int(match.group(1)), query,
                                      {"team_id", "competition_id", "left_from_date", "left_through_date",
                                       "right_from_date", "right_through_date"}, compare_team_periods,
                                      integers={"team_id", "competition_id"}, required=dates)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/team-trends", path)
        if match:
            from .sporting_domain_reads import team_trends

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"team_id", "competition_id", "from_date", "through_date"}, team_trends,
                                      integers={"team_id", "competition_id"}, required={"from_date", "through_date"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/rotation", path)
        if match:
            from .sporting_domain_reads import rotation

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"target_season", "all_seasons", "competition", "venue", "opponent_tier",
                                       "opponent_formation", "opponent_id"}, rotation,
                                      integers={"target_season", "opponent_id"}, booleans={"all_seasons"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/commission-ratings", path)
        if match:
            from .sporting_domain_reads import commission_ratings

            self._typed_sporting_page(int(match.group(1)), query, (), commission_ratings)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/competition-standings", path)
        if match:
            from .sporting_competition_reads import competition_standings

            self._typed_sporting_page(int(match.group(1)), query, {"competition_id", "league_id"},
                                      competition_standings, integers={"competition_id", "league_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/competition-context", path)
        if match:
            from .sporting_competition_reads import competition_context

            self._typed_sporting_page(int(match.group(1)), query, {"competition_id"}, competition_context,
                                      integers={"competition_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/competition-performance", path)
        if match:
            from .sporting_competition_reads import competition_performance

            self._typed_sporting_page(int(match.group(1)), query,
                                      {"competition_id", "team_id", "from_date", "through_date"},
                                      competition_performance, integers={"competition_id", "team_id"},
                                      required={"competition_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/competition-groups", path)
        if match:
            from .sporting_competition_reads import competition_groups

            self._typed_sporting_page(int(match.group(1)), query, {"competition_id"}, competition_groups,
                                      integers={"competition_id"}, required={"competition_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/competition-rankings", path)
        if match:
            from .sporting_competition_reads import competition_rankings

            self._typed_sporting_page(int(match.group(1)), query, {"competition_id", "team_id", "metric"},
                                      competition_rankings, integers={"competition_id", "team_id"},
                                      required={"competition_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/youth-observations", path)
        if match:
            from .server_query_management import observed_youth

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "section"}, observed_youth,
                                      integers={"player_id"},
                                      enums={"section": {"registrations", "attributes", "development"}})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/loan-observations", path)
        if match:
            from .server_query_management import observed_loans

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "team_id"}, observed_loans,
                                      integers={"player_id", "team_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/transfer-observations", path)
        if match:
            from .server_query_management import observed_transfer_history

            self._typed_sporting_page(int(match.group(1)), query, {"player_id", "from_date", "through_date"},
                                      observed_transfer_history, integers={"player_id"}, required={"player_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/recorded-contract", path)
        if match:
            from .server_query_management import recorded_contract

            self._typed_sporting_page(int(match.group(1)), query, {"player_id"}, recorded_contract,
                                      integers={"player_id"}, required={"player_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/wage-coverage", path)
        if match:
            from .server_query_management import squad_wage_coverage

            self._typed_sporting_page(int(match.group(1)), query, {"team_id"}, squad_wage_coverage,
                                      integers={"team_id"})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports/semester", path)
        if match:
            raw_season = (query.get("season_index") or [None])[0]
            raw_snapshot = (query.get("snapshot_id") or [None])[0]
            raw_semester = (query.get("semester") or [None])[0]
            if not all(raw is not None and re.fullmatch(r"\d+", str(raw))
                       for raw in (raw_season, raw_snapshot, raw_semester)) or int(raw_snapshot) == 0:
                raise ValueError("A non-negative season index, positive snapshot ID and semester are required.")
            semester = int(raw_semester)
            if semester not in {1, 2}:
                raise ValueError("Semester must be 1 or 2.")
            from .monthly_reports import build_season_report
            from .semester_report import build_semester_report
            binding = self._sports_source_binding()
            with closing(open_logical_read(self.state.database.path)) as conn:
                conn.execute("BEGIN")
                season_report = build_season_report(conn, int(match.group(1)), int(raw_season), int(raw_snapshot))
                self._record_sporting_read(conn, binding, int(match.group(1)), int(raw_season), int(raw_snapshot))
            self._json(build_semester_report(season_report, semester))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/sporting-reports", path)
        if match:
            raw_season = (query.get("season_index") or [None])[0]
            raw_snapshot = (query.get("snapshot_id") or [None])[0]
            if not all(raw is not None and re.fullmatch(r"\d+", str(raw))
                       for raw in (raw_season, raw_snapshot)) or int(raw_snapshot) == 0:
                raise ValueError("A non-negative season index and positive snapshot ID are required.")
            season_index, snapshot_id = int(raw_season), int(raw_snapshot)
            month = (query.get("month") or [None])[0]
            if month is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
                raise ValueError("Month must be YYYY-MM.")
            start_month = (query.get("start_month") or [None])[0]
            end_month = (query.get("end_month") or [None])[0]
            other_start = (query.get("other_start_month") or [None])[0]
            other_end = (query.get("other_end_month") or [None])[0]
            from .monthly_report_api import compact_report, markdown_download
            from .monthly_reports import build_season_report
            from .sporting_report_queries import performance_interval, select_performance
            from .sporting_report_witness import performance_options, witnessed_performance_report

            if any(value is not None for value in (start_month, end_month, other_start, other_end)):
                if month is not None or start_month is None or end_month is None:
                    raise ValueError("Use month or both start_month and end_month.")
                start_month, end_month = performance_interval(start_month, end_month, other_start=other_start,
                                                              other_end=other_end)
            output_format = (query.get("format") or ["json"])[0]
            if output_format not in {"json", "markdown"}:
                raise ValueError("Unsupported sporting report format.")
            view = (query.get("view") or ["ui"])[0]
            if view not in {"ui", "snapshot"}:
                raise ValueError("Unsupported sporting report view.")
            career_id = int(match.group(1))
            if view == "snapshot":
                self._require_raw_sporting_presentation(career_id)
            policy, options = None, None
            binding = self._sports_source_binding()
            if view == "snapshot" and not self.remote_request:
                options = performance_options()
                policy = read_policy(career=career_id, ceiling=snapshot_id, private_fields=False, player=None,
                                     presentation="raw", options=options)
            build = runtime_build()
            with closing(open_logical_read(self.state.database.path)) as conn:
                conn.execute("BEGIN")
                data = None
                if binding is not None and build is not None:
                    report, _, data = witnessed_performance_report(conn, career_id, season_index, snapshot_id)
                    if (options is not None and options != performance_options()) or build != runtime_build():
                        policy, data = None, None
                else:
                    report = build_season_report(conn, career_id, season_index, snapshot_id)
                self._record_sporting_read(conn, binding, career_id, season_index, snapshot_id, policy=policy, data=data)
            selected = select_performance(report, month or start_month, month or end_month, standalone_month=month is not None)
            if month is not None and not selected["months"]:
                raise ValueError(f"No completed managed matches in {month}")
            if output_format == "markdown":
                self._json(markdown_download(report if month is not None else selected, month),
                           apply_presentation=view == "ui")
            else:
                self._json(compact_report(selected), apply_presentation=view == "ui")
            return

        match = re.fullmatch(r"/api/careers/(\d+)/analysis/rotation", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            season_index = as_int((query.get("season_index") or [None])[0])
            if snapshot_id is None:
                with self.state.database.connect() as conn:
                    latest = latest_snapshot(conn, career_id)
                if not latest:
                    raise ValueError("Rotation analysis requires at least one snapshot.")
                snapshot_id = int(latest["id"])
            filters = {key: str((query.get(param) or [""])[0]) for key, param in
                       (("competition", "competition"), ("venue", "venue"),
                        ("opponentTier", "opponent_tier"), ("opponentFormation", "opponent_formation"))}
            self._json(self._rotation_analysis(career_id, snapshot_id, season_index, filters))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/analysis", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            season_index = as_int((query.get("season_index") or [None])[0])
            view = (query.get("view") or [None])[0]
            if view not in {None, "overview", "performance", "squad", "seasons", "records", "season-report"}:
                raise ValueError("Unsupported analysis view.")
            if season_index is not None and season_index < -1:
                season_index = None
            if snapshot_id is None:
                with self.state.database.connect() as conn:
                    latest = latest_snapshot(conn, career_id)
                if not latest:
                    raise ValueError("Analysis requires at least one snapshot.")
                snapshot_id = int(latest["id"])
            self._json(self._analysis(career_id, snapshot_id, season_index, view=view))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int((query.get("snapshot_id") or [None])[0])
            season_index = as_int((query.get("season_index") or [None])[0])
            if snapshot_id is None:
                with self.state.database.connect() as conn:
                    latest = conn.execute(
                        "SELECT id FROM snapshots WHERE career_id=? AND (? IS NULL OR season_index=?) ORDER BY import_sequence DESC LIMIT 1",
                        (career_id, season_index, season_index),
                    ).fetchone()
                if not latest:
                    raise ValueError("Commission analysis requires at least one snapshot.")
                snapshot_id = int(latest["id"])
            if self.remote_request:
                from .commission import get_commission
                with self.state.database.connect() as conn:
                    conn.execute("PRAGMA query_only=ON")
                    conn.execute("BEGIN")
                    self._json(get_commission(conn, career_id, snapshot_id, _persist=False))
            else:
                from .commission import get_commission_for_database
                self._json(get_commission_for_database(self.state.database, career_id, snapshot_id))
            return

        match = re.fullmatch(r"/api/snapshots/(\d+)/dashboard", path)
        if match:
            self._json(self._dashboard(int(match.group(1))))
            return
        match = re.fullmatch(r"/api/careers/(\d+)/capture-diagnostics", path)
        if match:
            if set(query) != {"snapshot_id"} or len(query["snapshot_id"]) != 1:
                raise ValueError("Capture diagnostics requires exactly one explicit snapshot_id")
            raw_snapshot = query["snapshot_id"][0]
            if not re.fullmatch(r"[0-9]+", raw_snapshot) or not 0 < int(raw_snapshot) <= 9223372036854775807:
                raise ValueError("Capture diagnostics requires a positive snapshot_id")
            from .capture_diagnostics import capture_diagnostics
            with closing(open_logical_read(self.state.database.path)) as conn:
                self._json(capture_diagnostics(conn, int(match.group(1)), int(raw_snapshot)))
            return
        match = re.fullmatch(r"/api/careers/(\d+)/coverage-audit", path)
        if match:
            if set(query) != {"snapshot_id"} or len(query["snapshot_id"]) != 1:
                raise ValueError("Coverage audit requires exactly one explicit snapshot_id")
            raw_snapshot_id = query["snapshot_id"][0]
            if not re.fullmatch(r"[0-9]+", raw_snapshot_id):
                raise ValueError("Coverage audit requires a positive integer snapshot_id")
            snapshot_id = int(raw_snapshot_id)
            if not 0 < snapshot_id <= 9223372036854775807:
                raise ValueError("Coverage audit requires a positive snapshot_id")
            from .coverage_audit import audit_career_coverage
            with closing(open_logical_read(self.state.database.path)) as conn:
                self._json(audit_career_coverage(conn, int(match.group(1)), snapshot_id), apply_presentation=False)
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/coverage", path)
        if match:
            self._json(self._coverage(int(match.group(1))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/squad", path)
        if match:
            view = (query.get("view") or ["full"])[0]
            if view not in {"full", "roster"}:
                raise ValueError("Unsupported squad view.")
            self._json(self._squad(int(match.group(1)), include_finance=view == "full"))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/matches", path)
        if match:
            query = self._match_route_query(query)
            view = (query.get("view") or [None])[0]
            if view is None:
                self._json(self._matches(int(match.group(1))))
            elif view in {"calendar", "tactics"}:
                self._typed_match_response(view, match.group(1), query)
            else:
                self._json({"error": "invalid_arguments"}, HTTPStatus.BAD_REQUEST, apply_presentation=False)
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/matches/(\d+)", path)
        if match:
            query = self._match_route_query(query)
            view = (query.get("view") or [None])[0]
            if view is None:
                self._json(self._match_detail(int(match.group(1)), int(match.group(2))))
            elif view in {"summary", "teams", "participants", "report", "comparison", "tactics"}:
                self._typed_match_response(view, match.group(1), query, fixture_id=match.group(2))
            else:
                self._json({"error": "invalid_arguments"}, HTTPStatus.BAD_REQUEST, apply_presentation=False)
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/player-comparison", path)
        if match:
            from .player_comparison import compare_players, comparison_options
            with self.state.database.connect() as conn:
                if not conn.in_transaction:
                    conn.execute("BEGIN")
                snap = self._snapshot(conn, int(match.group(1)))
                if "first" not in query and "second" not in query:
                    result = comparison_options(conn, snap)
                else:
                    competition = query.get("competition", [""])[0]
                    result = compare_players(conn, snap, int(query.get("first", ["0"])[0]),
                                             int(query.get("second", ["0"])[0]), query.get("month", [""])[0],
                                             query.get("position", [""])[0], int(competition) if competition else None,
                                             query.get("utilization", [""])[0], query.get("opponentDivision", [""])[0])
                    finances = self.state.player_finance.comparison_many(
                        conn, snap, [player["player_ea_id"] for player in result["players"]])
                    for player in result["players"]:
                        player["profile"]["finance"].update(finances.get(player["player_ea_id"], {}))
                self._json(result)
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/players/(\d+)", path)
        if match:
            snapshot_id, player_id = int(match.group(1)), int(match.group(2))
            if query.get("derived") == ["stored"]:
                with self.state.database.read_only():
                    result = self._player(snapshot_id, player_id, stored_only=True)
                self._json(result)
            else:
                self._json(self._player(snapshot_id, player_id))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/clubs/(\d+)/squad", path)
        if match:
            club = self._club(int(match.group(1)), int(match.group(2)))
            self._json({"snapshot": club.get("snapshot"), "team": club.get("team"), "summary": club.get("summary"), "squad": club.get("squad") or []})
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/clubs/(\d+)", path)
        if match:
            self._json(self._club(int(match.group(1)), int(match.group(2))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/competitions", path)
        if match:
            self._json(self._competitions(int(match.group(1))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/world-leagues/(\d+)", path)
        if match:
            self._json(self._world_competition(int(match.group(1)), int(match.group(2))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/competitions/(\d+)", path)
        if match:
            self._json(self._competition(int(match.group(1)), int(match.group(2))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/contracts", path)
        if match:
            self._json(self._contracts(int(match.group(1))))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/loans", path)
        if match:
            season_index = as_int((query.get("season_index") or [None])[0])
            self._json(self._loans(int(match.group(1)), season_index))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/transfers", path)
        if match:
            season_index = as_int((query.get("season_index") or [None])[0])
            self._json(self._transfers(int(match.group(1)), season_index))
            return
        match = re.fullmatch(r"/api/snapshots/(\d+)/youth", path)
        if match:
            self._json(self._youth(int(match.group(1))))
            return

        if path == "/api/search":
            snapshot_raw = (query.get("snapshot_id") or [""])[0]
            text = (query.get("q") or [""])[0].strip()
            if not snapshot_raw or not text:
                self._json([])
                return
            self._json(self._search(int(snapshot_raw), text))
            return

        if path == "/api/imports":
            with self.state.database.connect() as conn:
                rows = conn.execute("SELECT * FROM import_events ORDER BY id DESC LIMIT 200").fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["details"] = parse_raw(item.pop("details_json", None))
                result.append(item)
            self._json(result)
            return

        self._json({"error": f"API endpoint not found: {self.command} {path}"}, 404)

    def _api_post(self, path: str, payload: dict[str, Any]) -> None:
        if path.startswith("/api/intelligence"):
            return self._intelligence(path, payload=payload)
        authority_lab = getattr(self.state, "authority_lab", None)
        authority = getattr(self.state.database, "generation", None)
        fixed_workspace = path.startswith("/api/workspaces/") and not path.startswith("/api/workspaces/binding/")
        if authority_lab is not None and (fixed_workspace or path.startswith("/api/config/")):
            raise ValueError("The authority laboratory uses a fixed workspace and hot folder.")
        match = re.fullmatch(r"/api/careers/(\d+)/matches/(\d+)/diary/(save|invalidate)", path)
        if match:
            career_id, fixture_id = int(match.group(1)), int(match.group(2))
            action = match.group(3)
            self._json(self.state.diary.save(career_id, fixture_id, payload) if action == "save"
                       else self.state.diary.invalidate(career_id, fixture_id, payload))
            return
        if path == "/api/llm/config":
            with getattr(self.state.database, "write_guard", nullcontext)():
                with self.state.database.connect() as conn:
                    response = update_config(conn, payload)
            self._json(response)
            return
        match = re.fullmatch(r"/api/careers/(\d+)/finance/(setup|journal/post|journal/reverse|commitments/save|commitments/settle|recurring/save|recurring/run|budgets/adjust|forecasts/save|unresolved/resolve|periods/close|revenue/config|revenue/post|revenue/post-due|revenue/ignore|revenue/override)", path)
        if match:
            career_id = int(match.group(1))
            action = match.group(2)
            service = self.state.finance_core
            if action == "setup":
                self._json(service.setup(career_id, payload))
            elif action == "journal/post":
                self._json(service.post_manual(career_id, payload))
            elif action == "journal/reverse":
                entry_id = as_int(payload.get("entryId"))
                if entry_id is None:
                    raise ValueError("Journal entry ID is missing.")
                self._json(service.reverse_entry(career_id, entry_id, str(payload.get("reason") or "")))
            elif action == "commitments/save":
                self._json(service.save_commitment(career_id, payload))
            elif action == "commitments/settle":
                commitment_id = as_int(payload.get("commitmentId"))
                if commitment_id is None:
                    raise ValueError("Commitment ID is missing.")
                self._json(service.settle_commitment(career_id, commitment_id, payload))
            elif action == "recurring/save":
                self._json(service.save_recurring(career_id, payload))
            elif action == "recurring/run":
                self._json(service.run_due(career_id, payload.get("throughDate")))
            elif action == "budgets/adjust":
                self._json(service.adjust_budget(career_id, payload))
            elif action == "forecasts/save":
                self._json(service.save_forecast(career_id, payload))
            elif action == "unresolved/resolve":
                event_id = as_int(payload.get("eventId"))
                if event_id is None:
                    raise ValueError("Conflict ID is missing.")
                self._json(service.resolve_unresolved(career_id, event_id, str(payload.get("status") or "resolved")))
            elif action == "periods/close":
                self._json(service.close_period(career_id, payload))
            elif action == "revenue/config":
                self._json(service.save_revenue_config(career_id, payload))
            elif action == "revenue/post":
                event_id = as_int(payload.get("eventId"))
                if event_id is None:
                    raise ValueError("Automatic transaction ID is missing.")
                self._json(service.post_generated_event(career_id, event_id))
            elif action == "revenue/post-due":
                self._json(service.post_due_generated(career_id, payload))
            elif action == "revenue/ignore":
                event_id = as_int(payload.get("eventId"))
                if event_id is None:
                    raise ValueError("Automatic transaction ID is missing.")
                self._json(service.ignore_generated_event(career_id, event_id))
            elif action == "revenue/override":
                event_id = as_int(payload.get("eventId"))
                if event_id is None:
                    raise ValueError("Automatic transaction ID is missing.")
                self._json(service.override_generated_event(career_id, event_id, payload.get("amount")))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commercial/(contracts/existing|offers/generate|offers/accept|offers/decline|contracts/cancel)", path)
        if match:
            career_id = int(match.group(1)); action = match.group(2)
            if action == "contracts/existing":
                self._json(self.state.commercial.save_existing_contract(career_id, payload))
            elif action == "offers/generate":
                self._json(self.state.commercial.generate_offers(career_id, payload))
            elif action == "offers/accept":
                offer_id = as_int(payload.get("offerId"))
                if offer_id is None: raise ValueError("Offer ID is missing.")
                self._json(self.state.commercial.accept_offer(career_id, offer_id))
            elif action == "offers/decline":
                offer_id = as_int(payload.get("offerId"))
                if offer_id is None: raise ValueError("Offer ID is missing.")
                self._json(self.state.commercial.decline_offer(career_id, offer_id))
            else:
                contract_id = as_int(payload.get("contractId"))
                if contract_id is None: raise ValueError("Contract ID is missing.")
                self._json(self.state.commercial.cancel_contract(career_id, contract_id))
            return

        if re.fullmatch(r"/api/careers/\d+/reset", path):
            self._json({"error": "Career reset was retired with Layout A.", "status": "retired"},
                       HTTPStatus.GONE)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/match-stats/link", path)
        if match:
            career_id = int(match.group(1))
            linked = self.state.match_stats.link_export(career_id, payload)
            self.state.watcher.match_changed()
            self._json(linked)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/club-names/(save|delete)", path)
        if match:
            career_id = int(match.group(1))
            if match.group(2) == "save":
                self._json(self.state.club_names.save(career_id, payload))
            else:
                team_id = as_int(payload.get("eaTeamId"))
                if team_id is None:
                    raise ValueError("Club ID is missing.")
                self._json(self.state.club_names.delete(career_id, team_id))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/manual-data/(seasons|competitions|stats|transactions|league-finishes|development|youth-plans|awards)/(save|delete)", path)
        if match:
            career_id = int(match.group(1))
            entity = match.group(2)
            action = match.group(3)
            service = self.state.manual
            if action == "save":
                handlers = {
                    "seasons": service.save_season,
                    "competitions": service.save_competition,
                    "stats": service.save_stat,
                    "transactions": service.save_transaction,
                    "league-finishes": service.save_league_finish,
                    "development": service.save_development,
                    "youth-plans": service.save_youth_plan,
                    "awards": service.save_season_award,
                }
                self._json(handlers[entity](career_id, payload))
            else:
                entity_id = as_int(payload.get("id"))
                if entity_id is None:
                    raise ValueError("Record ID is missing.")
                handlers = {
                    "seasons": service.delete_season,
                    "competitions": service.delete_competition,
                    "stats": service.delete_stat,
                    "transactions": service.delete_transaction,
                    "league-finishes": service.delete_league_finish,
                    "development": service.delete_development,
                    "youth-plans": service.archive_youth_plan,
                    "awards": service.delete_season_award,
                }
                self._json(handlers[entity](career_id, entity_id))
            return
        match = re.fullmatch(r"/api/careers/(\d+)/commission/ollama", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int(payload.get("snapshot_id") or payload.get("snapshotId"))
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            model = str(payload.get("model") or "").strip() or None
            from .commission import get_ai_analysis
            with self.state.database.connect() as conn:
                conn.execute("PRAGMA query_only=ON")
                conn.execute("BEGIN")
                result = get_ai_analysis(conn, career_id, snapshot_id, model)
            self._json(result)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/player-analyst", path)
        if match:
            if (not os.environ.get("ATLAS_INTELLIGENCE_OPENCODE")
                    or not os.environ.get("ATLAS_INTELLIGENCE_WORKSPACE")
                    or (not self.remote_request and self.client_address[0] not in {"127.0.0.1", "::1"})):
                self._json({"error": "player_analyst_disabled"}, HTTPStatus.NOT_FOUND, apply_presentation=False)
                return
            if self.headers.get_content_type() != "application/json":
                self._json({"error": "expected_json"}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, apply_presentation=False)
                return
            scope = payload.get("context") if isinstance(payload, dict) else None
            if not isinstance(scope, dict) or scope.get("career_id") != int(match.group(1)):
                self._json({"error": "career_scope_mismatch"}, HTTPStatus.BAD_REQUEST, apply_presentation=False)
                return
            from .player_analyst import analyze_configured_player
            result = analyze_configured_player(self.state.database.path, payload)
            code = (result.get("error") or {}).get("code")
            status = {
                "busy": HTTPStatus.TOO_MANY_REQUESTS, "timeout": HTTPStatus.GATEWAY_TIMEOUT,
                "agent_not_found": HTTPStatus.NOT_FOUND, "cut_unavailable": HTTPStatus.NOT_FOUND,
                "scope_denied": HTTPStatus.FORBIDDEN, "local_model_unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
                "opencode_unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
                "opencode_incompatible": HTTPStatus.SERVICE_UNAVAILABLE,
            }.get(code, HTTPStatus.BAD_GATEWAY if code else HTTPStatus.OK)
            self._json(result, status, apply_presentation=False)
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/report", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int(payload.get("snapshot_id") or payload.get("snapshotId"))
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            mode = str(payload.get("mode") or "").strip()
            fixture_id = as_int(payload.get("fixture_id") or payload.get("fixtureId"))
            player_ea_id = as_int(payload.get("player_ea_id") or payload.get("playerEaId"))
            model = str(payload.get("model") or "").strip() or None
            force_refresh = input_bool(payload.get("force_refresh") or payload.get("forceRefresh"), "Force new Ollama analysis", default=False)
            clarifications = payload.get("clarifications")
            from .commission import get_commission_report_for_database
            self._json(get_commission_report_for_database(self.state.database, career_id, snapshot_id, mode,
                                                         fixture_id, player_ea_id, model, force_refresh,
                                                         clarifications=clarifications))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/match-analysis-jobs", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int(payload.get("snapshot_id") or payload.get("snapshotId"))
            fixture_id = as_int(payload.get("fixture_id") or payload.get("fixtureId"))
            if snapshot_id is None or fixture_id is None:
                raise ValueError("Snapshot and fixture IDs are required.")
            with self.state.database.connect() as conn:
                completed = conn.execute(
                    """SELECT 1 FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
                       WHERE fo.snapshot_id=? AND fo.fixture_id=? AND s.career_id=?
                         AND fo.managed_team_involved=1 AND fo.is_completed=1""",
                    (snapshot_id, fixture_id, career_id),
                ).fetchone()
            if not completed:
                raise ValueError("A completed managed-team fixture is required.")
            from .commission import queue_auto_commission_reports
            jobs = queue_auto_commission_reports(self.state.database, career_id, fixture_id, snapshot_id,
                                                 include_team_identity=False)
            self._json({"scheduled": jobs, "count": len(jobs)})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/report-jobs", path)
        if match:
            career_id = int(match.group(1))
            snapshot_id = as_int(payload.get("snapshot_id") or payload.get("snapshotId"))
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            mode = str(payload.get("mode") or "").strip()
            fixture_id = as_int(payload.get("fixture_id") or payload.get("fixtureId"))
            player_ea_id = as_int(payload.get("player_ea_id") or payload.get("playerEaId"))
            model = str(payload.get("model") or "").strip() or None
            force_refresh = input_bool(payload.get("force_refresh") or payload.get("forceRefresh"), "Force new Ollama analysis", default=False)
            clarifications = payload.get("clarifications")
            from .commission import (get_commission_report_for_database, start_commission_report_job,
                                     _briefing_facts, _report_source_hash)
            dedupe_key = None
            database = self.state.database
            if mode == "match" and fixture_id is not None and not clarifications and model is None:
                from .automatic_match_reports import pending_automatic_match_job
                with database.connect() as conn:
                    pending = pending_automatic_match_job(conn, career_id, fixture_id, snapshot_id)
                if pending:
                    self._json(pending)
                    return
            # Any repeated click for the same evidence must reuse the job that is already
            # queued or running; otherwise every click adds another report to the queue
            # and the newest request appears to hang forever behind duplicates.
            if not force_refresh and not clarifications:
                with database.connect() as conn:
                    context, _, scope = _briefing_facts(conn, career_id, snapshot_id, mode, fixture_id, player_ea_id)
                source_hash = _report_source_hash(context, career_id, mode, scope)
                dedupe_key = f"auto:{career_id}:{mode}:{scope}:{source_hash}"

            def work() -> dict[str, Any]:
                return get_commission_report_for_database(database, career_id, snapshot_id, mode, fixture_id, player_ea_id,
                                                         model, force_refresh, clarifications=clarifications)

            self._json(start_commission_report_job(career_id, work, dedupe_key))
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/retroactive-report-jobs", path)
        if match:
            career_id = int(match.group(1))
            from .commission import (REPORT_VERSION, _find_resumable_replay, ollama_models,
                                     start_retroactive_commission_reports, resolve_report_model)
            from .settings import application_language
            selected_language = application_language()
            with self.state.database.connect() as conn:
                provider, selected_model, api_key = resolve_report_model(conn, None)
                if provider == "ollama":
                    available = ollama_models(timeout=3.0)
                    if not available.get("available") or selected_model not in available.get("models", []):
                        raise ValueError("Ollama está offline ou o modelo configurado não está instalado.")
                elif not api_key:
                    raise ValueError(f"Provedor {provider} sem chave disponível ou sem consentimento cloud.")
                if not conn.execute("SELECT 1 FROM careers WHERE id=?", (career_id,)).fetchone():
                    raise ValueError("Carreira não encontrada.")
                # Index 0 is a valid first season; never treat it as missing.
                season_value = payload["season_index"] if "season_index" in payload else payload.get("seasonIndex")
                season = as_int(season_value)
                if season is None:
                    latest = conn.execute("SELECT season_index FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC,id DESC LIMIT 1",
                                          (career_id,)).fetchone()
                    season = int(latest["season_index"]) if latest else None
                if season is None:
                    raise ValueError("A season with imported snapshots is required.")
                resumable = _find_resumable_replay(conn, career_id, season, selected_model)
            backup_path = str(resumable.get("backup_path") or "") if resumable else ""
            # Report generation only changes derived cache and replay checkpoints.
            # Preserve a legacy job's backup reference, but never copy the database
            # merely to start, retry, or resume this non-destructive operation.
            started = start_retroactive_commission_reports(
                self.state.database, career_id, season, selected_model, selected_language, backup_path)
            self._json(started | {"season_index": season, "model": selected_model,
                                  "report_version": REPORT_VERSION, "backup_path": backup_path,
                                  "backup_created": False})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/commission/backfill", path)
        if match:
            career_id = int(match.group(1))
            from .commission import backfill_commission, METRIC_VERSION
            with self.state.database.connect() as conn:
                count = backfill_commission(conn, career_id)
                self._json({"ok": True, "career_id": career_id, "snapshots": count, "metric_version": METRIC_VERSION})
            return

        match = re.fullmatch(r"/api/careers/(\d+)/manual-data/season-report/save", path)
        if match:
            self._json(self.state.manual.save_season_report_note(int(match.group(1)), payload))
            return
        if path == "/api/backups/create":
            label = str(payload.get("label") or "manual").strip()
            self._json(self.state.manual.create_backup(label))
            return

        if path == "/api/media/sources":
            source_type = str(payload.get("sourceType") or "").strip()
            raw_path = str(payload.get("path") or "").strip()
            self._json(self.state.media.add_source(source_type, raw_path, recursive=input_bool(payload.get("recursive"), "Unterordner durchsuchen", default=True)))
            return
        if path == "/api/media/sources/pick":
            source_type = str(payload.get("sourceType") or "").strip()
            selected = self._pick_folder("Select EA FC media folder")
            if selected:
                source = self.state.media.add_source(source_type, selected, recursive=True)
                self._json({"ok": True, "source": source})
            else:
                self._json({"ok": False, "cancelled": True})
            return
        if path == "/api/media/sources/remove":
            source_id = as_int(payload.get("sourceId"))
            if source_id is None:
                raise ValueError("Media source ID is missing.")
            self.state.media.remove_source(source_id)
            self._json({"ok": True})
            return
        if path == "/api/media/scan":
            self._json(self.state.media.start_scan(), HTTPStatus.ACCEPTED)
            return
        if path == "/api/media/pause":
            self.state.media.pause_processing()
            self._json({"ok": True, "progress": self.state.media.progress()})
            return
        if path == "/api/media/resume":
            self.state.media.resume_processing()
            self._json({"ok": True, "progress": self.state.media.progress()})
            return
        if path == "/api/media/cancel":
            self.state.media.cancel_scan()
            self._json({"ok": True, "progress": self.state.media.progress()})
            return
        if path == "/api/media/assign":
            asset_id = as_int(payload.get("assetId")); ea_id = as_int(payload.get("eaId"))
            if asset_id is None or ea_id is None:
                raise ValueError("Media item and EA ID are required.")
            self._json(self.state.media.assign(asset_id, str(payload.get("entityType") or ""), ea_id, payload.get("mediaType")))
            return
        if path == "/api/media/competition-mappings":
            snapshot_id = as_int(payload.get("snapshotId")); competition_object_id = as_int(payload.get("competitionObjectId"))
            media_ea_id = as_int(payload.get("mediaCompetitionId"))
            if snapshot_id is None or competition_object_id is None:
                raise ValueError("Snapshot and competition object ID are required.")
            self._json(self.state.media.set_competition_mapping(snapshot_id, competition_object_id, media_ea_id))
            return
        if path == "/api/media/competition-mappings/rebuild":
            snapshot_id = as_int(payload.get("snapshotId"))
            if snapshot_id is None:
                raise ValueError("Snapshot ID is missing.")
            self._json(self.state.media.rebuild_competition_mappings(snapshot_id))
            return
        if path == "/api/reference/pick-main-db":
            selected = self._pick_file("Select EA FC main database", "Excel-Dateien (*.xlsx)|*.xlsx")
            if selected:
                self._json({"ok": True, "status": self.state.reference.import_xlsx(Path(selected))})
            else:
                self._json({"ok": False, "cancelled": True})
            return
        if path == "/api/workspaces/create":
            self._json(self.state.workspaces.create_empty(str(payload.get("name") or "")), HTTPStatus.CREATED)
            return
        if path == "/api/workspaces/clone":
            self._json(self.state.workspaces.clone_current(str(payload.get("name") or "")), HTTPStatus.CREATED)
            return
        if path == "/api/workspaces/binding/approve":
            with self.state.database.write_guard() if authority is not None else nullcontext():
                workspace = self.state.workspaces.approve_pending_binding(str(payload.get("workspaceId") or ""))
            results = self.state.watcher.scan_once()
            self._json({"workspace": workspace, "imports": [result.__dict__ for result in results]})
            return
        if path == "/api/workspaces/binding/cancel":
            with self.state.database.write_guard() if authority is not None else nullcontext():
                self._json(self.state.workspaces.cancel_pending_binding(str(payload.get("workspaceId") or "")))
            return
        if path == "/api/workspaces/archive":
            self._json(self.state.workspaces.set_archived(str(payload.get("workspaceId") or ""), bool(payload.get("archived", True))))
            return
        if path == "/api/workspaces/rename":
            self._json(self.state.workspaces.rename(str(payload.get("workspaceId") or ""), str(payload.get("name") or "")))
            return
        if path == "/api/workspaces/activate":
            result = self.state.workspaces.select_for_next_start(str(payload.get("workspaceId") or ""))
            self._json(result)
            if result.get("restartRequired") and bool(payload.get("restart", True)):
                self.state.shutdown_event.set()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if path == "/api/workspaces/delete":
            self._json(self.state.workspaces.delete(str(payload.get("workspaceId") or "")))
            return
        if path == "/api/settings":
            self._json(self.state.settings.save(payload))
            return
        if path == "/api/config/snapshot-root":
            raw = str(payload.get("path") or "").strip()
            if not raw:
                raise ValueError("No folder path was provided.")
            with self.state.database.write_guard() if authority is not None else nullcontext():
                root = write_snapshot_root(raw)
            self.state.watcher.trigger()
            self._json({"ok": True, "path": str(root)})
            return
        if path == "/api/config/pick-folder":
            selected = self._pick_folder()
            if selected:
                with self.state.database.write_guard() if authority is not None else nullcontext():
                    root = write_snapshot_root(selected)
                self.state.watcher.trigger()
                self._json({"ok": True, "path": str(root)})
            else:
                self._json({"ok": False, "cancelled": True})
            return
        if path == "/api/import/scan":
            results = self.state.watcher.scan_once()
            self._json([result.__dict__ for result in results])
            return
        if path == "/api/shutdown":
            self._json({"ok": True})
            self.state.shutdown_event.set()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        self._json({"error": f"API endpoint not found: {self.command} {path}"}, 404)

    @staticmethod
    def _pick_folder(description: str = "Select snapshot root folder") -> str | None:
        if os.name != "nt":
            return None
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d=New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description='" + description.replace("'", "''") + "'; $d.ShowNewFolderButton=$true; "
            "if($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){"
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Write-Output $d.SelectedPath}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        return result.stdout.strip() or None

    @staticmethod
    def _pick_file(title: str, file_filter: str) -> str | None:
        if os.name != "nt":
            return None
        safe_title = title.replace("'", "''")
        safe_filter = file_filter.replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d=New-Object System.Windows.Forms.OpenFileDialog; "
            f"$d.Title='{safe_title}'; $d.Filter='{safe_filter}'; $d.Multiselect=$false; "
            "if($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){"
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Write-Output $d.FileName}"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        )
        return result.stdout.strip() or None

    def _serve_media(self, asset_id: int, kind: str) -> None:
        path, content_type = self.state.media.file_path(asset_id, kind)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, path: str) -> None:
        requested = "index.html" if path in ("/", "") else path.lstrip("/")
        candidate = (self.state.static_dir / requested).resolve()
        static_root = self.state.static_dir.resolve()
        if static_root not in candidate.parents and candidate != static_root:
            self.send_error(403)
            return
        if not candidate.is_file():
            candidate = self.state.static_dir / "index.html"
        data = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix == ".js":
            content_type = "application/javascript"
        self.send_response(200)
        self.send_header(
            "Content-Type",
            content_type + ("; charset=utf-8" if content_type.startswith("text/") or content_type == "application/javascript" else ""),
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if requested.startswith("flags/") else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

    def _presentation_payload(self, payload: Any) -> Any:
        request = urlparse(self.path)
        query = parse_qs(request.query)
        if (request.path.endswith(("/sporting-reports", "/sporting-reports/attributes"))
                and query.get("view", ["ui"])[0] == "snapshot"):
            # The snapshot view has already resolved policy. Its error payloads
            # can also be sent without reading or migrating presentation settings.
            return payload
        movement = re.fullmatch(r"/api/snapshots/\d+/(loans|transfers)", request.path)
        source_summary = None
        if movement and isinstance(payload, dict) and isinstance(payload.get("summary"), dict):
            source_summary = dict(payload.get("sourceSummary", payload["summary"]))
        career_id = None
        career_match = re.search(r"/api/careers/(\d+)", self.path)
        if career_match:
            career_id = int(career_match.group(1))
        else:
            snapshot_match = re.search(r"/api/snapshots/(\d+)", self.path)
            if snapshot_match:
                with self.state.database.connect() as conn:
                    row = conn.execute("SELECT career_id FROM snapshots WHERE id=?", (int(snapshot_match.group(1)),)).fetchone()
                    career_id = int(row["career_id"]) if row else None
        snapshot_id = None
        snapshot_match = re.search(r"/api/snapshots/(\d+)", self.path)
        if snapshot_match:
            snapshot_id = int(snapshot_match.group(1))
        else:
            snapshot_id = as_int((query.get("snapshot_id") or query.get("snapshotId") or [None])[0])
        payload = self.state.club_names.apply_payload(payload, career_id)
        payload = self.state.settings.apply_payload(payload, career_id=career_id, snapshot_id=snapshot_id)
        if source_summary is not None:
            # Filtering mutates lists in place. Keep source counts separate from
            # the presentation counts; visibility never changes imported facts.
            if movement.group(1) == "loans":
                payload["summary"] = loan_event_summary(payload)
            else:
                payload["summary"] = transfer_event_summary(payload, source_summary["hasComparisonBasis"])
            payload["sourceSummary"] = source_summary
            payload["summaryScope"] = "visible_records"
        return payload

    def _sports_source_binding(self):
        database = self.state.database
        return SourceBinding.capture(getattr(database, "registry", None), getattr(database, "generation", None),
                                     database.path)

    @staticmethod
    def _typed_sporting_arguments(query, fields, *, integers=(), booleans=()):
        scope = {"season_index", "snapshot_id"}
        if not scope <= query.keys() <= scope.union(fields):
            raise ValueError("invalid_arguments")
        result = {}
        for key, values in query.items():
            if len(values) != 1 or not 1 <= len(values[0]) <= 128:
                raise ValueError("invalid_arguments")
            value = values[0]
            if key in scope or key in integers:
                if not re.fullmatch(r"[0-9]{1,16}", value):
                    raise ValueError("invalid_arguments")
                value = int(value)
                if not (0 if key in {"season_index", "target_season", "offset", "minimum_potential"}
                        else 1) <= value <= 2**53 - 1:
                    raise ValueError("invalid_arguments")
            elif key in booleans:
                if value not in {"true", "false"}:
                    raise ValueError("invalid_arguments")
                value = value == "true"
            result[key] = value
        return result

    @contextmanager
    def _typed_sporting_cut(self, career, season, snapshot):
        if self.remote_request:
            raise ValueError("scope_denied")
        self._require_raw_sporting_presentation(career)
        with closing(open_logical_read(self.state.database.path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN")
            cut = conn.execute("SELECT * FROM snapshots WHERE career_id=? AND season_index=? AND id=?",
                               (career, season, snapshot)).fetchone()
            if cut is None:
                raise ValueError("cut_unavailable")
            yield conn, cut

    def _typed_sporting_page(self, career, query, fields, reader, *, integers=(), booleans=(), required=(), enums=None):
        from .sporting_query_facts import QueryError

        page_fields = {"limit", "offset"}
        args = self._typed_sporting_arguments(query, page_fields.union(fields),
                                             integers=page_fields.union(integers), booleans=booleans)
        season, snapshot = args.pop("season_index"), args.pop("snapshot_id")
        size, offset = args.pop("limit", 20), args.pop("offset", 0)
        if (size > 50 or offset > 5_000 or not set(required) <= args.keys()
                or any(key in args and args[key] not in allowed for key, allowed in (enums or {}).items())):
            raise ValueError("invalid_arguments")
        with self._typed_sporting_cut(career, season, snapshot) as (conn, cut):
            try:
                rows, quality, warnings = reader(conn, cut, args, offset, size)
            except QueryError as exc:
                raise ValueError(str(exc)) from None
        next_offset = offset + size if len(rows) > size else None
        if next_offset is not None and next_offset > 5_000:
            warnings = [*warnings, "pagination_offset_limit_reached"]
            next_offset = None
        self._json({"items": rows[:size], "quality": quality, "warnings": warnings, "next_offset": next_offset},
                   apply_presentation=False)

    def _require_raw_sporting_presentation(self, career_id):
        # Decide before reading selectable rows so rejection is independent of filters.
        with self.state.database.read_only():
            preferences = self.state.settings.get(migrate=False)
            aliases = self.state.club_names.mapping(career_id)
        if preferences["hideWomensFootball"] or aliases:
            raise ValueError("The snapshot view requires matching presentation and visibility.")

    def _record_sporting_read(self, conn, binding, career, season, snapshot, *, policy=None, data=None):
        identity = public_identity(conn, binding=binding, career=career, season=season, snapshot=snapshot,
                                   profile=None, policy=policy, build=runtime_build())
        if identity["scope"] is not None:
            identity["data"] = data
        self._pending_sports_read = (identity, binding)

    def _send_sports_read_header(self, status):
        pending = getattr(self, "_pending_sports_read", None)
        self._pending_sports_read = None
        if pending is None or not 200 <= status < 300:
            return
        identity, binding = pending
        if identity["build"] != runtime_build():
            identity.update(build=None, data=None)
        if binding is not None and not binding.current():
            identity.update(scope=None, data=None)
        self.send_header(SPORTS_READ_HEADER, json.dumps(identity, separators=(",", ":")))

    def _json(self, payload: Any, status: int | HTTPStatus = 200, *, apply_presentation: bool = True) -> None:
        if apply_presentation:
            payload = self._presentation_payload(payload)
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._send_sports_read_header(status)
        self.end_headers()
        self.wfile.write(data)


class AtlasHttpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], state: AppState):
        super().__init__(address, ApiHandler)
        self.state = state
        self._atlas_serve_started = threading.Event()
        self._atlas_serve_finished = threading.Event()
        self._atlas_shutdown_requested = threading.Event()
        self._department = None
        self._department_lock = threading.Lock()

    def intelligence_service(self):
        with self._department_lock:
            if self._department is None:
                from .intelligence import configured
                self._department = configured(self.state.database)
            return self._department

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        # A few lightweight contract tests can finish before their freshly spawned
        # server thread is scheduled. Remember an early shutdown request so such a
        # thread exits immediately instead of entering an orphaned serve loop.
        self._atlas_serve_started.set()
        if self._atlas_shutdown_requested.is_set():
            self._atlas_serve_finished.set()
            return
        try:
            super().serve_forever(poll_interval=poll_interval)
        finally:
            self._atlas_serve_finished.set()

    def shutdown(self) -> None:
        self._atlas_shutdown_requested.set()
        if self._department is not None:
            self._department.close()
        if not self._atlas_serve_started.wait(timeout=1.0):
            return
        if self._atlas_serve_finished.is_set():
            return

        # ``socketserver.BaseServer.shutdown`` waits without a timeout. A bounded
        # wait keeps application shutdown and short-lived integration tests from
        # deadlocking if the serve loop is still starting or has failed unusually.
        setattr(self, "_BaseServer__shutdown_request", True)
        stopped = getattr(self, "_BaseServer__is_shut_down", None)
        if stopped is not None:
            stopped.wait(timeout=5.0)
