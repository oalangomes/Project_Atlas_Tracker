"""Read verified Evolution products for the Atlas Intelligence specialists."""
from contextlib import closing
from datetime import date, timedelta

from scripts.atlas_sports_knowledge import SportsKnowledge, TOOLS, VERSION
from scripts.atlas_sports_mcp import SportsTools, ToolError


def _pick(row, *keys):
    return {k: row[k] for k in keys if k in row}


def _table(rows, *columns):
    return {"colunas": list(columns), "linhas": [[row.get(k) for k in columns] for row in rows]}


class _Products:
    """One revision per dossier. Only host-selected data reaches the prompt."""

    def __init__(self, catalog, scope, cancelled, *, on_page=None):
        self.catalog, self.scope, self.cancelled = catalog, scope, cancelled
        self.on_page = on_page
        self.revision = None
        self.facts, self.evidence, self.limits = {}, {}, []

    def read(self, key, tool, **filters):
        # Discovery normalizes an explicit exact mode to the pinned scope.
        if TOOLS[tool].discover and filters.get("mode") == "exact":
            filters.pop("mode")
        query = self.scope | filters
        args = query.copy()
        if TOOLS[tool].paged:
            args["limit"] = 50
        rows, proofs, cursors = [], [], set()
        status = "ok"
        while True:
            if self.revision:
                args["expected_revision"] = self.revision
            page = self.catalog.call(tool, args, self.cancelled)
            if self.on_page is not None:
                self.on_page(page)
            if page["status"] == "error":
                raise ToolError(page["error"]["code"])
            if page.get("schema_version") != VERSION or page["status"] not in {"ok", "partial", "empty", "unavailable"}:
                raise ToolError("invalid_response")
            if page["status"] != "ok":
                status = page["status"]
            context = page["context"]
            revision = context["data_revision"]
            if self.revision and self.revision != revision:
                raise ToolError("revision_changed")
            if (context["layout"] != "H" or any(context.get(k) != v for k, v in self.scope.items())
                    or context["query_parameters"] != query):
                raise ToolError("invalid_response")
            self.revision = revision
            # These rows come straight from the guarded reader, never the model.
            # Bind the original source and all fields to the Evolution receipt.
            if len(page["data"]["items"]) != len(page["provenance"]):
                raise ToolError("invalid_reference")
            for item, proof in zip(page["data"]["items"], page["provenance"], strict=True):
                raw = {k: v for k, v in item.items() if k != "reference_id"}
                expected = self.catalog._reference(tool, query, revision, raw | {"source": proof["source"]})
                if expected != proof or item["reference_id"] != proof["reference_id"]:
                    raise ToolError("invalid_reference")
                rows.append(item)
                proofs.append(proof)
            cursor = page["data"]["next_cursor"]
            if not cursor:
                break
            if len(rows) > 500 or not page["data"]["items"] or cursor in cursors:
                raise ToolError("budget_exceeded")
            cursors.add(cursor)
            args["cursor"] = cursor
        self.evidence[key] = {"tool": tool, "context": context, "items": rows, "provenance": proofs,
                              "schema_version": VERSION, "quality": page["quality"], "warnings": page["warnings"],
                              "status": status}
        if status == "unavailable":
            return []
        return rows

    def add(self, key, source, value, evidence=None):
        self.facts[key] = {"fonte": source, "dados": value}
        self.evidence[evidence or key].setdefault("facts", []).append(key)

    def profile(self, player_id, prefix=""):
        for label, section, source in (("perfil", "profile", "Cadastro • overall e potencial em pontos"),
                                       ("atributos", "attributes", "Cadastro • atributos em pontos"),
                                       ("papeis", "roles", "Atlas • avaliação de atributos e pares da posição no clube"),
                                       ("adequacao", "fit", "Atlas • adequação posicional calculada")):
            key = prefix + label
            rows = self.read(key, "get_player_profile", player_id=player_id, section=section)
            if not rows:
                if section == "profile":
                    raise ToolError("entity_not_found")
                self.limits.append(f"{key} indisponível no corte.")
                continue
            value = rows[0]["value"]
            if section == "profile":
                profile = value
                value = _pick(value, "display_name", "team_name", "primary_position", "alternate_positions",
                              "age", "overall", "potential")
            elif section == "attributes":
                value = {k: v for k, v in value["attributes"].items() if v is not None}
            elif section == "fit":
                value = {k: v for k, v in value.items() if v["inPosition"]}
            self.add(key, source, value)
        return profile

    def performance(self, key, value, prefix="", window=False):
        period = _pick(value, "from_date", "through_date")
        union = _pick(value, "appearances", "minutes", "matchesWithMinutes", "averageRating", "matchesWithRating")
        self.add(prefix + "uniao", "União por partida • média aritmética, prioridade MatchStats por campo",
                 period | union, key)
        stats = value["matchstats"]
        if stats["covered_participants"]:
            if window:
                stats = _pick(stats, "covered_participants", "per90") | {
                    "minutes_played": stats["values"].get("minutes_played")}
            self.add(prefix + "producao", "MatchStats completo • jogos por indicador, taxas por 90 min",
                     period | stats, key)
        else:
            self.limits.append(f"{prefix}Sem atuação com MatchStats completo nessa amostra.")

    def player(self, player_id, comparison_id, scout):
        profile = self.profile(player_id)
        args = {"player_id": player_id}
        rows = self.read("comissao", "get_player_analysis", **args, section="commission")
        if rows:
            player = rows[0]["value"]["player"]
            self.add("comissao", "Comissão • histórico importado, nota ponderada nas atuações válidas",
                     _pick(player, "minutes", "appearances", "valid_form_games", "season_rating")
                     | {"amostra": player["sample"]["label"]})
            self.add("forma", "Comissão • recentes válidas, nota ponderada e diferença para a temporada",
                     _pick(player, "moment", "recent_rating", "recent_appearances", "recent_delta", "recommendation"),
                     "comissao")
            self.add("funcao", "Comissão • posições observadas e rival funcional, notas ponderadas",
                     _pick(player, "observed_roles", "functional_rival"), "comissao")
            for section, key, source, limit in (
                ("keeper", "goleiro", "Atlas • goleiro, amostra por indicador",
                 "xG rival não é pós-finalização e não atribui responsabilidade individual."),
                ("defense", "defesa", "Atlas • posição defensiva observada e contexto estimado",
                 "Contexto defensivo ponderado por minutos não identifica eventos em campo."),
            ):
                extra = self.read(key, "get_player_analysis", **args, section=section)
                if extra:
                    self.add(key, source, extra[0]["value"])
                    self.limits.append(limit)
        else:
            self.limits.append("Comissão individual indisponível para o cadastro neste corte.")
        months = []
        rows = self.read("mensal", "get_player_analysis", **args, section="monthly_summary")
        if rows:
            months = rows[0]["value"]["months"]
            for month in months:
                self.add("mes_" + month["month"].replace("-", "_"),
                         "Relatório mensal • nota aritmética, adversários de divisão superior", month, "mensal")
        else:
            self.limits.append("Sem relatório mensal individual elegível.")
        rows = self.read("desempenho", "compare_players" if comparison_id else "get_player_performance",
                         **args, **({"other_player_id": comparison_id} if comparison_id else {}))
        if comparison_id:
            self.profile(comparison_id, "alternativa_")
        for row in rows:
            value = row["value"]
            prefix = "alternativa_" if value.get("player_id") == comparison_id and comparison_id else ""
            if value["appearances"]:
                self.performance("desempenho", value, prefix)
            else:
                self.limits.append(f"{prefix}Sem participações individuais pelo clube gerido.")
        if not rows:
            self.limits.append("Somente cadastro e evolução disponíveis, sem desempenho no clube gerido.")
        elif rows[0]["value"]["appearances"] and len(months) >= 2:
            start = months[0]["month"] + "-01"
            split = date.fromisoformat(months[-1]["month"] + "-01")
            end = self.date.isoformat()
            windows = self.read("janelas", "compare_player_periods", **args,
                                left_from_date=start, left_through_date=(split - timedelta(days=1)).isoformat(),
                                right_from_date=split.isoformat(), right_through_date=end)
            for row in windows:
                self.performance("janelas", row["value"], "janela_" + row["item_id"] + "_", window=True)
        history = self.read("historico", "get_player_history", **args, section="attributes",
                            from_date=(self.date - timedelta(days=60)).isoformat(),
                            through_date=(self.date - timedelta(days=1)).isoformat())
        earlier = next((r for r in reversed(history) if r["value"]["season_index"] == self.scope["season_index"]), None)
        if earlier:
            data = earlier["value"]
            self.add("historico", "Cadastro anterior • primeira observação nos 60 dias anteriores da temporada",
                     _pick(data, "career_date", "overall", "potential", "attributes", "primary_position", "team_name"))
            delta = self.read("evolucao", "compare_snapshots", **args, earlier_snapshot_id=int(earlier["item_id"]))
            self.add("evolucao", "Atlas • diferença de overall em pontos",
                     _pick(delta[0]["value"], "metric", "values", "delta"))
        else:
            self.limits.append("Sem cadastro anterior nos últimos 60 dias da temporada para esta identidade.")
        self.limits.append("Atuações restritas ao clube gerido. Ausência de registro não equivale a zero.")
        if scout:
            self.pools()
            self.limits.append("Sem confirmação de disponibilidade, contrato ou preço.")
        return profile["identity"]["key"]

    def pools(self):
        rows = self.read("profundidade", "get_current_squad", section="pools")
        if rows:
            self.add("profundidade", "Atlas • grupos de posição, adequação automática e overall efetivo",
                     {r["item_id"]: r["value"] for r in rows})
        self.limits.append("Grupos sobrepostos. Opções exibidas até a profundidade desejada por grupo.")

    def team(self, agent):
        self.pools()
        for key, tool, filters, source, cols in (
            ("elenco", "get_current_squad", {}, "Cadastro e folha gravada",
             ("display_name", "primary_position", "teamsheet_slot_label", "overall")),
            ("comissao", "get_current_squad", {"section": "commission"},
             "Comissão • utilização importada e nota ponderada nas atuações válidas",
             ("display_name", "position", "match_position", "minutes", "appearances", "valid_form_games",
              "season_rating", "moment", "sample")),
            ("base", "get_youth_squad", {}, "Cadastro da base", ("display_name", "primary_position", "overall",
                                                                 "potential", "age")),
        ):
            rows = self.read(key, tool, **filters)
            if rows:
                self.add(key, source, _table([r["value"] for r in rows], *cols))
            else:
                self.limits.append(f"{source} sem registros elegíveis.")
        for row in self.read("identidade", "get_current_squad", section="team_identity"):
            self.add(row["item_id"], "Comissão • identidade coletiva e continuidade do XI", row["value"], "identidade")
        rows = self.read("resultados", "get_team_performance")
        if rows:
            self.add("resultados", "Atlas • resultados e MatchStats da equipe",
                     _pick(rows[0], "denominator", "value", "coverage"))
        self.limits.extend(["Folha gravada não comprova titularidade, hierarquia ou função observada.",
                            "Rotação descreve partidas inteiras. Não há rastreamento espacial ou prova de causalidade.",
                            "Cadastro juvenil não demonstra desempenho profissional."])
        if agent in {"squad", "director"}:
            planning = self.read("planejamento", "get_current_squad", section="planning")
            if planning:
                self.add("planejamento", "Atlas • estrutura e distribuição de aparições importadas",
                         planning[0]["value"])
                usage = [r["value"] | r["value"]["development"] for r in planning[1:]]
                self.add("utilizacao", "Atlas • aparições importadas, participação relativa ao máximo (%) e evolução",
                         _table(usage, "display_name", "primary_position", "age", "appearances", "usage_category",
                                "appearance_share", "overall_current", "overall_change", "potential_current",
                                "potential_change"), "planejamento")
            self.limits.append("Uso relativo não comprova vaga ou sucessão. Sem validação de vigência contratual.")
        if agent == "tactical":
            presets = [row["value"] for row in self.read("taticas", "get_current_squad", section="tactics")]
            if presets:
                self.add("taticas", "Save • folhas e presets gravados",
                         _table(presets, "sheet", "defaultSheet", "name", "active", "formation", "buildUp", "lineHeight"))
                for index, preset in enumerate(presets):
                    if preset["active"]:
                        self.add(f"preset_{index}", "Save • funções gravadas no preset ativo da folha",
                                 _pick(preset, "sheet", "name", "defaultSheet") | _table(
                                     preset["players"], "name", "position", "role", "focus"), "taticas")
            else:
                self.limits.append("Sem preset tático gravado disponível no corte.")
            sectors = self.read("setores", "get_current_squad", section="sectors")
            if sectors:
                self.add("setores", "Atlas • contexto defensivo estimado por setor", [r["value"] for r in sectors])
            self.limits.append("Contexto defensivo ponderado por minutos não identifica eventos em campo.")
        if agent == "director":
            self.limits.append("Sem informação de disponibilidade ou preço de mercado.")

    def match(self, fixture):
        rows = self.read("partida", "get_match_details", fixture_id=fixture)
        match = rows[0]["value"]
        if match["fixture_state"] != "completed" or not match["managed_team_involved"]:
            raise ToolError("fixture_unavailable")
        self.add("partida", "Calendário e resultado", _pick(match, "date", "competition_name", "home_team_name",
                                                          "away_team_name", "home_score", "away_score",
                                                          "home_penalties", "away_penalties"))
        rows = self.read("relatorio", "get_match_statistics", fixture_id=fixture, section="report")
        if not rows:
            self.limits.append("Sem relatório com MatchStats completo. Recuperação parcial não comprova atuações.")
            partial = self.read("parcial", "get_match_statistics", fixture_id=fixture)
            if partial:
                self.add("parcial", "Recuperação parcial por equipe", [r["value"] for r in partial])
        for row in rows:
            key, value = row["item_id"], row["value"]
            if key == "match_players":
                value = _table(value, "name", "team_side", "registered_position", "observed_position", "starter",
                               "minutes", "rating", "goals_derived", "assists", "shots", "key_passes",
                               "interceptions", "tackles", "saves")
            self.add(key, "Comissão • relatório pós-partida", value, "relatorio")
        self.limits.append("Sem cronologia de eventos ou movimentações espaciais. Cadastro não comprova posição em jogo.")


def build_products(database, scope, request, cancelled, *, authority=None):
    """Use a sealed H checkpoint or bind to the live read-only H authority."""
    legacy = SportsTools(database, scope["workspace"], scope["career_id"], scope["snapshot_id"],
                         immutable=authority is None)
    with closing(SportsKnowledge(legacy, authority=authority)) as catalog:
        return collect_products(catalog, scope, request, cancelled)


def collect_products(catalog, scope, request, cancelled):
    packet = _Products(catalog, scope, cancelled)
    context = packet.read("contexto", "get_career_context")[0]["value"]
    packet.date = date.fromisoformat(context["career_date"])
    packet.add("contexto", "Snapshot", _pick(context, "career_date", "managed_team_name"))
    agent = request["agent"]
    identity = f'team:{context["managed_team_ea_id"]}'
    if agent in {"player", "scout"}:
        identity = packet.player(request["player_id"], request.get("comparison_id"), agent == "scout")
    elif agent == "match":
        packet.match(request["fixture_id"])
        identity += f':fixture:{request["fixture_id"]}'
    elif agent in {"squad", "tactical", "director", "commission"}:
        packet.team(agent)
    else:
        raise ToolError("invalid_agent")
    return {"identity": identity, "facts": packet.facts, "evidence": packet.evidence,
            "limitations": packet.limits}
