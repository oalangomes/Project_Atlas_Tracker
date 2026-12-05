async function renderCompare(isCurrent: () => boolean) {
    const snaps = state.snapshots.slice().sort((a: any, b: any) => a.import_sequence - b.import_sequence);
    if (!state.compareFrom)
        state.compareFrom = Number(snaps[0]?.id);
    if (!state.compareTo)
        state.compareTo = Number(snaps.at(-1)?.id);
    const opts = (id: any) => snaps.map((s: any) => `<option value="${s.id}" ${Number(id) === Number(s.id) ? "selected" : ""}>${dateText(s.career_date)} · #${s.import_sequence}</option>`).join("");
    let result: JsonRecord | null = null;
    if (state.compareFrom && state.compareTo && Number(state.compareFrom) !== Number(state.compareTo))
        result = await api(`/api/careers/${state.careerId}/compare?from=${state.compareFrom}&to=${state.compareTo}`);
    if (!isCurrent()) return;
    content.innerHTML = `<div class="content-inner">${pageHead("Snapshot comparison", "Squad, development, statistics and result changes between two states")}<section class="card pad"><div class="compare-pickers"><label><span class="card-title">From</span><select id="compareFrom" class="filter-select" style="width:100%">${opts(state.compareFrom)}</select></label><div class="compare-arrow">→</div><label><span class="card-title">To</span><select id="compareTo" class="filter-select" style="width:100%">${opts(state.compareTo)}</select></label></div></section>${!result ? `<div style="margin-top:14px">${emptyState("Choose two different snapshots", "At least two imported states are required for a comparison.")}</div>` : `<div class="grid metrics" style="margin-top:14px">${metric("New players", num(result.summary.added_players), "in the squad", "green")}${metric("Departures", num(result.summary.removed_players), "no longer in the squad", "red")}${metric("Changed", num(result.summary.changed_players), "OVR, POT, contract…", "blue")}${metric("New results", num(result.summary.new_results), "completed matches")}${metric("Loan changes", num(result.summary.new_loans + result.summary.ended_loans), "starts and ends", "amber")}</div><div class="grid two-col"><section class="card"><header class="card-header"><h2>New players</h2></header><div class="card-body list">${result.addedPlayers.map((p: any) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)}</small></div>${overallBadge(p.overall)}</div>`).join("") || '<span class="muted">No arrivals.</span>'}</div></section><section class="card"><header class="card-header"><h2>Departures</h2></header><div class="card-body list">${result.removedPlayers.map((p: any) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)}</small></div>${overallBadge(p.overall)}</div>`).join("") || '<span class="muted">No departures.</span>'}</div></section></div><section class="card" style="margin-top:14px"><header class="card-header"><h2>Player development and contract changes</h2></header>${table([{ label: "Players" }, { label: "Old OVR", cls: "center" }, { label: "New OVR", cls: "center" }, { label: "Δ", cls: "num" }, { label: "POT Δ", cls: "num" }, { label: "Wage Δ", cls: "num" }, { label: "Changed" }], result.changedPlayers.map((p: any) => `<tr><td>${playerLink(p.player_id, p.display_name)}</td><td class="center">${overallBadge(p.before.overall)}</td><td class="center">${overallBadge(p.after.overall)}</td><td class="num">${delta(p.overall_delta)}</td><td class="num">${delta(p.potential_delta)}</td><td class="num">${p.wage_delta != null ? `${p.wage_delta > 0 ? "+" : ""}${money(p.wage_delta)}` : "–"}</td><td>${p.changed_fields.map((f: any) => `<span class="mini-tag">${esc(f)}</span>`).join(" ")}</td></tr>`))}</section><div class="grid two-col" style="margin-top:14px"><section class="card"><header class="card-header"><h2>New results</h2></header>${renderMatchRows(result.newResults)}</section><section class="card"><header class="card-header"><h2>Statistics gained</h2></header><div class="card-body list">${result.statDeltas.slice(0, 20).map((p: any) => `<div class="list-row"><div class="list-main">${playerLink(p.player_id, p.display_name)}<small>+${num(p.appearances)} apps</small></div><div class="list-value"><strong>+${num(p.goals)} G</strong><small>+${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No statistical changes.</span>'}</div></section></div>`}</div>`;
    const f = $("#compareFrom", content), t = $("#compareTo", content);
    f.onchange = () => { state.compareFrom = Number(f.value); void render(false); };
    t.onchange = () => { state.compareTo = Number(t.value); void render(false); };
}
const chronologyLabels = {
    title: ["Linha do tempo da carreira", "Career timeline", "Cronología de la carrera"],
    subtitle: ["Eventos registrados ou derivados das importações até o corte selecionado", "Events recorded or derived from imports up to the selected snapshot", "Eventos registrados o derivados de las importaciones hasta el corte seleccionado"],
    compare: ["Comparar snapshots", "Compare snapshots", "Comparar snapshots"],
    events: ["Eventos", "Events", "Eventos"],
    scope: ["até o corte selecionado", "up to the selected snapshot", "hasta el corte seleccionado"],
    exact: ["Data registrada na fonte", "Date recorded in source", "Fecha registrada en la fuente"],
    exactHint: ["a fonte informa uma data", "source includes a date", "la fuente incluye una fecha"],
    snapshot: ["Observado entre snapshots", "Observed between snapshots", "Observado entre snapshots"],
    snapshotHint: ["data da observação, não do evento", "observation date, not event date", "fecha de observación, no del evento"],
    estimated: ["Data estimada", "Estimated date", "Fecha estimada"],
    estimatedHint: ["estimativa identificada", "explicitly labelled estimate", "estimación identificada"],
    manual: ["Registro manual", "Manual record", "Registro manual"],
    unknownPrecision: ["Precisão indisponível", "Precision unavailable", "Precisión no disponible"],
    unknownHint: ["sem data do evento comprovada", "event date unavailable", "sin fecha del evento comprobada"],
    noDate: ["Data indisponível", "Date unavailable", "Fecha no disponible"],
    noSource: ["Fonte indisponível", "Source unavailable", "Fuente no disponible"],
    source: ["Fonte", "Source", "Fuente"],
    comparisonSource: ["Comparação entre snapshots", "Snapshot comparison", "Comparación entre snapshots"],
    fixtureSource: ["Derivado das partidas", "Derived from fixtures", "Derivado de los partidos"],
    search: ["Buscar na linha do tempo…", "Search timeline…", "Buscar en la cronología…"],
    all: ["Todos os eventos", "All events", "Todos los eventos"],
    visible: ["visíveis", "visible", "visibles"],
    empty: ["Nenhum evento encontrado", "No matching events", "No se encontraron eventos"],
    adjust: ["Ajuste os filtros ou o termo de busca.", "Adjust the filters or search term.", "Ajusta los filtros o el término de búsqueda."],
    snapshotEvent: ["Snapshot capturado", "Snapshot captured", "Snapshot capturado"],
    seasonLabel: ["Temporada", "Season", "Temporada"],
    versus: ["contra", "against", "contra"],
    win: ["Vitória", "Win", "Victoria"],
    loss: ["Derrota", "Loss", "Derrota"],
    draw: ["Empate", "Draw", "Empate"],
    unknownOpponent: ["Adversário indisponível", "Opponent unavailable", "Rival no disponible"],
    unknownCompetition: ["Competição indisponível", "Competition unavailable", "Competición no disponible"],
    missingValue: ["Não registrado", "Not recorded", "No registrado"],
    roleUnset: ["Papel não definido", "Role not set", "Rol no definido"],
    unknownRole: ["Papel desconhecido", "Unknown role", "Rol desconocido"],
    months: ["meses", "months", "meses"],
    perWeek: ["por semana", "per week", "por semana"],
    loanInEnd: ["Fim do empréstimo de entrada", "Incoming loan ends", "Fin de la cesión de entrada"],
    loanOutEnd: ["Fim do empréstimo de saída", "Outgoing loan ends", "Fin de la cesión de salida"],
    partnerClub: ["Clube relacionado", "Partner club", "Club relacionado"],
    youthRecorded: ["Jogador da base registrado", "Academy player recorded", "Jugador de cantera registrado"],
    awardRecorded: ["Premiação registrada", "Award recorded", "Premio registrado"],
    awardCode: ["Código do prêmio", "Award code", "Código del premio"],
    count: ["Quantidade", "Count", "Cantidad"],
    arrival: ["Entrada no elenco", "Joined the squad", "Entrada en la plantilla"],
    departure: ["Saída do elenco", "Left the squad", "Salida de la plantilla"],
    lastClub: ["Último clube registrado", "Last recorded club", "Último club registrado"],
    biggestWin: ["Maior vitória no recorte capturado", "Biggest win in the captured data", "Mayor victoria en los datos capturados"],
    bestRating: ["Maior nota por partida no recorte capturado", "Best match rating in the captured data", "Mejor nota por partido en los datos capturados"],
    rating: ["Nota", "Rating", "Nota"],
    matchLink: ["Abrir partida", "Open match", "Abrir partido"],
    playerLink: ["Perfil do jogador", "Player profile", "Perfil del jugador"],
    competitionLink: ["Competição", "Competition", "Competición"],
    clubLink: ["Perfil do clube", "Club profile", "Perfil del club"],
} as const;
function chronologyText(key: keyof typeof chronologyLabels): string {
    return chronologyLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function chronologyTypeText(type: any): string {
    const labels: Record<string, readonly string[]> = {
        match: ["Partida", "Match", "Partido"], contract: ["Contrato", "Contract", "Contrato"],
        loan: ["Empréstimo", "Loan", "Cesión"], transfer: ["Transferência", "Transfer", "Traspaso"],
        season: ["Temporada", "Season", "Temporada"], competition_result: ["Resultado em competição", "Competition result", "Resultado en competición"],
        youth: ["Base", "Academy", "Cantera"], award: ["Premiação", "Award", "Premio"],
        squad: ["Elenco", "Squad", "Plantilla"], development: ["Evolução", "Development", "Evolución"],
        snapshot: ["Snapshot", "Snapshot", "Snapshot"], milestone: ["Marco", "Milestone", "Hito"],
    };
    return labels[String(type)]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? String(type ?? "");
}
function chronologyEventText(event: any): {title: string; description: string} {
    const legacy = {title: String(event.title ?? ""), description: String(event.description ?? "")};
    const presentation = event.presentation, values = presentation?.values;
    if (!values || typeof values !== "object" || Array.isArray(values)) return legacy;
    const t = chronologyText, v = values;
    const named = (value: any, fallback = t("missingValue")) => value == null || value === "" ? fallback : String(value);
    const score = `${num(v.goalsFor)}:${num(v.goalsAgainst)}`;
    const overall = `OVR ${num(v.overall)} · POT ${num(v.potential)}`;
    switch (presentation.key) {
        case "snapshot": return {title: t("snapshotEvent"), description: `Snapshot ${named(v.snapshot)} · ${t("seasonLabel")} ${num(v.season)}`};
        case "match": {
            const knownScore = [v.goalsFor, v.goalsAgainst].every(value => typeof value === "number" && Number.isInteger(value) && value >= 0);
            const outcome = !knownScore ? chronologyTypeText("match") : v.goalsFor > v.goalsAgainst ? t("win") : v.goalsFor < v.goalsAgainst ? t("loss") : t("draw");
            return {title: `${outcome} ${t("versus")} ${named(v.opponent, t("unknownOpponent"))}`,
                description: `${named(v.competition, t("unknownCompetition"))} · ${score}`};
        }
        case "contract": {
            // Same recorded FC26 roles as the attribute report; no minutes entitlement.
            const roles: Record<string, readonly string[]> = {1: ["Crucial", "Crucial", "Crucial"], 2: ["Importante", "Important", "Importante"],
                3: ["Rotação", "Rotation", "Rotación"], 4: ["Elenco", "Squad", "Plantilla"], 5: ["Promessa", "Prospect", "Promesa"]};
            const roleCode = v.role == null || v.role === "" || typeof v.role === "boolean" ? NaN : Number(v.role);
            const role = v.role == null || v.role === "" ? t("missingValue") : roleCode === 0 || roleCode === -1 ? t("roleUnset")
                : roles[roleCode]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? `${t("unknownRole")} (${named(v.role)})`;
            const wage = v.wage == null ? "–" : `${num(v.wage)} €`;
            return {title: `${chronologyTypeText("contract")}: ${named(v.player)}`,
                description: `${role} · ${num(v.months)} ${t("months")} · ${wage} ${t("perWeek")}`};
        }
        case "loan_end":
            if (typeof v.incoming !== "boolean") return legacy;
            return {title: `${t(v.incoming ? "loanInEnd" : "loanOutEnd")}: ${named(v.player)}`,
                description: `${t("partnerClub")}: ${named(v.club)}`};
        case "youth": return {title: `${t("youthRecorded")}: ${named(v.player)}`, description: `${named(v.position)} · ${overall}`};
        case "award": return {title: `${t("awardRecorded")}: ${named(v.player)}`, description: `${t("awardCode")} ${named(v.awardType)} · ${t("count")} ${num(v.count)}`};
        case "squad_arrival": return {title: `${t("arrival")}: ${named(v.player)}`, description: overall};
        case "squad_departure": return {title: `${t("departure")}: ${named(v.player)}`, description: `${t("lastClub")}: ${named(v.club)}`};
        case "development": return {title: `${chronologyTypeText("development")}: ${named(v.player)}`, description: `OVR ${num(v.before)} → ${num(v.after)}`};
        case "biggest_win": return {title: t("biggestWin"), description: `${score} ${t("versus")} ${named(v.opponent, t("unknownOpponent"))}`};
        case "best_rating": return {title: t("bestRating"), description: `${named(v.player)} · ${t("rating")} ${num(v.rating, 1)}`};
        default: return legacy;
    }
}
function chronologyCalendarDate(value: any): Date | null {
    // Career dates are calendar days, never operational instants or local-zone guesses.
    return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
        ? timestampDate(`${value}T12:00:00Z`) : null;
}
function chronologyDateMarkup(value: any): string {
    const date = chronologyCalendarDate(value);
    return date ? `<time datetime="${esc(value)}">${new Intl.DateTimeFormat(atlasLanguage(), {timeZone: "UTC"}).format(date)}</time>`
        : `<span title="${esc(value ?? "")}">${chronologyText("noDate")}</span>`;
}
function chronologyPrecisionMarkup(event: any): string {
    if (event.precision === "exact" && chronologyCalendarDate(event.date)) return statusBadge(chronologyText("exact"), "good");
    if (event.precision === "snapshot") return statusBadge(chronologyText("snapshot"), "");
    if (event.precision === "estimated") return statusBadge(chronologyText("estimated"), "warn");
    if (event.precision === "manual") return statusBadge(chronologyText("manual"), "");
    return statusBadge(chronologyText("unknownPrecision"), "");
}
function chronologySourceMarkup(value: any): string {
    const source = String(value ?? "").trim();
    const label = source === "snapshot comparison" ? chronologyText("comparisonSource")
        : source === "derived from fixtures" ? chronologyText("fixtureSource") : source || chronologyText("noSource");
    return `<span class="source-note" title="${esc(source)}">${chronologyText("source")}: ${esc(label)}</span>`;
}
function chronologyEntityLink(event: any) {
    if (event.fixture_id) return matchLink(event.fixture_id, chronologyText("matchLink"));
    if (event.player_id) return playerLink(event.player_id, chronologyText("playerLink"));
    if (event.competition_id) return competitionLink(event.competition_id, chronologyText("competitionLink"));
    if (event.club_id) return clubLink(event.club_id, chronologyText("clubLink"));
    return "";
}
function chronologyIcon(type: any) { const icons: Record<string, string> = { match: "⚽", contract: "✍", loan: "↔", transfer: "⇄", season: "S", competition_result: "★", youth: "◇", award: "★", squad: "+", development: "↗", snapshot: "●", milestone: "◆" }; return icons[String(type)] || "•"; }
function careerFeedMarkup(feed: any): string {
    const language = atlasLanguage();
    const lexicon = {
        "pt-BR": {title:"Feed da carreira", types:{news:"Notícias", social:"Publicações", chat:"Conversas"}, key:"Código do jogo", count:"Ocorrências", source:"Captura do feed em", empty:"Nenhum registro do feed disponível até este corte.", details:"O arquivo da carreira traz códigos e contagens. O texto e a data de cada ocorrência são indisponíveis."},
        "en-GB": {title:"Career feed", types:{news:"News", social:"Posts", chat:"Conversations"}, key:"Game key", count:"Occurrences", source:"Feed captured on", empty:"No feed records available by this snapshot.", details:"The career file contains game keys and counts. Individual messages and their dates are unavailable."},
        "es-ES": {title:"Actividad de la carrera", types:{news:"Noticias", social:"Publicaciones", chat:"Conversaciones"}, key:"Código del juego", count:"Ocurrencias", source:"Captura de actividad del", empty:"No hay registros de actividad disponibles hasta esta captura.", details:"El archivo de carrera contiene códigos y cantidades. El texto y la fecha de cada aparición no están disponibles."},
    };
    const words = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    if (!feed?.records?.length) {
        return `<section class="card pad"><h2 class="card-title">${words.title}</h2><p class="data-note">${words.empty}</p></section>`;
    }
    const groups = Object.entries(words.types).flatMap(([category, label]) => {
        const records = feed.records.filter((item: any) => item.category === category);
        if (!records.length) return [];
        const rows = records.map((item: any) => `<tr><td class="mono">${esc(item.key)}</td><td class="num">${num(item.count)}</td></tr>`);
        return [`<details class="match-p0-fold"><summary>${esc(label)} · ${num(feed.countsByCategory[category])} ${esc(words.count.toLowerCase())}</summary>${table([{label:words.key},{label:words.count,cls:"num"}],rows)}</details>`];
    });
    return `<section class="card pad" aria-label="${esc(words.title)}"><h2 class="card-title">${esc(words.title)}</h2><p class="data-note">${esc(words.source)} ${dateText(feed.source.observedCareerDate)}. ${esc(words.details)}</p>${groups.join("")}</section>`;
}
async function renderChronology(isCurrent: () => boolean) {
    const d = await api(`/api/careers/${state.careerId}/chronology?snapshot_id=${state.snapshotId}`);
    if (!isCurrent()) return;
    const t = chronologyText;
    const types = [...new Set([...Object.keys(d.summary.by_type || {}),
        ...(state.chronologyType === "all" ? [] : [state.chronologyType])])].sort();
    const normalize = (value: string) => value.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
    const events = d.events.map((event: any, index: number) => {
        const text = chronologyEventText(event);
        return {event, index, text, search: normalize(`${text.title} ${text.description} ${event.title} ${event.description} ${chronologyTypeText(event.type)}`)};
    });
    const matching = (query: string, type: string): Set<number> => {
        const search = normalize(query.trim());
        return new Set(events.filter((item: any) => (type === "all" || item.event.type === type)
            && item.search.includes(search)).map((item: any) => item.index));
    };
    const visible = matching(state.chronologyQuery, state.chronologyType);
    const groups = new Map<string, typeof events>();
    for (const item of events) {
        const key = chronologyCalendarDate(item.event.date) ? item.event.date.slice(0, 7) : "no-date";
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key)!.push(item);
    }
    content.innerHTML = `<div class="content-inner">${pageHead(t("title"), t("subtitle"), `<button class="button" data-route="compare">${t("compare")}</button>`)}
        <div class="grid metrics">${metric(t("events"), num(d.summary.event_count), t("scope"))}${metric(t("exact"), num(d.summary.exact), t("exactHint"), "green")}${metric(t("snapshot"), num(d.summary.snapshot_based), t("snapshotHint"), "blue")}${metric(t("estimated"), num(d.summary.estimated), t("estimatedHint"), "amber")}${d.summary.unknown > 0 ? metric(t("noDate"), num(d.summary.unknown), t("unknownHint"), "amber") : ""}</div>
        ${careerFeedMarkup(d.saveCareerFeed)}<div class="filter-row"><input id="chronologyQuery" class="filter-input" value="${esc(state.chronologyQuery)}" placeholder="${t("search")}" aria-label="${t("search")}"><select id="chronologyType" class="filter-select" aria-label="${t("events")}"><option value="all">${t("all")}</option>${types.map(type => `<option value="${esc(type)}" ${type === state.chronologyType ? "selected" : ""}>${esc(chronologyTypeText(type))} (${num(d.summary.by_type?.[type] ?? d.events.filter((event: any) => event.type === type).length)})</option>`).join("")}</select><span class="chip" data-chronology-visible role="status" aria-live="polite" aria-atomic="true">${num(visible.size)} ${t("visible")}</span></div>
        <div class="career-chronology" data-chronology-events ${visible.size ? "" : "hidden"}>${[...groups.entries()].map(([month, items]) => {
            const count = items.filter((item: any) => visible.has(item.index)).length;
            return `<section class="chronology-month" data-chronology-month ${count ? "" : "hidden"}><header><h2>${month === "no-date" ? t("noDate") : new Intl.DateTimeFormat(atlasLanguage(), {month: "long", year: "numeric", timeZone: "UTC"}).format(chronologyCalendarDate(`${month}-15`)!)}</h2><span data-chronology-month-count>${num(count)} ${t("events").toLowerCase()}</span></header><div class="chronology-line">${items.map(({event, index, text}: any) => `<article class="chronology-event type-${esc(event.type)} importance-${num(event.importance)}" data-chronology-event="${index}" ${visible.has(index) ? "" : "hidden"}><div class="chronology-marker">${chronologyIcon(event.type)}</div><div class="chronology-card card"><div class="chronology-meta">${chronologyDateMarkup(event.date)}${statusBadge(chronologyTypeText(event.type))}${chronologyPrecisionMarkup(event)}</div><h3>${esc(text.title)}</h3><p>${esc(text.description)}</p><footer>${chronologySourceMarkup(event.source)}${chronologyEntityLink(event)}</footer></div></article>`).join("")}</div></section>`;
        }).join("")}</div><div data-chronology-empty ${visible.size ? "hidden" : ""}>${emptyState(t("empty"), t("adjust"))}</div></div>`;
    const q = $<HTMLInputElement>("#chronologyQuery", content), type = $<HTMLSelectElement>("#chronologyType", content);
    const filter = () => {
        if (!isCurrent()) return;
        state.chronologyQuery = q.value;
        state.chronologyType = type.value;
        const matches = matching(q.value, type.value);
        // Keep controls and entity links mounted: typing must not replace focus,
        // selection or an in-progress composition, nor refetch the same data.
        for (const card of $$<HTMLElement>("[data-chronology-event]", content)) {
            card.hidden = !matches.has(Number(card.dataset.chronologyEvent));
        }
        for (const group of $$<HTMLElement>("[data-chronology-month]", content)) {
            const count = group.querySelectorAll("[data-chronology-event]:not([hidden])").length;
            group.hidden = count === 0;
            const label = group.querySelector<HTMLElement>("[data-chronology-month-count]");
            if (label) label.textContent = `${num(count)} ${t("events").toLowerCase()}`;
        }
        $("[data-chronology-events]", content).hidden = matches.size === 0;
        $("[data-chronology-empty]", content).hidden = matches.size !== 0;
        $("[data-chronology-visible]", content).textContent = `${num(matches.size)} ${t("visible")}`;
    };
    q.oninput = filter;
    type.onchange = filter;
}
async function renderSnapshots(isCurrent: () => boolean) { const careerId = Number(state.careerId), snapshotId = Number(state.snapshotId); const coverage = await api(`/api/snapshots/${snapshotId}/coverage`);
    if (!isCurrent()) return;
    content.innerHTML = `<div class="content-inner">${pageHead("Snapshot timeline", "Immutable career states", `<button class="button primary" data-route="compare">Compare snapshots</button>`)}<div class="grid split-65"><section class="card"><header class="card-header"><h2>Career history</h2></header><div class="card-body timeline">${state.snapshots.slice().sort((a: any, b: any) => a.import_sequence - b.import_sequence).map((s: any) => `<div class="timeline-item ${Number(s.id) === Number(state.snapshotId) ? "current" : ""}"><h3><button class="entity-link" data-snapshot="${s.id}">${dateText(s.career_date)}</button></h3><p>Season ${Number(s.season_index) + 1} · Sequence ${num(s.import_sequence)} · ${esc(s.exporter_version || "")}</p></div>`).join("")}</div></section><aside class="grid"><section class="card pad"><h3 class="card-title">Data coverage for the selected snapshot</h3><div class="grid coverage-grid">${Object.entries(coverage.counts).map(([k, v]: any) => `<div class="coverage-card card"><strong>${num(v)}</strong><small>${esc(k.replaceAll("_", " "))}</small></div>`).join("")}</div></section><section class="card"><header class="card-header"><h2>Imported files</h2></header>${table([{ label: "File" }, { label: "Rows", cls: "num" }, { label: "Size", cls: "num" }, { label: "Status" }], coverage.files.map((f: any) => `<tr><td class="mono">${esc(f.file_name)}</td><td class="num">${num(f.row_count)}</td><td class="num">${compact(f.byte_size)}B</td><td>${statusBadge(f.status || "–", f.status === "ok" ? "good" : "")}</td></tr>`))}</section></aside></div></div>`; const panel = content.querySelector(".coverage-grid")?.parentElement; panel?.insertAdjacentHTML("beforeend", snapshotMatchEvidenceMarkup(coverage.matchEvidence || [])); if (panel) bindSnapshotCoverageAudit(panel, isCurrent, careerId, snapshotId); }
const importViewLabels = {
    title: ["Registro de importações", "Import log", "Registro de importaciones"],
    subtitle: ["Snapshots, pulsos diários/de movimentação e detalhes de partidas do FC26", "Snapshots, daily/transfer pulses and detailed FC26 match data", "Snapshots, pulsos diarios/de traspasos y detalles de partidos de FC26"],
    scope: ["Operação atual do workspace; os registros não são limitados ao snapshot selecionado.", "Current workspace operation; records are not limited to the selected snapshot.", "Operación actual del workspace; los registros no se limitan al snapshot seleccionado."],
    scan: ["Verificar agora", "Scan now", "Comprobar ahora"],
    careerDate: ["Data da carreira", "Career date", "Fecha de la carrera"],
    full: ["Snapshot completo", "Full snapshot", "Snapshot completo"],
    pulse: ["Pulso de movimentações", "Transfer pulse", "Pulso de traspasos"],
    snapshotFrom: ["dados do snapshot de", "snapshot data from", "datos del snapshot del"],
    unknown: ["Informação indisponível", "Information unavailable", "Información no disponible"],
    pulses: ["Pulsos diários/de movimentação", "Daily/transfer pulses", "Pulsos diarios/de traspasos"],
    latest: ["mais recente", "latest", "más reciente"],
    none: ["Nenhum importado", "None imported yet", "Ninguno importado"],
    exports: ["Exports MatchStats", "MatchStats exports", "Exports MatchStats"],
    linked: ["com vínculo inequívoco", "linked unambiguously", "con vínculo inequívoco"],
    pending: ["Exports sem vínculo", "Unlinked exports", "Exports sin vínculo"],
    review: ["Mantidos sem vínculo para revisão", "Left unlinked for review", "Sin vínculo, pendientes de revisión"],
    noPending: ["Nenhuma partida detalhada sem vínculo", "No unlinked detailed matches", "Ningún partido detallado sin vínculo"],
    detection: ["AutoCapture e detecção de importações", "AutoCapture and import detection", "AutoCapture y detección de importaciones"],
    detectionHelp: ["O Atlas processa snapshots completos, pulsos diários e MatchStats separadamente.", "Tracker handles full snapshots, lightweight daily pulses and MatchStats separately.", "Atlas procesa snapshots completos, pulsos diarios y MatchStats por separado."],
    pulseHelp: ["Os pulsos avançam o relógio global da carreira entre snapshots completos e registram transferências e empréstimos. Atributos, estatísticas e elenco continuam vindo dos snapshots completos. MatchStats são importados separadamente de", "Transfer pulses advance the global career clock between full snapshots and record transfers and loans. Full snapshots remain the source for attributes, statistics and squad state. MatchStats are imported separately from", "Los pulsos avanzan el reloj global de la carrera entre snapshots completos y registran traspasos y cesiones. Los atributos, las estadísticas y la plantilla siguen procediendo de snapshots completos. MatchStats se importa por separado desde"],
    roots: ["Pastas monitoradas do MatchStats", "Watched MatchStats paths", "Carpetas supervisadas de MatchStats"],
    recent: ["Pulsos diários/de movimentação recentes", "Latest daily/transfer pulses", "Pulsos diarios/de traspasos recientes"],
    shown: ["exibidos", "shown", "mostrados"],
    empty: ["Nenhum pulso diário/de movimentação foi importado.", "No daily/transfer pulse has been imported yet.", "No se ha importado ningún pulso diario/de traspasos."],
    players: ["Jogadores", "Players", "Jugadores"],
    loans: ["Empréstimos", "Loans", "Cesiones"],
    imported: ["Importado em", "Imported", "Importado el"],
    pulseId: ["ID do pulso", "Pulse ID", "ID del pulso"],
    events: ["Eventos de snapshots e importação", "Snapshot and importer events", "Eventos de snapshots e importación"],
    time: ["Data e hora", "Date and time", "Fecha y hora"],
    timeNote: ["Horário local, com fuso em cada registro. Valores sem fuso identificado mantêm o original.", "Local time, with a timezone on each record. Values without an identified timezone retain the original.", "Hora local, con zona horaria en cada registro. Los valores sin zona horaria identificada conservan el original."],
    level: ["Nível", "Level", "Nivel"],
    code: ["Código", "Code", "Código"],
    message: ["Mensagem", "Message", "Mensaje"],
    reset: ["Redefinir dados da carreira", "Reset career data", "Restablecer datos de la carrera"],
    resetHelp: ["Para testes ou retomada a partir de um snapshot completo anterior.", "For testing or a clean restart from an earlier full snapshot.", "Para pruebas o para empezar desde un snapshot completo anterior."],
    destructive: ["Destrutivo", "Destructive", "Destructivo"],
    resetScope: ["A redefinição mantém os snapshots completos até o alvo selecionado, inclusive. Snapshots posteriores, pulsos, MatchStats e dados do Atlas específicos da carreira são removidos. Configurações globais, referências e mídia são mantidas. O Atlas cria um backup do banco antes de cada redefinição.", "A hard reset keeps all full snapshots up to and including the selected target. Later snapshots, daily/transfer pulses, MatchStats and career-specific Tracker state are removed. Global settings, reference data and media are retained. Tracker creates a database backup before every reset.", "El restablecimiento conserva los snapshots completos hasta el destino seleccionado, inclusive. Se eliminan los snapshots posteriores, pulsos, MatchStats y datos de Atlas específicos de la carrera. Se conservan los ajustes globales, las referencias y los archivos multimedia. Atlas crea una copia de seguridad del banco antes de cada restablecimiento."],
    target: ["Manter estado de destino", "Keep target state", "Conservar estado de destino"],
    first: ["primeiro snapshot", "first snapshot", "primer snapshot"],
    deleteFiles: ["Excluir arquivos brutos permanentemente", "Permanently delete raw files", "Eliminar archivos originales permanentemente"],
    archive: ["Por padrão, o Atlas move os exports removidos para um arquivo de redefinição e os retira apenas da carreira ativa.", "By default, Tracker moves removed export folders into a reset archive and only removes them from the active career.", "Por defecto, Atlas mueve los exports eliminados a un archivo de restablecimiento y los retira solo de la carrera activa."],
    resetWarning: ["Redefinição definitiva", "Hard reset", "Restablecimiento definitivo"],
    recovery: ["Os dados do Atlas específicos da carreira criados após a importação selecionada também são redefinidos. A recuperação depende do backup automático do banco ou do arquivo de redefinição.", "Career-specific Tracker data created after the selected import is also reset. Recovery is possible only from the automatic database backup or the reset archive.", "También se restablecen los datos de Atlas específicos de la carrera creados después de la importación seleccionada. La recuperación depende de la copia de seguridad automática del banco o del archivo de restablecimiento."],
    resetButton: ["Redefinir até o snapshot selecionado", "Reset to selected snapshot", "Restablecer hasta el snapshot seleccionado"],
} as const;
function importViewText(key: keyof typeof importViewLabels): string {
    return importViewLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
async function renderImports(isCurrent: () => boolean) {
    const [rows, clock] = await Promise.all([
        api<JsonRecord[]>("/api/imports"),
        state.careerId ? api<CareerClock>(`/api/careers/${state.careerId}/clock`) : Promise.resolve(null),
    ]), ms = state.status?.matchStats || {};
    if (!isCurrent()) return;
    if (clock) state.careerClock = clock;
    const t = importViewText;
    const count = (value: any): number | null => typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
    const linked = count(ms.linked), pending = count(ms.pending), pulseCount = count(clock?.pulseCount);
    const clockNote = clock?.source === "transfer_pulse" ? `${t("pulse")} · ${t("snapshotFrom")} ${dateText(clock.snapshotDate)}`
        : clock?.source === "snapshot" ? t("full") : t("unknown");
    const roots = (ms.roots || []).map((root: string) => `<code>${esc(root)}</code>`).join("<br>") || "–";
    const pulses = clock?.recentPulses || [];
    const resetSnapshots = state.snapshots.slice().sort((a: any, b: any) => a.import_sequence - b.import_sequence);
    const resetOptions = resetSnapshots.map((s: any) => `<option value="${s.id}">${dateText(s.career_date)} · Snapshot #${num(s.import_sequence)}${s.import_sequence === 1 ? ` · ${t("first")}` : ""}</option>`).join("");
    content.innerHTML = `<div class="content-inner">${pageHead(t("title"), t("subtitle"), `<button class="button primary" data-action="scan">${t("scan")}</button>`)}
      <p class="data-note">${t("scope")}</p>
      <div class="grid metrics">${metric(t("careerDate"), clock?.careerDate ? dateText(clock.careerDate) : "–", clockNote, "green")}
        ${metric(t("pulses"), num(pulseCount), pulses.length ? `${t("latest")} ${dateText(pulses[0]?.career_date)}` : pulseCount === 0 ? t("none") : t("unknown"), "blue")}
        ${metric(t("exports"), num(count(ms.exports)), linked == null ? t("unknown") : `${num(linked)} ${t("linked")}`, "green")}
        ${metric(t("pending"), num(pending), pending == null ? t("unknown") : pending ? t("review") : t("noPending"), pending ? "amber" : "blue")}</div>
      <section class="card pad"><div class="card-title-row"><div><h3 class="card-title">${t("detection")}</h3><span>${t("detectionHelp")}</span></div>${statusBadge("AutoCapture", "good")}</div>
        <p class="chart-note">${t("pulseHelp")} <code>match_stats\\ready</code>.</p><div class="data-note">${t("roots")}:<br>${roots}</div></section>
      <section class="card"><header class="card-header"><h2>${t("recent")}</h2><span>${num(pulses.length)} ${t("shown")}</span></header>${pulses.length ? table([
        {label: t("careerDate")}, {label: t("players"), cls: "num"}, {label: t("loans"), cls: "num"}, {label: t("imported")}, {label: t("pulseId")},
      ], pulses.map((p: any) => `<tr><td>${dateText(p.career_date)}</td><td class="num">${num(p.player_count)}</td><td class="num">${num(p.loan_count)}</td>${dateTimeCell(p.imported_at)}<td class="mono">${esc(p.public_id || "–")}</td></tr>`))
        : `<div class="card-body muted">${pulseCount === 0 ? t("empty") : t("unknown")}</div>`}</section>
      <section class="card"><header class="card-header"><h2>${t("events")}</h2></header><p class="chart-note" style="padding:0 18px">${t("timeNote")}</p>${table([
        {label: t("time")}, {label: t("level")}, {label: t("code")}, {label: t("message")}, {label: "Snapshot"},
      ], rows.map((e: any) => `<tr>${dateTimeCell(e.occurred_at)}<td>${statusBadge(e.level, e.level === "error" ? "bad" : e.level === "info" ? "good" : "")}</td><td class="mono">${esc(e.code)}</td><td>${esc(e.message)}</td><td class="mono">${esc(e.snapshot_external_id || "–")}</td></tr>`))}</section>
      <section class="card pad" style="margin-top:14px"><div class="card-title-row"><div><h3 class="card-title">${t("reset")}</h3><span>${t("resetHelp")}</span></div>${statusBadge(t("destructive"), "warn")}</div>
        <p class="chart-note">${t("resetScope")}</p><div class="grid two-col" style="margin-top:12px"><label><span class="card-title">${t("target")}</span><select class="filter-select" style="width:100%;margin-top:6px" data-reset-target>${resetOptions}</select></label>
        <label class="setting-toggle" style="margin-top:18px"><input type="checkbox" data-reset-delete-files><span><strong>${t("deleteFiles")}</strong><small>${t("archive")}</small></span></label></div>
        <div class="workspace-warning" style="margin-top:12px"><strong>${t("resetWarning")}:</strong> ${t("recovery")}</div><div class="page-actions" style="margin-top:12px"><button class="button danger" data-reset-career>${t("resetButton")}</button></div></section></div>`;
    const metrics = content.querySelector<HTMLElement>(".grid.metrics");
    if (metrics && state.careerId && state.snapshotId) {
        metrics.insertAdjacentHTML("afterend", '<section class="card pad" data-capture-diagnostics-panel></section>');
        const panel = content.querySelector<HTMLElement>("[data-capture-diagnostics-panel]");
        if (panel) bindCaptureDiagnostics(panel, isCurrent, Number(state.careerId), Number(state.snapshotId));
    }
}
function snapshotMatchEvidenceMarkup(rows: any[]) {
    const counts = { complete: 0, partial: 0, unlinked: 0, absent: 0 };
    rows.forEach((row: any) => { if (row.evidence.state in counts) counts[row.evidence.state as keyof typeof counts]++; });
    const items = rows.map((row: any) => `<details class="data-note"><summary>${dateText(row.date)} · ${matchLink(row.fixtureId, `${esc(row.homeTeamName)} × ${esc(row.awayTeamName)}`)} · ${statusBadge(row.evidence.state, row.evidence.state === "complete" ? "good" : "warn")}</summary>${matchEvidenceMarkup(row.evidence)}</details>`).join("");
    return `<div class="data-note"><h4>MatchStats by fixture and indicator</h4><p>${num(counts.complete)} complete · ${num(counts.partial)} partial · ${num(counts.unlinked)} unlinked · ${num(counts.absent)} absent. Coverage is limited to the selected snapshot and its eligible imports.</p>${items || "No completed managed fixtures in this snapshot."}</div>`;
}

const snapshotAuditLabels = {
    run: ["Conferir cobertura entre telas", "Check coverage across views", "Comprobar cobertura entre vistas"],
    loading: ["Conferindo Partida, Comissão, Rotação e Relatórios…", "Checking Match, Commission, Rotation and Reports…", "Comprobando Partido, Comisión, Rotación e Informes…"],
    aligned: ["Amostras comparáveis coincidem", "Comparable samples agree", "Las muestras comparables coinciden"],
    empty: ["Nenhuma partida concluída no recorte", "No completed fixtures at this cutoff", "No hay partidos completados en este corte"],
    differences: ["Diferenças de amostra ou valor", "Sample or value differences", "Diferencias de muestra o valor"],
    scope: ["Export completo não garante todos os campos. Zero registrado e ausência são distintos; cada indicador mantém seu denominador. O JSON inclui fontes, fixtures e denominadores mensais.", "A complete export does not guarantee every field. Recorded zero and missing data differ; each indicator keeps its denominator. JSON includes sources, fixtures and monthly denominators.", "Una exportación completa no garantiza todos los campos. Cero registrado y ausencia son distintos; cada indicador conserva su denominador. El JSON incluye fuentes, partidos y denominadores mensuales."],
    metric: ["Indicador", "Indicator", "Indicador"],
    coverage: ["Cobertura", "Coverage", "Cobertura"],
    zeros: ["Zeros registrados", "Recorded zeros", "Ceros registrados"],
    denominator: ["Denominador", "Denominator", "Denominador"],
    download: ["Baixar conferência JSON", "Download coverage JSON", "Descargar cobertura JSON"],
    error: ["Não foi possível conferir a cobertura", "Coverage check failed", "No se pudo comprobar la cobertura"],
    cutoff: ["Resposta de outro corte descartada", "Response from another cutoff discarded", "Respuesta de otro corte descartada"],
    disabled: ["Fonte opcional desligada", "Optional source disabled", "Fuente opcional desactivada"],
    results: ["Resultados", "Results", "Resultados"],
    unassigned: ["Exportações sem fixture identificada", "Exports without an identified fixture", "Exportaciones sin partido identificado"],
    match: ["Partida", "Match", "Partido"], commission: ["Comissão", "Commission", "Comisión"],
    rotation: ["Rotação", "Rotation", "Rotación"], temporal: ["Relatórios", "Reports", "Informes"],
    complete: ["completos", "complete", "completos"], partial: ["parciais", "partial", "parciales"],
    unlinked: ["sem vínculo", "unlinked", "sin vínculo"], absent: ["ausentes", "absent", "ausentes"],
} as const;
function snapshotAuditText(key: keyof typeof snapshotAuditLabels): string {
    return snapshotAuditLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function snapshotCoverageAuditMarkup(audit: any): string {
    const states = Object.entries(audit.evidenceStates).map(([key, value]) =>
        `${num(value)} ${snapshotAuditText(key as keyof typeof snapshotAuditLabels)}`).join(" · ");
    const consumers = Object.entries(audit.consumers).map(([name, consumer]: [string, any]) =>
        `<details class="data-note"><summary>${snapshotAuditText(name as keyof typeof snapshotAuditLabels)} · ${num(consumer.fixtureIds.length)} fixtures</summary>` +
        table([{label: snapshotAuditText("metric")}, {label: snapshotAuditText("coverage")},
            {label: snapshotAuditText("zeros")}, {label: snapshotAuditText("denominator")}],
            consumer.metrics.map((metric: any) => {
                const field = metric.indicatorId.split(".").slice(1).join(".");
                const label = detailedStatLabels[field] || field;
                const source = metric.source === "save" ? "Save" : metric.source === "matchstats" ? "MatchStats" : metric.source === "appearances" ? snapshotAuditText("results") : metric.source;
                return `<tr><td title="${esc(metric.indicatorId)}">${esc(label)} <small>${esc(source)}</small></td>` +
                    `<td>${metric.eligibility === "disabled_by_flag" ? snapshotAuditText("disabled") : `${num(metric.coveredMatches)}/${num(metric.totalMatches)}`}</td><td>${num(metric.zeroMatches ?? metric.zeroFixtureIds?.length ?? 0)}</td>` +
                    `<td>${num(metric.denominator.value)}${metric.denominator.kind === "passes" ? " passes" : " fixtures"}</td></tr>`;
            })) + `</details>`).join("");
    return `<p><strong>${snapshotAuditText(audit.status === "empty" ? "empty" : audit.differences.length ? "differences" : "aligned")}</strong> · ${num(audit.differences.length)}</p>` +
        `<p>${dateText(audit.careerDate)} · Snapshot #${num(audit.snapshotId)} · ${num(audit.fixtureCount)} fixtures</p><p>${states}</p>` +
        `<p>${snapshotAuditText("unassigned")}: ${num(audit.unassignedExports?.length ?? 0)}</p>` +
        `<p class="chart-note">${snapshotAuditText("scope")}</p>${consumers}` +
        (audit.differences.length ? `<details class="data-note"><summary>${snapshotAuditText("differences")}</summary><pre>${esc(JSON.stringify(audit.differences, null, 2))}</pre></details>` : "") +
        `<button class="button" data-coverage-audit-download>${snapshotAuditText("download")}</button>`;
}
function bindSnapshotCoverageAudit(panel: Element, isCurrent: () => boolean, careerId: number, snapshotId: number) {
    panel.insertAdjacentHTML("beforeend", `<div class="data-note"><button class="button" data-coverage-audit>${snapshotAuditText("run")}</button><div data-coverage-audit-result role="status"></div></div>`);
    const button = panel.querySelector<HTMLButtonElement>("[data-coverage-audit]");
    const output = panel.querySelector<HTMLElement>("[data-coverage-audit-result]");
    if (!button || !output) return;
    button.onclick = async () => {
        const perfRun = beginPerformanceRun("coverage-audit");
        button.disabled = true;
        output.textContent = snapshotAuditText("loading");
        try {
            const audit = await api(`/api/careers/${careerId}/coverage-audit?snapshot_id=${snapshotId}`);
            if (!isCurrent() || !output.isConnected) return;
            if (Number(audit.careerId) !== careerId || Number(audit.snapshotId) !== snapshotId) throw new Error(snapshotAuditText("cutoff"));
            output.innerHTML = snapshotCoverageAuditMarkup(audit);
            const download = output.querySelector<HTMLButtonElement>("[data-coverage-audit-download]");
            if (download) download.onclick = () => {
                if (isCurrent() && output.isConnected) downloadText(`atlas-cobertura-${careerId}-snapshot-${snapshotId}.json`, JSON.stringify(audit, null, 2), "application/json;charset=utf-8");
            };
            firstPerformanceData(perfRun);
            finishPerformanceRun(perfRun);
        } catch (error) {
            if (isCurrent() && output.isConnected) output.innerHTML = `<p>${snapshotAuditText("error")}: ${esc(error.message)}</p>`;
            finishPerformanceRun(perfRun, "error", true);
        } finally { button.disabled = false; }
    };
}
