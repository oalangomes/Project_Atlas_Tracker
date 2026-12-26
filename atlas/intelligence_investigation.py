"""One scoped Commission investigation. The model selects evidence, Atlas supplies the factual text."""
from calendar import monthrange
from contextlib import closing, contextmanager
import re
from time import monotonic

from scripts.atlas_investigation_mcp import check
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools, ToolError, encode
from scripts.atlas_sports_readers import RATES
from .intelligence_engine import EngineError, rejection
from .intelligence_conversation import EXAMPLE_TEXT, commentary
from .intelligence_process import json_object
from .intelligence_products import _Products
from .positions import CANONICAL_POSITIONS
from .report_player_statistics import RATING_THRESHOLDS
from .report_rates import RATE_GROUPS, RATE_LABELS, SOURCE_LABELS


MAX_CALLS = 8
MAX_BYTES = 16_384  # Compact evidence returned to the model, including the initial summary.
MAX_SOURCE_BYTES = 512 * 1024
MAX_PAGES = 32
UNSUPPORTED_TEXT = re.compile(
    r"\d|\bzero\b|\b(?:maior|menor|mais|menos) (?:do )?que\b|"
    r"\b(?:maior|menor|melhor|pior) (?:potencial|nota|média|desempenho|ger|minutagem)\b|"
    r"\b(?:superior|inferior|acima|abaixo) (?:a|à|da|do)\b|"
    r"\b(?:mantenha|manter|mantê-lo)\b[^.!?\n]*\b(?:como titular|titularidade)\b|"
    r"\btitularidade (?:confirmada|comprovada)|\b(?:é|foi|são|foram) (?:o |os )?titular|"
    r"\b(?:dois|duas|três|quatro|cinco|seis|sete|oito|nove|dez) (?:jogos|partidas|minutos|gols)\b", re.I)


@contextmanager
def open_investigation(database, scope, event, authority, cut, question, *, immutable=False):
    tools = SportsTools(database, scope["workspace"], scope["career_id"], scope["snapshot_id"], immutable=immutable)
    with closing(SportsKnowledge(tools, authority=authority)) as catalog:
        yield Investigation(catalog, scope, event, cut, question)


def operation(args, start, end, club=None):
    check(args)
    source = args["fonte"]
    if "mes" in args and not start[:7] <= args["mes"] <= end[:7]:
        raise ToolError("invalid_period")
    if source == "elenco":
        return "get_current_squad", {"position": args["posicao"]}
    if source == "base":
        return "get_youth_squad", {}
    if source == "tatica":
        return "get_current_squad", {"section": "tactics"}
    if source == "partida":
        return "get_match_statistics", {"section": "report", "fixture_id": args["partida"]}
    if source == "mes":
        return "get_sporting_report", {"section": "months", "report": "performance", "month": args["mes"]}
    if source == "cobertura":
        return "get_current_squad", {"section": "pools"}
    if source == "jogos":
        year, month = map(int, args["mes"].split("-"))
        return "list_matches", {"team_id": club, "from_date": max(args["mes"] + "-01", start),
                                "through_date": min(f"{args['mes']}-{monthrange(year, month)[1]}", end)}
    if source == "buscar":
        return "search_players", {"team_id": club, "query": args["nome"].strip()}
    player = {"player_id": args["jogador"]}
    if source == "fundamento":
        query = {**player, "report": "performance", "section": "rates", "foundation": args["fundamento"]}
        if args["periodo"] != "temporada":
            months = args["periodo"].split("/")
            if not start[:7] <= months[0] <= months[-1] <= end[:7]:
                raise ToolError("invalid_period")
            if months[0] == months[-1]:
                query.update(month=months[0])
            else:
                query.update(start_month=months[0], end_month=months[-1])
        return "get_sporting_report", query
    if source == "pe":
        return "get_player_profile", player | {"section": "feet"}
    if source == "situacao":
        tool = "get_youth_squad" if args["etapa"] == "base" else "get_current_squad"
        return tool, player | {"section": "registrations"}
    if source in ("desempenho", "evolucao"):
        report = ({"report": "performance"} if source == "desempenho" else
                  {"report": "attributes", "scope": "season"})
        return "get_sporting_report", {**report, **player, "section": "player_months", "month": args["mes"]}
    if source == "comissao":
        return "get_player_analysis", player | {"section": "commission"}
    if source == "perfil":
        return "get_player_profile", player
    name = "get_player_performance" if source == "taxas" else "get_transfer_history"
    return name, player | {"from_date": start, "through_date": end}


def _rating_metrics(subject, stats):
    regularity = stats.get("regularity")
    if not regularity or not stats["matchesWithRating"]:
        return
    sample = {"jogos com nota": stats["matchesWithRating"], "atuações": stats["appearances"]}
    yield subject, "mediana_nota", regularity["medianRating"], "nota", sample
    for cut in RATING_THRESHOLDS:
        key = f"ratingAtLeast{cut}"
        yield subject, f"nota_ge_{cut}", regularity[key], "%", {
            "jogos no corte": regularity["counts"][key], **sample}


def _strength_metrics(subject, strength):
    if strength and strength["games"]:
        sample = {"jogos": strength["games"], "elegíveis": strength["eligible"],
                  "com GER parcial": strength["partial"]}
        for field, metric in (("own", "ger_equipe"), ("opponent", "ger_rival"), ("gap", "ger_diferenca")):
            yield subject, metric, strength[field], "pontos", sample


def _metrics(source, args, row, club):
    """Normalize individual observations. Never take numbers from free text."""
    v = row["value"]
    if source == "contexto":
        yield club, "clube", v["managed_team_name"], "nome", {}
        yield club, "data", v["career_date"], "data", {}
        return
    if source == "grupo":
        yield club, "inscritos", v["registrations"], "jogadores", {}
        return
    if source == "cobertura":
        options = ", ".join(o["name"] for o in v["options"] if o["name"]) or "sem opções observadas"
        yield club, "grupo_posicional", row["item_id"], "posição", {
            "posições": ", ".join(v["positions"]), "opções": options,
            "candidatos": v["count"], "profundidade de referência": v["desiredDepth"]}
        return
    if source == "jogos":
        if v["fixture_state"] == "completed":
            label = f"{v['home_team_name']} × {v['away_team_name']}"
            yield (v["fixture_id"], label), "partida_concluida", v["date"], "data", {}
        return
    if source == "tatica":
        if v["active"] and v["defaultSheet"]:
            for p in v["players"]:
                if p["position"] == args["posicao"]:
                    yield (p["playerId"], p["name"]), "funcao_gravada", p["role"], "função", {
                        "folha": v["sheet"], "posição": p["position"], "foco": p.get("focus")}
        return
    if source == "partida":
        if row["item_id"] == "match_players":
            for p in v:
                yield (p["player_ea_id"], p["name"]), "posicao_observada", p["observed_position"], "posição", {
                    "lado da partida": p.get("team_side"), "origem da posição": p.get("observed_position_source"),
                    "minutos": p.get("minutes")}
        return
    if source == "mes":
        for field, label in (("goalsFor", "gols_marcados"), ("goalsAgainst", "gols_sofridos")):
            yield club, label, v[field], "gols", row["denominator"]
        yield from _strength_metrics(club, v.get("strength"))
        return
    if source == "comissao":
        v = v["player"]
    pid = v.get("player_id", v.get("playerEaId", v.get("player_ea_id", args.get("jogador"))))
    if "jogador" in args and pid != args["jogador"]:
        raise ToolError("entity_mismatch")
    subject = (pid, v.get("display_name") or v.get("name"))
    if source in ("elenco", "base", "perfil", "buscar"):
        if "posicao" in args and v["primary_position"] != args["posicao"]:
            return
        yield subject, "posicao_" + source, v["primary_position"], "posição", {}
        yield subject, "ger", v["overall"], "pontos", {}
        if "age" in v:
            yield subject, "idade", v["age"], "anos", {}
        if "preferred_foot_id" in v:
            yield subject, "pe_dominante", v["preferred_foot_id"], "código", {}
        if source == "perfil":
            yield subject, "clube_registrado", v.get("team_name"), "nome", {}
    elif source == "pe":
        # The native feet section binds these distinct fields to the same identity.
        yield subject, "pe_dominante", {1: "direito", 2: "esquerdo"}.get(v["preferred_foot_id"]), "lado", {}
        yield subject, "perna_ruim", v["weak_foot"], "nota", {}
    elif source == "situacao":
        stage = "academia" if args["etapa"] == "base" else "profissional"
        yield subject, "estagio_observado", stage, "registro", {}
    elif source == "fundamento":
        group = args["fundamento"]
        if (v.get("foundation") != group or v.get("source") not in SOURCE_LABELS
                or v.get("playerEaId") != args["jogador"]):
            raise ToolError("invalid_response")
        for field, rate in v["rates"].items():
            if field not in RATE_GROUPS[group] or rate["foundation"] != group:
                raise ToolError("invalid_response")
            yield subject, f"{v['source']}.{field}", rate["per90"], "por 90 min", {
                "total": rate["total"], "por jogo": rate["perGame"], "por minuto": rate["perMinute"],
                "minutos_pareados": rate["minutes"], "jogos": rate["games"], "atuações": v["appearances"],
                "cobertura_pct": rate["coveragePct"]}
    elif source == "desempenho":
        if "fixtures" in v and "statistics" not in v:
            return  # Continuation of a large native player row.
        yield subject, "nota_mensal", v["averageRating"], "nota", {"jogos": v["matchesWithRating"]}
        yield subject, "minutos", v["minutes"], "min", {"jogos": v["matchesWithMinutes"]}
        for pos in v["observedPositions"] or []:
            yield subject, "posicao_observada", pos, "posição", {}
        stats = v.get("statistics") or {}
        yield from _rating_metrics(subject, stats)
        yield from _strength_metrics(subject, stats.get("strength"))
        for field, metric in RATES.items():
            rate = stats.get("matchStats", {}).get("rates", {}).get(field)
            if rate:
                yield subject, metric, rate["per90"], "por 90 min", {
                    "minutos_pareados": rate["minutes"], "jogos": rate["games"], "por minuto": rate["perMinute"]}
    elif source == "evolucao":
        change = v["comparison"]
        sample = {"inicio": change["initial"], "fim": change["current"]}
        yield subject, "variacao_ger", change["values"]["overall"]["delta"], "pontos", sample
    elif source == "comissao":
        yield subject, "nota_ponderada_comissao", v["season_rating"], "nota", {
            "jogos": v["valid_form_games"], "minutos_totais": v["minutes"]}
    elif source == "taxas":
        yield from _rating_metrics(subject, v)
        stats = v["matchstats"]
        for field, metric in RATES.items():
            rate = stats["per90"].get(metric)
            if rate and rate.get("minutes") and rate["minutes"] > 0:
                sample = {"minutos_pareados": rate["minutes"], "jogos": stats["coverage"].get(field)}
                if field in stats.get("rates", {}):
                    sample["por minuto"] = stats["rates"][field]["perMinute"]
                yield subject, metric, rate["value"], "por 90 min", sample
    elif source == "transferencias":
        yield subject, "movimento_detectado", v["event_type"], "evento", {
            "detectado": v["detected_date"], "efetivo": v["effective_date"], "natureza": row["value_kind"]}


def comparison(left, right, relation=None):
    a, b = left["valor"], right["valor"]
    if (left["metrica"] != right["metrica"] or left["unidade"] != right["unidade"]
            or left["revisao"] != right["revisao"]
            or (left["entidade"] != right["entidade"] and left["periodo"] != right["periodo"])
            or left["referencia"] == right["referencia"]
            or (left["entidade"] == right["entidade"] and left["periodo"] == right["periodo"])
            or left["metrica"] == "pe_dominante"
            or any(type(v) not in (float, int) for v in (a, b))):
        raise EngineError("incompatible_comparison")
    direction = "maior" if a > b else "menor" if a < b else "igual"
    if relation is not None and direction != relation:
        raise EngineError("wrong_direction")
    return direction


def verify_claim(claim, facts):
    # A short handle is immutable shorthand for the whole host-authored observation.
    ref = claim if isinstance(claim, str) else claim.get("ref") if isinstance(claim, dict) else None
    if not isinstance(ref, str) or ref not in facts:
        raise EngineError("invalid_reference")
    original = facts[ref]["dados"]
    if original["valor"] is None or (not isinstance(claim, str) and encode(claim) != encode({"ref": ref, **original})):
        raise EngineError("claim_mismatch")
    return ref


def factual_text(record, *, compact=False):
    def show(value):
        if isinstance(value, dict):
            return f"{value['date']} (snapshot {value['snapshotId']})"
        if isinstance(value, float):
            return str(value).replace(".", ",")
        return "indisponível" if value is None else str(value)

    labels = {"mediana_nota": "Mediana das notas",
              "ger_equipe": "GER médio em campo do nosso time", "ger_rival": "GER médio em campo do rival",
              "ger_diferenca": "GER do rival menos nosso GER em campo",
              **{f"nota_ge_{cut}": f"Notas ≥ {cut}" for cut in RATING_THRESHOLDS},
              "clube": "Clube gerido", "data": "Data no jogo", "ger": "GER", "variacao_ger": "Variação de GER",
              "nota_mensal": "Nota mensal", "nota_ponderada_comissao": "Nota ponderada da Comissão",
              "posicao_elenco": "Posição cadastrada", "posicao_base": "Posição na base",
              "posicao_perfil": "Posição nominal", "posicao_observada": "Posição observada",
              "funcao_gravada": "Função gravada", "pe_dominante": "Pé dominante",
              "key_passes_per90": "Passes-chave", "shots_per90": "Finalizações",
              "npk_xg_per90": "NPK-xG", "xa_per90": "xA"}
    metric, unit = record["metrica"], record["unidade"]
    source, _, field = metric.partition(".")
    if source in SOURCE_LABELS and field in RATE_LABELS:
        sample = record["amostra"]

        def number(value, digits):
            return f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")

        values = [SOURCE_LABELS[source], f"{RATE_LABELS[field]} {number(sample['total'], 6)} total",
                  f"{number(sample['por jogo'], 4)}/jogo", f"{number(sample['por minuto'], 6)}/min",
                  f"{number(record['valor'], 4)}/90", f"{number(sample['minutos_pareados'], 3)} min",
                  f"{sample['jogos']}/{sample['atuações']} jogos ({number(sample['cobertura_pct'], 2)}%)"]
        if compact:
            return " | ".join(values)
        if record["cobertura"] != "available":
            values.append("recorte parcial")
        return " · ".join([record["nome"] or f"ID {record['entidade']}", record["periodo"], *values])
    label = labels.get(metric, metric.replace("_", " ").capitalize())
    suffix = "" if unit in ("nome", "data", "nota", "posição", "função", "evento") else " " + unit
    magnitude = (f"{record['valor']:.2f}".replace(".", ",") if metric.startswith(("nota_ge_", "ger_"))
                 else show(record["valor"]))
    parts = [f"{label} {magnitude}{suffix}"]
    if metric not in ("clube", "data"):
        parts = [record["nome"] or f"ID {record['entidade']}", record["periodo"], *parts]
    for key, value in record["amostra"].items():
        formatted = f"{value:.6f}".replace(".", ",") if key == "por minuto" else show(value)
        parts.append(f"{key.replace('_', ' ')} {formatted}")
    if record["cobertura"] != "available":
        parts.append("cobertura parcial")
    return " · ".join(parts)


class Investigation:
    def __init__(self, catalog, scope, event, cut, question):
        self.question = question
        self.advice_requested = bool(re.search(
            r"\b(?:o que (?:você )?(?:recomenda|sugere)|qual (?:a |sua )?(?:recomendação|sugestão)|"
            r"recomende|sugira|devo|devemos|mantemos|vale fechar)\b", question, re.I))
        self.assessment = bool(re.search(
            r"\b(?:diagnóstico|preocupações|prioridades|deveria considerar)\b", question, re.I)
            or (re.search(r"\bjanela\b", question, re.I)
                and re.search(r"\b(?:elenco|mantemos|confortável|recomenda)\b", question, re.I)))
        self.check_minutes = bool(
            re.search(r"\b(?:jogou|atuou|participou|minutos|minutagem)\b", question, re.I)
            and re.search(r"\b(?:janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|"
                          r"outubro|novembro|dezembro|mês|\d{4}-\d{2})\b", question, re.I)
            and re.search(r"\b(?:confere|confirm[ae]|impressão|verdade)\b", question, re.I))
        self.turn_kind = None
        self.continuity = []
        self.decision = None
        self.started = monotonic()
        self.start = cut["period_start"] or cut["career_date"]
        self.end = cut["career_date"]
        self.club_id = cut["club"]
        self.club = (f"team:{cut['club']}", cut["club_name"])
        self.packet = _Products(catalog, scope, event, on_page=self._consume)
        self.trace, self.exchanges = [], []
        self.pages = self.source_bytes = self.bytes = 0
        self.initial = {}
        for key, name, filters in (("contexto", "get_career_context", {}),
                                   ("grupo", "get_current_squad", {"section": "composition"})):
            self.initial.update(self._read(key, name, filters, {"fonte": key, "motivo": question})["dados"])
        self.products = {"identity": self.club[0], "facts": self.packet.facts,
                         "evidence": self.packet.evidence, "limitations": self.packet.limits}
        context = self.packet.evidence["contexto"]
        if (context["context"]["career_date"] != self.end
                or context["items"][0]["value"]["managed_team_ea_id"] != cut["club"]
                or context["provenance"][0]["source"]["content_sha256"] != cut["source_hash"]):
            raise EngineError("source_changed")

    def _consume(self, page):
        self.source_bytes += len(encode(page))
        self.pages += 1
        if self.source_bytes > MAX_SOURCE_BYTES or self.pages > MAX_PAGES:
            raise EngineError("source_budget_exceeded")

    def _read(self, key, name, filters, args):
        began = monotonic()
        rows = self.packet.read(key, name, **filters)
        evidence = self.packet.evidence[key]
        source = args["fonte"]
        period = args.get("mes", self.end)
        if source == "fundamento":
            period = (f"{self.start}/{self.end}" if args["periodo"] == "temporada"
                      else filters.get("month", args["periodo"]))
        elif source in ("comissao", "taxas", "transferencias"):
            period = f"{self.start}/{self.end}"
        elif source == "partida":
            period = f"partida {args['partida']}"
        data = {}
        missing = set()
        for row in rows:
            for (entity, display), metric, value, unit, sample in _metrics(source, args, row, self.club):
                if value is None:
                    missing.add(metric)
                    continue
                ref = f"F{len(self.packet.facts) + 1}"
                record = dict(entidade=entity, nome=display, periodo=period, metrica=metric, valor=value,
                              unidade=unit, amostra=sample, cobertura=row["coverage"], revisao=self.packet.revision,
                              referencia=row["reference_id"], item=row["item_id"], consulta=key)
                if isinstance(row["value"], dict) and (identity := row["value"].get("identity")):
                    record["identidade_temporal"] = identity["key"]
                self.packet.add(ref, name, record, key)
                if source == "fundamento":
                    data[ref] = {"fato": factual_text(record, compact=True)}
                    continue
                data[ref] = {"id": entity, "fato": factual_text(record)}
                if "identidade_temporal" in record:
                    data[ref]["identidade_temporal"] = record["identidade_temporal"]
        status = evidence["status"] if data else "sem_evidencia"
        limit = {"base": "Idade e inscrição não comprovam elegibilidade para promoção.",
                 "elenco": "Posição cadastral não comprova disponibilidade.",
                 "tatica": "Função gravada não comprova posição observada.",
                 "cobertura": "As mesmas opções podem aparecer em grupos distintos. A adequação não prova cobertura simultânea.",
                 "situacao": "O cadastro confirma somente o estágio observado. Não prova decisão, promoção ou termos."}.get(source)
        if not data or missing or status != "ok":
            self.packet.limits.append(f"{key} · {source} · {status} · ausências {', '.join(sorted(missing)) or 'ver cobertura'}")
        if limit:
            self.packet.limits.append(limit)
        result = dict(consulta=key, periodo=period, estado=status, dados=data, ausentes=sorted(missing), ressalva=limit)
        if source == "fundamento" and data:
            # All source rows share the verified subject. Send it once per consultation.
            subject = self.packet.facts[next(iter(data))]["dados"]
            result.update(id=subject["entidade"], nome=subject["nome"], fundamento=args["fundamento"],
                          identidade_temporal=subject.get("identidade_temporal"))
        if key.startswith("Q"):
            result["consultas_restantes"] = MAX_CALLS - len(self.exchanges) - 1
            if self.turn_kind and data and not any(r.get("dados") for _, r in self.exchanges):
                ref = next(iter(data))
                result["exemplo_de_formato"] = {
                    "achados": [ref],
                    **{field: {"texto": text, "refs": [ref]} for field, text in EXAMPLE_TEXT.items()},
                }
            if self.turn_kind and len(self.exchanges) >= 2:
                result["orientacao"] = ("Finalize agora com os fatos verificados e registre lacunas em limite."
                                        if not result["consultas_restantes"] else
                                        "Conclua o parecer em JSON. Só consulte se faltar prova essencial à pergunta.")
        volume = self._charge(result)
        self.trace.append({"key": key, "input": dict(args), "tool": name, "query": filters, "status": status,
                           "refs": list(data), "bytes": volume,
                           "missing": sorted(missing),
                           "ms": round((monotonic() - began) * 1000)})
        return result

    def _charge(self, result):
        volume = len(encode(result))
        self.bytes += volume
        if self.bytes > MAX_BYTES:
            raise EngineError("evidence_budget_exceeded")
        return volume

    def consult(self, args):
        if len(self.exchanges) >= MAX_CALLS:
            raise EngineError("call_budget_exceeded")
        name, filters = operation(args, self.start, self.end, self.club_id)
        key = f"Q{len(self.exchanges) + 1}"
        # Include projection filters (e.g. base by position), even when the reader is shared.
        def signature(query):
            return {k: v.strip() if k == "nome" else v for k, v in query.items() if k != "motivo"}

        for previous, reply in self.exchanges:
            if signature(previous) != signature(args):
                continue
            answer = dict(consulta=key, estado="repetida", reutilize=reply["consulta"],
                          refs=list(reply["dados"]), consultas_restantes=MAX_CALLS - len(self.exchanges) - 1)
            volume = self._charge(answer)
            self.trace.append(dict(key=key, input=dict(args), tool=name, query=filters, status="repetida",
                                   refs=answer["refs"], reused=reply["consulta"], bytes=volume, missing=[], ms=0))
            break
        else:
            answer = self._read(key, name, filters, args)
        self.exchanges.append((args, answer))
        return answer

    def poll(self, directory):
        path = directory / "request.json"
        if not path.exists():
            return
        if path.stat().st_size > 4096:
            raise EngineError("invalid_arguments")
        args = json_object(path.read_bytes())
        path.unlink()
        answer = self.consult(args)
        temporary = directory / "answer.tmp"
        temporary.write_bytes(encode(answer))
        temporary.replace(directory / "answer.json")

    def stats(self):
        return {"calls": len(self.exchanges), "pages": self.pages, "source_bytes": self.source_bytes,
                "evidence_bytes": self.bytes, "elapsed_ms": round((monotonic() - self.started) * 1000)}

    def _check_support(self, response, reads):
        """Require direct support in the section that interprets or acts on an observation."""
        facts = self.packet.facts
        if self.check_minutes and self.turn_kind == "question":
            minutes = {k for k, fact in facts.items() if fact["dados"]["metrica"] == "minutos"}
            if minutes:
                if not minutes.intersection(response.get("interpretacao", {}).get("refs", [])):
                    raise rejection("unresolved_gap", "interpretacao", "needs_minutes", response.get("interpretacao"))
            elif not reads or "limite" not in response:
                raise rejection("unresolved_gap", "limite", "unverified_participation", response.get("limite"))
        if self.assessment:
            # An identity summary alone cannot support a sporting diagnosis.
            consulted = {ref for _, reply in reads for ref in reply["dados"]}
            if not reads:
                raise rejection("unresolved_gap", "achados", "no_investigation", response["achados"])
            if consulted:
                for field in ("interpretacao", "recomendacao"):
                    if field == "recomendacao" and field not in response and "limite" in response:
                        continue
                    if not consulted.intersection(response.get(field, {}).get("refs", [])):
                        raise rejection("unresolved_gap", field, "needs_consulted_fact", response.get(field))
            elif "limite" not in response:
                raise rejection("missing_limitation", "limite", "missing", None)

    def finish(self, response):
        fields = ("interpretacao", "hipotese", "recomendacao", "limite")
        narrative = (*fields, "revisao", "manter", "promover", "mercado") if self.turn_kind else fields
        if not isinstance(response, dict):
            raise rejection("invalid_investigation", "$", "expected_object", response)
        if "achados" not in response:
            raise rejection("invalid_investigation", "achados", "missing", None)
        if set(response) - {"achados", "comparacoes", *narrative}:
            raise rejection("invalid_investigation", "$", "unexpected_fields", response)
        for field, maximum in (("achados", 12), ("comparacoes", 4)):
            items = response.get(field, [])
            if not isinstance(items, list) or len(items) > maximum:
                raise rejection("invalid_investigation", field, "too_many" if isinstance(items, list)
                                else "expected_list", items)
        facts = self.packet.facts

        def checked(item, field):
            try:
                return verify_claim(item, facts)
            except EngineError as exc:
                raise rejection(str(exc), field, "unverified_fact", item) from exc

        refs = [checked(item, f"achados[{i}]") for i, item in enumerate(response["achados"])]
        sections = []
        comparisons = []
        for index, pair in enumerate(response.get("comparacoes", [])):
            field = f"comparacoes[{index}]"
            if not isinstance(pair, list) or len(pair) not in (2, 3) or (len(pair) == 3 and not isinstance(pair[2], str)):
                raise rejection("incomplete_comparison", field, "invalid_pair", pair)
            left, right = (checked(k, f"{field}[{i}]") for i, k in enumerate(pair[:2]))
            try:
                direction = comparison(facts[left]["dados"], facts[right]["dados"], *pair[2:])
            except EngineError as exc:
                raise rejection(str(exc), field, "invalid_relation", pair) from exc
            comparisons.append([left, right, direction])
            refs.extend((left, right))
            relation = {"maior": ">", "menor": "<", "igual": "="}[direction]
            sections.append({"title": "Comparação verificada", "text": f"{left} {relation} {right}",
                             "refs": [left, right]})
        refs = list(dict.fromkeys(refs))
        reads = [(args, reply) for args, reply in self.exchanges if "dados" in reply]
        if not refs and (not reads or any(reply["dados"] for _, reply in reads)):
            raise rejection("missing_evidence", "achados", "empty", response["achados"])
        if (self.turn_kind == "question" and (self.advice_requested or self.assessment)
                and re.search(r"\bjanela\b", self.question, re.I)):
            coverage = [reply for args, reply in reads if args["fonte"] == "cobertura"]
            compared = {args.get("posicao") for args, reply in reads if args["fonte"] == "elenco"
                        and (not reply["dados"] or any(ref in refs for ref in reply["dados"]))}
            if (not {"LB", "RB"} <= compared and
                    not any(not reply["dados"] or any(ref in refs for ref in reply["dados"]) for reply in coverage)):
                raise rejection("unresolved_gap", "achados", "needs_coverage", response["achados"])
        positions = CANONICAL_POSITIONS.intersection(re.findall(r"\b[A-Z]{2,3}\b", self.question))
        for side, position in (("esquerd", "LB"), ("direit", "RB")):
            if re.search(r"latera(?:l|is)[- ](?:pela )?" + side, self.question, re.I):
                positions = positions.union({position})
        roster = []
        asks_roster = re.search(r"\binscrit[oa]s?\b|\binscriç(?:ão|ões)\b", self.question, re.I)
        for position in sorted(positions):
            relevant = [reply for args, reply in reads if args.get("posicao") == position
                        and (not asks_roster or args["fonte"] in ("elenco", "base"))]
            if not relevant or (any(reply["dados"] for reply in relevant) and not any(
                    ref in refs for reply in relevant for ref in reply["dados"])):
                raise rejection("unresolved_gap", "achados", "needs_position", response["achados"])
            # A selection of highlights must not silently shorten a requested list of registrations.
            if asks_roster:
                for reply in relevant:
                    for ref in reply["dados"]:
                        record = facts[ref]["dados"]
                        if record["metrica"] not in ("posicao_elenco", "posicao_base"):
                            continue
                        if not any(facts[r]["dados"]["referencia"] == record["referencia"] and
                                   facts[r]["dados"]["metrica"] == record["metrica"] for r in refs):
                            roster.append(ref)
                            refs.append(ref)
        statements = [f"{ref} · {factual_text(facts[ref]['dados'])}" for ref in refs]
        sections.insert(0, {"title": "Fatos verificados", "text": "\n".join(statements) or "Sem evidência suficiente.",
                            "refs": refs})
        if self.turn_kind:
            sections.extend(commentary(response, refs, facts, kind=self.turn_kind,
                                       advice_requested=self.advice_requested, unsupported=UNSUPPORTED_TEXT))
            self._check_support(response, reads)
            if "promover" in response:
                sections.append({"title": "Condição da promoção",
                                 "text": "Confirmar a elegibilidade no corte antes de contar com o atleta no profissional.",
                                 "refs": []})
        else:
            for key, title in zip(fields, ("Interpretação", "Hipótese", "Recomendação", "Limites"), strict=True):
                text = response.get(key)
                if text is None:
                    continue
                if (not isinstance(text, str) or not text.strip() or len(text) > 800
                        or UNSUPPORTED_TEXT.search(text)):
                    raise rejection("unsupported_narrative", key, "invalid_text", text)
                sections.append({"title": title, "text": text.strip(), "refs": refs})
        if not refs and not response.get("limite"):
            raise rejection("missing_limitation", "limite", "missing", None)
        if self.advice_requested and not (response.get("recomendacao") or response.get("limite")):
            raise rejection("missing_recommendation", "recomendacao", "needs_action_or_limit", None)
        # Check the pinned generation again, including when there was no follow-up.
        page = self.packet.catalog.call("get_career_context", self.packet.scope | {
            "expected_revision": self.packet.revision}, self.packet.cancelled)
        if page["status"] != "ok" or page["context"]["data_revision"] != self.packet.revision:
            raise EngineError(page.get("error", {}).get("code", "revision_changed"))
        method = "commission/conversation/v1" if self.turn_kind else "commission/v1"
        return {"sections": sections, "investigation": {"method": method, "question": self.question,
                "trace": self.trace, "verified": refs, "added_registrations": roster,
                "comparisons": comparisons, **self.stats()}}
