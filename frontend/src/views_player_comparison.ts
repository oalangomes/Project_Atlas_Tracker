function comparisonLabels() {
    const languages = {
        "pt-BR": {
            filter: "Posição cadastrada", all: "Todas", first: "Jogador 1", second: "Jogador 2", choose: "Selecione",
            action: "Comparar", prompt: "Escolha dois jogadores do elenco para comparar o mesmo período.",
            duplicate: "Selecione dois jogadores diferentes.", empty: "Sem atuações registradas neste período.",
            ratedGames: "Jogos com nota", rating: "Nota média", games: "jogos", minutes: "min",
            production: "Produção por 90 minutos", noCommon: "Sem posição observada em comum neste período.",
            coverage: "Cada métrica exige pelo menos 5 jogos e 450 minutos com MatchStats na mesma posição para os dois atletas.",
            metric: "Métrica", appearances: "Atuações registradas", match: "Partida", date: "Data",
            goals_derived: "Gols", assists: "Assistências", npk_expected_goals: "NPK-xG", expected_assists: "xA",
            tackles: "Desarmes", interceptions: "Interceptações", saves: "Defesas", goals_conceded: "Gols sofridos",
        },
        "en-GB": {
            filter: "Registered position", all: "All", first: "Player 1", second: "Player 2", choose: "Select",
            action: "Compare", prompt: "Choose two squad players to compare over the same period.",
            duplicate: "Select two different players.", empty: "No recorded appearances in this period.",
            ratedGames: "Rated matches", rating: "Average rating", games: "games", minutes: "min",
            production: "Output per 90 minutes", noCommon: "No shared observed position in this period.",
            coverage: "Each metric requires at least 5 games and 450 MatchStats minutes in the same position for both players.",
            metric: "Metric", appearances: "Recorded appearances", match: "Match", date: "Date",
            goals_derived: "Goals", assists: "Assists", npk_expected_goals: "NPK-xG", expected_assists: "xA",
            tackles: "Tackles", interceptions: "Interceptions", saves: "Saves", goals_conceded: "Goals conceded",
        },
        "es-ES": {
            filter: "Posición registrada", all: "Todas", first: "Jugador 1", second: "Jugador 2", choose: "Selecciona",
            action: "Comparar", prompt: "Elige dos jugadores de la plantilla para comparar el mismo periodo.",
            duplicate: "Selecciona dos jugadores distintos.", empty: "Sin actuaciones registradas en este periodo.",
            ratedGames: "Partidos con nota", rating: "Nota media", games: "partidos", minutes: "min",
            production: "Producción por 90 minutos", noCommon: "Sin posición observada en común en este periodo.",
            coverage: "Cada métrica requiere al menos 5 partidos y 450 minutos de MatchStats en la misma posición para ambos jugadores.",
            metric: "Métrica", appearances: "Actuaciones registradas", match: "Partido", date: "Fecha",
            goals_derived: "Goles", assists: "Asistencias", npk_expected_goals: "NPK-xG", expected_assists: "xA",
            tackles: "Entradas", interceptions: "Intercepciones", saves: "Paradas", goals_conceded: "Goles encajados",
        },
    };
    return languages[atlasLanguage() as keyof typeof languages] || languages["pt-BR"];
}

interface CompareRosterPlayer {
    player_ea_id: number;
    display_name: string;
    registered_position: string | null;
    overall: number | null;
    potential: number | null;
}

interface ComparisonDraft {
    first: number;
    second: number;
    month: string;
    competition: string;
}

function comparisonCopy() {
    const copy = {
        "pt-BR": {
            gamesTogether: "Jogos com atuação dos dois", fixtures: "Partidas no recorte", played: "Atuações",
            detail: "Jogos com MatchStats", output: "Produção registrada no período", delta: "Jogador 1 − Jogador 2",
            unsampled: "Amostra insuficiente", pending: "Comparando jogadores…", retry: "Tentar novamente",
            draft: "Seleção alterada. Use Comparar para aplicar ao resultado.", swap: "Inverter jogadores",
            error: "A comparação não carregou. A seleção está disponível para nova tentativa.",
            noRoster: "Este corte precisa de pelo menos dois jogadores do elenco profissional.",
            unavailableSelection: "Parte da seleção anterior não está disponível neste corte. Confira os jogadores e o período antes de comparar.",
            noSample: "Confira abaixo os jogos e minutos que cada métrica conseguiu usar.",
            recent: "Posição cadastrada no corte", sources: "Minutos e notas vêm do histórico da carreira, com MatchStats vinculado quando o histórico está ausente.",
            shots: "Finalizações", shots_on_target: "Finalizações no alvo", key_passes: "Passes decisivos", possession_won: "Posse recuperada",
        },
        "en-GB": {
            gamesTogether: "Matches both played in", fixtures: "Matches in scope", played: "Appearances",
            detail: "Matches with MatchStats", output: "Recorded output in the period", delta: "Player 1 − Player 2",
            unsampled: "Insufficient sample", pending: "Comparing players…", retry: "Try again",
            draft: "Selection changed. Use Compare to apply it.", swap: "Swap players",
            error: "The comparison could not load. Your selection is ready to retry.",
            noRoster: "This cutoff needs at least two first-team players.",
            unavailableSelection: "Part of the previous selection is unavailable at this cutoff. Check the players and period before comparing.",
            noSample: "See the matches and minutes available for each metric below.",
            recent: "Registered position at cutoff", sources: "Minutes and ratings use the career record, with linked MatchStats where the career record is missing.",
            shots: "Shots", shots_on_target: "Shots on target", key_passes: "Key passes", possession_won: "Possession won",
        },
        "es-ES": {
            gamesTogether: "Partidos con ambos jugadores", fixtures: "Partidos del periodo", played: "Actuaciones",
            detail: "Partidos con MatchStats", output: "Producción registrada en el periodo", delta: "Jugador 1 − Jugador 2",
            unsampled: "Muestra insuficiente", pending: "Comparando jugadores…", retry: "Reintentar",
            draft: "Selección modificada. Usa Comparar para aplicarla.", swap: "Invertir jugadores",
            error: "No se pudo cargar la comparación. La selección se mantiene para reintentar.",
            noRoster: "Este corte requiere dos jugadores del primer equipo.",
            unavailableSelection: "Parte de la selección anterior no está disponible en este corte. Revisa los jugadores y el periodo antes de comparar.",
            noSample: "Consulta los partidos y minutos disponibles para cada métrica.",
            recent: "Posición registrada en el corte", sources: "Minutos y notas usan el historial de carrera o MatchStats vinculado cuando falta el historial.",
            shots: "Remates", shots_on_target: "Remates a puerta", key_passes: "Pases clave", possession_won: "Posesión recuperada",
        },
    };
    return copy[atlasLanguage() as keyof typeof copy] || copy["pt-BR"];
}

function comparisonMonth(month: string): string {
    return month ? new Intl.DateTimeFormat(atlasLanguage(), {month:"long", year:"numeric", timeZone:"UTC"})
        .format(new Date(`${month}-01T00:00:00Z`)) : tr("fullSeason");
}

function comparisonResults(result: JsonRecord, competitionName: string): string {
    const labels = comparisonLabels(), copy = comparisonCopy();
    const players = result.players as JsonRecord[];
    const metricLabels: Record<string, string> = {...labels, ...copy};
    const observed = (p: JsonRecord) => p.observed.map((item: JsonRecord) =>
        `${pos(item.position)} · ${num(item.games)} ${labels.games} · ${num(item.minutes)} min`).join(" / ") || "–";
    const rows = [
        [copy.played, ...players.map(p => num(p.appearances.length))],
        [tr("minutesPlayed"), ...players.map(p => num(p.minutes))],
        [labels.ratedGames, ...players.map(p => num(p.ratedGames))],
        [labels.rating, ...players.map(p => num(p.meanRating, 2))],
        [tr("observedPosition"), ...players.map(p => observed(p))],
        [copy.detail, ...players.map(p => num(p.detailGames))],
    ];
    const summary = `<section class="card comparison-summary"><header class="card-header"><div><h2>${esc(comparisonMonth(result.month))}</h2>
        <p>${esc(competitionName)} · ${dateText(result.careerDate)}</p></div></header>
        <div class="comparison-facts"><span>${copy.fixtures} <b>${num(result.fixtureCount)}</b></span>
        <span>${copy.gamesTogether} <b>${num(result.sharedFixtures.length)}</b></span></div>
        <div class="table-wrap"><table class="data-table comparison-table"><thead><tr><th scope="col">${labels.metric}</th>
        ${players.map(p => `<th scope="col">${playerLink(p.player_ea_id, p.display_name)}
            <small class="table-subline" title="${copy.recent}">${esc(pos(p.registered_position))}${p.overall != null ? ` · ${num(p.overall)} ${atlasLanguage() === "pt-BR" ? "GER" : "OVR"}` : ""}</small></th>`).join("")}</tr></thead>
        <tbody>${rows.map(([heading, ...values]) => `<tr><th scope="row">${esc(heading)}</th>${values.map(value => `<td>${esc(value)}</td>`).join("")}</tr>`).join("")}</tbody>
        </table></div><p class="data-note">${copy.sources}</p></section>`;
    const production = players.some(p => Object.keys(p.production || {}).length)
        ? `<section class="card pad comparison-production"><h2>${copy.output} · MatchStats</h2>
          <div class="grid two-col">${players.map(p => `<div><h3>${esc(p.display_name)}</h3>
            ${Object.entries(p.production || {}).map(([key, data]) => {
                const item = data as {total: number; games: number};
                return `<span class="chip">${esc(metricLabels[key])} ${num(item.total)} · ${num(item.games)} ${labels.games}</span>`;
            }).join(" ") || "–"}</div>`).join("")}</div></section>` : "";
    const roles = result.positions as string[];
    const comparable = (result.metrics as JsonRecord[]).filter(row => row.values.every((value: JsonRecord) => value.value != null));
    const unavailable = (result.metrics as JsonRecord[]).filter(row => row.values.some((value: JsonRecord) => value.value == null));
    const performanceTable = (metrics: JsonRecord[], includeDelta: boolean) => table([
        {label: labels.metric, sortable:false}, ...players.map(p => ({label: p.display_name || String(p.player_ea_id), sortable:false})),
        ...(includeDelta ? [{label: copy.delta, sortable:false}] : []),
    ], metrics.map(row => {
        const difference = includeDelta ? Math.round((row.values[0].value - row.values[1].value) * 100) / 100 : 0;
        return `<tr><th scope="row">${esc(metricLabels[row.metric] || row.metric)}</th>
        ${row.values.map((item: JsonRecord) => `<td>${item.value == null ? "–" : num(item.value, 2)}
            <small class="table-subline">${num(item.games)} ${labels.games} · ${num(item.minutes)} min</small></td>`).join("")}
        ${includeDelta ? `<td>${difference > 0 ? "+" : ""}${num(difference, 2)}</td>` : ""}</tr>`;
    }));
    const performance = roles.length ? `
        <label class="page-filter"><span>${tr("observedPosition")}</span><select name="position" data-comparison-position>
            ${roles.map(role => temporalOption(role, pos(role), result.position)).join("")}
        </select></label>
        ${comparable.length ? performanceTable(comparable, true) : `<p>${copy.unsampled}. ${copy.noSample}</p>`}
        ${unavailable.length ? `<details data-history-detail="comparison-coverage"${comparable.length ? "" : " open"}>
            <summary>${copy.unsampled} · ${num(unavailable.length)}</summary>${performanceTable(unavailable, false)}</details>` : ""}
        <p class="data-note">${labels.coverage}</p>` : `<p>${labels.noCommon}</p>`;
    const appearances = players.map(p => `<details class="card pad" data-history-detail="comparison-${p.player_ea_id}">
        <summary>${esc(p.display_name || String(p.player_ea_id))} · ${labels.appearances}</summary>
        ${p.appearances.length ? table([{label:labels.date}, {label:labels.match}, {label:tr("observedPosition")}, {label:tr("minutesPlayed")}, {label:labels.rating}],
            p.appearances.map((row: JsonRecord) => `<tr><td>${dateText(row.date)}</td><td>${matchLink(row.fixture_id,`${row.home_team_name} × ${row.away_team_name}`)}
                <small class="table-subline">${esc(row.competition_name || "")}</small></td>
                <td>${row.position ? esc(pos(row.position)) : "–"}</td><td>${num(row.minutes)}</td><td>${num(row.rating, 1)}</td></tr>`)) : `<p>${labels.empty}</p>`}
      </details>`).join("");
    return `${summary}${production}<section class="card pad comparison-rates"><h2>${labels.production}</h2>${performance}</section>
        <div class="grid two-col comparison-appearances">${appearances}</div>`;
}

async function renderPlayerComparison(isCurrent: () => boolean) {
    const labels = comparisonLabels(), copy = comparisonCopy();
    const snapshot = currentSnapshot();
    if (!snapshot) return;
    const routeData = state.routeData;
    const base = `/api/snapshots/${snapshot.id}/player-comparison`;
    const source = await api<JsonRecord>(base);
    if (!isCurrent()) return;
    const roster = source.players as CompareRosterPlayer[];
    const months = source.months as string[];
    const competitions = source.competitions as {id:number;name:string}[];
    const competitionLabel = (id: string) => competitions.find(item => String(item.id) === id)?.name || tr("everyCompetition");
    const registered = (player: CompareRosterPlayer) => canonicalPosition(player.registered_position);
    const positions = [...new Set(roster.map(registered).filter(Boolean))].sort((a, b) => positionOrder(a) - positionOrder(b));
    const knownPlayer = (id: any) => roster.some(player => player.player_ea_id === Number(id)) ? Number(id) : 0;
    const normalize = (input: JsonRecord): ComparisonDraft => {
        const first = knownPlayer(input.first);
        const second = knownPlayer(input.second);
        return {first, second: first === second ? 0 : second, month: months.includes(input.month) ? input.month : "",
            competition: competitions.some(item => String(item.id) === String(input.competition)) ? String(input.competition) : ""};
    };
    const initial = normalize(routeData.draft || routeData);
    const previous = routeData.applied;
    const remembered = normalize(previous || {});
    const canRestore = previous && remembered.first && remembered.second
        && remembered.month === previous.month && remembered.competition === previous.competition;
    let applied = canRestore ? {...remembered, position: String(previous.position || "")} : null;
    const filter = canonicalPosition(routeData.filter);
    content.innerHTML = `<div class="content-inner player-comparison">
        ${pageHead(tr("menuComparePlayers"), dateText(snapshot.career_date))}
        ${roster.length < 2 ? `<p class="data-note">${copy.noRoster}</p>` : `
        <form id="playerCompareForm" class="card pad comparison-filters">
            <label class="page-filter"><span>${labels.filter}</span><select name="filter">${temporalOption("", labels.all, filter)}
                ${positions.map(p => temporalOption(p, pos(p), filter)).join("")}</select></label>
            <label class="page-filter"><span>${labels.first}</span><select name="first" required></select></label>
            <label class="page-filter"><span>${labels.second}</span><select name="second" required></select></label>
            <label class="page-filter"><span>${tr("period")}</span><select name="month">
                ${temporalOption("", tr("fullSeason"), initial.month)}${months.map(m => temporalOption(m, comparisonMonth(m), initial.month)).join("")}
            </select></label>
            <label class="page-filter"><span>${lineupLabels().competition}</span><select name="competition">
                ${temporalOption("", tr("everyCompetition"), initial.competition)}
                ${competitions.map(c => temporalOption(String(c.id), c.name, initial.competition)).join("")}
            </select></label>
            <button type="submit" class="button primary">${labels.action}</button>
            <button type="button" class="button" data-comparison-swap>${copy.swap}</button>
            <p role="status" class="comparison-message" hidden></p>
        </form>
        <div id="playerComparisonResults" tabindex="-1" aria-busy="false"></div>`}
    </div>`;
    if (roster.length < 2) return;
    const form = $<HTMLFormElement>("#playerCompareForm", content);
    const output = $<HTMLElement>("#playerComparisonResults", content);
    const field = (name: string) => form.elements.namedItem(name) as HTMLSelectElement;
    const message = $<HTMLElement>(".comparison-message", form);
    const swap = $<HTMLButtonElement>("[data-comparison-swap]", form);
    const read = () => ({
        first: Number(field("first").value), second: Number(field("second").value),
        month: field("month").value, competition: field("competition").value,
    });
    const fill = (first: number, second: number) => {
        const selected = field("filter").value;
        const options = (id: number, other: number) => temporalOption("", labels.choose, id || "") + roster
            .filter(p => p.player_ea_id === id || !selected || registered(p) === selected)
            .map(p => `<option value="${p.player_ea_id}"${p.player_ea_id === id ? " selected" : ""}
                ${p.player_ea_id === other ? " disabled" : ""}>${esc(p.display_name || p.player_ea_id)} · ${esc(pos(p.registered_position))}</option>`).join("");
        field("first").innerHTML = options(first, second);
        field("second").innerHTML = options(second, first);
        swap.disabled = !first || !second;
    };
    const save = () => {
        routeData.draft = read();
        routeData.filter = field("filter").value;
        routeData.applied = applied;
        const entry = state.history[state.historyIndex];
        if (entry?.route === "player-comparison") entry.data = {...routeData};
    };
    const noteDraft = () => {
        const draft = read();
        const changed = applied && (Object.keys(draft) as (keyof ComparisonDraft)[]).some(key => draft[key] !== applied?.[key]);
        message.textContent = changed ? copy.draft : "";
        message.hidden = !changed;
    };
    let request = 0;
    const load = async (selection: ComparisonDraft & {position: string}, focus: "results" | "position" | "" = "") => {
        const version = ++request;
        const stillHere = () => version === request && isCurrent() && output.isConnected;
        output.setAttribute("aria-busy", "true");
        output.innerHTML = `<p role="status" class="muted">${copy.pending}</p>`;
        try {
            const params = new URLSearchParams({...selection, first: String(selection.first), second: String(selection.second)});
            const data = await api<JsonRecord>(`${base}?${params}`);
            if (!stillHere()) return;
            output.innerHTML = comparisonResults(data, competitionLabel(selection.competition));
            bindPlayerAndMatchLinks(output);
            bindSortableTables(output);
            const position = output.querySelector<HTMLSelectElement>("[data-comparison-position]");
            if (position) position.onchange = () => {
                applied = {...selection, position: position.value};
                save();
                void load(applied, "position");
            };
            if (focus === "results") output.focus();
            if (focus === "position") position?.focus();
        } catch {
            if (!stillHere()) return;
            output.innerHTML = `<div class="card pad"><p role="alert">${copy.error}</p>
                <button type="button" class="button" data-comparison-retry>${copy.retry}</button></div>`;
            const retry = $<HTMLButtonElement>("[data-comparison-retry]", output);
            retry.onclick = () => { void load(selection, "results"); };
            if (focus) retry.focus();
        } finally {
            if (stillHere()) output.setAttribute("aria-busy", "false");
        }
    };
    const editPair = (first: number, second: number) => {
        fill(first, second);
        save();
        noteDraft();
    };
    fill(initial.first, initial.second);
    form.onchange = () => {
        const draft = read();
        editPair(draft.first, draft.second);
    };
    swap.onclick = () => {
        const draft = read();
        editPair(draft.second, draft.first);
    };
    form.onsubmit = event => {
        event.preventDefault();
        const draft = read();
        if (!draft.first || !draft.second || draft.first === draft.second) {
            message.textContent = labels.duplicate;
            message.hidden = false;
            return;
        }
        applied = {...draft, position: ""};
        save();
        noteDraft();
        void load(applied, "results");
    };
    if (applied) {
        noteDraft();
        await load(applied);
    } else output.innerHTML = `<p class="muted">${previous ? copy.unavailableSelection : labels.prompt}</p>`;
}
