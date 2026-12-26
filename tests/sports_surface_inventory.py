"""Discover read contracts from dispatch and MCP schemas without opening Atlas data."""

import ast
import io
import itertools
import json
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from atlas import player_attribute_reports, remote_web
from atlas.collective_reports import COLLECTIVE_FIELDS, PRODUCTS
from atlas.server_query_matches import MATCH_VIEWS
from atlas.sporting_match_queries import FIXTURE_STATES
from atlas.sporting_report_queries import ATTRIBUTE_LANGUAGES
from scripts import atlas_investigation_mcp as bridge
from scripts import atlas_sports_knowledge as knowledge
from scripts import atlas_sports_mcp as legacy
from scripts import atlas_sports_reports as reports
from scripts.atlas_sports_readers import QueryError


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/sports_read_capabilities.json"
MONTH = {"month": "2026-01"}
INTERVAL = {"start_month": "2026-01", "end_month": "2026-02"}
PERIODS = {"season": {}, "month": MONTH, "interval": INTERVAL}
UNION = INTERVAL | {"other_start_month": "2026-02", "other_end_month": "2026-03"}
INTELLIGENCE_PATTERN = r"/api/intelligence(?:/([0-9a-f]{32})(?:/(review|cancel|decision))?)?"
WRITE_ONLY = {f"/api/intelligence/{{hex}}/{action}" for action in ("review", "cancel", "decision")}
TOKENS = {
    r"\d+": "{id}", "[0-9]+": "{id}", "[0-9a-f]{32}": "{hex}",
    "[a-f0-9]{32}": "{hex}", "[a-f0-9-]{36}": "{uuid}",
}
PATH_SAMPLE = {"{id}": "1", "{hex}": "a" * 32, "{uuid}": "1" * 36}
MATCH_PATHS = {"/api/snapshots/{id}/matches", "/api/snapshots/{id}/matches/{id}"}


def unclassified(discovered, registered):
    return discovered - registered, registered - discovered


def expand_path(pattern):
    """Expand finite path alternatives, keeping ID domains as symbolic segments."""
    for token, label in TOKENS.items():
        pattern = pattern.replace(token, label)
    parts = iter(re.findall(r"\{[a-z]+\}|\(\?:|[^()|?]+|.", pattern))

    def alternatives(nested=False):
        result, prefix = [], [""]
        previous = None
        for token in parts:
            if token in {"(", "(?:"}:
                before_group = prefix
                suffixes = alternatives(True)
                prefix = [a + b for a in prefix for b in suffixes]
            elif token == "?" and previous == ")":
                prefix = prefix + before_group
            elif token == "|":
                result += prefix
                prefix = [""]
            elif token == ")" and nested:
                return result + prefix
            elif re.fullmatch(r"(?:[a-zA-Z0-9/_-]|\{(?:id|hex|uuid)\})+", token):
                prefix = [a + token for a in prefix]
            else:
                raise ValueError(f"Unclassified route regex {pattern!r} at {token!r}")
            if token in {"(", "(?:"}:
                previous = ")"
            else:
                previous = token
        if nested:
            raise ValueError(f"Unclosed route regex group in {pattern!r}")
        return result + prefix

    paths = set(alternatives())
    if not paths or any(not path.startswith("/api/") for path in paths):
        raise ValueError(f"Unclassified API regex {pattern!r}")
    return paths


def path_values(pattern):
    for token, value in PATH_SAMPLE.items():
        pattern = pattern.replace(token, value)
    return pattern


def source(relative):
    return ast.parse((ROOT / relative).read_text(encoding="utf-8"), filename=relative)


def methods(tree, class_name):
    handler = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {node.name: node for node in handler.body if isinstance(node, ast.FunctionDef)}


def path_reference(node):
    return ((isinstance(node, ast.Name) and node.id == "path")
            or (isinstance(node, ast.Attribute) and node.attr == "path"
                and ast.unparse(node) in {"self.path", "parsed.path", "url.path"}))


def required_literal(expr):
    if not isinstance(expr, ast.Constant) or not isinstance(expr.value, str):
        raise ValueError(f"Unclassified dynamic dispatch {ast.unparse(expr)}")
    return expr.value


def api_branches(tree):
    """Review exact gateways; reject any other use of a request path in GET dispatch."""
    handler = methods(tree, "ApiHandler")
    branches = {}
    for name, reviewed in {
        "do_GET": {"urlparse(self.path)", "parsed.path.startswith('/api/')",
                   "parsed.path.startswith('/api/intelligence')",
                   "TYPED_SPORTING_PATH.fullmatch(parsed.path)",
                   "self._api_get(parsed.path, parse_qs(parsed.query, keep_blank_values=typed_sporting))",
                   "self._serve_static(parsed.path)",
                   "self._log_slow_request('GET', parsed.path, time.perf_counter() - started)"},
        "_api_get": {"path.startswith('/api/intelligence')", "self._intelligence(path, query=query)",
                     "{path}"},
        "_intelligence": set(),
    }.items():
        method = handler[name]
        dispatch_matches = set()
        if name == "_api_get":
            # The matcher is immediately consumed by the next top-level branch.
            for first, second in itertools.pairwise(method.body):
                if isinstance(first, ast.Assign) and isinstance(first.value, ast.Call):
                    call = first.value
                    if (ast.unparse(call.func) == "re.fullmatch" and len(call.args) == 2
                            and path_reference(call.args[1])):
                        if not isinstance(second, ast.If) or any(
                            ast.unparse(target) != ast.unparse(second.test) for target in first.targets
                        ):
                            raise ValueError(f"Unclassified matcher consumer at line {first.lineno}")
                        for path in expand_path(required_literal(call.args[0])):
                            register_branch(branches, path, second)
                        dispatch_matches.add(call)
        accepted_paths = set()
        for node in ast.walk(method):
            syntax = ast.unparse(node) if isinstance(node, (ast.Call, ast.Compare, ast.FormattedValue)) else None
            if syntax in reviewed:
                accepted_paths.update(n for n in ast.walk(node) if path_reference(n))
            if (isinstance(node, ast.Call) and ast.unparse(node.func) == "re.fullmatch"
                    and len(node.args) == 2 and path_reference(node.args[1])):
                pattern = required_literal(node.args[0])
                if name == "_api_get" and node not in dispatch_matches:
                    raise ValueError(f"Unclassified nested route matcher at line {node.lineno}")
                accepted_paths.add(node.args[1])
                if name != "_api_get":
                    paths = expand_path(pattern)
                    if name == "_intelligence":
                        if pattern != INTELLIGENCE_PATTERN:
                            raise ValueError(f"Review Intelligence GET/POST split for {pattern!r}")
                        paths -= WRITE_ONLY
                    for path in paths:
                        register_branch(branches, path, method)
            if (name == "_api_get" and isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                    and path_reference(node.test.left) and len(node.test.ops) == 1
                    and isinstance(node.test.ops[0], ast.Eq)):
                path = required_literal(node.test.comparators[0])
                accepted_paths.add(node.test.left)
                register_branch(branches, path, node)
        extra = [ast.unparse(node) for node in ast.walk(method) if path_reference(node) and node not in accepted_paths]
        if extra:
            raise ValueError(f"Unclassified {name} request path use: {extra}")
    return branches


def register_branch(branches, path, node):
    if not path.startswith("/api/") or path in branches:
        raise ValueError(f"Invalid or repeated API path {path!r}")
    branches[path] = node


def remote_paths(tree):
    remote = methods(tree, "RemoteHandler")
    for method_name, expected in (("do_GET", False), ("do_POST", True)):
        handler = remote[method_name]
        calls = [node for node in ast.walk(handler) if isinstance(node, ast.Call)
                 and ast.unparse(node.func) == "self._remote_request"]
        if (len(calls) != 1 or calls[0].args or len(calls[0].keywords) != 1
                or calls[0].keywords[0].arg != "write"
                or not isinstance(calls[0].keywords[0].value, ast.Constant)
                or calls[0].keywords[0].value.value is not expected):
            raise ValueError(f"Unclassified remote method policy in {method_name}")
    dispatch = remote["_dispatch_remote"]
    reviewed = {
        "urlsplit(self.path)", "len(self.path)", "(WRITE if write else READ).fullmatch(url.path)",
        "JOB.fullmatch(url.path)", "url.path.startswith(INTELLIGENCE)",
        "url.path.endswith('/player-analyst')", "scope_for_request(conn, url.path, {}, payload)",
        "url.path.endswith(('/sporting-reports', '/sporting-reports/attributes'))",
        "self._write_once(url.path, payload, body)", "url.path == '/api/status'",
        "scope_for_request(conn, url.path, {key: values[0] for key, values in query.items()}, payload)",
        "MEDIA.fullmatch(url.path)", "self._api_get(url.path, query)",
    }
    accepted = {ref for node in ast.walk(dispatch) if isinstance(node, (ast.Call, ast.Compare))
                and ast.unparse(node) in reviewed for ref in ast.walk(node) if path_reference(ref)}
    if any(path_reference(node) and node not in accepted for node in ast.walk(dispatch)):
        raise ValueError("Unclassified remote request path use in _dispatch_remote")
    paths = expand_path(remote_web.READ.pattern)
    if any(not remote_web.READ.fullmatch(path_values(path)) for path in paths):
        raise ValueError("Remote symbolic route does not match READ")
    return paths


def query_fields(node):
    """Return public query keys; computed access must have an explicit expansion."""
    fields = set()
    for part in ast.walk(node):
        if isinstance(part, ast.Call) and ast.unparse(part.func) == "query.get":
            key = part.args[0]
            if isinstance(key, ast.Name) and key.id == "param":
                dispatch = [sub for sub in ast.walk(node) if isinstance(sub, ast.DictComp)
                            and part in ast.walk(sub.value)]
                if (len(dispatch) != 1 or len(dispatch[0].generators) != 1
                        or ast.unparse(dispatch[0].generators[0].target) != "(key, param)"
                        or not isinstance(dispatch[0].generators[0].iter, ast.Tuple)):
                    raise ValueError(f"Unclassified computed query selector at line {part.lineno}")
                fields.update(required_literal(pair.elts[1]) for pair in dispatch[0].generators[0].iter.elts)
            else:
                fields.add(required_literal(key))
        if isinstance(part, ast.Subscript) and ast.unparse(part.value) == "query":
            fields.add(required_literal(part.slice))
        if (isinstance(part, ast.Compare) and len(part.ops) == 1
                and isinstance(part.ops[0], (ast.In, ast.NotIn)) and ast.unparse(part.comparators[0]) == "query"):
            fields.add(required_literal(part.left))
    return sorted(fields)


def enum_guard(node, variable):
    guards = [part.comparators[0] for part in ast.walk(node) if isinstance(part, ast.Compare)
              and ast.unparse(part.left) == variable and len(part.ops) == 1 and isinstance(part.ops[0], ast.NotIn)]
    if len(guards) == 1 and variable == "language" and ast.unparse(guards[0]) == "ATTRIBUTE_LANGUAGES":
        return ATTRIBUTE_LANGUAGES
    if len(guards) != 1 or not isinstance(guards[0], (ast.Set, ast.Tuple, ast.List)):
        raise ValueError(f"Unclassified guard for {variable!r} at line {node.lineno}")
    return sorted((ast.literal_eval(item) for item in guards[0].elts), key=str)


def choices(**dimensions):
    for values in itertools.product(*dimensions.values()):
        yield dict(zip(dimensions, values))


def variant(**dimensions):
    return ",".join(f"{key}={value}" for key, value in sorted(dimensions.items())) or "default"


def match_contract(branch, profile):
    views = [part.comparators[0] for part in ast.walk(branch) if isinstance(part, ast.Compare)
             and ast.unparse(part.left) == "view" and len(part.ops) == 1 and isinstance(part.ops[0], ast.In)]
    if len(views) != 1 or not isinstance(views[0], ast.Set):
        raise ValueError("Unclassified match view dispatcher")
    available = set(ast.literal_eval(views[0]))
    if available - MATCH_VIEWS.keys():
        raise ValueError("Unclassified typed match view")
    mixin = methods(source("atlas/server_query_matches.py"), "MatchQueryMixin")["_typed_match_response"]
    guard = mixin.body[0]
    if not isinstance(guard, ast.If) or ast.unparse(guard.test) != "self.remote_request" or not isinstance(guard.body[-1], ast.Return):
        raise ValueError("Unclassified remote access to typed match views")
    if profile == "remote.owner":
        return {"method": "GET", "fields": ["view"], "variants": ["view=omitted"],
                "denied_views": sorted(available)}
    view_fields = {view: sorted(MATCH_VIEWS[view][1]) for view in sorted(available)}
    variants = {"view=omitted", *(variant(view=view) for view in available - {"calendar", "participants"})}
    if "calendar" in available:
        variants.update(variant(view="calendar", fixture_state=state) for state in ("omitted", *FIXTURE_STATES))
    if "participants" in available:
        variants.update(variant(view="participants", player=state) for state in ("omitted", "selected"))
    return {"method": "GET", "fields": sorted({"view", *(field for fields in view_fields.values() for field in fields)}),
            "variants": sorted(variants), "view_fields": view_fields}


COLLECTIVE_PATH = "/api/careers/{id}/sporting-reports/collective"
TYPED_DIMENSIONS = {
    "indicator-catalog": {"family": ("all", "selected")},
    "career-context": {"mode": ("exact",)},
    "snapshot-catalog": {"mode": ("exact",)},
    "player-search": {"selection": ("name", "scouting", "team")},
    "player-snapshot-delta": {"metric": knowledge.VALUE_KEYS},
    "team-performance": {"selection": ("single", "comparison")},
    "rotation": {"scope": ("season", "all_seasons")},
    "competition-standings": {"selection": ("league", "competition")},
    "competition-context": {"selection": ("list", "competition")},
    "competition-rankings": {"metric": ("goals", "assists", "average_rating")},
}


def collective_variants(**other):
    for product in PRODUCTS:
        periods = ("disjoint",) if product == "evolution" else (*PERIODS, "semester1", "semester2")
        for period in periods:
            yield variant(product=product, period=period, **other)


def typed_contract(path, branch):
    calls = [node for node in ast.walk(branch) if isinstance(node, ast.Call)
             and ast.unparse(node.func) in {"self._typed_sporting_arguments", "self._typed_sporting_page"}]
    if not calls:
        return None
    if len(calls) != 1:
        raise ValueError(f"Unclassified typed sporting dispatcher: {path}")
    call, = calls
    scope = {"season_index", "snapshot_id"}
    if path == COLLECTIVE_PATH:
        if ast.unparse(call.args[1]) != "COLLECTIVE_FIELDS":
            raise ValueError("Unclassified collective filters")
        return {"method": "GET", "fields": sorted(scope | COLLECTIVE_FIELDS),
                "variants": sorted(collective_variants())}
    if ast.unparse(call.func) != "self._typed_sporting_page":
        raise ValueError(f"Unclassified typed page: {path}")
    fields = scope | {"limit", "offset", *ast.literal_eval(call.args[2])}
    dimensions = dict(TYPED_DIMENSIONS.get(path.rsplit("/", 1)[-1], {}))
    for keyword in call.keywords:
        if keyword.arg == "enums":
            dimensions.update(ast.literal_eval(keyword.value))
    return {"method": "GET", "fields": sorted(fields),
            "variants": sorted(variant(**options) for options in choices(**dimensions))}


def http_variants(path, branch):
    if path.startswith("/api/media/files/"):
        return {"default"}  # The format selector is the last path segment.
    fields = query_fields(branch)
    if "format" in fields:
        periods = (*PERIODS, "union") if "other_start_month" in fields else tuple(PERIODS)
        dimensions = {"format": enum_guard(branch, "output_format"), "period": periods}
        if "scope" in fields:
            dimensions |= {"scope": player_attribute_reports.SCOPES, "language": enum_guard(branch, "language")}
        if "view" in fields:
            dimensions["view"] = enum_guard(branch, "view")
        if "q" in fields:
            dimensions["search"] = ("omitted", "query")
        return {variant(**options) for options in choices(**dimensions)}
    if "view" in fields:
        views = [value if value is not None else "omitted" for value in enum_guard(branch, "view")]
        dimensions = {"view": views}
        if "snapshot_id" in fields:
            dimensions["cut"] = ("latest", "explicit")
        return {variant(**options) for options in choices(**dimensions)}
    if "semester" in fields:
        return {variant(semester=value) for value in enum_guard(branch, "semester")}
    if path.endswith("/player-comparison"):
        return {"selection=options", "selection=pair"}
    if "derived" in fields:
        return {"derived=full", "derived=stored"}
    if path.endswith("/report-cache"):
        from atlas.commission import PLAYER_REPORT_MODES

        return {variant(mode=mode) for mode in PLAYER_REPORT_MODES | {"match", "match_player", "next_match", "team_identity"}}
    if path.endswith(("/loans", "/transfers")):
        return {"season=current", "season=explicit"}
    if path.endswith(("/analysis/rotation", "/commission", "/chronology")):
        return {"cut=latest", "cut=explicit"}
    if "section" in fields:
        raise ValueError(f"Unclassified section selector in {path}")
    return {"default"}


def discover_http():
    desktop_tree = source("atlas/server_http.py")
    desktop = api_branches(desktop_tree)
    intelligence_fields = query_fields(methods(desktop_tree, "ApiHandler")["_intelligence"])
    remote = remote_paths(source("atlas/remote_web.py"))
    # The remote queue is read through _job_status instead of the desktop API.
    remote_only = {"/api/web/jobs/{uuid}"}
    missing = remote - desktop.keys() - remote_only
    if missing:
        raise ValueError(f"Remote route has no reviewed dispatch: {sorted(missing)}")
    found = {}
    for profile, paths in (("desktop.local", desktop), ("remote.owner", remote)):
        for path in paths:
            if path in desktop:
                branch = desktop[path]
                fields = query_fields(branch)
                contract = (match_contract(branch, profile) if path in MATCH_PATHS else
                            typed_contract(path, branch) or
                            {"method": "GET", "fields": fields, "variants": sorted(http_variants(path, branch))})
                if path.startswith("/api/intelligence"):
                    contract["nested_query_fields"] = intelligence_fields
            else:
                contract = {"method": "GET", "fields": [], "variants": ["default"]}
            found[(profile, path)] = contract
    return found


def list_tools(api, names):
    output = io.BytesIO()
    server = legacy.Stdio(api, output, names)
    server.message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": legacy.VERSIONS[0]}})
    server.message({"jsonrpc": "2.0", "method": "notifications/initialized"})
    descriptors, seen = [], set()
    request = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    while True:
        server.message(request)
        page = json.loads(output.getvalue().splitlines()[-1])["result"]
        descriptors.extend(page["tools"])
        if "nextCursor" not in page:
            break
        cursor = page["nextCursor"]
        if cursor in seen:
            raise RuntimeError("tools/list repeated its cursor")
        seen.add(cursor)
        request = request | {"id": request["id"] + 1, "params": {"cursor": cursor}}
    return server, output, descriptors


def catalogs():
    # Stub only the constructor's file/SQLite witness. The real access and
    # schema code runs, and an unexpected attempt to read data fails in tests.
    for scope, player in (("managed", None), ("player", 1)):
        api = legacy.SportsTools(FIXTURE.parent, "inventory", 1, 1, immutable=True, player=player)
        yield f"legacy.{scope}", api, api.tool_names
        for private_fields in (False, True):
            connection = Mock(spec=("execute", "close"))
            connection.execute.return_value = [(table,) for table in ("hybrid_writes", "cuts", "observations", "versions")]
            with patch.object(knowledge, "open_read", return_value=connection):
                catalog = knowledge.SportsKnowledge(api, private_fields=private_fields)
            access = "private" if private_fields else "read"
            with closing(catalog):
                yield f"evolution.{scope}.{access}", catalog, catalog.tool_names
    yield "commission.agent", bridge.Bridge(FIXTURE.parent), tuple(bridge.OPTIONS)


def enum_fields(schema, prefix=""):
    for field, spec in schema.get("properties", {}).items():
        path = prefix + field
        if "enum" in spec:
            yield path, spec["enum"]
        yield from enum_fields(spec, path + ".")


def report_variants(enums, props):
    periods = PERIODS | {"semester1": {"semester": 1}, "semester2": {"semester": 2},
                         "union": UNION}
    for fields in choices(report=enums["report"], section=[value for value in enums["section"] if value != "collective"],
                          period=periods,
                          scope=[None, *enums["scope"]], foundation=[None, *enums["foundation"]],
                          player=[False, True], search=[None, "query"], language=[None, *enums.get("language", ())]):
        if fields["report"] == "attributes" and fields["scope"] is None:
            continue  # Omission is the professional scope.
        args = {key: value for key, value in fields.items()
                if key not in {"period", "player", "search"} and value is not None}
        args.update(periods[fields["period"]])
        if fields["player"]:
            args["player_id"] = 1
        if fields["search"]:
            args["query"] = "sample"
        try:
            reports._selection(args)
        except QueryError:
            continue
        if set(args) - props.keys():
            raise ValueError(f"Report selector absent from exposed schema: {args}")
        yield variant(**{key: value for key, value in fields.items() if value is not None and value is not False})
    if "collective" in enums["section"]:
        if set(enums.get("product", ())) != set(PRODUCTS) or COLLECTIVE_FIELDS - props.keys():
            raise ValueError("Collective selector absent from exposed schema")
        yield from collective_variants(report="performance", section="collective")


def mcp_variants(name, schema, enabled):
    props = schema["properties"]
    enums = dict(enum_fields(schema))
    if name == "get_sporting_report":
        return set(report_variants(enums, props))
    if name == "get_data_provenance":
        # The proof's subject is scoped dynamically by the active catalog.
        return {variant(**{"receipt.tool": target}) for target in enabled if target in knowledge.TOOLS}
    if name == "list_matches":
        return {variant(fixture_state=state) for state in ("omitted", *enums["fixture_state"])}
    if name == "get_current_squad":
        return {variant(section=section, **({"position": "required"} if section == "depth"
                                             else {"position": "omitted"})) for section in enums["section"]}
    if name == "get_indicator_catalog":
        return {variant(family=selection) for selection in ("all", "selected")}
    if name == "get_rotation_report":
        return {variant(scope=value) for value in ("season", "all_seasons")}
    if name == "get_competition_context":
        return {variant(selection="list"), variant(selection="competition"), variant(section="groups")}
    if name == "get_competition_standings":
        return {variant(selection=selection) for selection in ("league", "competition")}
    product = {field: values for field, values in enums.items() if field != "posicao"}
    optional = {
        "get_match_statistics": {"selection": ("all", "player")},
        "get_tactical_metrics": {"selection": ("fixture", "period")},
        "get_team_performance": {"selection": ("single", "comparison")},
        "fundamento": {"period": ("season", "month", "interval")},
    }
    product.update(optional.get(name, {}))
    return {variant(**fields) for fields in choices(**product)
            if not (name == "get_match_statistics" and fields["selection"] == "player"
                    and fields["section"] != "participants")}


def discover_mcp():
    found = {}
    for profile, api, names in catalogs():
        _, _, descriptors = list_tools(api, names)
        for descriptor in descriptors:
            name, schema = descriptor["name"], descriptor["inputSchema"]
            key = (profile, name)
            if key in found or descriptor["annotations"].get("readOnlyHint") is not True:
                raise ValueError(f"Repeated or unclassified tool: {profile} {name}")
            found[key] = {
                "fields": sorted(schema["properties"]), "required": sorted(schema["required"]),
                "enums": {field: sorted(values) for field, values in enum_fields(schema)},
                "schema_hash": legacy.digest([schema, descriptor.get("outputSchema")]),
                "descriptor_hash": legacy.digest(descriptor),
                "protocol_versions": list(legacy.VERSIONS),
                "variants": sorted(mcp_variants(name, schema, names)),
            }
    return found


def registered_contracts(manifest, channel):
    found = {}
    for record in manifest[channel]:
        for group in record["contracts"]:
            for profile in group["profiles"]:
                key = (profile, record["operation"])
                if key in found:
                    raise ValueError(f"Repeated registered {channel} contract: {key}")
                found[key] = {field: value for field, value in group.items() if field != "profiles"}
    return found


def entries(channel, contracts):
    return {f"{channel}:{profile}:{operation}:{value}" for (profile, operation), spec in contracts.items()
            for value in spec["variants"]}


def paired_entries(manifest):
    if manifest.get("verified_pairs") != []:
        raise ValueError("verified_pairs requires a functional proof contract")
    return set()


def inventory_rows(manifest):
    """Flatten registrations for coverage consumers without claiming equivalence."""
    for channel in ("http", "mcp"):
        for record in manifest[channel]:
            metadata = {key: value for key, value in record.items() if key != "contracts"}
            for group in record["contracts"]:
                for profile, value in itertools.product(group["profiles"], group["variants"]):
                    yield metadata | {"channel": channel, "profile": profile, "variant": value,
                                      "id": f"{channel}:{profile}:{record['operation']}:{value}"}


def pending_pairs(manifest):
    pending = defaultdict(set)
    verified = paired_entries(manifest)
    for row in inventory_rows(manifest):
        if row["state"] != "excluded" and row["id"] not in verified:
            pending[(row["channel"], row["profile"], row["family"])].add(row["id"])
    return dict(pending)


OPTION_FAMILY = {
    "elenco": "C", "base": "E", "tatica": "D", "perfil": "C", "comissao": "D",
    "taxas": "B", "desempenho": "C", "evolucao": "C", "partida": "B",
    "transferencias": "E", "mes": "D", "cobertura": "A", "jogos": "B",
    "buscar": "C", "pe": "C", "situacao": "E", "fundamento": "B",
}
OPTION_CANDIDATES = {
    "elenco": ("M17",), "base": ("M28",), "tatica": ("M17", "M25"),
    "perfil": ("M08",), "comissao": ("M09",), "taxas": ("M01", "M11"),
    "desempenho": ("M11",), "evolucao": ("M10",), "partida": ("M05", "M06"),
    "transferencias": ("M27",), "mes": ("M01", "M20"), "cobertura": ("M13",),
    "jogos": ("M04",), "buscar": ("M07",), "pe": ("M08",),
    "situacao": ("M08", "M28"), "fundamento": ("M01", "M11"),
}


def candidate_targets(manifest):
    """Resolve symbolic H/M references to concrete registered profile variants."""
    rows = list(inventory_rows(manifest))
    by_reference = defaultdict(list)
    for row in rows:
        if row["state"] != "excluded" and not player_bound(row):
            by_reference[(row["channel"], row["inventory_id"])].append(row)
    resolved = {}
    for row in rows:
        opposite = "mcp" if row["channel"] == "http" else "http"
        targets = {target["id"] for reference in row["candidate_refs"]
                   for target in by_reference[(opposite, reference)]
                   if candidate_compatible(row, target)}
        resolved[row["id"]] = sorted(targets)
    return resolved


def player_bound(row):
    return row["profile"] == "legacy.player" or ".player." in row["profile"]


def candidate_compatible(first, second):
    if first["state"] == "excluded" or player_bound(first):
        return False
    http, mcp = (first, second) if first["channel"] == "http" else (second, first)
    if http["operation"] == COLLECTIVE_PATH or "section=collective" in mcp["variant"]:
        return (http["operation"] == COLLECTIVE_PATH and http["profile"] == "desktop.local"
                and mcp["variant"] == f"{http['variant']},report=performance,section=collective")
    name = http["operation"].rsplit("/", 1)[-1]
    if name == "competition-standings":
        return mcp["variant"] == http["variant"]
    if name == "competition-groups":
        return mcp["variant"] == variant(section="groups")
    if name == "competition-rankings":
        return mcp["variant"] == f"{http['variant']},section=full"
    if "/sporting-reports/" in http["operation"]:
        if name in {"squad-registrations", "squad-context"}:
            return mcp["variant"].endswith(http["variant"])
        if name == "player-search":
            return (mcp["inventory_id"] == "M26" or
                    mcp["inventory_id"] == "M07" and http["variant"] == variant(selection="name"))
        if name in TYPED_DIMENSIONS or name in {"player-profile", "player-history", "player-performance",
                                                "player-analysis", "youth-observations"}:
            return mcp["variant"] == http["variant"]
    if http["inventory_id"] == "H41" and http["variant"] == "view=roster":
        return mcp["inventory_id"] not in {"M29", "M30"}
    if mcp["inventory_id"] == "OPTION:fundamento":
        period = dict(part.split("=", 1) for part in mcp["variant"].split(","))["period"]
        return http["inventory_id"] == "H33" and http["variant"] == variant(format="json", period=period, view="snapshot")
    if http["operation"] in MATCH_PATHS and http["variant"] != "view=omitted":
        selector = dict(part.split("=", 1) for part in http["variant"].split(","))
        mcp_ref = mcp["inventory_id"]
        view = selector["view"]
        if view == "calendar":
            return mcp_ref == "M04" and mcp["variant"] == variant(fixture_state=selector["fixture_state"])
        if view == "tactics":
            selection = "period" if http["inventory_id"] == "H42" else "fixture"
            return mcp_ref == "M25" and mcp["variant"] == variant(selection=selection)
        if view in {"teams", "participants", "report"}:
            selection = "player" if selector.get("player") == "selected" else "all"
            return mcp_ref == "M06" and mcp["variant"] == variant(section=view, selection=selection)
        return (view == "summary" and mcp_ref == "M05") or (view == "comparison" and mcp_ref == "M16")
    return True


def seed_operations():
    seed = (ROOT / "docs/superpowers/plans/2026-12-24-atlas-inventario.md").read_text(encoding="utf-8")
    families = {}
    http = {}
    for ref, family, route in re.findall(r"^\| (H\d{2}) \| ([A-FO]) \|[^`\r\n]*`([^`]+)`", seed, re.MULTILINE):
        families[ref] = family
        http[ref] = {route.replace("{job}", "{hex}")}
    http["H01"] = {f"/api/media/files/{{id}}/{kind}" for kind in ("cache", "thumb", "original")}
    http["H02"] = {"/api/intelligence", "/api/intelligence/{hex}"}
    http["REMOTE-JOB-STATUS"] = {"/api/web/jobs/{uuid}"}
    families["REMOTE-JOB-STATUS"] = "O"
    mcp = {ref: {tool} for ref, tool in re.findall(r"^\| (M\d{2}) \| `([^`]+)`", seed, re.MULTILINE)}
    mcp.update({f"LEGACY:{name}": {name} for name in legacy.DESCRIPTIONS})
    mcp.update({f"OPTION:{name}": {name} for name in OPTION_FAMILY})
    mcp["EXTRA:get_data_provenance"] = {"get_data_provenance"}
    families.update({f"OPTION:{name}": family for name, family in OPTION_FAMILY.items()})
    return families, {"http": http, "mcp": mcp}


def validate_manifest(manifest):
    errors = []
    if not isinstance(manifest, dict) or not {"version", "http", "mcp", "verified_pairs"} <= manifest.keys():
        return ["manifest missing required root fields"]
    valid_families = set("ABCDEF") | {"O"}
    valid_states = {"pending", "excluded"}
    if manifest["verified_pairs"] != []:
        errors.append("verified_pairs requires a functional proof contract")
    proof_tree = source("tests/test_sports_surface_inventory.py")
    proof_names = {f"{node.name}.{child.name}" for node in proof_tree.body if isinstance(node, ast.ClassDef)
                   for child in node.body if isinstance(child, ast.FunctionDef)}
    families, seed = seed_operations()
    known_refs = seed["http"].keys() | seed["mcp"].keys()
    for channel in ("http", "mcp"):
        for record in manifest[channel]:
            operation = record.get("operation")
            for field in ("inventory_id", "operation", "family", "state", "proof", "contracts", "candidate_refs"):
                if field not in record:
                    errors.append(f"{channel} record missing {field}")
            for field in ("origin", "cut_policy", "order"):
                if not isinstance(record.get(field), str) or not record[field].strip():
                    errors.append(f"invalid {field}: {operation}")
            for field in ("key", "dimensions", "exceptions"):
                if not isinstance(record.get(field), list) or (field == "key" and not record[field]):
                    errors.append(f"invalid {field}: {operation}")
            reference = record.get("inventory_id")
            if reference not in seed[channel]:
                errors.append(f"unknown inventory id: {operation} {reference}")
            elif operation not in seed[channel][reference]:
                errors.append(f"seed operation mismatch: {operation} {reference}")
            expected_family = families.get(reference)
            if expected_family is not None and expected_family != record.get("family"):
                errors.append(f"seed family mismatch: {operation}")
            if record.get("family") not in valid_families:
                errors.append(f"invalid family: {record.get('operation')}")
            if record.get("state") not in valid_states:
                errors.append(f"invalid state: {record.get('operation')}")
            if (expected_family != "O" or record.get("family") != "O") and record.get("state") == "excluded":
                errors.append(f"sports capability excluded: {record.get('operation')}")
            if record.get("family") == "O" and record.get("state") == "excluded" and not record.get("exclusion"):
                errors.append(f"excluded record missing reason: {record.get('operation')}")
            proof = str(record.get("proof", "")).removeprefix("tests.test_sports_surface_inventory.")
            if proof not in proof_names:
                errors.append(f"invalid proof: {record.get('operation')} {record.get('proof')}")
            for reference in record.get("candidate_refs", []):
                if reference not in known_refs:
                    errors.append(f"unknown candidate reference {reference}: {record.get('operation')}")
            for group in record.get("contracts", []):
                missing = [field for field in ("profiles", "variants", "fields") if field not in group]
                if missing:
                    errors.append(f"contract missing {','.join(missing)}: {record.get('operation')}")
                if not group.get("profiles") or not group.get("variants"):
                    errors.append(f"empty profiles or variants: {record.get('operation')}")
                if group.get("candidate_refs", []) != record.get("candidate_refs", []):
                    errors.append(f"contract candidate references mismatch: {record.get('operation')}")
    return errors


def load_manifest():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def assert_inventory_current(manifest):
    """Compare discovered contracts and registered contracts in both directions."""
    errors = validate_manifest(manifest)
    if errors:
        raise AssertionError("Invalid capability manifest:\n" + "\n".join(errors))
    candidate_targets(manifest)
    actual_http, actual_mcp = discover_http(), discover_mcp()
    expected_http = registered_contracts(manifest, "http")
    expected_mcp = registered_contracts(manifest, "mcp")
    differences = []
    for channel, actual, expected in (("http", actual_http, expected_http), ("mcp", actual_mcp, expected_mcp)):
        for key in sorted(actual.keys() - expected.keys()):
            differences.append(f"unregistered {channel} {key}")
        for key in sorted(expected.keys() - actual.keys()):
            differences.append(f"obsolete {channel} {key}")
        for key in sorted(actual.keys() & expected.keys()):
            for field, value in actual[key].items():
                if expected[key].get(field) != value:
                    differences.append(f"changed {channel} {key} {field}")
    if differences:
        raise AssertionError("Capability manifest drift:\n" + "\n".join(differences))
    return actual_http, actual_mcp
