"""Record the CU-03 controls in the existing ARGILA H generation."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from subprocess import TimeoutExpired
from threading import Event
from time import monotonic

from atlas.commission import get_commission
from atlas.db import open_logical_read
from atlas.intelligence import DEFAULT_TIMEOUT, encode
from atlas.intelligence_context import Cut, EditionContext, VERSION, instant
from atlas.intelligence_engine import EngineError, build_prompt, execute, local_models
from atlas.intelligence_products import _Products, collect_products
from atlas.player_attribute_reports import build_attribute_report
from atlas.server_utils import latest_snapshot
from scripts.atlas_sports_knowledge import ReadOnlyAuthority, SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools


class ClosedAuthority(ReadOnlyAuthority):
    """Use only with Atlas stopped and no writer accessing this workspace."""

    def _connect(self, *, read_only=False):
        if not read_only:
            return super()._connect(read_only=False)
        closed_file(self.registry)
        return sqlite3.connect(self.registry.as_uri() + "?mode=ro&immutable=1", uri=True)


def closed_file(path):
    if any(path.with_name(path.name + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("closed_database_required")
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


class QualificationCatalog(SportsKnowledge):
    """Use the Evolution readers and receipts in the same read transaction as the native control."""

    def __init__(self, legacy, authority, connection):
        super().__init__(legacy, authority=authority)
        self.connection = connection
        self.read_witness = [self.session, connection.execute("PRAGMA data_version").fetchone()[0]]

    def call(self, name, args, cancelled):
        return self._page(name, args, self.connection, self.read_witness)


def inspect_cut(catalog, scope, event, *, native=False, historical_controls=True):
    started = monotonic()
    packet = _Products(catalog, scope, event)
    packet.read("contexto", "get_career_context")
    sid = scope["snapshot_id"]
    conn = catalog.connection
    row = catalog.legacy._scope(conn, scope)
    row["imported_at"] = conn.execute("SELECT imported_at FROM snapshots WHERE id=?", (sid,)).fetchone()[0]
    cut = Cut.read(scope["workspace"], row, packet.revision)
    commission = get_commission(conn, cut.career_id, sid, _persist=False) if native else None
    packet.read("cadastro", "get_current_squad")
    packet.read("base", "get_youth_squad")
    attrs_control = None
    if historical_controls:
        attrs = build_attribute_report(conn, cut.career_id, cut.season_index, sid, month="2026-08", search="Allen")
        attrs_control = {key: attrs[key] for key in ("version", "snapshotId", "snapshotCareerDate", "period", "playerCount")}
        attrs_control["players"] = [{key: player[key] for key in ("playerEaId", "name", "status", "identity",
                                                                 "currentRecorded", "lastObserved")}
                                    | {"months": [{"month": month["month"], "state": month["state"]}
                                                  for month in player["months"]]} for player in attrs["players"]]
        packet.read("calendario", "list_matches", team_id=cut.club, from_date="2026-08-01", through_date="2026-09-30")
    availability = {}
    baseline_context = None
    if native:
        season_start = conn.execute("""SELECT MIN(career_date) FROM snapshots
            WHERE career_id=? AND season_index=? AND managed_team_ea_id=? AND (import_sequence,id)<=(?,?)""",
            (cut.career_id, cut.season_index, cut.club, *cut.order)).fetchone()[0]
        baseline_context = EditionContext(cut, season_start, cut.career_date, (f"team:{cut.club}",)).record()
        for case, fid in ((("oxford", 482538), ("stoke", 468193)) if historical_controls else ()):
            packet.read(case, "get_match_details", fixture_id=fid)
            packet.read(case + "_matchstats", "get_match_statistics", fixture_id=fid, section="report")
            players = next(ref for ref in packet.evidence[case + "_matchstats"]["provenance"]
                           if ref["item_id"] == "match_players")
            export = players["source"]["export"]
            imported_at = conn.execute("SELECT imported_at FROM match_stat_exports WHERE id=?",
                                       (export["export_id"],)).fetchone()[0]
            availability[case] = {"export": export, "imported_at": imported_at,
                                  "imported_by_snapshot": instant(imported_at) <= instant(cut.imported_at)}
        packet.read("tatica", "get_current_squad", section="tactics")
        fixed = {agent: collect_products(catalog, scope, {"agent": agent}, event)
                 for agent in ("commission", "director")}
        fixed_rows = fixed["commission"]["evidence"]["comissao"]["items"]
        native_players = {str(p["player_ea_id"]): p for p in commission["players"]}
        shared = {}
        for item in fixed_rows:
            player = native_players[item["item_id"]]
            projected = player | {"sample": player["sample"]["label"]}
            shared[item["item_id"]] = all(projected[field] == value for field, value in item["value"].items())
        if not shared or not all(shared.values()):
            raise ValueError("native_comparison_mismatch")
    else:
        fixed, shared = {}, {}
    return cut, {"sources": packet.evidence, "native": commission, "august_attributes_allen": attrs_control,
                 "fixed_packets": fixed, "match_export_availability": availability,
                 "baseline_context": baseline_context, "query_witness": catalog.read_witness,
                 "shared_commission_rows": shared, "seconds": round(monotonic() - started, 3)}


def by_fixture(run, fixture_id):
    return next(item for item in run["sources"]["calendario"]["items"] if item["item_id"] == str(fixture_id))


def qualify(args):
    registry_only = not (args.authority / "authority.sqlite3-wal").exists()
    authority = (ClosedAuthority if args.closed or registry_only else ReadOnlyAuthority)(args.authority)
    before = closed_file(authority.registry) if isinstance(authority, ClosedAuthority) else None
    # Keep the registry open during the read, including its WAL when Atlas is running.
    with closing(authority._connect(read_only=True)) as registry:
        generation = authority._current(registry)
        return qualify_generation(args, authority, registry, generation, before)


def qualify_generation(args, authority, registry, generation, registry_before):
    workspace = authority.workspace_id()
    if generation.format != "H":
        raise ValueError("layout_h_required")
    files = (authority.registry, generation.path)
    before = [closed_file(path) for path in files] if args.closed else None
    event = Event()
    reads = {}
    cuts = {}
    with closing(open_logical_read(generation.path, immutable=args.closed)) as conn:
        conn.row_factory = sqlite3.Row
        deadline = monotonic() + 60
        conn.set_progress_handler(lambda: event.is_set() or monotonic() > deadline, 2000)
        conn.execute("BEGIN")
        if args.current:
            head = latest_snapshot(conn, 1)
            if head is None:
                raise ValueError("cut_unavailable")
            sid, season = head["id"], head["season_index"]
            selected = [(sid, season, True)]
        else:
            sid = 184
            selected = [(137, 2, True), (184, 2, False)]
        legacy = SportsTools(generation.path, workspace, 1, sid, immutable=args.closed)
        with closing(QualificationCatalog(legacy, authority, conn)) as catalog:
            if catalog.published != generation:
                raise ValueError("generation_changed")
            for sid, season, native in selected:
                scope = dict(workspace=workspace, career_id=1, season_index=season, snapshot_id=sid)
                cuts[sid], reads[sid] = inspect_cut(catalog, scope, event, native=native,
                                                    historical_controls=not args.current)
            if authority._current(registry) != generation:
                raise ValueError("generation_changed")
            if registry_before is not None and closed_file(authority.registry) != registry_before:
                raise ValueError("generation_changed")
    if args.closed and [closed_file(path) for path in files] != before:
        raise ValueError("generation_changed")
    report = {"method": VERSION, "base_revision": args.revision, "epoch": generation.epoch, "cuts": reads}
    if args.current:
        report["context"] = reads[sid]["baseline_context"]
        report["inference"] = infer_fixed(args, scope, reads[sid]["fixed_packets"]["commission"], event)
        return report
    original, later = cuts[137], cuts[184]
    context = EditionContext(original, "2026-08-01", original.career_date,
                             (f"team:{original.club}", "fixture:468193", "fixture:489844", "fixture:482538"),
                             "retrospective", decision_date=original.career_date, known_at=original.imported_at,
                             outcome=later, cut_evidence="substitute: ARGILA H, Oxford and Stoke results in snapshot 137")
    calendar, result = (by_fixture(reads[sid], 489844) for sid in (137, 184))
    checks = {
        "january_source_for_august": context.refusal(later, kind="report", event_date="2026-08-29",
                                                    available_at=later.imported_at, side="original"),
        "schedule": context.refusal(original, kind="schedule", event_date=calendar["value"]["date"],
                                    available_at=original.imported_at, entity="fixture:489844", side="original"),
        "later_score_in_original": context.refusal(later, kind="result", event_date=result["value"]["date"],
                                                  available_at=later.imported_at, side="original"),
        "score_in_outcome": context.refusal(later, kind="result", event_date=result["value"]["date"],
                                           available_at=later.imported_at, side="outcome"),
    }
    if (checks != {"january_source_for_august": "later_source_cut", "schedule": None,
                   "later_score_in_original": "later_source_cut", "score_in_outcome": None}
            or calendar["value"]["fixture_state"] != "scheduled"
            or any(calendar["value"][key] is not None for key in ("home_score", "away_score"))
            or result["value"]["fixture_state"] != "completed"):
        raise ValueError("temporal_control_mismatch")
    if (reads[137]["august_attributes_allen"]["playerCount"] != 0
            or not any(player["playerEaId"] == 248328 and player["status"] == "professional"
                       for player in reads[184]["august_attributes_allen"]["players"])):
        raise ValueError("august_registration_control_mismatch")
    scope = dict(workspace=workspace, career_id=1, season_index=2, snapshot_id=137)
    return report | {"original_reproduction": "blocked_original_cut_unproven",
                     "context": context.record(), "controls": checks,
                     "inference": infer_fixed(args, scope, reads[137]["fixed_packets"]["commission"], event)}


def infer_fixed(args, scope, packet, event):
    inference = {"status": "not_requested"}
    if args.opencode:
        started = monotonic()
        request = dict(agent="commission", model=args.model)
        digest = local_models().get(args.model)
        prompt_bytes = len(build_prompt(scope, request, packet, []).encode("utf-8"))
        try:
            result = execute(None, scope, request, packet, [], event, executable=args.opencode,
                             port=11434, timeout=args.timeout)
            inference = {"status": "completed", "result": result}
        except EngineError as exc:
            inference = {"status": "rejected" if exc.rejected else "failed", "error": str(exc),
                         "candidate": exc.rejected, "telemetry": exc.telemetry}
        except TimeoutExpired:
            inference = {"status": "timeout"}
        inference.update(model=args.model, installed_model_digest=digest, prompt_bytes=prompt_bytes,
                         timeout_seconds=args.timeout, seconds=round(monotonic() - started, 3))
    return inference


def replay(args):
    capture = json.loads(args.from_capture.read_bytes())
    cut = capture["context"]["cut"]
    scope = {key: cut[key] for key in ("workspace", "career_id", "season_index", "snapshot_id")}
    packet = capture["cuts"][str(cut["snapshot_id"])]["fixed_packets"]["commission"]
    evidence_context = packet["evidence"]["contexto"]["context"]
    if any(evidence_context.get(key) != value for key, value in
           (scope | {"data_revision": cut["data_revision"]}).items()):
        raise ValueError("capture_context_mismatch")
    return {"method": VERSION, "source": args.from_capture.name, "context": capture["context"],
            "inference": infer_fixed(args, scope, packet, Event())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--authority", type=Path)
    source.add_argument("--from-capture", type=Path, help="Use a saved packet without opening the sports database.")
    parser.add_argument("--closed", action="store_true", help="Atlas and all writers must be stopped.")
    parser.add_argument("--output", type=Path, required=True, help="New file outside the Atlas workspace data.")
    parser.add_argument("--revision", help="Source Git revision and local changes, if any.")
    parser.add_argument("--opencode", type=Path)
    parser.add_argument("--model", default="gpt-oss:20b")
    parser.add_argument("--current", action="store_true", help="Use the Atlas's current cut for ARGILA.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="Local inference budget in seconds.")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Timeout must be positive.")
    if args.authority:
        if not args.revision:
            parser.error("--revision is required when collecting from H.")
        if args.output.resolve().is_relative_to(args.authority.resolve()):
            parser.error("Output must be separate from the workspace data.")
    elif not args.opencode or args.closed or args.current or args.revision:
        parser.error("--from-capture requires --opencode and uses the saved scope and revision.")
    if args.output.exists():
        parser.error("Output already exists.")
    report = replay(args) if args.from_capture else qualify(args)
    with args.output.open("x", encoding="utf-8") as output:
        output.write(encode(report) + "\n")
