"""Live Luna qualification. Only temporary Commission editions, never a database copy."""
import argparse
from contextlib import closing
from datetime import date, timedelta
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from urllib.parse import urlencode

from atlas.intelligence import DEFAULT_MODELS, DEFAULT_TIMEOUT, Department
from atlas.intelligence_engine import local_models
from atlas.intelligence_investigation import open_investigation
from atlas.intelligence_products import _Products
from scripts.atlas_sports_knowledge import ReadOnlyAuthority, SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools, ToolError
from tests.qualify_intelligence_investigation import WINDOW_TURNS, complete, control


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


def api(path):
    with closing(HTTPConnection("127.0.0.1", 8765, timeout=60)) as conn:
        conn.request("GET", "/api/" + path)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"atlas_http_{response.status}")
        return json.loads(response.read())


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


def native(context, route="", **filters):
    params = {k: context[k] for k in ("season_index", "snapshot_id")}
    return api("careers/1/sporting-reports" + route + "?" + urlencode(params | filters))


def compare_reports(service, scope, cut, log):
    """Compare both monthly samples, overlapping intervals and a native attribute report."""
    start = cut["period_start"][:7]
    end = cut["career_date"][:7]
    last = (date.fromisoformat(cut["career_date"]).replace(day=1) - timedelta(days=1)).isoformat()[:7]
    legacy = SportsTools(service.database, WORKSPACE, 1, scope["snapshot_id"])
    with closing(SportsKnowledge(legacy, authority=service.authority)) as catalog:
        pages = []
        packet = _Products(catalog, scope, Event(), on_page=lambda page: pages.append(page["status"]))
        check_read(packet, "context", "get_career_context")

        def read(**filters):
            pages.clear()
            tool = "get_sporting_report"
            rows = check_read(packet, "report", tool, **filters)
            items = {r["item_id"]: r["value"] for r in rows}
            proof = packet.evidence["report"]["provenance"][-1]
            receipt = dict(tool=tool, query_parameters=scope | filters, data_revision=packet.revision,
                           item_id=proof["item_id"], reference_id=proof["reference_id"])
            result = catalog.call("get_data_provenance", receipt, Event())
            if result["status"] == "error":
                raise ToolError(result["error"]["code"])
            if len(items) != len(rows) or not result["data"]["verified"]:
                raise RuntimeError("invalid_receipt_or_duplicate")
            log("receipt", query=filters, count=len(rows), pages=pages, ref=proof["reference_id"],
                revision=packet.revision)
            return items

        for month in (last, end):
            if month < start:
                continue
            report = native(scope, month=month)
            if not report["fixtureCount"]:
                log("month", month=month, status="empty")
                continue
            data = report["months"][0]
            filters = dict(report="performance", month=month)
            rows = read(**filters, section="full")
            for match in data["matches"]:
                if rows[f"matches:{match['fixtureId']}"] != match:
                    raise RuntimeError("fixture_mismatch")
            for player in data["players"]:
                row = rows[f"player_months:{player['playerEaId']}:{month}"]
                if any(row[k] != v for k, v in player.items()):
                    raise RuntimeError("player_mismatch")
            text = "".join(r["content"] for r in read(**filters, section="markdown").values())
            if text != native(scope, month=month, format="markdown")["content"]:
                raise RuntimeError("markdown_mismatch")
            log("month", month=month, matches=len(data["matches"]), players=len(data["players"]),
                exports=data["exports"], markdown=True)

        interval = native(scope, start_month=start, end_month=end)
        matches = [game for m in interval["months"] for game in m["matches"]]
        season = read(report="performance", section="matches")
        union = read(report="performance", section="matches", start_month=start, end_month=last,
                     other_start_month=last, other_end_month=end) if start < last else season
        if season != union or list(union.values()) != matches:
            raise RuntimeError("season_mismatch")
        log("season", start=start, end=end, overlap=last if start < last else None, matches=len(matches))

        last = max(start, last)
        filters = dict(report="attributes", scope="season", month=last)
        group = native(scope, "/attributes", month=last, scope="season")
        players = read(**filters, section="players")
        if len(players) != group["playerCount"]:
            raise RuntimeError("group_mismatch")
        for player in group["players"]:
            row = players[f"players:{player['playerEaId']}"]
            if "contract" in row or "market" in row or any(player[k] != v for k, v in row.items()):
                raise RuntimeError("attribute_mismatch")
        current = next(p for p in group["players"] if p["playerEaId"] == 259677)
        detail = read(**filters, section="player_months", player_id=259677)[f"player_months:259677:{last}"]
        if detail["comparison"] != current["months"][0]["comparison"]:
            raise RuntimeError("attribute_period_mismatch")
        text = "".join(r["content"] for r in read(**filters, section="markdown", query="259677").values())
        original = native(scope, "/attributes", month=last, scope="season", q="259677", format="markdown")["content"]
        if "### Contrato" in original:
            at = original.index("### Contrato")
            original = original[:at] + original[original.index("### ", at + 4):]
        if text != original or "€" in text:
            raise RuntimeError("attributes_markdown_mismatch")
        log("attributes", count=len(players), month=last, markdown=True,
            delta=detail["comparison"]["values"]["overall"]["delta"],
            season=current["comparison"]["values"]["overall"]["delta"])


def discordance(scope, cut, log):
    if not cut["period_start"][:7] <= "2026-12" <= cut["career_date"][:7]:
        return None
    result = native(scope, month="2026-12")
    for month in result["months"]:
        for row in month["players"]:
            if row["playerEaId"] == 258523 and "MacKenzie" in row["name"] and (row["minutes"] or 0) > 0:
                log("counterexample", source="sporting-reports", month="2026-12", player=row["name"],
                    minutes=row["minutes"], matches=row["matchesWithMinutes"])
                return "Tenho a impressão de que Jack MacKenzie não jogou em dezembro de 2026. Confere?"
    return None


def projection_group(service, scope, cut, log, queries):
    results = {}
    with open_investigation(service.database, scope, Event(), service.authority, cut,
                            "Conferência de fontes pelo avaliador") as investigation:
        for source, filters in queries:
            answer = investigation.consult(dict(fonte=source, motivo="Conferir produto nativo", **filters))
            facts = [investigation.packet.facts[key]["dados"] for key in answer["dados"]]
            results[source] = facts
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


def conversation(service, snapshot, name, turns, model, log):
    body = dict(career_id=1, snapshot_id=snapshot, agent="commission", model=model)
    for index, (kind, question) in enumerate(turns, 1):
        if kind == "retrospective":
            body["outcome_snapshot_id"] = 184
        started = monotonic()
        edition = complete(service, body | dict(turn_kind=kind, question=question))
        record = {k: edition.get(k) for k in ("id", "previous_id", "turn_kind", "question", "model", "status",
                                              "error", "context", "product_sha256", "investigation_stats",
                                              "consultations", "result")}
        if edition["status"] == "completed":
            verified = edition["result"]["investigation"]["verified"]
            record["observations"] = {k: edition["facts"][k] for k in verified}
        log(name, turn=index, snapshot=snapshot, elapsed_ms=round((monotonic() - started) * 1000), **record)
        if edition["status"] != "completed":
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
        if args.case == "battery":
            digest = local_models().get(args.model)
            if not digest or service.disabled:
                raise RuntimeError("local_engine_unavailable")
            log("model", name=args.model, digest=digest)
            sessions = {k: (("question", q),) for k, q in QUESTIONS.items()}
            sessions["C01-repeat"] = sessions["C01"]
            sessions["current"] = CURRENT
            question = discordance(scope, cut, log)
            if question:
                sessions["discordance"] = (("question", question),)
            else:
                log("discordance", status="unavailable")
                passed = False
            sessions["window"] = WINDOW_TURNS
            for name, turns in sessions.items():
                if identity(authority) != initial:
                    raise RuntimeError("cut_changed")
                snapshot = scope["snapshot_id"]
                if name == "window":
                    prior, later = historical_cuts(service, cut)
                    log("history", prior=prior, later=later)
                    snapshot = 137
                passed &= conversation(service, snapshot, name, turns, args.model, log)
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
    parser.add_argument("--case", choices=("probe", "reports", "projections", "history", "battery"), default="probe")
    args = parser.parse_args()
    if args.timeout <= 0 or args.hold < 0:
        parser.error("Invalid timeout or hold duration.")
    if args.output.resolve().is_relative_to(args.authority.resolve()):
        parser.error("Choose a new evidence file outside the workspace.")
    if args.case == "battery" and not (args.model and args.opencode and args.opencode.is_file()):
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
