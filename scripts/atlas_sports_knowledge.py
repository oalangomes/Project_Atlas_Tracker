"""Versioned Sports MCP catalog for a pinned, authorized Layout H source."""
from contextlib import closing
from dataclasses import dataclass
import re
import secrets
import sqlite3
from threading import Event

from atlas.collective_reports import (COLLECTIVE_FIELDS, COMPARISON_UNITS, DIRECTIONS, OPTIONAL as PRODUCT_OPTIONAL,
                                      PRODUCTS, REQUIRED as PRODUCT_REQUIRED)
from atlas.player_attributes import VALUE_KEYS
from atlas.report_rates import RATE_LABELS, SOURCE_LABELS
from atlas.sporting_report_witness import performance_options
from atlas.sporting_match_queries import FIXTURE_STATES
from atlas.sports_read_identity import IDENTITY_SCHEMA, SourceBinding, public_identity, read_policy, runtime_build
from scripts import atlas_sports_domains as domain
from scripts import atlas_sports_readers as read
from scripts import atlas_sports_reports as reports
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_sports_readers import QueryError
from scripts.atlas_sports_mcp import (MAX_RESPONSE, PAGE, POSITIVE, SCOPED, SEASON, TEXT,
                                      ToolError, digest, encode, object_schema, open_read, rpc_line, tool_description,
                                      tool_result, validate)


VERSION = "2.0"
REVISION_CONTRACT = "sports-read-revision/v2"
DATE = {"type": "string", "minLength": 10, "maxLength": 10}
PERIOD = {"from_date": DATE, "through_date": DATE}
FIXTURE_FILTERS = {**PERIOD, "team_id": POSITIVE, "competition_id": POSITIVE}
WINDOWS = {f"{prefix}_{key}": spec for prefix in ("left", "right") for key, spec in PERIOD.items()}
MAX_OFFSET = 5_000
REVISION = {"type": "string", "minLength": 64, "maxLength": 64, "pattern": "^[a-f0-9]{64}$"}
TEAM_PERIOD = {**PERIOD, "team_id": POSITIVE, "competition_id": POSITIVE}
PLAYER_PERIOD = {**PERIOD, "player_id": POSITIVE, "competition_id": POSITIVE}
SEARCH = {"query": {**TEXT, "minLength": 2}, "team_id": POSITIVE}
POSITION = {"type": "string", "minLength": 1, "maxLength": 12}
MONTH = {"type": "string", "minLength": 7, "maxLength": 7, "pattern": "^[0-9]{4}-(0[1-9]|1[0-2])$"}


def choice(*values):
    return {"type": "string", "enum": list(values)}


COLLECTIVE_FILTERS = {
    "product": choice(*PRODUCTS),
    "metric": choice(*RATE_LABELS), "source": choice(*SOURCE_LABELS),
    "unit": choice(*COMPARISON_UNITS), "direction": choice(*DIRECTIONS),
    "other_player_id": POSITIVE, "position": POSITION,
    **{f"{side}_{end}_month": MONTH for side in ("left", "right") for end in ("start", "end")},
}


def collective_schema():
    windows = (set(), {"month"}, {"start_month", "end_month"}, {"semester"})
    branches = []
    for product in PRODUCTS:
        product_windows = (set(),) if product == "evolution" else windows
        for window in product_windows:
            required = PRODUCT_REQUIRED[product] | window
            allowed = required | PRODUCT_OPTIONAL.get(product, set()) | {"product"}
            forbidden = (COLLECTIVE_FIELDS | {"scope", "query", "language", "other_start_month", "other_end_month"}) - allowed
            properties = {"product": {"const": product}}
            if product == "ranking":
                properties["unit"] = choice(*(value for value in COMPARISON_UNITS if value != "percent"))
            branches.append({"properties": properties, "required": sorted(required | {"product"}),
                             "not": {"anyOf": [{"required": [key]} for key in sorted(forbidden)]}})
    return {"properties": {"report": {"const": "performance"}}, "oneOf": branches}


@dataclass(frozen=True)
class Tool:
    description: str
    reader: object
    filters: dict
    required: tuple = ()
    paged: bool = False
    discover: bool = False

    def schema(self):
        scoped = SCOPED if not self.discover else {**SCOPED, "mode": choice("exact", "active")}
        required = tuple(SCOPED) if not self.discover else ("workspace", "career_id")
        schema = object_schema({**scoped, **self.filters, "expected_revision": REVISION,
                                **(PAGE if self.paged else {})}, required + self.required)
        if self.reader is reports.read_report:
            schema.update({
                "if": {"properties": {"section": {"const": "collective"}}, "required": ["section"]},
                "then": collective_schema(),
                "else": {"not": {"anyOf": [{"required": [key]} for key in COLLECTIVE_FILTERS]}},
            })
        return schema


TOOLS = {
    "get_sporting_report": Tool(
        "Read native managed-club reports. Start with catalog or summary. Select month (YYYY-MM), "
        "inclusive start_month/end_month, performance semester (1 Jan-Jun, 2 Jul-Dec), or omit for season. "
        "Optional overlapping other_start_month/other_end_month form a single performance interval. "
        "Attributes scope and query filter the group. Months only filter attribute detail. "
        "Use player_id for players/player_months/rates. Performance rates groups totals, per game, per minute, "
        "per 90 and coverage by foundation and source including saves. Filter by foundation or discover via catalog. "
        "Full returns structured sections. Follow fixtureParts for large players. Markdown returns ordered text. "
        "Attribute Markdown accepts language (pt-BR, en-GB, es-ES). For performance section collective select "
        "one product: ranking (foundation, metric, source, unit, direction), comparison (two players, foundation, "
        "source and unit), dossier (one player), consistency or opposition (optional player), or evolution "
        "(two disjoint month intervals, foundation, source and unit).",
        reports.read_report,
        {"report": choice("performance", "attributes"), "section": choice(*reports.SECTIONS),
         "foundation": choice(*reports.RATE_GROUPS),
         "month": MONTH, "start_month": MONTH, "end_month": MONTH,
         "other_start_month": MONTH, "other_end_month": MONTH, "semester": {**POSITIVE, "maximum": 2},
         "scope": choice(*reports.SCOPES), "query": TEXT, "player_id": POSITIVE,
         "language": choice(*reports.ATTRIBUTE_LANGUAGES), **COLLECTIVE_FILTERS},
        ("report",), paged=True),
    "get_career_context": Tool("Read career and club context. Active means the authorized ceiling.",
                               read.career_context, {}, discover=True),
    "list_available_snapshots": Tool("List dated snapshots at or below the authorized cut.",
                                     read.snapshots, {**PERIOD, "target_season": SEASON}, paged=True, discover=True),
    "get_indicator_catalog": Tool("List native indicator definitions and families, optionally by family ID.",
                                  read.indicator_definitions, {"family": {**TEXT, "maxLength": 64}}, paged=True),
    "get_capture_quality": Tool("Read sporting capture links and gaps at the selected cut.",
                                read.capture_quality, {}, paged=True),
    "get_coverage_summary": Tool("Count MatchStats availability states across dated managed matches at the cut.",
                                  read.coverage_summary, {}),
    "list_matches": Tool("List calendar and results by fixture, team, competition, date and state.",
                         read.matches, {**FIXTURE_FILTERS, "fixture_state": choice(*FIXTURE_STATES)}, paged=True),
    "get_match_details": Tool("Read calendar, result provenance and MatchStats availability for one fixture.",
                               read.match_details, {"fixture_id": POSITIVE}, ("fixture_id",)),
    "get_match_statistics": Tool("Read team metrics, complete participants, or the native managed post-match report.",
                                  read.match_statistics, {"fixture_id": POSITIVE, "player_id": POSITIVE,
                                                          "section": choice("teams", "participants", "report")},
                                  ("fixture_id",), paged=True),
    "search_players": Tool("Find players by literal name fragment in a snapshot and optional team.",
                          read.search_players, SEARCH,
                          ("query",), paged=True),
    "get_comparison_facets": Tool("List observed season filter values for a player comparison at the cut.",
                                  read.comparison_facets, {}, paged=True),
    "get_club_summary": Tool("Read one club's captured identity, roster count and competition context.",
                             read.club_summary, {"team_id": POSITIVE}, ("team_id",)),
    "get_player_profile": Tool("Read a player's recorded overall, potential and profile at this snapshot. "
                               "Use attributes for recorded values, fit for native position suitability or roles "
                               "for the position-aware assessment. Feet separates preferred side from weak-foot rating.",
                               read.profile, {"player_id": POSITIVE,
                                              "section": choice("profile", "attributes", "fit", "roles", "feet")},
                               ("player_id",)),
    "get_player_analysis": Tool("Read native Commission, defensive or goalkeeper context, or the monthly report's "
                                "player assessments and appearances against higher-division opponents.",
                                read.player_analysis, {"player_id": POSITIVE,
                                                       "section": choice("commission", "monthly", "monthly_summary",
                                                                         "defense", "keeper")},
                                ("player_id",)),
    "get_player_history": Tool("Read ratings, clubs, attributes or observed academy and senior stages of one incarnation.",
                               read.history, {**PERIOD, "player_id": POSITIVE,
                                              "section": choice("profile", "attributes", "development")},
                               ("player_id",), paged=True),
    "get_player_performance": Tool("Read one player's appearances or summary. In player_fixture_counts, "
                                   "player_fixtures_in_history_or_complete_matchstats is the distinct union. "
                                   "player_fixtures_in_complete_matchstats counts fixtures where this player was "
                                   "recorded in a complete export. eligible_managed_fixtures_in_query counts club "
                                   "fixtures in the query, regardless of player participation.",
                                   read.performance, {**PLAYER_PERIOD,
                                                       "section": choice("summary", "appearances")},
                                   ("player_id",), paged=True),
    "compare_player_periods": Tool("Compare metrics and denominators for one player in two non-overlapping periods.",
                                   read.compare_periods, {**WINDOWS, "player_id": POSITIVE, "competition_id": POSITIVE},
                                   ("player_id", *WINDOWS)),
    "get_data_quality_report": Tool("Measure export coverage by MatchStats state across completed fixtures of the "
                                    "managed club. The managed_fixture_matchstats_coverage counts are club-level "
                                    "and do not establish individual player participation.",
                                    read.quality_report, {}),
    "compare_players": Tool("Compare two players using identical managed-club fixture filters and units.",
                            read.compare_players, {**PLAYER_PERIOD, "other_player_id": POSITIVE},
                            ("player_id", "other_player_id")),
    "compare_snapshots": Tool("Compare one player's recorded overall, potential or attribute across two cuts.",
                              read.compare_snapshots, {"player_id": POSITIVE, "earlier_snapshot_id": POSITIVE,
                                                       "metric": choice(*VALUE_KEYS)}, ("player_id", "earlier_snapshot_id")),
    "compare_matches": Tool("Return comparably sourced scores and complete team statistics for two fixtures.",
                            read.compare_matches, {"fixture_id": POSITIVE, "other_fixture_id": POSITIVE},
                            ("fixture_id", "other_fixture_id")),
    "get_current_squad": Tool("Read registrations or composition. For the managed club, also retrieve native "
                              "Commission usage, team identity with rotation, saved tactics, season planning "
                              "or automatic position pools.",
                                  read.squad, {"team_id": POSITIVE, "position": POSITION, "player_id": POSITIVE,
                                           "section": choice("registrations", "composition", "depth", "commission",
                                                             "team_identity", "pools", "tactics", "planning",
                                                             "sectors")}, paged=True),
    "get_team_performance": Tool("Aggregate results and complete team MatchStats by period. Optionally compare two teams.",
                                  read.team_performance, {**TEAM_PERIOD, "other_team_id": POSITIVE}),
    "compare_team_periods": Tool("Compare two ordered, disjoint periods for one team and optional competition.",
                                 read.compare_team_periods, {**WINDOWS, "team_id": POSITIVE, "competition_id": POSITIVE},
                                 tuple(WINDOWS)),
    "get_team_trends": Tool("Read monthly performance within one season cut with empty months retained.",
                            read.team_trends, TEAM_PERIOD, tuple(PERIOD), paged=True),
    "get_rotation_report": Tool("Read observed starting-lineup continuity by season, venue or opponent.",
                                read.rotation, {"target_season": SEASON, "all_seasons": {"type": "boolean"},
                                                "competition": TEXT, "venue": choice("home", "away"),
                                                "opponent_tier": choice("stronger", "similar", "weaker", "unknown"),
                                                "opponent_formation": TEXT, "opponent_id": POSITIVE}, paged=True),
    "get_commission_ratings": Tool("Read native weighted ratings and sample criteria without persisting a report.",
                                    read.commission_ratings, {}, paged=True),
    "get_competition_context": Tool("List competition objects or read the selected object's context or groups.",
                                    domain.competition_context, {"competition_id": POSITIVE,
                                                                 "section": choice("context", "groups")}, paged=True),
    "get_competition_standings": Tool("Read standings by one league ID or competition object ID.",
                                      domain.standings, {"league_id": POSITIVE, "competition_id": POSITIVE}, paged=True),
    "get_competition_performance": Tool("Aggregate recorded team results in one competition object.",
                                        domain.competition_performance, TEAM_PERIOD, ("competition_id",)),
    "get_competition_player_rankings": Tool("Read leaders on observed goals, assists or eligible match rating. "
                                            "Use section full for all eligible ranked players.",
                                            domain.rankings, {"competition_id": POSITIVE, "team_id": POSITIVE,
                                                              "section": choice("top", "full"),
                                                              "metric": choice("goals", "assists", "average_rating")},
                                            ("competition_id",), paged=True),
    "get_tactical_metrics": Tool("Read validated career-file possession by match or period, with coverage.",
                                 domain.tactics, {**TEAM_PERIOD, "fixture_id": POSITIVE}),
    "search_transfer_targets": Tool("Screen observed senior registrations by name, team, position and potential.",
                                     read.search_players, {**SEARCH, "position": POSITION,
                                                           "minimum_potential": {"type": "integer", "minimum": 0,
                                                                                 "maximum": 99}}, paged=True),
    "get_transfer_history": Tool("Read player transfer events backed by a source cut and classified by origin.",
                                  domain.transfer_history, {**PERIOD, "player_id": POSITIVE}, ("player_id",), paged=True),
    "get_loan_events": Tool("Read observed loan events in the selected season at the cut.",
                            domain.loans, {"player_id": POSITIVE, "team_id": POSITIVE}, paged=True),
    "get_youth_squad": Tool("Read youth registrations, observed attributes or development history.",
                            domain.youth, {"section": choice("registrations", "attributes", "development"),
                                           "player_id": POSITIVE}, paged=True),
    "get_player_financial_profile": Tool("Read authorized imported contract fields for one player.",
                                           domain.contracts, {"player_id": POSITIVE}, ("player_id",)),
    "get_squad_financial_summary": Tool("Read authorized wage coverage for the club's recorded registrations.",
                                        domain.squad_finance, {"team_id": POSITIVE}),
}
BOUND = {"get_career_context", "list_available_snapshots", "search_players", "get_player_profile", "get_player_history",
         "get_player_performance", "get_player_analysis", "compare_player_periods", "compare_snapshots",
         "get_data_quality_report"}
PRIVATE = {"get_player_financial_profile", "get_squad_financial_summary"}
PROVENANCE = "get_data_provenance"
PROOF_FIELDS = {
    "tool": {"type": "string", "minLength": 1, "maxLength": 80},
    "item_id": {"type": "string", "minLength": 1, "maxLength": 128},
    "reference_id": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
    "data_revision": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
    "query_parameters": {"type": "object"},
}
OUTPUT = {
    "type": "object", "required": ["schema_version", "status", "context", "data", "provenance", "quality", "warnings"],
    "additionalProperties": False,
    "properties": {
        "schema_version": {"const": VERSION}, "status": choice("ok", "empty", "partial", "unavailable", "error"),
        "context": {"type": ["object", "null"], "properties": {"read_identity": IDENTITY_SCHEMA}},
        "data": {"type": ["object", "null"]},
        "provenance": {"type": "array", "items": {"type": "object"}},
        "quality": {"type": "object"}, "warnings": {"type": "array", "items": {"type": "string"}},
        "error": {"type": "object"},
    },
}


def envelope(status, *, context=None, data=None, provenance=(), quality=None, warnings=()):
    return {"schema_version": VERSION, "status": status, "context": context, "data": data,
            "provenance": list(provenance), "quality": quality or {}, "warnings": list(warnings)}


def failed(code):
    retryable = {"source_read_failed", "source_busy", "revision_changed", "revision_unstable"}
    return envelope("error") | {"error": {"code": code, "retryable": code in retryable}}


class ReadOnlyAuthority(Authority):
    def _connect(self, *, read_only=False):
        if not read_only:
            raise ToolError("scope_denied")
        # The writer registry can wait for maintenance; the MCP reader has the
        # same short lock budget on the registry as on the sports database.
        return sqlite3.connect(self.registry.as_uri() + "?mode=ro", uri=True, timeout=1)


class SportsKnowledge:
    """Share the v1 access guard and transport while exposing additive contracts."""

    server_version = "2.0.0"

    def __init__(self, legacy, *, authority=None, private_fields=False):
        self.legacy = legacy
        self._report_cache = {}
        self._private_fields = private_fields
        self.database = legacy.database
        self.authority = authority
        self.published = None
        self.observer = None
        self.selection = self._file_identity()
        self.session = secrets.token_hex(16)
        if authority is not None:
            self.published = authority.current()
            if (authority.workspace_id() != legacy.workspace or self.published.format != "H"
                    or self.published.path != self.database):
                raise ToolError("scope_denied")
        elif not legacy.immutable:
            raise ToolError("authority_required")
        self._source_binding = SourceBinding.capture(authority, self.published, self.database, legacy.workspace)
        with closing(open_read(self.database, Event(), immutable=legacy.immutable)) as conn:
            relations = {r[0] for r in conn.execute("SELECT name FROM main.sqlite_schema WHERE type='table'")}
            if not {"hybrid_writes", "cuts", "observations", "versions"} <= relations:
                raise ToolError("layout_h_required")
        if not legacy.immutable:
            # No read transaction remains open between calls. data_version is
            # scoped to this observer and detects commits from other connections.
            self.observer = sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True, timeout=1,
                                            check_same_thread=False)
        enabled = (name for name in TOOLS if (legacy.player is None or name in BOUND)
                   and (private_fields or name not in PRIVATE))
        self.tool_names = (*legacy.tool_names, *enabled, PROVENANCE)

    def close(self):
        self._report_cache.clear()
        if self.observer is not None:
            self.observer.close()

    def _file_identity(self):
        stat = self.database.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns

    def _witness(self):
        self.legacy._check_immutable()
        if self.authority is not None and self.authority.current() != self.published:
            raise QueryError("generation_changed")
        identity = self._file_identity()
        if (identity != self.selection if self.legacy.immutable else identity[:2] != self.selection[:2]):
            raise QueryError("generation_changed")
        if self.observer is not None:
            # A restricted WAL reader can invalidate its cache on *every*
            # autocommit read. Never pin a revision to such an observer, nor
            # silently adopt a newer version if a writer crossed this check.
            version = self._data_version()
            check = self._data_version()
            if version != check:
                raise QueryError("revision_unstable" if check != self._data_version() else "revision_changed")
            return [self.session, version]
        return self.selection

    def _data_version(self):
        return self.observer.execute("PRAGMA data_version").fetchone()[0]

    def _read_policy(self):
        return read_policy(
            career=self.legacy.career, ceiling=self.legacy.through_snapshot, private_fields=self._private_fields,
            player=self.legacy.player, presentation="raw", assessment=self.legacy.assessment,
            options=performance_options(),
        )

    def describe(self, name):
        if name == PROVENANCE:
            schema = object_schema(PROOF_FIELDS, PROOF_FIELDS)
            description = "Revalidate one v2 evidence reference using its original context and query parameters."
        elif name in TOOLS:
            tool = TOOLS[name]
            schema, description = tool.schema(), tool.description
        else:
            return tool_description(name, self.legacy.tool_names)
        return {"name": name, "description": description, "inputSchema": schema, "outputSchema": OUTPUT,
                "annotations": {"readOnlyHint": True, "destructiveHint": False}}

    def _query(self, conn, tool, args, witness):
        if not validate(args, tool.schema()):
            raise QueryError("invalid_arguments")
        if (args["workspace"], args["career_id"]) != (self.legacy.workspace, self.legacy.career):
            raise QueryError("scope_denied")
        args = {k: v for k, v in args.items() if k not in PAGE}
        expected_revision = args.pop("expected_revision", None)
        if expected_revision is not None and re.fullmatch("[a-f0-9]{64}", expected_revision) is None:
            raise QueryError("invalid_arguments")
        if tool.discover:
            mode = args.pop("mode", "exact" if "snapshot_id" in args else "active")
            if mode == "active":
                if "snapshot_id" in args or "season_index" in args:
                    raise QueryError("invalid_arguments")
                cut = conn.execute("SELECT season_index FROM snapshots WHERE id=? AND career_id=?",
                                   (self.legacy.through_snapshot, self.legacy.career)).fetchone()
                if cut is None:
                    raise QueryError("cut_unavailable")
                args.update(snapshot_id=self.legacy.through_snapshot, season_index=cut[0])
            elif not {"snapshot_id", "season_index"} <= args.keys():
                raise QueryError("invalid_arguments")
        cut = self.legacy._scope(conn, args)
        if self.legacy.player is not None and (cut["id"] != self.legacy.through_snapshot
                                                or args.get("player_id", self.legacy.player) != self.legacy.player):
            raise QueryError("scope_denied")
        epoch = self.published.epoch if self.published is not None else None
        policy, build = self._read_policy(), runtime_build()
        revision = digest([REVISION_CONTRACT, VERSION, args["workspace"], args["career_id"], epoch, cut["id"],
                           cut["content_hash"], cut["import_sequence"], witness, policy, build])
        if expected_revision is not None and expected_revision != revision:
            raise QueryError("revision_changed")
        context = {k: args[k] for k in SCOPED} | {
            "layout": "H", "epoch": epoch, "career_date": cut["career_date"],
            "import_sequence": cut["import_sequence"], "data_revision": revision, "query_parameters": args,
            "read_identity": public_identity(
                conn, binding=self._source_binding, career=cut["career_id"], season=cut["season_index"],
                snapshot=cut["id"], profile="career_context" if tool.reader is read.career_context else None,
                policy=policy, build=build,
            ),
        }
        return cut, args, context

    @staticmethod
    def _reference(name, args, revision, row):
        return {"reference_id": digest([VERSION, name, args, revision, row]),
                "item_id": row["item_id"], "source": row["source"]}

    def _check_read_identity(self, context, tool, query):
        identity = context["read_identity"]
        if (identity["policy"], identity["build"]) != (self._read_policy(), runtime_build()):
            raise QueryError("revision_changed")
        if identity["scope"] and tool.reader is reports.read_report and query["report"] == "performance":
            identity["data"] = self._report_cache.get("source_witness")

    def _read(self, tool, conn, cut, query, offset, size, revision):
        if tool.reader is reports.read_report:
            # A changed startup proof must not reuse a projection prepared before the change.
            cache_key = (runtime_build(), self._read_policy())
            if self._report_cache.get("read_identity") != cache_key:
                self._report_cache.clear()
            result = tool.reader(self.legacy, conn, cut, query, offset, size, revision=revision,
                                 private_fields=self._private_fields, cache=self._report_cache)
            if cache_key != (runtime_build(), self._read_policy()):
                self._report_cache.clear()
            else:
                self._report_cache["read_identity"] = cache_key
            return result
        return tool.reader(self.legacy, conn, cut, query, offset, size)

    def _page(self, name, args, conn, witness, *, request_id=None):
        tool = TOOLS[name]
        cut, query, context = self._query(conn, tool, args, witness)
        revision = context["data_revision"]
        key = digest([name, query])
        offset = self.legacy._offset(args["cursor"], key, revision) if "cursor" in args else 0
        if offset > MAX_OFFSET:
            raise QueryError("budget_exceeded")
        size = args.get("limit", 20)
        rows, quality, warnings = self._read(tool, conn, cut, query, offset, size, revision)
        self._check_read_identity(context, tool, query)
        if context["epoch"] is None:
            warnings.append("authority_epoch_unavailable_on_checkpoint")
        status = ("unavailable" if quality.get("unavailable") else "empty" if not rows else
                  "partial" if any(row["coverage"] != "available" for row in rows) else "ok")
        data = {"items": [], "next_cursor": None}
        reply = envelope(status, context=context, data=data, quality=quality, warnings=warnings)
        report_bytes = 0
        for row in rows[:size]:
            # Large report rows appear twice on the wire. Stop before signing dozens
            # of rows that would be discarded by the exact transport check below.
            if tool.reader is reports.read_report:
                report_bytes += len(encode(row))
                if data["items"] and report_bytes * 2 > MAX_RESPONSE:
                    break
            reference = self._reference(name, query, revision, row)
            data["items"].append({k: v for k, v in row.items() if k != "source"}
                                 | {"reference_id": reference["reference_id"]})
            reply["provenance"].append(reference)
        while True:
            at = offset + len(data["items"])
            has_more = at < offset + len(rows)
            data["next_cursor"] = self.legacy._cursor(key, revision, at) if has_more and at <= MAX_OFFSET else None
            reply["warnings"] = [*warnings]
            if has_more and at > MAX_OFFSET:
                reply["warnings"].append("pagination_offset_limit_reached")
            if len(rpc_line(request_id, result=tool_result(reply))) <= MAX_RESPONSE:
                return reply
            if len(data["items"]) <= 1:
                raise QueryError("payload_too_large")
            data["items"].pop()
            reply["provenance"].pop()

    def _verify(self, args, conn, witness):
        if (not isinstance(args, dict) or args.keys() != PROOF_FIELDS.keys()
                or not all(validate(args[k], PROOF_FIELDS[k]) for k in ("tool", "item_id"))
                or any(not isinstance(args[key], str) or re.fullmatch("[a-f0-9]{64}", args[key]) is None
                       for key in ("reference_id", "data_revision"))
                or not isinstance(args["query_parameters"], dict)):
            raise QueryError("invalid_arguments")
        name = args["tool"]
        if name not in self.tool_names or name not in TOOLS:
            raise QueryError("invalid_reference")
        tool = TOOLS[name]
        cut, query, context = self._query(conn, tool, args["query_parameters"], witness)
        revision = context["data_revision"]
        if revision != args["data_revision"]:
            raise QueryError("revision_changed")
        for offset in range(0, MAX_OFFSET + 1, 50):
            rows, _, _ = self._read(tool, conn, cut, query, offset, 50, revision)
            self._check_read_identity(context, tool, query)
            for row in rows[:50]:
                if row["item_id"] == args["item_id"]:
                    reference = self._reference(name, query, revision, row)
                    valid = reference["reference_id"] == args["reference_id"]
                    return envelope("ok", context=context, data={"verified": valid},
                                    provenance=[reference] if valid else [])
            if len(rows) <= 50 or not tool.paged:
                return envelope("ok", context=context, data={"verified": False})
        raise QueryError("budget_exceeded")

    def call_on_wire(self, name, args, cancelled, *, request_id):
        return self.call(name, args, cancelled, request_id=request_id)

    def call(self, name, args, cancelled, *, request_id=None):
        try:
            if name not in self.tool_names:
                raise QueryError("invalid_arguments")
            if cancelled.is_set():
                raise QueryError("cancelled")
            witness = self._witness()
            if name in self.legacy.tool_names:
                value = self.legacy.call(name, args, cancelled, request_id=request_id)
            else:
                with closing(open_read(self.database, cancelled, immutable=self.legacy.immutable)) as conn:
                    value = (self._verify(args, conn, witness) if name == PROVENANCE
                             else self._page(name, args, conn, witness, request_id=request_id))
            if cancelled.is_set():
                raise QueryError("cancelled")
            if witness != self._witness():
                raise QueryError("revision_changed")
            return value
        except (QueryError, ToolError) as exc:
            if name in self.legacy.tool_names:
                raise ToolError(str(exc)) from None
            return failed(str(exc))
        except sqlite3.OperationalError as exc:
            code = getattr(exc, "sqlite_errorcode", None)
            return failed("cancelled" if cancelled.is_set() else
                          "budget_exceeded" if code == sqlite3.SQLITE_INTERRUPT else
                          "source_busy" if code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED} else "source_read_failed")
        except OSError:
            return failed("source_read_failed")
        except (sqlite3.DatabaseError, ValueError, RuntimeError):
            return failed("source_read_failed")
