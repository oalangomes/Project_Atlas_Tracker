"""Opt-in Atlas consumer for the individual dossier pilot on a sealed H cut."""
from copy import deepcopy

from scripts.atlas_sports_mcp import encode

from .player_analyst import _json_object


PLAYER_TOOLS = frozenset({"get_player_profile", "get_player_history", "get_player_performance",
                          "compare_player_periods", "compare_snapshots", "compare_players", "get_player_analysis"})
TOOLS = PLAYER_TOOLS | {"get_current_squad", "get_data_quality_report"}


class DossierEvidenceError(ValueError):
    """The dossier cannot use the selected evidence."""


def analytical_evidence(evidence, call, requests):
    """Supply the agent with ready-to-interpret products and verified provenance."""
    packets = {}
    for label, tool, filters in requests:
        page = call(tool, filters)
        if page["status"] == "unavailable":
            packets[label] = {"status": "unavailable", "warnings": page["warnings"]}
            continue
        items = []
        for evidence_id in evidence.capture(tool, page).values():
            selection = {"evidence_id": evidence_id, "field": "value"}
            items.append(evidence.resolve(selection, {(evidence_id, "value")}))
        packets[label] = {"status": page["status"], "warnings": page["warnings"], "items": items}
    return packets


def opencode_pages(stdout):
    """Read actual completed MCP tool events from one isolated OpenCode capture."""
    pages, sessions = [], set()
    for line in stdout.splitlines():
        if not line.strip():
            continue
        event = _json_object(line)
        if event["type"] != "tool_use" or event["part"]["state"]["status"] != "completed":
            continue
        part = event["part"]
        tool = part["tool"].removeprefix("atlas_")
        if part["tool"] != f"atlas_{tool}" or tool not in TOOLS:
            raise DossierEvidenceError("unexpected_tool")
        sessions.add(event["sessionID"])
        state = part["state"]
        response = _json_object(state["output"])
        query = {key: value for key, value in state["input"].items()
                 if key not in {"cursor", "limit", "expected_revision"}}
        if encode(query) != encode((response.get("context") or {}).get("query_parameters")):
            raise DossierEvidenceError("event_query_mismatch")
        pages.append((tool, response))
    if len(sessions) != 1 or not all(sessions):
        raise DossierEvidenceError("invalid_capture")
    return pages


def _page_items(page):
    items = page["data"]["items"]
    sources = {ref["reference_id"]: ref for ref in page["provenance"]}
    if len(sources) != len(page["provenance"]) or len(sources) != len(items):
        raise DossierEvidenceError("invalid_provenance")
    keys = set()
    for item in items:
        ref = sources.get(item["reference_id"])
        if ref is None or ref["item_id"] != item["item_id"] or item["reference_id"] in keys:
            raise DossierEvidenceError("invalid_provenance")
        keys.add(item["reference_id"])
        yield item, ref


class DossierEvidence:
    def __init__(self, scope, player, call):
        self.scope = dict(scope)
        self.player = player
        self.call = call
        self.revision = None
        self._queries = {}
        self._items = {}
        self._ids = {}
        self._verified = {}

    def _context(self, tool, page):
        if page["schema_version"] != "2.0" or page["status"] not in {"ok", "partial", "empty"}:
            raise DossierEvidenceError(page.get("error", {}).get("code", "unusable_mcp_response"))
        context = page["context"]
        query = context["query_parameters"]
        if (context["layout"] != "H" or any(encode(context.get(k)) != encode(v) or encode(query.get(k)) != encode(v)
                                              for k, v in self.scope.items())
                or (tool in PLAYER_TOOLS and query.get("player_id") != self.player)):
            raise DossierEvidenceError("scope_mismatch")
        if self.revision is not None and context["data_revision"] != self.revision:
            raise DossierEvidenceError("revision_changed")
        return context

    def _replay(self, tool, context):
        query = context["query_parameters"]
        key = tool, encode(query), context["data_revision"]
        if key not in self._queries:
            # Cursor tokens belong to the issuing MCP process. Start from the
            # normalized query and follow the cursors of this verification process.
            args = {**query, "expected_revision": context["data_revision"]}
            rows, cursors = {}, set()
            cursor = None
            while True:
                page = self.call(tool, args | ({"cursor": cursor} if cursor else {}))
                if encode(self._context(tool, page)) != encode(context):
                    raise DossierEvidenceError("context_mismatch")
                for item, ref in _page_items(page):
                    if item["reference_id"] in rows:
                        raise DossierEvidenceError("duplicate_reference")
                    rows[item["reference_id"]] = (item, ref)
                cursor = page["data"]["next_cursor"]
                if cursor is None:
                    break
                if cursor in cursors:
                    raise DossierEvidenceError("repeated_cursor")
                cursors.add(cursor)
            self._queries[key] = rows
        return self._queries[key]

    def capture(self, tool, page):
        """Bind the delivered values to current canonical items before indexing them."""
        if tool not in TOOLS:
            raise DossierEvidenceError("unexpected_tool")
        try:
            context = self._context(tool, page)
            canonical = self._replay(tool, context)
            rows = list(_page_items(page))
            for item, ref in rows:
                pair = canonical.get(item["reference_id"])
                if pair is None or encode(pair) != encode((item, ref)):
                    raise DossierEvidenceError("mcp_value_mismatch")
        except (KeyError, TypeError, AttributeError) as exc:
            raise DossierEvidenceError("invalid_mcp_envelope") from exc

        self.revision = context["data_revision"]
        ids = {}
        for item, ref in rows:
            reference_id = item["reference_id"]
            evidence_id = self._ids.setdefault(reference_id, f"E{len(self._ids) + 1}")
            self._items[evidence_id] = deepcopy((tool, context, item, ref))
            ids[item["item_id"]] = evidence_id
        return ids

    def receipt(self, evidence_id):
        if evidence_id not in self._items:
            raise DossierEvidenceError("unknown_evidence")
        tool, context, item, ref = self._items[evidence_id]
        request = {"tool": tool, "item_id": item["item_id"], "reference_id": item["reference_id"],
                   "data_revision": context["data_revision"], "query_parameters": context["query_parameters"]}
        if evidence_id not in self._verified:
            reply = self.call("get_data_provenance", deepcopy(request))
            if (reply["status"] != "ok" or (reply.get("data") or {}).get("verified") is not True
                    or encode(reply["context"]) != encode(context) or encode(reply["provenance"]) != encode([ref])):
                raise DossierEvidenceError(reply.get("error", {}).get("code", "receipt_not_verified"))
            self._verified[evidence_id] = {"request": request, "response": reply}
        return deepcopy(self._verified[evidence_id])

    def resolve(self, proposal, allowed):
        """Resolve one selector against the source and fields approved for its slot."""
        if not isinstance(proposal, dict) or proposal.keys() != {"evidence_id", "field"}:
            raise DossierEvidenceError("invalid_selector")
        evidence_id, field = proposal["evidence_id"], proposal["field"]
        if not isinstance(evidence_id, str) or not isinstance(field, str):
            raise DossierEvidenceError("invalid_selector")
        if evidence_id not in self._items:
            raise DossierEvidenceError("unknown_evidence")
        if (evidence_id, field) not in allowed:
            raise DossierEvidenceError("field_not_allowed")
        _, _, item, ref = self._items[evidence_id]
        value = item
        if field.split(".", 1)[0] not in {"value", "denominator"}:
            raise DossierEvidenceError("field_not_allowed")
        for key in field.split("."):
            if not isinstance(value, dict) or key not in value:
                raise DossierEvidenceError("field_missing")
            value = value[key]
        self.receipt(evidence_id)
        metadata = {key: item[key] for key in ("metric_id", "metric_version", "value_kind", "unit",
                                                "coverage", "denominator", "reference_id")}
        return deepcopy({"selector": proposal, "value": value,
                         "value_status": "unavailable" if value is None else "available",
                         "source": ref["source"], **metadata})
