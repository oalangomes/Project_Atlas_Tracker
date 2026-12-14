"""Read-only Atlas Sports MCP for one operator-selected SQLite source and career."""
from __future__ import annotations

import argparse
import base64
from contextlib import closing
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import sys
from threading import Event, Lock, Thread
import time

from atlas.match_stats import DETAILED_MODEL_ID, detailed_match_teams, linked_match_export
from atlas.metric_evidence import EVIDENCE_VERSION, snapshot_fixture_evidence
from atlas.player_identity import player_identities


VERSIONS = ("2025-11-25", "2025-06-18")
MAX_LINE = 64 * 1024
MAX_RESPONSE = 60 * 1024
MAX_ITEMS = 50
POSITIVE = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}
SEASON = {**POSITIVE, "minimum": 0}
TEXT = {"type": "string", "minLength": 1, "maxLength": 128}
SCOPED = {"workspace": TEXT, "career_id": POSITIVE, "season_index": SEASON, "snapshot_id": POSITIVE}
PAGE = {"limit": {**POSITIVE, "maximum": MAX_ITEMS}, "cursor": {**TEXT, "maxLength": 512}}
SUBJECT = {"match_stats": "fixture_id", "player_progress": "player_id"}
DESCRIPTIONS = {
    "career_context": "Read the authorized sporting context at a cut.",
    "data_coverage": "List MatchStats coverage of completed managed fixtures in the full snapshot.",
    "match_stats": "Read the selected fixture result and bounded team indicators.",
    "player_progress": "Read overall and potential for the incarnation known at the selected cut.",
    "recent_form": "List dated completed managed fixtures at the cut, newest first, with observed results and fixture IDs.",
    "verify_evidence": "Verify a previously returned evidence reference in the requested cut.",
}
REFERENCE = {"tool": {"type": "string", "enum": list(DESCRIPTIONS)[:-1]},
             "subject_id": {**POSITIVE, "minimum": 0}, "item_id": TEXT, "sha256": {**TEXT, "maxLength": 64}}


def object_schema(properties, required):
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(required)}


def tool_description(name):
    required = dict(SCOPED)
    if name in SUBJECT:
        required[SUBJECT[name]] = POSITIVE
    if name == "verify_evidence":
        required["reference"] = object_schema(REFERENCE, REFERENCE)
    arguments = required if name == "verify_evidence" else {**required, **PAGE}
    return {"name": name, "description": DESCRIPTIONS[name], "inputSchema": object_schema(arguments, required),
            "annotations": {"readOnlyHint": True, "destructiveHint": False}}


class ToolError(Exception):
    pass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def validate(value, schema):
    kind = schema["type"]
    if kind == "integer":
        valid = type(value) is int and schema["minimum"] <= value <= schema["maximum"]
    elif kind == "string":
        valid = (isinstance(value, str) and (value in schema["enum"] if "enum" in schema else
                                            schema["minLength"] <= len(value) <= schema["maxLength"]))
    else:
        properties = schema["properties"]
        valid = (isinstance(value, dict) and set(schema["required"]) <= value.keys() <= properties.keys()
                 and all(validate(item, properties[key]) for key, item in value.items()))
    return valid


def _read_authorizer(action, arg1, arg2, database, caller):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and arg2 != "load_extension":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def open_read(database, cancelled, *, immutable=False):
    options = "?mode=ro&immutable=1" if immutable else "?mode=ro"
    conn = sqlite3.connect(database.as_uri() + options, uri=True, timeout=1)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_read_authorizer)
        deadline = time.monotonic() + 20
        conn.set_progress_handler(lambda: cancelled.is_set() or time.monotonic() > deadline, 2000)
        conn.execute("BEGIN")
    except BaseException:
        conn.close()
        raise
    return conn


def item(item_id, value, *, origin, metric, version, identity=None, unit=None, denominator=None,
         coverage="available", source=None, kind="observed"):
    return {"item_id": item_id, "value": value, "temporal_identity": identity, "origin": origin,
            "evidence_kind": kind, "coverage": coverage, "unit": unit, "denominator": denominator,
            "metric_id": metric, "metric_version": version, "source": source}


class SportsTools:
    def __init__(self, database, workspace, career, through_snapshot, *, immutable=False):
        self.database = database.resolve(strict=True)
        self.workspace = workspace
        self.career = career
        self.through_snapshot = through_snapshot
        self.immutable = immutable
        self.cursor_key = secrets.token_bytes(32)
        self._check_immutable()

    def _check_immutable(self):
        if self.immutable:
            for suffix in ("-wal", "-journal"):
                sidecar = Path(str(self.database) + suffix)
                if sidecar.exists() and sidecar.stat().st_size:
                    raise ToolError("copy_not_checkpointed")

    def _scope(self, conn, args):
        if (args["workspace"], args["career_id"]) != (self.workspace, self.career):
            raise ToolError("scope_denied")
        bound = conn.execute("SELECT import_sequence,id FROM snapshots WHERE id=? AND career_id=?",
                             (self.through_snapshot, self.career)).fetchone()
        snap = conn.execute("""SELECT id,career_id,season_index,career_date,import_sequence,content_hash,
                external_snapshot_id,managed_team_ea_id,managed_team_name,managed_completed_fixture_count
            FROM snapshots WHERE id=? AND career_id=? AND season_index=?""",
            (args["snapshot_id"], self.career, args["season_index"])).fetchone()
        if snap is None or bound is None or (snap["import_sequence"], snap["id"]) > tuple(bound):
            raise ToolError("cut_unavailable")
        return dict(snap)

    @staticmethod
    def _hub(conn, snapshot):
        supports_totals = conn.execute("""SELECT 1 FROM sqlite_master
            WHERE type='view' AND name='current_hub_season_stats'""").fetchone() is not None
        totals = conn.execute("""SELECT h.capture_id,b.content_hash FROM current_hub_season_stats h
            JOIN hub_season_stat_batches b USING(capture_id) WHERE h.snapshot_id=?""",
                              (snapshot,)).fetchone() if supports_totals else None
        results = [tuple(row) for row in conn.execute("""SELECT h.capture_id,h.fixture_id,h.home_score,h.away_score,
                h.home_penalties,h.away_penalties FROM hub_match_results h JOIN current_fixture_observations f
            USING(snapshot_id,fixture_id) WHERE h.snapshot_id=? AND f.result_source='fc26_hub'
            ORDER BY h.fixture_id""", (snapshot,))]
        return {"totals_supported": supports_totals, "totals_revision": dict(totals) if totals else None,
                "result_revisions": results}

    @staticmethod
    def _snapshot_ref(cut):
        return {"kind": "snapshot", "snapshot_id": cut["id"], "content_sha256": cut["content_hash"]}

    def _context(self, conn, cut):
        keys = ("career_date", "managed_team_ea_id", "managed_team_name", "managed_completed_fixture_count")
        return [item("context", {key: cut[key] for key in keys}, origin="snapshot", metric="career.context",
                     version=1, source=self._snapshot_ref(cut))], []

    def _coverage(self, conn, cut):
        scoped_fixture_ids = {row[0] for row in conn.execute("""
            SELECT f.id FROM fixtures f JOIN fixture_observations o ON o.fixture_id=f.id
            WHERE f.career_id=? AND o.snapshot_id=?
            """, (cut["career_id"], cut["id"]))}
        values = []
        for row in snapshot_fixture_evidence(conn, cut):
            if row["fixtureId"] not in scoped_fixture_ids:
                continue
            key = str(row["fixtureId"])
            evidence = row["evidence"]
            export = evidence["source"]
            proof = self._export_ref(conn, export["exportId"]) if export["exportId"] is not None else self._snapshot_ref(cut)
            values.append(item(key, {"fixture_id": row["fixtureId"], "date": row["date"], "reason": evidence["reason"]},
                               origin="coverage_audit", metric="matchstats.coverage", version=EVIDENCE_VERSION,
                               identity={"fixture_id": row["fixtureId"]}, coverage=evidence["state"], source=proof,
                               kind="derived", unit="fixture", denominator={"fixtures": 1}))
        return values, ["Denominator: completed managed fixtures in the immutable snapshot. Live Hub fixtures are excluded."]

    @staticmethod
    def _export_ref(conn, export_id):
        proof = conn.execute("""SELECT id,snapshot_id,pipeline_capture_id,content_hash,linkage_method
            FROM match_stat_exports WHERE id=?""", (export_id,)).fetchone()
        return {"kind": "match_export", **dict(proof)}

    def _result_item(self, cut, observation, *, item_id):
        score = dict(observation)
        fixture_id = score.pop("fixture_id")
        capture = score.pop("hub_capture_id")
        from_hub = score.pop("result_source") == "fc26_hub"
        # Keep penalties from the same provenance as the result. The calendar
        # view may coalesce missing Hub shootout scores from the snapshot.
        hub_penalties = (score.pop("hub_home_penalties"), score.pop("hub_away_penalties"))
        origin = "fc26_hub" if from_hub else "snapshot"
        proof = self._snapshot_ref(cut)
        if from_hub:
            score["home_penalties"], score["away_penalties"] = hub_penalties
            proof = {"kind": "hub_result", "snapshot_id": cut["id"], "fixture_id": fixture_id, "capture_id": capture}
        complete = score["is_completed"] == 1 and score["home_score"] is not None and score["away_score"] is not None
        if not complete:
            for field in ("home_score", "away_score", "home_penalties", "away_penalties"):
                score[field] = None
        return item(item_id, score, origin=origin, metric="fixture.result", version=1, unit="goal",
                    denominator={"fixtures": 1}, identity={"fixture_id": fixture_id},
                    coverage="available" if complete else "absent", source=proof)

    @staticmethod
    def _fixture_results(conn, cut, fixture_id=None):
        query = """SELECT o.fixture_id,o.date,o.is_completed,o.home_score,o.away_score,o.home_penalties,
                          o.away_penalties,o.result_source,o.home_team_name,o.away_team_name,
                          h.capture_id hub_capture_id,h.home_penalties hub_home_penalties,
                          h.away_penalties hub_away_penalties
                   FROM current_fixture_observations o
                   JOIN fixtures f ON f.id=o.fixture_id AND f.career_id=?
                   LEFT JOIN hub_match_results h USING(snapshot_id,fixture_id)
                   WHERE o.snapshot_id=?"""
        params = (cut["career_id"], cut["id"])
        if fixture_id is not None:
            return conn.execute(query + " AND o.fixture_id=?", (*params, fixture_id))
        return conn.execute(query + """ AND o.managed_team_involved=1 AND o.is_completed=1
                                      AND o.date>'' AND o.date<=?
                                      ORDER BY o.date DESC,o.time DESC,o.fixture_id DESC""",
                            (*params, cut["career_date"]))

    def _recent_form(self, conn, cut):
        values = [self._result_item(cut, row, item_id=str(row["fixture_id"]))
                  for row in self._fixture_results(conn, cut)]
        return values, ["Dated managed fixtures marked complete at the selected cut. "
                        "Rows can lack a verified score. No rates, trends or minimum sample size are inferred."]

    def _match(self, conn, cut, fixture_id):
        observation = self._fixture_results(conn, cut, fixture_id).fetchone()
        if observation is None:
            raise ToolError("fixture_unavailable")
        result = self._result_item(cut, observation, item_id="result")
        rows = [result]
        from_hub = result["origin"] == "fc26_hub"
        capture = observation["hub_capture_id"] if from_hub else None
        if result["coverage"] != "available":
            return rows, ["No MatchStats evidence eligible at this cut."]
        export = linked_match_export(conn, fixture_id, career_id=cut["career_id"], season_index=cut["season_index"],
                                     as_of_import_sequence=cut["import_sequence"], include_partial_recovery=True,
                                     confirmed_only=not from_hub, hub_capture_id=capture)
        if export is None:
            return rows, ["No MatchStats evidence eligible at this cut."]
        # Exports and their source snapshots carry independent foreign keys.
        # A malformed historical link must never expose another career's rows.
        source = conn.execute("SELECT career_id FROM snapshots WHERE id=?", (export["snapshot_id"],)).fetchone()
        if source is None or source["career_id"] != cut["career_id"]:
            return rows, ["MatchStats source is outside the authorized career."]
        proof = self._export_ref(conn, export["id"])
        partial = export["export_status"] == "partial_save_recovery"
        teams = detailed_match_teams(conn, export["id"], partial_recovery=partial)
        if not teams:
            return rows, ["MatchStats evidence has no complete pair of team rows."]
        metrics = (("shots", "shot"), ("passes", "pass"), ("xg", "expected_goal")) if partial else (
            ("shots", "shot"), ("passes", "pass"), ("npk_expected_goals", "expected_goal"))
        for team in teams:
            identity = {"fixture_id": fixture_id, "team_id": team["teamEaId"]}
            for field, unit in metrics:
                value = team["stats"].get(field)
                rows.append(item(f"{team['teamIndex']}:{field}", value,
                                 origin="fc26_save_mxif" if partial else "fc26_matchstats",
                                 metric=f"team.{field}", version=DETAILED_MODEL_ID, identity=identity,
                                 unit=unit, denominator={"fixtures": 1},
                                 coverage="absent" if value is None else "partial" if partial else "available",
                                 source=proof))
        return rows, ["Partial career-file recovery is excluded from complete MatchStats aggregates."] if partial else []

    def _progress(self, conn, cut, player):
        identity = player_identities(conn, cut, [player]).get(player)
        if identity is None:
            return [], ["Player not observed at or before the selected cut."]
        rows = conn.execute("""SELECT s.id,s.career_date,s.content_hash,p.overall,p.potential
            FROM snapshots s JOIN player_states p ON p.snapshot_id=s.id AND p.ea_player_id=?
            WHERE s.career_id=? AND s.season_index=? AND (s.import_sequence,s.id)<=(?,?)
            ORDER BY s.import_sequence,s.id""",
            (player, cut["career_id"], cut["season_index"], cut["import_sequence"], cut["id"]))
        values = [item(str(snap), {"career_date": date, "overall": overall, "potential": potential},
                       origin="snapshot", metric="player.rating_progress", version=1, identity=identity.public(),
                       unit="rating_point", coverage="available" if overall is not None or potential is not None else "absent",
                       source={"kind": "snapshot", "snapshot_id": snap, "content_sha256": proof})
                  for snap, date, proof, overall, potential in rows if identity.includes(snap)]
        return values, ["Identity uses observed names, birthdates and nationalities. Observationally identical incarnations cannot be separated."]

    def _items(self, conn, cut, name, subject):
        if name == "career_context":
            return self._context(conn, cut)
        if name == "data_coverage":
            return self._coverage(conn, cut)
        if name == "match_stats":
            return self._match(conn, cut, subject)
        if name == "recent_form":
            return self._recent_form(conn, cut)
        return self._progress(conn, cut, subject)

    def _cursor(self, query, revision, offset):
        payload = encode([query, revision, offset])
        signature = hmac.digest(self.cursor_key, payload, "sha256")
        return base64.urlsafe_b64encode(signature + payload).decode()

    def _offset(self, token, query, revision):
        try:
            decoded = base64.b64decode(token, altchars=b"-_", validate=True)
            signature, payload = decoded[:32], decoded[32:]
            if not hmac.compare_digest(signature, hmac.digest(self.cursor_key, payload, "sha256")):
                raise ValueError
            saved_query, saved_revision, offset = json.loads(payload)
            if saved_query != query or type(offset) is not int or offset < 1:
                raise ValueError
        except (ValueError, TypeError, UnicodeError):
            raise ToolError("invalid_cursor") from None
        if saved_revision != revision:
            raise ToolError("revision_changed")
        return offset

    @staticmethod
    def _proof(name, subject, scope, row):
        return {"tool": name, "subject_id": subject, "item_id": row["item_id"], "sha256": digest([scope, row])}

    def call(self, name, args, cancelled):
        if cancelled.is_set():
            raise ToolError("cancelled")
        if name not in DESCRIPTIONS or not validate(args, tool_description(name)["inputSchema"]):
            raise ToolError("invalid_arguments")
        self._check_immutable()
        with closing(open_read(self.database, cancelled, immutable=self.immutable)) as conn:
            cut = self._scope(conn, args)
            scope = {**{key: args[key] for key in SCOPED}, "import_sequence": cut["import_sequence"]}
            reference = args.get("reference")
            lookup = reference["tool"] if reference else name
            subject = reference["subject_id"] if reference else args.get(SUBJECT.get(name), 0)
            if (lookup in SUBJECT) != (subject > 0):
                raise ToolError("invalid_reference")
            items, limits = self._items(conn, cut, lookup, subject)
            hub = self._hub(conn, cut["id"])
            if not hub["totals_supported"]:
                limits.append("This copy predates the Hub season-totals view.")
            revision = digest([cut["content_hash"], hub, items])
        if cancelled.is_set():
            raise ToolError("cancelled")
        result = {"scope": scope, "source_revision": revision, "items": [], "item_count": len(items),
                  "next_cursor": None, "limitations": limits}
        if reference:
            result["verified"] = any(reference == self._proof(lookup, subject, scope, row) for row in items)
            return result
        query = digest([scope, name, subject])
        offset = self._offset(args["cursor"], query, revision) if "cursor" in args else 0
        for row in items[offset:offset + args.get("limit", 20)]:
            if cancelled.is_set():
                raise ToolError("cancelled")
            result["items"].append({**row, "evidence_refs": [self._proof(name, subject, scope, row)]})
            cursor_at = offset + len(result["items"])
            result["next_cursor"] = self._cursor(query, revision, cursor_at) if cursor_at < len(items) else None
            if len(encode(tool_result(result))) > MAX_RESPONSE:
                result["items"].pop()
                if not result["items"]:
                    raise ToolError("payload_too_large")
                result["next_cursor"] = self._cursor(query, revision, cursor_at - 1)
                break
        return result


def tool_result(value, failed=False):
    return {"structuredContent": value, "isError": failed,
            "content": [{"type": "text", "text": encode(value).decode()}]}


class Stdio:
    def __init__(self, tools, output):
        self.tools = tools
        self.output = output
        self.lock = Lock()
        self.ready = False
        self.negotiated = False
        self.pending = None

    def send(self, id_, value, *, code=None):
        reply = {"jsonrpc": "2.0", "id": id_}
        if code is None:
            reply["result"] = value
        else:
            reply["error"] = {"code": code, "message": value}
        self.output.write(encode(reply) + b"\n")
        self.output.flush()

    def run_call(self, id_, name, args, cancelled):
        try:
            result = tool_result(self.tools.call(name, args, cancelled))
        except ToolError as error:
            result = tool_result({"code": str(error)}, failed=True)
        except Exception:
            # Errors are deliberately independent of paths, SQL and input data.
            result = tool_result({"code": "source_read_failed"}, failed=True)
        with self.lock:
            self.pending = None
            if not cancelled.is_set():
                self.send(id_, result)

    def message(self, msg):
        with self.lock:
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
                self.send(None, "Invalid Request", code=-32600)
                return
            method, id_, params = msg["method"], msg.get("id"), msg.get("params", {})
            if "id" not in msg:
                if method == "notifications/initialized" and self.negotiated:
                    self.ready = True
                if method == "notifications/cancelled" and isinstance(params, dict) and self.pending:
                    current, cancellation, _ = self.pending
                    target = params.get("requestId")
                    if type(current) is type(target) and current == target:
                        cancellation.set()
                return
            if type(id_) is not int and (not isinstance(id_, str) or len(id_) > 128):
                self.send(None, "Invalid Request ID", code=-32600)
                return
            if not isinstance(params, dict):
                self.send(id_, "Invalid params", code=-32602)
            elif method == "initialize" and not self.negotiated:
                requested = params.get("protocolVersion")
                if not isinstance(requested, str):
                    self.send(id_, "Invalid protocol version", code=-32602)
                    return
                self.negotiated = True
                self.send(id_, {"protocolVersion": requested if requested in VERSIONS else VERSIONS[0],
                                 "capabilities": {"tools": {}},
                                 "serverInfo": {"name": "atlas-sports-mcp", "version": "1.0.0"}})
            elif method == "ping":
                self.send(id_, {})
            elif not self.ready:
                self.send(id_, "Server not initialized", code=-32002)
            elif method == "tools/list":
                self.send(id_, {"tools": [tool_description(name) for name in DESCRIPTIONS]})
            elif method == "tools/call" and isinstance(params.get("name"), str):
                name = params["name"]
                if name not in DESCRIPTIONS or "task" in params:
                    self.send(id_, "Unsupported tool or task", code=-32602)
                elif self.pending:
                    self.send(id_, "One tool call is active", code=-32000)
                else:
                    cancellation = Event()
                    thread = Thread(target=self.run_call, args=(id_, name, params.get("arguments"), cancellation))
                    self.pending = (id_, cancellation, thread)
                    thread.start()
            else:
                self.send(id_, "Method not found", code=-32601)

    def serve(self, stream):
        try:
            while line := stream.readline(MAX_LINE + 1):
                if len(line) > MAX_LINE:
                    while line and not line.endswith(b"\n"):
                        line = stream.readline(MAX_LINE + 1)
                    with self.lock:
                        self.send(None, "Message too large", code=-32600)
                    continue
                try:
                    msg = json.loads(line)
                except (ValueError, UnicodeError, RecursionError):
                    with self.lock:
                        self.send(None, "Parse error", code=-32700)
                    continue
                self.message(msg)
        finally:
            with self.lock:
                pending = self.pending
                if pending:
                    pending[1].set()
            if pending:
                pending[2].join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--career-id", type=int, required=True)
    parser.add_argument("--through-snapshot", type=int, required=True)
    parser.add_argument("--immutable", action="store_true", help="Use only with a static checkpointed copy.")
    args = parser.parse_args()
    tools = SportsTools(args.database, args.workspace, args.career_id, args.through_snapshot,
                        immutable=args.immutable)
    Stdio(tools, sys.stdout.buffer).serve(sys.stdin.buffer)


if __name__ == "__main__":
    main()
