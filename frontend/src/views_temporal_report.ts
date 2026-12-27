interface TemporalPlayer {
    playerEaId: number;
    name: string;
    category: string;
    position: string | null;
    positionFamily?: string;
    overall: number | null;
    potential: number | null;
    minutes: number | null;
    matchesWithMinutes: number;
    averageRating: number | null;
    matchesWithRating: number;
    detailedMatches: number;
    detailedStats: Record<string, number | null>;
    detailedCoverage: Record<string, number>;
    statistics?: ReportPlayerStatistics;
}

interface ReportRate {
    foundation?: string;
    total?: number;
    perMinute: number;
    per90: number;
    minutes: number;
    games: number;
    perGame?: number;
    coveragePct?: number;
}

interface ReportStatSource {
    rates?: Record<string, ReportRate>;
    matches: number;
    values: Record<string, number | null>;
    coverage: Record<string, number>;
}

interface ReportGoalkeeping {
    rates?: Record<string, ReportRate>;
    sample: Record<string, number>;
    saveRatePct: number | null;
    savesPer90: number | null;
    goalsConcededPer90: number | null;
    goalsPrevented: number | null;
    goalsPreventedPer90: number | null;
}

interface ReportStrength {
    own: number | null;
    opponent: number | null;
    gap: number | null;
    games: number;
    eligible: number;
    partial: number;
}

interface FixtureStrength {
    own: {average: number | null; known: number; played: number};
    opponent: {average: number | null; known: number; played: number};
}

interface ReportPlayerStatistics {
    strength?: ReportStrength;
    regularity?: {
        medianRating: number | null;
        ratingAtLeast7: number | null;
        ratingAtLeast8: number | null;
        ratingAtLeast9: number | null;
        counts: Record<string, number>;
    };
    appearances: number;
    minutes: number | null;
    matchesWithMinutes: number;
    averageRating: number | null;
    matchesWithRating: number;
    positions: string[];
    matchStats: ReportStatSource;
    careerFile: ReportStatSource;
    officialDeltas?: ReportStatSource;
    goalkeeperContext?: ReportGoalkeeping | null;
    fixtures: {fixtureId: number; date: string; opponent: string | null; competition?: string | null; position?: string | null; minutes: number | null;
        rating: number | null; hasMatchStats: boolean; hasCareerFile: boolean; hasOfficialDelta?: boolean;
        observationSnapshotId?: number | null;
        historyMinutes?: number | null; historyRating?: number | null;
        detailedMinutes?: number | null; detailedRating?: number | null; strength?: FixtureStrength | null}[];
}

interface TemporalMatch {
    strength?: FixtureStrength | null;
    fixtureId: number;
    possessionPct: number | null;
    date: string;
    opponent: string | null;
    competition: string | null;
    venue: string;
    result: "V" | "E" | "D" | "n/d";
    goalsFor: number | null;
    goalsAgainst: number | null;
    teamStats: Record<string, number | null>;
    opponentStats: Record<string, number | null>;
    exportId: number | null;
}

interface TemporalMonth {
    month: string;
    possessionShare: PossessionShare;
    partial: boolean;
    matches: TemporalMatch[];
    players: TemporalPlayer[];
    pointsPct: number | null;
    pointsLeague: number | null;
    goalsFor: number | null;
    goalsAgainst: number | null;
    resultCoverage: number;
    exports: number;
    metricCoverage: Record<string, number>;
}

interface TemporalReport {
    strength?: ReportStrength;
    teamName: string;
    possessionShare: PossessionShare;
    snapshotId: number;
    snapshotCareerDate: string;
    months: TemporalMonth[];
    playerStatistics?: Record<string, ReportPlayerStatistics>;
    availableMonths?: string[];
    period?: { startMonth: string; endMonth: string; partial: boolean };
}

type TemporalSelection =
    | { mode: "season" }
    | { mode: "month"; month: string }
    | { mode: "semester"; startMonth: string; endMonth: string }
    | { mode: "range"; startMonth: string; endMonth: string };

const temporalLabels = {
    title: ["Relatórios", "Reports", "Informes"],
    tab: ["Evolução temporal", "Timeline", "Evolución temporal"],
    overview: ["Visão da temporada", "Season overview", "Resumen de temporada"],
    competitions: ["Competições", "Competitions", "Competiciones"],
    squadTab: ["Elenco da temporada", "Season squad", "Plantilla de temporada"],
    transfers: ["Transferências", "Transfers", "Traspasos"],
    awards: ["Prêmios", "Awards", "Premios"],
    quality: ["Qualidade dos dados", "Data quality", "Calidad de datos"],
    scope: ["Time e elenco", "Team and squad", "Equipo y plantilla"],
    season: ["Temporada", "Season", "Temporada"],
    observation: ["Snapshot da partida", "Match source snapshot", "Snapshot del partido"],
    snapshot: ["Snapshot de corte", "Snapshot cut-off", "Snapshot de corte"],
    period: ["Recorte", "Period", "Período"],
    semester: ["Semestre", "Semester", "Semestre"],
    month: ["Mês", "Month", "Mes"],
    range: ["Período personalizado", "Custom period", "Período personalizado"],
    full: ["Toda a temporada", "Full season", "Toda la temporada"],
    start: ["De (mês inicial)", "From (first month)", "Desde (mes inicial)"],
    end: ["Até (mês final)", "To (last month)", "Hasta (mes final)"],
    apply: ["Aplicar", "Apply", "Aplicar"],
    invalid: ["O mês inicial deve ser anterior ou igual ao final.", "The first month must be on or before the last month.", "El mes inicial debe ser anterior o igual al final."],
    download: ["Baixar Markdown", "Download Markdown", "Descargar Markdown"],
    downloadError: ["Falha ao baixar Markdown", "Markdown download failed", "Error al descargar Markdown"],
    loading: ["Carregando relatório…", "Loading report…", "Cargando informe…"],
    error: ["Não foi possível carregar o relatório", "The report could not be loaded", "No se pudo cargar el informe"],
    retry: ["Tentar novamente", "Try again", "Reintentar"],
    empty: ["Nenhuma partida concluída neste recorte", "No completed matches in this period", "Sin partidos finalizados en este período"],
    emptyHelp: ["Escolha outro recorte ou snapshot de corte.", "Choose another period or snapshot.", "Elige otro período o snapshot."],
    partial: ["Período parcial até o snapshot", "Partial period as of the snapshot", "Período parcial hasta el snapshot"],
    monthPartial: ["Parcial", "Partial", "Parcial"],
    games: ["Partidas", "Matches", "Partidos"],
    results: ["Placares disponíveis", "Available results", "Marcadores disponibles"],
    record: ["V–E–D", "W–D–L", "V–E–D"],
    goals: ["Gols pró / contra", "Goals for / against", "Goles a favor / en contra"],
    league: ["Pontos na liga", "League points", "Puntos de liga"],
    rate: ["Aproveitamento", "Points won", "Aprovechamiento"],
    exports: ["Exports vinculados", "Linked exports", "Exports vinculados"],
    timeline: ["Trajetória do time", "Team timeline", "Trayectoria del equipo"],
    timelineNote: ["Meses com partidas concluídas", "Months with completed matches", "Meses con partidos finalizados"],
    coverage: ["Cobertura por partida", "Match coverage", "Cobertura por partido"],
    source: ["Fontes", "Sources", "Fuentes"],
    fixtures: ["Partidas do recorte", "Matches in this period", "Partidos del período"],
    date: ["Data", "Date", "Fecha"],
    opponent: ["Adversário", "Opponent", "Rival"],
    competition: ["Competição", "Competition", "Competición"],
    venue: ["Mando", "Venue", "Localía"],
    home: ["Casa", "Home", "Local"],
    away: ["Fora", "Away", "Visitante"],
    score: ["Placar", "Score", "Marcador"],
    shots: ["Finalizações", "Shots", "Remates"],
    passes: ["Passes", "Passes", "Pases"],
    possession: ["Posse do clube", "Club possession", "Posesión del club"],
    averagePossession: ["Posse média do clube", "Average club possession", "Posesión media del club"],
    savedMatches: ["partidas com posse no save", "matches with saved possession", "partidos con posesión guardada"],
    squad: ["Evolução do elenco", "Squad development", "Evolución de la plantilla"],
    search: ["Buscar atleta", "Find a player", "Buscar jugador"],
    noPlayers: ["Nenhum atleta encontrado.", "No players found.", "No se encontraron jugadores."],
    players: ["atletas", "players", "jugadores"],
    squadNote: ["Minutos e notas priorizam o MatchStats e usam o histórico da carreira quando falta o valor. GER e potencial vêm do último snapshot disponível de cada mês.", "Minutes and ratings prioritize MatchStats, using the career record when a value is missing. OVR and potential use the last available snapshot for each month.", "Los minutos y las notas priorizan MatchStats y usan el historial de carrera cuando falta el valor. GRL y potencial usan el último snapshot disponible de cada mes."],
    playerCoverage: ["Gols e assistências indicam jogos com a métrica disponível sobre exports vinculados.", "Goals and assists show matches with the metric available out of linked exports.", "Goles y asistencias muestran partidos con la métrica disponible sobre exports vinculados."],
    individualStats: ["Estatísticas individuais", "Individual statistics", "Estadísticas individuales"],
    metricPeriod: ["Recorte das estatísticas", "Statistics period", "Período de estadísticas"],
    currentPeriod: ["Recorte completo", "Entire selected period", "Período completo"],
    playerFixtures: ["Atuações registradas", "Recorded appearances", "Actuaciones registradas"],
    metricsHelp: ["A fração indica jogos com a métrica sobre as atuações registradas. Taxas são calculadas a partir dos totais do mesmo conjunto de jogos.", "Fractions show matches with the metric out of recorded appearances. Rates use totals from the same set of matches.", "La fracción indica partidos con la métrica sobre las actuaciones registradas. Las tasas se calculan con los totales del mismo conjunto de partidos."],
    missingIndividual: ["Nenhuma estatística individual detalhada registrada neste recorte.", "No detailed individual statistics recorded in this period.", "Sin estadísticas individuales detalladas registradas en este período."],
    saveFile: ["Arquivo da carreira", "Career file", "Archivo de carrera"],
    snapshotDelta: ["Diferença entre snapshots", "Snapshot difference", "Diferencia entre snapshots"],
    goalkeeperContext: ["Contexto do goleiro", "Goalkeeper context", "Contexto del portero"],
    goalkeeperHelp: ["Chutes do rival só entram nos jogos com atribuição verificada. O xG contra descreve as chances do adversário.", "Opponent shots only count in matches with verified attribution. Opponent xG describes the opposition's chances.", "Solo se cuentan los tiros del rival en partidos con atribución verificada. El xG rival describe sus ocasiones."],
    goalkeeperSample: ["Cobertura sobre {total} atuações no período; {context} têm registros para conferir o contexto de goleiro. Cada indicador usa sua própria amostra.", "Coverage out of {total} appearances in the period; {context} have records for checking goalkeeper context. Each indicator uses its own sample.", "Cobertura sobre {total} actuaciones del período; {context} tienen registros para comprobar el contexto del portero. Cada indicador usa su propia muestra."],
    minutes: ["Minutos (jogos)", "Minutes (matches)", "Minutos (partidos)"],
    rating: ["Nota média (jogos)", "Avg. rating (matches)", "Nota media (partidos)"],
    consistency: ["Constância das notas", "Rating consistency", "Regularidad de las notas"],
    fieldStrength: ["GER em campo · nosso / rival", "On-field OVR · us / opponent", "GRL en campo · propio / rival"],
    strengthGap: ["Rival − nosso time", "Opponent − us", "Rival − nuestro equipo"],
    partialStrength: ["com GER parcial", "with partial OVR", "con GRL parcial"],
    rateHelp: ["Média por jogo coberto · por minuto · por 90 min · minutos válidos · cobertura das atuações",
        "Per covered game · per minute · per 90 min · valid minutes · appearance coverage",
        "Por partido cubierto · por minuto · por 90 min · minutos válidos · cobertura de actuaciones"],
    medianRating: ["Mediana", "Median", "Mediana"],
    ratedGames: ["Atuações com nota", "Rated appearances", "Actuaciones con nota"],
    overall: ["GER", "OVR", "Media"],
    potential: ["Potencial", "Potential", "Potencial"],
    position: ["Posição natural", "Natural position", "Posición natural"],
    category: ["Vínculo", "Squad status", "Vínculo"],
    playerGoals: ["Gols s/ pênalti", "Non-penalty goals", "Goles sin penalti"],
    assists: ["Assistências", "Assists", "Asistencias"],
    available: ["Disponível", "Available", "Disponible"],
    noData: ["n/d", "n/a", "n/d"],
} as const;

function temporalText(key: keyof typeof temporalLabels): string {
    const language = atlasLanguage();
    return temporalLabels[key][language === "en-GB" ? 1 : language === "es-ES" ? 2 : 0];
}

function temporalNumber(value: number | null, digits = 0): string {
    return value == null ? temporalText("noData") : num(value, digits);
}

interface PossessionShare {
    averagePct: number | null;
    coveredMatches: number;
    totalMatches: number;
}

function possessionPercent(value: number | null, digits = 0): string {
    return value == null ? temporalText("noData") : `${num(value, digits)}%`;
}

function possessionCoverage(share: PossessionShare): string {
    return `${num(share.coveredMatches)}/${num(share.totalMatches)} ${temporalText("savedMatches")}`;
}

function possessionCard(share: PossessionShare): string {
    return metric(temporalText("averagePossession"), possessionPercent(share.averagePct, 2), possessionCoverage(share));
}

function temporalMonthLabel(month: string): string {
    return new Intl.DateTimeFormat(atlasLanguage(), {
        month: "short", year: "numeric", timeZone: "UTC",
    }).format(new Date(`${month}-01T00:00:00Z`));
}

function temporalSemester(month: string): Extract<TemporalSelection, { mode: "semester" }> {
    const year = month.slice(0, 4);
    const firstHalf = month.slice(5, 7) <= "06";
    return {
        mode: "semester",
        startMonth: `${year}-${firstHalf ? "01" : "07"}`,
        endMonth: `${year}-${firstHalf ? "06" : "12"}`,
    };
}

function temporalPeriodLabel(start: string, end: string): string {
    return start === end ? temporalMonthLabel(start) : `${temporalMonthLabel(start)} – ${temporalMonthLabel(end)}`;
}

function temporalOption(value: string | number, label: string, selected: string | number): string {
    return `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(label)}</option>`;
}

interface TemporalContext {
    key: string;
    selection: TemporalSelection;
    search: string;
    metricMonths?: Record<string, string>;
}
let temporalContext: TemporalContext | null = null;

async function renderTemporalSeasonReport(isCurrent: () => boolean): Promise<void> {
    const snapshots = state.snapshots;
    const snapshot = currentSnapshot();
    if (!snapshot) return;
    const seasonSnapshots = snapshots.filter(item => Number(item.season_index) === Number(snapshot.season_index));
    const key = `${state.careerId}:${snapshot.id}`;
    const context = temporalContext?.key === key ? temporalContext : null;

    const cutMonth = snapshot.career_date.slice(0, 7);
    const selection = context?.selection ?? temporalSemester(cutMonth);
    temporalContext = {key, selection, search: context?.search ?? "", metricMonths: context?.metricMonths};
    const params = new URLSearchParams({
        season_index: String(snapshot.season_index), snapshot_id: String(snapshot.id),
    });
    if (selection.mode === "month") params.set("month", selection.month);
    if (selection.mode === "semester" || selection.mode === "range") {
        params.set("start_month", selection.startMonth);
        params.set("end_month", selection.endMonth);
    }
    const url = `/api/careers/${state.careerId}/sporting-reports?${params}`;
    const setSelection = (next: TemporalSelection) => {
        temporalContext = {key, selection: next, search: ""};
        void render();
    };
    const shell = (subtitle: string, body: string, actions = "", periodControls = "") => {
        const seasons = [...new Map(snapshots.map(item => [Number(item.season_index), item.season_label || String(item.season_index)])).entries()];
        content.innerHTML = `<div class="content-inner wide season-report-page temporal-report">
            ${pageHead(temporalText("title"), subtitle, actions)}
            ${seasonReportTabs("temporal")}
            <form class="page-filter-bar temporal-period" data-temporal-period>
                <label class="page-filter"><span>${temporalText("season")}</span><select data-season-report-season>
                    ${seasons.map(([id, label]) => temporalOption(id, label, Number(snapshot.season_index))).join("")}
                </select></label>
                <label class="page-filter"><span>${temporalText("snapshot")}</span><select data-temporal-snapshot>
                    ${seasonSnapshots.map(item => temporalOption(Number(item.id), `${dateText(item.career_date)} · #${item.id}`, Number(snapshot.id))).join("")}
                </select></label>
                ${periodControls}
            </form>
            ${body}
        </div>`;
        const picker = content.querySelector<HTMLSelectElement>("[data-temporal-snapshot]");
        if (picker) picker.onchange = () => selectSnapshot(Number(picker.value));
    };
    shell(temporalText("scope"), `<p role="status" class="muted">${temporalText("loading")}</p><div class="card skeleton temporal-report-loading"></div>`);
    bindContent();
    let report: TemporalReport;
    try {
        report = await api<TemporalReport>(url);
    } catch (error) {
        if (!isCurrent()) return;
        shell(temporalText("scope"), emptyState(temporalText("error"), String(error.message),
            `<button class="button" data-temporal-retry>${temporalText("retry")}</button>`));
        const retry = content.querySelector<HTMLButtonElement>("[data-temporal-retry]");
        if (retry) retry.onclick = () => { void render(); };
        finishPerformanceRun(currentPerformanceRun(), "error", true);
        return;
    }
    if (!isCurrent()) return;
    const available = report.availableMonths ?? report.months.map(month => month.month);
    const controls = temporalControls(selection, available, cutMonth);
    const body = report.months.length ? temporalBody(report)
        : emptyState(temporalText("empty"), temporalText("emptyHelp"));
    const cutNotice = report.period?.partial || report.months.some(month => month.partial)
        ? ` · ${temporalText("partial")}` : "";
    const actions = `<button class="button primary" data-temporal-export>${temporalText("download")}</button>`;
    shell(`${report.teamName} · ${dateText(report.snapshotCareerDate)}${cutNotice}`, body, actions, controls);
    bindTemporalReport(selection, available, cutMonth, setSelection, url);
    bindTemporalPlayerStatistics(report);
}

function temporalControls(selection: TemporalSelection, months: string[], cutMonth: string): string {
    const semesters = [...new Map([...months, cutMonth].map(month => {
        const semester = temporalSemester(month);
        return [semester.startMonth, semester];
    })).values()].sort((a, b) => b.startMonth.localeCompare(a.startMonth));
    const optional = selection.mode === "semester"
        ? `<label class="page-filter"><span>${temporalText("semester")}</span><select data-temporal-semester>
            ${semesters.map(period => temporalOption(period.startMonth, temporalPeriodLabel(period.startMonth, period.endMonth), selection.startMonth)).join("")}
        </select></label>`
        : selection.mode === "month"
            ? `<label class="page-filter"><span>${temporalText("month")}</span><select data-temporal-month-picker>
                ${months.slice().reverse().map(month => temporalOption(month, temporalMonthLabel(month), selection.month)).join("")}
            </select></label>`
            : selection.mode === "range" ? `
            <label class="page-filter"><span>${temporalText("start")}</span><input name="startMonth" type="month" value="${esc(selection.startMonth)}" required></label>
            <label class="page-filter"><span>${temporalText("end")}</span><input name="endMonth" type="month" value="${esc(selection.endMonth)}" required></label>
            <button class="button" type="submit">${temporalText("apply")}</button>
            <span class="temporal-filter-error" role="alert"></span>` : "";
    return `<label class="page-filter"><span>${temporalText("period")}</span><select data-temporal-mode>
            ${temporalOption("semester", temporalText("semester"), selection.mode)}
            ${months.length ? temporalOption("month", temporalText("month"), selection.mode) : ""}
            ${temporalOption("range", temporalText("range"), selection.mode)}
            ${temporalOption("season", temporalText("full"), selection.mode)}
        </select></label>${optional}`;
}

function bindTemporalReport(selection: TemporalSelection, months: string[], cutMonth: string,
                            setSelection: (selection: TemporalSelection) => void, url: string): void {
    const mode = content.querySelector<HTMLSelectElement>("[data-temporal-mode]");
    if (mode) mode.onchange = () => {
        const latest = months.at(-1) ?? cutMonth;
        if (mode.value === "season") setSelection({mode: "season"});
        else if (mode.value === "month") setSelection({mode: "month", month: latest});
        else if (mode.value === "semester") setSelection(temporalSemester(latest));
        else {
            const startMonth = selection.mode === "semester" ? selection.startMonth : months[0] ?? latest;
            const endMonth = selection.mode === "semester" ? selection.endMonth : latest;
            setSelection({mode: "range", startMonth, endMonth});
        }
    };
    const semester = content.querySelector<HTMLSelectElement>("[data-temporal-semester]");
    if (semester) semester.onchange = () => setSelection(temporalSemester(semester.value));
    const month = content.querySelector<HTMLSelectElement>("[data-temporal-month-picker]");
    if (month) month.onchange = () => setSelection({mode: "month", month: month.value});
    $$<HTMLButtonElement>("[data-temporal-open-month]", content).forEach(button => {
        button.onclick = () => setSelection({mode: "month", month: button.dataset.temporalOpenMonth!});
    });
    const form = content.querySelector<HTMLFormElement>("[data-temporal-period]");
    if (form) form.onsubmit = event => {
        event.preventDefault();
        if (selection.mode !== "range") return;
        const data = new FormData(form);
        const startMonth = String(data.get("startMonth"));
        const endMonth = String(data.get("endMonth"));
        if (startMonth > endMonth) {
            const error = form.querySelector(".temporal-filter-error");
            if (error) error.textContent = temporalText("invalid");
        } else setSelection({mode: "range", startMonth, endMonth});
    };
    const download = content.querySelector<HTMLButtonElement>("[data-temporal-export]");
    if (download) download.onclick = async () => {
        download.disabled = true;
        try {
            const markdown = await api<{ fileName: string; content: string }>(`${url}&format=markdown`);
            if (download.isConnected) downloadText(markdown.fileName, markdown.content, "text/markdown;charset=utf-8");
        } catch (error) {
            if (download.isConnected) toast(`${temporalText("downloadError")}. ${error.message}`);
        } finally {
            download.disabled = false;
        }
    };
    const search = content.querySelector<HTMLInputElement>("[data-temporal-search]");
    if (!search) return;
    const filterPlayers = () => {
        const normalized = (text: string) => text.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
        const query = normalized(search.value.trim());
        const cards = $$<HTMLElement>("[data-temporal-player]", content);
        let found = 0;
        for (const card of cards) {
            card.hidden = !normalized(card.dataset.temporalPlayer || "").includes(query);
            if (!card.hidden) found++;
        }
        const count = content.querySelector("[data-temporal-player-count]");
        if (count) count.textContent = found ? `${num(found)} / ${num(cards.length)} ${temporalText("players")}` : temporalText("noPlayers");
    };
    search.value = temporalContext?.search ?? "";
    if (search.value) filterPlayers();
    search.oninput = () => {
        if (temporalContext) temporalContext = {...temporalContext, search: search.value};
        filterPlayers();
    };
}

function temporalRecord(matches: TemporalMatch[]): string {
    return ["V", "E", "D"].map(result => num(matches.filter(match => match.result === result).length)).join("–");
}

function temporalBody(report: TemporalReport): string {
    const months = report.months;
    const games = months.flatMap(month => month.matches);
    const sum = (key: "exports" | "resultCoverage") => months.reduce((total, month) => total + month[key], 0);
    const completeTotal = (key: "goalsFor" | "goalsAgainst" | "pointsLeague") =>
        months.some(month => month[key] == null) ? null : months.reduce((total, month) => total + (month[key] ?? 0), 0);
    const score = (goalsFor: number | null, goalsAgainst: number | null) =>
        `${temporalNumber(goalsFor)} / ${temporalNumber(goalsAgainst)}`;
    const period = report.period;
    const label = period ? temporalPeriodLabel(period.startMonth, period.endMonth)
        : temporalPeriodLabel(months[0].month, months.at(-1)!.month);
    const summary = `<div class="grid metrics temporal-metrics">
        ${metric(temporalText("games"), num(games.length), `${temporalRecord(games)} ${temporalText("record")}`, "green")}
        ${metric(temporalText("goals"), score(completeTotal("goalsFor"), completeTotal("goalsAgainst")),
            `${num(sum("resultCoverage"))}/${num(games.length)} ${temporalText("results").toLocaleLowerCase(atlasLanguage())}`)}
        ${metric(temporalText("league"), temporalNumber(completeTotal("pointsLeague")), "", "blue")}
        ${metric(temporalText("exports"), `${num(sum("exports"))} / ${num(games.length)}`)}
        ${possessionCard(report.possessionShare)}
    </div>`;
    const monthlyRows = months.map(month => `<tr>
        <td><button class="entity-link" data-temporal-open-month="${esc(month.month)}">${esc(temporalMonthLabel(month.month))}</button>
            ${month.partial ? `<small class="table-subline">${temporalText("monthPartial")}</small>` : ""}</td>
        <td class="num">${num(month.matches.length)}</td><td class="num">${temporalRecord(month.matches)}</td>
        <td class="num">${score(month.goalsFor, month.goalsAgainst)}</td><td class="num">${temporalNumber(month.pointsLeague)}</td>
        <td class="num">${month.pointsPct == null ? temporalText("noData") :
            `<div class="temporal-rate"><progress max="100" value="${month.pointsPct}" aria-label="${temporalText("rate")}"></progress>${num(month.pointsPct, 1)}%</div>`}</td>
        <td class="num">${num(month.exports)} / ${num(month.matches.length)}</td>
        <td class="num">${possessionPercent(month.possessionShare.averagePct, 2)}
            <small>(${num(month.possessionShare.coveredMatches)}/${num(month.possessionShare.totalMatches)})</small></td>
    </tr>`);
    const monthlyTable = table([
        {label: temporalText("month"), sortable: false}, {label: temporalText("games"), cls: "num", sortable: false},
        {label: temporalText("record"), cls: "num", sortable: false}, {label: temporalText("goals"), cls: "num", sortable: false},
        {label: temporalText("league"), cls: "num", sortable: false}, {label: temporalText("rate"), cls: "num", sortable: false},
        {label: temporalText("exports"), cls: "num", sortable: false},
        {label: temporalText("averagePossession"), cls: "num", sortable: false},
    ], monthlyRows);
    const coverage = ["expected_goals_derived", "shots", "passes"].map((key, index) => {
        const label = ["xG / xGA", temporalText("shots"), temporalText("passes")][index];
        const covered = months.reduce((total, month) => total + (month.metricCoverage[key] ?? 0), 0);
        return `<span>${label} <b>${num(covered)}/${num(games.length)}</b></span>`;
    }).join("");
    return `<div class="grid">
        <section class="card pad temporal-summary">
            <div class="card-title-row"><h2>${esc(label)}</h2></div>
            ${summary}
        </section>
        <section class="card">
            <header class="card-header"><div><h2>${temporalText("timeline")}</h2><p>${temporalText("timelineNote")}</p></div></header>
            ${monthlyTable}
            <div class="data-note temporal-coverage"><strong>${temporalText("coverage")}</strong>${coverage}</div>
        </section>
        <details class="card temporal-fixtures" data-history-detail="fixtures"${months.length === 1 ? " open" : ""}>
            <summary class="card-header"><h2>${temporalText("fixtures")}</h2><span>${num(games.length)}</span></summary>
            ${temporalStrengthSummary(report.strength)}
            ${temporalFixtures(games)}
        </details>
        ${temporalSquad(report)}
    </div>`;
}

function temporalStrengthSummary(value?: ReportStrength): string {
    if (!value) return "";
    const gap = value.gap != null && value.gap > 0 ? "+" : "";
    return `<p class="chart-note"><b>${temporalText("fieldStrength")}</b> · ${temporalNumber(value.own, 2)} / ${temporalNumber(value.opponent, 2)}
        · ${temporalText("strengthGap")} ${gap}${temporalNumber(value.gap, 2)}
        · ${num(value.games)}/${num(value.eligible)} ${temporalText("fixtures")}
        ${value.partial ? `(${num(value.partial)} ${temporalText("partialStrength")})` : ""}</p>`;
}

function temporalFixtureStrength(value?: FixtureStrength | null): string {
    if (!value) return temporalText("noData");
    return [value.own, value.opponent].map(side =>
        `${temporalNumber(side.average, 2)} <small>(${num(side.known)}/${num(side.played)})</small>`).join(" / ");
}

function temporalFixtures(games: TemporalMatch[]): string {
    return table([
        {label: temporalText("date")}, {label: temporalText("opponent")}, {label: temporalText("competition")},
        {label: temporalText("venue")}, {label: temporalText("score"), sortable: false},
        {label: temporalText("fieldStrength"), sortable: false},
        {label: "xG / xGA", sortable: false}, {label: temporalText("shots"), cls: "num"},
        {label: temporalText("passes"), cls: "num"}, {label: temporalText("possession"), cls: "num"}, {label: "MatchStats"},
    ], games.map(game => `<tr><td>${dateText(game.date)}</td>
        <td>${matchLink(game.fixtureId, game.opponent || temporalText("noData"))}</td>
        <td>${esc(game.competition || temporalText("noData"))}</td><td>${temporalText(game.venue === "Casa" ? "home" : "away")}</td>
        <td><b>${temporalNumber(game.goalsFor)}–${temporalNumber(game.goalsAgainst)}</b></td>
        <td>${temporalFixtureStrength(game.strength)}</td>
        <td>${temporalNumber(game.teamStats.expected_goals_derived, 2)} / ${temporalNumber(game.opponentStats.expected_goals_derived, 2)}</td>
        <td class="num">${temporalNumber(game.teamStats.shots)}</td><td class="num">${temporalNumber(game.teamStats.passes)}</td>
        <td class="num">${possessionPercent(game.possessionPct)}</td>
        <td>${game.exportId == null ? temporalText("noData") : statusBadge(temporalText("available"), "good")}</td></tr>`));
}

function temporalCategory(category: string): string {
    const labels: Record<string, [string, string, string]> = {
        profissional: ["Profissional", "Professional", "Profesional"],
        academia: ["Base", "Academy", "Cantera"],
        emprestado: ["Emprestado", "On loan", "Cedido"],
        "academia histórica": ["Base histórica", "Former academy", "Cantera histórica"],
        "histórico/saída": ["Histórico / saída", "Former squad", "Histórico / salida"],
    };
    return labels[category]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0]
        || category || temporalText("noData");
}

function temporalSquad(report: TemporalReport): string {
    const series = new Map<number, { month: string; player: TemporalPlayer }[]>();
    for (const month of report.months) {
        for (const player of month.players) {
            const history = series.get(player.playerEaId) ?? [];
            history.push({month: month.month, player});
            series.set(player.playerEaId, history);
        }
    }
    const roster = [...series.values()].map(history => {
        const last = history.at(-1)!.player;
        const tracked = history.filter(row => row.player.minutes != null);
        const minutes = tracked.length ? tracked.reduce((total, row) => total + (row.player.minutes ?? 0), 0) : null;
        const rated = history.filter(row => row.player.averageRating != null);
        const ratedMatches = rated.reduce((total, row) => total + row.player.matchesWithRating, 0);
        const rating = ratedMatches ? rated.reduce((total, row) =>
            total + (row.player.averageRating ?? 0) * row.player.matchesWithRating, 0) / ratedMatches : null;
        const stats = report.playerStatistics?.[last.playerEaId];
        return {history, last, minutes: stats?.minutes ?? minutes, rating: stats?.averageRating ?? rating,
            ratedMatches: stats?.matchesWithRating ?? ratedMatches};
    }).sort((a, b) => (b.minutes ?? -1) - (a.minutes ?? -1) || a.last.name.localeCompare(b.last.name, atlasLanguage()));
    const metrics = (player: TemporalPlayer, key: string) => {
        const value = player.detailedStats?.[key];
        return value == null ? temporalText("noData") : `${num(value)} <small>(${num(player.detailedCoverage?.[key])}/${num(player.detailedMatches)})</small>`;
    };
    const players = roster.map(({history, last, minutes, rating, ratedMatches}) => {
        const rows = history.map(({month, player}) => `<tr>
            <td>${esc(temporalMonthLabel(month))}</td><td>${esc(temporalCategory(player.category))}</td>
            <td>${esc(player.position || temporalText("noData"))}<small class="table-subline">${positionFamilyText(player.positionFamily)}</small></td><td class="num">${temporalNumber(player.overall)}</td>
            <td class="num">${temporalNumber(player.potential)}</td>
            <td class="num">${temporalNumber(player.minutes)} <small>(${num(player.matchesWithMinutes)})</small></td>
            <td class="num">${temporalNumber(player.averageRating, 2)} <small>(${num(player.matchesWithRating)})</small></td>
            <td class="num">${metrics(player, "npk_goals")}</td><td class="num">${metrics(player, "assists")}</td>
        </tr>`);
        return `<details class="story-player" data-history-detail="player-${last.playerEaId}" data-temporal-player-id="${last.playerEaId}" data-temporal-player="${esc(`${last.name} ${last.playerEaId} ${temporalCategory(last.category)} ${last.position || ""}`)}">
            <summary><span><strong>${esc(last.name)}</strong><small>${esc(temporalCategory(last.category))} · ${esc(last.position || temporalText("noData"))}</small></span>
                <span>${temporalNumber(minutes)} min · ${temporalNumber(rating, 2)} (${num(ratedMatches)})</span></summary>
            <div class="story-player-body"><div>${playerLink(last.playerEaId, last.name)}</div>
                ${table([
                    {label: temporalText("month")}, {label: temporalText("category")}, {label: temporalText("position")},
                    {label: temporalText("overall"), cls: "num"}, {label: temporalText("potential"), cls: "num"},
                    {label: temporalText("minutes"), cls: "num"}, {label: temporalText("rating"), cls: "num"},
                    {label: temporalText("playerGoals"), cls: "num"}, {label: temporalText("assists"), cls: "num"},
                ].map(header => ({...header, sortable: false})), rows)}
                <div data-temporal-player-stats></div>
            </div>
        </details>`;
    }).join("");
    return `<section class="card pad">
        <div class="card-title-row"><h2>${temporalText("squad")}</h2><span data-temporal-player-count aria-live="polite">${num(roster.length)} ${temporalText("players")}</span></div>
        <p class="chart-note">${temporalText("squadNote")} ${temporalText("playerCoverage")}</p>
        <div class="story-report-controls"><input type="search" data-temporal-search placeholder="${temporalText("search")}" aria-label="${temporalText("search")}"></div>
        <div class="story-player-list">${players || `<p class="muted">${temporalText("noPlayers")}</p>`}</div>
    </section>`;
}

const reportMetricNamesPt: Record<string, string> = {
    secondary_assist:"Assistências secundárias", assists_from_dummy:"Assistências de corta-luz",
    assists_from_shots:"Assistências de finalização", tracker_non_set_piece_shots:"Finalizações sem bola parada",
    npk_finishing_delta:"Gols sem pênaltis − NPK-xG", xg_plus_xa:"NPK-xG + xA", expected_assists:"xA",
    own_goals:"Gols contra", passes_incomplete_derived:"Passes errados", passes_intercepted:"Passes interceptados pelo rival",
    offside_passes:"Passes em impedimento", crosses_blocked:"Cruzamentos bloqueados", knock_ons:"Adiantadas",
    tracker_completed_through_passes_including_lobbed:"Enfiadas certas, incluindo as altas",
    beaten_in_defensive_third:"Superado no terço defensivo", beaten_in_box:"Superado na área",
    tackled_by_opponent:"Desarmes sofridos", dribbles_failed_derived:"Dribles errados",
    offsides_caused:"Impedimentos provocados", save_punch_to_clearance:"Cortes com soco",
    penalty_goals_conceded:"Gols de pênalti sofridos",
    goals_derived:"Gols", npk_goals:"Gols sem pênalti", assists:"Assistências", shots:"Finalizações",
    shots_on_target:"No alvo", shots_off_target_derived:"Fora do alvo", shots_blocked:"Chutes bloqueados",
    shot_on_target_pct:"Precisão das finalizações", key_passes:"Passes-chave", fk_goals:"Gols de falta",
    pk_goals:"Gols de pênalti", offsides:"Impedimentos", corners_won:"Escanteios ganhos",
    passes:"Passes", passes_completed:"Passes certos", pass_accuracy_pct_derived:"Precisão de passe",
    passes_under_pressure:"Passes sob pressão", passes_completed_under_pressure:"Passes certos sob pressão",
    pressure_pass_accuracy_pct:"Precisão sob pressão", crosses_attempted:"Cruzamentos",
    crosses_delivered:"Cruzamentos certos", cross_success_pct_derived:"Precisão de cruzamento",
    dribbles:"Dribles", dribbles_completed:"Dribles certos", dribble_success_pct_derived:"Sucesso em dribles",
    skillmove_beats:"Dribles com habilidade", nutmegs:"Canetas", possession_won:"Posse recuperada",
    possession_lost:"Posse perdida", possession_balance:"Saldo de posse", beaten_by_opponent:"Driblado pelo adversário",
    beat_with_pass:"Superado por passe", tackles:"Desarmes", stand_tackles:"Botes em pé",
    stand_tackles_won:"Botes em pé certos", stand_tackle_success_pct_derived:"Sucesso em botes em pé",
    slide_tackles:"Carrinhos", slide_tackles_won:"Carrinhos certos", slide_tackle_success_pct_derived:"Sucesso em carrinhos",
    interceptions:"Interceptações", blocks:"Bloqueios defensivos", clearances:"Afastamentos",
    offense_duels_attempted:"Duelos ofensivos", offense_duels_won:"Duelos ofensivos ganhos",
    offense_duel_success_pct_derived:"Sucesso em duelos ofensivos", defense_duels_attempted:"Duelos defensivos",
    defense_duels_won:"Duelos defensivos ganhos", defense_duel_success_pct_derived:"Sucesso em duelos defensivos",
    aerial_duels_attempted:"Duelos aéreos", aerial_duels_won:"Duelos aéreos ganhos",
    aerial_duel_success_pct_derived:"Sucesso em duelos aéreos", combined_duel_success_pct:"Sucesso em duelos",
    fouls_committed:"Faltas cometidas", fouls_won:"Faltas sofridas", yellow_card_events:"Amarelos",
    red_dismissals:"Expulsões", penalties_committed:"Pênaltis cometidos", penalties_won:"Pênaltis sofridos",
    saves:"Defesas", shots_against:"Chutes enfrentados", saving_shots_on_target:"Chutes no alvo enfrentados",
    save_success_pct_derived:"Percentual de defesas", penalty_saves:"Defesas de pênalti",
    shootout_saves:"Defesas em disputa de pênaltis", punches:"Socos na bola", dives_at_feet:"Saídas aos pés",
    saving_crosses:"Cruzamentos interceptados", goals_conceded:"Gols sofridos", xg_per_shot:"NPK-xG por chute",
    xg_plus_xa_per90:"NPK-xG + xA por 90 min",
};

function reportRateLine(rate?: ReportRate): string {
    if (!rate) return "";
    const game = atlasLanguage() === "pt-BR" ? "jogo" : atlasLanguage() === "es-ES" ? "partido" : "game";
    const mean = rate.perGame == null ? "" : `${num(rate.perGame, 3)}/${game} · `;
    const coverage = rate.coveragePct == null ? "" : ` · ${num(rate.coveragePct, 1)}%`;
    return `<small class="table-subline">${mean}${num(rate.perMinute, 6)}/min · ${num(rate.per90, 3)}/90
        <br>${appearanceNumber(rate.minutes)} min${coverage}</small>`;
}

function reportStatGroups(values: ReportStatSource, total?: number): string {
    const pt = atlasLanguage() === "pt-BR";
    const es = atlasLanguage() === "es-ES";
    const sectionNames = pt ? ["Finalização", "Drible e posse", "Defesa", "Duelos", "Disciplina", "Goleiro"]
        : es ? ["Finalización", "Regates y posesión", "Defensa", "Duelos", "Disciplina", "Portería"] : [];
    const passing = matchPassingLabels();
    const groupExtras = [
        ["npk_goals", "shot_on_target_pct", "xg_per_shot", "xg_plus_xa_per90"], ["possession_balance"],
        [], ["combined_duel_success_pct"], [], [],
    ];
    const groups = detailedStatGroups.map((group, index) => ({label: sectionNames[index] || group.label,
        keys: [...group.keys, ...groupExtras[index]] as string[]}));
    groups.splice(1, 0, {label: pt ? "Passes" : es ? "Pases" : "Passing",
        keys: [...detailedPassingKeys, "pressure_pass_accuracy_pct", ...extraPlayerPassingKeys]});
    groups.splice(1, 0, {label: pt ? "Criação" : es ? "Creación" : "Chance creation", keys: []});
    const foundations = ["finalizacao", "criacao", "passes", "posse", "defesa", "duelos", "disciplina", "goleiro"];
    const assigned = new Map(Object.entries(values.rates || {}).filter(([, rate]) => rate.foundation)
        .map(([key, rate]) => [key, rate.foundation]));
    for (const [index, group] of groups.entries()) {
        group.keys = [...Array.from(assigned).filter(([, id]) => id === foundations[index]).map(([key]) => key),
            ...group.keys.filter(key => !assigned.has(key))];
    }
    const displayed = new Set(groups.flatMap(group => group.keys));
    groups.push({label: pt ? "Outros indicadores" : es ? "Otros indicadores" : "Other metrics",
        keys: Object.keys(values.values).filter(key => key !== "minutes_played" && !displayed.has(key))});
    const labels = {...detailedStatLabels, ...passing.metrics, ...(pt ? reportMetricNamesPt : {})};
    return groups.map(group => {
        const rows = group.keys.filter(key => values.values[key] != null).map(key => {
            const value = key === "xg_per_shot" ? num(values.values[key], 3) : detailedStatText(key, values.values[key]);
            const rate = values.rates?.[key];
            const rates = reportRateLine(rate);
            return `<div data-player-metric="${esc(key)}"><span>${esc(labels[key] || key.replaceAll("_", " "))}</span>
                <strong>${value}${total === undefined ? "" : ` <small>(${num(values.coverage[key])}/${num(total)})</small>`}${rates}</strong></div>`;
        });
        return rows.length ? `<section class="detailed-stat-group"><h4>${esc(group.label)}</h4>${rows.join("")}</section>` : "";
    }).join("");
}

function reportGoalkeeperMarkup(stats: ReportGoalkeeping | null | undefined, total?: number): string {
    if (!stats) return "";
    const language = atlasLanguage();
    const words = language === "pt-BR" ? ["Defesas / chutes do rival no alvo", "Defesas por 90", "Gols sofridos por 90"]
        : language === "es-ES" ? ["Paradas / tiros a puerta del rival", "Paradas por 90", "Goles encajados por 90"]
        : ["Saves / opponent shots on target", "Saves per 90", "Goals conceded per 90"];
    const totals = language === "pt-BR" ? ["Defesas", "Gols sofridos"] : language === "es-ES"
        ? ["Paradas", "Goles encajados"] : ["Saves", "Goals conceded"];
    const saves = stats.rates?.saves;
    const conceded = stats.rates?.goals_conceded;
    const metrics = [
        {value: stats.saveRatePct, count: stats.sample.saveRate, name: words[0], suffix: " %"},
        {value: saves?.total ?? stats.savesPer90, count: stats.sample.savesPer90,
            name: saves?.total != null ? totals[0] : words[1], suffix: "", rate: saves},
        {value: conceded?.total ?? stats.goalsConcededPer90, count: stats.sample.goalsConceded,
            name: conceded?.total != null ? totals[1] : words[2], suffix: "", rate: conceded},
        {value: stats.goalsPrevented, count: stats.sample.goalsPrevented, name: "xGA − GA", suffix: "", rate: stats.rates?.goalsPrevented},
        {value: stats.rates?.goalsPrevented ? null : stats.goalsPreventedPer90,
            count: stats.sample.goalsPrevented, name: "xGA − GA / 90", suffix: ""},
    ];
    const rows = metrics.filter(metric => metric.value != null).map(metric => `<div><span>${esc(metric.name)}</span>
        <strong>${num(metric.value, 2)}${metric.suffix}${total === undefined ? "" : ` <small>(${num(metric.count)}/${num(total)})</small>`}${reportRateLine(metric.rate)}</strong></div>`);
    const sample = total !== undefined && stats.sample.appearances != null
        ? `<p class="muted">${esc(temporalText("goalkeeperSample").replace("{total}", num(total)).replace("{context}", num(stats.sample.appearances)))}</p>` : "";
    return rows.length ? `<div class="detailed-stat-groups"><section class="detailed-stat-group"><h4>${temporalText("goalkeeperContext")}</h4>
        <p class="muted">${temporalText("goalkeeperHelp")}</p>${sample}${rows.join("")}</section></div>` : "";
}

function temporalRatingConsistency(stats: ReportPlayerStatistics): string {
    const values = stats.regularity;
    if (!values) return "";
    const rated = stats.matchesWithRating;
    const rows = ([7, 8, 9] as const).map(cut => {
        const key = `ratingAtLeast${cut}` as const;
        const pct = values[key];
        const result = pct == null ? temporalText("noData") :
            `${num(pct, 1)}% <small>(${num(values.counts[key])}/${num(rated)})</small>`;
        return `<div><span>≥ ${cut}</span><strong>${result}</strong></div>`;
    });
    return `<div class="detailed-stat-groups"><section class="detailed-stat-group">
        <h4>${temporalText("consistency")}</h4>
        <div><span>${temporalText("ratedGames")}</span><strong>${num(rated)}/${num(stats.appearances)}</strong></div>
        <div><span>${temporalText("medianRating")}</span><strong>${temporalNumber(values.medianRating, 2)}</strong></div>
        ${rows.join("")}</section></div>`;
}

function temporalPlayerStatisticsMarkup(stats: ReportPlayerStatistics, playerId: number): string {
    const source = (values: ReportStatSource | undefined, name: string) => {
        if (!values) return "";
        const groups = reportStatGroups(values, stats.appearances);
        return groups ? `<div><h4>${esc(name)} <small>(${num(values.matches)}/${num(stats.appearances)})</small></h4>
            ${values.rates && Object.keys(values.rates).length ? `<p class="muted">${temporalText("rateHelp")}</p>` : ""}
            <div class="detailed-stat-groups">${groups}</div></div>` : "";
    };
    const blocks = source(stats.matchStats, "MatchStats") + reportGoalkeeperMarkup(stats.goalkeeperContext, stats.appearances)
        + source(stats.careerFile, temporalText("saveFile")) + source(stats.officialDeltas, temporalText("snapshotDelta"));
    const fixtures = stats.fixtures.map(game => `<tr><td>${dateText(game.date)}</td>
        <td><button type="button" class="entity-link" data-match="${game.fixtureId}" data-evidence-section="appearance"
        ${game.observationSnapshotId ? `data-observation-snapshot="${Number(game.observationSnapshotId)}"` : ""}
        data-evidence-player="${playerId}">${esc(game.opponent || temporalText("noData"))}</button>
        ${game.competition ? `<small class="table-subline">${esc(game.competition)}</small>` : ""}</td>
        <td>${esc(game.position || temporalText("noData"))}</td>
        <td class="num">${appearanceValue(game.historyMinutes, game.detailedMinutes ?? game.minutes)}</td>
        <td class="num">${appearanceValue(game.historyRating, game.detailedRating ?? game.rating)}</td>
        <td>${temporalFixtureStrength(game.strength)}</td>
        <td>${[game.hasMatchStats && "MatchStats", game.hasCareerFile && temporalText("saveFile"),
            game.hasOfficialDelta && temporalText("snapshotDelta")].filter(Boolean).join(" · ") || temporalText("noData")}</td></tr>`);
    return `${temporalStrengthSummary(stats.strength)}${temporalRatingConsistency(stats)}<p class="chart-note">${temporalText("metricsHelp")}</p>${blocks || `<p class="muted">${temporalText("missingIndividual")}</p>`}
        ${fixtures.length ? `<h4>${temporalText("playerFixtures")}</h4>${table([
            {label: temporalText("date")}, {label: temporalText("opponent")}, {label: tr("matchPosition")}, {label: temporalText("minutes"), cls:"num"},
            {label: temporalText("rating"), cls:"num"}, {label: temporalText("fieldStrength")}, {label: temporalText("source")},
        ].map(column => ({...column, sortable:false})), fixtures)}` : ""}`;
}

function bindTemporalPlayerStatistics(report: TemporalReport): void {
    for (const card of $$<HTMLDetailsElement>("[data-temporal-player-id]", content)) {
        const id = Number(card.dataset.temporalPlayerId);
        const total = report.playerStatistics?.[id];
        const host = card.querySelector<HTMLElement>("[data-temporal-player-stats]");
        if (!host || !total) continue;
        const populate = () => {
            if (host.firstElementChild) return;
            const available = new Map<string, ReportPlayerStatistics>([["", total]]);
            for (const month of report.months) {
                const metrics = month.players.find(player => player.playerEaId === id)?.statistics;
                if (metrics) available.set(month.month, metrics);
            }
            const saved = temporalContext?.metricMonths?.[id] ?? "";
            const selected = available.has(saved) ? saved : "";
            host.innerHTML = `<div class="card-title-row"><h3>${temporalText("individualStats")}</h3>
                ${available.size > 2 ? `<label class="page-filter"><span>${temporalText("metricPeriod")}</span><select>
                ${[...available.keys()].map(key => temporalOption(key, key ? temporalMonthLabel(key) : temporalText("currentPeriod"), selected)).join("")}
                </select></label>` : ""}</div><div data-player-metrics-content></div>`;
            const target = host.querySelector<HTMLElement>("[data-player-metrics-content]")!;
            const show = (key: string) => {
                target.innerHTML = temporalPlayerStatisticsMarkup(available.get(key) || total, id);
                bindPlayerAndMatchLinks(target);
            };
            show(selected);
            const picker = host.querySelector<HTMLSelectElement>("select");
            if (picker) picker.onchange = () => {
                if (temporalContext) temporalContext = {...temporalContext, metricMonths: {...temporalContext.metricMonths, [id]: picker.value}};
                show(picker.value);
            };
        };
        card.ontoggle = () => { if (card.open) populate(); };
        if (state.history[state.historyIndex]?.details?.includes(card.dataset.historyDetail || "")) populate();
    }
}
