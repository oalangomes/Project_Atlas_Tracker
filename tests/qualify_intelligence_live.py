"""Live Luna qualification. Only temporary Commission editions, never a database copy."""
import argparse
from contextlib import closing
from datetime import date, timedelta
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from urllib.parse import urlencode

from atlas.sports_read_identity import HEADER as SPORTS_READ_HEADER, compare_identity, start_runtime

if __name__ == "__main__":
    start_runtime()

from atlas.intelligence import DEFAULT_MODELS, DEFAULT_TIMEOUT, Department
from atlas.intelligence_engine import local_models
from atlas.intelligence_investigation import open_investigation
from atlas.intelligence_products import _Products
from atlas.report_rates import RATE_GROUPS
from scripts.atlas_sports_knowledge import ReadOnlyAuthority, SportsKnowledge, VERSION
from scripts.atlas_sports_mcp import MAX_RESPONSE, SportsTools, Stdio, ToolError
from tests.qualify_intelligence_investigation import WINDOW_TURNS, complete, control
from tests.sports_parity import (compare_report_details, diff, index_unique, recompose_fixture_parts, recompose_markdown,
                                 strict_json_loads)


WORKSPACE = "ws_f5151a33099c"
QUESTIONS = {
    "control": "Qual é o clube que estamos comandando e em que momento da temporada estamos?",
    "C01": "Qual é o diagnóstico atual do nosso time?",
    "C02": "Se você assumisse hoje como meu auxiliar técnico, quais seriam suas três principais preocupações?",
    "C03": "Existe alguma coisa nos dados do Atlas que eu provavelmente ainda não percebi e que deveria considerar nas próximas decisões?",
}
CURRENT = (
    ("question", "Se a janela fechasse hoje, você estaria confortável com nosso elenco?"),
    ("question", "Você considerou as alternativas que temos na base?"),
    ("preference", "Quero priorizar o desenvolvimento dos jovens e evitar contratações desnecessárias. Isso muda sua recomendação?"),
    ("question", "Quais evidências sustentam essa conclusão? O que poderia fazer você mudar de opinião?"),
)
SPORTS_QUESTIONS = {
    "sports-01-perception": "Tenho a impressão de que o MacKenzie praticamente não jogou em dezembro. Estou enganado? E quando jogou, foi útil?",
    "sports-02-production": "Quais jogadores estão realmente produzindo ofensivamente, considerando o tempo que passam em campo? Tem alguém merecendo mais oportunidades?",
    "sports-03-creation": "Quem está criando mais oportunidades para os companheiros? Quero entender se estamos confundindo volume de passes com capacidade de criação.",
    "sports-04-consistency": "Quais jogadores são mais confiáveis? Quero diferenciar quem joga bem regularmente de quem teve uma ou duas partidas excepcionais.",
    "sports-05-opponents": "Estamos sendo injustos com algum jogador que enfrentou adversários mais fortes? Considere também a qualidade dos companheiros que entraram em campo.",
    "sports-06-fullbacks": "Estou em dúvida sobre nossas laterais. Precisamos contratar alguém ou temos soluções internas? Investigue antes de recomendar.",
    "sports-07-robertson": "Faça uma avaliação completa do Robertson. Quero saber onde ele contribui, onde deixa a desejar e se merece manter o espaço que vem recebendo.",
    "sports-08-defense": "Quem está entregando mais defensivamente? Considere recuperação de posse, desarmes, interceptações, duelos e falhas, respeitando a posição de cada jogador.",
    "sports-09-keepers": "Como estão nossos goleiros? Os gols sofridos refletem problemas individuais ou a qualidade das oportunidades que estamos permitindo?",
    "sports-10-save-passing": "Quais jogadores oferecem mais variedade na distribuição da bola? Analise os diferentes tipos de passes disponíveis e explique o que isso significa para nossa equipe.",
    "sports-11-monthly-change": "Compare novembro e dezembro. Quem melhorou, quem caiu de rendimento e quais mudanças realmente merecem nossa atenção?",
    "sports-12-decisions": "Se você fosse minha comissão técnica, quais seriam as três decisões esportivas mais importantes que eu deveria tomar agora? Investigue e justifique.",
}
SPORTS_CONVERSATION = (
    ("question", "O que você acha das nossas opções para a lateral esquerda?"),
    ("observation", "Não concordo totalmente. Acho que o MacKenzie está sendo subestimado. Confira isso."),
    ("preference", "E se dermos mais oportunidades para ele antes de contratar?"),
    ("question", "Qual seria sua recomendação final e quais indicadores deveríamos acompanhar para rever essa decisão?"),
)
SPORTS_RETROSPECTIVE = ("retrospective", "À luz do corte posterior, como você avalia o que concluiu naquela conversa? O que mudou e o que continua sem comprovação?")


def api(path, *, with_identity=False):
    with closing(HTTPConnection("127.0.0.1", 8765, timeout=60)) as conn:
        conn.request("GET", "/api/" + path)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"atlas_http_{response.status}")
        payload = strict_json_loads(response.read())
        if not with_identity:
            return payload
        header = response.getheader(SPORTS_READ_HEADER)
        try:
            identity = strict_json_loads(header) if header is not None else None
        except ValueError:
            identity = None
        return payload, identity if isinstance(identity, dict) else None


def identity(authority):
    status = api("status")
    generation = authority.current()
    if (status["watcherActive"] is not True or generation.format != "H"
            or generation.path != Path(status["databasePath"]).resolve()
            or authority.workspace_id() != WORKSPACE or status["workspace"]["id"] != WORKSPACE):
        raise RuntimeError("active_workspace_mismatch")
    cut = api("careers/1")["latestSnapshot"]
    if (cut["career_id"] != 1 or cut["managed_team_name"] != "Plymouth Argyle"
            or cut["import_status"] not in ("valid", "degraded")):
        raise RuntimeError("career_mismatch")
    scope = dict(workspace=WORKSPACE, career_id=1, season_index=cut["season_index"], snapshot_id=cut["id"])
    source = {k: cut[k] for k in ("career_date", "content_hash", "import_sequence", "managed_team_ea_id", "import_status")}
    source["matchstats_revision"] = status["matchStats"]["revision"]
    source["runtime"] = status.get("sportsReadIdentity")
    return generation, scope, source


def season_filters(cut):
    start, end = cut["period_start"], cut["career_date"]
    if not start or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("invalid_season")
    return dict(team_id=cut["club"], from_date=start, through_date=end)


def check_read(packet, key, name, **filters):
    rows = packet.read(key, name, **filters)
    status = packet.evidence[key]["status"]
    if not rows or status not in ("ok", "partial"):
        raise RuntimeError(f"{name}:{status}:no_evidence")
    return rows


def probe(service, scope, cut, log, hold=0):
    legacy = SportsTools(service.database, WORKSPACE, 1, scope["snapshot_id"])
    with closing(SportsKnowledge(legacy, authority=service.authority)) as catalog:
        packet = _Products(catalog, scope, Event())
        started = monotonic()
        before = catalog._data_version()
        readings = []
        packet.on_page = lambda page: readings.append(page.get("error", {}).get("code", page["status"]))
        try:
            check_read(packet, "context", "get_career_context")
            check_read(packet, "squad", "get_current_squad", team_id=cut["club"], section="composition")
            matches = check_read(packet, "matches", "list_matches", **season_filters(cut))
            completed = [int(m["item_id"]) for m in matches if m["value"]["fixture_state"] == "completed"]
            if not completed:
                raise RuntimeError("no_completed_fixture")
            check_read(packet, "details", "get_match_details", fixture_id=completed[-1])
            check_read(packet, "quality", "get_data_quality_report")
            last = date.fromisoformat(cut["career_date"]).replace(day=1) - timedelta(days=1)
            month = max(last.isoformat(), cut["period_start"])[:7]
            check_read(packet, "report", "get_sporting_report", report="performance", section="summary", month=month)
            if hold:
                scan = api("media/status")["progress"]["finishedAt"]
                sleep(hold)
                latest = api("media/status")["progress"]["finishedAt"]
                log("media", before=scan, after=latest)
                check_read(packet, "after", "get_career_context")
                if not latest or scan == latest:
                    raise RuntimeError("media_cycle_not_observed")
        finally:
            log("probe", before=before, after=catalog._data_version(), revision=packet.revision, pages=readings,
                elapsed_ms=round((monotonic() - started) * 1000),
                reads={k: [v["status"], len(v["items"])] for k, v in packet.evidence.items()})


def native(context, route="", *, with_identity=False, **filters):
    params = {k: context[k] for k in ("season_index", "snapshot_id")}
    return api("careers/1/sporting-reports" + route + "?" + urlencode(params | filters), with_identity=with_identity)


def _require_same_identity(left, right):
    verdict = compare_identity(left, right)
    if verdict != "comparable":
        raise RuntimeError("sports_read_identity_" + verdict)


def _entity_rows(section, mapping):
    return [{"section": section, "key": key, "value": value} for key, value in mapping.items()]


def _assert_rows(log, case, expected, actual):
    differences = compare_report_details(expected, actual)
    if differences:
        log(case, differences=differences)
        raise RuntimeError(case)


def _stdio_page(catalog, name, args, cancelled):
    output = BytesIO()
    Stdio(catalog, output).run_call(1, name, args, cancelled)
    wire = output.getvalue()
    if len(wire) > MAX_RESPONSE:
        raise RuntimeError("envelope_limit")
    reply = strict_json_loads(wire)
    if reply["jsonrpc"] != "2.0" or reply["id"] != 1:
        raise RuntimeError("invalid_jsonrpc_response")
    result = reply["result"]
    content = result["content"]
    if len(content) != 1 or content[0]["type"] != "text":
        raise RuntimeError("invalid_mcp_content")
    page = strict_json_loads(content[0]["text"])
    if diff(page, result["structuredContent"]):
        raise RuntimeError("mcp_content_mismatch")
    if result["isError"] or page["schema_version"] != VERSION:
        raise RuntimeError("mcp_read_failed")
    return page


def _report_rows(items):
    rows = []
    for item in items:
        section, separator, key = item["item_id"].partition(":")
        if not section or not separator or not key:
            raise RuntimeError("invalid_report_item_id")
        rows.append({"section": section, "key": key, "value": item["value"]})
    return recompose_fixture_parts(rows)


def _markdown_parts(rows):
    values = []
    for row in rows:
        value = row["value"]
        if (row["section"] != "markdown" or value.keys() != {"index", "fileName", "content"}
                or type(value["index"]) is not int or row["key"] != str(value["index"])):
            raise ValueError("invalid_markdown_part")
        values.append(value)
    return recompose_markdown(values)


def _compact_monthly_player(row, career_id, month):
    value = row["value"]
    player_id = value.get("playerEaId")
    if (type(player_id) is not int or row["key"] != f"{player_id}:{month}"
            or value.get("month") != month or "identity" not in value):
        raise ValueError("invalid_monthly_player_identity")
    identity = value["identity"]
    # A null identity is part of the monthly reader contract when no incarnation was resolved.
    if identity is not None:
        fields = {"key", "eaPlayerId", "firstSnapshotId", "firstCareerDate", "reusedEaId", "method"}
        if not isinstance(identity, dict) or identity.keys() != fields:
            raise ValueError("invalid_monthly_player_identity")
        first_snapshot = identity["firstSnapshotId"]
        if (type(identity["eaPlayerId"]) is not int or identity["eaPlayerId"] != player_id
                or type(first_snapshot) is not int or first_snapshot < 1
                or identity["key"] != f"{career_id}:{player_id}:{first_snapshot}"
                or type(identity["reusedEaId"]) is not bool
                or identity["method"] != "observed_name_birthdate_nationality"):
            raise ValueError("invalid_monthly_player_identity")
        first_date = identity["firstCareerDate"]
        try:
            canonical_date = date.fromisoformat(first_date).isoformat()
        except (TypeError, ValueError):
            raise ValueError("invalid_monthly_player_identity") from None
        if first_date != canonical_date:
            raise ValueError("invalid_monthly_player_identity")
    return row | {"value": {key: entry for key, entry in value.items() if key != "identity"}}


def compare_reports(service, scope, cut, log):
    """Compare HTTP and MCP projections after each page proves a matching read identity."""
    try:
        _compare_reports(service, scope, cut, log)
    except (AttributeError, IndexError, KeyError, TypeError):
        raise RuntimeError("invalid_report_shape") from None


def _compare_reports(service, scope, cut, log):
    start = cut["period_start"][:7]
    end = cut["career_date"][:7]
    last = (date.fromisoformat(cut["career_date"]).replace(day=1) - timedelta(days=1)).isoformat()[:7]
    legacy = SportsTools(service.database, WORKSPACE, 1, scope["snapshot_id"])
    with closing(SportsKnowledge(legacy, authority=service.authority)) as catalog:
        cancelled = Event()
        packet = _Products(catalog, scope, cancelled)
        check_read(packet, "context", "get_career_context")

        def read(expected_identity, **filters):
            tool = "get_sporting_report"
            query = scope | filters
            args = query | {"limit": 50, "expected_revision": packet.revision}
            rows, cursors, item_ids = [], set(), set()

            def check_context(context):
                _require_same_identity(expected_identity, context["read_identity"])
                if context["data_revision"] != packet.revision:
                    raise RuntimeError("local_revision_mismatch")
                if (context["layout"] != "H" or context["query_parameters"] != query
                        or any(context.get(key) != value for key, value in scope.items())):
                    raise RuntimeError("invalid_report_context")

            while True:
                page = _stdio_page(catalog, tool, args, cancelled)
                check_context(page["context"])
                items, proofs = page["data"]["items"], page["provenance"]
                cursor = page["data"]["next_cursor"]
                if page["status"] not in {"ok", "partial", "empty"} or (page["status"] == "empty") != (not items):
                    raise RuntimeError("invalid_report_status")
                if cursor is not None:
                    if type(cursor) is not str or not cursor or cursor in cursors:
                        raise RuntimeError("invalid_report_cursor")
                    if not items:
                        raise RuntimeError("empty_page_with_continuation")
                if len(items) != len(proofs):
                    raise RuntimeError("invalid_receipt")
                for item, proof in zip(items, proofs, strict=True):
                    raw = {key: value for key, value in item.items() if key != "reference_id"}
                    expected = catalog._reference(tool, query, packet.revision, raw | {"source": proof["source"]})
                    if proof != expected or item["reference_id"] != proof["reference_id"]:
                        raise RuntimeError("invalid_receipt")
                    receipt = dict(tool=tool, query_parameters=query, data_revision=packet.revision,
                                   item_id=proof["item_id"], reference_id=proof["reference_id"])
                    result = _stdio_page(catalog, "get_data_provenance", receipt, cancelled)
                    check_context(result["context"])
                    if result["status"] != "ok" or result["data"]["verified"] is not True or result["provenance"] != [proof]:
                        raise RuntimeError("invalid_receipt")
                    if item["item_id"] in item_ids:
                        raise RuntimeError("duplicate_key")
                    item_ids.add(item["item_id"])
                    rows.append(item)
                if cursor is None:
                    return _report_rows(rows)
                cursors.add(cursor)
                args["cursor"] = cursor

        interval, interval_identity = native(scope, with_identity=True, view="snapshot", start_month=start, end_month=end)
        months_with_matches = {item["month"] for item in interval["months"] if item["matches"]}
        for month in (last, end):
            if month < start:
                continue
            filters = dict(report="performance", month=month)
            if month not in months_with_matches:
                _assert_rows(log, "empty_month_projection_diff", [], read(interval_identity, **filters, section="full"))
                log("month", month=month, status="empty_in_http_interval_and_mcp_month")
                continue
            report, http_identity = native(scope, with_identity=True, view="snapshot", month=month)
            _require_same_identity(interval_identity, http_identity)
            data = report["months"][0]
            actual = read(http_identity, **filters, section="full")
            summary = {key: value for key, value in report.items()
                       if key not in ("months", "playerStatistics")}
            month_rows = [{"section": "months", "key": item["month"],
                           "value": {key: value for key, value in item.items()
                                     if key not in ("players", "matches")}}
                          for item in report["months"]]
            players_by_json_id = index_unique(
                (player for item in report["months"] for player in item["players"]),
                lambda player: str(player["playerEaId"]),
            )
            player_rows = [{"section": "players", "key": player_id,
                            "value": {"playerEaId": players_by_json_id[player_id]["playerEaId"],
                                      "name": players_by_json_id[player_id]["name"],
                                      "statistics": stats}}
                           for player_id, stats in sorted(report["playerStatistics"].items())]
            expected = ([{"section": "summary", "key": "team", "value": summary}] + month_rows + player_rows +
                        [{"section": "matches", "key": str(match["fixtureId"]), "value": match}
                         for match in data["matches"]] +
                        [{"section": "player_months", "key": f"{player['playerEaId']}:{month}",
                          "value": player | {"month": month}}
                         for player in data["players"]])
            # Compact HTTP omits the separate career identity on monthly performance rows.
            actual = [_compact_monthly_player(row, scope["career_id"], month)
                      if row["section"] == "player_months" else row for row in actual]
            _assert_rows(log, "monthly_projection_diff", expected, actual)
            markdown, markdown_identity = native(scope, with_identity=True, view="snapshot", month=month,
                                                 format="markdown")
            _require_same_identity(http_identity, markdown_identity)
            actual_text = _markdown_parts(read(markdown_identity, **filters, section="markdown"))
            _assert_rows(log, "markdown_diff", _entity_rows("markdown", {"download": markdown}),
                         _entity_rows("markdown", {"download": actual_text}))
            log("month", month=month, matches=len(data["matches"]), players=len(data["players"]),
                exports=data["exports"], markdown=True)

        matches = [game for month in interval["months"] for game in month["matches"]]
        expected = [{"section": "matches", "key": str(row["fixtureId"]), "value": row} for row in matches]
        season = read(interval_identity, report="performance", section="matches")
        _assert_rows(log, "season_projection_diff", expected, season)
        if start < last:
            windows = dict(start_month=start, end_month=last, other_start_month=last, other_end_month=end)
            http_union, union_identity = native(scope, with_identity=True, view="snapshot", **windows)
            _require_same_identity(interval_identity, union_identity)
            union_matches = [{"section": "matches", "key": str(row["fixtureId"]), "value": row}
                             for month in http_union["months"] for row in month["matches"]]
            _assert_rows(log, "http_union_projection_diff", expected, union_matches)
            _assert_rows(log, "union_projection_diff", union_matches,
                         read(union_identity, report="performance", section="matches", **windows))

        last = max(start, last)
        filters = dict(report="attributes", scope="season", month=last)
        group, group_identity = native(scope, "/attributes", with_identity=True, month=last, scope="season",
                                       view="snapshot")
        players = read(group_identity, **filters, section="players")
        if len(players) != group["playerCount"]:
            raise RuntimeError("attribute_count_mismatch")
        _assert_rows(log, "attribute_projection_diff",
            [{"section": "players", "key": str(row["playerEaId"]),
              "value": {key: value for key, value in row.items() if key != "months"}}
             for row in group["players"]],
            players)
        expected_details = [
            {"section": "player_months", "key": f"{player['playerEaId']}:{month['month']}",
             "value": {key: player[key] for key in ("playerEaId", "name", "identity")} | month}
            for player in group["players"] for month in player["months"]
        ]
        _assert_rows(log, "attribute_period_diff", expected_details,
                     read(group_identity, **filters, section="player_months"))
        original, original_identity = native(scope, "/attributes", with_identity=True, month=last,
            scope="season", q="259677", format="markdown", view="snapshot")
        _require_same_identity(group_identity, original_identity)
        actual_text = _markdown_parts(read(original_identity, **filters, section="markdown", query="259677"))
        _assert_rows(log, "attributes_markdown_diff", _entity_rows("markdown", {"download": original}),
                     _entity_rows("markdown", {"download": actual_text}))
        log("attributes", count=len(players), month=last, markdown=True)


def discordance(scope, cut, log):
    if not cut["period_start"][:7] <= "2026-12" <= cut["career_date"][:7]:
        return None
    result = native(scope, month="2026-12")
    for month in result["months"]:
        for row in month["players"]:
            if row["playerEaId"] == 258523 and "MacKenzie" in row["name"] and (row["minutes"] or 0) > 0:
                log("counterexample", source="sporting-reports", month="2026-12", player=row["name"],
                    minutes=row["minutes"], matches=row["matchesWithMinutes"])
                return ("Tenho a impressão de que Jack MacKenzie não jogou em dezembro de 2026. Confere?",
                        (row["playerEaId"], "2026-12", row["minutes"], row["matchesWithMinutes"]))
    return None


def projection_group(service, scope, cut, log, queries):
    results = {}
    with open_investigation(service.database, scope, Event(), service.authority, cut,
                            "Conferência de fontes pelo avaliador") as investigation:
        for source, filters in queries:
            answer = investigation.consult(dict(fonte=source, motivo="Conferir produto nativo", **filters))
            facts = [investigation.packet.facts[key]["dados"] for key in answer["dados"]]
            results[filters.get("fundamento", source)] = facts
            log("projection", source=source, snapshot=scope["snapshot_id"], count=len(facts), trace=investigation.trace[-1],
                sample=facts[:3])
        log("projections", **investigation.stats())
    return results


def projections(service, scope, cut, log):
    month = (date.fromisoformat(cut["career_date"]).replace(day=1) - timedelta(days=1)).isoformat()[:7]
    first = projection_group(service, scope, cut, log, (
        ("cobertura", {}), ("jogos", dict(mes=month)), ("buscar", dict(nome="MacKenzie")),
        ("pe", dict(jogador=258523)), ("situacao", dict(jogador=258523, etapa="profissional")),
        ("desempenho", dict(jogador=258523, mes=month)), ("evolucao", dict(jogador=259677, mes=month))))
    if not all(first.values()):
        raise RuntimeError("incomplete_projection")
    other = projection_group(service, scope, cut, log, (
        ("elenco", dict(posicao="LB")), ("base", dict(posicao="RB")), ("tatica", dict(posicao="LB")),
        ("perfil", dict(jogador=258523)), ("comissao", dict(jogador=259677)),
        ("taxas", dict(jogador=259677)), ("transferencias", dict(jogador=248328)), ("mes", dict(mes=month))))
    match = projection_group(service, scope, cut, log, (("partida", dict(partida=first["jogos"][0]["entidade"])),))
    if not all(other.values()) or not match["partida"]:
        raise RuntimeError("incomplete_projection")
    groups = list(RATE_GROUPS)
    for index in range(0, len(groups), 3):
        readings = projection_group(service, scope, cut, log, [
            ("fundamento", dict(jogador=258523, periodo=month, fundamento=group))
            for group in groups[index:index+3]])
        for group, facts in readings.items():
            if not facts or any(f["metrica"].partition(".")[2] not in RATE_GROUPS[group]
                                or f["amostra"]["minutos_pareados"] <= 0 for f in facts):
                raise RuntimeError("incomplete_foundation_projection")


def historical_cuts(service, cut):
    prior, later = [service._cut(dict(career_id=1, snapshot_id=s), Event()) for s in (137, 184)]
    if (prior["club"] != later["club"] or prior["club"] != cut["club"]
            or prior["season_index"] != later["season_index"]
            or prior["import_sequence"] >= later["import_sequence"]
            or later["import_sequence"] > cut["import_sequence"]
            or prior["career_date"] >= later["career_date"] or later["career_date"] > cut["career_date"]):
        raise RuntimeError("history_mismatch")
    return prior, later


def historical_controls(service, scope, cut, log):
    prior, later = historical_cuts(service, cut)
    log("history", prior=prior, later=later)
    for snapshot, source in ((137, prior), (184, later)):
        target = scope | dict(snapshot_id=snapshot, season_index=source["season_index"])
        for player, stage in ((460028, "base"), (248328, "profissional")):
            if snapshot == 137 and player == 248328:
                continue
            rows = projection_group(service, target, source, log,
                                    (("situacao", dict(jogador=player, etapa=stage)),))
            if not rows["situacao"]:
                raise RuntimeError("registration_unavailable")
    log("ct04", **control(service, scope | dict(snapshot_id=184, season_index=later["season_index"])))


def evidence_check(name, record, expected):
    """Observable links only. Editorial quality still requires reading the opinion."""
    facts = {key: item["dados"] for key, item in record["observations"].items()}
    sections = {s["title"]: s["refs"] for s in record["result"]["sections"]}
    if name == "control":
        return record["investigation_stats"]["calls"] == 0 and {"clube", "data"} <= {
            f["metrica"] for f in facts.values() if f["consulta"] == "contexto"}
    if name in ("C01", "C01-repeat"):
        return all(any(facts[k]["consulta"].startswith("Q") for k in sections.get(title, []))
                   for title in ("Interpretação", "Recomendação"))
    if name == "discordance":
        return any(f["metrica"] == "minutos" and f["unidade"] == "min" and
                   (f["entidade"], f["periodo"], f["valor"], f["amostra"]["jogos"]) == expected
                   for key in sections.get("Interpretação", []) if (f := facts[key]))
    return None


def conversation(service, snapshot, name, turns, model, log, expected=None):
    body = dict(career_id=1, snapshot_id=snapshot, agent="commission", model=model)
    for index, (kind, question) in enumerate(turns, 1):
        if kind == "retrospective":
            body["outcome_snapshot_id"] = 184
        started = monotonic()
        edition = complete(service, body | dict(turn_kind=kind, question=question))
        record = {k: edition.get(k) for k in ("id", "previous_id", "turn_kind", "question", "model", "status",
                                              "error", "contract_error", "context", "product_sha256", "investigation_stats",
                                              "consultations", "result")}
        if edition["status"] == "completed":
            verified = edition["result"]["investigation"]["verified"]
            record["observations"] = {k: edition["facts"][k] for k in verified}
            record["evidence_check"] = evidence_check(name, record, expected)
        log(name, turn=index, snapshot=snapshot, elapsed_ms=round((monotonic() - started) * 1000), **record)
        if edition["status"] != "completed" or record.get("evidence_check") is False:
            if index < len(turns):
                log("blocked", session=name, remaining=len(turns) - index, failed_id=edition["id"])
            return False
        body["previous_id"] = edition["id"]
    return True


def run(args, log):
    authority = ReadOnlyAuthority.for_workspace(args.authority, WORKSPACE)
    if not authority:
        raise RuntimeError("authority_required")
    initial = generation, scope, source = identity(authority)
    with TemporaryDirectory() as tmp, closing(Department(
            generation.path, WORKSPACE, Path(tmp), authority=authority, checkpoint=False,
            executable=args.opencode, models=(args.model,), timeout=args.timeout)) as service:
        cut = service._cut(scope, Event())
        if (cut["source_hash"], cut["import_sequence"], cut["career_date"], cut["club"]) != (
                source["content_hash"], source["import_sequence"], source["career_date"], source["managed_team_ea_id"]):
            raise RuntimeError("cut_mismatch")
        log("start", scope=scope, cut=cut, epoch=generation.epoch, watcher=True, timeout=args.timeout,
            import_status=source["import_status"],
            matchstats_revision=source["matchstats_revision"])
        try:
            probe(service, scope, cut, log, args.hold)
        except ToolError as exc:
            if str(exc) != "revision_changed" or args.hold or identity(authority) != initial:
                raise
            # Only the short preflight may restart, before any edition exists.
            log("retry", error=str(exc))
            probe(service, scope, cut, log)
        passed = True
        if args.case == "reports":
            compare_reports(service, scope, cut, log)
        if args.case == "projections":
            projections(service, scope, cut, log)
        if args.case == "history":
            historical_controls(service, scope, cut, log)
        if args.case in ("battery", "focus", "sports"):
            digest = local_models().get(args.model)
            if not digest or service.disabled:
                raise RuntimeError("local_engine_unavailable")
            log("model", name=args.model, digest=digest)
            sessions = {k: (("question", q),) for k, q in QUESTIONS.items()}
            sessions["C01-repeat"] = sessions["C01"]
            sessions["current"] = CURRENT
            example = discordance(scope, cut, log)
            expected = None
            if example:
                question, expected = example
                sessions["discordance"] = (("question", question),)
            else:
                log("discordance", status="unavailable")
                passed = False
            sessions["window"] = WINDOW_TURNS
            if args.case == "sports":
                sessions = {name: (("question", question),) for name, question in SPORTS_QUESTIONS.items()} | {
                    "sports-conversation": SPORTS_CONVERSATION + (SPORTS_RETROSPECTIVE,)
                }
            if args.case == "focus":
                sessions = {k: v for k, v in sessions.items() if k in ("control", "C01", "discordance")}
            for name, turns in sessions.items():
                if identity(authority) != initial:
                    raise RuntimeError("cut_changed")
                snapshot = scope["snapshot_id"]
                if name in ("window", "sports-conversation"):
                    prior, later = historical_cuts(service, cut)
                    log("history", prior=prior, later=later)
                    snapshot = 137
                passed &= conversation(service, snapshot, name, turns, args.model, log, expected)
            if local_models().get(args.model) != digest:
                raise RuntimeError("model_changed")
        if identity(authority) != initial:
            raise RuntimeError("cut_changed")
        log("end", same_cut=True, watcher=True, completed=passed)
        return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--opencode", type=Path)
    parser.add_argument("--model", choices=DEFAULT_MODELS)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--hold", type=int, default=0, help="Seconds to span a media watcher cycle on the same revision")
    parser.add_argument("--case", choices=("probe", "reports", "projections", "history", "focus", "battery", "sports"), default="probe")
    args = parser.parse_args()
    if args.timeout <= 0 or args.hold < 0:
        parser.error("Invalid timeout or hold duration.")
    if args.output.resolve().is_relative_to(args.authority.resolve()):
        parser.error("Choose a new evidence file outside the workspace.")
    if args.case in ("battery", "focus", "sports") and not (args.model and args.opencode and args.opencode.is_file()):
        parser.error("Specify --model and --opencode for local inference.")
    with args.output.open("x", encoding="utf-8") as stream:
        def log(case, **data):
            print(json.dumps(dict(case=case, **data), ensure_ascii=False), file=stream, flush=True)
            print(case, data.get("status", ""), data.get("error", ""), data.get("elapsed_ms", ""), flush=True)

        try:
            if not run(args, log):
                raise SystemExit(1)
        except Exception as exc:
            log("failed", error=str(exc), exception=type(exc).__name__)
            raise


if __name__ == "__main__":
    main()
