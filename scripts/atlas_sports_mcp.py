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

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __name__ == "__main__":
    from atlas.sports_read_identity import start_runtime

    start_runtime()

from atlas.db import open_logical_read
from atlas.match_stats import DETAILED_MODEL_ID, detailed_match_teams, detailed_player_matches, linked_match_export
from atlas.metric_evidence import EVIDENCE_VERSION, snapshot_fixture_evidence
from atlas.player_attributes import recorded_attributes
from atlas.player_identity import player_identities
from atlas.server_utils import age_on_date, parse_raw
from atlas.sporting_match_queries import fixture_results, observed_result


VERSIONS = ("2025-11-25", "2025-06-18")
MAX_LINE = 64 * 1024
MAX_RESPONSE = 60 * 1024
MAX_ITEMS = 50
POSITIVE = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}
SEASON = {**POSITIVE, "minimum": 0}
TEXT = {"type": "string", "minLength": 1, "maxLength": 128}
SCOPED = {"workspace": TEXT, "career_id": POSITIVE, "season_index": SEASON, "snapshot_id": POSITIVE}
PAGE = {"limit": {**POSITIVE, "maximum": MAX_ITEMS}, "cursor": {**TEXT, "maxLength": 512}}
SUBJECT = {"match_stats": "fixture_id", "player_progress": "player_id", "player_dossier": "player_id"}
DESCRIPTIONS = {
    "career_context": "Read the authorized sporting context at a cut.",
    "data_coverage": "List MatchStats coverage of completed managed fixtures in the full snapshot.",
    "match_stats": "Read the selected fixture result and bounded team indicators.",
    "player_progress": "Read overall and potential for the incarnation known at the selected cut.",
    "recent_form": "List dated completed managed fixtures at the cut, newest first, with observed results and fixture IDs.",
    "player_dossier": "Read one player's identity, current attributes, rating evolution endpoints and recent verified MatchStats at the selected cut.",
    "verify_evidence": "Verify a previously returned evidence reference in the requested cut.",
}
DEFAULT_TOOLS = tuple(name for name in DESCRIPTIONS if name != "player_dossier")


def object_schema(properties, required):
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(required)}


def tool_description(name, tool_names=DEFAULT_TOOLS):
    required = dict(SCOPED)
    if name in SUBJECT:
        required[SUBJECT[name]] = POSITIVE
    if name == "verify_evidence":
        reference = {"tool": {"type": "string", "enum": [tool for tool in tool_names if tool != name]},
                     "subject_id": {**POSITIVE, "minimum": 0}, "item_id": TEXT, "sha256": {**TEXT, "maxLength": 64}}
        required["reference"] = object_schema(reference, reference)
    arguments = required if name in {"verify_evidence", "player_dossier"} else {**required, **PAGE}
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
    if kind == "boolean":
        valid = type(value) is bool
    elif kind == "integer":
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
    if action == sqlite3.SQLITE_PRAGMA and arg1 == "database_list" and arg2 is None:
        return sqlite3.SQLITE_OK  # Internal source binding only. Tools accept no SQL text.
    if action == sqlite3.SQLITE_PRAGMA and arg1 == "table_info" and arg2 == "fixture_observations":
        return sqlite3.SQLITE_OK  # Commission checks the presence of optional fixture fields.
    return sqlite3.SQLITE_DENY


def open_read(database, cancelled, *, immutable=False):
    conn = open_logical_read(database, immutable=immutable, timeout=1)
    try:
        conn.row_factory = sqlite3.Row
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
    def __init__(self, database, workspace, career, through_snapshot, *, immutable=False, player=None,
                 assessment=False):
        self.database = database.resolve(strict=True)
        self.workspace = workspace
        self.career = career
        self.through_snapshot = through_snapshot
        self.immutable = immutable
        self.player = player
        self.assessment = assessment
        self.tool_names = DEFAULT_TOOLS if player is None else ("player_dossier", "verify_evidence")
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
        score, proof, complete = observed_result(cut, observation)
        origin = "fc26_hub" if proof["kind"] == "hub_result" else "snapshot"
        return item(item_id, score, origin=origin, metric="fixture.result", version=1, unit="goal",
                    denominator={"fixtures": 1}, identity={"fixture_id": observation["fixture_id"]},
                    coverage="available" if complete else "absent", source=proof)

    _fixture_results = staticmethod(fixture_results)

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

    def _progress(self, conn, cut, player, identity=None):
        identity = identity or player_identities(conn, cut, [player]).get(player)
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

    def _dossier(self, conn, cut, player):
        profile = conn.execute("""SELECT display_name, team_name, primary_position, overall, potential, raw_json
            FROM player_states WHERE snapshot_id=? AND ea_player_id=?""", (cut["id"], player)).fetchone()
        identity = player_identities(conn, cut, [player]).get(player)
        if profile is None or identity is None:
            return [], ["Player profile is unavailable at the selected snapshot."]
        value = dict(profile)
        attributes = recorded_attributes(parse_raw(value.pop("raw_json")))
        value["attributes"] = {key: rating for key, rating in attributes.items() if rating is not None}
        public = identity.public()
        rows = [item("profile", value, origin="snapshot", metric="player.profile", version=1,
                     identity=public, source=self._snapshot_ref(cut))]
        history, limits = self._progress(conn, cut, player, identity)
        history = [row for row in history if row["coverage"] == "available"
                   and row["value"]["career_date"] <= cut["career_date"]]
        if len(history) > 1:
            rows.extend((history[0], history[-1]))
        else:
            limits.append("Fewer than two rating observations in this season and incarnation.")
        matches = detailed_player_matches(conn, cut["career_id"], player, season_indices=[cut["season_index"]],
                                          as_of_import_sequence=cut["import_sequence"], identity=identity)
        seen = set()
        for match in matches:
            fixture, export = match["fixtureId"], match["exportId"]
            if fixture in seen or not match["date"] or match["date"] > cut["career_date"]:
                continue
            proof = self._export_ref(conn, export)
            if proof["linkage_method"] == "hub_fixture_verified":
                # The historical reader does not establish live-overlay visibility at this cut.
                continue
            stats = {key: match["stats"][key] for key in
                     ("minutes_played", "game_rating", "goals", "assists", "shots", "passes")
                     if type(match["stats"].get(key)) in (int, float)}
            if not stats:
                continue
            seen.add(fixture)
            rows.append(item(f"match:{fixture}", {"fixture_id": fixture, "date": match["date"], **stats},
                             origin="fc26_matchstats", metric="player.match", version=DETAILED_MODEL_ID,
                             identity=public, source=proof, denominator={"fixtures": 1}))
            if len(seen) == 4:
                break
        if not value["attributes"]:
            limits.append("No recorded attributes at this cut.")
        limits.append("Performance covers at most four linked complete MatchStats exports; "
                      "live Hub links and partial recovery are excluded. Missing fields or matches do not imply zero.")
        if not seen:
            limits.append("No eligible verified individual MatchStats at this cut.")
        if self.assessment:
            rows.extend(self._assessment_rows(conn, cut, player, identity, history, rows))
            limits.extend((
                "A folha gravada descreve o snapshot. Ela não comprova titularidade, posição efetiva ou função em partidas.",
                "A amostra MatchStats não cobre toda a temporada. Posição em jogo, função tática, valor de mercado e "
                "comparação com pares ficam fora deste dossiê.",
            ))
        return rows, limits

    def _assessment_rows(self, conn, cut, player, identity, history, dossier):
        public = identity.public()
        profile = conn.execute("""SELECT p.team_ea_id, p.team_name, p.primary_position, p.contract_valid_until,
            p.raw_json, r.teamsheet_slot_label
            FROM player_states p LEFT JOIN roster_states r
            ON r.snapshot_id=p.snapshot_id AND r.player_ea_id=p.ea_player_id AND r.team_ea_id=p.team_ea_id
            WHERE p.snapshot_id=? AND p.ea_player_id=?""", (cut["id"], player)).fetchone()
        values = {key: profile[key] for key in
                  ("team_name", "primary_position", "contract_valid_until", "teamsheet_slot_label") if profile[key]}
        values.update(career_date=cut["career_date"], age=age_on_date(
            parse_raw(profile["raw_json"]).get("birthdate_raw"), cut["career_date"]))
        rows = [item("context", values, origin="snapshot", metric="player.context", version=1,
                     identity=public, source=self._snapshot_ref(cut))]

        if len(history) > 1 and history[0]["value"]["career_date"] < cut["career_date"]:
            first = history[0]
            raw = conn.execute("SELECT raw_json,team_name FROM player_states WHERE snapshot_id=? AND ea_player_id=?",
                               (int(first["item_id"]), player)).fetchone()
            prior = recorded_attributes(parse_raw(raw["raw_json"]))
            current = dossier[0]["value"]["attributes"]
            common = {key: prior[key] for key in current if prior[key] is not None}
            rows.append(item("prior_profile", {"career_date": first["value"]["career_date"],
                                               "snapshot_id": int(first["item_id"]), "team_name": raw["team_name"],
                                               "attributes": common},
                             origin="snapshot", metric="player.prior_profile", version=1,
                             identity=public, source=first["source"]))

        matches = [row for row in dossier if row["metric_id"] == "player.match"]
        minutes = [row["value"]["minutes_played"] for row in matches if "minutes_played" in row["value"]]
        if minutes:
            rows.append(item("usage", {"minutes_played": sum(minutes),
                                       "minutes_observed": len(minutes), "sample_matches": len(matches),
                                       "from_date": min(row["value"]["date"] for row in matches),
                                       "through_date": max(row["value"]["date"] for row in matches)},
                             origin="fc26_matchstats", metric="player.sample_usage", version=1, kind="derived",
                             identity=public, unit="minute", denominator={"fixtures_with_minutes": len(minutes)},
                             source={"kind": "match_exports", "exports": [row["source"] for row in matches
                                     if "minutes_played" in row["value"]]}))
        return rows

    def _items(self, conn, cut, name, subject):
        if name == "career_context":
            return self._context(conn, cut)
        if name == "data_coverage":
            return self._coverage(conn, cut)
        if name == "match_stats":
            return self._match(conn, cut, subject)
        if name == "recent_form":
            return self._recent_form(conn, cut)
        if name == "player_dossier":
            return self._dossier(conn, cut, subject)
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

    def call(self, name, args, cancelled, *, request_id=None):
        if cancelled.is_set():
            raise ToolError("cancelled")
        if name not in self.tool_names or not validate(args, tool_description(name, self.tool_names)["inputSchema"]):
            raise ToolError("invalid_arguments")
        self._check_immutable()
        with closing(open_read(self.database, cancelled, immutable=self.immutable)) as conn:
            cut = self._scope(conn, args)
            scope = {**{key: args[key] for key in SCOPED}, "import_sequence": cut["import_sequence"]}
            reference = args.get("reference")
            lookup = reference["tool"] if reference else name
            subject = reference["subject_id"] if reference else args.get(SUBJECT.get(name), 0)
            if lookup not in self.tool_names:
                raise ToolError("invalid_reference")
            if self.player is not None and (subject != self.player or lookup != "player_dossier"
                                           or args["snapshot_id"] != self.through_snapshot):
                raise ToolError("scope_denied")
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
            wrapped = tool_result(result)
            payload = encode(wrapped) if request_id is None else rpc_line(request_id, result=wrapped)
            if len(payload) > MAX_RESPONSE:
                result["items"].pop()
                if not result["items"]:
                    raise ToolError("payload_too_large")
                result["next_cursor"] = self._cursor(query, revision, cursor_at - 1)
                break
        return result


def tool_result(value, failed=False):
    return {"structuredContent": value, "isError": failed,
            "content": [{"type": "text", "text": encode(value).decode()}]}


def rpc_line(id_, **body):
    return encode({"jsonrpc": "2.0", "id": id_, **body}) + b"\n"


class Stdio:
    def __init__(self, tools, output, tool_names=DEFAULT_TOOLS):
        self.tools = tools
        self.output = output
        self.tool_names = tool_names
        self.lock = Lock()
        self.ready = False
        self.negotiated = False
        self.pending = None
        self.list_cursors = {}

    def send(self, id_, value, *, code=None):
        line = (rpc_line(id_, result=value) if code is None else
                rpc_line(id_, error={"code": code, "message": value}))
        self.write_line(line)

    def write_line(self, line):
        self.output.write(line)
        self.output.flush()

    def list_tools(self, id_, params):
        evolution = getattr(self.tools, "call_on_wire", None) is not None
        offset = 0
        if evolution and "cursor" in params:
            cursor = params["cursor"]
            if not isinstance(cursor, str) or cursor not in self.list_cursors:
                self.send(id_, "Invalid cursor", code=-32602)
                return
            offset = self.list_cursors[cursor]
        describe = getattr(self.tools, "describe", None)
        descriptors = [describe(name) if describe else tool_description(name, self.tool_names)
                       for name in self.tool_names[offset:]]
        line = rpc_line(id_, result={"tools": descriptors})
        if not evolution or len(line) <= MAX_RESPONSE:
            self.write_line(line)
            return
        # Reserve room for the cursor in the same serialization used to send the page.
        for count in range(len(descriptors) - 1, 0, -1):
            next_offset = offset + count
            token = next((token for token, at in self.list_cursors.items() if at == next_offset), None)
            token = token or secrets.token_urlsafe(24)
            line = rpc_line(id_, result={"tools": descriptors[:count], "nextCursor": token})
            if len(line) <= MAX_RESPONSE:
                self.list_cursors[token] = next_offset
                self.write_line(line)
                return
        self.send(id_, "Tool descriptor exceeds response limit", code=-32603)

    def run_call(self, id_, name, args, cancelled):
        call_on_wire = getattr(self.tools, "call_on_wire", None)
        try:
            value = (call_on_wire(name, args, cancelled, request_id=id_) if call_on_wire else
                     self.tools.call(name, args, cancelled))
            result = tool_result(value, failed=value.get("schema_version") == "2.0" and value["status"] == "error")
        except ToolError as error:
            result = tool_result({"code": str(error)}, failed=True)
        except Exception:
            # Errors are deliberately independent of paths, SQL and input data.
            result = tool_result({"code": "source_read_failed"}, failed=True)
        with self.lock:
            self.pending = None
            if not cancelled.is_set():
                line = rpc_line(id_, result=result)
                if call_on_wire and len(line) > MAX_RESPONSE:
                    code = "payload_too_large"
                    if result["structuredContent"].get("schema_version") == "2.0":
                        from scripts.atlas_sports_knowledge import failed

                        failure = failed(code)
                    else:
                        failure = {"code": code}
                    line = rpc_line(id_, result=tool_result(failure, failed=True))
                    if len(line) > MAX_RESPONSE:
                        self.send(None, "Invalid Request ID", code=-32600)
                        return
                self.write_line(line)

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
                                 "serverInfo": {"name": "atlas-sports-mcp",
                                                "version": getattr(self.tools, "server_version", "1.0.0")}})
            elif method == "ping":
                self.send(id_, {})
            elif not self.ready:
                self.send(id_, "Server not initialized", code=-32002)
            elif method == "tools/list":
                self.list_tools(id_, params)
            elif method == "tools/call" and isinstance(params.get("name"), str):
                name = params["name"]
                if name not in self.tool_names or "task" in params:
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
    parser.add_argument("--player-id", type=int, help="Constrain the catalog to this player and snapshot.")
    parser.add_argument("--assessment", action="store_true", help="Include scoped player assessment evidence.")
    parser.add_argument("--immutable", action="store_true", help="Use only with a static checkpointed copy.")
    parser.add_argument("--catalog", choices=("v1", "evolution"), default="v1")
    parser.add_argument("--authority-profile", type=Path, help="Workspace profile with the published H binding.")
    parser.add_argument("--private-fields", action="store_true", help="Allow recorded contracts in the unbound v2 catalog.")
    args = parser.parse_args()
    if args.catalog == "v1":
        tools = SportsTools(args.database, args.workspace, args.career_id, args.through_snapshot,
                            immutable=args.immutable, player=args.player_id, assessment=args.assessment)
        Stdio(tools, sys.stdout.buffer, tools.tool_names).serve(sys.stdin.buffer)
        return
    from scripts.atlas_sports_knowledge import ReadOnlyAuthority, SportsKnowledge

    try:
        tools = SportsTools(args.database, args.workspace, args.career_id, args.through_snapshot,
                            immutable=args.immutable, player=args.player_id, assessment=args.assessment)
        authority = (ReadOnlyAuthority.for_workspace(args.authority_profile, args.workspace)
                     if args.authority_profile else None)
        if args.authority_profile and authority is None:
            raise ToolError("authority_required")
        with closing(SportsKnowledge(tools, authority=authority, private_fields=args.private_fields)) as knowledge:
            Stdio(knowledge, sys.stdout.buffer, knowledge.tool_names).serve(sys.stdin.buffer)
    except (OSError, ValueError, ToolError, sqlite3.Error):
        parser.exit(2, "The authorized Layout H source could not be opened.\n")


if __name__ == "__main__":
    # Load a single module identity for ToolError and the shared reader contracts.
    from scripts.atlas_sports_mcp import main

    main()
