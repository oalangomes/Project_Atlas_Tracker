"use strict";
class AtlasPerformanceCollector {
    clock;
    frame;
    hidden;
    runs = [];
    starts = new Map();
    deferred = new Set();
    nextId = 0;
    constructor(clock, frame, hidden = () => false) {
        this.clock = clock;
        this.frame = frame;
        this.hidden = hidden;
    }
    begin(context) {
        const previous = this.current();
        if (previous)
            previous.outcome = "superseded";
        const id = ++this.nextId;
        const start = this.clock();
        this.starts.set(id, start);
        this.runs.push({ ...context, id, startedAt: new Date().toISOString(), outcome: "running",
            startedFromNavigationMs: start,
            firstDataDomMs: null, firstDataFrameMs: null, completeDomMs: null,
            completeFrameMs: null, hidden: this.hidden(), requests: [] });
        if (this.runs.length > 50) {
            const old = this.runs.shift();
            this.starts.delete(old.id);
            this.deferred.delete(old.id);
        }
        return id;
    }
    current() {
        const run = this.runs[this.runs.length - 1];
        return run?.outcome === "running" ? run : undefined;
    }
    find(id) { return this.runs.find(run => run.id === id); }
    elapsed(id) { return this.clock() - this.starts.get(id); }
    defer(id) { if (id !== undefined)
        this.deferred.add(id); }
    first(id) {
        const run = id === undefined ? undefined : this.find(id);
        if (!run || run.outcome !== "running" || run.firstDataDomMs !== null)
            return;
        run.firstDataDomMs = this.elapsed(run.id);
        run.hidden ||= this.hidden();
        this.frame(() => {
            if (this.runs[this.runs.length - 1]?.id !== run.id || !this.starts.has(run.id))
                return;
            run.hidden ||= this.hidden();
            if (!run.hidden)
                run.firstDataFrameMs = this.elapsed(run.id);
        });
    }
    finish(id, outcome = "ready", force = false) {
        const run = id === undefined ? undefined : this.find(id);
        if (!run || run.outcome !== "running" || (!force && this.deferred.has(run.id)))
            return;
        this.deferred.delete(run.id);
        run.outcome = outcome;
        run.completeDomMs = this.elapsed(run.id);
        run.hidden ||= this.hidden();
        this.frame(() => {
            if (this.runs[this.runs.length - 1]?.id !== run.id || !this.starts.has(run.id))
                return;
            run.hidden ||= this.hidden();
            if (!run.hidden)
                run.completeFrameMs = this.elapsed(run.id);
        });
    }
    request(path, source) {
        const run = this.current();
        if (!run || !/^\/api\/(snapshots\/\d+\/|careers\/\d+\/(analysis|sporting-reports|coverage-audit))/.test(path)
            || run.requests.length >= 200)
            return;
        const [pathname, query] = path.split("?");
        const safe = new URLSearchParams();
        const allowed = new Set(["view", "first", "second", "snapshot_id", "season_index", "month",
            "start_month", "end_month", "position", "competition", "utilization", "opponentDivision"]);
        new URLSearchParams(query).forEach((value, key) => { if (allowed.has(key))
            safe.set(key, value); });
        const item = { path: pathname + (safe.size ? `?${safe}` : ""), source,
            startedMs: this.elapsed(run.id) };
        run.requests.push(item);
        const start = this.clock();
        return (status, bytes, failed = false) => {
            item.elapsedMs = this.clock() - start;
            if (status !== undefined)
                item.status = status;
            if (bytes !== undefined && Number.isFinite(bytes) && bytes >= 0)
                item.bytes = bytes;
            item.failed = failed;
        };
    }
    export() {
        return JSON.stringify({ version: "atlas-browser-performance-v1", exportedAt: new Date().toISOString(),
            frameMethod: "two requestAnimationFrame callbacks; frame opportunity, not physical paint or image completion",
            limits: "Process, OS cache, competing work and derived-state generation must be documented by the operator",
            runs: this.runs }, null, 2);
    }
}
let atlasPerf;
function performanceCollector() {
    if (typeof window === "undefined" || new URLSearchParams(window.location?.search).get("atlas_perf") !== "1")
        return;
    if (!atlasPerf) {
        atlasPerf = new AtlasPerformanceCollector(() => performance.now(), callback => requestAnimationFrame(() => requestAnimationFrame(callback)), () => document.visibilityState !== "visible");
        const button = document.createElement("button");
        button.className = "button";
        button.textContent = "PERF-01 · Exportar medição JSON";
        button.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:10000";
        button.onclick = () => downloadText("atlas-browser-performance.json", atlasPerf.export(), "application/json");
        document.body.append(button);
    }
    return atlasPerf;
}
function beginPerformanceRun(subview) {
    return performanceCollector()?.begin({ route: state.route, careerId: state.careerId,
        snapshotId: state.snapshotId, workspaceId: state.status?.workspace?.id,
        subview: subview || (state.route === "analysis" ? state.analysisTab : state.route === "season-report" ? state.seasonReportTab : undefined),
        entityId: Number(state.routeData.id) || undefined });
}
function currentPerformanceRun() { return performanceCollector()?.current()?.id; }
function firstPerformanceData(id) { performanceCollector()?.first(id); }
function finishPerformanceRun(id, outcome = "ready", force = false) {
    performanceCollector()?.finish(id, outcome, force);
}
let mediaProgressTimer = null;
let lastMediaProgressPhase = null;
let lastMediaPending = null;
let mediaRefreshPending = false;
const apiCache = new Map();
const pendingApiReads = new Map();
const state = {
    status: null, careers: [], snapshots: [], careerClock: null, careerId: null, snapshotId: null,
    route: "overview", routeData: {}, history: [], historyIndex: -1,
    searchResults: [], searchIndex: -1, playerTab: "overview", playerComparisonScope: "club", playerComparisonMode: "group",
    squadQuery: "", squadPosition: "all", squadSort: "position",
    competitionQuery: "", matchCompetition: "all",
    compareFrom: null, compareTo: null,
    competitionTab: "results", chronologyType: "all", chronologyQuery: "", loanScope: "club", transferScope: "club",
    movementSeasonIndex: null,
    analysisSeasonIndex: null, recordsSeasonIndex: null, seasonReportTab: "temporal", analysisTab: "overview", clubTab: "overview", competitionListTab: "deeper",
    mediaType: "all", mediaStatus: "all", mediaSources: null,
    manualSeasonId: null, manualClubNameId: null, manualReportSeasonSelection: "", manualTab: "competitions", manualEditKind: null, manualEditId: null, manualDraftCompetitionId: null, manualQuickEntry: false,
    pendingLiveRender: false,
    llmProvider: "ollama",
};
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const content = $("#content");
const toastEl = $("#toast");
function toast(message) {
    if (!toastEl)
        return;
    toastEl.textContent = message;
    toastEl.classList.add("visible");
    setTimeout(() => {
        toastEl.classList.remove("visible");
    }, 3000);
}
const careerSelect = $("#careerSelect");
const snapshotSelect = $("#snapshotSelect");
const searchPalette = $("#searchPalette");
const searchInput = $("#searchInput");
const searchResults = $("#searchResults");
const statusPopover = $("#statusPopover");
const iconSvg = (path) => `<svg viewBox="0 0 24 24" fill="none"><path d="${path}" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const ICONS = {
    menu: iconSvg("M4 6h16M4 12h16M4 18h16"),
    dashboard: iconSvg("M4 4h6v7H4zM14 4h6v4h-6zM4 15h6v5H4zM14 12h6v8h-6z"),
    users: iconSvg("M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M17 11a3 3 0 1 0 0-6M22 21v-2a4 4 0 0 0-3-3.87"),
    match: iconSvg("M4 5h16v14H4zM9 5v14M15 5v14M4 12h16M12 9v6"),
    calendar: iconSvg("M4 6h16v14H4zM8 3v6M16 3v6M4 10h16"),
    result: iconSvg("M5 4h14v16H5zM8 8h8M8 12h5M8 16h8"),
    trophy: iconSvg("M8 4h8v4a4 4 0 0 1-8 0V4M8 6H5v2a4 4 0 0 0 4 4M16 6h3v2a4 4 0 0 1-4 4M12 12v6M8 21h8"),
    contract: iconSvg("M6 3h9l3 3v15H6zM14 3v5h5M9 12h6M9 16h6"),
    transfer: iconSvg("M4 8h14m-4-4 4 4-4 4M20 16H6m4-4-4 4 4 4"),
    compare: iconSvg("M7 4v16M17 4v16M3 8l4-4 4 4M13 16l4 4 4-4"),
    timeline: iconSvg("M4 6h16M4 12h16M4 18h16M8 4v4M15 10v4M10 16v4"),
    download: iconSvg("M12 3v12m-5-5 5 5 5-5M5 21h14"),
    settings: iconSvg("M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6M19 12a7 7 0 0 0-.1-1l2-1.5-2-3.4-2.4 1A7 7 0 0 0 15 6l-.3-2.6h-4L10.5 6A7 7 0 0 0 9 7.1l-2.4-1-2 3.4 2 1.5a7 7 0 0 0 0 2l-2 1.5 2 3.4 2.4-1A7 7 0 0 0 10.5 18l.2 2.6h4L15 18a7 7 0 0 0 1.5-1.1l2.4 1 2-3.4-2-1.5a7 7 0 0 0 .1-1Z"),
    back: iconSvg("m15 18-6-6 6-6"), forward: iconSvg("m9 18 6-6-6-6"),
    search: iconSvg("M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Zm5-2 5 5"),
    history: iconSvg("M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2"),
    refresh: iconSvg("M20 11a8 8 0 1 0-2.3 5.7L20 14M20 7v4h-4"),
    arrow: iconSvg("M5 12h14m-5-5 5 5-5 5"), database: iconSvg("M4 5c0 2 16 2 16 0s-16-2-16 0v14c0 2 16 2 16 0V5M4 12c0 2 16 2 16 0"),
    folder: iconSvg("M3 6h7l2 2h9v11H3z"), empty: iconSvg("M4 7h16v12H4zM8 4h8v3M9 12h6"),
    media: iconSvg("M4 5h16v14H4zM8 14l2-2 3 3 2-2 3 3M9 9h.01"),
    edit: iconSvg("M4 20h4l11-11-4-4L4 16v4M13 7l4 4"),
    save: iconSvg("M5 4h12l2 2v14H5zM8 4v6h8V4M8 16h8"),
};
function applyIcons(root = document) {
    $$('[data-icon]', root).forEach((n) => {
        const key = n.dataset.icon;
        if (key && ICONS[key])
            n.innerHTML = ICONS[key];
    });
}
const ATLAS_TEXT = {
    "pt-BR": {
        careerHistoryValue: "Histórico da carreira", readingTimeout: "A análise continua em segundo plano. Consulte-a novamente mais tarde.", playerOverview: "Resumo", lastAppearance: "Última atuação registrada", minutesPlayed: "Minutos", matchRating: "Nota", matchPosition: "Posição na partida", unidentifiedTeam: "Equipe não identificada", matchReading: "Leitura da partida", dataSummary: "Resumo pelos dados do jogo", commissionReading: "Comissão técnica", filteredClaims: "O Atlas filtrou afirmações sem suporte nas fontes.", refreshReading: "Atualizar análise", readingPending: "Preparando análise…", readingFailed: "Análise indisponível.", readAppearance: "Analisar esta atuação", readMatch: "Analisar esta partida", readPlayer: "Analisar este jogador", navOverview: "Visão geral", navChronology: "Linha do tempo", navManual: "Dados históricos", navMatches: "Central de partidas", navSchedule: "Calendário", navResults: "Resultados", navCompetitions: "Competições", navSquad: "Elenco", navContracts: "Contratos", navTransfers: "Transferências", navLoans: "Empréstimos", navYouth: "Base FC26", navCommission: "Comissão técnica", navAnalysis: "Análises", navRecords: "Recordes", navSeasonReport: "Relatórios", navCompare: "Comparar snapshots", navSnapshots: "Snapshots", navImports: "Importações", navMedia: "Biblioteca de mídia", navSetup: "Configurações", crumbOverview: "Visão geral", crumbCommission: "Comissão técnica", crumbAnalysis: "Análises", crumbMatches: "Partidas", crumbMatch: "Partida", crumbSquad: "Elenco", crumbPlayer: "Perfil do jogador", crumbSetup: "Configurações", setupLanguage: "Idioma do Atlas", setupLanguageHelp: "Define o idioma da interface principal e das análises da Comissão Técnica.", saveLanguage: "Salvar idioma", languageSaved: "Idioma do Atlas atualizado.", commissionNote: "Nota da comissão", claimFact: "Fato observado", claimInference: "Inferência baseada em evidências", claimHypothesis: "Hipótese esportiva", claimLimit: "Limite da evidência", claimsFiltered: "Afirmações filtradas", interpretationNotScored: "Qualidade interpretativa não avaliada independentemente", reportOnDemand: "Análises sob demanda", generateReport: "Gerar análise", retroTitle: "Analisar histórico da carreira", retroHelp: "Gera relatórios da temporada selecionada em ordem cronológica. Atualiza partidas, jogadores e avaliações acumuladas; retoma após interrupções e sinaliza dados ausentes.", retroStart: "Gerar análises históricas", retroResume: "Retomar análises históricas", retroWorking: "Processando análises históricas", retroPaused: "Pausado: provedor indisponível. O progresso foi salvo; clique em retomar.", retroFailed: "Concluído com falhas ou dados ausentes", retroDone: "Análises históricas concluídas", retroBackup: "Backup criado antes da geração"
    },
    "en-GB": {
        careerHistoryValue: "Career record", readingTimeout: "The analysis continues in the background. Check again later.", playerOverview: "Overview", lastAppearance: "Last recorded appearance", minutesPlayed: "Minutes", matchRating: "Rating", matchPosition: "Match position", unidentifiedTeam: "Unidentified team", matchReading: "Match reading", dataSummary: "Summary from recorded data", commissionReading: "Technical commission", filteredClaims: "Atlas filtered claims unsupported by the evidence.", refreshReading: "Refresh analysis", readingPending: "Preparing analysis…", readingFailed: "Analysis unavailable.", readAppearance: "Analyze this appearance", readMatch: "Analyze this match", readPlayer: "Analyze this player", navOverview: "Overview", navChronology: "Career timeline", navManual: "Historical data", navMatches: "Match Centre", navSchedule: "Schedule", navResults: "Results", navCompetitions: "Competitions", navSquad: "Squad", navContracts: "Contracts", navTransfers: "Transfer history", navLoans: "Loans", navYouth: "FC26 youth", navCommission: "Technical commission", navAnalysis: "Analysis", navRecords: "Records", navSeasonReport: "Reports", navCompare: "Snapshot comparison", navSnapshots: "Snapshots", navImports: "Imports", navMedia: "Media library", navSetup: "Settings", crumbOverview: "Overview", crumbCommission: "Technical commission", crumbAnalysis: "Analysis", crumbMatches: "Matches", crumbMatch: "Match", crumbSquad: "Squad", crumbPlayer: "Player profile", crumbSetup: "Settings", setupLanguage: "Atlas language", setupLanguageHelp: "Sets the main interface and Technical Commission analysis language.", saveLanguage: "Save language", languageSaved: "Atlas language updated.", commissionNote: "Commission note", claimFact: "Observed fact", claimInference: "Evidence-based inference", claimHypothesis: "Sports hypothesis", claimLimit: "Evidence limitation", claimsFiltered: "Claims filtered", interpretationNotScored: "Interpretation quality not independently scored", reportOnDemand: "On-demand analysis", generateReport: "Generate analysis", retroTitle: "Analyse career history", retroHelp: "Generate reports for the selected season in chronological order. Update match, player and accumulated assessments; resume after interruptions and flag missing data.", retroStart: "Generate historical reports", retroResume: "Resume historical reports", retroWorking: "Processing historical reports", retroPaused: "Paused: the provider is unavailable. Progress is saved; select resume to continue.", retroFailed: "Completed with failures or missing data", retroDone: "Historical reports complete", retroBackup: "Backup created before generation"
    },
    "es-ES": {
        careerHistoryValue: "Historial de carrera", readingTimeout: "El análisis continúa en segundo plano. Consúltalo más tarde.", playerOverview: "Resumen", lastAppearance: "Última actuación registrada", minutesPlayed: "Minutos", matchRating: "Nota", matchPosition: "Posición en el partido", unidentifiedTeam: "Equipo sin identificar", matchReading: "Lectura del partido", dataSummary: "Resumen según los datos del juego", commissionReading: "Comisión técnica", filteredClaims: "Atlas filtró afirmaciones sin respaldo en los datos.", refreshReading: "Actualizar análisis", readingPending: "Preparando análisis…", readingFailed: "Análisis no disponible.", readAppearance: "Analizar esta actuación", readMatch: "Analizar este partido", readPlayer: "Analizar este jugador", navOverview: "Resumen", navChronology: "Cronología", navManual: "Datos históricos", navMatches: "Centro de partidos", navSchedule: "Calendário", navResults: "Resultados", navCompetitions: "Competiciones", navSquad: "Plantilla", navContracts: "Contratos", navTransfers: "Historial de traspasos", navLoans: "Cesiones", navYouth: "Cantera FC26", navCommission: "Comisión técnica", navAnalysis: "Análisis", navRecords: "Récords", navSeasonReport: "Informes", navCompare: "Comparar snapshots", navSnapshots: "Snapshots", navImports: "Importaciones", navMedia: "Biblioteca multimedia", navSetup: "Ajustes", crumbOverview: "Resumen", crumbCommission: "Comisión técnica", crumbAnalysis: "Análise", crumbMatches: "Partidos", crumbMatch: "Partido", crumbSquad: "Plantilla", crumbPlayer: "Perfil del jugador", crumbSetup: "Ajustes", setupLanguage: "Idioma de Atlas", setupLanguageHelp: "Define el idioma de la interfaz principal y de los análisis de la Comisión Técnica.", saveLanguage: "Guardar idioma", languageSaved: "Idioma de Atlas actualizado.", commissionNote: "Nota de la comisión", claimFact: "Hecho observado", claimInference: "Inferencia basada en evidencias", claimHypothesis: "Hipótesis deportiva", claimLimit: "Límite de la evidencia", claimsFiltered: "Afirmaciones filtradas", interpretationNotScored: "Calidad interpretativa no evaluada de forma independiente", reportOnDemand: "Análisis bajo demanda", generateReport: "Generar análisis", retroTitle: "Analizar el historial de la carrera", retroHelp: "Genera informes para la temporada seleccionada em ordem cronológica. Actualiza partidos, jugadores y valoraciones acumuladas; reanuda después de interrupciones y señala datos ausentes.", retroStart: "Generar informes históricos", retroResume: "Reanudar informes históricos", retroWorking: "Procesando informes históricos", retroPaused: "Pausado: el proveedor no está disponible. El progreso está guardado; pulse reanudar.", retroFailed: "Terminado con fallos o datos ausentes", retroDone: "Informes históricos terminados", retroBackup: "Copia de seguridad creada antes de gen..."
    },
};
Object.assign(ATLAS_TEXT["pt-BR"], { moreContextTitle: "A comissão pediu mais contexto", moreContextHelp: "Responda apenas o que souber. Sua resposta será enviada separada das estatísticas importadas.", yourContext: "Sua resposta", sendContext: "Enviar contexto à comissão", contextSent: "Contexto enviado ao Ollama; atualizando a análise…" });
Object.assign(ATLAS_TEXT["en-GB"], { moreContextTitle: "The commission needs more context", moreContextHelp: "Answer only what you know. Your response is sent separately from imported statistics.", yourContext: "Your answer", sendContext: "Send context to the commission", contextSent: "Context sent to Ollama; refreshing the analysis…" });
Object.assign(ATLAS_TEXT["es-ES"], { moreContextTitle: "La comisión necesita más contexto", moreContextHelp: "Responde solo lo que sepas. Tu respuesta se envía por separado de las estatísticas importadas.", yourContext: "Tu respuesta", sendContext: "Enviar contexto a la comisión", contextSent: "Contexto enviado a Ollama; atualizando el análisis…" });
function atlasLanguage() { const selected = String(state.status?.settings?.language || "pt-BR"); return ATLAS_TEXT[selected] ? selected : "pt-BR"; }
const CONTRACT_ROLE_UNSET_PT_BR = "a definir";
function contractSquadRoleText(rawRole, label) {
    return atlasLanguage() === "pt-BR" && (rawRole === -1 || rawRole === 0)
        ? CONTRACT_ROLE_UNSET_PT_BR : label;
}
Object.assign(ATLAS_TEXT["pt-BR"], {
    loanSummaryScope: "Totais de entrada/saída do clube; totais por origem do histórico global visível neste corte.",
    menuHome: "Início", menuMatches: "Partidas", menuSquad: "Elenco", menuPerformance: "Desempenho", menuSeason: "Temporada",
    menuData: "Dados", menuHistory: "Histórico", menuAcademy: "Base", menuMovements: "Movimentações",
    menuCommission: "Comissão técnica", menuComparePlayers: "Comparar jogadores", menuToggle: "Menu", navSchedule: "Agenda",
    nextGame: "Próximo jogo", lastGame: "Última partida", noNextGame: "Sem jogo agendado neste corte",
    noLastGame: "Sem resultado neste corte", fullSeason: "Temporada até o corte",
    period: "Período", month: "Mês", monthReport: "Relatório do mês", observedPosition: "Posição observada",
    openFixture: "Abrir partida", fixtureStatus: "Situação", everyCompetition: "Todas as competições",
    navRotation: "Rotação", playerAnalysis: "Análise", playerDevelopment: "Evolução", playerAttributes: "Atributos",
    playerSeasonStats: "Estatísticas da temporada", playerContractHistory: "Contrato e histórico",
});
Object.assign(ATLAS_TEXT["en-GB"], {
    loanSummaryScope: "Incoming/outgoing totals cover your club; source totals cover the visible global history at this cutoff.",
    menuHome: "Home", menuMatches: "Matches", menuSquad: "Squad", menuPerformance: "Performance", menuSeason: "Season",
    menuData: "Data", menuHistory: "History", menuAcademy: "Academy", menuMovements: "Transfers",
    menuCommission: "Technical staff", menuComparePlayers: "Compare players", menuToggle: "Menu",
    nextGame: "Next match", lastGame: "Last match", noNextGame: "No match scheduled at this cutoff",
    noLastGame: "No result at this cutoff", fullSeason: "Season to cutoff",
    period: "Period", month: "Month", monthReport: "Monthly report", observedPosition: "Observed position",
    openFixture: "Open match", fixtureStatus: "Status", everyCompetition: "All competitions",
    navRotation: "Rotation", playerAnalysis: "Analysis", playerDevelopment: "Development", playerAttributes: "Attributes",
    playerSeasonStats: "Season statistics", playerContractHistory: "Contract and history",
});
Object.assign(ATLAS_TEXT["es-ES"], {
    loanSummaryScope: "Totales de entradas/salidas del club; totales por origen del historial global visible en este corte.",
    menuHome: "Inicio", menuMatches: "Partidos", menuSquad: "Plantilla", menuPerformance: "Rendimiento", menuSeason: "Temporada",
    menuData: "Datos", menuHistory: "Historial", menuAcademy: "Cantera", menuMovements: "Traspasos",
    menuCommission: "Cuerpo técnico", menuComparePlayers: "Comparar jugadores", menuToggle: "Menú",
    nextGame: "Próximo partido", lastGame: "Último partido", noNextGame: "Sin próximo partido en este corte",
    noLastGame: "Sin resultados en este corte", fullSeason: "Temporada hasta el corte",
    period: "Periodo", month: "Mes", monthReport: "Informe del mes", observedPosition: "Posición observada",
    openFixture: "Abrir partido", fixtureStatus: "Estado", everyCompetition: "Todas las competiciones",
    navRotation: "Rotación", playerAnalysis: "Análisis", playerDevelopment: "Evolución", playerAttributes: "Atributos",
    playerSeasonStats: "Estadísticas de temporada", playerContractHistory: "Contrato e historial",
});
function tr(key) { return ATLAS_TEXT[atlasLanguage()][key] || ATLAS_TEXT["en-GB"][key] || key; }
function applyAtlasLanguage() {
    const language = atlasLanguage();
    document.documentElement.lang = language;
    $$("[data-nav-key]").forEach(item => {
        if (item.dataset.navKey)
            item.textContent = tr(item.dataset.navKey);
    });
    const [back, forward] = language === "en-GB" ? ["Back", "Forward"]
        : language === "es-ES" ? ["Atrás", "Adelante"] : ["Voltar", "Avançar"];
    for (const [selector, label] of [["#backButton", back], ["#forwardButton", forward]]) {
        const button = $(selector);
        button.title = label;
        button.setAttribute("aria-label", label);
    }
    const menu = $("#mobileNavButton");
    if (menu) {
        menu.title = tr("menuToggle");
        menu.setAttribute("aria-label", tr("menuToggle"));
    }
}
function esc(value) { return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;"); }
function num(value, digits = 0) { if (value == null || value === "")
    return "–"; const n = Number(value); return Number.isFinite(n) ? new Intl.NumberFormat(atlasLanguage(), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n) : "–"; }
function rawNumber(value) { const n = Number(value); return Number.isFinite(n) ? String(n) : ""; }
function sportReportOutput(mode, fixtureId, playerId) {
    const slot = `sport-${mode}-${fixtureId || 0}-${playerId || 0}`;
    return `<div data-report-slot="${slot}" data-commission-report-output class="commission-report-output" aria-live="polite"></div>`;
}
function sportReportControl(mode, snapshotId, fixtureId, playerId, buttonOnly = false) {
    const slot = `sport-${mode}-${fixtureId || 0}-${playerId || 0}`;
    const label = mode === "next_match" ? lineupLabels().review : tr(mode === "match_player" ? "readAppearance" : mode === "match" ? "readMatch" : "readPlayer");
    return `<button class="button" data-commission-report data-sport-reading data-report-target="${slot}" data-mode="${mode}"
        data-snapshot-id="${snapshotId}" ${fixtureId ? `data-fixture-id="${fixtureId}"` : ""}
        ${playerId ? `data-player-ea-id="${playerId}"` : ""}>${esc(label)}</button>
        ${buttonOnly ? "" : sportReportOutput(mode, fixtureId, playerId)}`;
}
function rawId(value) { const n = Number(value); return Number.isSafeInteger(n) && n > 0 ? String(n) : ""; }
function compact(value) { const n = Number(value); return Number.isFinite(n) ? new Intl.NumberFormat(atlasLanguage(), { notation: "compact", maximumFractionDigits: 1 }).format(n) : "–"; }
function money(value) {
    const n = Number(value);
    if (!Number.isFinite(n))
        return "–";
    if (Math.abs(n) >= 1e6)
        return `€${num(n / 1e6, 1)}m`;
    if (Math.abs(n) >= 1e3)
        return `€${num(n / 1e3, 0)}k`;
    return `€${num(n)}`;
}
function financialHint(financial, kind) {
    const item = kind === "market" ? financial?.market_value : financial?.weekly_wage;
    if (!item)
        return "";
    const parts = [];
    if (item.label)
        parts.push(String(item.label));
    if (item.profitability_value_source === "observed")
        parts.push(`Profitability ${item.profitability_value}: observed`);
    if (item.profitability_value_source === "inferred_from_later_snapshot")
        parts.push(`Profitability ${item.profitability_value}: inferred from a later snapshot`);
    if (item.warning)
        parts.push(String(item.warning));
    if (item.profile_id)
        parts.push(`Profile ${item.profile_id}`);
    return esc(parts.join(" · "));
}
function dateText(value) {
    if (!value)
        return "–";
    const d = new Date(`${value}T12:00:00`);
    return Number.isNaN(d.getTime()) ? esc(value) : new Intl.DateTimeFormat(atlasLanguage()).format(d);
}
function calendarDate(value) {
    return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
        ? timestampDate(`${value}T12:00:00Z`) : null;
}
function timestampDate(value) {
    const raw = String(value ?? "").trim();
    const parts = raw.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$/);
    if (!parts)
        return null;
    const [year, month, day, hour, minute, second] = parts.slice(1, 7).map(Number);
    const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
    const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (year < 1 || month < 1 || month > 12 || day < 1 || day > days[month - 1]
        || hour > 23 || minute > 59 || second > 59)
        return null;
    const parsed = new Date(raw);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
}
function dateTimeText(value) {
    const raw = String(value ?? "").trim(), date = timestampDate(raw);
    if (!date)
        return raw ? esc(raw) : "–";
    return new Intl.DateTimeFormat(atlasLanguage(), { year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZoneName: "short" }).format(date);
}
function dateTimeCell(value) {
    const raw = String(value ?? "").trim(), date = timestampDate(raw);
    return date ? `<td data-sort="${date.getTime()}"><time datetime="${esc(raw)}" title="${esc(raw)}">${dateTimeText(raw)}</time></td>`
        : `<td>${dateTimeText(raw)}</td>`;
}
function timeText(v) { return v ? String(v).slice(0, 5) : ""; }
function initials(value) { const p = String(value || "AT").trim().split(/\s+/).filter(Boolean); return p.length > 1 ? `${p[0]?.[0] || ""}${p.at(-1)?.[0] || ""}`.toUpperCase() : (p[0] || "AT").slice(0, 2).toUpperCase(); }
const positionAliases = {
    TW: "GK", TORWART: "GK", LIB: "SW", LIBERO: "SW", RAV: "RWB", RV: "RB", RIV: "RCB", IV: "CB", LIV: "LCB", LV: "LB", LAV: "LWB",
    ZDM: "CDM", RZM: "RCM", ZM: "CM", LZM: "LCM", ROM: "RAM", ZOM: "CAM", LOM: "LAM", HS: "CF", MS: "CF", LST: "LS", RST: "RS"
};
const positionById = { 0: "GK", 1: "SW", 2: "RWB", 3: "RB", 4: "RCB", 5: "CB", 6: "LCB", 7: "LB", 8: "LWB", 9: "RDM", 10: "CDM", 11: "LDM", 12: "RM", 13: "RCM", 14: "CM", 15: "LCM", 16: "LM", 17: "RAM", 18: "CAM", 19: "LAM", 20: "RF", 21: "CF", 22: "LF", 23: "RW", 24: "RS", 25: "ST", 26: "LS", 27: "LW" };
function positionFamilyText(family) {
    const labels = {
        goalkeeper: ["Goleiro", "Goalkeeper", "Portero"],
        centre_back: ["Zagueiro", "Centre-back", "Central"],
        fullback: ["Lateral", "Fullback", "Lateral"],
        defensive_midfield: ["Volante", "Defensive midfield", "Mediocentro defensivo"],
        central_midfield: ["Meia central", "Central midfield", "Mediocentro"],
        attacking_midfield: ["Meia ofensivo", "Attacking midfield", "Mediapunta"],
        right_wing: ["Ponta pela direita", "Right wing", "Extremo derecho"],
        left_wing: ["Ponta pela esquerda", "Left wing", "Extremo izquierdo"],
        striker: ["Centroavante", "Striker", "Delantero centro"],
        unknown: ["Posição desconhecida", "Unknown position", "Posición desconocida"],
    };
    return (labels[family || "unknown"] || labels.unknown)[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function canonicalPosition(value, explicitId = null) {
    const raw = String(value || "").trim().toUpperCase();
    const hasExplicitId = explicitId !== null && explicitId !== undefined && String(explicitId).trim() !== "";
    const id = hasExplicitId ? Number(explicitId) : Number.NaN;
    return positionAliases[raw] || raw || (Number.isInteger(id) ? positionById[id] : "");
}
function pos(v) { return canonicalPosition(v) || "–"; }
function observedPositionOf(p) {
    const source = String(p?.actual_position_source || "");
    const position = String(p?.actual_position || "").trim();
    if (!position)
        return null;
    return (source === "career_playermatchratinghistory_position" || source === "career_playerlastmatchhistory_latest_match") ? position : null;
}
function positionClass(v) { const value = canonicalPosition(v); if (value === "GK")
    return "pos-gk"; if (["SW", "RWB", "RB", "RCB", "CB", "LCB", "LB", "LWB"].includes(value))
    return "pos-def"; if (["RDM", "CDM", "LDM", "RM", "RCM", "CM", "LCM", "LM", "RAM", "CAM", "LAM"].includes(value))
    return "pos-mid"; return "pos-att"; }
function positionOrder(value, explicitId = null) {
    const rank = {
        GK: 0, SW: 5,
        RWB: 10, RB: 11, RCB: 20, CB: 21, LCB: 22, LB: 30, LWB: 31,
        RDM: 40, CDM: 41, LDM: 42, RCM: 50, CM: 51, LCM: 52,
        RAM: 60, CAM: 61, LAM: 62, RM: 70, RF: 71, RW: 72, LM: 80, LF: 81, LW: 82,
        CF: 90, RS: 100, ST: 101, LS: 102
    };
    const canonical = canonicalPosition(value, explicitId);
    return rank[canonical] ?? 999;
}
function overallClass(v) { const n = Number(v); return n >= 75 ? "overall-high" : n >= 68 ? "overall-mid" : "overall-low"; }
function resultCode(v) { const s = String(v || "").toUpperCase(); return s.startsWith("W") ? "W" : s.startsWith("D") ? "D" : s.startsWith("L") ? "L" : "–"; }
function resultPill(v) { const c = resultCode(v); return `<span class="result-pill ${c}">${c}</span>`; }
function fixtureScoreValue(value) {
    if (typeof value === "string") {
        if (!/^[+-]?\d+(?:\.0*)?$/.test(value.trim()))
            return null;
    }
    else if (typeof value !== "number")
        return null;
    const number = Number(value);
    return Number.isSafeInteger(number) && number >= 0 ? number : null;
}
function fixtureResult(fixture) {
    const completed = [1, true, "1"].includes(fixture?.is_completed);
    const pending = [0, false, "0"].includes(fixture?.is_completed);
    const home = completed ? fixtureScoreValue(fixture?.home_score) : null;
    const away = completed ? fixtureScoreValue(fixture?.away_score) : null;
    return { completed, pending, home, away, validScore: home != null && away != null };
}
function fixtureScoreText(fixture, separator = " : ", pending = "–") {
    const result = fixtureResult(fixture);
    return result.completed ? `${num(result.home)}${separator}${num(result.away)}` : pending;
}
function boolText(v) { return Number(v) === 1 ? "Yes" : Number(v) === 0 ? "No" : "–"; }
function entityMark(name, kind = "club") { return `<span class="entity-mark ${kind}">${esc(initials(name))}</span>`; }
function mediaImg(asset, alt, cls = "media-image", thumb = true) {
    if (!asset)
        return "";
    const url = thumb ? (asset.thumbUrl || asset.url) : asset.url;
    return url ? `<img class="${esc(cls)}" src="${esc(url)}" alt="${esc(alt || "")}" loading="lazy">` : "";
}
function playerPortrait(media, name, cls = "player-portrait") {
    const portrait = media?.portrait;
    return portrait ? mediaImg(portrait, name, cls, cls !== "player-portrait-large") : `<span class="generated-avatar ${esc(cls)}" style="--seed:${Number(media?.placeholderSeed || 0) % 360}">${esc(initials(name))}</span>`;
}
function identityLogo(identity, name, cls = "identity-logo") {
    return identity?.logo ? mediaImg(identity.logo, name, cls) : `<span class="identity-fallback ${esc(cls)}">${esc(initials(name))}</span>`;
}
function trophyImage(identity, name, cls = "trophy-image") { return identity?.trophy ? mediaImg(identity.trophy, name, cls) : ""; }
function identityStyle(identity) { const colors = identity?.colors || []; return colors.length ? `style="--club-primary:${esc(colors[0])};--club-secondary:${esc(colors[1] || colors[0])};--club-accent:${esc(colors[2] || colors[1] || colors[0])}"` : ""; }
function kitCard(kit) { const image = kit.image ? mediaImg(kit.image, kit.label, "kit-image", false) : `<span class="kit-placeholder" style="--kit-1:${esc(kit.colors?.[0] || "#d7e1ec")};--kit-2:${esc(kit.colors?.[1] || "#233b57")}"></span>`; return `<div class="kit-card">${image}<strong>${esc(kit.label)}</strong><small>${kit.image?.season_start ? `Season ${kit.image.season_start}/${String(kit.image.season_start + 1).slice(-2)}` : kit.image?.usedFallback ? "Default kit" : "Reference colours"}</small></div>`; }
function playerLink(id, name) { return `<button class="entity-link" data-player="${Number(id)}">${esc(name || `Player ${id}`)}</button>`; }
function clubLink(id, name) { return `<button class="entity-link" data-club="${Number(id)}">${esc(name || `Club ${id}`)}</button>`; }
function competitionLink(id, name) { return `<button class="entity-link" data-competition="${Number(id)}">${esc(name || `Competition ${id}`)}</button>`; }
function matchLink(id, label = "Open match", observationSnapshotId) {
    const observation = observationSnapshotId == null ? "" : ` data-observation-snapshot="${Number(observationSnapshotId)}"`;
    return `<button class="entity-link" data-match="${Number(id)}"${observation}>${esc(label)}</button>`;
}
function positionBadge(v) { return `<span class="position-badge ${positionClass(v)}">${esc(pos(v))}</span>`; }
function overallBadge(v) { return `<span class="overall-badge ${overallClass(v)}">${num(v)}</span>`; }
function potentialRangeBadge(low, high) {
    const lo = Number(low), hi = Number(high);
    if (!Number.isFinite(lo) && !Number.isFinite(hi))
        return "–";
    const a = Number.isFinite(lo) ? lo : hi, b = Number.isFinite(hi) ? hi : lo;
    if (a === b)
        return `<span class="potential-range single">${overallBadge(a)}</span>`;
    return `<span class="potential-range">${overallBadge(a)}<span class="range-separator">–</span>${overallBadge(b)}</span>`;
}
function nationalityFlag(nationality, cls = "nationality-flag") {
    if (!nationality)
        return "";
    const isSmall = String(cls || "").includes("small");
    const frameClass = `nationality-flag-frame${isSmall ? " small" : ""}`;
    const visual = nationality.flagUrl
        ? `<span class="${frameClass}"><img class="${esc(cls)}" src="${esc(nationality.flagUrl)}" alt="${esc(nationality.name || "Nationality")}" loading="lazy"></span>`
        : `<span class="${frameClass}"><span class="flag-fallback ${esc(cls)}">${esc((nationality.isoCode || nationality.flagCode || "–").slice(0, 3))}</span></span>`;
    return `<span class="nationality-chip">${visual}<span>${esc(nationality.name || "Unknown")}</span></span>`;
}
function statusBadge(text, cls = "") { return `<span class="status-badge ${cls}">${esc(text)}</span>`; }
function pageHead(title, subtitle, actions = "") { return `<div class="page-head"><div class="page-head-copy"><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div><div class="page-actions">${actions}</div></div>`; }
function metric(label, value, note = "", cls = "") { return `<div class="card metric-card"><span class="metric-label">${esc(label)}</span><strong class="metric-value ${cls}">${value}</strong><small class="metric-note">${esc(note)}</small></div>`; }
function emptyState(title, text, action = "") { return `<div class="card empty"><div><div class="empty-icon" data-icon="empty"></div><h2>${esc(title)}</h2><p>${esc(text)}</p>${action}</div></div>`; }
function errorState(title, text) { return `<div class="content-inner">${pageHead(title, "Loading error")}<div class="card empty error-card"><div><h2>${esc(title)}</h2><p>${esc(text)}</p></div></div></div>`; }
function card(title, body, extra = "") { return `<section class="card"><header class="card-header"><div><h2>${esc(title)}</h2>${extra}</div></header><div class="card-body">${body}</div></section>`; }
let tableSequence = 0;
function table(headers, rows, classes = "") { const tableId = `atlas-table-${++tableSequence}`; const body = Array.isArray(rows) ? rows.join("") : typeof rows === "string" ? rows : ""; return `<div class="table-wrap"><table id="${tableId}" class="data-table sortable-table ${classes}"><thead><tr>${headers.map((h, index) => `<th class="${h.cls || ""}" data-column="${index}" data-sortable="${h.sortable === false || !h.label ? "0" : "1"}">${h.sortable === false || !h.label ? esc(h.label) : `<button class="sort-button" type="button">${esc(h.label)}<span class="sort-indicator">↕</span></button>`}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`; }
function parseSortValue(cell) {
    const explicit = cell.dataset.sort;
    if (explicit !== undefined) {
        const numeric = Number(explicit);
        return explicit !== "" && Number.isFinite(numeric) ? { type: "number", value: numeric } : { type: "text", value: explicit };
    }
    const raw = (cell.textContent || "").trim();
    if (!raw || raw === "–" || raw === "Not recorded")
        return { type: "empty", value: null };
    const dateMatch = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (dateMatch)
        return { type: "number", value: Number(`${dateMatch[3]}${dateMatch[2].padStart(2, "0")}${dateMatch[1].padStart(2, "0")}`) };
    const moneyMatch = raw.replaceAll(",", "").match(/^€?([+-]?[\d.]+)\s*([mk])?$/i);
    if (moneyMatch) {
        let value = Number(moneyMatch[1]);
        if (/m/i.test(moneyMatch[2] || ""))
            value *= 1e6;
        if (/k/i.test(moneyMatch[2] || ""))
            value *= 1e3;
        return { type: "number", value };
    }
    const normalized = raw.replace(/^#/, "").replace(/\s*(months|apps|matches|G|A)$/i, "").replaceAll(",", "");
    if (/^[+-]?\d+(?:\.\d+)?$/.test(normalized))
        return { type: "number", value: Number(normalized) };
    return { type: "text", value: raw.toLocaleLowerCase("en-GB") };
}
function bindSortableTables(root = content) {
    $$("table.sortable-table", root).forEach((tableEl) => {
        const tbody = $("tbody", tableEl);
        if (!tbody)
            return;
        const original = [...tbody.rows];
        original.forEach((row, index) => row.dataset.originalIndex = String(index));
        $$("th[data-sortable='1']", tableEl).forEach((th) => {
            th.onclick = () => {
                const column = Number(th.dataset.column);
                const previousColumn = Number(tableEl.dataset.sortColumn ?? -1);
                const previousDirection = tableEl.dataset.sortDirection || "none";
                let direction = previousColumn !== column ? "asc" : previousDirection === "asc" ? "desc" : previousDirection === "desc" ? "none" : "asc";
                tableEl.dataset.sortColumn = String(column);
                tableEl.dataset.sortDirection = direction;
                $$("th", tableEl).forEach((header) => {
                    header.classList.remove("sort-asc", "sort-desc");
                    const indicator = $(".sort-indicator", header);
                    if (indicator)
                        indicator.textContent = "↕";
                });
                if (direction === "none") {
                    original.sort((a, b) => Number(a.dataset.originalIndex) - Number(b.dataset.originalIndex)).forEach((row) => tbody.appendChild(row));
                    return;
                }
                th.classList.add(direction === "asc" ? "sort-asc" : "sort-desc");
                const indicator = $(".sort-indicator", th);
                if (indicator)
                    indicator.textContent = direction === "asc" ? "↑" : "↓";
                const rows = [...tbody.rows];
                rows.sort((a, b) => {
                    const av = parseSortValue(a.cells[column]);
                    const bv = parseSortValue(b.cells[column]);
                    if (av.type === "empty" && bv.type === "empty")
                        return 0;
                    if (av.type === "empty")
                        return 1;
                    if (bv.type === "empty")
                        return -1;
                    let res = 0;
                    if (av.type === "number" && bv.type === "number") {
                        res = Number(av.value) - Number(bv.value);
                    }
                    else {
                        res = String(av.value).localeCompare(String(bv.value), "en", { numeric: true, sensitivity: "base" });
                    }
                    return direction === "asc" ? res : -res;
                });
                rows.forEach((row) => tbody.appendChild(row));
            };
        });
    });
}
function ratingValue(value, average = false) {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0)
        return "–";
    if (average)
        return num(n, 2);
    return Number.isInteger(n) ? num(n, 0) : num(n, 1);
}
function delta(v) { if (v == null || v === "")
    return '<span class="delta muted">–</span>'; const n = Number(v); return Number.isFinite(n) ? `<span class="delta ${n > 0 ? "pos positive" : n < 0 ? "negative" : "muted"}">${num(n)}</span>` : '<span class="delta muted">–</span>'; }
function matchEvidenceMarkup(evidence) {
    if (!evidence)
        return "";
    const states = { complete: "Complete", partial: "Partial", unlinked: "Unlinked", absent: "Absent" };
    const source = evidence.source || {};
    const decimalIndicators = new Set(["npk_expected_goals", "expected_goals_derived", "expected_assists"]);
    const careerFileLabel = { "pt-BR": "Arquivo da carreira", "es-ES": "Archivo de la carrera", "en-GB": "Career file" }[atlasLanguage()];
    const rows = (evidence.teams || []).flatMap((team) => (team.indicators || []).map((indicator) => {
        const originLabel = indicator.origin === "derived" ? "Derived"
            : indicator.source?.kind === "fc26_save_mxif" ? careerFileLabel : "FC26";
        return `<tr><td>${team.teamIndex === 0 ? "Home" : "Away"}</td><td>${esc(indicator.label)}</td><td class="num">${indicator.value == null ? "–" : num(indicator.value, decimalIndicators.has(indicator.key) ? 3 : 0)}</td><td>${esc(indicator.unit)}</td><td>${indicator.state === "available" ? statusBadge(originLabel, indicator.origin === "derived" ? "blue" : "good") : statusBadge("Absent", "warn")}</td><td><small>${esc(indicator.reason || indicator.formula || "")}</small></td></tr>`;
    }));
    const positions = evidence.positions || [];
    const observed = positions.filter((position) => position.state === "observed").length;
    return `<div class="data-note">MatchStats: ${statusBadge(states[evidence.state] || evidence.state, evidence.state === "complete" ? "good" : "warn")} · career ${num(evidence.careerId)} · snapshot ${num(evidence.snapshotId)} · fixture ${num(evidence.fixtureId)} · contract ${esc(evidence.version)} · source snapshot ${source.sourceSnapshotId == null ? "–" : num(source.sourceSnapshotId)} · export ${source.exportId == null ? "–" : num(source.exportId)}${evidence.reason ? ` · ${esc(evidence.reason)}` : ""}</div>${rows.length ? table([{ label: "Side" }, { label: "Indicator" }, { label: "Value", cls: "num" }, { label: "Unit" }, { label: "Origin" }, { label: "Method / absence" }], rows) : ""}${positions.length ? `<p class="data-note">Observed match positions: ${num(observed)} / ${num(positions.length)}. Natural position is kept separate; ${num(positions.filter((position) => position.backfilledFromEarlierSnapshot).length)} positions came from an earlier eligible snapshot.</p>` : ""}`;
}
function clearApiCache() {
    apiCache.clear();
    pendingApiReads.clear();
}
function cacheableApiPath(path, options) {
    const method = String(options?.method || "GET").toUpperCase();
    if (method !== "GET")
        return false;
    return /^\/api\/snapshots\/\d+\/(competitions\/\d+|world-leagues\/\d+|players\/\d+|clubs\/\d+|matches(?:\/\d+)?)$/.test(path);
}
async function api(path, options) {
    const cacheable = cacheableApiPath(path, options);
    const cached = cacheable ? apiCache.get(path) : null;
    if (cached && Date.now() - cached.time < 300000) {
        const measured = performanceCollector()?.request(path, "memory");
        if (!measured)
            return cached.value;
        try {
            const value = await cached.value;
            measured();
            return value;
        }
        catch (error) {
            measured(undefined, undefined, true);
            throw error;
        }
    }
    const sharePending = !options && (/^\/api\/careers\/\d+\/(?:analysis(?:\/rotation)?|commission\/report-cache)\?/.test(path)
        || /^\/api\/snapshots\/\d+\/squad(?:\?view=roster)?$/.test(path));
    const pending = sharePending ? pendingApiReads.get(path) : undefined;
    if (pending) {
        const measured = performanceCollector()?.request(path, "inflight");
        if (!measured)
            return pending;
        try {
            const value = await pending;
            measured();
            return value;
        }
        catch (error) {
            measured(undefined, undefined, true);
            throw error;
        }
    }
    const request = (async () => {
        const measured = String(options?.method || "GET").toUpperCase() === "GET"
            ? performanceCollector()?.request(path, "network") : undefined;
        let status, bytes, failed = false;
        try {
            const r = await fetch(path, { headers: { "Content-Type": "application/json", ...(options?.headers || {}) }, ...options });
            status = r.status;
            const length = r.headers?.get("Content-Length");
            if (length !== null && length !== undefined)
                bytes = Number(length);
            const p = await r.json().catch(() => ({}));
            if (!r.ok)
                throw new Error(p.error || `HTTP ${r.status}`);
            return p;
        }
        catch (error) {
            failed = true;
            throw error;
        }
        finally {
            measured?.(status, bytes, failed);
        }
    })();
    if (cacheable)
        apiCache.set(path, { time: Date.now(), value: request });
    if (sharePending)
        pendingApiReads.set(path, request);
    try {
        return await request;
    }
    catch (error) {
        if (cacheable && apiCache.get(path)?.value === request)
            apiCache.delete(path);
        throw error;
    }
    finally {
        if (sharePending && pendingApiReads.get(path) === request)
            pendingApiReads.delete(path);
    }
}
function setLLMProvider(provider) {
    state.llmProvider = provider;
}
function loadLLMConfig() {
}
function worldLabels() {
    const labels = {
        "pt-BR": {
            league: "Liga", leagueId: "ID da liga", clubs: "Clubes", rounds: "Rodadas", progress: "Progresso", matches: "Jogos por clube",
            season: "Temporada", table: "Classificação", home: "Tabela em casa", away: "Tabela fora", club: "Clube", played: "J", wins: "V", draws: "E", losses: "D", goals: "Gols", gd: "SG", points: "Pts",
            all: "Todas as competições", participants: "Clubes registrados na tabela", scorers: "Artilheiros", assists: "Assistências", ratings: "Maiores notas", minimum: "Amostra mínima de jogos com nota", logo: "Logo da competição atribuído", noLogo: "Logo indisponível",
            captured: "Tabela capturada FC26", estimated: "Tabela estimada Atlas", unknown: "Origem da tabela indisponível",
            capturedDate: "Data da tabela capturada", estimatedDate: "Estado da estimativa em", recordedDate: "Data registrada", noDate: "Data de atualização indisponível",
            capturedHint: "Tabela capturada do FC26. As listas individuais identificam dados capturados e estimativas Atlas por clube.",
            partialHint: "Este corte contém apenas posição, pontos e jogos da tabela FC26; os demais totais estão indisponíveis.",
            estimatedHint: "Tabela estimada pelo Atlas, atualizada aos sábados. Não representa partidas individuais capturadas.",
            unknownHint: "A origem da tabela não está disponível neste corte.",
            ambiguous: "Estatísticas individuais indisponíveis: a competição capturada está ambígua.", unavailable: "Estatísticas individuais indisponíveis neste corte.",
            empty: "Sem estatísticas elegíveis para esta lista.", noTable: "Tabela indisponível para esta liga no corte selecionado.",
        },
        "en-GB": {
            league: "League", leagueId: "League ID", clubs: "Clubs", rounds: "Rounds", progress: "Progress", matches: "Matches per team",
            season: "Season", table: "League table", home: "Home table", away: "Away table", club: "Club", played: "P", wins: "W", draws: "D", losses: "L", goals: "Goals", gd: "GD", points: "Pts",
            all: "All competitions", participants: "Clubs recorded in the table", scorers: "Top scorers", assists: "Top assists", ratings: "Top ratings", minimum: "Minimum rated appearances", logo: "Competition logo assigned", noLogo: "No logo found",
            captured: "Captured FC26 table", estimated: "Atlas estimated table", unknown: "Table source unavailable",
            capturedDate: "Captured table date", estimatedDate: "Estimated state as of", recordedDate: "Recorded date", noDate: "Update date unavailable",
            capturedHint: "Table captured from FC26. Individual lists identify captured data and Atlas estimates by club.",
            partialHint: "This snapshot contains only FC26 position, points and matches; the other totals are unavailable.",
            estimatedHint: "Atlas estimated table, updated on Saturdays. It does not represent captured individual matches.",
            unknownHint: "The table source is unavailable at this cutoff.",
            ambiguous: "Player statistics unavailable: the captured competition is ambiguous.", unavailable: "Player statistics unavailable at this cutoff.",
            empty: "No eligible statistics for this list.", noTable: "No table is available for this league at the selected cutoff.",
        },
        "es-ES": {
            league: "Liga", leagueId: "ID de liga", clubs: "Clubes", rounds: "Jornadas", progress: "Progreso", matches: "Partidos por club",
            season: "Temporada", table: "Clasificación", home: "Tabla en casa", away: "Tabla fuera", club: "Club", played: "PJ", wins: "G", draws: "E", losses: "P", goals: "Goles", gd: "DG", points: "Pts",
            all: "Todas las competiciones", participants: "Clubes registrados en la tabla", scorers: "Goleadores", assists: "Asistencias", ratings: "Mejores notas", minimum: "Muestra mínima de partidos con nota", logo: "Logo de la competición asignado", noLogo: "Logo no disponible",
            captured: "Tabla capturada FC26", estimated: "Tabla estimada Atlas", unknown: "Origen de la tabla no disponible",
            capturedDate: "Fecha de la tabla capturada", estimatedDate: "Estado de la estimación al", recordedDate: "Fecha registrada", noDate: "Fecha de actualización no disponible",
            capturedHint: "Tabla capturada de FC26. Las listas individuales identifican datos capturados y estimaciones Atlas por club.",
            partialHint: "Este corte contiene solo posición, puntos y partidos de FC26; los demás totales no están disponibles.",
            estimatedHint: "Tabla estimada por Atlas, actualizada los sábados. No representa partidos individuales capturados.",
            unknownHint: "El origen de la tabla no está disponible en este corte.",
            ambiguous: "Estadísticas individuales no disponibles: la competición capturada es ambigua.", unavailable: "Estadísticas individuales no disponibles en este corte.",
            empty: "Sin estadísticas elegibles para esta lista.", noTable: "Tabla no disponible para esta liga en el corte seleccionado.",
        },
    };
    return labels[atlasLanguage()] || labels["en-GB"];
}
function worldCount(value) {
    if ((typeof value !== "number" && typeof value !== "string") || String(value).trim() === "")
        return null;
    const number = Number(value);
    return Number.isSafeInteger(number) && number >= 0 ? number : null;
}
function worldProgress(value) {
    if ((typeof value !== "number" && typeof value !== "string") || String(value).trim() === "")
        return "–";
    const number = Number(value);
    return Number.isFinite(number) && number >= 0 && number <= 1 ? `${num(number * 100)} %` : "–";
}
function worldDate(value) {
    const date = calendarDate(value);
    return date ? new Intl.DateTimeFormat(atlasLanguage(), { timeZone: "UTC" }).format(date) : "–";
}
function worldPresentation(data, calendar = data) {
    const t = worldLabels(), captured = data.tableSource === "fc_aggregate", estimated = data.tableSource === "atlas_simulation";
    const partial = (data.items || []).some((row) => row.aggregate_only === true);
    const unavailable = data.playerStatisticsStatus != null && data.playerStatisticsStatus !== "ready";
    const playerNotice = data.playerStatisticsStatus === "unavailable_competition_ambiguity" ? t.ambiguous : unavailable ? t.unavailable : "";
    const source = captured ? t.captured : estimated ? t.estimated : String(data.tableSourceLabel || t.unknown);
    const date = worldDate(calendar.lastUpdateDate);
    return { t, captured, estimated, unavailable, playerNotice, source, tone: captured ? "good" : estimated ? "blue" : "",
        rounds: `${num(worldCount(calendar.completedRounds))} / ${num(worldCount(calendar.totalRounds))}`,
        progress: worldProgress(calendar.progress), season: `${worldDate(calendar.seasonStart)}–${worldDate(calendar.seasonEnd)}`,
        update: date === "–" ? t.noDate : `${captured ? t.capturedDate : estimated ? t.estimatedDate : t.recordedDate}: ${date}`,
        notice: captured ? (partial ? t.partialHint : t.capturedHint) : estimated ? t.estimatedHint : t.unknownHint };
}
function worldAdditionalNotice(data) {
    const raw = String(data.notice || "");
    if (!["fc_aggregate", "atlas_simulation"].includes(data.tableSource))
        return raw;
    const base = raw.replace(/ Player statistics are unavailable because the captured competition identity is ambiguous\.$/, "");
    const known = [
        "Overall, home and away tables come from FC26 leagueteamlinks. Atlas simulates only unexported player season statistics for this league and anchors goals and appearances to those team values.",
        "This older snapshot contains only position, points and matches from FC26. AutoCapture v1.6.1 or newer is required for complete W/D/L/GF/GA and home/away data.",
        "Atlas updates this table on Saturdays between late August and late May. No individual matches are claimed.",
    ];
    return known.includes(base) ? "" : raw;
}
function worldCompetitionCard(league) {
    const view = worldPresentation(league), t = view.t;
    return `<button class="competition-card card atlas-world-card" data-world-competition="${rawId(league.leagueEaId)}">
        <div class="competition-top">${identityLogo(league.identity, league.leagueName, "competition-logo-card")}<div><h3>${esc(league.leagueName)}</h3><p>${esc(t.leagueId)} ${num(league.leagueEaId)} · ${num(worldCount(league.teamCount))} ${esc(t.clubs)}</p></div></div>
        <div class="competition-format-line">${statusBadge(view.source, view.tone)}</div>
        <div class="competition-stats"><div><strong>${num(worldCount(league.matchesPlayed))}</strong><small>${esc(t.matches)}</small></div><div><strong>${view.rounds}</strong><small>${esc(t.rounds)}</small></div><div><strong>${view.progress}</strong><small>${esc(t.progress)}</small></div></div>
        <div class="data-note">${esc(t.season)} ${view.season} · ${esc(view.update)}</div>${view.playerNotice ? `<div class="data-note">${esc(view.playerNotice)}</div>` : ""}
    </button>`;
}
function setLoading() { content.innerHTML = `<div class="content-inner"><div class="grid metrics">${Array.from({ length: 5 }, () => '<div class="card metric-card skeleton"></div>').join("")}</div><div class="card skeleton" style="height:300px"></div></div>`; }
async function bootstrap() {
    const initialView = new URLSearchParams(location.search).get("view");
    window.addEventListener("unhandledrejection", event => {
        const reason = event.reason instanceof Error ? event.reason.message : String(event.reason || "Unknown error");
        console.error("Atlas action failed", event.reason);
        toast(`Action failed: ${reason}`);
        event.preventDefault();
    });
    applyIcons();
    bindShell();
    setLoading();
    try {
        state.status = await api("/api/status");
        const llmConfig = await api("/api/llm/config");
        if (llmConfig) {
            state.llmProvider = llmConfig.provider || "ollama";
        }
        applyAtlasLanguage();
        state.careers = await api("/api/careers");
        if (state.careers.length) {
            state.careerId = Number(state.careers[0].id);
            await loadSnapshots();
        }
        fillSelectors();
        updateSystemUi();
        if (initialView === "commission")
            state.analysisTab = "commission";
        navigate(initialView === "commission" || initialView === "intelligence" ? initialView : "overview", {}, true);
    }
    catch (e) {
        content.innerHTML = errorState("Application could not be loaded", e.message);
    }
    if (!new URLSearchParams(location.search).has("static"))
        setInterval(pollStatus, 5000);
}
let snapshotListRequest = 0;
async function loadSnapshots(preserve = false) {
    const request = ++snapshotListRequest;
    const careerId = state.careerId;
    if (!careerId) {
        state.snapshots = [];
        state.careerClock = null;
        state.snapshotId = null;
        return;
    }
    const old = state.snapshotId;
    const [snapshots, clock] = await Promise.all([
        api(`/api/careers/${careerId}/snapshots`),
        api(`/api/careers/${careerId}/clock?view=summary`),
    ]);
    if (request !== snapshotListRequest || careerId !== state.careerId)
        return;
    const selected = state.snapshotId;
    state.snapshots = snapshots;
    state.careerClock = clock;
    state.snapshotId = (preserve || selected !== old) && snapshots.some(s => Number(s.id) === selected)
        ? selected : (snapshots.length ? Number(snapshots[0].id) : null);
    state.compareFrom = state.snapshots.length > 1 ? Number(state.snapshots.at(-1)?.id) : state.snapshotId;
    state.compareTo = state.snapshotId;
}
function currentCareer() { return state.careers.find((c) => Number(c.id) === Number(state.careerId)); }
function currentSnapshot() { return state.snapshots.find((s) => Number(s.id) === Number(state.snapshotId)); }
function selectSnapshot(id) {
    const next = state.snapshots.find(s => Number(s.id) === id);
    if (!next)
        return;
    clearApiCache();
    if (currentSnapshot()?.season_index !== next.season_index) {
        state.analysisSeasonIndex = null;
        state.movementSeasonIndex = null;
    }
    state.snapshotId = id;
    state.compareTo = id;
    snapshotSelect.value = String(id);
    closeSearch();
    updateSystemUi();
    navigate(state.route, state.routeData, false);
}
let careerSelectionVersion = 0;
let loadingCareer = false;
async function selectCareer(id) {
    const selection = ++careerSelectionVersion;
    loadingCareer = true;
    clearApiCache();
    Object.assign(state, {
        careerId: id, snapshots: [], snapshotId: null, careerClock: null, history: [], historyIndex: -1,
        movementSeasonIndex: null,
        analysisSeasonIndex: null, recordsSeasonIndex: null,
        manualSeasonId: null, manualClubNameId: null, manualReportSeasonSelection: "", manualEditKind: null, manualEditId: null,
        clubTab: "overview", competitionListTab: "deeper",
    });
    closeSearch();
    fillSelectors();
    updateSystemUi();
    navigate("overview");
    try {
        await loadSnapshots();
    }
    catch (error) {
        if (selection === careerSelectionVersion) {
            loadingCareer = false;
            content.innerHTML = errorState("Career could not be loaded", error.message);
        }
        return;
    }
    if (selection !== careerSelectionVersion)
        return;
    loadingCareer = false;
    fillSelectors();
    updateSystemUi();
    renderBreadcrumbs();
    await render();
}
function fillSelectors() {
    careerSelect.innerHTML = state.careers.length ? state.careers.map((c) => `<option value="${c.id}">${esc(c.initial_team_name || c.display_name)}</option>`).join("") : '<option>No career</option>';
    if (state.careerId)
        careerSelect.value = String(state.careerId);
    snapshotSelect.innerHTML = state.snapshots.length ? state.snapshots.map((s) => {
        const isLiveSnapshot = Number(state.careerClock?.snapshotId) === Number(s.id);
        const liveDate = String(state.careerClock?.careerDate || s.career_date || "");
        const snapshotDate = String(s.career_date || "");
        const advanced = isLiveSnapshot && liveDate && snapshotDate && liveDate !== snapshotDate;
        const dateLabel = advanced ? `${dateText(liveDate)} · career date · data from ${dateText(snapshotDate)}` : dateText(snapshotDate);
        return `<option value="${s.id}">${dateLabel} · ${esc(s.season_label || "Unknown season")}${s.career_season_number ? ` · Career season ${num(s.career_season_number)}` : ""}${Number(s.same_day_sequence) > 1 ? ` · #${s.same_day_sequence}` : ""}</option>`;
    }).join("") : '<option>No snapshot</option>';
    if (state.snapshotId)
        snapshotSelect.value = String(state.snapshotId);
}
function updateSystemUi() {
    applyAtlasLanguage();
    const c = currentCareer(), s = currentSnapshot(), club = s?.managed_team_name || c?.initial_team_name || "No career", mark = initials(club);
    $("#careerMark").textContent = mark;
    $("#sidebarClubMark").textContent = mark;
    $("#sidebarClubName").textContent = club;
    if (s) {
        const isLiveSnapshot = Number(state.careerClock?.snapshotId) === Number(s.id);
        const liveDate = String(state.careerClock?.careerDate || s.career_date || "");
        const advanced = isLiveSnapshot && liveDate && liveDate !== String(s.career_date || "");
        $("#sidebarSnapshotText").textContent = advanced
            ? `${dateText(liveDate)} · ${esc(s.season_label || "Unknown season")}${s.career_season_number ? ` · C${num(s.career_season_number)}` : ""} · data from ${dateText(s.career_date)}`
            : `${dateText(s.career_date)} · ${esc(s.season_label || "Unknown season")}${s.career_season_number ? ` · C${num(s.career_season_number)}` : ""}`;
    }
    else {
        $("#sidebarSnapshotText").textContent = "Choose a snapshot";
    }
    $("#managerInitials").textContent = initials(c?.manager_name || c?.display_name || "AT");
    $("#versionText").textContent = `v${state.status?.version || "1.2.5"}`;
    $("#watcherText").textContent = state.status?.watcherActive ? "Watcher active" : "Watcher inactive";
    const workspace = state.status?.workspace || {}, workspaceBadge = $("#workspaceBadge");
    const isSandbox = Boolean(workspace.isSandbox || workspace.kind === "sandbox" || workspace.kind === "branch");
    const workspaceName = String(workspace.name || (isSandbox ? "Branch" : "Career"));
    workspaceBadge.textContent = isSandbox ? `BRANCH · ${workspaceName}` : workspaceName;
    workspaceBadge.title = `${isSandbox ? "Career Branch" : "Career Save"}: ${workspaceName} · click to manage`;
    workspaceBadge.classList.toggle("sandbox", isSandbox);
    workspaceBadge.classList.toggle("workspace-main", !isSandbox);
    document.body.classList.toggle("workspace-sandbox", isSandbox);
    const b = $("#readyBadge"), n = Number(state.status?.readyCount || 0);
    b.textContent = String(n);
    b.classList.toggle("hidden", n === 0);
    const clockNote = state.careerClock?.careerDate ? ` · career date ${dateText(state.careerClock.careerDate)}` : "";
    $("#pageStatus").innerHTML = state.status ? `<span class="pulse"></span>${num(state.status.snapshotCount)} Snapshot${Number(state.status.snapshotCount) === 1 ? "" : "s"}${clockNote}` : "";
}
let displayedHistoryEntry;
function rememberHistoryEntry(trigger) {
    const entry = state.history[state.historyIndex];
    if (!entry || entry !== displayedHistoryEntry)
        return;
    entry.scrollTop = content.scrollTop;
    entry.details = $$("details[data-history-detail][open]", content)
        .map(detail => detail.dataset.historyDetail);
    if (entry.route === "season-report") {
        entry.reportTab = state.seasonReportTab;
        entry.reportContext = temporalContext;
        entry.attributeReportContext = attributeReportContext;
    }
    if (entry.route === "results" || entry.route === "schedule")
        entry.matchCompetition = state.matchCompetition;
    if (entry.route === "chronology")
        entry.chronologyFilters = { query: state.chronologyQuery, type: state.chronologyType };
    if (entry.route === "match") {
        entry.performanceTeam = content.querySelector("[data-match-performance-team].active")?.dataset.matchPerformanceTeam;
    }
    if (trigger) {
        if (trigger.dataset.route) {
            entry.focus = `[data-route="${CSS.escape(trigger.dataset.route)}"]`;
            entry.focusIndex = Math.max(0, $$(entry.focus, content).indexOf(trigger));
        }
        for (const key of ["match", "player"]) {
            const id = trigger.dataset[key];
            if (!id || !/^\d+$/.test(id))
                continue;
            const panel = trigger.closest("[data-match-performance-panel]")?.dataset.matchPerformancePanel;
            const detail = trigger.closest("details[data-history-detail]")?.dataset.historyDetail;
            const scope = panel ? `[data-match-performance-panel="${CSS.escape(panel)}"] `
                : detail ? `[data-history-detail="${CSS.escape(detail)}"] ` : "";
            entry.focus = `${scope}[data-${key}="${id}"]`;
            entry.focusIndex = Math.max(0, $$(entry.focus, content).indexOf(trigger));
            break;
        }
    }
}
function restoreHistoryPosition(entry) {
    if (entry.performanceTeam) {
        content.querySelector(`[data-match-performance-team="${CSS.escape(entry.performanceTeam)}"]`)?.click();
    }
    if (entry.details) {
        for (const detail of $$("details[data-history-detail]", content)) {
            detail.open = entry.details.includes(detail.dataset.historyDetail);
        }
    }
    if (entry.focus) {
        const target = $$(entry.focus, content)[entry.focusIndex ?? 0];
        if (target && target.tabIndex < 0)
            target.tabIndex = -1;
        target?.focus({ preventScroll: true });
    }
    content.scrollTop = entry.scrollTop ?? 0;
}
function navigate(route, data = {}, push = true, trigger, sourceSnapshot) {
    if (push)
        rememberHistoryEntry(trigger);
    if (sourceSnapshot != null && sourceSnapshot !== state.snapshotId) {
        if (!state.snapshots.some(s => Number(s.id) === sourceSnapshot))
            return;
        state.snapshotId = state.compareTo = sourceSnapshot;
        state.analysisSeasonIndex = state.movementSeasonIndex = null;
        snapshotSelect.value = String(sourceSnapshot);
        updateSystemUi();
    }
    const entry = { route, data: { ...data }, careerId: state.careerId, snapshotId: state.snapshotId };
    if (push) {
        state.history = state.history.slice(0, state.historyIndex + 1);
        state.history.push(entry);
        state.historyIndex = state.history.length - 1;
    }
    else if (state.historyIndex >= 0) {
        state.history[state.historyIndex] = entry;
    }
    state.route = route;
    state.routeData = { ...data };
    if (route === "season-report" && (data.currentMonth || /^\d{4}-\d{2}$/.test(data.reportMonth || ""))) {
        const snapshot = currentSnapshot();
        if (snapshot) {
            const key = `${state.careerId}:${snapshot.id}`;
            const selection = { mode: "month", month: data.reportMonth || snapshot.career_date.slice(0, 7) };
            if (data.attributes) {
                state.seasonReportTab = "attributes";
                attributeReportContext = { key, selection, scope: "professional", search: "" };
            }
            else {
                state.seasonReportTab = "temporal";
                temporalContext = { key, selection, search: "" };
            }
        }
    }
    setActiveNav();
    renderBreadcrumbs();
    void render();
}
function goHistory(delta) {
    const next = state.historyIndex + delta;
    if (next < 0 || next >= state.history.length)
        return;
    const e = state.history[next];
    if (e.careerId !== state.careerId || (e.snapshotId != null && !state.snapshots.some(s => Number(s.id) === e.snapshotId)))
        return;
    rememberHistoryEntry();
    state.historyIndex = next;
    if (e.snapshotId != null && e.snapshotId !== state.snapshotId) {
        state.snapshotId = state.compareTo = e.snapshotId;
        state.analysisSeasonIndex = state.movementSeasonIndex = null;
        snapshotSelect.value = String(e.snapshotId);
        updateSystemUi();
    }
    if (e.reportTab) {
        state.seasonReportTab = e.reportTab;
        temporalContext = e.reportContext ?? null;
        attributeReportContext = e.attributeReportContext ?? null;
    }
    if (e.matchCompetition !== undefined)
        state.matchCompetition = e.matchCompetition;
    if (e.route === "chronology") {
        state.chronologyQuery = e.chronologyFilters?.query ?? "";
        state.chronologyType = e.chronologyFilters?.type ?? "all";
    }
    state.route = e.route;
    state.routeData = { ...(e.data || {}) };
    setActiveNav();
    renderBreadcrumbs();
    void render(true, e);
}
function setActiveNav() {
    const aliases = { player: "squad", club: "overview", match: "match-center", competition: "competitions", "world-competition": "competitions" };
    const active = aliases[state.route] || state.route;
    const buttons = $$("#mainNav button[data-route]");
    const current = buttons.find(button => button.classList.contains("nav-child") && button.dataset.route === active)
        || buttons.find(button => button.dataset.route === active);
    const currentGroup = current?.closest(".nav-group");
    $$(".nav-group").forEach(group => {
        const submenu = group.querySelector(".nav-submenu");
        if (submenu)
            submenu.hidden = group !== currentGroup;
    });
    if (current?.closest("#dataNavigation"))
        $("#dataNavigation").open = true;
    buttons.forEach(button => {
        const selected = button === current;
        const section = button.classList.contains("nav-primary") && button.parentElement === currentGroup;
        button.classList.toggle("active", selected);
        button.classList.toggle("nav-section-active", section);
        if (selected)
            button.setAttribute("aria-current", "page");
        else
            button.removeAttribute("aria-current");
    });
    $("#backButton").disabled = state.historyIndex <= 0;
    $("#forwardButton").disabled = state.historyIndex + 1 >= state.history.length;
}
function renderBreadcrumbs() { const labels = { overview: tr("crumbOverview"), "match-center": tr("crumbMatches"), schedule: tr("navSchedule"), results: tr("navResults"), match: tr("crumbMatch"), competitions: tr("navCompetitions"), competition: tr("navCompetitions"), "world-competition": tr("navCompetitions"), squad: tr("menuSquad"), "player-comparison": tr("menuComparePlayers"), player: tr("crumbPlayer"), club: tr("crumbOverview"), contracts: tr("navContracts"), loans: tr("navLoans"), transfers: tr("navTransfers"), youth: tr("navYouth"), compare: tr("navCompare"), chronology: tr("navChronology"), "manual-data": tr("navManual"), analysis: tr("crumbAnalysis"), commission: tr("crumbCommission"), intelligence: "Atlas Intelligence", records: tr("navRecords"), "season-report": tr("navSeasonReport"), snapshots: tr("navSnapshots"), imports: tr("navImports"), media: tr("navMedia"), setup: tr("crumbSetup") }; const club = currentSnapshot()?.managed_team_name || currentCareer()?.initial_team_name || "Career"; $("#breadcrumbs").innerHTML = `<button data-crumb="overview">${esc(club)}</button><span>›</span><b>${labels[state.route] || esc(state.route)}</b>`; $$('[data-crumb]').forEach((b) => b.onclick = () => navigate(b.dataset.crumb || "overview")); }
async function refreshCareerBootstrap(preserveSnapshot = true, status) {
    const selection = careerSelectionVersion, snapshotId = state.snapshotId;
    const [nextStatus, careers] = await Promise.all([status ?? api("/api/status"), api("/api/careers")]);
    if (selection !== careerSelectionVersion || loadingCareer)
        return;
    state.status = nextStatus;
    state.careers = careers;
    const currentStillExists = state.careers.some((career) => Number(career.id) === Number(state.careerId));
    if (!currentStillExists)
        state.careerId = state.careers.length ? Number(state.careers[0].id) : null;
    if (state.careerId)
        await loadSnapshots(preserveSnapshot || snapshotId !== state.snapshotId);
    else {
        state.snapshots = [];
        state.careerClock = null;
        state.snapshotId = null;
    }
    fillSelectors();
    updateSystemUi();
}
let pageRenderVersion = 0;
async function render(resetScroll = true, restore) {
    const version = ++pageRenderVersion;
    const { route, careerId, snapshotId } = state;
    const isCurrent = () => version === pageRenderVersion && state.route === route
        && state.careerId === careerId && state.snapshotId === snapshotId;
    if (loadingCareer) {
        setLoading();
        return;
    }
    const careerIndependentRoutes = ["setup", "imports", "media"];
    if ((!state.careers.length && !careerIndependentRoutes.includes(state.route)) ||
        (state.careers.length && !state.snapshotId && !["manual-data", ...careerIndependentRoutes].includes(state.route))) {
        renderNoData();
        return;
    }
    if (resetScroll) {
        displayedHistoryEntry = undefined;
        setLoading();
    }
    const perfRun = beginPerformanceRun();
    const routes = { overview: renderOverview, analysis: renderAnalysis, commission: renderAnalysis, intelligence: renderIntelligence, records: renderRecords, "season-report": renderSeasonReport, squad: renderSquad, "player-comparison": renderPlayerComparison, "match-center": renderMatchCenter, schedule: current => renderMatchList("schedule", current), results: current => renderMatchList("results", current), match: renderMatch, competitions: renderCompetitions, competition: renderCompetition, "world-competition": renderWorldCompetition, contracts: renderContracts, loans: renderLoans, transfers: renderTransfers, youth: renderYouth, compare: renderCompare, chronology: renderChronology, "manual-data": renderManualData, snapshots: renderSnapshots, imports: renderImports, media: renderMedia, setup: renderSetup, player: renderPlayer, club: renderClub };
    try {
        await (routes[route] || renderOverview)(isCurrent);
        if (!isCurrent())
            return;
        if (resetScroll)
            content.scrollTop = 0;
        applyIcons(content);
        bindContent();
        displayedHistoryEntry = state.history[state.historyIndex];
        if (displayedHistoryEntry)
            displayedHistoryEntry.snapshotId = state.snapshotId;
        if (restore)
            restoreHistoryPosition(restore);
        else
            focusReportEvidence(state.routeData);
        if (route !== "player-comparison")
            firstPerformanceData(perfRun);
        finishPerformanceRun(perfRun, route === "player-comparison" ? "controls_ready" : "ready");
    }
    catch (error) {
        if (isCurrent())
            content.innerHTML = errorState("Page could not be loaded", error.message);
        finishPerformanceRun(perfRun, isCurrent() ? "error" : "superseded", true);
    }
}
function renderNoData() { const configured = Boolean(state.status?.snapshotRoot); content.innerHTML = `<div class="content-inner">${pageHead("Welcome to Project Atlas Tracker", "FC26 career statistics and world tracking")}${emptyState(configured ? "No career imported yet" : "Set up the snapshot folder", configured ? "Place a complete export in the ready folder and start a scan." : "Choose the shared root folder used by the LUA exporter and Project Atlas Tracker.", `<button class="button primary" data-action="${configured ? "scan" : "setup"}">${configured ? "Scan now" : "Open setup"}</button>`)}</div>`; applyIcons(content); bindContent(); }
function renderMatchRows(rows, limit = Infinity) {
    if (!rows.length)
        return `<div class="muted" style="font-size:11px;padding:12px">No matches available.</div>`;
    return rows.slice(0, limit).map((m) => {
        const result = fixtureResult(m);
        return `<div class="match-card" data-match="${m.fixture_id}"><div class="match-date"><strong>${dateText(m.date)}</strong>${esc(timeText(m.time))}<br><span class="inline-identity">${m.competitionIdentity ? identityLogo(m.competitionIdentity, m.competition_name, "inline-logo") : ""}${competitionLink(m.competition_object_id, m.competition_name)}</span>${m.detailedStatsAvailable ? `<br><span class="status-badge good match-detail-badge">Detailed FC26 data</span>` : ""}</div><div class="match-teams"><div class="match-team"><span class="inline-identity">${identityLogo(m.homeIdentity, m.home_team_name, "match-logo-small")}${clubLink(m.home_team_ea_id, m.home_team_name)}</span><b>${result.completed ? num(result.home) : ""}</b></div><div class="match-team"><span class="inline-identity">${identityLogo(m.awayIdentity, m.away_team_name, "match-logo-small")}${clubLink(m.away_team_ea_id, m.away_team_name)}</span><b>${result.completed ? num(result.away) : ""}</b></div></div><div class="score">${result.completed ? resultPill(m.managed_team_result) : matchLink(m.fixture_id, "Open")}</div></div>`;
    }).join("");
}
function lineChart(points, keys = ["overall", "potential"], options = {}) {
    if (!points?.length)
        return '<div class="muted">Not enough data points yet.</div>';
    const W = 720, H = 250, left = 54, right = 22, top = 28, bottom = 50;
    const values = points.flatMap((p) => keys.map((k) => Number(p[k])).filter(Number.isFinite));
    if (!values.length)
        return '<div class="muted">No values are available for this chart.</div>';
    const rawMin = Math.min(...values), rawMax = Math.max(...values);
    const margin = options.margin ?? Math.max(options.decimals ? .5 : 2, (rawMax - rawMin) * .12);
    const min = options.min ?? Math.max(0, rawMin - margin), max = options.max ?? rawMax + margin, span = Math.max(.1, max - min);
    const x = (i) => left + i * (W - left - right) / Math.max(1, points.length - 1);
    const y = (value) => top + (max - value) * (H - top - bottom) / span;
    const decimals = Number(options.decimals ?? 1);
    const format = (value) => options.format === "money" ? money(value) : `${num(value, decimals)}${options.unit || ""}`;
    const ticks = Array.from({ length: 5 }, (_, i) => max - i * span / 4);
    const labelsEvery = Math.max(1, Math.ceil(points.length / 7));
    const lines = keys.map((key, series) => {
        const coords = points.map((point, index) => ({ point, index, value: Number(point[key]) })).filter((item) => Number.isFinite(item.value));
        return `<polyline class="chart-line ${series ? "secondary" : ""}" points="${coords.map((item) => `${x(item.index)},${y(item.value)}`).join(" ")}"/>${coords.map((item) => `<circle class="chart-point ${series ? "secondary" : ""}" cx="${x(item.index)}" cy="${y(item.value)}" r="4"><title>${esc(item.point.season_label || item.point.career_date || item.point.effective_date || "")}: ${esc(format(item.value))}</title></circle><text class="chart-value-label ${series ? "secondary" : ""}" x="${x(item.index)}" y="${y(item.value) - (series ? -16 : 10)}" text-anchor="middle">${esc(format(item.value))}</text>`).join("")}`;
    }).join("");
    return `<div class="chart analysis-chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(options.ariaLabel || "Timeline")}">${ticks.map(t => `<line class="chart-grid-line" x1="${left}" y1="${y(t)}" x2="${W - right}" y2="${y(t)}"/><text class="chart-axis-label" x="${left - 8}" y="${y(t) + 4}" text-anchor="end">${esc(format(t))}</text>`).join("")}${lines}${points.map((point, index) => index % labelsEvery === 0 || index === points.length - 1 ? `<text class="chart-axis-label" x="${x(index)}" y="${H - 15}" text-anchor="middle">${esc(point.season_label || dateText(point.career_date || point.effective_date))}</text>` : "").join("")}</svg></div>`;
}
async function renderOverview(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/dashboard`), team = d.team || {}, snap = d.snapshot, league = d.leagueState || {}, strength = d.squadStrength || {};
    if (!isCurrent())
        return;
    const matchShortcut = (label, fixture, empty) => `<section class="card pad home-match-shortcut">
        <h2>${esc(label)}</h2>${fixture ? `
            ${matchLink(fixture.fixture_id, `${fixture.home_team_name} ${fixtureScoreText(fixture, " × ", "×")} ${fixture.away_team_name}`)}
            <small>${dateText(fixture.date)} · ${esc(fixture.competition_name || "")}</small>` : `<p class="muted">${esc(empty)}</p>`}
    </section>`;
    const next = (d.upcoming || []).find((fixture) => fixture.date >= snap.career_date);
    const last = d.recent?.[0];
    content.innerHTML = `<div class="content-inner">${pageHead(tr("menuHome"), `${dateText(snap.career_date)} · ${esc(snap.season_label || "")}`, `<button class="button" data-route="season-report" data-open-current-month>${tr("monthReport")}</button>`)}
      <div class="grid two-col home-matches">${matchShortcut(tr("nextGame"), next, tr("noNextGame"))}${matchShortcut(tr("lastGame"), last, tr("noLastGame"))}</div>
      <div class="grid metrics">${metric("Squad OVR", strength.overall == null ? "–" : num(strength.overall, 2), `${num(strength.overallSum)} OVR ÷ ${num(strength.playerCount)} first-team players`)}${metric("League position", league.current_table_position ? `#${num(league.current_table_position)}` : "–", `${team.league_name || "League"}${league.position_source_label ? ` · ${league.position_source_label}` : ""}`, "green")}${metric("Squad", num(d.squadCount), "players in the current roster")}${metric("Club value", money(team.club_worth), "snapshot value", "blue")}${metric("Weekly payroll", money(d.contractSummary?.wage_total), `${num(d.contractSummary?.count)} contracts`, "amber")}</div>
      <div class="data-note"><b>Squad OVR:</b> ${esc(strength.formula || "Average OVR of the current first-team squad")}. The EA base team rating${strength.eaBaseOverall == null ? "" : ` ${num(strength.eaBaseOverall)}`} is not used.</div>
      <div class="grid dashboard-layout"><div class="dashboard-main"><section class="card hero identity-hero" ${identityStyle(d.teamIdentity)}><div class="hero-content">${identityLogo(d.teamIdentity, team.team_name, "hero-club-logo")}<div class="hero-copy"><p>CURRENT CLUB</p><h1>${clubLink(team.ea_team_id, team.team_name)}</h1><p>${esc(team.league_name || "League unavailable")} · Manager ${esc(snap.manager_name || "–")}</p><div class="hero-meta"><span class="chip accent">Snapshot ${esc(snap.external_snapshot_id)}</span><span class="chip">EA Team ID ${num(team.ea_team_id)}</span><span class="chip">${num(d.completedMatches)} completed matches</span></div></div></div></section>

      <section class="card"><header class="card-header"><h2>Competitions</h2><button class="entity-link" data-route="competitions">Open all</button></header><div class="card-body grid competition-grid">${d.competitions.length ? d.competitions.map((c) => `<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity, c.competition_name, "competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>${num(c.played)} played · ${num(c.upcoming)} remaining</p></div></div></button>`).join("") : '<span class="muted">No competitions available.</span>'}</div></section></div>
      <aside class="dashboard-side"><section class="card"><header class="card-header"><h2>Top players</h2><button class="entity-link" data-route="squad">Squad</button></header><div class="card-body list">${d.topPlayers.map((p) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)} · #${num(p.jersey_number)}</small></div>${overallBadge(p.overall)}</div>`).join("")}</div></section><section class="card"><header class="card-header"><h2>Top scorers</h2></header><div class="card-body list">${d.leaders.map((p) => `<div class="list-row"><div class="list-main">${playerLink(p.player_ea_id, p.display_name)}<small>${num(p.appearances)} apps · ${ratingValue(p.average_rating, true)} avg.</small></div><div class="list-value"><strong>${num(p.goals)} G</strong><small>${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No season statistics.</span>'}</div></section><section class="card"><header class="card-header"><h2>Snapshot timeline</h2><button class="entity-link" data-route="snapshots">Open</button></header><div class="card-body timeline">${d.timeline.slice(-6).reverse().map((s) => `<div class="timeline-item ${Number(s.id) === Number(state.snapshotId) ? "current" : ""}"><h3>${dateText(s.career_date)}</h3><p>${esc(s.season_label || "Season unknown")}${s.career_season_number ? ` · Career season ${num(s.career_season_number)}` : ""} · Sequence ${num(s.import_sequence)}</p></div>`).join("")}</div></section></aside></div></div>`;
}
async function renderSquad(isCurrent) {
    const perfRun = currentPerformanceRun();
    const snapshotId = state.snapshotId;
    const path = `/api/snapshots/${snapshotId}/squad`;
    const full = api(path).then(data => ({ data, error: null }), error => ({ data: null, error }));
    let timer = 0;
    const preview = new Promise(resolve => {
        timer = window.setTimeout(() => {
            if (isCurrent())
                api(`${path}?view=roster`).then(resolve, () => resolve(null));
            else
                resolve(null);
        }, 300);
    });
    const first = await Promise.race([
        full.then(result => ({ kind: "full", result })),
        preview.then(data => ({ kind: "preview", data })),
    ]);
    window.clearTimeout(timer);
    if (!isCurrent())
        return;
    if (first.kind === "preview" && first.data) {
        const roster = first.data;
        const update = mountSquad(roster, "loading");
        firstPerformanceData(perfRun);
        performanceCollector()?.defer(perfRun);
        void full.then(result => {
            if (isCurrent()) {
                update(result.data ?? roster, result.data ? "ready" : "failed");
                finishPerformanceRun(perfRun, result.data ? "ready" : "partial_error", true);
            }
        });
        return;
    }
    const result = first.kind === "full" ? first.result : await full;
    if (!isCurrent())
        return;
    if (!result.data)
        throw result.error;
    mountSquad(result.data, "ready");
}
function renderSavedSquadLineup(players, snapshotDate, presentation = {}) {
    const lexicon = {
        "pt-BR": {
            title: "Escalação gravada", xi: "XI gravado", bench: "Banco", reserves: "Reserva", partial: "Dados parciais",
            unavailable: "Escalação indisponível neste snapshot.", source: "Configuração gravada no FC26", empty: "Sem jogadores registrados",
        },
        "en-GB": {
            title: "Saved line-up", xi: "Saved XI", bench: "Bench", reserves: "Reserves", partial: "Partial data",
            unavailable: "Line-up unavailable in this snapshot.", source: "Line-up saved in FC26", empty: "No players recorded",
        },
        "es-ES": {
            title: "Alineación guardada", xi: "Once guardado", bench: "Banquillo", reserves: "Reservas", partial: "Datos parciales",
            unavailable: "Alineación no disponible en este snapshot.", source: "Alineación guardada en FC26", empty: "Sin jugadores registrados",
        },
    };
    const language = atlasLanguage();
    const labels = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    const title = esc(presentation.title || labels.title);
    const note = presentation.note ? `<p class="muted">${esc(presentation.note)}</p>` : "";
    const xi = [];
    const bench = [];
    const reserves = [];
    for (const player of players) {
        const slot = player.teamsheet_slot_raw;
        if (slot === 28)
            bench.push(player);
        else if (slot === 29)
            reserves.push(player);
        else if (typeof slot === "number" && Object.hasOwn(positionById, slot))
            xi.push({ player, slot });
    }
    const assigned = xi.length + bench.length + reserves.length;
    if (assigned === 0) {
        return `<section class="card pad saved-squad-lineup"><h2>${title}</h2><p class="muted">${labels.unavailable}</p>${note}</section>`;
    }
    const partial = assigned < players.length || xi.length !== 11 || new Set(xi.map(({ slot }) => slot)).size !== 11;
    xi.sort((a, b) => a.slot - b.slot);
    const groups = [
        { label: labels.xi, count: xi.length, items: xi.map(({ player, slot }) => `<li>${positionBadge(positionById[slot])}${playerLink(player.ea_player_id, player.display_name)}</li>`) },
        { label: labels.bench, count: bench.length, items: bench.map(player => `<li>${playerLink(player.ea_player_id, player.display_name)}</li>`) },
        { label: labels.reserves, count: reserves.length, items: reserves.map(player => `<li>${playerLink(player.ea_player_id, player.display_name)}</li>`) },
    ];
    return `<details class="card pad saved-squad-lineup" data-history-detail="saved-lineup">
      <summary>${title}${snapshotDate ? ` · ${dateText(snapshotDate)}` : ""}${partial ? ` <span class="muted">· ${labels.partial}</span>` : ""}</summary>
      <p class="muted">${labels.source}</p>
      ${note}
      <div class="grid saved-squad-groups">${groups.map(({ label, count, items }) => `<section>
        <h3 class="card-title">${label} · ${num(count)}</h3>
        ${items.length ? `<ul>${items.join("")}</ul>` : `<p class="muted">${labels.empty}</p>`}
      </section>`).join("")}</div>
    </details>`;
}
const savedTeamText = {
    setup: ["Escalações e táticas gravadas", "Saved line-ups and tactics", "Alineaciones y tácticas guardadas"],
    lineup: ["Escalação", "Line-up", "Alineación"],
    tactics: ["Tática", "Tactic", "Táctica"],
    snapshotLineup: ["Escalação do snapshot", "Snapshot line-up", "Alineación de la captura"],
    tacticalXI: ["XI da tática", "Tactical XI", "Once de la táctica"],
    savedSlots: ["Vagas da escalação", "Saved line-up slots", "Puestos de la alineación"],
    substitutes: ["Banco e reservas da escalação", "Line-up bench and reserves", "Banquillo y reservas de la alineación"],
    source: ["Arquivo da carreira", "Career file", "Archivo de la carrera"],
    first_team: ["Padrão · time titular", "Default · first team", "Predeterminada · equipo titular"],
    active: ["Ativa", "Active", "Activa"],
    player: ["Jogador", "Player", "Jugador"],
    position: ["Posição", "Position", "Posición"],
    role: ["Função", "Role", "Rol"],
    focus: ["Atribuição", "Focus", "Enfoque"],
    formation: ["Formação", "Formation", "Formación"],
    buildUp: ["Construção de jogo", "Build-up style", "Estilo de construcción"],
    approach: ["Linha defensiva", "Defensive line", "Línea defensiva"],
    unavailable: ["Indisponível", "Unavailable", "No disponible"],
    incomplete: ["XI completo indisponível neste corte.", "Full XI unavailable at this snapshot.", "Once completo no disponible en esta captura."],
    emptyTactics: ["Nenhuma predefinição tática registrada neste corte.", "No tactical preset recorded at this snapshot.", "No hay preajustes tácticos registrados en esta captura."],
    emptySheet: ["Sem predefinições registradas nesta escalação.", "No presets recorded for this team sheet.", "Sin preajustes registrados en esta alineación."],
    xi: ["Titulares", "Starters", "Titulares"],
    bench: ["Banco", "Bench", "Banquillo"],
    reserve: ["Reserva", "Reserve", "Reserva"],
    outside_xi: ["Fora do XI", "Outside the XI", "Fuera del once"],
    short_passing: ["Passes curtos", "Short passing", "Pases cortos"],
    counter: ["Contra-ataque", "Counter", "Contraataque"],
    balanced: ["Equilíbrio", "Balanced", "Equilibrio"],
    deep: ["Baixa", "Deep", "Baja"],
    balanced_line: ["Equilibrada", "Balanced", "Equilibrada"],
    high: ["Alta", "High", "Alta"],
    aggressive_line: ["Agressiva", "Aggressive", "Agresiva"],
    defend: ["Defesa", "Defend", "Defensa"],
    versatile: ["Versátil", "Versatile", "Versátil"],
    support: ["Apoio", "Support", "Apoyo"],
    aggressive: ["Combatividade", "Aggressive", "Agresividad"],
    ball_winning: ["Roubada de bola", "Ball winning", "Recuperación"],
    roaming: ["Deslocamento", "Roaming", "Libertad de movimientos"],
    build_up: ["Armação", "Build-up", "Construcción"],
    attack: ["Ataque", "Attack", "Ataque"],
    goalkeeper: ["Goleiro", "Goalkeeper", "Guardameta"],
    fullback: ["Lateral", "Fullback", "Lateral"],
    wingback: ["Ala", "Wingback", "Carrilero"],
    attacking_wingback: ["Ala atacante", "Attacking wingback", "Carrilero ofensivo"],
    defender: ["Defensor", "Defender", "Defensor"],
    stopper: ["Marcador", "Stopper", "Marcador"],
    ball_playing_defender: ["Zagueiro construtor", "Ball-playing defender", "Defensa con toque"],
    wide_back: ["Zagueiro aberto", "Wide back", "Central abierto"],
    centre_half: ["Zaga", "Centre half", "Pivote defensivo"],
    holding: ["Contenção", "Holding", "Contención"],
    deep_lying_playmaker: ["Armador recuado", "Deep-lying playmaker", "Pivote organizador"],
    box_crasher: ["Volante Oportunista", "Box crasher", "Pivote con llegada"],
    box_to_box: ["Box-to-box", "Box-to-box", "Todocampista"],
    playmaker: ["Armador", "Playmaker", "Organizador"],
    winger: ["Ponta", "Winger", "Extremo"],
    wide_midfielder: ["Meio-campista aberto", "Wide midfielder", "Centrocampista abierto"],
    inside_forward: ["Atacante interior", "Inside forward", "Extremo interior"],
    shadow_striker: ["Atacante sombra", "Shadow striker", "Segundo punta"],
    false_nine: ["Falso 9", "False 9", "Falso 9"],
    poacher: ["Oportunista", "Poacher", "Cazagoles"],
    advanced_forward: ["Centroavante", "Advanced forward", "Delantero móvil"],
};
function savedTeamLabel(key) {
    const language = atlasLanguage();
    return (key && Object.hasOwn(savedTeamText, key) ? savedTeamText[key] : savedTeamText.unavailable)[language === "en-GB" ? 1 : language === "es-ES" ? 2 : 0];
}
function savedTeamPlayer(playerId, names) {
    if (playerId == null)
        return savedTeamLabel("unavailable");
    const name = names.get(playerId);
    return name ? playerLink(playerId, name) : `${savedTeamLabel("player")} #${num(playerId)}`;
}
function savedTeamSetupMarkup(tactics, roster, snapshotDate) {
    if (!tactics?.sheets?.length) {
        return renderSavedSquadLineup(roster, snapshotDate, { title: savedTeamLabel("setup"), note: savedTeamLabel("emptyTactics") });
    }
    return `<details class="card pad saved-squad-lineup saved-team-card" data-saved-team>
      <summary>${savedTeamLabel("setup")}</summary>
      <p class="muted">${savedTeamLabel("source")} · ${dateText(tactics.source.observedCareerDate)}</p>
      <div class="saved-team-pickers">
        <label><span>${savedTeamLabel("lineup")}</span><select class="filter-select" data-saved-sheet>
          ${tactics.sheets.map((sheet, index) => `<option value="${index}">${esc(sheet.name)}${sheet.isDefault ? ` · ${savedTeamLabel("first_team")}` : ""}</option>`).join("")}
        </select></label>
        <label><span>${savedTeamLabel("tactics")}</span><select class="filter-select" data-saved-preset></select></label>
      </div>
      <div data-saved-team-detail></div>
      ${tactics.sheets.some(sheet => sheet.lineup?.length) ? "" :
        renderSavedSquadLineup(roster, snapshotDate, { title: savedTeamLabel("snapshotLineup") })}
    </details>`;
}
function savedTeamSheetMarkup(sheet, preset, names) {
    const starters = sheet.lineup?.filter(slot => slot.group === "xi") || [];
    const players = preset?.players || [];
    const sameXI = players.length === 11 && starters.length === 11 && players.every(slot => slot.position && starters.some(starter => starter.playerId === slot.playerId && starter.position === slot.position));
    const groups = ["xi", "bench", "reserve", "outside_xi"].map(group => ({
        group,
        slots: sameXI && group === "xi" ? [] : sheet.lineup?.filter(slot => slot.group === group) || [],
    })).filter(({ slots }) => slots.length);
    const slotsTitle = !sameXI ? "savedSlots" :
        groups.some(({ group }) => group === "outside_xi") ? "outside_xi" : "substitutes";
    const slotsMarkup = groups.length ? `<div class="grid saved-squad-groups">${groups.map(({ group, slots }) => `<section>
        <h3 class="card-title">${savedTeamLabel(group)} · ${num(slots.length)}</h3>
        <ul>${slots.map(slot => `<li>${slot.position ? positionBadge(slot.position) : ""}${savedTeamPlayer(slot.playerId, names)}</li>`).join("")}</ul>
      </section>`).join("")}</div>` : "";
    if (!preset)
        return `<p class="muted">${savedTeamLabel("emptySheet")}</p>${slotsMarkup}`;
    const height = preset.lineHeight;
    const approach = height == null ? null : height <= 30 ? "deep" :
        height <= 60 ? "balanced_line" : height <= 90 ? "high" : "aggressive_line";
    return `<dl class="saved-tactic-settings">
      <div><dt>${savedTeamLabel("formation")}</dt><dd>${esc(preset.formation || savedTeamLabel("unavailable"))}</dd></div>
      <div><dt>${savedTeamLabel("buildUp")}</dt><dd>${savedTeamLabel(preset.buildUp)}</dd></div>
      <div><dt>${savedTeamLabel("approach")}</dt><dd>${savedTeamLabel(approach)}${height == null ? "" : ` · ${num(height)}`}</dd></div>
    </dl>
    ${players.length === 11 && players.every(slot => slot.playerId != null) ? "" : `<p class="muted">${savedTeamLabel("incomplete")}</p>`}
    ${players.length ? `<div class="table-wrap"><table class="saved-team-table">
      <caption>${savedTeamLabel("tacticalXI")}</caption><thead><tr>
        ${["position", "player", "role", "focus"].map(key => `<th scope="col">${savedTeamLabel(key)}</th>`).join("")}
      </tr></thead><tbody>${players.map(slot => `<tr>
        <th scope="row">${slot.position ? positionBadge(slot.position) : savedTeamLabel("unavailable")}</th>
        <td>${savedTeamPlayer(slot.playerId, names)}</td><td>${savedTeamLabel(slot.role)}</td><td>${savedTeamLabel(slot.focus)}</td>
      </tr>`).join("")}</tbody>
    </table></div>` : ""}
    ${slotsMarkup ? `<details class="saved-sheet-slots">
      <summary>${savedTeamLabel(slotsTitle)}</summary>${slotsMarkup}
    </details>` : ""}`;
}
function bindSavedTeamSetup(root, tactics, roster) {
    const sheetSelect = $("[data-saved-sheet]", root);
    const presetSelect = $("[data-saved-preset]", root);
    const detail = $("[data-saved-team-detail]", root);
    const names = new Map(roster.map(player => [player.ea_player_id, player.display_name]));
    const drawPreset = () => {
        const sheet = tactics.sheets[Number(sheetSelect.value)];
        const preset = presetSelect.disabled ? undefined : sheet.presets[Number(presetSelect.value)];
        detail.innerHTML = savedTeamSheetMarkup(sheet, preset, names);
        bindPlayerAndMatchLinks(detail);
    };
    const drawSheet = () => {
        const sheet = tactics.sheets[Number(sheetSelect.value)];
        const active = sheet.presets.filter(preset => preset.active);
        const activePreset = active.length === 1 ? active[0] : undefined;
        presetSelect.innerHTML = sheet.presets.map((preset, index) => `<option value="${index}">${esc(preset.name)}${preset === activePreset ? ` · ${savedTeamLabel("active")}` : ""}</option>`).join("") || `<option>${savedTeamLabel("unavailable")}</option>`;
        presetSelect.disabled = !sheet.presets.length;
        if (!presetSelect.disabled)
            presetSelect.value = String(activePreset ? sheet.presets.indexOf(activePreset) : 0);
        drawPreset();
    };
    sheetSelect.onchange = drawSheet;
    presetSelect.onchange = drawPreset;
    sheetSelect.value = String(Math.max(0, tactics.sheets.findIndex(sheet => sheet.isDefault)));
    drawSheet();
}
function mountSquad(d, financeState) {
    const positions = [...new Set(d.players.map((p) => pos(p.primary_position)))].sort((a, b) => positionOrder(a) - positionOrder(b));
    const sorters = {
        number: (a, b) => (a.jersey_number || 999) - (b.jersey_number || 999),
        position: (a, b) => positionOrder(a.primary_position, a.raw?.primary_position_id || a.primary_position_id) - positionOrder(b.primary_position, b.raw?.primary_position_id || b.primary_position_id) || (b.overall || 0) - (a.overall || 0) || a.display_name.localeCompare(b.display_name, "en"),
        overall: (a, b) => (b.overall || 0) - (a.overall || 0),
        potential: (a, b) => (b.potential || 0) - (a.potential || 0),
        age: (a, b) => (a.age ?? 999) - (b.age ?? 999) || a.display_name.localeCompare(b.display_name, "en"),
        name: (a, b) => a.display_name.localeCompare(b.display_name, "en"),
    };
    content.innerHTML = `<div class="content-inner wide">${pageHead(tr("menuSquad"), "", `<button class="button primary" data-route="player-comparison" data-compare-position="${esc(state.squadPosition)}">${tr("menuComparePlayers")}</button>`)}
      <div class="filter-row"><input class="filter-input" id="squadQuery" value="${esc(state.squadQuery)}" placeholder="Search players…"><select class="filter-select" id="squadPosition"><option value="all">All positions</option>${positions.map((p) => `<option ${p === state.squadPosition ? "selected" : ""}>${esc(p)}</option>`).join("")}</select><select class="filter-select" id="squadSort"><option value="number" ${state.squadSort === "number" ? "selected" : ""}>By shirt number</option><option value="position" ${state.squadSort === "position" ? "selected" : ""}>By position</option><option value="overall" ${state.squadSort === "overall" ? "selected" : ""}>By OVR</option><option value="potential" ${state.squadSort === "potential" ? "selected" : ""}>By POT</option><option value="age" ${state.squadSort === "age" ? "selected" : ""}>By age</option><option value="name" ${state.squadSort === "name" ? "selected" : ""}>By name</option></select></div>
      <div data-squad-finance-status class="data-note" aria-live="polite" hidden></div>
      <section class="card" data-squad-results></section>
      <div class="squad-saved-team">${savedTeamSetupMarkup(d.saveTactics, d.players, d.snapshot?.career_date)}</div>
    </div>`;
    const subtitle = $(".page-head-copy p", content);
    const status = $("[data-squad-finance-status]", content);
    const results = $("[data-squad-results]", content);
    const savedTeam = $("[data-saved-team]", content);
    if (savedTeam)
        bindSavedTeamSetup(savedTeam, d.saveTactics, d.players);
    const draw = () => {
        const comparison = $('[data-route="player-comparison"]', content);
        if (comparison)
            comparison.dataset.comparePosition = state.squadPosition;
        const rows = d.players.filter((p) => (state.squadPosition === "all" || pos(p.primary_position) === state.squadPosition)
            && (!state.squadQuery || p.display_name.toLowerCase().includes(state.squadQuery.toLowerCase())));
        rows.sort(sorters[state.squadSort] || sorters.position);
        subtitle.textContent = `${num(rows.length)} of ${num(d.players.length)} players · ${d.team?.team_name || ""}`;
        status.hidden = financeState === "ready";
        status.innerHTML = financeState === "loading" ? "Calculating market values and wages…" :
            financeState === "failed" ? 'Market values and wages could not be loaded. <button class="button" data-squad-retry>Try again</button>' : "";
        const retry = status.querySelector("[data-squad-retry]");
        if (retry)
            retry.onclick = () => navigate("squad", state.routeData, false);
        results.innerHTML = table([{ label: "#", cls: "center" }, { label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "POT", cls: "center" }, { label: "Est. value", cls: "num" }, { label: "Apps", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "Avg", cls: "num" }, { label: "Est. wage", cls: "num" }, { label: "Contract", cls: "center" }, { label: "Status" }], rows.map((p) => `<tr><td class="center"><b>${p.jersey_number ? num(p.jersey_number) : "–"}</b></td><td><div class="player-line">${playerPortrait(p.media, p.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(p.ea_player_id, p.display_name)}<small>${p.is_captain ? "Captain · " : ""}EA ID ${num(p.ea_player_id)}</small></div></div></td><td class="center" data-sort="${p.age ?? 999}">${p.age == null ? "–" : num(p.age)}</td><td class="center" data-sort="${positionOrder(p.primary_position, p.raw?.primary_position_id || p.primary_position_id)}">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td class="num" title="${financialHint(p.financial, "market")}">${money(p.market_value)}</td><td class="num">${num(p.appearances)}</td><td class="num">${num(p.goals)}</td><td class="num">${num(p.assists)}</td><td class="num">${ratingValue(p.average_rating, true)}</td><td class="num" title="${financialHint(p.financial, "wage")}">${money(p.weekly_wage)}</td><td class="center">${esc(p.contract_valid_until || "–")}</td><td>${p.injury ? statusBadge("Injured", "bad") : p.is_on_loan ? statusBadge("On loan") : statusBadge("Available", "good")}${p.is_captain ? ` ${statusBadge("Captain", "blue")}` : ""}</td></tr>`));
        applyIcons(content);
        bindContent();
    };
    const q = $("#squadQuery", content), pp = $("#squadPosition", content), ss = $("#squadSort", content);
    q.oninput = () => { state.squadQuery = q.value; draw(); };
    pp.onchange = () => { state.squadPosition = pp.value; draw(); };
    ss.onchange = () => { state.squadSort = ss.value; draw(); };
    draw();
    return (next, nextFinanceState) => {
        d = next;
        financeState = nextFinanceState;
        draw();
    };
}
function leaguePositionChart(points) {
    if (!points?.length)
        return '<div class="muted">No league history available yet.</div>';
    const hasLevel = (value) => Number.isInteger(Number(value)) && Number(value) > 0;
    const known = points.filter(p => hasLevel(p.league_level));
    if (!known.length)
        return '<div class="muted">No reliable league tier is recorded for the available leagues.</div>';
    const W = 760, H = Math.max(250, 112 + new Set(known.map(p => Number(p.league_level))).size * 64), left = 165, right = 32, top = 42, bottom = 62;
    const levels = [...new Set(known.map(p => Number(p.league_level)))].sort((a, b) => a - b);
    const x = (i) => left + i * (W - left - right) / Math.max(1, points.length - 1);
    const lane = (level) => top + levels.indexOf(level) * (H - top - bottom) / Math.max(1, levels.length - 1);
    const coords = points.map((p, i) => hasLevel(p.league_level) ? { p, i, x: x(i), y: lane(Number(p.league_level)) } : null).filter(Boolean);
    const leagueAtLevel = (level) => [...known].reverse().find(p => Number(p.league_level) === level)?.league_name || "League";
    let path = "";
    coords.forEach((c, index) => { if (index === 0)
        path = `M ${c.x} ${c.y}`;
    else
        path += ` H ${c.x} V ${c.y}`; });
    return `<div class="chart analysis-chart league-journey-chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="League path and season positions">
      ${levels.map(level => `<line class="chart-grid-line" x1="${left}" y1="${lane(level)}" x2="${W - right}" y2="${lane(level)}"/><text class="chart-axis-label league-lane-label" x="${left - 12}" y="${lane(level) + 4}" text-anchor="end">${esc(leagueAtLevel(level))}</text>`).join("")}
      <path class="chart-line league-step-line" d="${path}" fill="none"/>
      ${coords.map(c => { const result = String(c.p.position_display || "–"); const badgeWidth = Math.max(34, Math.min(92, 16 + result.length * 6.2)); return `<circle class="chart-point" cx="${c.x}" cy="${c.y}" r="7"><title>${esc(c.p.season_label)} · ${esc(c.p.league_name)} · ${esc(result)}</title></circle><g class="league-position-badge"><rect x="${c.x - badgeWidth / 2}" y="${c.y - 37}" width="${badgeWidth}" height="22" rx="11"></rect><text x="${c.x}" y="${c.y - 22}" text-anchor="middle">${esc(result)}</text></g><text class="chart-axis-label" x="${c.x}" y="${H - 18}" text-anchor="middle">${esc(c.p.season_label)}</text>`; }).join("")}
    </svg><p class="chart-note">The line shows the league path. The number at each point is the final position or current table position.</p></div>`;
}
function horizontalBars(items, valueKey = "count", labelKey = "label", suffix = "") {
    if (!items?.length)
        return '<div class="muted">No data in the selected period.</div>';
    const max = Math.max(1, ...items.map(item => Number(item[valueKey]) || 0));
    return `<div class="horizontal-bars">${items.map(item => {
        const value = Number(item[valueKey]) || 0;
        const width = Math.max(value > 0 ? 4 : 0, value / max * 100);
        return `<div class="horizontal-bar-row"><div class="horizontal-bar-label"><span>${esc(item[labelKey] || "–")}</span><b>${num(value)}${esc(suffix)}</b></div><div class="horizontal-bar-track"><i style="width:${width}%"></i></div>${item.average_overall != null ? `<small>Avg. OVR ${num(item.average_overall, 1)}</small>` : ""}</div>`;
    }).join("")}</div>`;
}
function simpleBarChart(points, keys) {
    if (!points?.length)
        return '<div class="muted">No data in the selected period.</div>';
    const W = 720, H = 230, left = 40, right = 18, top = 24, bottom = 46;
    const max = Math.max(1, ...points.flatMap(p => keys.map(k => Number(p[k.key]) || 0)));
    const groupWidth = (W - left - right) / Math.max(1, points.length);
    const barWidth = Math.max(7, Math.min(24, (groupWidth - 10) / Math.max(1, keys.length)));
    const y = (value) => top + (max - value) * (H - top - bottom) / max;
    return `<div class="chart analysis-chart"><svg viewBox="0 0 ${W} ${H}">
      <line class="chart-grid-line" x1="${left}" y1="${H - bottom}" x2="${W - right}" y2="${H - bottom}"/>
      ${points.map((p, i) => {
        const center = left + groupWidth * i + groupWidth / 2;
        const bars = keys.map((key, ki) => {
            const value = Number(p[key.key]) || 0;
            const x = center - (keys.length * barWidth) / 2 + ki * barWidth;
            return `<rect class="chart-bar series-${ki}" x="${x}" y="${y(value)}" width="${Math.max(4, barWidth - 2)}" height="${H - bottom - y(value)}"><title>${esc(p.season_label)} · ${esc(key.label)}: ${num(value)}</title></rect>`;
        }).join("");
        return `${bars}<text class="chart-axis-label" x="${center}" y="${H - 14}" text-anchor="middle">${esc(p.season_label)}</text>`;
    }).join("")}
    </svg><div class="chart-legend">${keys.map((k, i) => `<span><i class="series-${i}"></i>${esc(k.label)}</span>`).join("")}</div></div>`;
}
function radarChart(points) {
    const rows = (points || []).filter(point => Number.isFinite(Number(point.value))).slice(0, 8);
    if (rows.length < 3)
        return '<div class="muted">Not enough attributes are available for a profile yet.</div>';
    const W = 760, H = 560, cx = 380, cy = 272, radius = 188;
    const angle = (index) => -Math.PI / 2 + index * Math.PI * 2 / rows.length;
    const xy = (index, factor) => ({ x: cx + Math.cos(angle(index)) * radius * factor, y: cy + Math.sin(angle(index)) * radius * factor });
    const polygon = (factor) => rows.map((_, index) => { const p = xy(index, factor); return `${p.x},${p.y}`; }).join(" ");
    const valuePolygon = rows.map((row, index) => { const p = xy(index, Math.max(0, Math.min(100, Number(row.value))) / 100); return `${p.x},${p.y}`; }).join(" ");
    return `<div class="chart player-radar-chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Attribute profile">
      ${[.25, .5, .75, 1].map(level => `<polygon class="radar-grid" points="${polygon(level)}"></polygon>`).join("")}
      ${rows.map((_, index) => { const p = xy(index, 1); return `<line class="radar-axis" x1="${cx}" y1="${cy}" x2="${p.x}" y2="${p.y}"></line>`; }).join("")}
      <polygon class="radar-value" points="${valuePolygon}"></polygon>
      ${rows.map((row, index) => { const p = xy(index, 1.14); return `<text class="radar-label" x="${p.x}" y="${p.y}" text-anchor="middle"><tspan x="${p.x}">${esc(row.label)}</tspan><tspan class="radar-number" x="${p.x}" dy="14">${num(row.value, 1)}</tspan></text>`; }).join("")}
    </svg></div>`;
}
function recordCatalog(records) {
    const language = atlasLanguage(), pt = language === "pt-BR", es = language === "es-ES";
    const evidenceLabel = pt ? "Jogos da sequência" : es ? "Partidos de la racha" : "Streak matches";
    const scoreLabel = pt ? "partidas com placar e vínculo verificáveis" : es ? "partidos con marcador y vínculo verificables" : "matches with verified scores and club links";
    const scoreBasis = pt ? "Sequência pelo placar registrado; o desempate nos pênaltis não é somado aos gols." : es ? "Racha según el marcador registrado; los penaltis de desempate no se suman a los goles." : "Streak based on the recorded score; shootout penalties are not added to goals.";
    const playerRows = records?.playerRecords || [];
    const positionRows = records?.positionRecords || [];
    const matchRows = records?.matchRecords || [];
    const streakRows = records?.streakRecords || [];
    const transferRows = records?.transferRecords || [];
    const recordValue = (row) => row.value_type === "money" ? money(row.value) : row.value_type === "rating" ? ratingValue(row.value, true) : row.value_type === "rate" ? `${num(row.value, 2)} / Match` : row.value_type === "text" ? esc(row.value) : num(row.value);
    const playerTable = playerRows.length ? table([
        { label: "Record" }, { label: "Player" }, { label: "Value", cls: "num" }, { label: "appearances", cls: "num" }
    ], playerRows.map((row) => `<tr><td><strong>${esc(row.label)}</strong></td><td>${row.player_ea_id ? playerLink(row.player_ea_id, row.display_name) : esc(row.display_name || "–")}</td><td class="num"><strong>${recordValue(row)}</strong></td><td class="num">${row.appearances != null ? num(row.appearances) : "–"}</td></tr>`)) : '<div class="card-body"><span class="muted">No player records available.</span></div>';
    const positionTable = positionRows.length ? `<div class="position-record-grid">${positionRows.map((group) => `<section class="position-record-card"><h3>${esc(group.group)}</h3>${table([{ label: "Record" }, { label: "Player" }, { label: "Value", cls: "num" }], (group.records || []).map((row) => `<tr><td>${esc(row.label)}</td><td>${row.player_ea_id ? playerLink(row.player_ea_id, row.display_name) : esc(row.display_name || "–")}</td><td class="num"><strong>${recordValue(row)}</strong></td></tr>`))}</section>`).join("")}</div>` : '<span class="muted">No position records available.</span>';
    const eventCards = [...matchRows, ...transferRows].map((row) => `<div class="record-card"><span>${esc(row.label)}</span><strong>${recordValue(row)}</strong><small>${row.display_name ? (row.player_ea_id ? playerLink(row.player_ea_id, row.display_name) : esc(row.display_name)) : row.fixture_id ? matchLink(row.fixture_id, row.opponent ? `vs ${row.opponent}` : "Open match", row.observation_snapshot_id) : esc(row.opponent || "")}${row.date ? ` · ${dateText(row.date)}` : ""}${row.competition_name ? ` · ${esc(row.competition_name)}` : ""}</small></div>`).join("");
    const streakCards = streakRows.map((row, index) => `<div class="record-card"><span>${esc(row.label)}</span><strong>${num(row.value)} matches</strong><small>${row.start_date ? `${dateText(row.start_date)} to ${dateText(row.end_date)}` : ""}</small>${row.fixtures?.length ? `<details data-history-detail="record-streak-${index}"><summary>${evidenceLabel} (${num(row.fixtures.length)})</summary><p class="data-note">${scoreBasis}</p><ul>${row.fixtures.map((fixture) => `<li>${dateText(fixture.date)} · ${matchLink(fixture.fixture_id, `${fixture.opponent || "–"} · ${fixture.score}`, fixture.observation_snapshot_id)}${fixture.competition_name ? ` · ${esc(fixture.competition_name)}` : ""}</li>`).join("")}</ul></details>` : ""}</div>`).join("");
    const coverage = records?.scoreCoverage;
    return `<section class="card records-section"><header class="card-header"><h2>Records</h2><span>${esc(records?.periodLabel || "selected period")}</span></header>${coverage ? `<p class="data-note">${num(coverage.eligibleScoreFixtures)} / ${num(coverage.observedFixtures)} ${scoreLabel}</p>` : ""}<div class="records-grid"><div>${playerTable}</div><div class="record-card-grid">${eventCards || '<span class="muted">No match or transfer records available.</span>'}${streakCards}</div></div><section class="position-records"><div class="card-title-row"><h3 class="card-title">Position records</h3><span>within position groups</span></div>${positionTable}</section><div class="record-notes">${(records?.notes || []).map((note) => `<span>${esc(note)}</span>`).join("")}</div></section>`;
}
function qualityPanel(quality) {
    const icon = (level) => level === "good" ? "✓" : level === "warn" ? "!" : "i";
    return `<section class="card pad"><h3 class="card-title">Data quality</h3><div class="quality-list">${(quality?.items || []).map((item) => `<div class="quality-item ${esc(item.level)}"><b>${icon(item.level)}</b><span>${esc(item.label)}</span></div>`).join("")}</div></section>`;
}
function periodPicker(options, selected, attribute) {
    const dataAttribute = attribute === "records" ? "data-records-season" : "data-analysis-season";
    return `<label class="page-filter"><span>Period</span><select ${dataAttribute}><option value="-1" ${selected === -1 ? "selected" : ""}>All seasons</option>${options.map((option) => `<option value="${option.season_index}" ${Number(option.season_index) === Number(selected) ? "selected" : ""}>${esc(option.label)}${option.is_current ? " · current" : ""}</option>`).join("")}</select></label>`;
}
function analysisTabs(active) {
    return `<div class="page-tabs analysis-tabs"><button class="${active === "overview" ? "active" : ""}" data-analysis-tab="overview">${tr("playerOverview")}</button><button class="${active === "performance" ? "active" : ""}" data-analysis-tab="performance">${tr("menuMatches")}</button><button class="${active === "rotation" ? "active" : ""}" data-analysis-tab="rotation">${tr("navRotation")}</button><button class="${active === "squad" ? "active" : ""}" data-analysis-tab="squad">${tr("menuSquad")}</button><button class="${active === "seasons" ? "active" : ""}" data-analysis-tab="seasons">${tr("menuSeason")}</button></div>`;
}
let rotationFilters = { competition: "", venue: "", opponentTier: "", opponentFormation: "" };
let rotationFilterScope = null;
function rotationAnalysisView(d) {
    const pt = atlasLanguage() === "pt-BR", es = atlasLanguage() === "es-ES";
    const t = pt ? { title: "Rotação e continuidade", subtitle: "Comparação descritiva entre partidas completas", completed: "Partidas concluídas", known: "XI inicial conhecido", grouped: "Partidas comparáveis", context: "Força rival pré-jogo", competition: "Competição", venue: "Mando", tier: "Força rival", formation: "Formação rival inicial estimada", all: "Todos", home: "Casa", away: "Fora", stronger: "Mais forte", similar: "Similar", weaker: "Mais fraco", unknown: "Desconhecido", continued: "8–11 mantidos", changed: "0–7 mantidos", matches: "Jogos", gap: "Dif. GER rival", goals: "Gols / jogo", xg: "NPK-xG / jogo", against: "NPK-xG rival / jogo", shots: "Chutes / jogo", shotsAgainst: "Chutes rivais / jogo", balance: "Saldo NPK-xG", shotBalance: "Saldo chutes", fixture: "Partida", retained: "XI mantido", group: "Grupo", score: "Placar", reason: "Motivo", excluded: "Fora da comparação", insufficient: "Amostra insuficiente: são necessários ao menos 3 jogos em cada grupo. Nenhuma conclusão de desempenho é inferida.", note: "Os grupos usam o XI da partida imediatamente anterior na mesma temporada. Métricas são da partida inteira; diferença entre grupos não demonstra efeito causal da rotação.", depth: "A cobertura por função continua na aba de análise do elenco.", noRows: "Nenhuma partida neste recorte.", noData: "N/D", noExport: "Sem MatchStats completo", partial: "XI inicial incompleto", previous: "XI anterior indisponível" } : es ? { title: "Rotación y continuidad", subtitle: "Comparación descriptiva entre partidos completos", completed: "Partidos terminados", known: "XI inicial conocido", grouped: "Partidos comparables", context: "Fuerza rival previa", competition: "Competición", venue: "Localía", tier: "Fuerza rival", formation: "Formación rival inicial estimada", all: "Todos", home: "Casa", away: "Fuera", stronger: "Más fuerte", similar: "Similar", weaker: "Más débil", unknown: "Desconocido", continued: "8–11 mantenidos", changed: "0–7 mantenidos", matches: "Partidos", gap: "Dif. GRL rival", goals: "Goles / partido", xg: "NPK-xG / partido", against: "NPK-xG rival / partido", shots: "Tiros / partido", shotsAgainst: "Tiros rivales / partido", balance: "Saldo NPK-xG", shotBalance: "Saldo tiros", fixture: "Partido", retained: "XI mantenido", group: "Grupo", score: "Marcador", reason: "Motivo", excluded: "Fuera de la comparación", insufficient: "Muestra insuficiente: se necesitan al menos 3 partidos en cada grupo. No se infiere una conclusión de rendimiento.", note: "Los grupos usan el XI del partido inmediatamente anterior en la misma temporada. Las métricas son del partido completo; la diferencia entre grupos no demuestra causalidad.", depth: "La cobertura por función sigue en el análisis de plantilla.", noRows: "No hay partidos en este filtro.", noData: "N/D", noExport: "Sin MatchStats completo", partial: "XI inicial incompleto", previous: "XI previo no disponible" } : { title: "Rotation and continuity", subtitle: "Descriptive comparison of complete matches", completed: "Completed matches", known: "Known starting XI", grouped: "Comparable matches", context: "Pre-match opponent strength", competition: "Competition", venue: "Venue", tier: "Opponent strength", formation: "Estimated opponent starting shape", all: "All", home: "Home", away: "Away", stronger: "Stronger", similar: "Similar", weaker: "Weaker", unknown: "Unknown", continued: "8–11 retained", changed: "0–7 retained", matches: "Matches", gap: "Opponent OVR gap", goals: "Goals / match", xg: "NPK-xG / match", against: "Opponent NPK-xG / match", shots: "Shots / match", shotsAgainst: "Opponent shots / match", balance: "NPK-xG balance", shotBalance: "Shot balance", fixture: "Fixture", retained: "XI retained", group: "Group", score: "Score", reason: "Reason", excluded: "Excluded from comparison", insufficient: "Insufficient sample: each group needs at least 3 matches. No performance conclusion is inferred.", note: "Groups compare the starting XI with the immediately previous match in the same season. Metrics cover the whole match; group differences do not prove a rotation effect.", depth: "Functional depth remains in Squad analysis.", noRows: "No matches in this selection.", noData: "N/D", noExport: "No complete MatchStats", partial: "Incomplete starting XI", previous: "Previous XI unavailable" };
    const option = (value, label, selected) => `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(label)}</option>`;
    const filter = (key, label, options) => `<label class="page-filter"><span>${esc(label)}</span><select data-rotation-filter="${key}">${option("", t.all, rotationFilters[key])}${options.map(([value, name]) => option(value, name, rotationFilters[key])).join("")}</select></label>`;
    const controls = `<div class="page-filter-bar">${filter("competition", t.competition, (d.filterOptions?.competitions || []).map((value) => [value, value]))}${filter("venue", t.venue, [["home", t.home], ["away", t.away]])}${filter("opponentTier", t.tier, [["stronger", t.stronger], ["similar", t.similar], ["weaker", t.weaker], ["unknown", t.unknown]])}${filter("opponentFormation", t.formation, [...(d.filterOptions?.opponentFormations || []).map((value) => [value, value]), ["unknown", t.unknown]])}</div>`;
    const c = d.coverage || {}, groups = d.groups || {};
    const fmtMetric = (item) => item?.average == null ? t.noData : `${num(item.average, 2)} <small>(${num(item.coveredMatches)}/${num(item.groupMatches)})</small>`;
    const groupRow = (key) => { const g = groups[key] || {}, m = g.metrics || {}; return `<tr><td><b>${esc(t[key])}</b></td><td class="num">${num(g.matches || 0)}</td><td class="num">${g.opponentOverallGapAverage == null ? t.noData : `${num(g.opponentOverallGapAverage, 1)} <small>(${num(g.opponentGapCoveredMatches)}/${num(g.matches)})</small>`}</td><td class="num">${fmtMetric(m.goalsFor)}</td><td class="num">${fmtMetric(m.npkXgFor)}</td><td class="num">${fmtMetric(m.npkXgAgainst)}</td><td class="num">${fmtMetric(m.shotsFor)}</td><td class="num">${fmtMetric(m.shotsAgainst)}</td><td class="num">${fmtMetric(m.npkXgBalance)}</td><td class="num">${fmtMetric(m.shotsBalance)}</td><td class="num">${m.possessionPct?.average == null ? t.noData : possessionPercent(m.possessionPct.average, 2)} <small>(${num(m.possessionPct.coveredMatches)}/${num(g.matches)})</small></td></tr>`; };
    const continued = groups.continued || {}, changed = groups.changed || {};
    const delta = (left, right, leftCoverage, rightCoverage, digits = 2) => d.comparisonEligible && left != null && right != null && leftCoverage >= 3 && rightCoverage >= 3 ? num(left - right, digits) : t.noData;
    const deltaMetric = (key) => delta(continued.metrics?.[key]?.average, changed.metrics?.[key]?.average, continued.metrics?.[key]?.coveredMatches || 0, changed.metrics?.[key]?.coveredMatches || 0);
    const deltaRow = `<tr><td><b>${esc(pt ? "Diferença (mantidos − alterados)" : es ? "Diferencia (mantenidos − cambiados)" : "Difference (retained − changed)")}</b></td><td class="num">—</td><td class="num">${delta(continued.opponentOverallGapAverage, changed.opponentOverallGapAverage, continued.opponentGapCoveredMatches || 0, changed.opponentGapCoveredMatches || 0, 1)}</td>${["goalsFor", "npkXgFor", "npkXgAgainst", "shotsFor", "shotsAgainst", "npkXgBalance", "shotsBalance", "possessionPct"].map(key => `<td class="num">${deltaMetric(key)}</td>`).join("")}</tr>`;
    const summary = table([{ label: t.group }, { label: t.matches, cls: "num" }, { label: t.gap, cls: "num" }, { label: t.goals, cls: "num" }, { label: t.xg, cls: "num" }, { label: t.against, cls: "num" }, { label: t.shots, cls: "num" }, { label: t.shotsAgainst, cls: "num" }, { label: t.balance, cls: "num" }, { label: t.shotBalance, cls: "num" }, { label: temporalText("possession") + " (%)", cls: "num" }].map(header => ({ ...header, sortable: false })), [groupRow("continued"), groupRow("changed"), deltaRow]);
    const reason = (value) => value === "no_complete_matchstats" ? t.noExport : value === "incomplete_initial_xi" ? t.partial : t.previous;
    const fixtureRows = (d.matches || []).map((r) => `<tr><td>${matchLink(r.fixtureId, `${r.home || "?"} × ${r.away || "?"}`, r.observationSnapshotId)}<small class="table-subline">${dateText(r.date)} · ${esc(r.competition || "")}</small></td><td>${esc(r.venue === "home" ? t.home : t.away)}</td><td class="num">${r.retainedStarters == null ? t.noData : `${num(r.retainedStarters)}/11`}</td><td>${r.rotationGroup ? esc(t[r.rotationGroup]) : esc(reason(r.exclusionReason))}</td><td class="num">${r.opponentContext?.overallGap == null ? t.noData : num(r.opponentContext.overallGap, 1)}</td><td>${esc(r.opponentInitialFormation || t.noData)}</td><td class="num">${r.metrics?.goalsFor == null || r.metrics?.goalsAgainst == null ? t.noData : `${num(r.metrics.goalsFor)}–${num(r.metrics.goalsAgainst)}`}</td><td class="num">${r.metrics?.npkXgBalance == null ? t.noData : num(r.metrics.npkXgBalance, 2)}</td><td class="num">${r.metrics?.shotsBalance == null ? t.noData : num(r.metrics.shotsBalance)}</td><td class="num">${possessionPercent(r.metrics.possessionPct)}</td></tr>`);
    const details = fixtureRows.length ? table([{ label: t.fixture }, { label: t.venue }, { label: t.retained, cls: "num" }, { label: t.group }, { label: t.gap, cls: "num" }, { label: t.formation }, { label: t.score, cls: "num" }, { label: t.balance, cls: "num" }, { label: t.shotBalance, cls: "num" }, { label: temporalText("possession"), cls: "num" }], fixtureRows) : `<div class="card-body muted">${esc(t.noRows)}</div>`;
    return `<div class="grid"><section class="card"><header class="card-header"><div><h2>${esc(t.title)}</h2><p>${esc(t.subtitle)}</p></div></header>${controls}<div class="grid metrics analysis-metrics">${metric(t.completed, num(c.selectedMatches || 0), `${num(c.completedMatches || 0)} ${t.completed.toLowerCase()}`)}${metric(t.known, num(c.knownInitialXi || 0), "MatchStats")}${metric(t.grouped, num(c.groupedMatches || 0), `${num(c.excludedFromComparison || 0)} ${t.excluded.toLowerCase()}`)}${metric(t.context, num(c.preMatchGapCovered || 0), `${num(c.selectedMatches || 0)} ${t.matches.toLowerCase()}`)}${possessionCard(d.possessionShare)}</div>${summary}<div class="data-note">${esc(t.note)} ${esc(t.depth)} ${!d.comparisonEligible ? esc(t.insufficient) : ""}</div></section><section class="card"><header class="card-header"><div><h2>${esc(t.fixture)}</h2><p>${esc(t.excluded)}: ${num(c.excludedFromComparison || 0)} · ${esc(t.gap)}: ${esc(d.definition?.opponentTier || "")}</p></div></header>${details}</section></div>`;
}
function technicalCommission(d, reportCache = null) {
    const coverage = d?.coverage || {}, players = d?.players || [];
    const briefing = d?.briefingOptions || {}, completedMatches = briefing.matches || [], upcomingMatches = briefing.upcoming || [];
    const fixtureLabel = (m, completed) => `${dateText(m.date)} · ${esc(m.home || "?")} ${completed && m.home_score != null ? `${num(m.home_score)}–${num(m.away_score)}` : "v"} ${esc(m.away || "?")} · ${esc(m.competition || "")}${completed && !m.detailed_stats_available ? " · basic facts only" : ""}`;
    const reportMatchOptions = completedMatches.map((m) => `<option value="${m.fixture_id}">${fixtureLabel(m, true)}</option>`).join("");
    const reportNextOptions = upcomingMatches.map((m) => `<option value="${m.fixture_id}">${fixtureLabel(m, false)}</option>`).join("");
    const reportPlayerOptions = players.map((p) => `<option value="${p.player_ea_id}">${esc(p.display_name)} · ${esc(p.position || "N/D")}</option>`).join("");
    const rows = players.map((p) => { const m = p.metrics || {}; return `<tr><td>${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name)}</td><td class="center">${positionBadge(p.position)}</td><td>${esc(p.hierarchy_label || "N/D")}</td><td class="num">${p.minutes ? num(p.minutes) : "N/D"}</td><td class="num">${p.season_rating == null ? "N/D" : num(p.season_rating, 2)}</td><td class="num">${p.recent_rating == null ? "N/D" : num(p.recent_rating, 2)}</td><td>${esc(p.sample?.label || "N/D")}${p.valid_form_games ? `<small class="table-subline">${num(p.valid_form_games)} atuações · ${num(p.recent_appearances)} recentes</small>` : ""}</td><td class="num">${m.appearances ? `${num(m.npk_goals)} / ${num(m.assists)}` : "N/D"}<small class="table-subline">${m.appearances ? `${num(m.appearances)} jogos · ${esc(m.sample?.label || "N/D")}` : "NPK G / A · MatchStats"}</small></td><td class="num">${m.npk_expected_goals == null ? "N/D" : num(m.npk_expected_goals, 2)} / ${m.expected_assists == null ? "N/D" : num(m.expected_assists, 2)}<small class="table-subline">xG / xA</small></td><td class="num">${m.appearances ? num(m.shots) : "N/D"}<small class="table-subline">${m.shot_accuracy_pct == null ? "N/D" : `${num(m.shot_accuracy_pct, 1)} % no alvo`}</small></td><td class="num">${m.pass_accuracy_pct == null ? "N/D" : `${num(m.pass_accuracy_pct, 1)} %`}</td><td class="num">${m.appearances ? `${num(m.tackles)} / ${num(m.interceptions)}` : "N/D"}<small class="table-subline">desarmes / interceptações</small></td><td class="num">${m.appearances ? `${num(m.blocks)} / ${num(m.clearances)}` : "N/D"}<small class="table-subline">bloqueios / cortes</small></td><td class="num">${m.appearances ? `${num(m.saves)} / ${num(m.goals_conceded)}` : "N/D"}<small class="table-subline">defesas / gols sofridos</small></td><td>${esc(p.moment || "N/D")}</td><td>${esc(p.recommendation || "N/D")}</td></tr>`; }).join("");
    const posRows = (d.position_comparisons || []).map((r) => `<tr><td>${esc(r.position)}</td><td class="num">${num(r.players)}</td><td class="num">${num(r.matches)}</td><td class="num">${num(r.minutes)}</td><td class="num">${r.average_rating == null ? "N/D" : num(r.average_rating, 2)}</td><td class="num">${r.goals_per90 == null ? "N/D" : num(r.goals_per90, 2)}</td><td class="num">${r.xg_per90 == null ? "N/D" : num(r.xg_per90, 2)}</td><td>${esc(r.sample?.label || "N/D")}</td></tr>`).join("");
    const fnRows = (d.function_comparisons || []).map((r) => `<tr><td>${esc(r.position)}</td><td class="num">${num(r.players)}</td><td class="num">${num(r.matches)}</td><td class="num">${num(r.minutes)}</td><td class="num">${r.average_rating == null ? "N/D" : num(r.average_rating, 2)}</td><td class="num">${r.goals_per90 == null ? "N/D" : num(r.goals_per90, 2)}</td><td>${esc(r.sample?.label || "N/D")}</td></tr>`).join("");
    const identity = d.team_identity || {}, tm = identity.metrics || {};
    const profileRows = (identity.opponent_profiles || []).map((item) => `<div class="commission-profile-card"><strong>${esc(item.opponent_profile)}</strong><span>${item.reading === "maior_facilidade_observada" ? "Melhor desempenho" : item.reading === "maior_dificuldade_observada" ? "Maior dificuldade" : "Sem comparação"}</span><small>${num(item.matches)} jogos · ${num(item.points_per_match, 2)} pts/jogo · saldo ${num(item.goal_difference_per_match, 2)}/jogo</small></div>`).join("");
    const savedView = commissionSavedPresentation(reportCache, Number(d.snapshot_id));
    const retroactiveBatch = `<section class="card pad commission-retroactive"><div class="card-title-row"><div><h3 class="card-title">${tr("retroTitle")}</h3><p class="chart-note">${tr("retroHelp")}</p></div><button class="button primary" data-retroactive-reports data-season-index="${num(d.selectedSeasonIndex)}">${tr("retroStart")}</button></div><div data-retroactive-progress class="commission-report-output" aria-live="polite"></div></section>`;
    const p2Language = atlasLanguage();
    const p2Words = p2Language === "en-GB" ? {
        overview: "Technical Commission · Season overview", npkxg: "NPK-xG / match", shots: "Shots / match", passes: "Pass accuracy", tackles: "Tackles / match", comparisons: "Position comparisons", comparable: "players with usable samples", team: "Observed team indicators", sample: "Sample coverage", recent: "Recently completed fixtures", recentNote: "Recorded results; not a tactical classification", form: "Player form relative to season", formNote: "Last five valid appearances versus season rating; minimum usable sample", up: "Above season average", down: "Below season average", steady: "No qualifying player in this group", insights: "Technical interpretation", insightsNote: "Saved report; all AI claims retain source references", action: "Refresh staff reading", generate: "Generate staff reading", hint: "No supported team report yet. The statistical view remains available.", pos: "By registered position", observed: "By observed match position", compNote: "Ordered by minutes, not ranked by quality; small samples must not justify conclusions", details: "Opponent shot-volume cohorts", detailsNote: "Descriptive cohorts only; not opponent tactics or a causal explanation", method: "Coverage, data quality and statistical detail", full: "MatchStats and player comparison tables", recentStatus: "Detailed FC26 match data", basicStatus: "Basic result only", matches: "matches", min: "min", rating: "Rating", coverage: "Detailed matches", noRecent: "No completed matches available in this scope.", noCompare: "No position observations in this scope.", noReport: "Report not yet available", notReady: "A saved report needs refresh after new source data.", review: "Some claims need review; check the underlying sources."
    } : p2Language === "es-ES" ? {
        overview: "Comisión técnica · Temporada", npkxg: "NPK-xG / partido", shots: "Remates / partido", passes: "Precisión de pase", tackles: "Entradas / partido", comparisons: "Comparaciones por posición", comparable: "jugadores con muestra utilizable", team: "Indicadores observados", sample: "Cobertura de la muestra", recent: "Partidos registrados recientemente", recentNote: "Resultados registrados; no son etiquetas tácticas", form: "Forma individual frente a la temporada", formNote: "Últimas cinco actuaciones válidas frente a la nota de temporada, con muestra mínima", up: "Por encima de la media", down: "Por debajo de la media", steady: "Sin jugadores con muestra y diferencia suficientes", insights: "Interpretación técnica", insightsNote: "Informe guardado; afirmaciones con fuentes", action: "Actualizar análisis", generate: "Generar análisis", hint: "Aún no hay un informe de equipo sustentado. Las estadísticas siguen disponibles.", pos: "Por posición registrada", observed: "Por posición observada", compNote: "Ordenado por minutos, no por calidad; muestras pequeñas no prueban rendimiento", details: "Grupos por remates rivales", detailsNote: "Solo descripción; no implica táctica ni causalidad", method: "Cobertura, calidad de datos y detalle estadístico", full: "Tablas completas de MatchStats y jugadores", recentStatus: "Partido FC26 detallado", basicStatus: "Solo resultado básico", matches: "partidos", min: "min", rating: "Nota", coverage: "Partidos detallados", noRecent: "Sin partidos finalizados en este recorte.", noCompare: "Sin posiciones registradas en este recorte.", noReport: "Informe todavía no disponible", notReady: "El informe guardado necesita actualizarse tras nuevos datos.", review: "Algunas afirmaciones requieren revisión; consulte las fuentes."
    } : {
        overview: "Comissão Técnica · Panorama da temporada", npkxg: "NPK-xG / jogo", shots: "Finalizações / jogo", passes: "Precisão de passes", tackles: "Desarmes / jogo", comparisons: "Comparações por posição", comparable: "atletas com amostra utilizável", team: "Indicadores coletivos observados", sample: "Cobertura da amostra", recent: "Últimas partidas registradas", recentNote: "Resultados registrados, sem classificação tática inferida", form: "Forma individual em contexto", formNote: "Até cinco atuações válidas versus média da temporada, com amostra utilizável", up: "Acima da própria média", down: "Abaixo da própria média", steady: "Nenhum jogador com amostra e diferença suficientes neste grupo", insights: "Leitura da Comissão Técnica", insightsNote: "Relatório salvo; conclusões com referências às evidências", action: "Atualizar leitura", generate: "Gerar leitura", hint: "Ainda não há interpretação coletiva validada. As estatísticas permanecem disponíveis.", pos: "Por posição cadastrada", observed: "Por posição observada na partida", compNote: "Ordenado por minutos, não por qualidade; amostras pequenas não comprovam desempenho", details: "Recortes por volume de chutes adversários", detailsNote: "Comparação descritiva; não determina a tática do adversário nem prova causalidade", method: "Cobertura, qualidade e detalhes estatísticos", full: "Tabelas completas do elenco e das posições", recentStatus: "MatchStats detalhado", basicStatus: "Apenas resultado básico", matches: "partidas", min: "min", rating: "Nota", coverage: "Partidas detalhadas", noRecent: "Nenhuma partida concluída disponível neste recorte.", noCompare: "Sem observações de posição válidas neste recorte.", noReport: "Relatório ainda indisponível", notReady: "O relatório salvo precisa ser atualizado após mudanças nos dados.", review: "Algumas afirmações exigem revisão; consulte as fontes."
    };
    const p2MetricItems = [
        { key: "npk_xg_per_match", label: p2Words.npkxg, precision: 2 },
        { key: "shots_per_match", label: p2Words.shots, precision: 1 },
        { key: "pass_accuracy_pct", label: p2Words.passes, precision: 1, suffix: "%" },
        { key: "tackles_per_match", label: p2Words.tackles, precision: 1 },
        { key: "possession_share_pct", label: temporalText("averagePossession"), precision: 2, suffix: "%" }
    ];
    const p2MetricsPanel = `<section class="commission-p2-metrics" aria-label="${esc(p2Words.team)}">${p2MetricItems.map(item => {
        const value = tm[item.key];
        const sample = identity.metric_coverage?.[item.key];
        const source = item.key === "possession_share_pct" ? temporalText("savedMatches") : p2Words.coverage;
        const coverageText = sample ? `${num(sample.covered_matches)}/${num(sample.completed_matches)} ${source}` : p2Words.sample;
        return `<article class="commission-p2-metric"><span>${esc(item.label)}</span>
            <strong>${value == null ? "N/D" : num(value, item.precision) + (item.suffix || "")}</strong>
            <small>${esc(coverageText)}</small></article>`;
    }).join("")}</section>`;
    const p2UsablePlayers = players.filter((p) => p.sample?.usable === true && p.recent_delta != null && p.season_rating != null && p.recent_rating != null);
    const p2Rising = p2UsablePlayers.filter((p) => Number(p.recent_delta) >= 0.3).sort((a, b) => Number(b.recent_delta) - Number(a.recent_delta)).slice(0, 5);
    const p2Falling = p2UsablePlayers.filter((p) => Number(p.recent_delta) <= -0.3).sort((a, b) => Number(a.recent_delta) - Number(b.recent_delta)).slice(0, 5);
    const p2FormRows = (items) => items.length ? items.map((p) => `<article class="commission-p2-form-row"><div class="commission-p2-form-player"><strong>${playerLink(p.player_ea_id, p.display_name)}</strong><small>${esc(p.position || "N/D")} · ${num(p.valid_form_games)} ${esc(p2Words.matches)} · ${esc(p.sample?.label || "N/D")}</small></div><div class="commission-p2-form-numbers"><strong>${num(p.recent_rating, 2)}</strong><small>${num(p.season_rating, 2)} ${esc(p2Words.rating)} · ${p.recent_delta > 0 ? "+" : ""}${num(p.recent_delta, 2)}</small></div></article>`).join("") : `<p class="muted commission-p2-empty">${esc(p2Words.steady)}</p>`;
    const p2RecentMatches = completedMatches.slice(0, 5);
    const p2RecentList = p2RecentMatches.length ? p2RecentMatches.map((m) => `<article class="commission-p2-fixture"><span class="commission-p2-fixture-date">${dateText(m.date)}</span><div><strong>${matchLink(m.fixture_id, `${m.home || "?"} × ${m.away || "?"}`)}</strong><small>${esc(m.competition || "")}</small></div><strong class="commission-p2-score">${m.home_score != null && m.away_score != null ? `${num(m.home_score)}–${num(m.away_score)}` : "N/D"}</strong><small class="commission-p2-fixture-source">${esc(m.detailed_stats_available ? p2Words.recentStatus : p2Words.basicStatus)}</small></article>`).join("") : `<p class="muted commission-p2-empty">${esc(p2Words.noRecent)}</p>`;
    const p2PositionGroups = (d.position_comparisons || []).filter((item) => Number(item.minutes || 0) > 0).sort((a, b) => Number(b.minutes) - Number(a.minutes)).slice(0, 6);
    const p2ObservedGroups = (d.function_comparisons || []).filter((item) => Number(item.minutes || 0) > 0).sort((a, b) => Number(b.minutes) - Number(a.minutes)).slice(0, 6);
    const p2ComparisonRows = (items) => {
        const maxMinutes = Math.max(1, ...items.map((item) => Number(item.minutes || 0)));
        return items.length ? items.map((item) => `<article class="commission-p2-position"><div><strong>${esc(item.position || "N/D")}</strong><small>${num(item.matches)} jogos · ${num(item.minutes)} ${esc(p2Words.min)} · ${esc(item.sample?.label || "N/D")}</small></div><div class="commission-p2-position-value"><strong>${item.average_rating == null ? "N/D" : num(item.average_rating, 2)}</strong><small>${esc(p2Words.rating)}</small></div><div class="commission-p2-position-bar"><i style="width:${Math.max(0, Math.min(100, Number(item.minutes || 0) * 100 / maxMinutes)).toFixed(1)}%"></i></div></article>`).join("") : `<p class="muted commission-p2-empty">${esc(p2Words.noCompare)}</p>`;
    };
    const p2Coverage = `<section class="grid metrics analysis-metrics">${metric("Players on squad", num(coverage.squad_players), "selected snapshot")}${metric("With match ratings", num(coverage.players_with_performances), "player level")}${metric("MatchStats coverage", `${num(coverage.detailed_matches)} / ${num(coverage.completed_team_matches)}`, `${coverage.detailed_match_coverage_pct == null ? "N/D" : num(coverage.detailed_match_coverage_pct, 1) + " %"} completed team matches`)}${metric("MatchStats player rows", num(coverage.detailed_player_rows), "complete linked exports")}</section>`;
    const roleRows = players.map((p) => {
        const observed = p.observed_roles || [], rival = p.functional_rival || {};
        const role = observed.length ? `${esc(observed[0].position)}<small class="table-subline">${num(observed[0].matches)} jogos · ${num(observed[0].minutes)} min · ${observed[0].average_rating == null ? "N/D" : num(observed[0].average_rating, 2)} nota</small>` : "N/D";
        const peer = rival.status === "comparable" ? `${playerLink(rival.player_ea_id, rival.display_name)}<small class="table-subline">${num(rival.matches)} jogos · ${num(rival.minutes)} min · ${num(rival.average_rating, 2)} nota</small>` : "N/D — sem par elegível";
        return `<tr><td>${playerLink(p.player_ea_id, p.display_name)}</td><td>${positionBadge(p.position)}</td><td>${role}</td><td>${peer}</td><td>${esc(p.hierarchy_label || "N/D")}<small class="table-subline">Decisão de vaga: abstenção</small></td></tr>`;
    });
    const roleTable = `<details class="commission-p2-secondary"><summary>Função e concorrência do elenco</summary><section class="card"><header class="card-header"><div><h2>Função e concorrência</h2><p>Posição observada por atuação confiável; rival exige 450 min e 5 jogos na mesma função.</p></div></header>${table([{ label: "Jogador" }, { label: "Cadastrada" }, { label: "Observada" }, { label: "Rival comparável" }, { label: "Hierarquia" }], roleRows)}</section></details>`;
    return `<div class="commission-p2">
      <header class="commission-p2-hero card"><div class="commission-p2-hero-copy"><span class="commission-p2-eyebrow">${esc(p2Words.overview)} · ${esc(d.selectedSeasonLabel || "")}</span><h2>${esc(d.managed_team_name || identity.team_name || "Equipe selecionada")}</h2><p>${identity.style_sample_sufficient ? "Leitura estatística de indicadores observados na temporada. A IA interpreta o contexto e informa as limitações de cada conclusão." : esc(identity.sample_note || "Amostra insuficiente para caracterizar o desempenho coletivo com segurança.")}</p></div><div class="commission-p2-hero-meta"><span class="commission-p2-state">${esc(p2Words.sample)}</span><strong>${num(identity.detailed_matches)} <small>/ ${num(identity.completed_matches)}</small></strong><span>${identity.coverage_pct == null ? "N/D" : num(identity.coverage_pct, 1) + " %"} ${esc(p2Words.coverage.toLowerCase())}</span></div></header>
      ${p2MetricsPanel}
      ${roleTable}
      <div class="commission-p2-main"><div class="commission-p2-left">
        <section class="card commission-p2-signal-panel"><header class="card-header"><div><h2>${esc(p2Words.form)}</h2><p>${esc(p2Words.formNote)}</p></div><span>${num(p2UsablePlayers.length)} ${esc(p2Words.comparable)}</span></header><div class="commission-p2-form-columns"><section class="commission-p2-form-group positive"><h3>${esc(p2Words.up)}</h3>${p2FormRows(p2Rising)}</section><section class="commission-p2-form-group negative"><h3>${esc(p2Words.down)}</h3>${p2FormRows(p2Falling)}</section></div></section>
        <section class="card commission-p2-recent"><header class="card-header"><div><h2>${esc(p2Words.recent)}</h2><p>${esc(p2Words.recentNote)}</p></div></header><div class="commission-p2-fixtures">${p2RecentList}</div></section>
      </div><div class="commission-p2-right">
        <section class="card commission-p2-ai" data-commission-card><header class="card-header"><div><h2>${esc(p2Words.insights)}</h2><p>${esc(p2Words.insightsNote)}</p></div><span data-commission-cache-state class="status-badge ${savedView.tone}">${esc(savedView.label)}</span></header><div class="card-body">
          <p data-commission-cache-note class="commission-p2-ai-warning" ${savedView.note ? "" : "hidden"}>${esc(savedView.note)}</p>
          <p data-commission-cache-review class="commission-p2-ai-warning" ${savedView.review ? "" : "hidden"}>${esc(savedView.review)}</p>
          <div data-commission-report-output data-report-slot="commission-team" class="commission-report-output" aria-live="polite">${savedView.body}</div>
          <button class="button primary" data-commission-report data-sport-reading data-report-target="commission-team" data-mode="team_identity" data-snapshot-id="${Number(d.snapshot_id)}" data-force-refresh="${savedView.status === "ready" ? "1" : "0"}" ${savedView.status === "unavailable" ? "hidden" : ""}>${esc(savedView.action)}</button>
          <button class="button" data-commission-cache-retry data-snapshot-id="${Number(d.snapshot_id)}" ${savedView.status !== "unavailable" ? "hidden" : ""}>${esc(savedView.retry)}</button>
        </div></section>
      </div></div>
      <section class="card commission-p2-position-section"><header class="card-header"><div><h2>${esc(p2Words.comparisons)}</h2><p>${esc(p2Words.compNote)}</p></div></header><div class="commission-p2-position-columns"><section><h3>${esc(p2Words.pos)}</h3>${p2ComparisonRows(p2PositionGroups)}</section><section><h3>${esc(p2Words.observed)}</h3>${p2ComparisonRows(p2ObservedGroups)}</section></div></section>
      <details class="commission-advanced"><summary>Defensive context · observed and estimated</summary><div class="commission-advanced-body grid">${defenseContextView(d.defenseContext)}</div></details>
      <details class="commission-p2-secondary"><summary>${esc(p2Words.details)}</summary><section class="card"><header class="card-header"><div><h2>${esc(p2Words.details)}</h2><p>${esc(p2Words.detailsNote)}</p></div></header><div class="card-body commission-profile-grid">${profileRows || `<p class="muted">Ainda não há pelo menos cinco partidas por perfil comparável.</p>`}</div><p class="data-note">Comparação por volume de finalizações do adversário e resultado registrado. Relação observada não comprova causa nem define tática.</p></section></details>
      <details class="commission-advanced"><summary>Elenco, comparações de posição e ferramentas sob demanda</summary><div class="commission-advanced-body"><section class="card"><header class="card-header"><h2>Professional squad · ${esc(d.managed_team_name || "selected career")}</h2><span>${esc(d.selectedSeasonLabel || "snapshot data")}</span></header>${rows ? table([{ label: "Player" }, { label: "Pos.", cls: "center" }, { label: "Hierarchy" }, { label: "Min", cls: "num" }, { label: "Season rating", cls: "num" }, { label: "Last five", cls: "num" }, { label: "Sample" }, { label: "NPK G / A", cls: "num" }, { label: "NPK-xG / xA", cls: "num" }, { label: "Shots", cls: "num" }, { label: "Pass accuracy", cls: "num" }, { label: "Tackles / Int.", cls: "num" }, { label: "Blocks / clearances", cls: "num" }, { label: "Saves / conceded", cls: "num" }, { label: "Form" }, { label: "Commission note" }], rows) : '<div class="card-body muted">No professional match ratings are recorded for this snapshot.</div>'}</section><section class="grid two-col"><section class="card"><header class="card-header"><h2>Position comparison · registered role</h2></header>${posRows ? table([{ label: "Position" }, { label: "Players", cls: "num" }, { label: "Match rows", cls: "num" }, { label: "Min", cls: "num" }, { label: "Rating", cls: "num" }, { label: "NPK G / 90", cls: "num" }, { label: "xG / 90", cls: "num" }, { label: "Sample" }], posRows) : '<div class="card-body muted">No comparable MatchStats samples.</div>'}</section><section class="card"><header class="card-header"><h2>Observed function comparison</h2></header>${fnRows ? table([{ label: "Position" }, { label: "Players", cls: "num" }, { label: "Match rows", cls: "num" }, { label: "Min", cls: "num" }, { label: "Rating", cls: "num" }, { label: "NPK G / 90", cls: "num" }, { label: "Sample" }], fnRows) : '<div class="card-body muted">N/D — no reliable observed match position.</div>'}</section></section><section class="card pad commission-studio"><div class="card-title-row"><div><h3 class="card-title">Report on demand</h3><p class="chart-note">Match, player and upcoming-fixture reports are saved by career and source facts, then reused when those facts are unchanged.</p></div><span class="status-badge">${esc(commissionConfiguredProviderLabel())}</span></div><div class="commission-studio-controls"><label class="page-filter"><span>Analysis</span><select data-commission-mode><option value="match">Review completed match</option><option value="player">Review a player</option><option value="next_match">Prepare upcoming match</option></select></label><label class="page-filter" data-commission-fixture-wrap><span>Match</span><select data-commission-fixture>${reportMatchOptions || '<option value="">No completed matches</option>'}</select></label><label class="page-filter" data-commission-next-wrap hidden><span>Upcoming fixture</span><select data-commission-next-fixture>${reportNextOptions || '<option value="">No upcoming fixture</option>'}</select></label><label class="page-filter" data-commission-player-wrap hidden><span>Player</span><select data-commission-player>${reportPlayerOptions || '<option value="">No professional players</option>'}</select></label><button class="button" data-commission-report data-snapshot-id="${rawId(d.snapshot_id)}">Generate report</button></div><div data-commission-report-output class="commission-report-output" aria-live="polite"></div></section><div class="grid two-col analysis-grid"><section class="card pad"><h3 class="card-title">Sample rules</h3><p class="chart-note">Usable: 300+ minutes and 3+ appearances. Reliable: 450+ minutes and 5+ appearances. Form uses up to five valid appearances weighted by minutes. Hierarchy stays N/D when not recorded.</p></section><section class="card pad"><h3 class="card-title">Coverage</h3><p class="chart-note">${esc(coverage.detailed_metric_scope || "MatchStats coverage unavailable.")} ${coverage.detailed_match_coverage_pct == null ? "N/D" : `${num(coverage.detailed_match_coverage_pct, 1)} %`} (${num(coverage.detailed_matches)} of ${num(coverage.completed_team_matches)} completed matches). Missing metrics stay N/D; youth 5x5 remains separate.</p></section></div></div></details>
      <details class="commission-p2-secondary commission-p2-process"><summary>Processamento histórico e ferramentas de auditoria</summary><div class="commission-p2-process-body">${retroactiveBatch}<section class="card pad"><h3 class="card-title">${esc(p2Words.method)}</h3>${p2Coverage}<div class="commission-p2-audit-metrics"><div>Passes / jogo: <b>${tm.passes_per_match == null ? "N/D" : num(tm.passes_per_match, 1)}</b></div><div>Dribles completos / jogo: <b>${tm.dribbles_completed_per_match == null ? "N/D" : num(tm.dribbles_completed_per_match, 1)}</b></div><div>Cruzamentos tentados / jogo: <b>${tm.crosses_attempted_per_match == null ? "N/D" : num(tm.crosses_attempted_per_match, 1)}</b></div><div>Passes em profundidade / jogo: <b>${tm.through_passes_per_match == null ? "N/D" : num(tm.through_passes_per_match, 1)}</b></div><div>Interceptações / jogo: <b>${tm.interceptions_per_match == null ? "N/D" : num(tm.interceptions_per_match, 1)}</b></div><div>Cobertura detalhada: <b>${coverage.detailed_match_coverage_pct == null ? "N/D" : num(coverage.detailed_match_coverage_pct, 1) + " %"}</b></div></div><p class="data-note">Pressão, altura da linha e formação tática exigem fonte própria. Nenhuma inferência é apresentada como observação direta.</p></section></div></details>
    </div>`;
}
function defenseContextView(defense) {
    if (!defense?.available)
        return `<section class="card pad"><h3 class="card-title">Defensive context</h3><p class="chart-note">No linked FC26 fixtures are available for this period.</p></section>`;
    const coverage = defense.coverage || {}, players = defense.players || [], sectors = defense.sectors || [], pairs = defense.pairs || [];
    const directCell = (row, key) => { const item = row.direct?.[key]; return item?.fixtures ? `${num(item.total)}<small class="table-subline">${item.per90 == null ? "–" : `${num(item.per90, 2)} / 90`} · ${num(item.fixtures)} fixtures</small>` : "–"; };
    const contextCell = (row, key, sampleKey, digits = 2) => { const context = row.estimatedContext || {}, value = context.metrics?.[key], sample = context.sample?.[sampleKey]; return value == null ? "–" : `${num(value, digits)}<small class="table-subline">${num(sample?.fixtures || 0)} fixtures · ${num(sample?.minutes || 0)} min</small>`; };
    const directRows = players.filter((row) => Object.values(row.direct || {}).some((item) => item.fixtures)).map((row) => `<tr><td>${playerLink(row.playerEaId, row.displayName || `Player ${row.playerEaId}`)}</td><td>${esc((row.observedPositions || []).join(", ") || "position not confirmed")}</td><td class="num">${directCell(row, "tackles")}</td><td class="num">${directCell(row, "interceptions")}</td><td class="num">${directCell(row, "blocks")}</td><td class="num">${directCell(row, "clearances")}</td></tr>`);
    const contextRows = players.filter((row) => row.estimatedContext?.observedDefensiveMinutes > 0).map((row) => `<tr><td>${playerLink(row.playerEaId, row.displayName || `Player ${row.playerEaId}`)}<small class="table-subline">${esc((row.observedSectors || []).join(", "))}</small></td><td class="num">${num(row.estimatedContext.observedDefensiveMinutes)}</td><td class="num">${contextCell(row, "xgaPer90Estimated", "xga")}</td><td class="num">${contextCell(row, "shotsPer90Estimated", "shots")}</td><td class="num">${contextCell(row, "cleanSheetExposurePctEstimated", "cleanSheet", 1)}</td></tr>`);
    const sectorText = atlasLanguage() === "pt-BR" ? {
        title: "Setores defensivos", available: "Há setores qualificados", unavailable: "Sem setor qualificado",
        sector: "Setor", players: "Atletas", fixtures: "Partidas com xGA", minutes: "Minutos dos atletas com xGA",
        xga: "xGA estimado / 90", sample: "Amostra", qualified: "Qualificado", below: "Abaixo do limiar",
        note: "Somam-se os minutos dos atletas do setor em cada partida com xGA disponível. O limiar exige 270 minutos e três partidas distintas; abaixo dele, os indicadores permanecem indisponíveis.",
        centre_back: "Zaga", fullback: "Laterais", defensive_midfield: "Volantes",
    } : atlasLanguage() === "es-ES" ? {
        title: "Sectores defensivos", available: "Hay sectores cualificados", unavailable: "Sin sector cualificado",
        sector: "Sector", players: "Jugadores", fixtures: "Partidos con xGA", minutes: "Minutos de jugadores con xGA",
        xga: "xGA estimado / 90", sample: "Muestra", qualified: "Cualificado", below: "Bajo el umbral",
        note: "Se suman los minutos de los jugadores del sector en cada partido con xGA disponible. El umbral exige 270 minutos y tres partidos distintos; por debajo, los indicadores no están disponibles.",
        centre_back: "Centrales", fullback: "Laterales", defensive_midfield: "Mediocentros defensivos",
    } : {
        title: "Defensive sectors", available: "Qualified sectors available", unavailable: "No qualified sector",
        sector: "Sector", players: "Players", fixtures: "xGA fixtures", minutes: "Player minutes with xGA",
        xga: "Estimated xGA / 90", sample: "Sample", qualified: "Qualified", below: "Sample below threshold",
        note: "Player minutes in the sector are added for each fixture with available xGA. The threshold requires 270 minutes and three distinct fixtures; indicators remain unavailable below it.",
        centre_back: "Centre backs", fullback: "Fullbacks", defensive_midfield: "Defensive midfield",
    };
    const sectorNames = { centre_back: sectorText.centre_back, fullback: sectorText.fullback, defensive_midfield: sectorText.defensive_midfield };
    const sectorRows = sectors.map((row) => {
        const sample = row.estimatedContext?.sample?.xga || {}, threshold = row.qualificationMinutes ?? 270;
        const minutes = sample.minutes || 0;
        const roundedBelow = row.qualified === false && sample.fixtures >= (row.qualificationFixtures ?? 3) && minutes >= threshold;
        const minuteText = roundedBelow ? `&lt; ${num(threshold)}` : num(minutes);
        return `<tr><td>${esc(sectorNames[row.sector] || row.sector)}</td><td class="num">${num(row.playerCount)}</td><td class="num">${num(sample.fixtures || 0)}</td><td class="num">${minuteText}</td><td class="num">${row.qualified ? num(row.estimatedContext?.metrics?.xgaPer90Estimated, 2) : "–"}</td><td>${row.qualified ? statusBadge(sectorText.qualified, "good") : statusBadge(sectorText.below, "amber")}</td></tr>`;
    });
    const names = new Map(players.map((row) => [Number(row.playerEaId), row.displayName || `Player ${row.playerEaId}`]));
    const pairRows = pairs.map((row) => `<tr><td>${playerLink(row.firstPlayerEaId, names.get(Number(row.firstPlayerEaId)) || String(row.firstPlayerEaId))} + ${playerLink(row.secondPlayerEaId, names.get(Number(row.secondPlayerEaId)) || String(row.secondPlayerEaId))}</td><td class="num">${num(row.sameFixtureCount)}</td><td class="num">${num(row.overlapUpperBoundMinutes)}</td><td>${row.referenceUpperBoundReached ? "Upper bound ≥180 min" : "Upper bound <180 min"}</td></tr>`);
    return `<section class="card pad"><div class="card-title-row"><div><h3 class="card-title">Defensive context</h3><p class="chart-note">Direct FC26 actions and team context estimated from observed position and minutes</p></div>${statusBadge(`${num(coverage.linkedFixtures || 0)} linked fixtures`, "good")}</div><div class="grid metrics compact">${metric("xGA coverage", `${num(coverage.xgaFixtures || 0)} / ${num(coverage.linkedFixtures || 0)}`, "opponent total xG")}${metric("Observed defensive rows", num(coverage.trustedDefensiveRows || 0), "trusted position + positive minutes")}${metric("Position unavailable", num(coverage.withoutTrustedPosition || 0), "not assigned to a sector")}${metric("Minutes unavailable", num(coverage.withoutMinutes || 0), "excluded from estimated exposure")}${metric("Team rows excluded", num(coverage.excludedMissingTeamRows || 0), "managed or opponent row missing")}</div><p class="data-note">${esc(defense.interpretationLimit || "")}</p></section>
      <details class="card pad"><summary>Individual defensive actions · ${num(directRows.length)} players</summary><p class="data-note">Recorded FC26 events. Values per 90 require minutes in every contributing row.</p>${directRows.length ? table([{ label: "Player" }, { label: "Observed position" }, { label: "Tackles", cls: "num" }, { label: "Interceptions", cls: "num" }, { label: "Blocks", cls: "num" }, { label: "Clearances", cls: "num" }], directRows) : '<p class="card-body muted">No direct defensive actions in linked exports.</p>'}</details>
      <details class="card pad"><summary>Estimated individual exposure · ${num(contextRows.length)} defenders</summary>${contextRows.length ? table([{ label: "Player" }, { label: "Observed min", cls: "num" }, { label: "Opponent xGA / 90", cls: "num" }, { label: "Opponent shots / 90", cls: "num" }, { label: "Clean-sheet exposure %", cls: "num" }], contextRows) : '<p class="card-body muted">No rows have both trusted defensive position and minutes.</p>'}<p class="data-note">Team totals weighted by each player’s minutes. These values do not identify events that occurred while the player was on the pitch.</p></details>
      <section class="card"><header class="card-header"><h2>${esc(sectorText.title)}</h2><span>${esc(defense.sectorPanelAvailable ? sectorText.available : sectorText.unavailable)}</span></header><p class="card-body muted">${esc(sectorText.note)}</p>${table([{ label: sectorText.sector }, { label: sectorText.players, cls: "num" }, { label: sectorText.fixtures, cls: "num" }, { label: sectorText.minutes, cls: "num" }, { label: sectorText.xga, cls: "num" }, { label: sectorText.sample }], sectorRows)}</section>
      <details class="card pad"><summary>Same-fixture defensive pairs · ${num(pairs.length)}</summary><p class="data-note">Both players appeared in the same fixture. The smaller of their recorded minutes is an upper bound, not minutes played together; substituted players may never have overlapped.</p>${pairRows.length ? table([{ label: "Players" }, { label: "Same fixtures", cls: "num" }, { label: "Overlap upper bound (min)", cls: "num" }, { label: "Reference threshold" }], pairRows) : '<p class="muted">No same-fixture pair has reliable defensive position and minutes.</p>'}</details>`;
}
function analysisMatchSummary(mi) {
    if (!mi?.available)
        return `<section class="card pad"><div class="card-title-row"><h3 class="card-title">FC26 match data</h3>${statusBadge("No detailed matches yet", "amber")}</div><p class="chart-note">Once validated match exporter data is linked, xG/xA, shots, passing, duels and other performance metrics appear here.</p></section>`;
    const f = mi.team?.for || {}, a = mi.team?.against || {};
    const coverage = mi.coveragePct == null ? `${num(mi.matchesCovered)} detailed matches` : `${num(mi.matchesCovered)} / ${num(mi.totalCompletedMatches)} matches · ${num(mi.coveragePct, 0)} %`;
    const xgField = f.expected_goals_derived_per_match != null && a.expected_goals_derived_per_match != null ? "expected_goals_derived_per_match" : "npk_expected_goals_per_match";
    const xgComparable = f[xgField] != null && a[xgField] != null;
    return `<section class="card pad"><div class="card-title-row"><div><h3 class="card-title">FC26 match data</h3><span>${coverage}</span></div>${statusBadge("Direct FC26 data", "good")}</div><div class="grid metrics compact">${metric(xgField === "expected_goals_derived_per_match" ? "Team xG / match" : "NPK-xG / match", `${num(f[xgField], 2)} : ${num(a[xgField], 2)}`, `${xgComparable ? num(f[xgField] - a[xgField], 2) : "–"} difference`, "green")}${metric("xA / match", `${num(f.expected_assists_per_match, 2)} : ${num(a.expected_assists_per_match, 2)}`, `FC26 direct · ${num(f.metricCoverage?.expected_assists || 0)}/${num(f.matches)} : ${num(a.metricCoverage?.expected_assists || 0)}/${num(a.matches)} matches covered`, "blue")}${metric("Shots / match", `${num(f.shots_per_match, 1)} : ${num(a.shots_per_match, 1)}`, `xG/shot ${num(f.xg_per_shot, 3)} : ${num(a.xg_per_shot, 3)}`)}${metric("Pass accuracy", `${num(f.pass_accuracy_pct_derived, 1)} %`, `${num(a.pass_accuracy_pct_derived, 1)} % opponent`)}${metric("Possession balance / match", `${num(f.possession_won_per_match, 1)} / ${num(f.possession_lost_per_match, 1)}`, `opponent ${num(a.possession_won_per_match, 1)} / ${num(a.possession_lost_per_match, 1)}`)}${metric("Duels", f.combined_duel_success_pct == null ? "–" : `${num(f.combined_duel_success_pct, 1)} %`, a.combined_duel_success_pct == null ? "–" : `${num(a.combined_duel_success_pct, 1)} % opponent`)}</div></section>`;
}
function analysisMatchIntelligence(d) {
    const mi = d.matchIntelligence || {};
    if (!mi.available)
        return `<div class="grid">${analysisMatchSummary(mi)}${defenseContextView(d.defenseContext)}</div>`;
    const f = mi.team?.for || {}, a = mi.team?.against || {}, players = (mi.players || []).slice();
    const leaders = [
        ["NPK-xG", "npk_expected_goals", 2], ["xA", "expected_assists", 2], ["Key passes", "key_passes", 0], ["Possession won", "possession_won", 0], ["Interceptions", "interceptions", 0], ["Avg. rating", "average_game_rating", 2]
    ];
    const trendPoints = (mi.trends || []).map((t) => ({ ...t, season_label: dateText(t.date) }));
    const venue = mi.splits?.venue || {}, home = venue.home || {}, away = venue.away || {};
    const competitionSplits = mi.splits?.competitions || [];
    const competitionSplitTable = competitionSplits.length ? `<section class="card"><header class="card-header"><div><h2>Competition profiles</h2><p>Per-match values rather than raw totals</p></div><span>${num(competitionSplits.length)} competitions</span></header>${table([{ label: "Competition" }, { label: "Matches", cls: "num" }, { label: "NPK-xG / match", cls: "num" }, { label: "Shots / match", cls: "num" }, { label: "xG / shot", cls: "num" }, { label: "Duels", cls: "num" }], competitionSplits.map((c) => `<tr><td><strong>${esc(c.competitionName || "–")}</strong></td><td class="num">${num(c.matches)}</td><td class="num">${num(c.for?.npk_expected_goals_per_match, 2)} : ${num(c.against?.npk_expected_goals_per_match, 2)}</td><td class="num">${num(c.for?.shots_per_match, 1)} : ${num(c.against?.shots_per_match, 1)}</td><td class="num">${num(c.for?.xg_per_shot, 3)} : ${num(c.against?.xg_per_shot, 3)}</td><td class="num">${c.for?.combined_duel_success_pct == null ? "–" : `${num(c.for.combined_duel_success_pct, 1)} %`}</td></tr>`))}</section>` : "";
    return `<div class="grid">${analysisMatchSummary(mi)}${defenseContextView(d.defenseContext)}<div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">NPK-xG per match</h3><span>for / against</span></div>${simpleBarChart(trendPoints, [{ key: "npkXgFor", label: "NPK-xG for" }, { key: "npkXgAgainst", label: "NPK-xG against" }])}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Five-match underlying trend</h3><span>rolling NPK-xG balance</span></div>${simpleBarChart(trendPoints, [{ key: "rolling5XgDiff", label: "Avg. NPK-xG difference (5)" }])}</section></div>
      <section class="card"><header class="card-header"><div><h2>Team profile from detailed data</h2><p>Totals plus reliable per-match and efficiency metrics</p></div></header><div class="card-body">${detailedAggregateGroups(f)}<div class="grid metrics compact" style="margin-top:12px">${metric("Home", num(home.matches), `${num(home.for?.npk_expected_goals_per_match, 2)} NPK-xG/match`)}${metric("Away", num(away.matches), `${num(away.for?.npk_expected_goals_per_match, 2)} NPK-xG/match`)}${metric("Chance quality", num(f.xg_per_shot, 3), "NPK-xG per shot", "green")}${metric("Pass accuracy under pressure", f.pressure_pass_accuracy_pct == null ? "–" : `${num(f.pressure_pass_accuracy_pct, 1)} %`, "passes under pressure")}</div></div><div class="data-note">Opponent comparison: ${num(a.npk_expected_goals_per_match, 2)} NPK-xG/match · ${num(a.expected_assists_per_match, 2)} xA/match · ${num(a.shots_per_match, 1)} shots/match. ${esc(mi.xgNote || "")}</div></section>
      <section class="card"><header class="card-header"><h2>Detailed-data leaders</h2><span>only matches with detailed FC26 imports</span></header><div class="match-leader-grid">${leaders.map(([label, key, digits]) => { const rows = players.filter((p) => p.stats?.[key] != null).sort((x, y) => (Number(y.stats[key]) || 0) - (Number(x.stats[key]) || 0)).slice(0, 5); return `<div class="match-leader-card"><h4>${esc(label)}</h4>${rows.map((p, i) => `<div><span>${num(i + 1)}. ${p.playerEaId ? playerLink(p.playerEaId, p.displayName) : esc(p.displayName || "–")}</span><strong>${num(p.stats[key], digits)}</strong></div>`).join("") || '<span class="muted">–</span>'}</div>`; }).join("")}</div></section>
      ${competitionSplitTable}
      <section class="card"><header class="card-header"><h2>Match-by-match profile</h2><span>${num(mi.matchesCovered)} matches</span></header>${table([{ label: "Date" }, { label: "Match" }, { label: "Competition" }, { label: "NPK-xG", cls: "num" }, { label: "xA", cls: "num" }, { label: "Shots", cls: "num" }, { label: "5-match xG balance", cls: "num" }], (mi.trends || []).slice().reverse().map((t) => `<tr><td>${dateText(t.date)}</td><td>${matchLink(t.fixtureId, `${t.homeTeamName || "?"} – ${t.awayTeamName || "?"}`)}<small class="table-subline">${t.venue === "home" ? "Home" : "Away"}</small></td><td>${esc(t.competitionName || "–")}</td><td class="num">${num(t.npkXgFor, 2)} : ${num(t.npkXgAgainst, 2)}</td><td class="num">${num(t.xAFor, 2)} : ${num(t.xAAgainst, 2)}</td><td class="num">${num(t.shotsFor)} : ${num(t.shotsAgainst)}</td><td class="num">${Number(t.rolling5XgDiff) >= 0 ? "+" : ""}${num(t.rolling5XgDiff, 2)}</td></tr>`))}</section></div>`;
}
function analysisOverview(d, placementMetric) {
    const m = d.metrics || {};
    const overview = d.seasonOverview || {};
    const competitionRows = overview.competitions || [];
    const leaderRows = overview.leaders || [];
    const seasonTable = d.leagueHistory?.length ? table([
        { label: "Season" }, { label: "League" }, { label: "Position", cls: "center" }, { label: "League movement" }, { label: "Source" }
    ], d.leagueHistory.map((row) => `<tr><td>${esc(row.season_label)}${row.is_current ? `<small class="table-subline">current season</small>` : ""}</td><td>${esc(row.league_name)}</td><td class="center"><strong>${esc(row.position_display || "–")}</strong>${row.result_status === "running" && row.position_source_label ? `<small class="table-subline">${esc(row.position_source_label)}</small>` : ""}</td><td>${row.movement === "promotion" ? statusBadge("Promotion", "good") : row.movement === "relegation" ? statusBadge("Relegation", "bad") : row.movement === "same" ? statusBadge("same league") : row.movement === "first" ? statusBadge("Start") : statusBadge("unknown")}</td><td>${statusBadge(row.source_label, row.source === "manual" ? "good" : "")}</td></tr>`)) : '<div class="card-body"><span class="muted">No league history available yet.</span></div>';
    return `<div class="grid metrics analysis-metrics">${metric("Matches", num(m.matches), `${num(m.wins)} W · ${num(m.draws)} D · ${num(m.losses)} L`, "green")}${metric("Goal balance", `${num(m.goals_for)}:${num(m.goals_against)}`, `${num((Number(m.goals_for) || 0) - (Number(m.goals_against) || 0))} difference`, "blue")}${metric(placementMetric.title, placementMetric.value, placementMetric.sub)}${metric("Titles", num(m.titles), "confirmed competition wins", "amber")}${metric("Players", num(m.players_used), "with appearances")}${metric("Transfers / Loans", `${num(m.transfers)} / ${num(m.loans)}`, "managed club")}</div>
      <div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">League path</h3><span>with season position</span></div>${leaguePositionChart(d.leagueHistory || [])}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Transfer activity</h3><span>managed club</span></div>${simpleBarChart(d.transferActivity || [], [{ key: "incoming", label: "Arrivals" }, { key: "outgoing", label: "Departures" }, { key: "loans_in", label: "Loans in" }, { key: "loans_out", label: "Loans out" }])}</section></div>
      <div class="grid split-65"><div class="grid"><section class="card"><header class="card-header"><h2>Season results</h2><span>${num((d.leagueHistory || []).length)} seasons</span></header>${seasonTable}</section>
      <section class="card"><header class="card-header"><h2>${Number(d.selectedSeasonIndex) === -1 ? "Transfer activity by season" : "Season overview"}</h2><span>${esc(d.selectedSeasonLabel)}</span></header>${Number(d.selectedSeasonIndex) === -1 ? table([{ label: "Season" }, { label: "Arrivals", cls: "num" }, { label: "Departures", cls: "num" }, { label: "Loans in", cls: "num" }, { label: "Loans out", cls: "num" }, { label: "Unknown fees", cls: "num" }], (d.transferActivity || []).map((r) => `<tr><td>${esc(r.season_label)}</td><td class="num">${num(r.incoming)}</td><td class="num">${num(r.outgoing)}</td><td class="num">${num(r.loans_in)}</td><td class="num">${num(r.loans_out)}</td><td class="num">${num(r.unknown_fees)}</td></tr>`)) : `<div class="card-body grid two-col"><div><h4>Competitions</h4><div class="list">${competitionRows.map((c) => `<div class="list-row"><div class="list-main"><strong>${c.competition_object_id ? competitionLink(c.competition_object_id, c.competition_name) : esc(c.competition_name)}</strong><small>${c.result_text || `${num(c.completed)} of ${num(c.matches)} matches`}</small></div>${c.final_position ? statusBadge(`#${num(c.final_position)}`) : ""}</div>`).join("") || '<span class="muted">No competitions recorded.</span>'}</div></div><div><h4>Top players</h4><div class="list">${leaderRows.map((p) => `<div class="list-row"><div class="list-main">${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name)}<small>${num(p.appearances)} appearances · ${ratingValue(p.average_rating, true)}</small></div><div class="list-value"><strong>${num(p.goals)} G</strong><small>${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No player statistics.</span>'}</div></div></div>`}</section></div><aside class="grid">${qualityPanel(d.quality)}<section class="card pad"><h3 class="card-title">Data sources</h3><div class="source-legend"><span>${statusBadge("Imported")}</span><span>${statusBadge("Derived", "blue")}</span><p>Missing values are not estimated. A current season is considered complete only after a later season snapshot.</p></div></section></aside></div>${analysisMatchSummary(d.matchIntelligence)}`;
}
function analysisSquad(d) {
    const m = d.metrics || {};
    const squadAnalysis = d.squadAnalysis || {};
    const squadSummary = squadAnalysis.summary || {};
    const positionRows = squadAnalysis.positionBalance || [];
    const performanceRows = squadAnalysis.performanceLeaders || [];
    const developmentRows = (squadAnalysis.performancePlayers || performanceRows).map((p) => {
        const dev = p.development || {};
        const evolution = dev.overall_change == null ? "N/D" : `${num(dev.overall_start)} → ${num(dev.overall_current)} (${dev.overall_change > 0 ? "+" : ""}${num(dev.overall_change)})`;
        const potential = dev.potential_change == null ? "N/D" : `${num(dev.potential_start)} → ${num(dev.potential_current)} (${dev.potential_change > 0 ? "+" : ""}${num(dev.potential_change)})`;
        return `<tr><td>${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name)}<small class="table-subline">${esc((p.aliases || []).join(" · "))}</small></td><td>${esc(p.source || "N/D")}</td><td class="num">${num(p.appearances)}</td><td class="num">${ratingValue(p.average_rating, true)}</td><td class="num">${evolution}</td><td class="num">${potential}</td></tr>`;
    });
    const developmentTable = `<section class="card"><header class="card-header"><div><h2>Elenco completo · evolução e produção</h2><p>GER/POT vêm dos snapshots; jogos e nota vêm das estatísticas da temporada. N/D significa ausência de dado comparável.</p></div><span>${num(developmentRows.length)} registros</span></header>${table([{ label: "Jogador / aliases" }, { label: "Fonte" }, { label: "Jogos", cls: "num" }, { label: "Nota", cls: "num" }, { label: "GER", cls: "num" }, { label: "POT", cls: "num" }], developmentRows)}</section>`;
    return `<div class="grid metrics analysis-metrics">${metric("Squad size", num(m.squad_count), "latest snapshot in the period")}${metric("Avg. OVR", num(m.average_overall, 1), "Squad strength", "green")}${metric("Avg. age", num(m.average_age, 1), "squad average", "blue")}${metric("Avg. POT", num(squadSummary.average_potential, 1), "development potential", "amber")}${metric("Players used", num(squadSummary.performance_player_count), d.selectedSeasonLabel)}</div>
      <div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Squad strength</h3><span>by snapshot</span></div>${lineChart(d.squadTrend || [], ["average_overall"], { decimals: 1, ariaLabel: "Durchschnittliche Squad strength", unit: " OVR" })}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Average age</h3><span>by snapshot</span></div>${lineChart(d.squadTrend || [], ["average_age"], { decimals: 1, ariaLabel: "Average age", unit: " J." })}</section></div>
      <div class="grid two-col analysis-grid"><section class="card"><header class="card-header"><h2>Squad balance</h2><span>${num(squadSummary.squad_count)} players · Avg. POT ${num(squadSummary.average_potential, 1)}</span></header>${positionRows.length ? table([{ label: "Position group" }, { label: "Players", cls: "num" }, { label: "Avg. OVR", cls: "num" }, { label: "Avg. POT", cls: "num" }, { label: "Avg. age", cls: "num" }], positionRows.map((r) => `<tr><td><strong>${esc(r.group)}</strong></td><td class="num">${num(r.count)}</td><td class="num">${num(r.average_overall, 1)}</td><td class="num">${num(r.average_potential, 1)}</td><td class="num">${num(r.average_age, 1)}</td></tr>`)) : '<div class="card-body"><span class="muted">No squad snapshot is available for this period.</span></div>'}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Age structure</h3><span>${squadSummary.youngest_age != null ? `${num(squadSummary.youngest_age)}–${num(squadSummary.oldest_age)} years` : "no squad snapshot"}</span></div>${horizontalBars(squadAnalysis.ageStructure || [])}</section></div>
      <div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Appearance distribution</h3><span>${num(squadSummary.performance_player_count)} players used</span></div>${horizontalBars(squadAnalysis.appearanceDistribution || [])}<p class="chart-note">${esc(squadAnalysis.usageDefinition || "")}</p></section><section class="card"><header class="card-header"><h2>Top performers</h2><span>selected period</span></header>${performanceRows.length ? table([{ label: "Player" }, { label: "Pos.", cls: "center" }, { label: "Matches", cls: "num" }, { label: "Goals", cls: "num" }, { label: "Assists", cls: "num" }, { label: "G+A", cls: "num" }, { label: "Avg. rating", cls: "num" }], performanceRows.map((p) => `<tr><td>${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name)}</td><td class="center">${positionBadge(p.primary_position)}</td><td class="num">${num(p.appearances)}</td><td class="num">${num(p.goals)}</td><td class="num">${num(p.assists)}</td><td class="num"><strong>${num(p.goal_contributions)}</strong></td><td class="num">${ratingValue(p.average_rating, true)}</td></tr>`)) : '<div class="card-body"><span class="muted">No player statistics in the selected period.</span></div>'}</section></div>${developmentTable}${analysisMatchSummary(d.matchIntelligence)}`;
}
function analysisSeasons(d) {
    const rows = d.seasonComparison || [], detailBySeason = new Map((d.matchIntelligence?.bySeason || []).map((x) => [Number(x.seasonIndex), x]));
    const seasonRows = rows.map((r) => { const md = detailBySeason.get(Number(r.season_index)), f = md?.for || {}, a = md?.against || {}; return `<tr><td><strong>${esc(r.season_label)}</strong>${r.is_current ? '<small class="table-subline">current</small>' : ""}</td><td>${esc(r.league_name || "–")}<small class="table-subline">${esc(r.position_display || "–")}</small></td><td class="num">${num(r.matches)}</td><td class="num">${num(r.wins)} / ${num(r.draws)} / ${num(r.losses)}</td><td class="num">${num(r.goals_for)}:${num(r.goals_against)}</td><td class="num">${num(r.goal_difference)}</td><td class="num">${md ? `${num(f.npk_expected_goals, 2)} : ${num(a.npk_expected_goals, 2)}` : "–"}</td><td class="num">${md ? `${num(f.expected_assists, 2)} : ${num(a.expected_assists, 2)}` : "–"}</td><td class="num">${md ? num(md.matchesCovered) : "–"}</td><td class="num">${num(r.players_used)}</td><td>${r.top_scorer_name ? (r.top_scorer_id ? playerLink(r.top_scorer_id, r.top_scorer_name) : esc(r.top_scorer_name)) + ` · ${num(r.top_scorer_goals)} G` : "–"}</td><td class="num">${num(r.average_overall, 1)}</td><td class="num">${num(r.average_age, 1)}</td><td class="num">${num(r.transfers)} / ${num(r.loans)}</td></tr>`; });
    const detailRows = (d.matchIntelligence?.bySeason || []).map((x) => ({ season_label: (rows.find((r) => Number(r.season_index) === Number(x.seasonIndex)) || {}).season_label || `Season ${num(Number(x.seasonIndex) + 1)}`, npkXgFor: x.for?.npk_expected_goals, npkXgAgainst: x.against?.npk_expected_goals }));
    return `<div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Results by season</h3><span>Wins, draws and losses</span></div>${simpleBarChart(rows, [{ key: "wins", label: "Wins" }, { key: "draws", label: "Draws" }, { key: "losses", label: "Losses" }])}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Goals by season</h3><span>scored and conceded</span></div>${simpleBarChart(rows, [{ key: "goals_for", label: "Goals" }, { key: "goals_against", label: "Goals against" }])}</section></div>
      ${detailRows.length ? `<section class="card pad"><div class="card-title-row"><h3 class="card-title">NPK-xG by season</h3><span>detailed FC26 matches only</span></div>${simpleBarChart(detailRows, [{ key: "npkXgFor", label: "NPK-xG for" }, { key: "npkXgAgainst", label: "NPK-xG against" }])}</section>` : ""}
      <section class="card"><header class="card-header"><h2>Season comparison</h2><span>${num(rows.length)} seasons</span></header>${rows.length ? table([{ label: "Season" }, { label: "League / position" }, { label: "Matches", cls: "num" }, { label: "W / D / L", cls: "num" }, { label: "Goals", cls: "num" }, { label: "Diff.", cls: "num" }, { label: "NPK-xG F:A", cls: "num" }, { label: "xA F:A", cls: "num" }, { label: "Detailed", cls: "num" }, { label: "Players", cls: "num" }, { label: "Top scorer" }, { label: "Avg. OVR", cls: "num" }, { label: "Avg. age", cls: "num" }, { label: "Tr. / L.", cls: "num" }], seasonRows, "season-comparison-table") : '<div class="card-body"><span class="muted">No comparable season data available yet.</span></div>'}</section>
      <p class="data-note">NPK-xG/xA comes only from clearly linked detailed FC26 match exports. Season totals cover the competitions recorded by the selected snapshot.</p>`;
}
let currentSeasonReportData = null;
function seasonReportPicker(options, selected) {
    return `<label class="page-filter"><span>Season</span><select data-season-report-season>${options.map((option) => `<option value="${option.season_index}" ${Number(option.season_index) === Number(selected) ? "selected" : ""}>${esc(option.label)}${option.is_current ? " · current" : ""}</option>`).join("")}</select></label>`;
}
function seasonReportTabs(active) {
    const tabs = [
        ["temporal", temporalText("tab")], ["attributes", attributeReportTitle()], ["overview", temporalText("overview")],
        ["competitions", temporalText("competitions")], ["squad", temporalText("squadTab")],
        ["transfers", temporalText("transfers")], ["awards", temporalText("awards")],
        ["quality", temporalText("quality")],
    ];
    return `<div class="page-tabs season-report-tabs">${tabs.map(([key, label]) => `<button class="${active === key ? "active" : ""}" data-season-report-tab="${key}">${label}</button>`).join("")}</div>`;
}
function awardPortrait(award) {
    return playerPortrait(award.media, award.display_name, "season-award-portrait");
}
function automaticAwardCards(report) {
    const awards = report?.awards || [];
    if (!report?.awards_available)
        return `<div class="award-lock"><strong>Awards are locked</strong><span>${esc(report?.completion?.label || "The season must be completed first.")}</span></div>`;
    if (!awards.length)
        return '<div class="muted">Not enough season statistics are available for automatic awards yet.</div>';
    return `<div class="season-award-grid fancy">${awards.map((award) => {
        return `<article class="season-award-card automatic">${awardPortrait(award)}<div class="season-award-copy"><span>Tracker evaluation · ${esc(award.label)}</span><strong>${award.player_ea_id ? playerLink(award.player_ea_id, award.display_name) : esc(award.display_name || "–")}</strong><b>${esc(award.value || "–")}</b><small>${esc(award.rule || "")}</small></div></article>`;
    }).join("")}</div>`;
}
function managerAwardCards(report, maintenance = false) {
    const awards = report?.manual?.awards || [];
    if (!report?.awards_available && !maintenance)
        return `<div class="award-lock"><strong>Manager awards are locked</strong><span>${esc(report?.completion?.label || "The season must be completed first.")}</span></div>`;
    if (!awards.length)
        return '<div class="muted">No custom season awards have been assigned yet.</div>';
    return `<div class="season-award-grid fancy">${awards.map((award) => {
        const payload = encodeURIComponent(JSON.stringify(award));
        const transfer = award.from_team_name || award.to_team_name ? `<small class="award-transfer">${esc(award.from_team_name || "–")} → ${esc(award.to_team_name || "–")}${award.fee != null ? ` · ${money(award.fee)}` : ""}</small>` : "";
        return `<article class="season-award-card manager">${awardPortrait(award)}<div class="season-award-copy"><span>Manager award · ${esc(award.award_label)}</span><strong>${award.player_ea_id ? playerLink(award.player_ea_id, award.display_name) : esc(award.display_name || "–")}</strong>${transfer}${award.reason ? `<p>${esc(award.reason)}</p>` : ""}${maintenance && report?.awards_available ? `<div class="row-actions"><button class="button tiny" data-season-award-edit="${payload}">Edit</button><button class="button tiny danger" data-season-award-delete="${award.id}">Delete</button></div>` : ""}</div></article>`;
    }).join("")}</div>`;
}
function seasonMovementRows(items, type) {
    if (!items?.length)
        return '<span class="muted">No movements recorded.</span>';
    return `<div class="season-report-movements">${items.filter((item) => item.direction !== "Global").map((item) => {
        const fromId = type === "loan" ? item.parent_team_ea_id : item.from_team_ea_id;
        const fromName = type === "loan" ? item.parent_team_name : item.from_team_name;
        const toId = type === "loan" ? item.loan_team_ea_id : item.to_team_ea_id;
        const toName = type === "loan" ? item.loan_team_name : item.to_team_name;
        return `<div class="season-report-movement"><div><strong>${item.player_ea_id ? playerLink(item.player_ea_id, item.display_name) : esc(item.display_name || "–")}</strong><small>${dateText(item.date || item.first_observed_date)}</small></div><div class="season-report-route"><span>${fromId ? clubLink(fromId, fromName) : esc(fromName || "–")}</span><b>→</b><span>${toId ? clubLink(toId, toName) : esc(toName || "–")}</span></div><div><strong>${type === "transfer" ? (item.fee == null ? "Fee unknown" : money(item.fee)) : (item.loan_end_date ? `to ${dateText(item.loan_end_date)}` : "Loan")}</strong><small>${esc(item.source_label || "")}</small></div></div>`;
    }).join("")}</div>`;
}
function seasonReportOverview(d) {
    const m = d.metrics || {}, overview = d.seasonOverview || {}, report = d.seasonReport || {}, league = overview.leagueFinish || {};
    return `<section class="card season-report-hero"><div><span>Season</span><h2>${esc(d.selectedSeasonLabel)}</h2><p>${esc(league.league_name || "League not recorded")} · ${esc(league.position_display || (report.is_current ? "current" : "Position unknown"))}</p>${league.position_source_label ? `<small>${esc(league.position_source_label)}</small>` : ""}</div><div class="season-report-score"><div><strong>${num(m.wins)}</strong><span>Wins</span></div><div><strong>${num(m.draws)}</strong><span>Draws</span></div><div><strong>${num(m.losses)}</strong><span>Losses</span></div></div><div><span>Goal balance</span><h2>${num(m.goals_for)}:${num(m.goals_against)}</h2><p>${num((Number(m.goals_for) || 0) - (Number(m.goals_against) || 0))} goal difference</p></div></section>
      <div class="grid metrics analysis-metrics">${metric("Matches", num(m.matches), `${num(m.players_used)} players used`, "green")}${possessionCard(d.possessionShare)}${metric("League position", esc(league.position_display || "–"), league.league_name || "League unknown")}${metric("Titles", num(m.titles), "confirmed competition wins", "amber")}${metric("Transfers / Loans", `${num(m.transfers)} / ${num(m.loans)}`, "managed club")}${metric("Avg. squad OVR", num(m.average_overall, 1), `Avg. age ${num(m.average_age, 1)}`, "blue")}</div>
      <div class="grid two-col"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Season highlights</h3><span>from records</span></div>${recordCatalog(report.records || {})}</section><section class="card pad"><h3 class="card-title">Season review</h3><p class="data-note">Manager note · maintained under Data</p>${report.manual?.summaryNote ? `<p style="white-space:pre-wrap">${esc(report.manual.summaryNote)}</p>` : '<p class="muted">No manager note recorded.</p>'}</section></div>${analysisMatchSummary(d.matchIntelligence)}`;
}
function seasonReportCompetitions(d) {
    const competitions = d.seasonOverview?.competitions || [];
    return `<section class="card"><header class="card-header"><h2>Competitions</h2><span>${num(competitions.length)} entries</span></header>${competitions.length ? table([{ label: "Competition" }, { label: "Matches", cls: "num" }, { label: "Result" }], competitions.map((c) => `<tr><td>${c.competition_object_id ? competitionLink(c.competition_object_id, c.competition_name) : esc(c.competition_name || "–")}</td><td class="num">${num(c.completed)} / ${num(c.matches)}</td><td>${esc(c.result_text || (c.final_position ? `#${num(c.final_position)}` : "–"))}</td></tr>`)) : '<div class="card-body muted">No competitions recorded.</div>'}</section>`;
}
function seasonReportSquad(d) {
    const leaders = d.squadAnalysis?.performanceLeaders || [], squad = d.squadAnalysis || {};
    return `<div class="grid"><section class="card"><header class="card-header"><h2>Top performers</h2><span>all competitions</span></header>${leaders.length ? table([{ label: "Player" }, { label: "Pos.", cls: "center" }, { label: "Apps", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "G+A", cls: "num" }, { label: "Avg. rating", cls: "num" }], leaders.slice(0, 20).map((p) => `<tr><td>${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name)}</td><td class="center">${positionBadge(p.primary_position)}</td><td class="num">${num(p.appearances)}</td><td class="num">${num(p.goals)}</td><td class="num">${num(p.assists)}</td><td class="num"><b>${num(p.goal_contributions)}</b></td><td class="num">${ratingValue(p.average_rating, true)}</td></tr>`)) : '<div class="card-body muted">No player statistics.</div>'}</section><div class="grid two-col"><section class="card pad"><h3 class="card-title">Squad balance</h3>${horizontalBars((squad.positionGroups || []).map((r) => ({ label: r.group, count: r.count, average_overall: r.average_overall })))}</section><section class="card pad"><h3 class="card-title">Age structure</h3>${horizontalBars(squad.ageGroups || [])}</section></div></div>`;
}
function seasonReportTransfers(d) {
    const report = d.seasonReport || {}, overview = d.seasonOverview || {};
    return `<div class="grid two-col"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Transfers</h3><span>${num(report.transfer_count)}</span></div>${seasonMovementRows(overview.transfers || [], "transfer")}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Loans</h3><span>${num(report.loan_count)}</span></div>${seasonMovementRows(overview.loans || [], "loan")}</section></div>`;
}
function seasonReportAwards(d) {
    const report = d.seasonReport || {};
    return `<div class="grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Manager awards</h3><span>custom</span></div>${managerAwardCards(report)}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">Tracker evaluation</h3><span>rule-based</span></div>${automaticAwardCards(report)}</section></div>`;
}
function seasonReportQuality(d) {
    return `<div class="grid two-col">${qualityPanel(d.quality)}<section class="card pad"><h3 class="card-title">Report rules</h3><p class="chart-note">${esc(d.seasonReport?.method_note || "The report uses available data only.")}</p><p class="chart-note">Manual awards remain separate from automatically calculated Tracker awards. Missing competitions, fees or historical statistics are not filled in.</p></section></div>`;
}
function downloadText(filename, text, type) { const blob = new Blob([text], { type }); const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
function exportSeasonReportCsv() {
    const d = currentSeasonReportData;
    if (!d)
        return;
    const m = d.metrics;
    const share = d.possessionShare;
    const rows = [
        ["Section", "Value", "Note"], ["Season", d.selectedSeasonLabel], ["Snapshot", d.selectedSnapshotId],
        ["League", d.seasonOverview?.leagueFinish?.league_name], ["Position", d.seasonOverview?.leagueFinish?.position_display],
        ["Matches", m.matches], ["Wins", m.wins], ["Draws", m.draws], ["Losses", m.losses],
        ["Goals", m.goals_for], ["Goals against", m.goals_against], ["Players", m.players_used],
        ["Average club possession (%)", share.averagePct, possessionCoverage(share)],
        ...(d.seasonReport?.awards || []).map((award) => [`Tracker award: ${award.label}`, award.display_name, award.rule])
    ];
    const csv = rows.map(row => row.map((value) => `"${String(value ?? "").replaceAll('"', '""')}"`).join(";")).join("\r\n");
    downloadText(`Atlas_Season_Report_${d.selectedSeasonLabel.replace("/", "-")}.csv`, "\ufeff" + csv, "text/csv;charset=utf-8");
}
async function exportSeasonInfographic(format = "portrait") {
    const d = currentSeasonReportData;
    if (!d)
        return;
    const canvas = document.createElement("canvas"), W = 1080, H = format === "square" ? 1080 : 1350;
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx)
        return;
    const m = d.metrics || {}, league = d.seasonOverview?.leagueFinish || {}, awards = d.seasonReport?.awards || [];
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, "#102c43");
    grad.addColorStop(1, "#07121f");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = "#20df83";
    ctx.fillRect(64, 64, 12, 190);
    ctx.fillStyle = "#ffffff";
    ctx.font = "700 34px sans-serif";
    ctx.fillText("PROJECT ATLAS TRACKER · SEASON REPORT", 100, 100);
    ctx.font = "900 76px sans-serif";
    ctx.fillText(String(d.selectedSeasonLabel), 100, 190);
    ctx.font = "600 32px sans-serif";
    ctx.fillStyle = "#b9cad8";
    ctx.fillText(`${league.league_name || "League"} · ${league.position_display || "Position unknown"}`, 100, 240);
    const boxes = [["WINS", m.wins], ["DRAWS", m.draws], ["LOSSES", m.losses], ["GOALS", `${m.goals_for}:${m.goals_against}`]];
    boxes.forEach((b, i) => { const x = 70 + i * 250; ctx.fillStyle = "#0d2032"; ctx.fillRect(x, 310, 220, 150); ctx.fillStyle = "#8ea5b9"; ctx.font = "700 22px sans-serif"; ctx.fillText(String(b[0]), x + 20, 350); ctx.fillStyle = "#fff"; ctx.font = "900 58px sans-serif"; ctx.fillText(String(b[1] ?? "–"), x + 20, 425); });
    ctx.fillStyle = "#b9cad8";
    ctx.font = "600 26px sans-serif";
    ctx.fillText(`${temporalText("averagePossession")} ${possessionPercent(d.possessionShare.averagePct, 2)} · ${possessionCoverage(d.possessionShare)}`, 70, 503);
    ctx.fillStyle = "#fff";
    ctx.font = "800 36px sans-serif";
    ctx.fillText("Tracker awards", 70, 550);
    const maxAwards = format === "square" ? 3 : 5;
    (awards.slice(0, maxAwards)).forEach((a, i) => { const y = 600 + i * 118; ctx.fillStyle = i % 2 ? "#0a1a2a" : "#0d2235"; ctx.fillRect(70, y, 940, 92); ctx.fillStyle = "#20df83"; ctx.font = "700 20px sans-serif"; ctx.fillText(String(a.award_label || a.label || "Award").toUpperCase(), 95, y + 31); ctx.fillStyle = "#fff"; ctx.font = "800 30px sans-serif"; ctx.fillText(String(a.display_name || "–"), 95, y + 70); });
    ctx.fillStyle = "#8ea5b9";
    ctx.font = "500 20px sans-serif";
    ctx.fillText("Created locally with Project Atlas Tracker · data as recorded in the season report", 70, H - 48);
    const link = document.createElement("a");
    link.download = `Atlas_Season_Card_${format}_${String(d.selectedSeasonLabel).replace('/', '-')}.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
}
async function renderSeasonReport(isCurrent) {
    const careerId = state.careerId, snapshotId = state.snapshotId;
    const selected = Number(currentSnapshot()?.season_index ?? 0);
    const active = state.seasonReportTab || "temporal";
    if (active === "attributes") {
        await renderAttributeReport(isCurrent);
        return;
    }
    if (active === "temporal") {
        await renderTemporalSeasonReport(isCurrent);
        return;
    }
    let d;
    try {
        d = await api(`/api/careers/${careerId}/analysis?snapshot_id=${snapshotId}&season_index=${selected}&view=season-report`);
    }
    catch (error) {
        if (isCurrent())
            content.innerHTML = errorState(temporalText("error"), error.message);
        return;
    }
    if (!isCurrent())
        return;
    currentSeasonReportData = d;
    const report = d.seasonReport || {}, reportStatus = report.season_complete ? statusBadge("Complete", "good") : statusBadge("In progress", "blue");
    const body = active === "competitions" ? seasonReportCompetitions(d) : active === "squad" ? seasonReportSquad(d) : active === "transfers" ? seasonReportTransfers(d) : active === "awards" ? seasonReportAwards(d) : active === "quality" ? seasonReportQuality(d) : seasonReportOverview(d);
    content.innerHTML = `<div class="content-inner wide season-report-page">${pageHead("Season report", `${esc(d.selectedSeasonLabel)} · structured career report`, `<button class="button" data-season-report-print>Print / PDF</button><button class="button" data-season-report-csv>CSV</button><button class="button" data-season-report-image="square">Square PNG</button><button class="button primary" data-season-report-image="portrait">Portrait PNG</button>`)}<div class="page-filter-bar">${seasonReportPicker(d.seasonOptions || [], Number(d.selectedSeasonIndex))}<span class="filter-hint">${reportStatus} Automatic and custom awards remain separate.</span></div>${seasonReportTabs(active)}${body}${active === "squad" ? `<div class="grid">${defenseContextView(d.defenseContext)}</div>` : ""}</div>`;
}
async function renderAnalysis(isCurrent) {
    const routeAtStart = state.route;
    const active = routeAtStart === "commission" ? "commission" : state.analysisTab === "commission" ? "overview" : state.analysisTab || "overview";
    const title = routeAtStart === "commission" ? tr("menuCommission") : tr("menuPerformance");
    const tabs = routeAtStart === "analysis" ? analysisTabs(active) : "";
    content.innerHTML = `<div class="content-inner wide">${pageHead(title, "Loading career analysis…")}${tabs}<div class="card skeleton" style="height:300px"></div></div>`;
    bindContent();
    try {
        await loadAnalysis(active, isCurrent);
    }
    catch (error) {
        if (!isCurrent())
            return;
        finishPerformanceRun(currentPerformanceRun(), "error", true);
        const message = error instanceof Error ? error.message : String(error);
        content.innerHTML = `<div class="content-inner wide">${pageHead(title, "")}${tabs}<div class="card empty error-card"><div role="alert"><h2>Analysis could not be loaded</h2><p>${esc(message)}</p><button class="button" data-analysis-retry>Try again</button></div></div></div>`;
        $("[data-analysis-retry]", content).onclick = () => { void render(); };
    }
}
async function loadAnalysis(active, isCurrent) {
    const fallback = Number(currentSnapshot()?.season_index ?? 0);
    const selected = state.analysisSeasonIndex ?? fallback;
    if (active === "commission") {
        const commission = await api(`/api/careers/${state.careerId}/commission?snapshot_id=${state.snapshotId}`);
        if (!isCurrent())
            return;
        state.analysisSeasonIndex = Number(commission.selectedSeasonIndex);
        const reportCache = await api(`/api/careers/${state.careerId}/commission/report-cache?snapshot_id=${Number(commission.snapshot_id)}&mode=team_identity`).catch(() => ({ state: "unavailable" }));
        if (!isCurrent())
            return;
        const body = technicalCommission(commission, reportCache);
        const seasons = (commission.seasonOptions || []).map((option) => `<option value="${Number(option.latest_snapshot_id)}" ${option.season_index === commission.selectedSeasonIndex ? "selected" : ""}>${esc(option.label)}</option>`);
        const filter = `<div class="page-filter-bar"><label class="page-filter"><span>${esc(temporalText("season"))}</span><select data-commission-season>${seasons.join("")}</select></label><span class="filter-hint">Snapshot #${Number(commission.snapshot_id)} · ${dateText(commission.career_date)}</span></div>`;
        content.innerHTML = `<div class="content-inner wide">${pageHead(state.route === "commission" ? "Technical commission" : "Analysis", `${esc(commission.managed_team_name || "Active career")} · ${esc(commission.selectedSeasonLabel)}`, `<button class="button primary" data-route="intelligence">${intelText("talk")}</button><button class="button" data-route="results">Results</button><button class="button" data-route="squad">Squad</button>`)}${state.route === "commission" ? "" : analysisTabs(active)}${filter}${body}</div>`;
        return;
    }
    if (active === "rotation") {
        const filterScope = `${state.careerId}:${selected}`;
        if (rotationFilterScope !== filterScope) {
            rotationFilters = { competition: "", venue: "", opponentTier: "", opponentFormation: "" };
            rotationFilterScope = filterScope;
        }
        const query = new URLSearchParams({ snapshot_id: String(state.snapshotId), season_index: String(selected),
            competition: rotationFilters.competition, venue: rotationFilters.venue,
            opponent_tier: rotationFilters.opponentTier, opponent_formation: rotationFilters.opponentFormation });
        const rotation = await api(`/api/careers/${state.careerId}/analysis/rotation?${query.toString()}`);
        if (!isCurrent())
            return;
        state.analysisSeasonIndex = Number(rotation.selectedSeasonIndex);
        const filter = `<div class="page-filter-bar">${periodPicker(rotation.seasonOptions || [], Number(rotation.selectedSeasonIndex), "analysis")}<span class="filter-hint">Starting XI continuity and opponent context use evidence available at the selected snapshot.</span></div>`;
        content.innerHTML = `<div class="content-inner wide">${pageHead("Analysis", `career metrics · ${esc(rotation.selectedSeasonLabel)}`, `<button class="button" data-route="records">Records</button><button class="button" data-route="chronology">Career timeline</button>`)}${analysisTabs(active)}${filter}${rotationAnalysisView(rotation)}</div>`;
        content.querySelectorAll("[data-rotation-filter]").forEach(node => node.onchange = () => {
            const key = node.dataset.rotationFilter;
            rotationFilters[key] = node.value;
            void render();
        });
        return;
    }
    const d = await api(`/api/careers/${state.careerId}/analysis?snapshot_id=${state.snapshotId}&season_index=${selected}&view=${active}`);
    if (!isCurrent())
        return;
    state.analysisSeasonIndex = Number(d.selectedSeasonIndex);
    const leagueContext = d.metrics?.league_context || {};
    const placementMetric = leagueContext.mode === "current"
        ? { title: "League position", value: leagueContext.position ? `#${num(leagueContext.position)}` : "–", sub: leagueContext.league_name || "current league" }
        : { title: "Highest league", value: leagueContext.league_name || "–", sub: leagueContext.position ? `Best position there: #${num(leagueContext.position)} · ${esc(leagueContext.season_label || "")}` : "no reliable position" };
    const body = active === "performance" ? analysisMatchIntelligence(d) : active === "squad" ? analysisSquad(d) : active === "seasons" ? analysisSeasons(d) : analysisOverview(d, placementMetric);
    const filter = active === "seasons" ? '<div class="page-filter-bar"><span class="filter-hint">The season comparison shows all available seasons side by side.</span></div>' : `<div class="page-filter-bar">${periodPicker(d.seasonOptions || [], Number(d.selectedSeasonIndex), "analysis")}<span class="filter-hint">${active === "performance" ? "Only clearly linked detailed FC26 matches are included in this analysis." : "Tables and charts use the same selection."}</span></div>`;
    content.innerHTML = `<div class="content-inner wide">${pageHead("Analysis", `career metrics · ${esc(d.selectedSeasonLabel)}`, `<button class="button" data-route="records">Records</button><button class="button" data-route="chronology">Career timeline</button>`)}${analysisTabs(active)}${filter}${body}</div>`;
}
async function renderRecords(isCurrent) {
    const selected = state.recordsSeasonIndex ?? -1;
    const d = await api(`/api/careers/${state.careerId}/analysis?snapshot_id=${state.snapshotId}&season_index=${selected}&view=records`);
    if (!isCurrent())
        return;
    state.recordsSeasonIndex = Number(d.selectedSeasonIndex);
    content.innerHTML = `<div class="content-inner wide">${pageHead("Records", `Player, match, streak and transfer records · ${esc(d.selectedSeasonLabel)}`, `<button class="button" data-route="analysis">Back to analysis</button>`)}
      <div class="page-filter-bar">${periodPicker(d.seasonOptions || [], Number(d.selectedSeasonIndex), "records")}<span class="filter-hint">The entire career is analysed by default.</span></div>
      ${recordCatalog(d.records || {})}
      <div class="grid two-col analysis-grid"><section class="card pad"><h3 class="card-title">Calculation rule</h3><p class="chart-note">All of a player’s competitions are summed within the selected period. Records use career imports available at the selected snapshot.</p></section>${qualityPanel(d.quality)}</div>
    </div>`;
}
const intelligenceLabels = {
    talk: ["Conversar com a Comissão", "Talk to the Commission", "Hablar con la Comisión"],
    conversation: ["Conversa experimental", "Experimental conversation", "Conversación experimental"],
    dossier: ["Dossiê da Comissão com pacote fixo", "Fixed-packet Commission dossier", "Informe de la Comisión con paquete fijo"],
    question: ["Pergunta", "Question", "Pregunta"],
    observation: ["Correção ou observação do treinador", "Coach correction or observation", "Corrección u observación del entrenador"],
    preference: ["Prioridade do treinador", "Coach priority", "Prioridad del entrenador"],
    retrospective: ["Retrospectiva", "Retrospective", "Retrospectiva"],
    prompt: ["O que quer investigar neste corte?", "What should we investigate at this cutoff?", "¿Qué quiere investigar en este corte?"],
    turnKind: ["Tipo de mensagem", "Message type", "Tipo de mensaje"],
    send: ["Enviar à Comissão", "Ask the Commission", "Enviar a la Comisión"],
    resume: ["Continuar neste corte", "Continue at this cutoff", "Continuar en este corte"],
    original: ["Abrir edição anterior", "Open previous edition", "Abrir edición anterior"],
    newThread: ["Iniciar outra conversa", "Start another conversation", "Iniciar otra conversación"],
    outcome: ["Corte posterior", "Later cutoff", "Corte posterior"],
    inspectSource: ["Abrir fonte no Atlas", "Open source in Atlas", "Abrir fuente en Atlas"],
    local_history: ["histórico local", "local history", "historial local"],
    localContinuity: ["Continuidade limitada ao histórico local selecionado.", "Continuity limited to the selected local history.", "Continuidad limitada al historial local seleccionado."],
    coachDecision: ["Decisão esportiva do treinador", "Coach's sporting decision", "Decisión deportiva del entrenador"],
    undecided: ["Em aberto, sem decisão confirmada.", "Open, with no confirmed decision.", "Abierta, sin decisión confirmada."],
    confirmDecision: ["Confirmar minha decisão", "Confirm my decision", "Confirmar mi decisión"],
    decisionHint: ["Registre a decisão que tomou. A revisão editorial é feita abaixo.", "Record the decision you made. Use the review below for editorial approval.", "Registre la decisión tomada. Use la revisión de abajo para la aprobación editorial."],
    invalid_previous_edition: ["Edição anterior indisponível, reprovada ou de outro corte.", "Previous edition unavailable, rejected or from another cutoff.", "Edición anterior no disponible, rechazada o de otro corte."],
    invalid_outcome_cut: ["Selecione um corte posterior da mesma carreira, clube e temporada.", "Select a later cutoff in the same career, club and season.", "Seleccione un corte posterior de la misma carrera, club y temporada."],
    conversation_limit: ["Esta conversa atingiu o limite de edições.", "This conversation reached its edition limit.", "Esta conversación alcanzó su límite de ediciones."],
    revision_changed: ["Os dados mudaram durante a consulta.", "Data changed during the query.", "Los datos cambiaron durante la consulta."],
    unsupported_narrative: ["O Atlas recusou uma afirmação sem suporte no parecer.", "Atlas refused an unsupported statement.", "Atlas rechazó una afirmación sin respaldo."],
    invalid_narrative_references: ["O parecer retornou referências incompatíveis.", "The report returned incompatible references.", "El informe devolvió referencias incompatibles."],
    request: ["Solicitar dossiê", "Request dossier", "Solicitar informe"],
    specialist: ["Especialista", "Specialist", "Especialista"],
    model: ["Modelo local", "Local model", "Modelo local"],
    missing: ["Nenhum modelo configurado", "No configured model", "Sin modelo configurado"],
    memory: ["Memória configurada", "Memory configured", "Memoria configurada"],
    noMemory: ["Sem memória configurada", "Memory not configured", "Memoria sin configurar"],
    search: ["Buscar por nome ou ID EA", "Search by name or EA ID", "Buscar por nombre o ID EA"],
    player: ["Jogador", "Player", "Jugador"],
    comparison: ["Comparar com o elenco (opcional)", "Compare with squad (optional)", "Comparar con la plantilla (opcional)"],
    fixture: ["Partida encerrada", "Completed match", "Partido finalizado"],
    none: ["Nenhum resultado neste corte", "No results at this cutoff", "Sin resultados en este corte"],
    queued: ["Na fila", "Queued", "En cola"],
    running: ["Em execução", "Running", "En curso"],
    failed: ["Falhou", "Failed", "Falló"],
    timeout: ["Tempo esgotado", "Timed out", "Tiempo agotado"],
    cancelled: ["Cancelado", "Cancelled", "Cancelado"],
    completed: ["Concluído", "Completed", "Finalizado"],
    cancel: ["Cancelar", "Cancel", "Cancelar"],
    read: ["Ler dossiê", "Read dossier", "Leer informe"],
    examine: ["Examinar texto recusado", "Inspect rejected text", "Examinar texto rechazado"],
    refused: ["Texto recusado pelo Atlas. Disponível apenas para auditoria, sem possibilidade de aprovação.",
        "Atlas rejected this text. It is available for audit only and cannot be approved.",
        "Atlas rechazó este texto. Solo está disponible para auditoría y no admite aprobación."],
    approved: ["Aprovado", "Approved", "Aprobado"],
    rejected: ["Reprovado", "Rejected", "Rechazado"],
    experimental: ["Experimental", "Experimental", "Experimental"],
    background: ["A execução continua ao sair desta tela. A revisão vale apenas para o dossiê selecionado.",
        "Jobs continue when you leave. Reviews apply only to the selected dossier.",
        "El análisis continúa al salir. La revisión solo se aplica al informe seleccionado."],
    history: ["Histórico da carreira", "Career history", "Historial de la carrera"],
    empty: ["Nenhuma solicitação nesta carreira.", "No requests for this career.", "Sin solicitudes en esta carrera."],
    refresh: ["Atualizar", "Refresh", "Actualizar"],
    waiting: ["Carregando…", "Loading…", "Cargando…"],
    evidence: ["Consultar evidências", "Inspect evidence", "Consultar evidencias"],
    review: ["Revisão esportiva", "Sporting review", "Revisión deportiva"],
    reviewer: ["Responsável", "Reviewer", "Responsable"],
    note: ["Fundamentação", "Rationale", "Justificación"],
    save: ["Registrar revisão definitiva", "Save final review", "Guardar revisión definitiva"],
    decision: ["Decisão", "Decision", "Decisión"],
    dismiss: ["Fechar", "Close", "Cerrar"],
    other: ["Dossiê de outro snapshot", "Dossier from another snapshot", "Informe de otro snapshot"],
    download: ["Baixar Markdown", "Download Markdown", "Descargar Markdown"],
    disabled: ["desativada", "disabled", "desactivada"],
    recalled: ["histórico recuperado", "history recalled", "historial recuperado"],
    memoryEmpty: ["sem parecer anterior", "no previous review", "sin revisión anterior"],
    unavailable: ["indisponível", "unavailable", "no disponible"],
    recorded: ["parecer salvo", "review saved", "revisión guardada"],
    write_failed: ["falha ao salvar na memória", "memory write failed", "error al guardar en memoria"],
    local_model_unavailable: ["Modelo local indisponível", "Local model unavailable", "Modelo local no disponible"],
    opencode_unavailable: ["OpenCode indisponível", "OpenCode unavailable", "OpenCode no disponible"],
    source_changed: ["Fonte alterada durante a execução", "Source changed during execution", "Fuente modificada durante la ejecución"],
    invalid_references: ["Referências inválidas", "Invalid references", "Referencias no válidas"],
    facts: ["Dados do Atlas", "Atlas data", "Datos de Atlas"],
    compareDrafts: ["Confrontar também hipóteses experimentais deste corte", "Also assess experimental hypotheses from this snapshot", "Contrastar también hipótesis experimentales de este corte"],
    draftNote: ["Por padrão, só pareceres aprovados são reutilizados. Hipóteses experimentais ficam fora da memória.",
        "Only approved reports are reused by default. Experimental hypotheses stay out of memory.",
        "Por defecto se reutilizan solo informes aprobados. Las hipótesis experimentales quedan fuera de la memoria."],
    draftsRequested: ["Hipóteses experimentais solicitadas", "Experimental hypotheses requested", "Hipótesis experimentales solicitadas"],
};
function intelText(key) {
    const lang = atlasLanguage();
    return intelligenceLabels[key]?.[lang === "en-GB" ? 1 : lang === "es-ES" ? 2 : 0] ?? key;
}
function intelSynthesis(agent) {
    return agent === "director" || agent === "commission";
}
function intelBody(career_id, snapshot_id, agent, model, player, comparison, fixture, includeDrafts = false) {
    const scope = { career_id, snapshot_id, agent, model };
    if (intelSynthesis(agent) && includeDrafts)
        return { ...scope, include_experimental: true };
    if (agent === "match")
        return { ...scope, fixture_id: Number(fixture) };
    if (agent !== "player" && agent !== "scout")
        return scope;
    if (comparison && Number(player) === Number(comparison))
        throw new Error(comparisonLabels().duplicate);
    return { ...scope, player_id: Number(player), ...(comparison && { comparison_id: Number(comparison) }) };
}
function intelPending(job) {
    return job.status === "queued" || job.status === "running";
}
function intelTurnBody(career_id, snapshot_id, model, question, turn_kind, previous, outcome) {
    return { career_id, snapshot_id: previous?.snapshot_id ?? snapshot_id, agent: "commission",
        model, question: question.trim(), turn_kind, ...(previous && { previous_id: previous.id }),
        ...(turn_kind === "retrospective" && { outcome_snapshot_id: outcome }) };
}
function intelRefused(job) {
    return job.status === "failed" && job.has_candidate === true && job.qualification === "rejected";
}
function intelTime(iso) {
    const date = new Date(iso);
    return esc(Number.isNaN(date.getTime()) ? iso : date.toLocaleString(atlasLanguage()));
}
function intelHeading(job, agents) {
    const name = agents.find(a => a.id === job.agent)?.title || job.agent;
    const cut = state.snapshots.find(s => s.id === job.snapshot_id);
    const subject = job.player_id ? ` · EA ${esc(job.player_id)}${job.comparison_id ? " × EA " + esc(job.comparison_id) : ""}`
        : job.fixture_id ? ` · ${tr("crumbMatch")} #${esc(job.fixture_id)}` : "";
    const grade = job.qualification === "approved" ? "good" : job.qualification === "rejected" ? "bad" : "";
    return `<div><strong>${esc(job.turn_kind ? intelText(job.turn_kind) : name)}${subject}</strong> <span class="status-badge ${grade}">${esc(intelText(job.qualification))}</span>
        ${job.question ? `<small>${esc(job.question)}</small>` : ""}
        <small>${esc(job.agent)} · ${esc(job.model)} · ${intelTime(job.created_at)}</small>
        <small>${esc(job.club_name || cut?.managed_team_name || "")} · ${esc(cut?.season_label || "T" + (job.season_index ?? cut?.season_index ?? "–"))}
          · Snapshot #${esc(job.snapshot_id)} · ${dateText(job.career_date || cut?.career_date)}
        ${job.context?.outcome ? ` → #${esc(job.context.outcome.snapshot_id)} · ${dateText(job.context.outcome.career_date)}` : ""}
        ${job.memory_status ? " · " + (job.memory_status === "local_history" ? "" : "ai-memory ") + esc(intelText(job.memory_status === "empty" ? "memoryEmpty" : job.memory_status)) : ""}</small>
        ${job.include_experimental ? `<small class="warning">${intelText("draftsRequested")}</small>` : ""}</div>`;
}
function intelHistory(jobs, agents) {
    const t = intelText;
    return jobs.map(job => `<div class="intel-job">
        ${intelHeading(job, agents)}
        <div><b>${esc(t(job.status))}</b>${job.error && job.error !== job.status ? `<small class="negative">${esc(t(job.error))}</small>` : ""}</div>
        ${intelPending(job) ? `<button class="button" data-intel-cancel="${esc(job.id)}">${t("cancel")}</button>`
        : job.status === "completed" || intelRefused(job)
            ? `<button class="button" data-intel-read="${esc(job.id)}">${t(intelRefused(job) ? "examine" : "read")}</button>` : ""}
    </div>`).join("") || `<p class="card-body muted">${t("empty")}</p>`;
}
function intelCanContinue(job) {
    return !!job.turn_kind && job.turn_kind !== "retrospective" && job.status === "completed"
        && job.qualification !== "rejected";
}
function intelSource(source) {
    const query = source.context?.query_parameters || {};
    switch (source.tool) {
        case "list_matches": return { route: "results", data: {} };
        case "get_match_statistics": return { route: "match", data: { id: rawId(query.fixture_id), evidenceSection: "coverage" } };
        case "get_current_squad": return { route: "squad", data: {} };
        case "get_youth_squad": return { route: "youth", data: {} };
        case "get_player_analysis": return { route: "player", data: { id: rawId(query.player_id), tab: "analysis" } };
        case "get_player_profile": return { route: "player", data: { id: rawId(query.player_id), tab: "attributes" } };
        case "get_player_performance": return { route: "player", data: { id: rawId(query.player_id), tab: "stats" } };
        case "get_sporting_report": return { route: "season-report", data: { reportMonth: query.month, attributes: query.report === "attributes" } };
        case "get_career_context": return { route: "overview", data: {} };
        case "get_transfer_history": return { route: "transfers", data: {} };
        default: return null;
    }
}
function intelSources(job) {
    return Object.entries(job.evidence ?? {}).map(([key, source]) => {
        const cut = source.context;
        const link = rawId(cut?.snapshot_id) && cut?.career_id === job.career_id && intelSource(source);
        return `<details data-history-detail="intel-${esc(key)}"><summary>${esc(key)} · ${esc(source.tool)} ·
            ${esc(source.facts?.join(", ") || source.status)} · #${esc(cut?.snapshot_id ?? job.snapshot_id)}</summary>
            ${link ? `<button type="button" class="button" data-intel-source="${esc(key)}">${intelText("inspectSource")}</button>` : ""}
            <pre>${esc(JSON.stringify(source, null, 2))}</pre></details>`;
    }).join("");
}
function intelDocument(job, agents) {
    const t = intelText;
    const paragraphs = (job.markdown || "").split(/^```json\r?\n([\s\S]*?)^```\s*$/gm).map((block, i) => {
        if (i % 2)
            return `<details><summary>${t("facts")}</summary><pre>${esc(block)}</pre></details>`;
        return block.split(/\r?\n/).filter(Boolean).map(line => {
            const heading = line.match(/^#{1,4}\s+(.+)$/);
            return heading ? `<h3>${esc(heading[1])}</h3>` : `<p>${esc(line)}</p>`;
        }).join("");
    }).join("");
    const review = job.review;
    return `<header class="card-header">${intelHeading(job, agents)}
        <div class="page-actions"><button class="button" data-intel-download>${t("download")}</button>
        <button class="button" data-intel-close>${t("dismiss")}</button></div></header>
        ${intelRefused(job) ? `<div class="negative card-body"><strong>${t("refused")}</strong>
            ${job.error ? `<p>${esc(t(job.error))}</p>` : ""}</div>` : ""}
        ${job.snapshot_id !== state.snapshotId ? `<p class="warning card-body">${t("other")} #${esc(job.snapshot_id)}</p>` : ""}
        ${job.turn_kind ? `<div class="card-body page-actions">
          ${job.previous_id ? `<button class="button" data-intel-previous="${esc(job.previous_id)}">${t("original")}</button>` : ""}
          ${intelCanContinue(job) ? `<button class="button primary" data-intel-resume>${t("resume")}</button>
          <button class="button" data-intel-retro>${t("retrospective")}</button>` : ""}
        </div>` : ""}
        ${job.memory_status === "local_history" ? `<p class="data-note">${t("localContinuity")}</p>` : ""}
        <div class="intel-document">${paragraphs}</div>
        ${job.evidence != null ? `<details data-history-detail="intel-sources" class="card-body"><summary>${t("evidence")}</summary>${intelSources(job)}</details>` : ""}
        ${intelCanContinue(job) || job.coach_decision ? `<div class="card-body"><h3 class="card-title">${t("coachDecision")}</h3>
          ${job.coach_decision ? `<p>${esc(job.coach_decision.text)} · ${intelTime(job.coach_decision.confirmed_at)}</p>`
        : `<p>${t("undecided")}</p><form data-intel-decision class="intel-fields">
              <label>${t("decisionHint")}<textarea name="text" class="filter-input" required minlength="3" maxlength="1200"></textarea></label>
              <button class="button" type="submit">${t("confirmDecision")}</button><p role="alert" class="negative"></p>
             </form>`}</div>` : ""}
        ${job.status === "completed" ? `<div class="card-body"><h3 class="card-title">${t("review")}</h3>
        ${review ? `<strong>${esc(t(review.decision))} · ${esc(review.reviewer)} · ${intelTime(review.created_at)}</strong><p>${esc(review.note)}</p>`
        : job.qualification === "experimental" ? `<form data-intel-review class="intel-fields">
          <label>${t("reviewer")}<input class="filter-input" required name="reviewer" maxlength="100"></label>
          <label>${t("note")}<textarea class="filter-input" required name="note" maxlength="1500"></textarea></label>
          <label>${t("decision")}<select class="filter-select" name="decision" required>
            <option value="">${comparisonLabels().choose}</option><option value="approved">${t("approved")}</option><option value="rejected">${t("rejected")}</option>
          </select></label>
          <button class="button" type="submit">${t("save")}</button></form>` : ""}
          <div role="alert" class="negative" data-intel-editorial-error></div></div>` : ""}`;
}
async function renderIntelligence(isCurrent) {
    const career = state.careerId, snapshot = state.snapshotId, cut = currentSnapshot();
    if (!career || !snapshot || !cut)
        return;
    const base = "/api/intelligence", path = `${base}?career_id=${career}&snapshot_id=${snapshot}`;
    const index = await api(path);
    if (!isCurrent())
        return;
    const t = intelText, option = (id, label) => temporalOption(id, label, "");
    content.innerHTML = `<div class="content-inner intel">
        ${pageHead("Atlas Intelligence", [cut.managed_team_name, cut.season_label, cut.career_date, "Snapshot #" + snapshot].filter(Boolean).join(" · "), `<button class="button" data-route="commission">${tr("navCommission")}</button>`)}
        <section class="card">
          <header class="card-header"><h2>${t("request")}</h2><span class="chip">ai-memory · ${t(index.memory ? "memory" : "noMemory")}</span></header>
          <div class="card-body"><form class="intel-fields" data-intel-request>
            <label><span>${t("specialist")} · <strong class="warning" data-intel-grade></strong></span>
              <select class="filter-select" name="agent" required>
              ${index.agents.some(a => a.id === "commission") ? option("conversation", t("conversation")) : ""}
              ${index.agents.map(a => option(a.id, a.id === "commission" ? t("dossier") : a.title)).join("")}</select></label>
            <label>${t("model")}<select class="filter-select" name="model" required>
              ${index.models.map(model => option(model, model)).join("") || option("", t("missing"))}</select></label>
            <label hidden>${t("search")}<input class="filter-input" type="search" name="query" maxlength="80"></label>
            <label hidden>${t("player")}<select class="filter-select" name="player" required></select></label>
            <label hidden>${t("comparison")}<select class="filter-select" name="comparison"></select></label>
            <label hidden>${t("fixture")}<select class="filter-select" name="fixture" required></select></label>
            <label class="intel-drafts" hidden><input type="checkbox" name="drafts"><span>${t("compareDrafts")}</span>
              <small>${t("draftNote")}</small></label>
            <div class="intel-fields" data-intel-conversation hidden>
              <p class="data-note" data-intel-anchor hidden></p>
              <button type="button" class="button" data-intel-new hidden>${t("newThread")}</button>
              <label hidden>${t("turnKind")}<select class="filter-select" name="turn">
                ${["question", "observation", "preference", "retrospective"].map(kind => option(kind, t(kind))).join("")}
              </select></label>
              <label hidden>${t("outcome")}<select class="filter-select" name="outcome"></select></label>
              <label>${t("prompt")}<textarea class="filter-input" rows="4" name="question" minlength="3" maxlength="1200"></textarea></label>
            </div>
            <button class="button primary" type="submit" disabled>${t("request")}</button>
          </form>
          <small>${t("background")}</small>${index.disabled_reason ? `<p class="warning">${esc(index.disabled_reason)}</p>` : ""}<div role="alert" class="negative" data-intel-error></div></div>
        </section>
        <section class="card" data-intel-reader tabindex="-1" hidden></section>
        <section class="card"><header class="card-header"><h2>${t("history")}</h2>
          <button class="button" data-intel-refresh>${t("refresh")}</button></header>
          <div role="alert" class="negative" data-intel-warning></div>
          <div data-intel-jobs></div></section>
    </div>`;
    const form = $("[data-intel-request]", content);
    const select = (name) => $(`[name="${name}"]`, form);
    const agent = select("agent"), model = select("model"), player = select("player");
    const grade = $("[data-intel-grade]", form);
    const comparison = select("comparison"), fixture = select("fixture");
    const query = $("[name=query]", form);
    const drafts = $("[name=drafts]", form);
    const question = $("[name=question]", form);
    const turn = select("turn"), outcome = select("outcome");
    const submit = $("button[type=submit]", form);
    const composer = $("[data-intel-conversation]", form);
    const anchor = $("[data-intel-anchor]", form);
    const newThread = $("[data-intel-new]", form);
    const error = $("[data-intel-error]", content);
    const warning = $("[data-intel-warning]", content);
    const jobs = $("[data-intel-jobs]", content);
    const reader = $("[data-intel-reader]", content);
    const endpoint = (id) => base + "/" + encodeURIComponent(id);
    const post = (url, data) => api(url, { method: "POST", body: JSON.stringify(data) });
    let selectionVersion = 0, loading = false, sending = false;
    let roster;
    let previous;
    let requestedEdition;
    const conversation = () => agent.value === "conversation";
    function updateSubmit() {
        submit.disabled = !!index.disabled_reason || sending || loading || !agent.value || !model.value
            || (!player.disabled && !player.value) || (!fixture.disabled && !fixture.value)
            || (conversation() && (question.value.trim().length < 3 || (!outcome.disabled && !outcome.value)));
        submit.textContent = t(conversation() ? "send" : "request");
    }
    function display(field, visible) {
        field.parentElement.hidden = field.disabled = !visible;
    }
    function showComposer() {
        composer.hidden = question.disabled = !conversation();
        question.required = conversation();
        const continuing = conversation() && previous != null;
        display(turn, continuing);
        display(outcome, continuing && turn.value === "retrospective");
        anchor.hidden = newThread.hidden = !continuing;
        anchor.textContent = previous ? `${previous.club_name || ""} · ${dateText(previous.career_date)} · Snapshot #${previous.snapshot_id}` : "";
        updateSubmit();
    }
    async function loadChoices() {
        const mode = agent.value, term = query.value.trim(), version = ++selectionVersion;
        grade.textContent = t(index.agents.find(a => a.id === mode)?.qualification || "experimental");
        const individual = mode === "player" || mode === "scout";
        display(player, individual);
        display(comparison, individual);
        display(query, mode === "scout");
        display(fixture, mode === "match");
        display(drafts, intelSynthesis(mode));
        showComposer();
        if (index.disabled_reason)
            return;
        drafts.checked = false;
        error.textContent = "";
        loading = true;
        updateSubmit();
        const fresh = () => version === selectionVersion && isCurrent();
        const options = (html) => option("", html ? comparisonLabels().choose : t("none")) + html;
        try {
            if (individual) {
                player.innerHTML = option("", t("waiting"));
                if (roster === undefined) {
                    const data = await api(`/api/snapshots/${snapshot}/player-comparison`);
                    if (!fresh())
                        return;
                    roster = data.players.map(p => option(p.player_ea_id, [p.display_name, p.registered_position, "EA " + p.player_ea_id].filter(Boolean).join(" · "))).join("");
                }
                comparison.innerHTML = option("", "—") + roster;
                if (mode === "scout" && term) {
                    const found = await api(`/api/search?snapshot_id=${snapshot}&q=${encodeURIComponent(term)}`);
                    if (!fresh())
                        return;
                    player.innerHTML = options(found.filter(p => p.type === "player")
                        .map(p => option(p.id, [p.label, p.subtitle, "EA " + p.id].filter(Boolean).join(" · "))).join(""));
                }
                else
                    player.innerHTML = options(roster);
            }
            else if (mode === "match") {
                fixture.innerHTML = option("", t("waiting"));
                const data = await api(`/api/snapshots/${snapshot}/matches`);
                if (!fresh())
                    return;
                fixture.innerHTML = options(data.completed.slice().reverse().map((m) => option(m.fixture_id, `${m.date} · ${m.home_team_name} × ${m.away_team_name}${m.detailedStatsAvailable ? " · MatchStats" : ""}`)).join(""));
            }
        }
        catch (e) {
            if (fresh())
                error.textContent = e.message;
        }
        finally {
            if (fresh()) {
                loading = false;
                updateSubmit();
            }
        }
    }
    agent.onchange = loadChoices;
    const search = debounce(() => { if (isCurrent() && agent.value === "scout")
        void loadChoices(); }, 280);
    query.oninput = () => { ++selectionVersion; loading = true; updateSubmit(); search(); };
    player.onchange = fixture.onchange = updateSubmit;
    question.oninput = outcome.onchange = updateSubmit;
    turn.onchange = showComposer;
    newThread.onclick = () => {
        previous = undefined;
        turn.value = "question";
        question.value = "";
        showComposer();
        question.focus();
    };
    void loadChoices();
    let readerVersion = 0;
    function rememberEdition(id) {
        if (id)
            state.routeData.intelligenceEdition = id;
        else
            delete state.routeData.intelligenceEdition;
        const entry = state.history[state.historyIndex];
        if (entry?.route === "intelligence")
            entry.data = { ...state.routeData };
    }
    function continueFrom(job, kind) {
        if (kind !== "retrospective" && job.snapshot_id !== snapshot) {
            navigate("intelligence", { intelligenceEdition: job.id, continueIntelligence: true }, true, undefined, job.snapshot_id);
            return;
        }
        previous = job;
        agent.value = "conversation";
        if (index.models.includes(job.model))
            model.value = job.model;
        turn.value = kind;
        outcome.innerHTML = option("", comparisonLabels().choose) + state.snapshots.filter(candidate => candidate.managed_team_ea_id === job.club && candidate.season_index === job.season_index
            && !!job.career_date && candidate.career_date > job.career_date)
            .map(candidate => option(candidate.id, `${dateText(candidate.career_date)} · #${candidate.id}`)).join("");
        void loadChoices();
        question.focus();
    }
    async function readDossier(id) {
        const version = ++readerVersion;
        reader.hidden = false;
        reader.textContent = t("waiting");
        reader.focus();
        const fresh = () => isCurrent() && readerVersion === version;
        try {
            const job = await api(`${endpoint(id)}?career_id=${career}`);
            if (!fresh())
                return;
            if (job.id !== id || job.career_id !== career || !(job.status === "completed" || intelRefused(job)))
                throw new Error(t("failed"));
            rememberEdition(id);
            reader.innerHTML = intelDocument(job, index.agents);
            $("[data-intel-close]", reader).onclick = () => {
                reader.hidden = true;
                reader.textContent = "";
                rememberEdition();
            };
            const prior = $("[data-intel-previous]", reader);
            if (prior && job.previous_id)
                prior.onclick = () => void readDossier(job.previous_id);
            const resume = $("[data-intel-resume]", reader);
            if (resume)
                resume.onclick = () => continueFrom(job, "question");
            const retrospective = $("[data-intel-retro]", reader);
            if (retrospective)
                retrospective.onclick = () => continueFrom(job, "retrospective");
            if (state.routeData.continueIntelligence) {
                delete state.routeData.continueIntelligence;
                rememberEdition(id);
                if (intelCanContinue(job) && job.snapshot_id === snapshot)
                    continueFrom(job, "question");
            }
            $$("[data-intel-source]", reader).forEach(button => button.onclick = () => {
                const source = job.evidence?.[button.dataset.intelSource || ""];
                const sourceCut = Number(rawId(source?.context?.snapshot_id));
                const target = source && intelSource(source);
                if (target && sourceCut && source.context.career_id === career)
                    navigate(target.route, target.data, true, button, sourceCut);
            });
            $("[data-intel-download]", reader).onclick = () => {
                const link = document.createElement("a");
                link.href = URL.createObjectURL(new Blob([job.markdown || ""], { type: "text/markdown;charset=utf-8" }));
                link.download = `atlas-${intelRefused(job) ? "rejected-" : ""}${job.id}.md`;
                link.click();
                setTimeout(() => URL.revokeObjectURL(link.href), 1000);
            };
            const review = $("[data-intel-review]", reader);
            if (review)
                review.onsubmit = async (event) => {
                    event.preventDefault();
                    if (!fresh())
                        return;
                    const button = $("button", review);
                    button.disabled = true;
                    try {
                        await post(endpoint(id) + "/review", { ...Object.fromEntries(new FormData(review)), career_id: career });
                        if (fresh())
                            void readDossier(id);
                        if (isCurrent())
                            void refresh();
                    }
                    catch (e) {
                        if (fresh()) {
                            $("[data-intel-editorial-error]", reader).textContent = t(e.message);
                            button.disabled = false;
                        }
                    }
                };
            const decision = $("[data-intel-decision]", reader);
            if (decision)
                decision.onsubmit = async (event) => {
                    event.preventDefault();
                    if (!fresh())
                        return;
                    const button = $("button", decision);
                    button.disabled = true;
                    try {
                        await post(endpoint(id) + "/decision", { career_id: career, text: new FormData(decision).get("text") });
                        if (fresh())
                            void readDossier(id);
                    }
                    catch (e) {
                        if (fresh()) {
                            $("[role=alert]", decision).textContent = t(e.message);
                            button.disabled = false;
                        }
                    }
                };
        }
        catch (e) {
            if (fresh())
                reader.textContent = e.message;
        }
    }
    let historyVersion = 0, timer;
    function showJobs(rows) {
        const html = intelHistory(rows.filter(job => job.career_id === career), index.agents);
        if (jobs.innerHTML !== html)
            jobs.innerHTML = html;
        window.clearTimeout(timer);
        if (rows.some(intelPending))
            timer = window.setTimeout(refresh, 3000);
        const requested = rows.find(job => job.id === requestedEdition);
        if (requested && !intelPending(requested)) {
            requestedEdition = undefined;
            if (requested.status === "completed" || intelRefused(requested))
                void readDossier(requested.id);
        }
    }
    async function refresh() {
        if (!isCurrent())
            return;
        const version = ++historyVersion;
        window.clearTimeout(timer);
        try {
            const data = await api(path);
            if (!isCurrent() || version !== historyVersion)
                return;
            warning.textContent = "";
            showJobs(data.jobs);
        }
        catch (e) {
            if (isCurrent() && version === historyVersion)
                warning.textContent = e.message;
        }
    }
    $("[data-intel-refresh]", content).onclick = refresh;
    jobs.onclick = async (event) => {
        if (!isCurrent() || !(event.target instanceof HTMLButtonElement))
            return;
        const button = event.target, { intelRead, intelCancel } = button.dataset;
        if (intelRead)
            void readDossier(intelRead);
        if (!intelCancel)
            return;
        button.disabled = true;
        try {
            await post(endpoint(intelCancel) + "/cancel", { career_id: career });
            await refresh();
        }
        catch (e) {
            if (isCurrent())
                warning.textContent = e.message;
        }
        finally {
            button.disabled = false;
        }
    };
    form.onsubmit = async (event) => {
        event.preventDefault();
        if (!isCurrent() || submit.disabled)
            return;
        sending = true;
        updateSubmit();
        error.textContent = "";
        try {
            const isConversation = conversation();
            const payload = isConversation
                ? intelTurnBody(career, snapshot, model.value, question.value, previous ? turn.value : "question", previous, Number(outcome.value))
                : intelBody(career, snapshot, agent.value, model.value, player.value, comparison.value, fixture.value, drafts.checked);
            const job = await post(base, payload);
            drafts.checked = false;
            if (!isCurrent())
                return;
            if (isConversation) {
                question.value = "";
                requestedEdition = job.id;
            }
            toast(t("queued"));
            await refresh();
        }
        catch (e) {
            if (isCurrent())
                error.textContent = t(e.message);
        }
        finally {
            sending = false;
            updateSubmit();
        }
    };
    showJobs(index.jobs);
    const initial = state.routeData.intelligenceEdition;
    if (typeof initial === "string" && /^[a-f0-9]{32}$/.test(initial))
        await readDossier(initial);
}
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
};
function temporalText(key) {
    const language = atlasLanguage();
    return temporalLabels[key][language === "en-GB" ? 1 : language === "es-ES" ? 2 : 0];
}
function temporalNumber(value, digits = 0) {
    return value == null ? temporalText("noData") : num(value, digits);
}
function possessionPercent(value, digits = 0) {
    return value == null ? temporalText("noData") : `${num(value, digits)}%`;
}
function possessionCoverage(share) {
    return `${num(share.coveredMatches)}/${num(share.totalMatches)} ${temporalText("savedMatches")}`;
}
function possessionCard(share) {
    return metric(temporalText("averagePossession"), possessionPercent(share.averagePct, 2), possessionCoverage(share));
}
function temporalMonthLabel(month) {
    return new Intl.DateTimeFormat(atlasLanguage(), {
        month: "short", year: "numeric", timeZone: "UTC",
    }).format(new Date(`${month}-01T00:00:00Z`));
}
function temporalSemester(month) {
    const year = month.slice(0, 4);
    const firstHalf = month.slice(5, 7) <= "06";
    return {
        mode: "semester",
        startMonth: `${year}-${firstHalf ? "01" : "07"}`,
        endMonth: `${year}-${firstHalf ? "06" : "12"}`,
    };
}
function temporalPeriodLabel(start, end) {
    return start === end ? temporalMonthLabel(start) : `${temporalMonthLabel(start)} – ${temporalMonthLabel(end)}`;
}
function temporalOption(value, label, selected) {
    return `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(label)}</option>`;
}
let temporalContext = null;
async function renderTemporalSeasonReport(isCurrent) {
    const snapshots = state.snapshots;
    const snapshot = currentSnapshot();
    if (!snapshot)
        return;
    const seasonSnapshots = snapshots.filter(item => Number(item.season_index) === Number(snapshot.season_index));
    const key = `${state.careerId}:${snapshot.id}`;
    const context = temporalContext?.key === key ? temporalContext : null;
    const cutMonth = snapshot.career_date.slice(0, 7);
    const selection = context?.selection ?? temporalSemester(cutMonth);
    temporalContext = { key, selection, search: context?.search ?? "", metricMonths: context?.metricMonths };
    const params = new URLSearchParams({
        season_index: String(snapshot.season_index), snapshot_id: String(snapshot.id),
    });
    if (selection.mode === "month")
        params.set("month", selection.month);
    if (selection.mode === "semester" || selection.mode === "range") {
        params.set("start_month", selection.startMonth);
        params.set("end_month", selection.endMonth);
    }
    const url = `/api/careers/${state.careerId}/sporting-reports?${params}`;
    const setSelection = (next) => {
        temporalContext = { key, selection: next, search: "" };
        void render();
    };
    const shell = (subtitle, body, actions = "", periodControls = "") => {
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
        const picker = content.querySelector("[data-temporal-snapshot]");
        if (picker)
            picker.onchange = () => selectSnapshot(Number(picker.value));
    };
    shell(temporalText("scope"), `<p role="status" class="muted">${temporalText("loading")}</p><div class="card skeleton temporal-report-loading"></div>`);
    bindContent();
    let report;
    try {
        report = await api(url);
    }
    catch (error) {
        if (!isCurrent())
            return;
        shell(temporalText("scope"), emptyState(temporalText("error"), String(error.message), `<button class="button" data-temporal-retry>${temporalText("retry")}</button>`));
        const retry = content.querySelector("[data-temporal-retry]");
        if (retry)
            retry.onclick = () => { void render(); };
        finishPerformanceRun(currentPerformanceRun(), "error", true);
        return;
    }
    if (!isCurrent())
        return;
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
function temporalControls(selection, months, cutMonth) {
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
function bindTemporalReport(selection, months, cutMonth, setSelection, url) {
    const mode = content.querySelector("[data-temporal-mode]");
    if (mode)
        mode.onchange = () => {
            const latest = months.at(-1) ?? cutMonth;
            if (mode.value === "season")
                setSelection({ mode: "season" });
            else if (mode.value === "month")
                setSelection({ mode: "month", month: latest });
            else if (mode.value === "semester")
                setSelection(temporalSemester(latest));
            else {
                const startMonth = selection.mode === "semester" ? selection.startMonth : months[0] ?? latest;
                const endMonth = selection.mode === "semester" ? selection.endMonth : latest;
                setSelection({ mode: "range", startMonth, endMonth });
            }
        };
    const semester = content.querySelector("[data-temporal-semester]");
    if (semester)
        semester.onchange = () => setSelection(temporalSemester(semester.value));
    const month = content.querySelector("[data-temporal-month-picker]");
    if (month)
        month.onchange = () => setSelection({ mode: "month", month: month.value });
    $$("[data-temporal-open-month]", content).forEach(button => {
        button.onclick = () => setSelection({ mode: "month", month: button.dataset.temporalOpenMonth });
    });
    const form = content.querySelector("[data-temporal-period]");
    if (form)
        form.onsubmit = event => {
            event.preventDefault();
            if (selection.mode !== "range")
                return;
            const data = new FormData(form);
            const startMonth = String(data.get("startMonth"));
            const endMonth = String(data.get("endMonth"));
            if (startMonth > endMonth) {
                const error = form.querySelector(".temporal-filter-error");
                if (error)
                    error.textContent = temporalText("invalid");
            }
            else
                setSelection({ mode: "range", startMonth, endMonth });
        };
    const download = content.querySelector("[data-temporal-export]");
    if (download)
        download.onclick = async () => {
            download.disabled = true;
            try {
                const markdown = await api(`${url}&format=markdown`);
                if (download.isConnected)
                    downloadText(markdown.fileName, markdown.content, "text/markdown;charset=utf-8");
            }
            catch (error) {
                if (download.isConnected)
                    toast(`${temporalText("downloadError")}. ${error.message}`);
            }
            finally {
                download.disabled = false;
            }
        };
    const search = content.querySelector("[data-temporal-search]");
    if (!search)
        return;
    const filterPlayers = () => {
        const normalized = (text) => text.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
        const query = normalized(search.value.trim());
        const cards = $$("[data-temporal-player]", content);
        let found = 0;
        for (const card of cards) {
            card.hidden = !normalized(card.dataset.temporalPlayer || "").includes(query);
            if (!card.hidden)
                found++;
        }
        const count = content.querySelector("[data-temporal-player-count]");
        if (count)
            count.textContent = found ? `${num(found)} / ${num(cards.length)} ${temporalText("players")}` : temporalText("noPlayers");
    };
    search.value = temporalContext?.search ?? "";
    if (search.value)
        filterPlayers();
    search.oninput = () => {
        if (temporalContext)
            temporalContext = { ...temporalContext, search: search.value };
        filterPlayers();
    };
}
function temporalRecord(matches) {
    return ["V", "E", "D"].map(result => num(matches.filter(match => match.result === result).length)).join("–");
}
function temporalBody(report) {
    const months = report.months;
    const games = months.flatMap(month => month.matches);
    const sum = (key) => months.reduce((total, month) => total + month[key], 0);
    const completeTotal = (key) => months.some(month => month[key] == null) ? null : months.reduce((total, month) => total + (month[key] ?? 0), 0);
    const score = (goalsFor, goalsAgainst) => `${temporalNumber(goalsFor)} / ${temporalNumber(goalsAgainst)}`;
    const period = report.period;
    const label = period ? temporalPeriodLabel(period.startMonth, period.endMonth)
        : temporalPeriodLabel(months[0].month, months.at(-1).month);
    const summary = `<div class="grid metrics temporal-metrics">
        ${metric(temporalText("games"), num(games.length), `${temporalRecord(games)} ${temporalText("record")}`, "green")}
        ${metric(temporalText("goals"), score(completeTotal("goalsFor"), completeTotal("goalsAgainst")), `${num(sum("resultCoverage"))}/${num(games.length)} ${temporalText("results").toLocaleLowerCase(atlasLanguage())}`)}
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
        { label: temporalText("month"), sortable: false }, { label: temporalText("games"), cls: "num", sortable: false },
        { label: temporalText("record"), cls: "num", sortable: false }, { label: temporalText("goals"), cls: "num", sortable: false },
        { label: temporalText("league"), cls: "num", sortable: false }, { label: temporalText("rate"), cls: "num", sortable: false },
        { label: temporalText("exports"), cls: "num", sortable: false },
        { label: temporalText("averagePossession"), cls: "num", sortable: false },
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
function temporalStrengthSummary(value) {
    if (!value)
        return "";
    const gap = value.gap != null && value.gap > 0 ? "+" : "";
    return `<p class="chart-note"><b>${temporalText("fieldStrength")}</b> · ${temporalNumber(value.own, 2)} / ${temporalNumber(value.opponent, 2)}
        · ${temporalText("strengthGap")} ${gap}${temporalNumber(value.gap, 2)}
        · ${num(value.games)}/${num(value.eligible)} ${temporalText("fixtures")}
        ${value.partial ? `(${num(value.partial)} ${temporalText("partialStrength")})` : ""}</p>`;
}
function temporalFixtureStrength(value) {
    if (!value)
        return temporalText("noData");
    return [value.own, value.opponent].map(side => `${temporalNumber(side.average, 2)} <small>(${num(side.known)}/${num(side.played)})</small>`).join(" / ");
}
function temporalFixtures(games) {
    return table([
        { label: temporalText("date") }, { label: temporalText("opponent") }, { label: temporalText("competition") },
        { label: temporalText("venue") }, { label: temporalText("score"), sortable: false },
        { label: temporalText("fieldStrength"), sortable: false },
        { label: "xG / xGA", sortable: false }, { label: temporalText("shots"), cls: "num" },
        { label: temporalText("passes"), cls: "num" }, { label: temporalText("possession"), cls: "num" }, { label: "MatchStats" },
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
function temporalCategory(category) {
    const labels = {
        profissional: ["Profissional", "Professional", "Profesional"],
        academia: ["Base", "Academy", "Cantera"],
        emprestado: ["Emprestado", "On loan", "Cedido"],
        "academia histórica": ["Base histórica", "Former academy", "Cantera histórica"],
        "histórico/saída": ["Histórico / saída", "Former squad", "Histórico / salida"],
    };
    return labels[category]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0]
        || category || temporalText("noData");
}
function temporalSquad(report) {
    const series = new Map();
    for (const month of report.months) {
        for (const player of month.players) {
            const history = series.get(player.playerEaId) ?? [];
            history.push({ month: month.month, player });
            series.set(player.playerEaId, history);
        }
    }
    const roster = [...series.values()].map(history => {
        const last = history.at(-1).player;
        const tracked = history.filter(row => row.player.minutes != null);
        const minutes = tracked.length ? tracked.reduce((total, row) => total + (row.player.minutes ?? 0), 0) : null;
        const rated = history.filter(row => row.player.averageRating != null);
        const ratedMatches = rated.reduce((total, row) => total + row.player.matchesWithRating, 0);
        const rating = ratedMatches ? rated.reduce((total, row) => total + (row.player.averageRating ?? 0) * row.player.matchesWithRating, 0) / ratedMatches : null;
        const stats = report.playerStatistics?.[last.playerEaId];
        return { history, last, minutes: stats?.minutes ?? minutes, rating: stats?.averageRating ?? rating,
            ratedMatches: stats?.matchesWithRating ?? ratedMatches };
    }).sort((a, b) => (b.minutes ?? -1) - (a.minutes ?? -1) || a.last.name.localeCompare(b.last.name, atlasLanguage()));
    const metrics = (player, key) => {
        const value = player.detailedStats?.[key];
        return value == null ? temporalText("noData") : `${num(value)} <small>(${num(player.detailedCoverage?.[key])}/${num(player.detailedMatches)})</small>`;
    };
    const players = roster.map(({ history, last, minutes, rating, ratedMatches }) => {
        const rows = history.map(({ month, player }) => `<tr>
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
            { label: temporalText("month") }, { label: temporalText("category") }, { label: temporalText("position") },
            { label: temporalText("overall"), cls: "num" }, { label: temporalText("potential"), cls: "num" },
            { label: temporalText("minutes"), cls: "num" }, { label: temporalText("rating"), cls: "num" },
            { label: temporalText("playerGoals"), cls: "num" }, { label: temporalText("assists"), cls: "num" },
        ].map(header => ({ ...header, sortable: false })), rows)}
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
const reportMetricNamesPt = {
    secondary_assist: "Assistências secundárias", assists_from_dummy: "Assistências de corta-luz",
    assists_from_shots: "Assistências de finalização", tracker_non_set_piece_shots: "Finalizações sem bola parada",
    npk_finishing_delta: "Gols sem pênaltis − NPK-xG", xg_plus_xa: "NPK-xG + xA", expected_assists: "xA",
    own_goals: "Gols contra", passes_incomplete_derived: "Passes errados", passes_intercepted: "Passes interceptados pelo rival",
    offside_passes: "Passes em impedimento", crosses_blocked: "Cruzamentos bloqueados", knock_ons: "Adiantadas",
    tracker_completed_through_passes_including_lobbed: "Enfiadas certas, incluindo as altas",
    beaten_in_defensive_third: "Superado no terço defensivo", beaten_in_box: "Superado na área",
    tackled_by_opponent: "Desarmes sofridos", dribbles_failed_derived: "Dribles errados",
    offsides_caused: "Impedimentos provocados", save_punch_to_clearance: "Cortes com soco",
    penalty_goals_conceded: "Gols de pênalti sofridos",
    goals_derived: "Gols", npk_goals: "Gols sem pênalti", assists: "Assistências", shots: "Finalizações",
    shots_on_target: "No alvo", shots_off_target_derived: "Fora do alvo", shots_blocked: "Chutes bloqueados",
    shot_on_target_pct: "Precisão das finalizações", key_passes: "Passes-chave", fk_goals: "Gols de falta",
    pk_goals: "Gols de pênalti", offsides: "Impedimentos", corners_won: "Escanteios ganhos",
    passes: "Passes", passes_completed: "Passes certos", pass_accuracy_pct_derived: "Precisão de passe",
    passes_under_pressure: "Passes sob pressão", passes_completed_under_pressure: "Passes certos sob pressão",
    pressure_pass_accuracy_pct: "Precisão sob pressão", crosses_attempted: "Cruzamentos",
    crosses_delivered: "Cruzamentos certos", cross_success_pct_derived: "Precisão de cruzamento",
    dribbles: "Dribles", dribbles_completed: "Dribles certos", dribble_success_pct_derived: "Sucesso em dribles",
    skillmove_beats: "Dribles com habilidade", nutmegs: "Canetas", possession_won: "Posse recuperada",
    possession_lost: "Posse perdida", possession_balance: "Saldo de posse", beaten_by_opponent: "Driblado pelo adversário",
    beat_with_pass: "Superado por passe", tackles: "Desarmes", stand_tackles: "Botes em pé",
    stand_tackles_won: "Botes em pé certos", stand_tackle_success_pct_derived: "Sucesso em botes em pé",
    slide_tackles: "Carrinhos", slide_tackles_won: "Carrinhos certos", slide_tackle_success_pct_derived: "Sucesso em carrinhos",
    interceptions: "Interceptações", blocks: "Bloqueios defensivos", clearances: "Afastamentos",
    offense_duels_attempted: "Duelos ofensivos", offense_duels_won: "Duelos ofensivos ganhos",
    offense_duel_success_pct_derived: "Sucesso em duelos ofensivos", defense_duels_attempted: "Duelos defensivos",
    defense_duels_won: "Duelos defensivos ganhos", defense_duel_success_pct_derived: "Sucesso em duelos defensivos",
    aerial_duels_attempted: "Duelos aéreos", aerial_duels_won: "Duelos aéreos ganhos",
    aerial_duel_success_pct_derived: "Sucesso em duelos aéreos", combined_duel_success_pct: "Sucesso em duelos",
    fouls_committed: "Faltas cometidas", fouls_won: "Faltas sofridas", yellow_card_events: "Amarelos",
    red_dismissals: "Expulsões", penalties_committed: "Pênaltis cometidos", penalties_won: "Pênaltis sofridos",
    saves: "Defesas", shots_against: "Chutes enfrentados", saving_shots_on_target: "Chutes no alvo enfrentados",
    save_success_pct_derived: "Percentual de defesas", penalty_saves: "Defesas de pênalti",
    shootout_saves: "Defesas em disputa de pênaltis", punches: "Socos na bola", dives_at_feet: "Saídas aos pés",
    saving_crosses: "Cruzamentos interceptados", goals_conceded: "Gols sofridos", xg_per_shot: "NPK-xG por chute",
    xg_plus_xa_per90: "NPK-xG + xA por 90 min",
};
function reportRateLine(rate) {
    if (!rate)
        return "";
    const game = atlasLanguage() === "pt-BR" ? "jogo" : atlasLanguage() === "es-ES" ? "partido" : "game";
    const mean = rate.perGame == null ? "" : `${num(rate.perGame, 3)}/${game} · `;
    const coverage = rate.coveragePct == null ? "" : ` · ${num(rate.coveragePct, 1)}%`;
    return `<small class="table-subline">${mean}${num(rate.perMinute, 6)}/min · ${num(rate.per90, 3)}/90
        <br>${appearanceNumber(rate.minutes)} min${coverage}</small>`;
}
function reportStatGroups(values, total) {
    const pt = atlasLanguage() === "pt-BR";
    const es = atlasLanguage() === "es-ES";
    const sectionNames = pt ? ["Finalização", "Drible e posse", "Defesa", "Duelos", "Disciplina", "Goleiro"]
        : es ? ["Finalización", "Regates y posesión", "Defensa", "Duelos", "Disciplina", "Portería"] : [];
    const passing = matchPassingLabels();
    const groupExtras = [
        ["npk_goals", "shot_on_target_pct", "xg_per_shot", "xg_plus_xa_per90"], ["possession_balance"],
        [], ["combined_duel_success_pct"], [], [],
    ];
    const groups = detailedStatGroups.map((group, index) => ({ label: sectionNames[index] || group.label,
        keys: [...group.keys, ...groupExtras[index]] }));
    groups.splice(1, 0, { label: pt ? "Passes" : es ? "Pases" : "Passing",
        keys: [...detailedPassingKeys, "pressure_pass_accuracy_pct", ...extraPlayerPassingKeys] });
    groups.splice(1, 0, { label: pt ? "Criação" : es ? "Creación" : "Chance creation", keys: [] });
    const foundations = ["finalizacao", "criacao", "passes", "posse", "defesa", "duelos", "disciplina", "goleiro"];
    const assigned = new Map(Object.entries(values.rates || {}).filter(([, rate]) => rate.foundation)
        .map(([key, rate]) => [key, rate.foundation]));
    for (const [index, group] of groups.entries()) {
        group.keys = [...Array.from(assigned).filter(([, id]) => id === foundations[index]).map(([key]) => key),
            ...group.keys.filter(key => !assigned.has(key))];
    }
    const displayed = new Set(groups.flatMap(group => group.keys));
    groups.push({ label: pt ? "Outros indicadores" : es ? "Otros indicadores" : "Other metrics",
        keys: Object.keys(values.values).filter(key => key !== "minutes_played" && !displayed.has(key)) });
    const labels = { ...detailedStatLabels, ...passing.metrics, ...(pt ? reportMetricNamesPt : {}) };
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
function reportGoalkeeperMarkup(stats, total) {
    if (!stats)
        return "";
    const language = atlasLanguage();
    const words = language === "pt-BR" ? ["Defesas / chutes do rival no alvo", "Defesas por 90", "Gols sofridos por 90"]
        : language === "es-ES" ? ["Paradas / tiros a puerta del rival", "Paradas por 90", "Goles encajados por 90"]
            : ["Saves / opponent shots on target", "Saves per 90", "Goals conceded per 90"];
    const totals = language === "pt-BR" ? ["Defesas", "Gols sofridos"] : language === "es-ES"
        ? ["Paradas", "Goles encajados"] : ["Saves", "Goals conceded"];
    const saves = stats.rates?.saves;
    const conceded = stats.rates?.goals_conceded;
    const metrics = [
        { value: stats.saveRatePct, count: stats.sample.saveRate, name: words[0], suffix: " %" },
        { value: saves?.total ?? stats.savesPer90, count: stats.sample.savesPer90,
            name: saves?.total != null ? totals[0] : words[1], suffix: "", rate: saves },
        { value: conceded?.total ?? stats.goalsConcededPer90, count: stats.sample.goalsConceded,
            name: conceded?.total != null ? totals[1] : words[2], suffix: "", rate: conceded },
        { value: stats.goalsPrevented, count: stats.sample.goalsPrevented, name: "xGA − GA", suffix: "", rate: stats.rates?.goalsPrevented },
        { value: stats.rates?.goalsPrevented ? null : stats.goalsPreventedPer90,
            count: stats.sample.goalsPrevented, name: "xGA − GA / 90", suffix: "" },
    ];
    const rows = metrics.filter(metric => metric.value != null).map(metric => `<div><span>${esc(metric.name)}</span>
        <strong>${num(metric.value, 2)}${metric.suffix}${total === undefined ? "" : ` <small>(${num(metric.count)}/${num(total)})</small>`}${reportRateLine(metric.rate)}</strong></div>`);
    const sample = total !== undefined && stats.sample.appearances != null
        ? `<p class="muted">${esc(temporalText("goalkeeperSample").replace("{total}", num(total)).replace("{context}", num(stats.sample.appearances)))}</p>` : "";
    return rows.length ? `<div class="detailed-stat-groups"><section class="detailed-stat-group"><h4>${temporalText("goalkeeperContext")}</h4>
        <p class="muted">${temporalText("goalkeeperHelp")}</p>${sample}${rows.join("")}</section></div>` : "";
}
function temporalRatingConsistency(stats) {
    const values = stats.regularity;
    if (!values)
        return "";
    const rated = stats.matchesWithRating;
    const rows = [7, 8, 9].map(cut => {
        const key = `ratingAtLeast${cut}`;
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
function temporalPlayerStatisticsMarkup(stats, playerId) {
    const source = (values, name) => {
        if (!values)
            return "";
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
        { label: temporalText("date") }, { label: temporalText("opponent") }, { label: tr("matchPosition") }, { label: temporalText("minutes"), cls: "num" },
        { label: temporalText("rating"), cls: "num" }, { label: temporalText("fieldStrength") }, { label: temporalText("source") },
    ].map(column => ({ ...column, sortable: false })), fixtures)}` : ""}`;
}
function bindTemporalPlayerStatistics(report) {
    for (const card of $$("[data-temporal-player-id]", content)) {
        const id = Number(card.dataset.temporalPlayerId);
        const total = report.playerStatistics?.[id];
        const host = card.querySelector("[data-temporal-player-stats]");
        if (!host || !total)
            continue;
        const populate = () => {
            if (host.firstElementChild)
                return;
            const available = new Map([["", total]]);
            for (const month of report.months) {
                const metrics = month.players.find(player => player.playerEaId === id)?.statistics;
                if (metrics)
                    available.set(month.month, metrics);
            }
            const saved = temporalContext?.metricMonths?.[id] ?? "";
            const selected = available.has(saved) ? saved : "";
            host.innerHTML = `<div class="card-title-row"><h3>${temporalText("individualStats")}</h3>
                ${available.size > 2 ? `<label class="page-filter"><span>${temporalText("metricPeriod")}</span><select>
                ${[...available.keys()].map(key => temporalOption(key, key ? temporalMonthLabel(key) : temporalText("currentPeriod"), selected)).join("")}
                </select></label>` : ""}</div><div data-player-metrics-content></div>`;
            const target = host.querySelector("[data-player-metrics-content]");
            const show = (key) => {
                target.innerHTML = temporalPlayerStatisticsMarkup(available.get(key) || total, id);
                bindPlayerAndMatchLinks(target);
            };
            show(selected);
            const picker = host.querySelector("select");
            if (picker)
                picker.onchange = () => {
                    if (temporalContext)
                        temporalContext = { ...temporalContext, metricMonths: { ...temporalContext.metricMonths, [id]: picker.value } };
                    show(picker.value);
                };
        };
        card.ontoggle = () => { if (card.open)
            populate(); };
        if (state.history[state.historyIndex]?.details?.includes(card.dataset.historyDetail || ""))
            populate();
    }
}
let attributeReportContext = null;
function attributeReportTitle() {
    return ["Evolução de atributos", "Attribute development", "Evolución de atributos"][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function attributeLabel(report, key) {
    return report.labels[key]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? key;
}
function attributeValue(value) { return value == null ? "—" : num(value); }
function attributeMoney(value) { return value == null ? "—" : money(value); }
function attributeChange(value) {
    return value == null ? "—" : `<span class="attribute-change ${value > 0 ? "up" : value < 0 ? "down" : ""}">${value > 0 ? "+" : ""}${num(value)}</span>`;
}
function attributePoint(point) {
    return point ? `${dateText(point.date)} · #${point.snapshotId}` : "—";
}
function attributeSummaryChange(c, key) {
    const value = c.values[key];
    return `${attributeValue(value.current)} <small>(${attributeChange(value.delta)})</small>`;
}
function attributePlayStylesMarkup(report, c, monthly) {
    if (!Object.values(c.playStyles || {}).some(value => value.initial.state !== "absent" || value.current.state !== "absent"))
        return "";
    const t = (key) => esc(attributeLabel(report, key));
    const list = (value) => !value || value.state === "absent" ? "—"
        : value.state === "partial" ? `${value.items.map(esc).join(", ") || "—"} (${t("psPartial")})`
            : value.items.map(esc).join(", ") || t("psNone");
    const changes = (items) => items == null ? "—" : items.map(esc).join(", ") || "—";
    const columns = ["psTitle", "initial", monthly ? "final" : "current", "psAdded", "psRemoved"]
        .map(key => ({ label: t(key), sortable: false }));
    return `<section class="attribute-report-playstyles-history"><h4>${t("psTitle")}</h4>${table(columns, ["regular", "plus"].map(level => {
        const value = c.playStyles?.[level];
        return `<tr><td>${t(level === "regular" ? "psRegular" : "psPlus")}</td><td>${list(value?.initial)}</td><td>${list(value?.current)}</td><td>${changes(value?.added)}</td><td>${changes(value?.removed)}</td></tr>`;
    }))}</section>`;
}
function attributePlayerPlayStylesMarkup(report, player) {
    const t = (key) => esc(attributeLabel(report, key)), saved = player.savePlayStyles;
    const liveAvailable = report.savePlayStyles?.state === "available" && saved?.state === "recorded";
    const fields = ["regular", "plus"].map(level => {
        const live = liveAvailable ? saved?.[level] : undefined;
        const value = live && live.state !== "absent" ? live : player.comparison.playStyles?.[level]?.current;
        const text = !value || value.state === "absent" ? t("missing")
            : value.items.map(esc).join(", ") || (value.state === "recorded" ? t("psNone") : t("missing"));
        return `<div><dt>${t(level === "regular" ? "psRegular" : "psPlus")}</dt><dd>${text}</dd></div>`;
    }).join("");
    return `<section class="attribute-report-playstyles"><h3>${t("psTitle")}</h3><dl class="attribute-contract-grid">${fields}</dl></section>`;
}
function attributeComparisonMarkup(report, c, monthly = false) {
    const t = (key) => esc(attributeLabel(report, key));
    const columns = [{ label: t("attribute") }, { label: t("initial"), cls: "num" },
        { label: t(monthly ? "final" : "current"), cls: "num" }, { label: "Δ", cls: "num" }].map(h => ({ ...h, sortable: false }));
    const group = (title, keys) => `<section class="attribute-report-group"><h4>${title === "overallPotential" ? `${t("overall")} / ${t("potential")}` : t(title)}</h4>${table(columns, keys.map(key => {
        const v = c.values[key];
        return `<tr><td>${t(key)}</td><td class="num">${attributeValue(v.initial)}</td><td class="num">${attributeValue(v.current)}</td><td class="num">${attributeChange(v.delta)}</td></tr>`;
    }))}</section>`;
    return `<p class="muted">${t("initial")}: ${attributePoint(c.initial)} · ${t(monthly ? "final" : "current")}: ${attributePoint(c.current)}</p>
        <div class="attribute-report-groups">${group(monthly ? "overallPotential" : "seasonDelta", ["overall", "potential"])}${Object.entries(report.groups).map(([name, fields]) => group(name, fields)).join("")}</div>${monthly ? attributePlayStylesMarkup(report, c, true) : ""}`;
}
function attributeContractMarkup(report, player) {
    const t = (key) => esc(attributeLabel(report, key)), c = player.contract, r = c.remaining;
    const remaining = r?.expired ? t("expired") : r?.precision === "year" ? `${t("approx")} ${num(r.years)} ${t("years")}`
        : r ? `${num(r.days)} ${t("days")}` : "—";
    const fields = [
        ["club", esc(c.teamName || c.teamEaId || "—")], ["wage", attributeMoney(c.weeklyWage)],
        ["annualWage", attributeMoney(c.annualWage)], ["signed", c.signedDate ? dateText(c.signedDate) : "—"],
        ["duration", c.durationMonths == null ? "—" : `${num(c.durationMonths)} ${t("months")}`],
        ["expiry", esc(c.expires || "—")], ["remaining", remaining],
        ["role", c.role == null ? "—" : t(`role${c.role}`)], ["signingBonus", attributeMoney(c.signingBonus)],
        ["market", player.market ? attributeMoney(player.market.value) : "—"],
    ];
    return `<section class="attribute-report-contract"><h3>${t("contract")}</h3>
        ${c.state !== "recorded" ? `<p class="muted">${t(c.state === "absent" ? "noContract" : "partialContract")}</p>` : ""}
        <dl class="attribute-contract-grid">${fields.map(([key, value]) => `<div><dt>${t(key)}</dt><dd>${value}</dd></div>`).join("")}</dl>
        <p class="muted">${t("cutoff")}: ${dateText(c.date)} · #${c.snapshotId}. ${t("roleNote")}</p>
        ${r?.precision === "year" ? `<p class="muted">${t("yearOnly")}</p>` : ""}
        <p class="muted">${player.market ? `${esc(player.market.modelId)} · ${dateText(player.market.date)} · #${player.market.snapshotId}` : t("marketMissing")}</p>
        ${c.loans.map(loan => `<p>${t("loan")}: ${esc(loan.parentTeamName || loan.parentTeamId)} → ${esc(loan.loanTeamName || loan.loanTeamId)} · ${loan.endDate ? dateText(loan.endDate) : "—"}<br>
            ${t("optionToBuy")}: ${t(loan.optionToBuy == null ? "missing" : loan.optionToBuy ? "yes" : "no")}</p>`).join("")}
        </section>`;
}
function attributePlayerMarkup(report, player) {
    const t = (key) => esc(attributeLabel(report, key)), c = player.comparison;
    const changes = c.comparableAttributes ? `↑ ${c.increased} · ↓ ${c.decreased}` : t("incomparable");
    return `<details class="story-player attribute-report-player" data-history-detail="attribute-player-${player.playerEaId}" data-attribute-player="${esc(`${player.name} ${player.playerEaId}`)}">
        <summary><span><strong>${esc(player.name)}</strong><small>${esc(player.position || "—")} · ${t(player.status)} · ${t("age")}: ${attributeValue(player.age)}</small></span>
            <span>${t("overall")} <b>${attributeSummaryChange(c, "overall")}</b> · ${t("potential")} <b>${attributeSummaryChange(c, "potential")}</b><small class="table-subline">${changes}</small>
                <small class="table-subline">${t("wage")}: ${attributeMoney(player.contract.weeklyWage)} · ${t("expiry")}: ${esc(player.contract.expires || "—")}</small></span></summary>
        <div class="story-player-body"><div>${playerLink(player.playerEaId, player.name)}</div>
            ${player.partialSeason ? `<p class="muted">${t("partial")}: ${attributePoint(c.initial)}</p>` : ""}
            ${player.includesBeforeClub ? `<p class="muted">${t("beforeClub")}</p>` : ""}
            ${!player.currentRecorded ? `<p class="muted">${t("noCurrent")}. ${t("lastObserved")}: ${attributePoint(player.lastObserved)}</p>` : ""}
            <p>${c.comparableAttributes ? `${num(c.increased)} ${t("increased")} · ${num(c.decreased)} ${t("decreased")}` : t("incomparable")}</p>
            ${attributeComparisonMarkup(report, c)}${attributePlayerPlayStylesMarkup(report, player)}${attributeContractMarkup(report, player)}
            <section><h3>${t("monthDetail")}</h3><p class="muted">${report.period.startMonth} → ${report.period.endMonth}</p>
                ${player.months.map(m => `<details class="attribute-report-month" data-history-detail="attribute-month-${player.playerEaId}-${m.month}" data-attribute-month="${player.playerEaId}:${m.month}">
                    <summary>${esc(temporalMonthLabel(m.month))} <span>${m.state === "absent" ? t("missing") : `${t("overall")}: ${attributeSummaryChange(m.comparison, "overall")} · ↑ ${m.comparison.increased} ↓ ${m.comparison.decreased}`}</span></summary>
                    <div class="attribute-month-body"></div></details>`).join("")}
            </section></div></details>`;
}
async function renderAttributeReport(isCurrent) {
    const snapshot = currentSnapshot();
    if (!snapshot)
        return;
    const key = `${state.careerId}:${snapshot.id}`;
    const context = attributeReportContext?.key === key ? attributeReportContext
        : { key, selection: { mode: "season" }, scope: "professional", search: "" };
    attributeReportContext = context;
    const selection = context.selection, cutMonth = snapshot.career_date.slice(0, 7);
    const params = new URLSearchParams({ season_index: String(snapshot.season_index), snapshot_id: String(snapshot.id), scope: context.scope });
    if (selection.mode === "month")
        params.set("month", selection.month);
    if (selection.mode === "semester" || selection.mode === "range") {
        params.set("start_month", selection.startMonth);
        params.set("end_month", selection.endMonth);
    }
    const url = `/api/careers/${state.careerId}/sporting-reports/attributes?${params}`;
    const shell = (body, controls = "", actions = "") => {
        const seasons = [...new Map(state.snapshots.map(s => [Number(s.season_index), s.season_label || String(s.season_index)])).entries()];
        content.innerHTML = `<div class="content-inner wide season-report-page temporal-report attribute-report">
            ${pageHead(attributeReportTitle(), `${esc(snapshot.managed_team_name || "")} · ${dateText(snapshot.career_date)} · #${snapshot.id}`, actions)}
            ${seasonReportTabs("attributes")}<form class="page-filter-bar temporal-period" data-temporal-period>
                <label class="page-filter"><span>${temporalText("season")}</span><select data-season-report-season>${seasons.map(([id, name]) => temporalOption(id, name, snapshot.season_index)).join("")}</select></label>
                <label class="page-filter"><span>${temporalText("snapshot")}</span><select data-temporal-snapshot>${state.snapshots.filter(s => Number(s.season_index) === Number(snapshot.season_index)).map(s => temporalOption(s.id, `${dateText(s.career_date)} · #${s.id}`, snapshot.id)).join("")}</select></label>
                ${controls}</form>${body}</div>`;
        bindContent();
        const picker = content.querySelector("[data-temporal-snapshot]");
        if (picker)
            picker.onchange = () => selectSnapshot(Number(picker.value));
    };
    shell(`<p role="status">${temporalText("loading")}</p>`);
    let report;
    try {
        report = await api(url);
    }
    catch (error) {
        if (!isCurrent())
            return;
        shell(emptyState(temporalText("error"), String(error.message), `<button class="button" data-attribute-retry>${temporalText("retry")}</button>`));
        const retry = content.querySelector("[data-attribute-retry]");
        if (retry)
            retry.onclick = () => { void render(); };
        finishPerformanceRun(currentPerformanceRun(), "error", true);
        return;
    }
    if (!isCurrent())
        return;
    const t = (word) => esc(attributeLabel(report, word));
    const controls = `<label class="page-filter"><span>${t("scope")}</span><select data-attribute-scope>${["professional", "youth", "loans", "season"].map(s => temporalOption(s, attributeLabel(report, s), context.scope)).join("")}</select></label>${temporalControls(selection, report.availableMonths, cutMonth)}`;
    shell(`<p class="data-note">${t("note")}</p><section class="card pad"><div class="story-report-controls"><label>${t("search")}<input type="search" data-attribute-search value="${esc(context.search)}" aria-label="${t("search")}"></label><span data-attribute-count aria-live="polite">${num(report.playerCount)} ${t("scope")}</span></div>
        <p class="muted">${t("period")}: ${report.period.startMonth} → ${report.period.endMonth} · ${t("source")}</p>
        <div class="story-player-list">${report.players.map(p => attributePlayerMarkup(report, p)).join("") || `<p>${t("empty")}</p>`}</div></section>`, controls, `<button class="button primary" data-temporal-export>${temporalText("download")}</button>`);
    bindTemporalReport(selection, report.availableMonths, cutMonth, next => {
        attributeReportContext = { ...context, selection: next, search: attributeReportContext?.search ?? "" };
        void render();
    }, url);
    const scope = content.querySelector("[data-attribute-scope]");
    if (scope)
        scope.onchange = () => { attributeReportContext = { ...context, scope: scope.value, search: attributeReportContext?.search ?? "" }; void render(); };
    const search = content.querySelector("[data-attribute-search]");
    const filter = () => {
        if (!search)
            return;
        const normalize = (s) => s.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
        const cards = $$("[data-attribute-player]", content);
        let count = 0;
        cards.forEach(card => { card.hidden = !normalize(card.dataset.attributePlayer || "").includes(normalize(search.value.trim())); if (!card.hidden)
            count++; });
        const total = content.querySelector("[data-attribute-count]");
        if (total)
            total.textContent = count ? `${num(count)} / ${num(report.playerCount)} ${attributeLabel(report, "scope")}` : attributeLabel(report, "empty");
        if (attributeReportContext)
            attributeReportContext = { ...attributeReportContext, search: search.value };
    };
    if (search) {
        search.oninput = filter;
        filter();
    }
    $$("[data-attribute-month]", content).forEach(detail => {
        detail.ontoggle = () => {
            if (!detail.open)
                return;
            const target = detail.querySelector(".attribute-month-body");
            if (!target || target.dataset.loaded)
                return;
            const [id, month] = detail.dataset.attributeMonth.split(":");
            const row = report.players.find(p => p.playerEaId === Number(id))?.months.find(m => m.month === month);
            if (!row)
                return;
            target.innerHTML = row.state === "absent" ? `<p class="muted">${t("missing")}</p>`
                : `${row.partial ? `<p class="muted">${t("partialMonth")}</p>` : ""}${attributeComparisonMarkup(report, row.comparison, true)}`;
            target.dataset.loaded = "true";
        };
    });
    const download = content.querySelector("[data-temporal-export]");
    if (download)
        download.onclick = async () => {
            download.disabled = true;
            const exportParams = new URLSearchParams(params);
            exportParams.set("format", "markdown");
            exportParams.set("language", atlasLanguage());
            exportParams.set("q", attributeReportContext?.search ?? "");
            try {
                const data = await api(`/api/careers/${state.careerId}/sporting-reports/attributes?${exportParams}`);
                if (download.isConnected && isCurrent())
                    downloadText(data.fileName, data.content, "text/markdown;charset=utf-8");
            }
            catch (error) {
                if (download.isConnected)
                    toast(`${temporalText("downloadError")}. ${error.message}`);
            }
            finally {
                download.disabled = false;
            }
        };
}
async function renderMatchCenter(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/matches`);
    if (!isCurrent())
        return;
    const recent = d.completed.slice(-5).reverse(), upcoming = d.upcoming.slice(0, 5), form = d.completed.slice(-10).map((m) => resultCode(m.managed_team_result));
    const next = upcoming[0];
    content.innerHTML = `<div class="content-inner">${pageHead(tr("menuMatches"), dateText(d.snapshot?.career_date), `<button class="button" data-route="schedule">${tr("navSchedule")}</button><button class="button" data-route="results">${tr("navResults")}</button>`)}<div class="grid metrics">${metric("Played", num(d.completed.length), "completed matches")}${metric("Open", num(d.upcoming.length), "upcoming matches", "blue")}${metric("Last 5", form.slice(-5).map(resultPill).join(" "), "across all competitions")}${metric("Last 10", form.map((c) => c).join(" · "), "Form sequence")}${metric("Competitions", num(d.competitions.length), "featuring your club", "green")}</div>${next ? `<section class="card fixture-hero"><div class="fixture-meta">NEXT MATCH · ${competitionLink(next.competition_object_id, next.competition_name)} · ${dateText(next.date)} ${esc(timeText(next.time))}</div><div class="fixture-scoreboard"><div class="fixture-club">${identityLogo(next.homeIdentity, next.home_team_name, "fixture-club-logo")}<h2>${clubLink(next.home_team_ea_id, next.home_team_name)}</h2></div><div class="fixture-score">VS<small>${matchLink(next.fixture_id, "Open match")}</small></div><div class="fixture-club">${identityLogo(next.awayIdentity, next.away_team_name, "fixture-club-logo")}<h2>${clubLink(next.away_team_ea_id, next.away_team_name)}</h2></div></div></section>` : ""}<div class="grid two-col" style="margin-top:14px"><section class="card"><header class="card-header"><h2>${tr("navResults")}</h2><button class="entity-link" data-route="results">All</button></header>${renderMatchRows(recent)}</section><section class="card"><header class="card-header"><h2>Upcoming matches</h2><button class="entity-link" data-route="schedule">All</button></header>${renderMatchRows(upcoming)}</section></div><section class="card" style="margin-top:14px"><header class="card-header"><h2>Competition status</h2></header><div class="card-body grid competition-grid">${d.competitions.map((c) => `<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity, c.competition_name, "competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>${num(c.completed)} of ${num(c.total)} completed</p></div></div></button>`).join("")}</div></section></div>`;
}
async function renderMatchList(mode, isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/matches`);
    if (!isCurrent())
        return;
    const source = mode === "results" ? d.completed.slice().reverse() : d.upcoming;
    const comps = Array.from(new Map(d.competitions.map((c) => [Number(c.competition_object_id), c])).values());
    const rows = state.matchCompetition === "all" ? source : source.filter((m) => String(m.competition_object_id) === String(state.matchCompetition));
    const title = tr(mode === "results" ? "navResults" : "navSchedule");
    const subtitle = dateText(d.snapshot?.career_date);
    content.innerHTML = `<div class="content-inner wide">${pageHead(title, subtitle, `<button class="button" data-route="match-center">${tr("menuMatches")}</button>`)}
      <div class="filter-row"><select id="matchCompetition" class="filter-select"><option value="all">${tr("everyCompetition")}</option>${comps.map((c) => `<option value="${c.competition_object_id}" ${String(state.matchCompetition) === String(c.competition_object_id) ? "selected" : ""}>${esc(c.competition_name)}</option>`).join("")}</select><span class="chip">${num(rows.length)} matches</span></div>
      <section class="card">${table([
        { label: comparisonLabels().date }, { label: lineupLabels().competition }, { label: previewLabels().home }, { label: tr("navResults"), cls: "center" },
        { label: previewLabels().away }, { label: tr("fixtureStatus"), cls: "center" }, { label: "" }
    ], rows.map((m) => `<tr>
        <td data-sort="${esc(m.date || "")}">${dateText(m.date)} <span class="muted">${esc(timeText(m.time))}</span></td>
        <td><span class="inline-identity">${identityLogo(m.competitionIdentity, m.competition_name, "inline-logo")}${competitionLink(m.competition_object_id, m.competition_name)}</span></td>
        <td><span class="inline-identity">${identityLogo(m.homeIdentity, m.home_team_name, "table-club-logo")}${clubLink(m.home_team_ea_id, m.home_team_name)}</span></td>
        <td class="center"><b>${fixtureScoreText(m)}</b></td>
        <td><span class="inline-identity">${identityLogo(m.awayIdentity, m.away_team_name, "table-club-logo")}${clubLink(m.away_team_ea_id, m.away_team_name)}</span></td>
        <td class="center">${fixtureResult(m).completed ? resultPill(m.managed_team_result) : statusBadge(fixtureResult(m).pending ? matchHistoryLabels().scheduled : matchHistoryLabels().unavailable)}${m.detailedStatsAvailable ? `<small class="table-subline">${statusBadge("FC26 Detail", "good")}</small>` : ""}</td>
        <td>${matchLink(m.fixture_id, tr("openFixture"))}</td>
      </tr>`))}</section></div>`;
    $("#matchCompetition", content).onchange = (e) => { state.matchCompetition = e.target.value; void render(false); };
}
const detailedStatLabels = {
    xg: "xG (MXIF)", passes_incomplete_derived: "Incomplete passes", tracker_completed_through_passes_including_lobbed: "Completed through passes (including lobbed)",
    goals_derived: "Goals", assists: "Assists", npk_expected_goals: "NPK-xG", expected_assists: "xA", shots: "Shots", shots_on_target: "Shots on target", shots_off_target_derived: "Off target", shots_blocked: "Blocked shots", key_passes: "Key passes", assists_from_shots: "Shot Assists", assists_from_dummy: "Dummy Assists", fk_goals: "Free-kick goals", pk_goals: "Penalty goals", offsides: "Offsides", offsides_caused: "Offsides caused", corners_won: "Corners won",
    passes: "Passes", passes_completed: "Completed passes", pass_accuracy_pct_derived: "Pass accuracy", passes_under_pressure: "Passes under pressure", passes_completed_under_pressure: "Completed passes under pressure", offside_passes: "Offside passes", passes_intercepted: "Passes intercepted by opponent", crosses_attempted: "Crosses", crosses_delivered: "Completed crosses", crosses_blocked: "Blocked crosses", cross_success_pct_derived: "Cross success",
    dribbles: "Dribbles", dribbles_completed: "Successful dribbles", dribbles_failed_derived: "Failed dribbles", dribble_success_pct_derived: "Dribble success", skillmove_beats: "Beaten with a skill move", nutmegs: "Nutmegs", knock_ons: "Knock-ons", beaten_by_opponent: "Beaten by opponent", beaten_in_defensive_third: "Beaten in defensive third", beaten_in_box: "Beaten in the box", tackled_by_opponent: "Tackled by opponent", beat_with_pass: "Beaten by a pass",
    tackles: "Tackles", tackles_won: "Tackles won", stand_tackles: "Standing tackles", stand_tackles_won: "Standing tackles won", stand_tackle_success_pct_derived: "Standing tackle success", slide_tackles: "Sliding tackles", slide_tackles_won: "Sliding tackles won", slide_tackle_success_pct_derived: "Sliding tackle success", interceptions: "Interceptions", blocks: "Blocks", clearances: "Clearances", possession_won: "Possession won", possession_lost: "Possession lost",
    offense_duels_attempted: "Attacking duels", offense_duels_won: "Attacking duels won", offense_duel_success_pct_derived: "Attacking duel success", defense_duels_attempted: "Defensive duels", defense_duels_won: "Defensive duels won", defense_duel_success_pct_derived: "Defensive duel success", aerial_duels_attempted: "Aerial duels", aerial_duels_won: "Aerial duels won", aerial_duel_success_pct_derived: "Aerial duel success",
    fouls_committed: "Fouls", fouls_won: "Fouls won", yellow_card_events: "Yellow cards", red_dismissals: "Red cards", penalties_committed: "Penalties conceded", penalties_won: "Penalties won",
    saves: "Saves", shots_against: "Shots faced", saving_shots_on_target: "Shots on target faced", save_success_pct_derived: "Save percentage", penalty_saves: "Penalty saves", shootout_saves: "Shoot-out saves", punches: "Punches", dives_at_feet: "Dives at feet", saving_crosses: "Crosses claimed", save_punch_to_clearance: "Punch to clearance", goals_conceded: "Goals conceded", penalty_goals_conceded: "Penalty goals conceded", shootout_goals_conceded: "Shootout goals conceded"
};
const detailedStatGroups = [
    { label: "Attack & chances", keys: ["goals_derived", "assists", "xg", "npk_expected_goals", "expected_assists", "shots", "shots_on_target", "shots_off_target_derived", "shots_blocked", "key_passes", "fk_goals", "pk_goals", "offsides", "offsides_caused", "corners_won"] },
    { label: "Dribbling & possession", keys: ["dribbles", "dribbles_completed", "dribbles_failed_derived", "dribble_success_pct_derived", "skillmove_beats", "nutmegs", "possession_won", "possession_lost", "beaten_by_opponent", "beat_with_pass"] },
    { label: "Defending", keys: ["tackles", "tackles_won", "stand_tackles", "stand_tackles_won", "stand_tackle_success_pct_derived", "slide_tackles", "slide_tackles_won", "slide_tackle_success_pct_derived", "interceptions", "blocks", "clearances"] },
    { label: "Duels", keys: ["offense_duels_attempted", "offense_duels_won", "offense_duel_success_pct_derived", "defense_duels_attempted", "defense_duels_won", "defense_duel_success_pct_derived", "aerial_duels_attempted", "aerial_duels_won", "aerial_duel_success_pct_derived"] },
    { label: "Discipline", keys: ["fouls_committed", "fouls_won", "yellow_card_events", "red_dismissals", "penalties_committed", "penalties_won"] },
    { label: "Goalkeeping", keys: ["saves", "shots_against", "saving_shots_on_target", "save_success_pct_derived", "penalty_saves", "shootout_saves", "punches", "dives_at_feet", "saving_crosses", "goals_conceded"] }
];
const detailedPassingKeys = ["passes", "passes_completed", "passes_incomplete_derived", "passes_intercepted",
    "offside_passes", "tracker_completed_through_passes_including_lobbed", "pass_accuracy_pct_derived", "passes_under_pressure",
    "passes_completed_under_pressure", "crosses_attempted", "crosses_delivered", "cross_success_pct_derived"];
const extraPlayerPassingKeys = ["through_passes_completed", "lobbed_through_passes_completed",
    "ground_passes_completed", "lobbed_passes_completed", "set_piece_passes_completed"];
function detailedStatText(key, value) {
    if (value == null || value === "")
        return "–";
    if (key.includes("pct"))
        return `${num(value, 1)} %`;
    if (key === "xg" || key === "npk_expected_goals" || key === "expected_assists")
        return num(value, 2);
    return num(value, Number(value) % 1 ? 2 : 0);
}
function participationLabels() {
    const lexicon = {
        "pt-BR": { title: "Participação na partida", position: "Posição registrada", minutes: "Minutos internos", entry: "Minuto interno de entrada", paired: "Saída pareada por posição e minuto",
            roles: { starter_finished: "Titular, terminou a partida", starter_substituted: "Titular, saiu durante a partida", substitute_entered: "Reserva utilizado" } },
        "en-GB": { title: "Match participation", position: "Recorded position", minutes: "Internal minutes", entry: "Internal entry minute", paired: "Outgoing player matched by position and minute",
            roles: { starter_finished: "Starter, finished the match", starter_substituted: "Starter, substituted off", substitute_entered: "Substitute, played" } },
        "es-ES": { title: "Participación en el partido", position: "Posición registrada", minutes: "Minutos internos", entry: "Minuto interno de entrada", paired: "Salida emparejada por posición y minuto",
            roles: { starter_finished: "Titular, terminó el partido", starter_substituted: "Titular, fue sustituido", substitute_entered: "Suplente utilizado" } },
    };
    const language = atlasLanguage();
    return language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
}
function savedParticipationMarkup(participation, playerNames) {
    if (!participation)
        return "";
    const labels = participationLabels();
    const role = labels.roles[participation.role];
    if (!role)
        return "";
    const rows = [[labels.minutes, num(participation.minutesPlayedInternal)]];
    if (participation.position)
        rows.unshift([labels.position, pos(participation.position)]);
    if (participation.entryMinuteInternal != null)
        rows.push([labels.entry, num(participation.entryMinuteInternal)]);
    const replaced = playerNames.get(participation.replacedPlayerEaId);
    if (replaced)
        rows.push([labels.paired, replaced]);
    return `<section class="detailed-stat-group" aria-label="${esc(labels.title)}"><h4>${esc(labels.title)}</h4><p>${esc(role)}</p>${rows.map(([label, value]) => `<div><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join("")}</section>`;
}
function detailedPlayerDrawer(p, analysis = "", goalkeeperContext = "", playerNames = new Map()) {
    const s = p.detailedStats || {};
    const hasDetailed = Object.keys(s).length > 0;
    const savedStats = p.saveShootingDefending;
    const extraPassing = p.savePasses || {};
    const passingLabels = matchPassingLabels();
    const extraPassingKeys = extraPlayerPassingKeys.filter(key => extraPassing[key] != null || s[key] != null);
    const participation = savedParticipationMarkup(p.saveParticipation, playerNames) + inferredAppearanceDetails(s, playerNames);
    if (!hasDetailed && !extraPassingKeys.length && !analysis && !goalkeeperContext && !participation && !savedStats)
        return "";
    const context = [
        ["xG+xA /90", s.xg_plus_xa_per90 == null ? "–" : num(s.xg_plus_xa_per90, 2)],
        ["xG per shot", s.xg_per_shot == null ? "–" : num(s.xg_per_shot, 3)],
        ["Passes under pressure", s.pressure_pass_accuracy_pct == null ? "–" : `${num(s.pressure_pass_accuracy_pct, 1)} %`],
        ["Duels", s.combined_duel_success_pct == null ? "–" : `${num(s.combined_duel_success_pct, 1)} %`],
        ["Possession balance", Number(s.possession_balance) >= 0 ? `+${num(s.possession_balance)}` : num(s.possession_balance)]
    ];
    const summary = goalkeeperContext ? "Análise do goleiro e métricas" : extraPassingKeys.length && !hasDetailed && !analysis && !participation && !savedStats
        ? passingLabels.group : "Match profile & all metrics";
    const labels = { ...detailedStatLabels, ...passingLabels.metrics };
    const groups = [...detailedStatGroups];
    groups.splice(1, 0, { label: passingLabels.group, keys: [...detailedPassingKeys, ...extraPassingKeys] });
    const stats = { ...savedStats, ...s };
    for (const key of extraPassingKeys)
        stats[key] = s[key] ?? extraPassing[key];
    return `<details class="match-player-details" data-history-detail="appearance-${Number(p.player_ea_id)}"><summary>${esc(summary)}</summary>${goalkeeperContext}${hasDetailed && !goalkeeperContext ? `<div class="match-context-strip">${context.map((x) => `<div><span>${esc(x[0])}</span><strong>${esc(x[1])}</strong></div>`).join("")}</div>` : ""}<div class="detailed-stat-groups">${participation}${groups.map(g => { const items = g.keys.filter((k) => stats[k] != null); return items.length ? `<div class="detailed-stat-group"><h4>${esc(g.label)}</h4>${items.map((k) => `<div><span>${esc(labels[k] || k)}</span><strong>${appearanceMetric(stats, k)}</strong></div>`).join("")}</div>` : ""; }).join("")}</div>${analysis}</details>`;
}
function matchComparisonRow(label, left, right, format = (v) => num(v), leftBadge = "", rightBadge = "") {
    const home = Number(left), away = Number(right);
    const homeValue = Number.isFinite(home) ? home : 0, awayValue = Number.isFinite(away) ? away : 0;
    const max = Math.max(homeValue, awayValue, 0.0001);
    const barWidth = (value) => value > 0 ? Math.max(2, value / max * 100) : 0;
    const bars = `<div class="match-stat-bars"><i class="home" style="width:${barWidth(homeValue)}%"></i><i class="away" style="width:${barWidth(awayValue)}%"></i></div>`;
    return `<div class="match-stat-row"><strong class="left">${left == null ? "–" : format(homeValue) + leftBadge}</strong><div class="match-stat-label"><span>${esc(label)}</span>${bars}</div><strong>${right == null ? "–" : format(awayValue) + rightBadge}</strong></div>`;
}
function appearanceNumber(value) {
    if (value == null || !Number.isFinite(value))
        return "–";
    return new Intl.NumberFormat(atlasLanguage(), { maximumFractionDigits: 20 }).format(value);
}
function isInferredMetric(stats, key) {
    if (stats?.[key] == null || stats[key] === "")
        return false;
    if (key === "game_rating" && (stats.rating_is_inferred || stats.game_rating_inference?.estimated))
        return true;
    return !!stats[key + "_inferred"] || (Array.isArray(stats.inferred_fields) && stats.inferred_fields.includes(key));
}
function inferredMetricBadge(stats, key) {
    if (!isInferredMetric(stats, key))
        return "";
    const lang = atlasLanguage();
    const label = lang === "pt-BR" ? "Inferido" : lang === "es-ES" ? "Estimado" : "Estimated";
    return " " + statusBadge(label, "warn");
}
function appearanceMetric(stats, key) {
    return detailedStatText(key, stats[key]) + inferredMetricBadge(stats, key);
}
function appearanceXa(stats) {
    return appearanceMetric(stats, "expected_assists");
}
function inferredRatingBadge(stats) {
    if (!isInferredMetric(stats, "game_rating"))
        return "";
    const lang = atlasLanguage();
    return statusBadge(lang === "pt-BR" ? "Nota inferida" : lang === "es-ES" ? "Nota estimada" : "Estimated rating", "warn");
}
function appearanceValue(recorded, detailed, showSource = false, detailSource = "MatchStats") {
    if (recorded == null || detailed == null || recorded === detailed) {
        const value = detailed ?? recorded;
        const formatted = appearanceNumber(value);
        if (!showSource || value == null)
            return formatted;
        const source = detailed != null ? detailSource : tr("careerHistoryValue");
        return `<strong>${formatted}</strong><small class="table-subline">${esc(source)}</small>`;
    }
    return `<strong>${appearanceNumber(detailed)}</strong><small class="table-subline">${esc(detailSource)}</small>
        <small class="table-subline">${esc(tr("careerHistoryValue"))} · ${appearanceNumber(recorded)}</small>`;
}
function matchPassingLabels() {
    const language = atlasLanguage();
    return language === "es-ES" ? { group: "Pases y creación", metrics: {
            through_passes_attempted: "Intentos de pase filtrado raso",
            through_passes_completed: "Pases filtrados rasos completados",
            through_passes_accuracy_pct: "Precisión de pase filtrado raso",
            lobbed_through_passes_attempted: "Intentos de pase filtrado elevado",
            lobbed_through_passes_completed: "Pases filtrados elevados completados",
            lobbed_through_passes_accuracy_pct: "Precisión de pase filtrado elevado",
            line_breaking_passes: "Pases que rompen líneas", wing_passes: "Pases por banda",
            one_two_attempted: "Paredes intentadas", one_two_completed: "Paredes completadas",
            one_two_success_pct: "Precisión de paredes", ground_passes_completed: "Pases rasos completados",
            lobbed_passes_attempted: "Pases elevados intentados", lobbed_passes_completed: "Pases elevados completados",
            lobbed_passes_accuracy_pct: "Precisión de pases elevados",
            set_piece_passes_attempted: "Pases a balón parado intentados", set_piece_passes_completed: "Pases a balón parado completados",
            set_piece_passes_accuracy_pct: "Precisión de pases a balón parado",
        } } : language === "en-GB" ? { group: "Passing & creation", metrics: {
            through_passes_attempted: "Ground through pass attempts",
            through_passes_completed: "Completed ground through passes",
            through_passes_accuracy_pct: "Ground through pass accuracy",
            lobbed_through_passes_attempted: "Lobbed through pass attempts",
            lobbed_through_passes_completed: "Completed lobbed through passes",
            lobbed_through_passes_accuracy_pct: "Lobbed through pass accuracy",
            line_breaking_passes: "Line-breaking passes", wing_passes: "Wide passes",
            one_two_attempted: "One-two attempts", one_two_completed: "Completed one-twos",
            one_two_success_pct: "One-two success rate", ground_passes_completed: "Completed ground passes",
            lobbed_passes_attempted: "Lobbed pass attempts", lobbed_passes_completed: "Completed lobbed passes",
            lobbed_passes_accuracy_pct: "Lobbed pass accuracy",
            set_piece_passes_attempted: "Set-piece pass attempts", set_piece_passes_completed: "Completed set-piece passes",
            set_piece_passes_accuracy_pct: "Set-piece pass accuracy",
        } } : { group: "Passes e criação", metrics: {
            through_passes_attempted: "Enfiadas rasteiras tentadas",
            through_passes_completed: "Enfiadas rasteiras completas",
            through_passes_accuracy_pct: "Acerto nas enfiadas rasteiras",
            lobbed_through_passes_attempted: "Enfiadas pelo alto tentadas",
            lobbed_through_passes_completed: "Enfiadas pelo alto completas",
            lobbed_through_passes_accuracy_pct: "Acerto nas enfiadas pelo alto",
            line_breaking_passes: "Passes que rompem linhas", wing_passes: "Passes pela ponta",
            one_two_attempted: "Tentativas de tabela", one_two_completed: "Tabelas completas",
            one_two_success_pct: "Acerto nas tabelas", ground_passes_completed: "Passes rasteiros completos",
            lobbed_passes_attempted: "Passes pelo alto tentados", lobbed_passes_completed: "Passes pelo alto completos",
            lobbed_passes_accuracy_pct: "Acerto nos passes pelo alto",
            set_piece_passes_attempted: "Passes de bola parada tentados", set_piece_passes_completed: "Passes de bola parada completos",
            set_piece_passes_accuracy_pct: "Acerto nos passes de bola parada",
        } };
}
function matchSourceAudit(comparison, match, performances, kind) {
    if (!comparison)
        return "";
    const lexicon = {
        "pt-BR": { metric: "Métrica", file: "Arquivo da carreira", players: "Comparação por jogador",
            passing: { title: "Comparação de fontes dos passes", labels: ["Passes tentados", "Passes completos", "Precisão de passe", "Passes interceptados", "Impedimentos", "Passes-chave", "Cruzamentos tentados", "Cruzamentos completos", "Precisão dos cruzamentos", "Total de enfiadas completas"] },
            shootingDefending: { title: "Comparação de finalizações e defesa", labels: ["Finalizações", "Finalizações no alvo", "Finalizações para fora", "Finalizações bloqueadas", "Bloqueios defensivos", "Cortes", "Duelos aéreos disputados", "Duelos aéreos ganhos", "Defesas do goleiro"] } },
        "es-ES": { metric: "Métrica", file: "Archivo de la carrera", players: "Comparación por jugador",
            passing: { title: "Comparación de fuentes de pases", labels: ["Pases intentados", "Pases completados", "Precisión de pase", "Pases interceptados", "Fueras de juego", "Pases clave", "Centros intentados", "Centros completados", "Precisión de centros", "Total de pases filtrados completados"] },
            shootingDefending: { title: "Comparación de remates y defensa", labels: ["Remates", "Remates a puerta", "Remates fuera", "Remates bloqueados", "Bloqueos defensivos", "Despejes", "Duelos aéreos disputados", "Duelos aéreos ganados", "Paradas"] } },
        "en-GB": { metric: "Metric", file: "Career file", players: "Player comparison",
            passing: { title: "Passing source comparison", labels: ["Pass attempts", "Completed passes", "Pass accuracy", "Passes intercepted", "Offsides", "Key passes", "Cross attempts", "Completed crosses", "Cross accuracy", "Total completed through passes"] },
            shootingDefending: { title: "Shooting and defending comparison", labels: ["Shots", "Shots on target", "Shots off target", "Blocked shots", "Defensive blocks", "Clearances", "Aerial duels contested", "Aerial duels won", "Goalkeeper saves"] } },
    };
    const language = atlasLanguage();
    const words = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    const { title, labels } = words[kind];
    const keys = kind === "passing"
        ? ["passes", "passes_completed", "pass_accuracy_pct_derived", "passes_intercepted", "offsides", "key_passes",
            "crosses_attempted", "crosses_delivered", "cross_success_pct_derived", "tracker_completed_through_passes_including_lobbed"]
        : ["shots", "shots_on_target", "shots_off_target_derived", "shots_blocked", "blocks", "clearances",
            "aerial_duels_attempted", "aerial_duels_won", "saves"];
    const values = (stats) => {
        const rows = keys.flatMap((key, index) => {
            const pair = stats?.[key];
            return pair ? [`<tr><th scope="row">${esc(labels[index])}</th><td class="num">${detailedStatText(key, pair.careerFile)}</td><td class="num">${detailedStatText(key, pair.liveEditor)}</td></tr>`] : [];
        });
        return rows.length ? table([{ label: words.metric, sortable: false }, { label: words.file, cls: "num", sortable: false }, { label: "Live Editor", cls: "num", sortable: false }], rows) : "";
    };
    const teams = [[match.home_team_name, comparison.home], [match.away_team_name, comparison.away]].map(([name, stats]) => {
        const metrics = values(stats);
        return metrics ? `<div><h4>${esc(name)}</h4>${metrics}</div>` : "";
    }).join("");
    const playerRows = performances.map(p => {
        const metrics = values(comparison.players?.[p.player_ea_id]?.stats);
        return metrics ? `<details class="match-player-details"><summary>${esc(p.display_name || String(p.player_ea_id))}</summary>${metrics}</details>` : "";
    }).join("");
    return `<section aria-label="${esc(title)}"><h3 class="card-title">${esc(title)}</h3>${teams ? `<div class="grid two-col">${teams}</div>` : ""}${playerRows ? `<details class="match-p0-fold"><summary>${esc(words.players)}</summary>${playerRows}</details>` : ""}</section>`;
}
function goalkeeperPlayerContext(side, keeper, interpretationLimit) {
    const reasons = { multiple_goalkeepers: "Mais de um goleiro atuou; os dados coletivos não podem ser atribuídos individualmente.", uncertain_minutes: "Minutos dos goleiros incompletos.", no_goalkeeper: "Goleiro não identificado.", missing_save_rate_input: "Faltam defesas, gols sofridos ou chutes no alvo.", team_saves_mismatch: "Defesas individuais diferem do total da equipe.", goal_concession_mismatch: "Gols sofridos pelo jogador e pela equipe diferem.", shots_on_target_mismatch: "Defesas mais gols sofridos não correspondem aos chutes no alvo.", no_shots_on_target: "O adversário não finalizou no alvo.", missing_goal_concession_pair: "Falta o número de gols sofridos pelo jogador ou pela equipe.", missing_total_opponent_xg: "xG total do adversário indisponível." };
    const values = side.metrics || {};
    const show = (value, precision = 1) => value == null ? "–" : num(value, precision);
    const row = (label, value) => `<div><span>${label}</span><strong>${value}</strong></div>`;
    const limits = [side.saveRateReason, side.goalsPreventedReason].filter(Boolean).filter((reason, index, items) => items.indexOf(reason) === index).map((reason) => reasons[reason] || reason);
    return `<section class="goalkeeper-player-context" aria-label="Análise do goleiro">
      <div class="goalkeeper-player-context-head"><h4>Análise do goleiro</h4><span>${keeper.minutes == null ? "Minutos N/D" : `${show(keeper.minutes, 0)} min`} · ${keeper.saves == null ? "Defesas N/D" : `${show(keeper.saves, 0)} defesas`} · ${keeper.goalsConceded == null ? "Gols sofridos N/D" : `${show(keeper.goalsConceded, 0)} gols sofridos`}</span></div>
      <div class="goalkeeper-player-key">
        <div><span>Taxa de defesa</span><strong>${values.saveRatePct == null ? "–" : `${show(values.saveRatePct)} %`}</strong><small>Defesas ÷ finalizações no alvo do adversário</small></div>
        <div><span>xGA − gols sofridos</span><strong>${show(values.goalsPrevented, 2)}</strong><small>Contexto das chances; não mede mérito individual</small></div>
      </div>
      <div class="goalkeeper-player-support">${row("Finalizações no alvo do adversário", show(values.opponentShotsOnTarget, 0))}${row("Defesas / 90", show(values.savesPer90, 2))}${row("Gols sofridos / 90", show(values.goalsConcededPer90, 2))}${row("xG do adversário", show(values.opponentXg, 2))}${row("xGA − gols sofridos / 90", show(values.goalsPreventedPer90, 2))}</div>
      ${limits.length ? `<p class="goalkeeper-player-limit">${esc(limits.join(" "))}</p>` : ""}
      <p class="goalkeeper-player-source">Fonte: atuação do goleiro e estatísticas coletivas FC26. ${esc(interpretationLimit || "")}</p>
    </section>`;
}
function matchHistoryLabels() {
    const labels = {
        "pt-BR": { preview: "Pré-jogo", scheduled: "Agendado", center: "Central de partidas", meetings: "Confrontos anteriores", recent: "Últimos jogos", through: "Corte da carreira", noMeeting: "Nenhum confronto anterior registrado neste calendário.", noRecent: "Sem resultados anteriores neste corte.", penalties: "pênaltis", participation: "Participação no arquivo da carreira", recorded: "Registrada", unavailable: "Sem registro" },
        "en-GB": { preview: "Match preview", scheduled: "Scheduled", center: "Match centre", meetings: "Previous meetings", recent: "Recent results", through: "Career data as of", noMeeting: "No previous meeting recorded in this calendar.", noRecent: "No earlier results at this cutoff.", penalties: "penalties", participation: "Career file participation", recorded: "Recorded", unavailable: "No record" },
        "es-ES": { preview: "Previa del partido", scheduled: "Programado", center: "Central de partidos", meetings: "Enfrentamientos anteriores", recent: "Últimos partidos", through: "Fecha de la carrera", noMeeting: "Ningún enfrentamiento anterior registrado en este calendario.", noRecent: "Sin resultados anteriores en este corte.", penalties: "penaltis", participation: "Participación en el archivo de la carrera", recorded: "Registrada", unavailable: "Sin registro" },
    };
    return labels[atlasLanguage()] || labels["pt-BR"];
}
function lineupLabels() {
    const translations = {
        "pt-BR": {
            atlas: "XI sugerido pelo Atlas", ai: "XI revisado pela IA", review: "Revisar escalação com IA",
            none: "O elenco deste corte não preenche onze vagas nas formações avaliadas.",
            competition: "Competição", missing: "Sem registro", minutes: "Minutos registrados", rating: "Nota recente",
            slot: "Vaga", player: "Jogador", saved: "No save", reason: "Critério", games: "jogos",
            starter: "XI gravado", bench: "Banco → titular", reserve: "Reserva → titular",
            position: "Encaixe pela posição", recent_form: "Forma registrada", recent_load: "Menor minutagem registrada",
            continuity: "Prioridade à continuidade", balanced: "Equilíbrio entre continuidade e rotação", rotation: "Mais espaço para rotação",
            knockout_phase: "Fase eliminatória registrada", top_six_match: "Confronto entre equipes do G6",
            domestic_knockout_cup: "Copa eliminatória",
            short_interval: "Até três dias entre os jogos do calendário", standard: "Forma recente, posição e XI gravado",
            confirmed_final: "Final confirmada", final_priority: "Rotação seletiva pela final",
            opponent_overall: "Adversário com GER superior", own_overall: "Vantagem no GER do elenco",
            opponent_team_form: "Adversário em melhor sequência", own_team_form: "Seu clube em melhor sequência",
            recentLoadWindow: "min registrados nos jogos recentes", finalLoadWindow: "min registrados na final",
            out: "Sai", in: "Entra", unchangedXI: "XI de referência mantido. Nenhuma troca atende aos critérios de minutagem e posição.",
            sample: "Minutos nos últimos jogos do clube. A nota pondera até cinco atuações próprias, com pelo menos três jogos e 180 minutos com nota para influenciar a escolha.",
            scope: "Sugestão para o calendário conhecido neste corte. Minutos e forma não projetam jogos ainda não realizados. Confira a disponibilidade no FC26.",
        },
        "en-GB": {
            atlas: "Atlas suggested XI", ai: "AI-reviewed XI", review: "Review line-up with AI",
            none: "The squad at this cutoff cannot fill eleven slots in the supported formations.",
            competition: "Competition", missing: "No record", minutes: "Recorded minutes", rating: "Recent rating",
            slot: "Slot", player: "Player", saved: "In save", reason: "Reason", games: "games",
            starter: "Saved XI", bench: "Bench → starter", reserve: "Reserves → starter",
            position: "Registered position fit", recent_form: "Recorded form", recent_load: "Fewer recorded minutes",
            continuity: "Prioritise continuity", balanced: "Balance continuity and rotation", rotation: "More room for rotation",
            knockout_phase: "Recorded knockout stage", top_six_match: "Match between top-six teams",
            domestic_knockout_cup: "Knockout cup",
            short_interval: "Up to three days between fixtures", standard: "Recent form, positions and saved XI",
            confirmed_final: "Confirmed final", final_priority: "Selective rotation around the final",
            opponent_overall: "Opponent has the stronger squad OVR", own_overall: "Higher squad OVR",
            opponent_team_form: "Opponent in better form", own_team_form: "Your club is in better form",
            recentLoadWindow: "min recorded in recent matches", finalLoadWindow: "min recorded in the final",
            out: "Out", in: "In", unchangedXI: "Reference XI stays in place. No change meets the minutes and position criteria.",
            sample: "Minutes in the club's latest games. Ratings weight up to five individual appearances, with at least three games and 180 rated minutes to influence selection.",
            scope: "A suggestion for the calendar known at this cutoff. Minutes and form do not project unplayed games. Check availability in FC26.",
        },
        "es-ES": {
            atlas: "Once sugerido por Atlas", ai: "Once revisado por la IA", review: "Revisar alineación con IA",
            none: "La plantilla de este corte no cubre once plazas en las formaciones evaluadas.",
            competition: "Competición", missing: "Sin registro", minutes: "Minutos registrados", rating: "Nota reciente",
            slot: "Puesto", player: "Jugador", saved: "En el archivo", reason: "Criterio", games: "partidos",
            starter: "Once guardado", bench: "Banquillo → titular", reserve: "Reservas → titular",
            position: "Encaje por posición", recent_form: "Forma registrada", recent_load: "Menos minutos registrados",
            continuity: "Priorizar continuidad", balanced: "Equilibrar continuidad y rotación", rotation: "Más margen de rotación",
            knockout_phase: "Fase eliminatoria registrada", top_six_match: "Partido entre equipos de los seis primeros",
            domestic_knockout_cup: "Copa eliminatoria",
            short_interval: "Hasta tres días entre partidos", standard: "Forma reciente, posición y once guardado",
            confirmed_final: "Final confirmada", final_priority: "Rotación selectiva por la final",
            opponent_overall: "Rival con mayor GRL", own_overall: "Ventaja en el GRL de la plantilla",
            opponent_team_form: "Rival en mejor racha", own_team_form: "Tu club en mejor racha",
            recentLoadWindow: "min registrados en los últimos partidos", finalLoadWindow: "min registrados en la final",
            out: "Sale", in: "Entra", unchangedXI: "Se mantiene el once de referencia. Ningún cambio cumple los criterios de minutos y posición.",
            sample: "Minutos en los últimos partidos del club. La nota pondera hasta cinco actuaciones, con un mínimo de tres partidos y 180 minutos con nota para influir en la selección.",
            scope: "Sugerencia para el calendario conocido en este corte. Los minutos y la forma no proyectan partidos aún no jugados. Comprueba la disponibilidad en FC26.",
        },
    };
    return translations[atlasLanguage()] || translations["pt-BR"];
}
function suggestedLineupMarkup(lineup, context, ai = false) {
    const labels = lineupLabels();
    const label = (key) => labels[key] || labels.missing;
    const matches = context?.recent_team_game_count || 0;
    return `<section class="lineup-suggestion"><h3 class="card-title">${ai ? labels.ai : labels.atlas}</h3>
      ${lineup ? `<p><strong>${esc(lineup.shape)} · ${esc(label(lineup.approach))}</strong>${lineup.factor ? ` · ${esc(label(lineup.factor))}` : ""}</p>
        ${lineup.factor === "final_priority" && !lineup.rotation_changes?.length ? `<p class="data-note">${esc(labels.unchangedXI)}</p>` : ""}
        ${table([
        { label: labels.slot }, { label: labels.player }, { label: labels.saved }, { label: `${labels.minutes} · ${num(matches)} ${labels.games}` },
        { label: labels.rating }, { label: labels.reason },
    ], lineup.players.map((p) => {
        const change = p.rotation_change;
        const compare = change
            ? `${labels.out} ${change.out_name || change.out_id} (${num(change.out_minutes)}) · ${labels.in} ${change.in_name || change.in_id} (${num(change.in_minutes)}) · ${change.load_window === "final" ? labels.finalLoadWindow : labels.recentLoadWindow}`
            : p.load_reference
                ? `${p.load_reference.name || p.load_reference.player_ea_id} · ${num(p.load_reference.recorded_minutes_last_team_games)} min`
                : p.form_reference
                    ? `${p.form_reference.name || p.form_reference.player_ea_id} · ${num(p.form_reference.recent_average_rating, 2)}` : "";
        const saved = p.saved_group === "bench" || p.saved_group === "reserve"
            ? statusBadge(label(p.saved_group), p.reason === "position" ? "" : "good") : esc(label(p.saved_group));
        const minutes = p.recorded_minutes_last_team_games == null ? "–" : `${num(p.recorded_minutes_last_team_games)} (${num(p.recorded_appearances_last_team_games)}/${num(matches)})`;
        const rating = p.recent_average_rating == null ? "–" : `${num(p.recent_average_rating, 2)} (${num(p.recent_rated_appearances)} ${labels.games})`;
        return `<tr><td>${esc(p.slot)}</td><td>${playerLink(p.player_ea_id, p.name)}</td><td>${saved}</td>
                <td class="num">${minutes}</td><td class="num">${rating}</td><td>${esc(label(p.reason))}${compare ? `<small class="table-subline">${esc(compare)}</small>` : ""}</td></tr>`;
    }))}
        <p class="chart-note">${labels.sample} ${labels.scope}</p>` : `<p class="muted">${labels.none}</p>`}
    </section>`;
}
function previewLabels() {
    const translations = {
        "pt-BR": {
            context: "Contexto da partida", preparation: "Preparar o XI", form: "Forma recente", schedule: "Calendário", venue: "Estádio",
            home: "Mandante", away: "Visitante", standings: "Classificação de liga", calendarOrder: "º jogo de liga no calendário",
            previous: "Jogo anterior", following: "Jogo seguinte", days: "dias", points: "pts", overall: "GER médio do elenco",
            scheduled: "Agendado", completed: "Concluído",
            dataThrough: "Classificação em", noRank: "Tabela sem cobertura suficiente", noPhase: "Rodada ou fase sem registro",
            noRivalry: "Rivalidade sem registro", recentSample: "resultados no Atlas", pastPending: "Resultado indisponível no corte",
            decision: "Orientação para a escalação",
            overallGap: "Diferença de GER médio", sameOverall: "Mesmo GER médio", lowForm: "Amostra insuficiente para comparar a forma",
            formPoints: "pontos de forma", beforeLeague: "antes do jogo de liga", afterLeague: "depois do jogo de liga",
            venueUnknown: "Estádio de referência do mandante", results: "Histórico de resultados",
        },
        "en-GB": {
            context: "Match context", preparation: "Plan the XI", form: "Recent form", schedule: "Calendar", venue: "Stadium",
            home: "Home", away: "Away", standings: "League standings", calendarOrder: " in league calendar order",
            previous: "Previous match", following: "Following match", days: "days", points: "pts", overall: "Average squad OVR",
            scheduled: "Scheduled", completed: "Completed",
            dataThrough: "Standings as of", noRank: "Insufficient league coverage", noPhase: "Round or stage unavailable",
            noRivalry: "Rivalry unavailable", recentSample: "results in Atlas", pastPending: "Result unavailable at this cutoff",
            decision: "Line-up approach",
            overallGap: "Average OVR difference", sameOverall: "Same average OVR", lowForm: "Too few results to compare form",
            formPoints: "form points", beforeLeague: "before the league match", afterLeague: "after the league match",
            venueUnknown: "Home club's reference stadium", results: "Result history",
        },
        "es-ES": {
            context: "Contexto del partido", preparation: "Preparar el once", form: "Forma reciente", schedule: "Calendario", venue: "Estadio",
            home: "Local", away: "Visitante", standings: "Clasificación de liga", calendarOrder: ".º partido de liga en el calendario",
            previous: "Partido anterior", following: "Partido siguiente", days: "días", points: "pts", overall: "GRL medio de la plantilla",
            scheduled: "Programado", completed: "Finalizado",
            dataThrough: "Clasificación a", noRank: "Cobertura de liga insuficiente", noPhase: "Jornada o fase sin registro",
            noRivalry: "Rivalidad sin registro", recentSample: "resultados en Atlas", pastPending: "Resultado no disponible en este corte",
            decision: "Criterio para la alineación",
            overallGap: "Diferencia de GRL medio", sameOverall: "Mismo GRL medio", lowForm: "Muestra insuficiente para comparar la forma",
            formPoints: "puntos de forma", beforeLeague: "antes del partido de liga", afterLeague: "después del partido de liga",
            venueUnknown: "Estadio de referencia del club local", results: "Historial de resultados",
        },
    };
    return translations[atlasLanguage()] || translations["pt-BR"];
}
function previewMatchContext(d, snapshotId, ownName, rivalName) {
    const words = previewLabels(), labels = lineupLabels();
    const context = d.preMatch?.selectionContext;
    const fixtureInfo = (row, title, gap) => row ? `<div class="preview-calendar-row">
        <span>${esc(title)}${gap == null ? "" : ` · ${num(gap)} ${words.days}`}</span>
        ${matchLink(row.fixture_id, `${row.home_team_name} × ${row.away_team_name}`, snapshotId)}
        <small>${dateText(row.date)} · ${esc(row.competition_name || "–")}${row.phase ? ` · ${esc(row.phase)}` : ""}${row.is_completed === 1 ? ` · ${esc(words.completed)}` : row.is_completed === 0 ? ` · ${esc(row.date < d.snapshot?.career_date ? words.pastPending : words.scheduled)}` : ""}</small>
    </div>` : "";
    const team = (name, league, table, overall) => `<div class="preview-standing">
        <b>${esc(name)}</b>
        ${table ? `<strong>#${num(table.position)}</strong><small>${[league, `${num(table.points)} ${words.points}`,
        `${num(table.matches_played)} ${labels.games}`].filter(Boolean).map(esc).join(" · ")}</small>
            <small>${words.dataThrough} ${dateText(table.as_of_career_date)}</small>`
        : `<small>${[league, words.noRank].filter(Boolean).map(esc).join(" · ")}</small>`}
        ${overall == null ? "" : `<small>${words.overall} · ${num(overall, 1)}${context.squad_as_of ? ` · ${dateText(context.squad_as_of)}` : ""}</small>`}
    </div>`;
    const phase = [context?.official_round, context?.phase].filter((value, i, values) => value && values.indexOf(value) === i).join(" · ");
    const order = context?.league_calendar_order;
    const recommendation = d.preMatch?.recommendation || d.preMatch?.suggestedLineup;
    const overall = recommendation?.opponent_overall_gap;
    const form = recommendation?.team_form;
    const final = recommendation?.priority_final;
    const overallText = overall == null ? "" : overall === 0 ? words.sameOverall
        : `${words.overallGap} · ${overall > 0 ? rivalName : ownName} +${num(Math.abs(overall), 1)}`;
    const formText = !form ? "" : form.own_points == null ? `${words.lowForm} (${num(form.own_count)} × ${num(form.opponent_count)})`
        : `${ownName} ${num(form.own_points)} × ${num(form.opponent_points)} ${rivalName} · ${words.formPoints} · ${num(form.sample)} ${labels.games}`;
    const finalText = final ? `${labels.confirmed_final} · ${final.competition_name || final.phase} · ${num(final.days)} ${words.days} ${final.side === "before" ? words.beforeLeague : words.afterLeague}` : "";
    const previous = fixtureInfo(context?.previous_fixture, words.previous, context?.days_since_previous_game);
    const following = fixtureInfo(context?.following_fixture, words.following, context?.days_until_following_game);
    return `<section class="card preview-context" id="preview-context"><header class="card-header"><h2>${words.context}</h2></header>
        <div class="preview-context-grid">
            <div class="preview-context-block"><h3>${labels.competition}</h3>
                <strong>${esc(d.match.competition_name || labels.missing)}</strong>
                <small>${esc(phase || (order != null ? `${num(order)}${words.calendarOrder}` : words.noPhase))}</small>
                <small>${context?.registered_rivalry ? esc(context.registered_rivalry) : words.noRivalry}</small>
                ${recommendation ? `<div class="preview-decision"><small>${words.decision}</small>
                    <b>${esc(labels[(final ? "final_priority" : recommendation.approach)])}</b>
                    ${[finalText || labels[recommendation.factor], overallText, formText].filter(Boolean)
        .map(reason => `<small>${esc(reason)}</small>`).join("")}</div>` : ""}
            </div>
            ${context ? `<div class="preview-context-block"><h3>${words.standings}</h3><div class="preview-standings">
                ${team(ownName, context.own_league, context.own_table, context.own_squad_overall)}
                ${team(rivalName, context.opponent_league, context.opponent_table, context.opponent_squad_overall)}
            </div></div>` : ""}
            ${previous || following ? `<div class="preview-context-block"><h3>${words.schedule}</h3>${previous}${following}</div>` : ""}
        </div></section>`;
}
function previewResults(rows, snapshotId, perspective) {
    const words = previewLabels(), labels = matchHistoryLabels();
    if (!rows.length)
        return `<p class="muted preview-empty">${perspective == null ? labels.noMeeting : labels.noRecent}</p>`;
    const language = atlasLanguage();
    const outcomes = language === "en-GB" ? [["L", "Loss"], ["D", "Draw"], ["W", "Win"]]
        : language === "es-ES" ? [["D", "Derrota"], ["E", "Empate"], ["V", "Victoria"]]
            : [["D", "Derrota"], ["E", "Empate"], ["V", "Vitória"]];
    return `<ul class="preview-results">${rows.map(row => {
        const home = perspective === row.home_team_ea_id;
        const difference = (row.home_score - row.away_score)
            || (row.home_penalties != null && row.away_penalties != null ? row.home_penalties - row.away_penalties : 0);
        const outcome = row.outcome ?? Math.sign(home ? difference : -difference);
        const [symbol, description] = outcomes[outcome + 1];
        const badge = perspective == null ? "" : `<span class="preview-outcome ${outcome > 0 ? "won" : outcome < 0 ? "lost" : "drawn"}" aria-label="${description}">${symbol}</span>`;
        const score = `${row.home_team_name} ${num(row.home_score)} × ${num(row.away_score)} ${row.away_team_name}`;
        const penalties = row.home_penalties != null && row.away_penalties != null
            ? ` · ${labels.penalties} ${num(row.home_penalties)} × ${num(row.away_penalties)}` : "";
        return `<li>${badge}<div>${matchLink(row.fixture_id, score + penalties, snapshotId)}
            <small>${dateText(row.date)} · ${esc(row.competition_name || "–")}${perspective == null ? "" : ` · ${home ? words.home : words.away}`}</small></div></li>`;
    }).join("")}</ul>`;
}
function matchStadiumMarkup(d) {
    const stadium = d.stadium;
    return stadium ? `<section class="card stadium-match-card"><header class="card-header"><div><h2>${esc(stadium.name || "Stadium")}</h2><p>${d.stadiumSource === "fixture" ? "Stadium exported for this match" : "Home stadium fallback — the actual venue may differ for neutral finals"}</p></div><div class="row-actions">${statusBadge(stadium.stadiumTypeLabel || "Unknown type", stadium.stadiumType === "authentic" ? "good" : stadium.stadiumType === "generic" ? "blue" : "")}${statusBadge(d.stadiumSource === "fixture" ? "Fixture data" : "Fallback", d.stadiumSource === "fixture" ? "good" : "")}</div></header><div class="stadium-gallery">${(stadium.variants || []).length ? (stadium.variants || []).map((variant, index) => `<figure class="stadium-variant ${index === 0 ? "primary" : ""}">${mediaImg(variant, stadium.name, "stadium-match-image", false)}<figcaption>Variant ${esc(variant.variant || index + 1)}</figcaption></figure>`).join("") : `<div class="card-body muted">A stadium is assigned, but no image has been imported yet.</div>`}</div></section>` : "";
}
function renderMatchPreview(d, snapshotId) {
    const labels = matchHistoryLabels(), words = previewLabels(), m = d.match, history = d.preMatch || {};
    const isHome = !history.savedSquad || Number(m.home_team_ea_id) === Number(d.snapshot?.managed_team_ea_id);
    const ownName = isHome ? m.home_team_name : m.away_team_name;
    const rivalName = isHome ? m.away_team_name : m.home_team_name;
    const ownId = Number(isHome ? m.home_team_ea_id : m.away_team_ea_id);
    const rivalId = Number(isHome ? m.away_team_ea_id : m.home_team_ea_id);
    const cutoff = d.snapshot?.career_date;
    const kickoff = [m.date && dateText(m.date), timeText(m.time)].filter(Boolean).join(" · ");
    const status = cutoff && m.date && m.date < cutoff ? words.pastPending : labels.scheduled;
    const team = (side, identity) => `<div class="preview-club">
        ${identityLogo(identity, m[`${side}_team_name`], "fixture-club-logo")}
        <div><small>${words[side]}</small><h2>${clubLink(m[`${side}_team_ea_id`], m[`${side}_team_name`])}</h2></div>
    </div>`;
    const form = (name, id, rows) => `<section class="preview-form-team"><h3>${esc(name)}</h3>
        <small>${num(rows.length)} ${words.recentSample}</small>${previewResults(rows, snapshotId, id)}</section>`;
    const suggestion = history.selectionContext
        ? `<section class="card preview-preparation" id="preview-preparation"><header class="card-header"><h2>${words.preparation}</h2>
             ${history.suggestedLineup ? sportReportControl("next_match", snapshotId, Number(m.fixture_id), undefined, true) : ""}</header>
           <div class="card-body">${suggestedLineupMarkup(history.suggestedLineup, history.selectionContext)}
             ${history.suggestedLineup ? sportReportOutput("next_match", Number(m.fixture_id)) : ""}
             ${renderSavedSquadLineup(history.savedSquad || [], cutoff)}</div></section>` : "";
    return `<div class="content-inner wide match-preview">
        ${pageHead(labels.preview, cutoff ? `${labels.through} ${dateText(cutoff)}` : "", `<button class="button" data-route="match-center">${labels.center}</button>`)}
        <section class="card preview-hero">
            <div class="preview-clubs">${team("home", d.homeIdentity)}<span aria-hidden="true" class="preview-versus">×</span>${team("away", d.awayIdentity)}</div>
            <div class="preview-kickoff">${statusBadge(status, "blue")}${kickoff ? `<b>${esc(kickoff)}</b>` : ""}
                ${m.competition_name ? competitionLink(m.competition_object_id, m.competition_name) : ""}
                ${d.stadium?.name ? `<span>${esc(d.stadium.name)} · ${d.stadiumSource === "fixture" ? words.venue : words.venueUnknown}</span>` : ""}
            </div>
        </section>
        <nav class="match-p0-nav" aria-label="${labels.preview}">
            <a href="#preview-context">${words.context}</a><a href="#preview-history">${words.results}</a>
            ${suggestion ? `<a href="#preview-preparation">${words.preparation}</a>` : ""}
        </nav>
        ${previewMatchContext(d, snapshotId, ownName, rivalName)}
        <div class="preview-history" id="preview-history">
            <section class="card"><header class="card-header"><h2>${words.form}</h2></header><div class="preview-form-grid">
                ${form(ownName, ownId, history.recent || [])}${form(rivalName, rivalId, history.opponentRecent || [])}
            </div></section>
            <section class="card"><header class="card-header"><h2>${labels.meetings}</h2></header>
                ${previewResults(history.meetings || [], snapshotId)}
            </section>
        </div>
        ${suggestion}
        ${d.stadium?.variants?.length ? `<details class="card pad preview-stadium"><summary>${words.venue} · ${esc(d.stadium.name)}</summary>${matchStadiumMarkup(d)}</details>` : ""}
    </div>`;
}
function participationCoverageMarkup(teamId, match, matchStatsPlayers = []) {
    const labels = matchHistoryLabels();
    const coverageLabels = {
        "pt-BR": { matchStats: "Participação no MatchStats", unverified: "Sem participação validada para esta partida" },
        "en-GB": { matchStats: "MatchStats participation", unverified: "No verified participation for this match" },
        "es-ES": { matchStats: "Participación en MatchStats", unverified: "Sin participación verificada para este partido" },
    };
    const coverage = coverageLabels[atlasLanguage()] || coverageLabels["pt-BR"];
    const sides = [
        { id: match.home_team_ea_id, name: match.home_team_name },
        { id: match.away_team_ea_id, name: match.away_team_name },
    ];
    const savedSide = sides.find(side => teamId != null && side.id === teamId);
    const savedCoverage = savedSide ? `${savedSide.name || "–"} (${labels.recorded})` : coverage.unverified;
    const matchStatsCoverage = sides.flatMap(side => {
        const appeared = new Set(matchStatsPlayers.filter(player => side.id != null && player.teamEaId === side.id && player.playerEaId > 0 && player.stats?.minutes_played > 0).map(player => player.playerEaId));
        return appeared.size ? [`${esc(side.name || "–")} (${num(appeared.size)})`] : [];
    });
    return `<div class="data-note" data-match-participation-sources>
        ${matchStatsCoverage.length ? `<div><strong>${esc(coverage.matchStats)}</strong> · ${matchStatsCoverage.join(" · ")}</div>` : ""}
        <div><strong>${esc(labels.participation)}</strong> · ${esc(savedCoverage)}</div>
    </div>`;
}
function followAutomaticMatchReport(section, careerId, fixtureId, snapshotId, isCurrent) {
    const note = $("[data-automatic-match-status]", section);
    const output = $("[data-commission-report-output]", section);
    const button = $("[data-commission-report]", section);
    if (!note || !output || !button)
        return;
    const labels = {
        "pt-BR": { wait: "Aguardando o MatchStats", pending: "Análise automática em andamento",
            update: "Atualizando a análise com o MatchStats", limited: "Análise inicial com os dados disponíveis",
            failed: "A geração automática falhou. Você pode solicitar a análise novamente.", paused: "Análise automática pausada" },
        "en-GB": { wait: "Waiting for MatchStats", pending: "Automatic analysis in progress",
            update: "Updating the analysis with MatchStats", limited: "Initial analysis using available data",
            failed: "Automatic analysis failed. You can request a new analysis.", paused: "Automatic analysis paused" },
        "es-ES": { wait: "Esperando MatchStats", pending: "Análisis automático en curso",
            update: "Actualizando el análisis con MatchStats", limited: "Análisis inicial con los datos disponibles",
            failed: "El análisis automático falló. Puedes solicitar un nuevo análisis.", paused: "Análisis automático en pausa" },
    };
    const words = labels[atlasLanguage()] ?? labels["pt-BR"];
    let revision = "";
    const visible = () => section.isConnected && isCurrent();
    const schedule = () => setTimeout(() => void poll(), 5000);
    const poll = async () => {
        if (!visible())
            return;
        if (document.hidden || button.disabled) {
            schedule();
            return;
        }
        try {
            const query = new URLSearchParams({ snapshot_id: String(snapshotId), known: revision });
            const status = await api(`/api/careers/${careerId}/commission/automatic-matches/${fixtureId}?${query}`);
            if (!visible())
                return;
            if (status.result && !button.disabled) {
                output.innerHTML = commissionReportMarkup(status.result, Number(status.snapshot_id));
                bindPlayerAndMatchLinks(output);
                revision = status.revision;
            }
            const messages = {
                waiting_matchstats: words.wait, queued: revision ? words.update : words.pending,
                running: revision ? words.update : words.pending,
                ready: revision && !status.complete ? words.limited : "", historical: revision ? words.limited : "",
                failed: words.failed, paused: words.paused,
            };
            note.textContent = messages[status.state] || "";
            note.hidden = !note.textContent;
            if (!["waiting_matchstats", "queued", "running"].includes(status.state))
                return;
        }
        catch {
        }
        schedule();
    };
    void poll();
}
async function renderMatch(isCurrent) {
    const { routeData } = state;
    const cutoff = currentSnapshot();
    const observation = routeData.cutoffSnapshotId === state.snapshotId && cutoff
        ? state.snapshots.find(item => Number(item.id) === routeData.observationSnapshotId && item.import_sequence <= cutoff.import_sequence)
        : undefined;
    const snapshotId = observation ? Number(observation.id) : state.snapshotId;
    const d = await api(`/api/snapshots/${snapshotId}/matches/${Number(routeData.id)}`), m = d.match;
    if (!isCurrent())
        return;
    if (!fixtureResult(m).completed && !fixtureResult(m).pending) {
        content.innerHTML = `<div class="content-inner">${pageHead(`${m.home_team_name || "–"} × ${m.away_team_name || "–"}`, dateText(m.date))}${emptyState(tr("fixtureStatus"), matchHistoryLabels().unavailable, `<button class="button" data-route="match-center">${matchHistoryLabels().center}</button>`)}</div>`;
        return;
    }
    if (!fixtureResult(m).completed) {
        content.innerHTML = renderMatchPreview(d, Number(snapshotId));
        return;
    }
    const detailed = d.detailedStats || {}, hasDetailed = !!detailed.available;
    const partialRecovery = !!detailed.partialRecovery || detailed.status === "partial_save_recovery";
    const recoveryLabel = atlasLanguage() === "pt-BR" ? "Recuperação parcial" : atlasLanguage() === "es-ES" ? "Recuperación parcial" : "Partial recovery";
    const recoveryNote = atlasLanguage() === "pt-BR"
        ? "Dados recuperados do arquivo da carreira. Os acumulados de MatchStats usam partidas com export completo."
        : atlasLanguage() === "es-ES"
            ? "Datos recuperados del archivo de la carrera. Los acumulados de MatchStats usan partidos con exportación completa."
            : "Data recovered from the career file. MatchStats aggregates use matches with a complete export.";
    const stadiumSection = matchStadiumMarkup(d);
    const hero = `<section class="card fixture-hero" id="p0-match-result"><div class="fixture-meta"><span class="inline-identity">${identityLogo(d.competitionIdentity, m.competition_name, "inline-logo")}${competitionLink(m.competition_object_id, m.competition_name)}</span> · ${fixtureResult(m).completed ? "COMPLETED" : matchHistoryLabels().scheduled}${partialRecovery ? ` · ${statusBadge(recoveryLabel, "warn")}` : ""}</div><div class="fixture-scoreboard"><div class="fixture-club">${identityLogo(d.homeIdentity, m.home_team_name, "fixture-club-logo")}<h2>${clubLink(m.home_team_ea_id, m.home_team_name)}</h2></div><div class="fixture-score">${fixtureScoreText(m, " : ", "VS")}<small>${m.home_penalties != null || m.away_penalties != null ? `Penalty shoot-out ${num(fixtureScoreValue(m.home_penalties))}:${num(fixtureScoreValue(m.away_penalties))}` : esc(m.managed_team_result || "")}</small></div><div class="fixture-club">${identityLogo(d.awayIdentity, m.away_team_name, "fixture-club-logo")}<h2>${clubLink(m.away_team_ea_id, m.away_team_name)}</h2></div></div></section>`;
    const teamById = new Map((detailed.teams || []).map((t) => [Number(t.teamEaId), t]));
    const savedTeamStats = d.saveShootingDefendingFallback;
    const homeStats = teamById.get(Number(m.home_team_ea_id))?.stats || savedTeamStats?.home || {};
    const awayStats = teamById.get(Number(m.away_team_ea_id))?.stats || savedTeamStats?.away || {};
    const savedStatsLabels = atlasLanguage() === "en-GB" ? { file: "Career file", note: "Shooting and defending from the career file", blocks: "Defensive blocks", clearances: "Clearances" }
        : atlasLanguage() === "es-ES" ? { file: "Archivo de la carrera", note: "Remates y defensa del archivo de la carrera", blocks: "Bloqueos defensivos", clearances: "Despejes" }
            : { file: "Arquivo da carreira", note: "Finalizações e defesa do arquivo da carreira", blocks: "Bloqueios defensivos", clearances: "Cortes" };
    const savePossession = d.savePossession;
    const possessionLabel = atlasLanguage() === "pt-BR" ? "Posse de bola" : atlasLanguage() === "es-ES" ? "Posesión del balón" : "Ball possession";
    const extraTeamPassing = d.savePasses;
    const comparisonRows = [];
    const compare = (key, label = detailedStatLabels[key] || key, format = (v) => detailedStatText(key, v), home = homeStats, away = awayStats) => {
        if (home[key] == null && away[key] == null)
            return;
        comparisonRows.push(matchComparisonRow(label, home[key], away[key], format, inferredMetricBadge(home, key), inferredMetricBadge(away, key)));
    };
    if (savePossession?.homePct != null || savePossession?.awayPct != null) {
        comparisonRows.push(matchComparisonRow(`${possessionLabel} · ${savedStatsLabels.file}`, savePossession.homePct, savePossession.awayPct, v => `${num(v)}%`));
    }
    compare("expected_goals_derived", "Team-xG", v => num(v, 2));
    compare("xg");
    compare("npk_expected_goals");
    compare("xg_per_shot", "NPK-xG per shot", v => num(v, 3));
    for (const key of ["expected_assists", "assists", "shots", "shots_on_target", "shots_off_target_derived",
        "shots_blocked", "offsides", "offsides_caused", "key_passes", ...detailedPassingKeys])
        compare(key);
    compare("pressure_pass_accuracy_pct", "Pass accuracy under pressure");
    for (const [key, label] of Object.entries(matchPassingLabels().metrics)) {
        compare(key, label, undefined, extraTeamPassing?.home ?? homeStats, extraTeamPassing?.away ?? awayStats);
    }
    for (const key of ["dribbles", "dribbles_completed", "dribbles_failed_derived", "dribble_success_pct_derived",
        "possession_won", "possession_lost", "interceptions", "tackles", "tackles_won", "beaten_by_opponent",
        "defense_duel_success_pct_derived", "aerial_duels_attempted", "aerial_duels_won", "aerial_duel_success_pct_derived",
        "shots_against", "saves", "save_success_pct_derived"])
        compare(key);
    compare("blocks", savedStatsLabels.blocks);
    compare("clearances", savedStatsLabels.clearances);
    for (const key of ["fouls_committed", "yellow_card_events", "red_dismissals"])
        compare(key);
    const comparisonNote = partialRecovery ? recoveryNote : hasDetailed
        ? "Direct FC26 match data · team xG augments the direct NPK-xG base only when penalty context is reliable"
        : savedTeamStats ? savedStatsLabels.note : "";
    const comparison = hasDetailed || comparisonRows.length ? `<section class="card match-comparison-card"><header class="card-header"><div><h2>Match statistics</h2>${comparisonNote ? `<p>${esc(comparisonNote)}</p>` : ""}</div></header><div class="match-comparison-head"><span>${esc(m.home_team_name)}</span><b>Comparison</b><span>${esc(m.away_team_name)}</span></div><div class="match-stat-comparison">${comparisonRows.join("") || '<p class="muted">No comparable team metrics were exported for this match.</p>'}</div><div class="data-note">${esc(detailed.xgNote || "")} ${esc(detailed.eventTimingNote || "")}</div></section>` : "";
    const eventNames = new Map(d.performances.map((p) => [Number(p.player_ea_id), p.display_name]));
    const teamByIndex = new Map((detailed.teams || []).map((t) => [Number(t.teamIndex), t]));
    const eventTeamName = (idx) => { const team = teamByIndex.get(Number(idx)), id = Number(team?.teamEaId); return id === Number(m.home_team_ea_id) ? m.home_team_name : id === Number(m.away_team_ea_id) ? m.away_team_name : `Team ${num(Number(idx) + 1)}`; };
    const events = hasDetailed ? `<section class="card"><header class="card-header"><div><h2>Event overview</h2><p>Exported events — no inferred chronology or match minute</p></div></header><div class="match-event-grid">${(detailed.events || []).length ? (detailed.events || []).map((e) => `<div class="match-event ${esc(e.type)}"><span class="event-icon">${e.type === "yellow_card" ? "▰" : e.type === "red_card" ? "■" : e.type === "motm" ? "★" : e.type === "goal" || e.type === "penalty_goal" ? "●" : "•"}</span><div><strong>${esc(eventNames.get(Number(e.playerEaId)) || e.displayName || `Player ${e.playerEaId}`)}</strong><small>${esc(e.label)}${Number(e.count) > 1 ? ` ×${num(e.count)}` : ""}</small></div><span>${esc(eventTeamName(e.teamIndex))}</span></div>`).join("") : `<div class="card-body muted">No exported events for this match.</div>`}</div><div class="data-note">${esc(detailed.eventTimingNote || "")}</div></section>` : "";
    const ownGoalkeeperSide = (detailed.goalkeeperEvidence?.sides || []).find((side) => Number(side.teamEaId) === Number(d.snapshot?.managed_team_ea_id));
    const goalkeeperContextFor = (p) => {
        if (Number(p.match_team_ea_id) !== Number(d.snapshot?.managed_team_ea_id))
            return "";
        const keeper = ownGoalkeeperSide?.keepers?.find((item) => Number(item.playerEaId) === Number(p.player_ea_id));
        if (!keeper || keeper.minutes === 0)
            return "";
        if (ownGoalkeeperSide.state === "single_goalkeeper" && Number(ownGoalkeeperSide.eligibleKeeperId) !== Number(p.player_ea_id))
            return "";
        return goalkeeperPlayerContext(ownGoalkeeperSide, keeper, detailed.goalkeeperEvidence?.interpretationLimit || "");
    };
    const positionCopy = {
        "pt-BR": { saved: "Arquivo da carreira", registered: "Cadastrada · posição na partida N/D" },
        "en-GB": { saved: "Career save", registered: "Registered · match N/D" },
        "es-ES": { saved: "Archivo de la carrera", registered: "Registrada · posición en el partido N/D" },
    };
    const positionLabels = positionCopy[atlasLanguage()] ?? positionCopy["pt-BR"];
    const useTotalXg = homeStats.npk_expected_goals == null && awayStats.npk_expected_goals == null &&
        (homeStats.xg != null || awayStats.xg != null);
    const xgKey = useTotalXg ? "xg" : "npk_expected_goals";
    const detailSource = partialRecovery ? recoveryLabel : "MatchStats";
    const performanceRow = (p) => {
        const s = p.detailedStats || p.reconstructedStats || {};
        const detailedRow = !!p.detailedStats;
        const shots = detailedRow ? s : p.saveShootingDefending;
        const observedPosition = observedPositionOf(p) ||
            (s.actual_position_source === "last_match_players.csv" ? s.actual_position : null);
        const savedPosition = p.saveParticipation?.source?.kind === "fc26_save_mflp" ? p.saveParticipation.position : null;
        const position = observedPosition || savedPosition || p.primary_position;
        const positionLabel = observedPosition ? tr("careerHistoryValue") : savedPosition ? positionLabels.saved : positionLabels.registered;
        const savedSourceBadges = [s.source ? statusBadge("Snapshot-Delta", "blue") : "",
            p.saveShootingDefending ? statusBadge(savedStatsLabels.file, "blue") : ""].filter(Boolean).join(" ");
        const sourceBadge = detailedRow ? statusBadge(partialRecovery ? recoveryLabel : "FC26 Detail", partialRecovery ? "warn" : "good") : savedSourceBadges || statusBadge(p.join_status || "Direct");
        return `<tr data-match-performance-player="${rawId(p.player_ea_id)}">
        <td><div class="player-line">${playerPortrait(p.media, p.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(p.player_ea_id, p.display_name)}${detailedPlayerDrawer(p, m.is_completed && participants.has(Number(p.player_ea_id)) ? sportReportControl("match_player", Number(snapshotId), Number(m.fixture_id), Number(p.player_ea_id)) : "", goalkeeperContextFor(p), eventNames)}</div></div></td>
        <td class="center" data-sort="${positionOrder(position, p.primary_position_id)}">${positionBadge(position)}<small class="match-position-source">${esc(positionLabel)}</small></td>
        <td class="num" data-sort="${rawNumber(s.minutes_played ?? p.minutes_played)}">${appearanceValue(p.minutes_played, s.minutes_played, false, detailSource)}</td>
        <td class="num" data-sort="${rawNumber(s.game_rating ?? p.rating)}">${appearanceValue(p.rating, s.game_rating, false, detailSource)}${inferredRatingBadge(s)}</td>
        <td class="num">${detailedRow ? `${num(s.goals_derived)}/${num(s.assists)}` : s.source ? `${num(s.goals)}/${num(s.assists)}` : "–"}</td><td class="num">${detailedRow ? num(s[xgKey], 2) : "–"}</td><td class="num">${detailedRow ? appearanceXa(s) : "–"}</td><td class="num">${detailedRow || shots?.shots != null || shots?.shots_on_target != null ? `${num(shots.shots_on_target)}/${num(shots.shots)}` : "–"}</td><td class="num">${detailedRow && s.pass_accuracy_pct_derived != null ? `${num(s.pass_accuracy_pct_derived, 1)} %` : "–"}</td><td class="num">${detailedRow ? num(s.key_passes) : "–"}</td><td class="num">${detailedRow ? num(s.possession_won) : "–"}</td><td class="num">${detailedRow ? num(s.possession_lost) : "–"}</td><td>${sourceBadge}</td></tr>`;
    };
    const performanceHeaders = [{ label: "Player" }, { label: "Pos.", cls: "center" }, { label: "Min.", cls: "num" }, { label: "Rating", cls: "num" }, { label: "G/A", cls: "num" }, { label: detailedStatLabels[xgKey], cls: "num" }, { label: "xA", cls: "num" }, { label: "SoT/Sh", cls: "num" }, { label: "Pass %", cls: "num" }, { label: "Key P.", cls: "num" }, { label: "Ball +", cls: "num" }, { label: "Ball -", cls: "num" }, { label: "Source" }];
    const homeTeamId = Number(m.home_team_ea_id), awayTeamId = Number(m.away_team_ea_id), managedTeamId = Number(d.snapshot?.managed_team_ea_id);
    const primaryTeamId = managedTeamId === homeTeamId || managedTeamId === awayTeamId ? managedTeamId : homeTeamId;
    const secondaryTeamId = primaryTeamId === homeTeamId ? awayTeamId : homeTeamId;
    const teamName = (id) => id === homeTeamId ? m.home_team_name : id === awayTeamId ? m.away_team_name : `Team ${id}`;
    const performanceTeam = (p) => Number(p.match_team_ea_id ?? NaN);
    const primaryPerformances = d.performances.filter((p) => performanceTeam(p) === primaryTeamId);
    const secondaryPerformances = d.performances.filter((p) => performanceTeam(p) === secondaryTeamId);
    const unknownPerformances = d.performances.filter((p) => !Number.isFinite(performanceTeam(p)) || ![homeTeamId, awayTeamId].includes(performanceTeam(p)));
    const detailedPlayers = new Map((detailed.players || []).map((p) => [Number(p.playerEaId), p]));
    const participants = new Map();
    for (const p of d.performances || []) {
        if (performanceTeam(p) === managedTeamId && Number(p.minutes_played || 0) > 0)
            participants.set(Number(p.player_ea_id), { ...p, detailedStats: p.detailedStats || detailedPlayers.get(Number(p.player_ea_id))?.stats || null });
    }
    for (const p of detailed.players || []) {
        if (Number(p.teamEaId) === managedTeamId && Number(p.stats?.minutes_played || 0) > 0 && !participants.has(Number(p.playerEaId)))
            participants.set(Number(p.playerEaId), { player_ea_id: Number(p.playerEaId), display_name: p.displayName || `Player ${p.playerEaId}`, minutes_played: p.stats?.minutes_played, actual_position: "", primary_position: p.primaryPosition, detailedStats: p.stats, match_team_ea_id: primaryTeamId });
    }
    const ownPlayers = [...participants.values()].sort((a, b) => Number(b.minutes_played || 0) - Number(a.minutes_played || 0));
    const performanceTable = (items) => items.length ? table(performanceHeaders, items.map(performanceRow)) : `<div class="card-body muted">No player performances were exported for this team.</div>`;
    const duplicateNote = Number(d.performanceDiagnostics?.suppressedSnapshotDuplicates || 0) > 0 ? `<div class="data-note">Tracker combined ${num(d.performanceDiagnostics.suppressedSnapshotDuplicates)} duplicate snapshot rating row${Number(d.performanceDiagnostics.suppressedSnapshotDuplicates) === 1 ? "" : "s"} for this match.</div>` : "";
    const phaseCopy = atlasLanguage() === "en-GB" ? { start: "Estimated starting formation", startLines: "Initial XI lines", note: "From recorded positions of the starting XI; later role changes are not assessed." } : atlasLanguage() === "es-ES" ? { start: "Formación inicial estimada", startLines: "Líneas del XI inicial", note: "Según las posiciones registradas del XI inicial; no se evalúan cambios posteriores." } : { start: "Formação inicial estimada", startLines: "Linhas do XI inicial", note: "Pelas posições registradas do XI inicial; mudanças posteriores não são avaliadas." };
    const lineupHint = (teamId) => { const phase = (d.lineupPhases?.teams || []).find((item) => Number(item.teamEaId) === teamId); return phase?.initialFormation ? `<div class="match-lineup-hint"><strong>${esc(phase.initialPrecision === "role_bands" ? phaseCopy.start : phaseCopy.startLines)} ${esc(phase.initialFormation)}</strong><small>${esc(phaseCopy.note)}</small></div>` : ""; };
    const performanceGroups = [
        { key: "primary", title: teamName(primaryTeamId), rows: primaryPerformances, lineup: lineupHint(primaryTeamId) },
        { key: "secondary", title: teamName(secondaryTeamId), rows: secondaryPerformances, lineup: lineupHint(secondaryTeamId) },
        { key: "unknown", title: tr("unidentifiedTeam"), rows: unknownPerformances, lineup: "" }
    ].filter(group => group.rows.length);
    const teamTabs = performanceGroups.map((group, index) => `<button class="${index === 0 ? "active" : ""}" data-match-performance-team="${group.key}">${esc(group.title)} <b>${num(group.rows.length)}</b></button>`);
    const performanceBody = `<div class="tabbar match-performance-tabs">${teamTabs.join("")}</div>` +
        performanceGroups.map((group, index) => `<div data-match-performance-panel="${group.key}" ${index ? "hidden" : ""}>${group.lineup}${performanceTable(group.rows)}</div>`).join("") + duplicateNote;
    const matchReportSection = m.is_completed
        ? `<section id="p0-match-commission" class="card pad"><h2>${esc(tr("matchReading"))}</h2><p class="data-note" data-automatic-match-status role="status" hidden></p>${sportReportControl("match", Number(snapshotId), Number(m.fixture_id))}</section>` : "";
    const p0Lexicon = {
        "pt-BR": { nav: "Seções da partida", stats: "Estatísticas", commission: "Comissão técnica", players: "Jogadores", key: "Indicadores da partida", npkxg: "NPK-xG", shots: "Finalizações", target: "No alvo", passing: "Passes certos", keypasses: "Passes-chave", won: "Recuperações de posse", match: "Nesta partida", last5: "Até 5 anteriores", season: "Histórico anterior", indicator: "Indicador", context: "Partida em contexto", contextNote: "Médias por partida, calculadas apenas sobre registros anteriores vinculados.", noHistory: "Sem partidas anteriores com dados comparáveis neste corte.", noStats: "MatchStats detalhados indisponíveis; os dados existentes permanecem acessíveis.", highlights: "Destaques objetivos", highlightsNote: "Líderes estatísticos, não classificação tática.", rating: "Maior nota registrada", xg: "Maior NPK-xG individual", recovery: "Mais recuperações registradas", noPlayers: "Sem desempenho individual detalhado suficiente.", coverage: "Cobertura e proveniência" },
        "en-GB": { nav: "Match sections", stats: "Statistics", commission: "Technical commission", players: "Players", key: "Match indicators", npkxg: "NPK-xG", shots: "Shots", target: "On target", passing: "Pass accuracy", keypasses: "Key passes", won: "Possession won", match: "This match", last5: "Up to 5 earlier", season: "Prior history", indicator: "Indicator", context: "Match in context", contextNote: "Per-match averages from linked records strictly before this fixture.", noHistory: "No earlier matches with comparable data in this snapshot.", noStats: "Detailed MatchStats unavailable; existing records remain accessible.", highlights: "Objective highlights", highlightsNote: "Statistical leaders, not a tactical ranking.", rating: "Highest recorded rating", xg: "Highest individual NPK-xG", recovery: "Most possession won", noPlayers: "Insufficient detailed player data.", coverage: "Coverage and provenance" },
        "es-ES": { nav: "Secciones del partido", stats: "Estadísticas", commission: "Comisión técnica", players: "Jugadores", key: "Indicadores del partido", npkxg: "NPK-xG", shots: "Remates", target: "A puerta", passing: "Precisión de pase", keypasses: "Pases clave", won: "Recuperaciones", match: "Este partido", last5: "Hasta 5 anteriores", season: "Historial anterior", indicator: "Indicador", context: "Partido en contexto", contextNote: "Medias por partido de registros anteriores vinculados.", noHistory: "Sin partidos anteriores con datos comparables en este corte.", noStats: "MatchStats detallados no disponibles; los registros existentes siguen accesibles.", highlights: "Destacados objetivos", highlightsNote: "Líderes estadísticos, no una clasificación táctica.", rating: "Mayor nota registrada", xg: "Mayor NPK-xG individual", recovery: "Más recuperaciones", noPlayers: "Sin datos individuales detallados suficientes.", coverage: "Cobertura y procedencia" }
    };
    const p0T = atlasLanguage() === "en-GB" ? p0Lexicon["en-GB"] : atlasLanguage() === "es-ES" ? p0Lexicon["es-ES"] : p0Lexicon["pt-BR"];
    const p0Metrics = [
        { label: useTotalXg ? detailedStatLabels.xg : p0T.npkxg, home: homeStats[xgKey], away: awayStats[xgKey], precision: 2, suffix: "" },
        { label: p0T.shots, home: homeStats.shots, away: awayStats.shots, precision: 0, suffix: "" },
        { label: p0T.target, home: homeStats.shots_on_target, away: awayStats.shots_on_target, precision: 0, suffix: "" },
        { label: p0T.passing, home: homeStats.pass_accuracy_pct_derived, away: awayStats.pass_accuracy_pct_derived, precision: 1, suffix: "%" }
    ];
    const p0QuickStats = hasDetailed ? `<section class="match-p0-metrics"><div class="match-p0-legend"><strong>${esc(m.home_team_name)}</strong><span>${esc(p0T.key)}</span><strong>${esc(m.away_team_name)}</strong></div><div class="match-p0-metric-grid">${p0Metrics.map(item => `<article class="match-p0-metric"><span>${esc(item.label)}</span><div class="match-p0-values"><b>${num(item.home, item.precision)}${item.home == null ? "" : item.suffix}</b><i aria-hidden="true">/</i><b>${num(item.away, item.precision)}${item.away == null ? "" : item.suffix}</b></div></article>`).join("")}</div></section>`
        : savedTeamStats ? "" : `<section class="card pad match-p0-unavailable">${esc(p0T.noStats)}</section>`;
    const p0History = d.priorMatchContext;
    const p0LastFiveAverages = p0History?.last_five_reference?.for?.metrics_per_match || {};
    const p0SeasonAverages = p0History?.season_to_date_reference?.for?.metrics_per_match || {};
    const p0ManagedHome = Number(m.home_team_ea_id) === Number(d.snapshot?.managed_team_ea_id);
    const p0ManagedStats = p0ManagedHome ? homeStats : awayStats;
    const p0HistoricalIndicators = [
        { label: p0T.npkxg, key: "npk_expected_goals", digits: 2 },
        { label: p0T.shots, key: "shots", digits: 1 },
        { label: p0T.keypasses, key: "key_passes", digits: 1 },
        { label: p0T.won, key: "possession_won", digits: 1 }
    ];
    const p0HistoricalTable = hasDetailed && p0History && Number(p0History.lookback_matches || 0) > 0
        ? `<div class="match-p0-table-scroll"><table class="match-p0-context-table"><thead><tr><th scope="col">${esc(p0T.indicator)}</th><th scope="col">${esc(p0T.match)}</th><th scope="col">${esc(p0T.last5)} (${num((p0History.recent_five || []).length)})</th><th scope="col">${esc(p0T.season)} (${num(p0History.lookback_matches)})</th></tr></thead><tbody>${p0HistoricalIndicators.map(item => `<tr><th scope="row">${esc(item.label)}</th><td>${num(p0ManagedStats[item.key], item.digits)}</td><td>${num(p0LastFiveAverages[item.key], item.digits)}</td><td>${num(p0SeasonAverages[item.key], item.digits)}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="match-p0-empty muted">${esc(p0T.noHistory)}</p>`;
    const p0ContextPanel = `<section class="card match-p0-context" id="p0-match-context"><header class="card-header"><div><h2>${esc(p0T.context)}</h2><p>${esc(p0T.contextNote)}</p></div></header>${p0HistoricalTable}</section>`;
    const displayRating = (p) => p?.detailedStats?.game_rating ?? p?.rating;
    const p0HighestRating = ownPlayers.filter(p => displayRating(p) != null).sort((a, b) => displayRating(b) - displayRating(a))[0];
    const xgValue = (p) => Number(p.detailedStats?.[xgKey] || 0);
    const p0HighestXg = ownPlayers.filter((p) => xgValue(p) > 0).sort((a, b) => xgValue(b) - xgValue(a))[0];
    const p0HighestWon = ownPlayers.filter((p) => p.detailedStats?.possession_won != null).sort((a, b) => Number(b.detailedStats.possession_won) - Number(a.detailedStats.possession_won))[0];
    const p0Leaders = [
        { label: p0T.rating, player: p0HighestRating, value: appearanceNumber(displayRating(p0HighestRating)) + inferredRatingBadge(p0HighestRating?.detailedStats) },
        { label: useTotalXg ? detailedStatLabels.xg : p0T.xg, player: p0HighestXg, value: p0HighestXg == null ? "" : num(xgValue(p0HighestXg), 2) },
        { label: p0T.recovery, player: p0HighestWon, value: p0HighestWon == null ? "" : num(p0HighestWon.detailedStats?.possession_won) }
    ].filter(item => item.player);
    const p0HighlightsPanel = `<section class="card match-p0-highlights"><header class="card-header"><div><h2>${esc(p0T.highlights)}</h2><p>${esc(p0T.highlightsNote)}</p></div></header><div class="match-p0-leaders">${p0Leaders.length ? p0Leaders.map(item => `<div class="match-p0-leader"><span>${esc(item.label)}</span><strong>${playerLink(item.player.player_ea_id, item.player.display_name)}</strong><b>${item.value}</b></div>`).join("") : `<p class="muted">${esc(p0T.noPlayers)}</p>`}</div></section>`;
    const p0Navigation = `<nav class="match-p0-nav" aria-label="${esc(p0T.nav)}"><a href="#p0-match-comparison">${esc(p0T.stats)}</a><a href="#p0-match-players">${esc(p0T.players)}</a>${m.is_completed ? `<a href="#p0-match-commission">${esc(p0T.commission)}</a>` : ""}</nav>`;
    const observationLabel = observation && snapshotId !== state.snapshotId
        ? ` · ${temporalText("observation")} #${snapshotId} (${dateText(observation.career_date)})` : "";
    content.innerHTML = `<div class="content-inner wide">${pageHead("Match report", `${dateText(m.date)} · ${esc(timeText(m.time))}${observationLabel}`, `<button class="button" data-route="match-center">Match Center</button>`)}
      ${hero}
      ${p0Navigation}${p0QuickStats}
      <section id="p0-match-players" class="card match-performance-section"><header class="card-header"><div><h2>Player performances</h2><p>${esc(partialRecovery ? recoveryNote : hasDetailed ? "Direct FC26 match data for exported participants" : "Detailed MatchStats unavailable; ratings and conservative snapshot reconstruction are shown when recorded")}</p></div></header>${participationCoverageMarkup(d.saveParticipationTeamId, m, hasDetailed && !partialRecovery ? detailed.players : [])}${d.performances.length ? performanceBody : `<div class="card-body muted">No player performances were exported for this match.</div>`}</section>
      <div class="match-p0-main"><div class="match-p0-primary" id="p0-match-comparison">${comparison || `<section class="card pad">${esc(p0T.noStats)}</section>`}${p0ContextPanel}</div><aside class="match-p0-secondary">${p0HighlightsPanel}</aside></div>
      ${events}${matchReportSection}${stadiumSection}<details class="match-p0-fold match-p0-provenance" id="p0-match-coverage" data-history-detail="match-coverage"><summary>${esc(p0T.coverage)}</summary><section class="card pad match-coverage-section"><h3 class="card-title">Data coverage</h3><div class="grid metrics compact">${metric("Match ratings", d.capabilities?.matchRatings ? "Available" : "Partial", "ratings and minutes")}${metric("Detailed FC26 data", hasDetailed ? "Available" : "Not available", hasDetailed ? `${num(detailed.players?.length || 0)} participants` : "snapshot data fallback", hasDetailed ? "green" : "amber")}${metric("Events", hasDetailed ? num(detailed.events?.length || 0) : "–", hasDetailed ? "not chronological · no confirmed minutes" : "no detailed source")}${metric("Link confidence", hasDetailed ? `${num(detailed.linkageConfidence * 100, 0)} %` : "–", "import linkage metadata")}${metric("xG model", hasDetailed ? (homeStats.expected_goals_derived != null || awayStats.expected_goals_derived != null ? "Team-xG + NPK-xG" : "NPK-xG") : "–", hasDetailed ? (homeStats.expected_goals_derived != null || awayStats.expected_goals_derived != null ? "Team-xG = NPK-xG + 0.7 × penalty attempts" : "direct FC26 NPK value") : "")}</div><p class="data-note">${esc(detailed.xgNote || "")} ${esc(detailed.eventTimingNote || "")}</p>${matchSourceAudit(d.savePassingComparison, m, d.performances, "passing")}${matchSourceAudit(d.saveShootingDefendingComparison, m, d.performances, "shootingDefending")}${matchEvidenceMarkup(d.evidence)}</section></details>
    </div>`;
    if (d.automaticMatchAnalysis && state.careerId) {
        const section = $("#p0-match-commission", content);
        if (section)
            followAutomaticMatchReport(section, Number(state.careerId), Number(m.fixture_id), Number(snapshotId), isCurrent);
    }
    $$("[data-match-performance-team]", content).forEach((button) => button.onclick = () => {
        const key = button.dataset.matchPerformanceTeam;
        $$("[data-match-performance-team]", content).forEach((item) => item.classList.toggle("active", item.dataset.matchPerformanceTeam === key));
        $$("[data-match-performance-panel]", content).forEach((panel) => panel.hidden = panel.dataset.matchPerformancePanel !== key);
    });
}
function competitionSquadOverview(data, identities) {
    if (!data?.clubs?.length)
        return { cards: "", ranking: "" };
    const labels = {
        "pt-BR": {
            title: "Ranking de elencos", club: "Clube", payroll: "Folha semanal", overall: "GER médio",
            market: "Valor do elenco", age: "Idade média", avgPayroll: "Folha semanal média",
            avgOverall: "GER médio dos elencos", avgMarket: "Valor médio dos elencos", avgAge: "Idade média dos elencos",
            clubs: "clubes na média", players: "jogadores com dados", estimated: "salários estimados",
            method: "Médias por clube. Folha e valor de mercado entram na média quando há dados para todo o elenco capturado. A folha pode incluir estimativas e os valores de mercado são estimados.",
            partial: "O ranking cobre os clubes identificados neste corte.",
        },
        "en-GB": {
            title: "Squad rankings", club: "Club", payroll: "Weekly payroll", overall: "Avg. OVR",
            market: "Squad value", age: "Avg. age", avgPayroll: "Average weekly payroll",
            avgOverall: "Average squad OVR", avgMarket: "Average squad value", avgAge: "Average squad age",
            clubs: "clubs in average", players: "players with data", estimated: "estimated wages",
            method: "Averages are per club. Payroll and market value enter the average when data covers the captured squad. Payroll may include estimates, and market values are estimated.",
            partial: "The ranking covers clubs identified in this snapshot.",
        },
        "es-ES": {
            title: "Ranking de plantillas", club: "Club", payroll: "Masa salarial semanal", overall: "GRL medio",
            market: "Valor de plantilla", age: "Edad media", avgPayroll: "Masa salarial semanal media",
            avgOverall: "GRL medio de las plantillas", avgMarket: "Valor medio de las plantillas", avgAge: "Edad media de las plantillas",
            clubs: "clubes en la media", players: "jugadores con datos", estimated: "salarios estimados",
            method: "Medias por club. La masa salarial y el valor de mercado se incluyen en la media si hay datos de toda la plantilla capturada. La masa salarial puede incluir estimaciones y los valores de mercado son estimados.",
            partial: "El ranking incluye los clubes identificados en este corte.",
        },
    };
    const t = labels[atlasLanguage()] || labels["en-GB"];
    const metrics = [
        { key: "weeklyPayroll", count: "payrollCount", label: t.payroll, average: t.avgPayroll, format: moneyFull },
        { key: "averageOverall", count: "overallCount", label: t.overall, average: t.avgOverall, format: (value) => num(value, 1) },
        { key: "marketValue", count: "marketCount", label: t.market, average: t.avgMarket, format: moneyFull },
        { key: "averageAge", count: "ageCount", label: t.age, average: t.avgAge, format: (value) => num(value, 1) },
    ];
    const cards = metrics.map(field => {
        const summary = data.averages?.[field.key];
        return metric(field.average, field.format(summary?.value ?? null), `${num(summary?.clubCount ?? 0)}/${num(data.clubs.length)} ${t.clubs}`);
    }).join("");
    const rows = data.clubs.map((club) => {
        const cells = metrics.map(field => {
            const value = club[field.key];
            const coverage = `${num(club[field.count])}/${num(club.playerCount)} ${t.players}`;
            const estimates = field.key === "weeklyPayroll" && club.estimatedWageCount
                ? ` · ${num(club.estimatedWageCount)} ${t.estimated}` : "";
            const partial = value != null && club[field.count] < club.playerCount;
            return `<td class="num"${value == null ? "" : ` data-sort="${esc(value)}"`} title="${esc(coverage + estimates)}">${field.format(value)}${partial ? ` <small>(${num(club[field.count])}/${num(club.playerCount)})</small>` : ""}</td>`;
        }).join("");
        return `<tr><td><span class="inline-identity">${identityLogo(identities.get(club.teamId), club.teamName, "table-club-logo")}${clubLink(club.teamId, club.teamName)}</span></td>${cells}</tr>`;
    });
    return {
        cards: `<div class="grid metrics" style="grid-template-columns:repeat(auto-fit,minmax(165px,1fr))">${cards}</div>`,
        ranking: `<section class="card" data-competition-squad-ranking>
          <header class="card-header"><div><h2>${esc(t.title)}</h2><p>${esc(t.method)}${data.registeredLeague ? "" : ` ${esc(t.partial)}`}</p></div></header>
          ${table([{ label: t.club }, ...metrics.map(field => ({ label: field.label, cls: "num" }))], rows)}
        </section>`,
    };
}
async function renderCompetitions(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/competitions`);
    if (!isCurrent())
        return;
    const mode = state.competitionListTab || "deeper";
    const q = state.competitionQuery.toLowerCase();
    const deeper = (d.competitions || []).filter((c) => !q || String(c.competition_name || "").toLowerCase().includes(q));
    const atlas = (d.worldCompetitions || []).filter((c) => !q || String(c.leagueName || "").toLowerCase().includes(q));
    const tabs = `<div class="tabbar"><button data-competition-list-tab="deeper" class="${mode === "deeper" ? "active" : ""}">Deeper Simulation <b>${num((d.competitions || []).length)}</b></button><button data-competition-list-tab="atlas" class="${mode === "atlas" ? "active" : ""}">Atlas World <b>${num((d.worldCompetitions || []).length)}</b></button></div>`;
    const deeperCards = `<div class="grid competition-grid">${deeper.map((c) => `<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity, c.competition_name, "competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>Object ID ${num(c.competition_object_id)}${c.identity?.mediaCompetitionId ? ` · Media ID ${num(c.identity.mediaCompetitionId)}` : ""}</p></div></div><div class="competition-format-line">${statusBadge(c.notStarted ? "Not started" : (c.format?.label || "Detecting format"), c.notStarted ? "blue" : c.format?.type === "league" ? "good" : c.format?.type === "hybrid" ? "amber" : "")}</div><div class="competition-stats"><div><strong>${num(c.fixture_count)}</strong><small>Matches</small></div><div><strong>${num(c.completed)}</strong><small>Completed</small></div><div><strong>${num(c.managed_matches)}</strong><small>Your club</small></div></div><div class="change-fields">${(c.sources || []).map((source) => `<span class="mini-tag">${esc(source)}</span>`).join("")}</div></button>`).join("")}</div>`;
    const worldPending = { "pt-BR": "A tabela do Atlas World aguarda verificação.", "en-GB": "The Atlas World table is pending verification.", "es-ES": "La tabla de Atlas World está pendiente de verificación." }[atlasLanguage()];
    const atlasCards = d.worldPending ? `<section class="card pad muted">${esc(worldPending)}</section>`
        : `<div class="grid competition-grid">${atlas.map(worldCompetitionCard).join("")}</div>`;
    const count = mode === "deeper" ? deeper.length : atlas.length;
    content.innerHTML = `<div class="content-inner">${pageHead("Competitions", "Reliable EA competitions and clearly separated Atlas league models")}${tabs}<div class="filter-row"><input id="competitionQuery" class="filter-input" value="${esc(state.competitionQuery)}" placeholder="Search competitions…"><span class="chip">${num(count)} competitions</span></div>${mode === "deeper" ? deeperCards : atlasCards}</div>`;
    $("#competitionQuery", content).oninput = (event) => { state.competitionQuery = event.target.value; render(); };
}
async function renderWorldCompetition(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/world-leagues/${Number(state.routeData.id)}`);
    if (!isCurrent())
        return;
    const view = worldPresentation(d, d.calendar || {}), t = view.t, items = d.items || [];
    const squads = competitionSquadOverview(d.squadOverview, new Map(items.map((team) => [team.team_ea_id, team.identity])));
    const counts = items.map((item) => worldCount(item.matches_played));
    const matches = counts.length && counts.every((value) => value != null) ? Math.max(...counts) : null;
    const additional = worldAdditionalNotice(d);
    const rows = (d.items || []).map((r) => `<tr><td class="center"><b>${num(r.position)}</b></td><td><span class="inline-identity">${identityLogo(r.identity, r.team_name, "table-club-logo")}${clubLink(r.team_ea_id, r.team_name)}</span></td><td class="num">${num(r.matches_played)}</td><td class="num">${r.aggregate_only ? "–" : num(r.wins)}</td><td class="num">${r.aggregate_only ? "–" : num(r.draws)}</td><td class="num">${r.aggregate_only ? "–" : num(r.losses)}</td><td class="num">${r.aggregate_only ? "–" : `${num(r.goals_for)}:${num(r.goals_against)}`}</td><td class="num">${r.aggregate_only ? "–" : `${Number(r.goal_difference) > 0 ? "+" : ""}${num(r.goal_difference)}`}</td><td class="num"><b>${num(r.points)}</b></td></tr>`);
    const split = (title, items) => items?.length ? `<details class="league-split-table"><summary>${esc(title)}</summary>${table([{ label: "#", cls: "center" }, { label: t.club }, { label: t.played, cls: "num" }, { label: t.wins, cls: "num" }, { label: t.draws, cls: "num" }, { label: t.losses, cls: "num" }, { label: t.goals, cls: "num" }, { label: t.gd, cls: "num" }, { label: t.points, cls: "num" }], items.map((r) => `<tr><td class="center"><b>${num(r.position)}</b></td><td><span class="inline-identity">${identityLogo(r.identity, r.team_name, "table-club-logo")}${clubLink(r.team_ea_id, r.team_name)}</span></td><td class="num">${num(r.matches_played)}</td><td class="num">${num(r.wins)}</td><td class="num">${num(r.draws)}</td><td class="num">${num(r.losses)}</td><td class="num">${num(r.goals_for)}:${num(r.goals_against)}</td><td class="num">${Number(r.goal_difference) > 0 ? "+" : ""}${num(r.goal_difference)}</td><td class="num"><b>${num(r.points)}</b></td></tr>`).join(""))}</details>` : "";
    const leaders = (rows, metricName, formatter) => view.unavailable ? `<span class="muted">${esc(view.playerNotice)}</span>`
        : leaderList(rows, metricName, formatter);
    content.innerHTML = `<div class="content-inner wide">${pageHead(d.leagueName || `${t.league} ${num(d.leagueEaId)}`, `Atlas World · ${t.leagueId} ${num(d.leagueEaId)}`, `<button class="button" data-route="competitions">${esc(t.all)}</button>`)}
      <section class="card competition-identity-hero" ${identityStyle(d.identity)}><div>${identityLogo(d.identity, d.leagueName, "competition-hero-logo")}</div><div><p>ATLAS WORLD</p><h2>${esc(d.leagueName || `${t.league} ${d.leagueEaId}`)}</h2><div class="profile-badges"><span class="chip">${esc(t.leagueId)} ${num(d.leagueEaId)}</span>${d.identity?.logo ? statusBadge(t.logo, "good") : statusBadge(t.noLogo)}${statusBadge(view.source, view.tone)}</div></div>${trophyImage(d.identity, d.leagueName, "competition-trophy")}</section>
      ${squads.cards}
      <div class="grid metrics">${metric(t.clubs, items.length ? num(items.length) : "–", t.participants)}${metric(t.rounds, view.rounds, view.update, "green")}${metric(t.progress, view.progress, view.season, "blue")}${metric(t.matches, num(matches), view.source)}</div>
      <div class="grid split-65">
        <div class="grid"><section class="card"><header class="card-header"><div><h2>${esc(t.table)}</h2><p>${esc(view.notice)}</p></div>${statusBadge(view.source, view.tone)}</header>${rows.length ? table([{ label: "#", cls: "center" }, { label: t.club }, { label: t.played, cls: "num" }, { label: t.wins, cls: "num" }, { label: t.draws, cls: "num" }, { label: t.losses, cls: "num" }, { label: t.goals, cls: "num" }, { label: t.gd, cls: "num" }, { label: t.points, cls: "num" }], rows) : `<div class="card-body muted">${esc(t.noTable)}</div>`}${split(t.home, d.homeItems || [])}${split(t.away, d.awayItems || [])}${view.playerNotice ? `<div class="data-note">${esc(view.playerNotice)}</div>` : ""}${additional ? `<div class="data-note">${esc(additional)}</div>` : ""}</section>
          ${squads.ranking}
        </div>
        <aside class="grid">
          <section class="card"><header class="card-header"><h2>${esc(t.scorers)}</h2></header><div class="card-body list">${leaders(d.topScorers, "Goals", (p) => num(p.goals))}</div></section>
          <section class="card"><header class="card-header"><h2>${esc(t.assists)}</h2></header><div class="card-body list">${leaders(d.topAssists, "Assists", (p) => num(p.assists))}</div></section>
          <section class="card"><header class="card-header"><div><h2>${esc(t.ratings)}</h2><p>${esc(t.minimum)}: ${num(worldCount(d.ratingMinimumAppearances))}</p></div></header><div class="card-body list">${leaders(d.topRatings, "Avg rating", (p) => ratingValue(p.average_rating, true))}</div></section>
        </aside>
      </div>
    </div>`;
}
function leaderList(rows, metricName, formatter) {
    const labels = {
        "pt-BR": { appearances: "jogos", rated: "jogos com nota", fc26: "Capturado", atlas_simulation: "Estimativa Atlas", Goals: "Gols", Assists: "Assistências", "Avg rating": "Nota média", counterNote: "Totais disponíveis; jogadores com zero jogos registrados não entram." },
        "en-GB": { appearances: "appearances", rated: "rated appearances", fc26: "Captured", atlas_simulation: "Atlas estimate", Goals: "Goals", Assists: "Assists", "Avg rating": "Average rating", counterNote: "Available totals; players with zero recorded appearances are excluded." },
        "es-ES": { appearances: "partidos", rated: "partidos con nota", fc26: "Capturado", atlas_simulation: "Estimación Atlas", Goals: "Goles", Assists: "Asistencias", "Avg rating": "Nota media", counterNote: "Totales disponibles; se excluyen jugadores con cero partidos registrados." },
    };
    const text = labels[atlasLanguage()] || labels["en-GB"];
    const note = metricName === "Goals" || metricName === "Assists" ? `<p class="chart-note">${esc(text.counterNote)}</p>` : "";
    const list = rows?.length ? rows.map((p, index) => {
        const parts = Array.isArray(p.representedTeams) ? p.representedTeams : [];
        const clubs = parts.length ? parts.map((part) => `${clubLink(part.team_ea_id, part.team_name)} ${esc(text[part.source] || "")}`).join(" · ")
            : p.represented_team_ea_id ? clubLink(p.represented_team_ea_id, p.represented_team_name) : esc(p.represented_team_name || "–");
        const rated = metricName === "Avg rating" && p.ratedAppearances != null ? ` · ${num(p.ratedAppearances)} ${esc(text.rated)}` : "";
        return `<div class="list-row leader-row"><span class="leader-rank">${index + 1}</span>${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.player_ea_id, p.display_name)}<small>${clubs} · ${num(p.appearances)} ${esc(text.appearances)}${rated}</small></div><div class="list-value"><strong>${formatter(p)}</strong><small>${esc(text[metricName] || metricName)}</small></div></div>`;
    }).join("") : `<span class="muted">${esc(worldLabels().empty)}</span>`;
    return note + list;
}
function competitionFixtureTable(fixtures) {
    return table([{ label: "Date" }, { label: "Home" }, { label: "Result", cls: "center" }, { label: "Away" }, { label: "Status" }, { label: "", sortable: false }], fixtures.map((m) => {
        const result = fixtureResult(m);
        const advanced = Number(m.advanced_team_id);
        const homeAdvanced = result.completed && advanced > 0 && advanced === Number(m.home_team_ea_id);
        const awayAdvanced = result.completed && advanced > 0 && advanced === Number(m.away_team_ea_id);
        const homeWon = result.validScore && result.home > result.away;
        const awayWon = result.validScore && result.away > result.home;
        const decision = m.decision_label || "Advanced";
        const homePenalties = fixtureScoreValue(m.home_penalties ?? m.penalty_home_score);
        const awayPenalties = fixtureScoreValue(m.away_penalties ?? m.penalty_away_score);
        const scoreExtra = !result.completed ? "" : m.aggregate_score ? `<small class="aggregate-note">Aggregate ${esc(m.aggregate_score)}</small>` : (homePenalties != null || awayPenalties != null ? `<small class="aggregate-note">${num(homePenalties)}:${num(awayPenalties)} pens</small>` : "");
        const teamCell = (side, isAdvanced, isWinner) => {
            const identity = side === "home" ? m.homeIdentity : m.awayIdentity;
            const id = side === "home" ? m.home_team_ea_id : m.away_team_ea_id;
            const name = side === "home" ? m.home_team_name : m.away_team_name;
            return `<span class="inline-identity knockout-team ${isAdvanced ? "knockout-advanced" : isWinner ? "match-winner" : ""}">${identityLogo(identity, name, "table-club-logo")}${clubLink(id, name)}${isAdvanced ? statusBadge(decision, decision === "Cup winner" ? "winner" : "good") : ""}</span>`;
        };
        return `<tr class="${homeAdvanced || awayAdvanced ? "knockout-decided" : ""}"><td data-sort="${esc(m.date || "")}">${dateText(m.date)}</td><td>${teamCell("home", homeAdvanced, homeWon)}</td><td class="center"><b>${fixtureScoreText(m, ":")}</b>${scoreExtra}</td><td>${teamCell("away", awayAdvanced, awayWon)}</td><td>${result.completed ? statusBadge("Completed", "good") : result.pending ? statusBadge(matchHistoryLabels().scheduled) : statusBadge(matchHistoryLabels().unavailable)}</td><td>${matchLink(m.fixture_id, "Details")}</td></tr>`;
    }));
}
function competitionGroupingLabels() {
    const translations = {
        "pt-BR": {
            group: "Grupo do calendário", matchday: "Rodada", round: "Rodada", stage: "Código de fase",
            missing: "Data não registrada", unknown: "Agrupamento sem identificação", count: "agrupamentos do calendário",
            note: "Agrupamentos do calendário disponível. Códigos de grupo não comprovam a rodada ou a fase oficial.",
            hybridTable: "Calculado somente nos grupos identificados como fase de liga pelo formato disponível.",
        },
        "en-GB": {
            group: "Calendar group", matchday: "Matchday", round: "Round", stage: "Stage code",
            missing: "Date not recorded", unknown: "Unidentified group", count: "calendar groups",
            note: "Groups from the available calendar. Group codes do not establish the official round or phase.",
            hybridTable: "Calculated only from groups identified as the league phase by the available format.",
        },
        "es-ES": {
            group: "Grupo del calendario", matchday: "Jornada", round: "Ronda", stage: "Código de fase",
            missing: "Fecha no registrada", unknown: "Agrupación sin identificar", count: "agrupaciones del calendario",
            note: "Agrupaciones del calendario disponible. Los códigos de grupo no confirman la jornada o la fase oficial.",
            hybridTable: "Calculado solo con los grupos identificados como fase de liga por el formato disponible.",
        },
    };
    return translations[atlasLanguage()] || translations["pt-BR"];
}
function competitionGroupLabel(group) {
    const labels = competitionGroupingLabels();
    const key = String(group.key || "");
    const number = /^group-(\d+)$/.exec(key)?.[1];
    if (number !== undefined) {
        const validSource = Number.isSafeInteger(group.value) && group.value >= 0 && String(group.value) === number;
        const prefix = validSource && group.source === "matchday" ? labels.matchday
            : validSource && group.source === "round" ? labels.round
                : validSource && group.source === "stage_id" ? labels.stage : labels.group;
        return `${prefix} ${number}`;
    }
    const day = group.source === "date" ? group.value : key.startsWith("date-") ? key.slice(5) : null;
    if (typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day))
        return dateText(day);
    return key.startsWith("date-") ? labels.missing : labels.unknown;
}
function competitionGroups(groups, mode) {
    const filtered = groups.map((group) => ({ ...group, fixtures: group.fixtures.filter((match) => mode === "results" ? match.is_completed : !match.is_completed) })).filter((group) => group.fixtures.length);
    if (!filtered.length)
        return { html: '<div class="card-body muted">No matches in this view.</div>', groups: [] };
    const defaultIndex = mode === "results" ? filtered.length - 1 : 0;
    const html = `<div class="fixture-groups">${filtered.map((group, index) => `<details class="fixture-group" data-fixture-group="${index}" ${index === defaultIndex ? "open" : ""}><summary><div><strong>${esc(competitionGroupLabel(group))}</strong><small>${num(group.fixtures.length)} matches</small></div><span>${mode === "results" ? `${num(group.fixtures.filter((m) => m.is_completed).length)} Results` : `${num(group.fixtures.filter((m) => !m.is_completed).length)} open`}</span></summary><div class="fixture-group-lazy" data-loaded="${index === defaultIndex ? "1" : "0"}">${index === defaultIndex ? competitionFixtureTable(group.fixtures) : '<div class="lazy-fixture-placeholder">Load when opened</div>'}</div></details>`).join("")}</div>`;
    return { html, groups: filtered };
}
function bindCompetitionGroups(view) {
    $$('.fixture-group[data-fixture-group]', content).forEach((details) => details.addEventListener('toggle', () => {
        if (!details.open)
            return;
        const host = $('.fixture-group-lazy', details);
        if (!host || host.dataset.loaded === '1')
            return;
        const index = Number(details.dataset.fixtureGroup);
        const group = view.groups[index];
        if (!group)
            return;
        host.innerHTML = competitionFixtureTable(group.fixtures);
        host.dataset.loaded = '1';
        bindSortableTables();
        $$('[data-player]', host).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate("player", { id: Number(n.dataset.player), tab: "overview" }); });
        $$('[data-club]', host).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate("club", { id: Number(n.dataset.club) }); });
        $$('[data-match]', host).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate("match", { id: Number(n.dataset.match) }); });
    }));
}
function standingsCoverageMarkup(coverage) {
    if (!coverage)
        return "";
    const valid = (value) => typeof value === "number" && Number.isInteger(value) && value >= 0;
    const { completedFixtures: completed, eligibleCompletedFixtures: eligible, excludedCompletedFixtures: excluded, unresolvedTieTeams: tied } = coverage;
    if (![completed, eligible, excluded, tied].every(valid) || eligible + excluded !== completed)
        return "";
    const translations = {
        "pt-BR": {
            scope: "Reconstrução a partir dos resultados disponíveis no corte.",
            scores: "Placares válidos entre as partidas concluídas", empty: "Ainda não há resultados concluídos no recorte.",
            partial: "Há partidas concluídas com placar ou equipes sem validação. Os totais incluem somente os jogos válidos; as posições ficam indisponíveis.",
            ties: "Empate em pontos, saldo e gols: posição indisponível sem desempate confirmado. A ordem de exibição não define posição.",
            unplayed: "Clubes do calendário ainda sem resultados válidos",
            zeros: "Os zeros representam somente os resultados válidos disponíveis no corte.",
            population: "Clubes na tabela/cadastro do corte",
            populationScope: "As posições se referem a este conjunto registrado.",
            populationMismatch: "A tabela e o cadastro deste corte têm participantes diferentes. As posições ficam indisponíveis; os totais válidos permanecem.",
            populationUnknown: "Não foi possível conferir os participantes com o cadastro deste corte. As posições ficam indisponíveis; os totais válidos permanecem.",
        },
        "en-GB": {
            scope: "Reconstructed from results available at the selected cutoff.",
            scores: "Valid scores among completed fixtures", empty: "No completed results are available in this scope yet.",
            partial: "Some completed fixtures lack a valid score or teams. Totals include valid games only; positions are unavailable.",
            ties: "Tied on points, goal difference and goals scored: position unavailable without a confirmed tie-break. Display order does not determine position.",
            unplayed: "Calendar clubs with no valid results yet",
            zeros: "Zero totals represent only valid results available at the selected cutoff.",
            population: "Clubs in table/cutoff registry",
            populationScope: "Positions refer to this registered set.",
            populationMismatch: "The table and cutoff registry contain different participants. Positions are unavailable; valid totals remain.",
            populationUnknown: "Participants could not be checked against the cutoff registry. Positions are unavailable; valid totals remain.",
        },
        "es-ES": {
            scope: "Reconstrucción a partir de los resultados disponibles en el corte.",
            scores: "Marcadores válidos entre los partidos terminados", empty: "Todavía no hay resultados terminados en este período.",
            partial: "Hay partidos terminados sin marcador o equipos válidos. Los totales incluyen solo los partidos válidos; las posiciones no están disponibles.",
            ties: "Empate en puntos, diferencia de goles y goles a favor: posición no disponible sin desempate confirmado. El orden visual no determina la posición.",
            unplayed: "Clubes del calendario sin resultados válidos todavía",
            zeros: "Los ceros representan solo los resultados válidos disponibles en el corte.",
            population: "Clubes en tabla/registro del corte",
            populationScope: "Las posiciones se refieren a este conjunto registrado.",
            populationMismatch: "La tabla y el registro del corte contienen participantes diferentes. Las posiciones no están disponibles; se mantienen los totales válidos.",
            populationUnknown: "No se pudieron comprobar los participantes con el registro del corte. Las posiciones no están disponibles; se mantienen los totales válidos.",
        },
    };
    const labels = translations[atlasLanguage()] || translations["pt-BR"];
    const notes = [labels.scope, completed ? `${labels.scores}: ${num(eligible)}/${num(completed)}.` : labels.empty];
    if (valid(coverage.teamsWithoutResults) && coverage.teamsWithoutResults > 0) {
        notes.push(`${labels.unplayed}: ${num(coverage.teamsWithoutResults)}. ${labels.zeros}`);
    }
    const population = coverage.participants;
    if (population?.source === "captured_league_registry" && valid(population.tableTeams)) {
        if (population.status === "unavailable" && population.registeredTeams == null)
            notes.push(labels.populationUnknown);
        else if (valid(population.registeredTeams) && population.registeredTeams > 0) {
            const ids = (values) => Array.isArray(values) && values.every((id) => Number.isSafeInteger(id) && id > 0) && new Set(values).size === values.length;
            const missing = population.missingTeamIds, unexpected = population.unexpectedTeamIds;
            if (ids(missing) && ids(unexpected) && !missing.some((id) => unexpected.includes(id))
                && population.tableTeams - unexpected.length + missing.length === population.registeredTeams
                && unexpected.length <= population.tableTeams && missing.length <= population.registeredTeams) {
                if (population.status === "matched_registry" && !missing.length && !unexpected.length) {
                    notes.push(`${labels.population}: ${num(population.tableTeams)}/${num(population.registeredTeams)}. ${labels.populationScope}`);
                }
                else if (population.status === "registry_mismatch" && (missing.length || unexpected.length)) {
                    notes.push(`${labels.population}: ${num(population.tableTeams)}/${num(population.registeredTeams)}. ${labels.populationMismatch}`);
                }
            }
        }
    }
    if (excluded)
        notes.push(labels.partial);
    if (tied)
        notes.push(labels.ties);
    return `<div class="data-note" data-standings-coverage>${notes.map(esc).join(" ")}</div>`;
}
async function renderCompetition(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/competitions/${Number(state.routeData.id)}`), c = d.competition;
    if (!isCurrent())
        return;
    const formatType = d.format?.type || "knockout";
    const mode = state.routeData.tab || state.competitionTab || "results";
    state.competitionTab = mode;
    const groupingLabels = competitionGroupingLabels();
    const tableTitle = formatType === "hybrid" ? "Reconstructed league phase" : "Reconstructed table";
    const tableNote = formatType === "hybrid"
        ? groupingLabels.hybridTable
        : "Calculated from completed fixtures available in the snapshot";
    const groupView = competitionGroups(d.fixtureGroups, mode);
    const leaderLabels = worldLabels();
    const identities = new Map([...d.participants, ...d.standings].map((team) => [team.team_id, team.identity]));
    const squads = competitionSquadOverview(d.squadOverview, identities);
    content.innerHTML = `<div class="content-inner wide">${pageHead(c.competition_name, `Competition ID ${num(c.competition_object_id)} · Snapshot ${dateText(d.snapshot.career_date)}`, `<button class="button" data-route="competitions">All competitions</button>`)}
      <section class="card competition-identity-hero" ${identityStyle(d.identity)}>
        <div>${identityLogo(d.identity, c.competition_name, "competition-hero-logo")}</div>
        <div><p>COMPETITION</p><h2>${esc(c.competition_name)}</h2><div class="profile-badges"><span class="chip">Object ID ${num(c.competition_object_id)}</span>${d.identity?.mediaCompetitionId ? `<span class="chip">Media ID ${num(d.identity.mediaCompetitionId)}</span>` : ""}${statusBadge(d.format?.label || "Unknown format", formatType === "league" ? "good" : formatType === "hybrid" ? "amber" : "")}</div></div>
        ${trophyImage(d.identity, c.competition_name, "competition-trophy")}
      </section>
      ${squads.cards}
      <div class="grid metrics">
        ${metric("Format", esc(d.format?.label || "Unknown"), `${esc(d.format?.source || "no source")} · ${num((d.format?.confidence || 0) * 100)} %`)}
        ${metric("Participants", num(d.summary.participant_count), "identified from fixtures")}
        ${metric("Matches", num(d.summary.fixture_count), `${num(d.summary.group_count)} ${esc(groupingLabels.count)}`)}
        ${metric("Completed", num(d.summary.completed), "available results", "green")}
        ${metric("Open", num(d.summary.upcoming), "upcoming fixtures", "blue")}
      </div>
      <div class="grid split-65">
        <div class="grid">
          ${d.format?.hasTable ? `<section class="card"><header class="card-header"><div><h2>${tableTitle}</h2><p>${tableNote}</p></div></header>${standingsCoverageMarkup(d.standingsCoverage)}${table([
        { label: "#", cls: "center" }, { label: "Club" }, { label: "P", cls: "num" }, { label: "W", cls: "num" },
        { label: "D", cls: "num" }, { label: "L", cls: "num" }, { label: "Goals", cls: "num" }, { label: "GD", cls: "num" }, { label: "Pts", cls: "num" }
    ], d.standings.map((r) => `<tr>
            <td class="center"><b>${num(r.position)}</b></td>
            <td><span class="inline-identity">${identityLogo(r.identity, r.team_name, "table-club-logo")}${clubLink(r.team_id, r.team_name)}</span></td>
            <td class="num">${num(r.played)}</td><td class="num">${num(r.won)}</td><td class="num">${num(r.drawn)}</td><td class="num">${num(r.lost)}</td>
            <td class="num">${num(r.goals_for)}:${num(r.goals_against)}</td><td class="num">${r.goal_difference > 0 ? "+" : ""}${num(r.goal_difference)}</td><td class="num"><b>${num(r.points)}</b></td>
          </tr>`))}</section>` : ""}
          <section class="card"><header class="card-header"><div><h2>${mode === "results" ? "Results" : "Schedule"}</h2><p data-calendar-grouping-note>${esc(groupingLabels.note)}</p></div>
            <div class="segmented"><button data-competition-tab="results" class="${mode === "results" ? "active" : ""}">Results</button><button data-competition-tab="schedule" class="${mode === "schedule" ? "active" : ""}">Schedule</button></div>
          </header>${groupView.html}</section>
          ${squads.ranking}
        </div>
        <aside class="grid">
          <section class="card"><header class="card-header"><h2>${esc(leaderLabels.scorers)}</h2></header><div class="card-body list">${leaderList(d.topScorers, "Goals", (p) => num(p.goals))}</div></section>
          <section class="card"><header class="card-header"><h2>${esc(leaderLabels.assists)}</h2></header><div class="card-body list">${leaderList(d.topAssists, "Assists", (p) => num(p.assists))}</div></section>
          <section class="card"><header class="card-header"><div><h2>${esc(leaderLabels.ratings)}</h2><p>${esc(leaderLabels.minimum)}: ${num(d.ratingMinimumAppearances)}</p></div></header><div class="card-body list">${leaderList(d.topRatings, "Avg rating", (p) => ratingValue(p.average_rating, true))}</div></section>
          <section class="card"><header class="card-header"><h2>Participants</h2></header><div class="card-body list compact-list">${d.participants.slice(0, 30).map((t) => `<div class="list-row">${identityLogo(t.identity, t.team_name, "list-club-logo")}<div class="list-main">${clubLink(t.team_id, t.team_name)}<small>EA Team ID ${num(t.team_id)}</small></div></div>`).join("")}</div></section>
          ${d.progress.length ? `<section class="card pad"><h3 class="card-title">Competition progress</h3><div class="list">${d.progress.map((p) => `<div class="list-row"><div class="list-main">${clubLink(p.team_ea_id, p.team_name || p.raw?.team_name)}<small>Stage ${num(p.stage_id)} · Season ${num(p.season)}</small></div>${statusBadge(p.has_team_won ? "Winner" : "Active")}</div>`).join("")}</div></section>` : ""}
        </aside>
      </div>
    </div>`;
    bindCompetitionGroups(groupView);
}
async function renderContracts(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/contracts`);
    if (!isCurrent())
        return;
    const structure = d.wageStructure || { distribution: [], byPosition: [], topEarners: [], risks: [] };
    const distribution = (structure.distribution || []).map((row) => ({ ...row, season_label: row.label }));
    content.innerHTML = `<div class="content-inner wide">${pageHead("Contracts & wage structure", `Snapshot ${dateText(d.snapshot.career_date)} · imported FC26 contracts only`)}
      <div class="grid metrics">${metric("Contracts", num(d.summary.count), `${num(d.summary.missing_count)} without a wage value`)}${metric("Weekly payroll", money(d.summary.weekly_wage), "managed club export scope", "green")}${metric("Annual payroll", money(d.summary.annual_wage), "52 weeks", "blue")}${metric("Average", money(d.summary.average_wage), `Median ${money(d.summary.median_wage)}`)}${metric("Highest wage", money(d.summary.highest_wage), `lowest ${money(d.summary.lowest_wage)}`, "amber")}${metric("Top-five share", `${num(d.summary.top_five_share, 1)} %`, "share of total payroll")}</div>
      <div class="data-note">${esc(structure.sourceLabel || "Imported wages from contracts.csv only")}. Estimated wages for other clubs are never mixed into this table.</div>
      <div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Wage distribution</h3><span>players per band</span></div>${simpleBarChart(distribution, [{ key: "count", label: "Players" }])}</section><section class="card"><header class="card-header"><h2>Payroll by position group</h2></header>${table([{ label: "Group" }, { label: "Players", cls: "num" }, { label: "Known", cls: "num" }, { label: "Total", cls: "num" }, { label: "Average", cls: "num" }, { label: "Share", cls: "num" }], (structure.byPosition || []).map((row) => `<tr><td><strong>${esc(row.group)}</strong></td><td class="num">${num(row.count)}</td><td class="num">${num(row.known_count)}</td><td class="num">${money(row.weekly_wage)}</td><td class="num">${row.average_wage == null ? "–" : money(row.average_wage)}</td><td class="num">${num(row.share, 1)} %</td></tr>`))}</section></div>
      <div class="grid split-65"><section class="card"><header class="card-header"><h2>Top earners</h2><span>read-only imported contract data</span></header>${table([{ label: "Player" }, { label: "Pos.", cls: "center" }, { label: "Age", cls: "num" }, { label: "OVR", cls: "center" }, { label: "Est. market value", cls: "num" }, { label: "Apps", cls: "num" }, { label: "Wage", cls: "num" }, { label: "Share", cls: "num" }], (structure.topEarners || []).map((c) => `<tr><td>${playerLink(c.player_ea_id, c.display_name)}</td><td class="center">${positionBadge(c.primary_position)}</td><td class="num">${c.age == null ? "–" : num(c.age)}</td><td class="center">${overallBadge(c.overall)}</td><td class="num" title="Project Atlas Tracker estimate">${money(c.market_value)}</td><td class="num">${num(c.appearances)}</td><td class="num"><b>${money(c.wage)}</b></td><td class="num">${d.summary.weekly_wage ? `${num(Number(c.wage || 0) / Number(d.summary.weekly_wage) * 100, 1)} %` : "–"}</td></tr>`))}</section><aside class="grid"><section class="card pad"><h3 class="card-title">Contract watchlist</h3><div class="list">${(structure.risks || []).map((r) => `<div class="list-row"><div class="list-main">${playerLink(r.player_ea_id, r.display_name)}<small>${esc((r.reasons || []).join(" · "))}</small></div><div class="list-value"><strong>${money(r.wage)}</strong><small>${r.duration_months == null ? "Term unknown" : `${num(r.duration_months)} months`}</small></div></div>`).join("") || '<span class="muted">No short-term/high-wage combination detected.</span>'}</div></section></aside></div>
      <section class="card"><header class="card-header"><h2>All contracts</h2><span>snapshot values</span></header>${table([
        { label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "Role" },
        { label: "Wage", cls: "num" }, { label: "Term", cls: "num" }, { label: "Valid until", cls: "center" }, { label: "Signing bonus", cls: "num" }
    ], d.contracts.map((c) => `<tr>
        <td><div class="player-line">${playerPortrait(c.media, c.display_name || c.raw?.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(c.player_ea_id, c.display_name || c.raw?.display_name)}<small>#${num(c.jersey_number)}</small></div></div></td>
        <td class="center" data-sort="${c.age ?? 999}">${c.age == null ? "–" : num(c.age)}</td><td class="center" data-sort="${positionOrder(c.primary_position, c.primary_position_id)}">${positionBadge(c.primary_position)}</td><td class="center">${overallBadge(c.overall)}</td>
        <td>${esc(contractSquadRoleText(c.player_role_raw, c.player_role_label || "Not available"))}<small class="raw-hint">Raw value ${c.player_role_raw ?? "–"}</small></td><td class="num"><b>${c.wage == null ? "–" : money(c.wage)}</b></td><td class="num">${c.duration_months == null ? "–" : `${num(c.duration_months)} months`}</td><td class="center">${esc(c.contract_valid_until || "–")}</td><td class="num">${c.raw?.signon_bonus ? money(c.raw.signon_bonus) : "–"}</td>
      </tr>`))}</section>
    </div>`;
}
function seasonPicker(options, selected, attr) {
    return `<label class="page-filter"><span>Season</span><select ${attr}>${options.map((option) => `<option value="${option.season_index}" ${Number(option.season_index) === Number(selected) ? "selected" : ""}>${esc(option.label)}${option.is_current ? " · current" : ""}</option>`).join("")}</select></label>`;
}
function movementSourceBadge(item) {
    const rawLabel = item.source_label || (item.source === "manual" ? "Manual" : item.source === "snapshot" ? "Imported" : "Derived");
    const translations = {
        "Abgeleitet": "Derived", "Beobachtet": "Observed", "Abgeleitet + beobachtet": "Derived + observed",
        "Importiert": "Imported", "Nachgetragen": "Manually added", "Vollzogen": "Completed"
    };
    const label = translations[String(rawLabel)] || String(rawLabel);
    const tone = item.source === "manual" ? "good" : String(item.source || "").includes("presigned") ? "blue" : "";
    return statusBadge(label, tone);
}
async function renderLoans(isCurrent) {
    const fallbackSeason = Number(currentSnapshot()?.season_index ?? 0);
    const selected = state.movementSeasonIndex ?? fallbackSeason;
    const d = await api(`/api/snapshots/${state.snapshotId}/loans?season_index=${selected}`);
    if (!isCurrent())
        return;
    state.movementSeasonIndex = Number(d.seasonIndex);
    const scope = state.loanScope || "club";
    const loanCard = (l, direction) => `<article class="movement-card">
      <div class="movement-player">${playerPortrait(l.media, l.display_name || l.raw?.display_name, "movement-portrait")}<div>${l.player_ea_id ? playerLink(l.player_ea_id, l.display_name || l.raw?.display_name) : `<strong>${esc(l.display_name || "Unknown player")}</strong>`}<small>${l.primary_position ? positionBadge(l.primary_position) : ""} ${l.overall ? overallBadge(l.overall) : ""}</small></div></div>
      <div class="movement-route"><div>${identityLogo(l.parentIdentity, l.parent_team_name, "movement-logo")}${l.parent_team_ea_id ? clubLink(l.parent_team_ea_id, l.parent_team_name || l.raw?.parent_team_name) : esc(l.parent_team_name || "–")}</div><span class="movement-arrow">→</span><div>${identityLogo(l.loanIdentity, l.loan_team_name, "movement-logo")}${l.loan_team_ea_id ? clubLink(l.loan_team_ea_id, l.loan_team_name || l.raw?.loan_team_name) : esc(l.loan_team_name || "–")}</div></div>
      <footer><span>${direction || "Loan"}</span><strong>${l.loan_end_date ? `until ${dateText(l.loan_end_date)}` : l.date ? `from ${dateText(l.date)}` : "Unknown period"}</strong>${l.is_loan_to_buy ? statusBadge("Purchase option", "amber") : ""}${movementSourceBadge(l)}</footer>
    </article>`;
    const ownBody = `<div class="grid two-col"><section class="card"><header class="card-header"><h2>Loans in</h2></header><div class="card-body movement-list">${d.incoming.length ? d.incoming.map((l) => loanCard(l, "Loan in")).join("") : '<span class="muted">No loans in this season.</span>'}</div></section><section class="card"><header class="card-header"><h2>Loans out</h2></header><div class="card-body movement-list">${d.outgoing.length ? d.outgoing.map((l) => loanCard(l, "Loan out")).join("") : '<span class="muted">No loans out this season.</span>'}</div></section></div>`;
    const allBody = `<section class="card">${table([{ label: "Player" }, { label: "Parent club" }, { label: "Loan club" }, { label: "Start" }, { label: "End" }, { label: "Source" }], d.all.map((l) => `<tr><td>${l.player_ea_id ? playerLink(l.player_ea_id, l.display_name) : `<strong>${esc(l.display_name)}</strong>`}</td><td>${l.parent_team_ea_id ? clubLink(l.parent_team_ea_id, l.parent_team_name) : esc(l.parent_team_name || "–")}</td><td>${l.loan_team_ea_id ? clubLink(l.loan_team_ea_id, l.loan_team_name) : esc(l.loan_team_name || "–")}</td><td>${l.date ? dateText(l.date) : "–"}</td><td>${l.loan_end_date ? dateText(l.loan_end_date) : "–"}</td><td>${movementSourceBadge(l)}</td></tr>`))}</section>`;
    content.innerHTML = `<div class="content-inner wide">${pageHead("Loans", `Loan activity for season ${esc(d.seasonLabel || String(Number(d.seasonIndex) + 1))}`, `<button class="button" data-route="transfers">Transfers</button>`)}
      <div class="page-filter-bar">${seasonPicker(d.seasonOptions, d.seasonIndex, "data-movement-season")}</div>
      <div class="grid metrics">${metric("Loans in", num(d.summary.incoming), "players at your club", "green")}${metric("Loans out", num(d.summary.outgoing), "players at other clubs", "blue")}${metric("Imported", num(d.summary.imported), "snapshot observations")}${metric("Manual", num(d.summary.manual), "added manually", "amber")}</div>
      ${d.summaryScope === "visible_records" ? `<p class="muted">${esc(tr("loanSummaryScope"))}</p>` : ""}
      <div class="segmented page-tabs"><button data-loan-scope="club" class="${scope === "club" ? "active" : ""}">Your club</button><button data-loan-scope="all" class="${scope === "all" ? "active" : ""}">All loans</button></div>${scope === "club" ? ownBody : allBody}
    </div>`;
}
function moneyFull(value, currency = "EUR") {
    if (value == null)
        return "–";
    const amount = Number(value);
    if (!Number.isFinite(amount))
        return "–";
    return new Intl.NumberFormat(atlasLanguage(), { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
}
function transferCurrency(item) {
    const currency = String(item.currency || "EUR").trim().toUpperCase();
    return /^[A-Z]{3}$/.test(currency) ? currency : null;
}
function transferFeeValue(item) {
    const value = item.fee;
    return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
}
function transferFeeLabels() {
    const words = {
        "pt-BR": { arrivals: "Entradas", departures: "Saídas", balance: "Saldo de transferências", partialBalance: "Saldo parcial",
            partial: "parcial", movement: "movimentação", movements: "movimentações", recorded: "Taxas registradas",
            missing: "Sem registro", unavailable: "Indisponível", noArrivals: "Nenhuma entrada registrada.",
            noDepartures: "Nenhuma saída registrada.", noMovements: "Nenhuma movimentação registrada.",
            balanceRule: "Receitas menos gastos", partialRule: "Receitas conhecidas menos gastos conhecidos",
            verified: "Save FC 26 · histórico conferido", offer: "Valor acordado",
            note: "Os totais usam as taxas em dinheiro registradas para transferências concluídas. Movimentações sem taxa continuam na contagem." },
        "en-GB": { arrivals: "Arrivals", departures: "Departures", balance: "Transfer balance", partialBalance: "Partial balance",
            partial: "partial", movement: "movement", movements: "movements", recorded: "Fees recorded",
            missing: "Not recorded", unavailable: "Unavailable", noArrivals: "No arrivals recorded.",
            noDepartures: "No departures recorded.", noMovements: "No movements recorded.",
            balanceRule: "Income minus spending", partialRule: "Known income minus known spending",
            verified: "FC 26 save · verified history", offer: "Agreed fee",
            note: "Totals use recorded cash fees for completed transfers. Movements without a fee remain in the count." },
        "es-ES": { arrivals: "Llegadas", departures: "Salidas", balance: "Balance de traspasos", partialBalance: "Balance parcial",
            partial: "parcial", movement: "movimiento", movements: "movimientos", recorded: "Importes registrados",
            missing: "Sin registro", unavailable: "No disponible", noArrivals: "No hay llegadas registradas.",
            noDepartures: "No hay salidas registradas.", noMovements: "No hay movimientos registrados.",
            balanceRule: "Ingresos menos gastos", partialRule: "Ingresos conocidos menos gastos conocidos",
            verified: "Partida guardada de FC 26 · historial verificado", offer: "Importe acordado",
            note: "Los totales usan los importes en efectivo registrados para traspasos completados. Los movimientos sin importe permanecen en el recuento." },
    };
    const language = atlasLanguage();
    return words[language === "en-GB" || language === "es-ES" ? language : "pt-BR"];
}
function transferFeeMetrics(incoming, outgoing) {
    const words = transferFeeLabels();
    const summarize = (items) => {
        const completed = items.filter(item => item.event_status !== "Agreed");
        const totals = new Map();
        let known = 0;
        for (const item of completed) {
            const amount = transferFeeValue(item);
            const currency = transferCurrency(item);
            if (amount == null || currency == null || item.feeProvenance?.kind === "presigned_offer")
                continue;
            totals.set(currency, (totals.get(currency) ?? 0) + amount);
            known++;
        }
        return { count: completed.length, known, totals };
    };
    const arrivals = summarize(incoming), departures = summarize(outgoing);
    const coverage = (known, count) => `${words.recorded}: ${num(known)}/${num(count)}`;
    const side = (label, fees, empty, tone) => {
        const partial = fees.known > 0 && fees.known < fees.count;
        const value = fees.count === 0 ? "–" : fees.known === 0 ? words.missing :
            [...fees.totals].sort(([a], [b]) => a.localeCompare(b)).map(([currency, total]) => moneyFull(total, currency)).join(" · ");
        const note = fees.count === 0 ? empty :
            `${num(fees.count)} ${fees.count === 1 ? words.movement : words.movements} · ${coverage(fees.known, fees.count)}`;
        return metric(`${label}${partial ? ` · ${words.partial}` : ""}`, value, note, fees.known ? tone : "");
    };
    const known = arrivals.known + departures.known, count = arrivals.count + departures.count;
    const partial = known > 0 && known < count;
    const currencies = [...new Set([...arrivals.totals.keys(), ...departures.totals.keys()])].sort();
    const balances = currencies.map(currency => ({
        currency, amount: (departures.totals.get(currency) ?? 0) - (arrivals.totals.get(currency) ?? 0),
    }));
    const tone = balances.every(balance => balance.amount >= 0) ? "green" :
        balances.every(balance => balance.amount <= 0) ? "amber" : "blue";
    const value = count === 0 ? "–" : known === 0 ? words.unavailable :
        balances.map(({ currency, amount }) => `${amount >= 0 ? "+" : "−"}${moneyFull(Math.abs(amount), currency)}`).join(" · ");
    const note = count === 0 ? words.noMovements : known === 0 ? coverage(known, count) :
        `${partial ? words.partialRule : words.balanceRule} · ${coverage(known, count)}`;
    return `<div class="grid metrics transfer-history-metrics">${side(words.arrivals, arrivals, words.noArrivals, "blue")}${side(words.departures, departures, words.noDepartures, "green")}${metric(partial ? words.partialBalance : words.balance, value, note, known === 0 ? "" : partial ? "blue" : tone)}</div>`;
}
function transferCalendarDisplay(value) {
    const text = String(value || "");
    const match = text.match(/^(\d{2})-(\d{2})$/);
    return match ? `${match[2]}/${match[1]}` : text;
}
function transferClub(teamId, name, identity) {
    const label = name || (teamId ? `Team ${teamId}` : "–");
    return `<span class="inline-identity transfer-club">${identity ? identityLogo(identity, label, "table-club-logo") : ""}${teamId ? clubLink(teamId, label) : esc(label)}</span>`;
}
function transferPlayerCell(item) {
    const player = item.player || item;
    const id = player.playerEaId ?? item.player_ea_id, name = player.displayName ?? item.display_name ?? `Player ${id}`;
    return `<div class="player-line transfer-player-line">${playerPortrait(player.media ?? item.media, name, "table-portrait")}<div class="player-line-copy">${id ? playerLink(id, name) : esc(name)}${player.age == null ? "" : `<small>${num(player.age)} years${player.position ? ` · ${esc(player.position)}` : ""}</small>`}</div></div>`;
}
function transferFeeCell(item, words) {
    const origin = item.feeProvenance?.kind === "fc26_save_transfer_fee" ? words.verified :
        item.feeProvenance?.kind === "presigned_offer" ? words.offer : "";
    const amount = transferFeeValue(item), currency = transferCurrency(item);
    const fee = amount == null ? words.missing : currency ? moneyFull(amount, currency) : `${num(amount)} ${item.currency}`;
    return `<td class="num" data-sort="${amount ?? -1}"><strong class="transfer-fee">${esc(fee)}</strong>${origin && amount != null ? `<small class="table-subline">${esc(origin)}</small>` : ""}</td>`;
}
async function renderLegacyTransfers(isCurrent) {
    const fallbackSeason = Number(currentSnapshot()?.season_index ?? 0), selected = state.movementSeasonIndex ?? fallbackSeason;
    const d = await api(`/api/snapshots/${state.snapshotId}/transfers?season_index=${selected}`);
    if (!isCurrent())
        return "";
    state.movementSeasonIndex = Number(d.seasonIndex);
    const incoming = (d.own || []).filter((t) => t.direction === "Incoming"), outgoing = (d.own || []).filter((t) => t.direction === "Outgoing");
    const words = transferFeeLabels();
    const rows = (items) => items.map((t) => `<tr><td>${transferPlayerCell(t)}</td><td>${transferClub(t.from_team_ea_id, t.from_team_name, t.fromIdentity)}</td><td class="center transfer-arrow" aria-label="moves to">→</td><td>${transferClub(t.to_team_ea_id, t.to_team_name, t.toIdentity)}</td><td>${t.date ? dateText(t.date) : "–"}</td>${transferFeeCell(t, words)}<td>${movementSourceBadge(t)}</td></tr>`);
    const movementTable = (title, items, empty) => `<section class="card transfer-history-section"><header class="card-header"><div><h2>${title}</h2><span>${num(items.length)} movements</span></div></header>${items.length ? table([{ label: "Player" }, { label: "From" }, { label: "", cls: "center" }, { label: "To" }, { label: "Date" }, { label: "Fee", cls: "num" }, { label: "Source" }], rows(items)) : `<div class="card-body muted">${empty}</div>`}</section>`;
    const output = `<div class="page-filter-bar">${seasonPicker(d.seasonOptions, d.seasonIndex, "data-movement-season")}</div>${transferFeeMetrics(incoming, outgoing)}<div class="grid transfer-history-split">${movementTable(words.arrivals, incoming, words.noArrivals)}${movementTable(words.departures, outgoing, words.noDepartures)}</div><div class="data-note">${words.note}</div>`;
    return output;
}
async function renderTransfers(isCurrent) {
    const history = await renderLegacyTransfers(isCurrent);
    if (!isCurrent())
        return;
    content.innerHTML = `<div class="content-inner wide">${pageHead("Transfer history", "Observed and manually recorded career movements", `<button class="button" data-route="loans">Loan history</button>`)}${history}</div>`;
}
async function renderYouth(isCurrent) {
    const d = await api(`/api/snapshots/${state.snapshotId}/youth`);
    if (!isCurrent())
        return;
    const rows = d.players || [];
    const pt = atlasLanguage() === "pt-BR", es = atlasLanguage() === "es-ES";
    const words = pt ? { trajectory: "Trajetória e posição", reading: "Pedir leitura de posição", game: "Primeira atuação profissional registrada", ovr: "GER", potential: "POT", boundary: "Histórico profissional capturado; não confirma a estreia absoluta nem partidas da base." }
        : es ? { trajectory: "Trayectoria y posición", reading: "Solicitar lectura de posición", game: "Primera actuación profesional registrada", ovr: "GRL", potential: "POT", boundary: "Historial profesional capturado; no confirma el debut absoluto ni partidos de la cantera." }
            : { trajectory: "Development and position", reading: "Request position review", game: "First recorded professional appearance", ovr: "OVR", potential: "POT", boundary: "Captured professional history; this does not confirm the absolute debut or academy matches." };
    const report = (p) => {
        const checkpoints = (p.academyCheckpoints || []).slice().reverse();
        const debut = p.firstProfessionalAppearance;
        const slot = `youth-development-${rawId(p.player_ea_id)}`;
        return `<details class="youth-development-report" data-history-detail="${slot}"><summary>${words.trajectory}</summary>
            <ul class="youth-checkpoints">${checkpoints.map((row) => `<li><time datetime="${esc(row.career_date)}">${dateText(row.career_date)}</time>
                <span>${words.ovr} ${num(row.overall)} · ${words.potential} ${num(row.potential)}</span></li>`).join("")}</ul>
            ${debut ? `<p><small>${words.game} · ${dateText(debut.date)}${Number(debut.minutes_played) > 0 ? ` · ${num(debut.minutes_played)} min` : ""}</small> ${matchLink(debut.fixture_id, `${debut.home_team_name} × ${debut.away_team_name}`)}</p><p class="data-note">${words.boundary}</p>` : ""}
            <button class="button" data-commission-report data-mode="youth_development" data-player-ea-id="${rawId(p.player_ea_id)}"
                data-snapshot-id="${rawId(state.snapshotId)}" data-report-target="${slot}">${words.reading}</button>
            <div class="commission-report-output" data-commission-report-output data-report-slot="${slot}" aria-live="polite"></div>
            </details>`;
    };
    content.innerHTML = `<div class="content-inner wide">${pageHead(tr("menuAcademy"), dateText(d.snapshot.career_date))}
      <div class="grid metrics">${metric("Players", num(d.summary.count), "confirmed in the selected snapshot")}${metric("Average OVR", d.summary.average_overall == null ? "–" : num(d.summary.average_overall, 1), "current ability", "green")}${metric("Average POT", d.summary.average_potential == null ? "–" : num(d.summary.average_potential, 1), "FC26 potential", "blue")}</div>
      <section class="card"><header class="card-header"><h2>${tr("navYouth")}</h2></header>${rows.length ? table([{ label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "POT", cls: "center" }, { label: words.trajectory }, { label: "Est. market value", cls: "num" }, { label: "Est. wage", cls: "num" }], rows.map((p) => `<tr><td><div class="player-line">${playerPortrait(p.media, p.display_name, "table-portrait")}<div class="player-line-copy">${p.player_ea_id ? playerLink(p.player_ea_id, p.display_name) : esc(p.display_name || "Unknown player")}<small>FC26 youth export</small></div></div></td><td class="center">${p.age == null ? "–" : num(p.age)}</td><td class="center">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td>${report(p)}</td><td class="num" title="Project Atlas Tracker estimate">${money(p.market_value)}</td><td class="num" title="Project Atlas Tracker estimate">${money(p.weekly_wage)}</td></tr>`)) : '<div class="card-body muted">No FC26-confirmed youth players were found in this snapshot.</div>'}</section>
    </div>`;
}
function goalkeeperSeasonView(season) {
    if (!season)
        return "";
    const sample = season.sample || {}, count = (key) => `${num(sample[key] || 0)} / ${num(sample.appearances || 0)} matches`;
    const value = (amount, precision = 1) => amount == null ? "–" : num(amount, precision);
    return `<section class="card pad"><h3 class="card-title">Goalkeeper context · linked MatchStats</h3><div class="grid metrics compact">${metric("Save rate", season.saveRatePct == null ? "–" : `${value(season.saveRatePct)} %`, count("saveRate"))}${metric("Saves / 90", value(season.savesPer90, 2), count("savesPer90"))}${metric("Conceded / 90", value(season.goalsConcededPer90, 2), count("goalsConceded"))}${metric("xGA − GA", value(season.goalsPrevented, 2), count("goalsPrevented"))}${metric("xGA − GA / 90", value(season.goalsPreventedPer90, 2), count("goalsPrevented"))}</div><p class="data-note">Save rate uses goalkeeper saves / opponent team shots on target only when the same-match values reconcile. xGA − GA uses conventional opponent xG, not post-shot xG or an individual responsibility estimate. Fixtures with multiple goalkeepers do not contribute team context.</p></section>`;
}
function playerSeasonStatsTable(rows) {
    if (!rows.length)
        return `<div class="card-body muted">No season statistics available yet.</div>`;
    const groups = new Map();
    for (const row of rows) {
        const key = String(row.start_year ?? row.season_label ?? row.season_index ?? "unknown");
        if (!groups.has(key))
            groups.set(key, []);
        groups.get(key).push(row);
    }
    const body = [];
    [...groups.values()].sort((a, b) => Number(a[0].start_year ?? 9999) - Number(b[0].start_year ?? 9999)).forEach(seasonRows => {
        seasonRows.sort((a, b) => String(a.competition_name || "").localeCompare(String(b.competition_name || ""), "en"));
        const first = seasonRows[0];
        const yearLabel = first.season_label || (first.start_year && first.end_year ? `${first.start_year}/${String(first.end_year).slice(-2)}` : "Season unknown");
        seasonRows.forEach((row, index) => {
            const competition = row.competition_object_id ? competitionLink(row.competition_object_id, row.competition_name) : esc(row.competition_name || "–");
            const sourceBadge = row.source === "manual" ? statusBadge("Manual", "good") : row.source === "atlas_simulation" ? statusBadge("Atlas simulation", "blue") : row.source === "fc26_hub" ? statusBadge("FC26 Hub", "good") : statusBadge("Imported");
            const shotsFaced = row.saves != null && row.goals_conceded != null ? Number(row.saves) + Number(row.goals_conceded) : null, savePct = shotsFaced != null && shotsFaced > 0 ? `${num(Number(row.saves) / shotsFaced * 100, 1)} %` : "–";
            body.push(`<tr>${index === 0 ? `<td class="season-stat-season" rowspan="${seasonRows.length}"><strong>${esc(yearLabel)}</strong><small>${row.career_season_number ? `${num(row.career_season_number)}. Career season` : ""}</small></td>` : ""}<td>${competition}</td><td>${sourceBadge}</td><td>${row.represented_team_ea_id ? clubLink(row.represented_team_ea_id, row.represented_team_name) : esc(row.represented_team_name || "–")}</td><td class="num">${num(row.appearances)}</td><td class="num"><b>${num(row.goals)}</b></td><td class="num">${num(row.assists)}</td><td class="num">${num(row.man_of_the_match)}</td><td class="num">${num(row.clean_sheets)}</td><td class="num">${ratingValue(row.average_rating, true)}</td><td class="num">${row.saves == null ? "–" : num(row.saves)}</td><td class="num">${row.goals_conceded == null ? "–" : num(row.goals_conceded)}</td><td class="num">${savePct}</td><td class="num">${row.yellow_cards == null ? "–" : num(row.yellow_cards)}</td><td class="num">${row.second_yellow_cards == null ? "–" : num(row.second_yellow_cards)}</td><td class="num">${row.red_cards == null ? "–" : num(row.red_cards)}</td></tr>`);
        });
    });
    return `<div class="table-wrap"><table class="data-table season-stat-table"><thead><tr><th>Season</th><th>Competition</th><th>Source</th><th>Team</th><th class="num">Apps</th><th class="num">G</th><th class="num">A</th><th class="num">MOTM</th><th class="num">CS</th><th class="num">Avg. rating</th><th class="num">Saves</th><th class="num">GC</th><th class="num" title="Imported saves / (imported saves + imported goals conceded)">Recorded save %</th><th class="num">YC</th><th class="num">2YC</th><th class="num">RC</th></tr></thead><tbody>${body.join("")}</tbody></table></div>`;
}
function playerCareerPathView(path) {
    const stations = path?.stations || [], movements = path?.movements || [];
    const stationCards = stations.length ? `<div class="player-club-timeline">${stations.map((station, index) => `<article class="player-club-station"><div class="player-club-station-index">${index + 1}</div><div class="player-club-station-main">${station.identity ? identityLogo(station.identity, station.team_name, "career-club-logo") : `<span class="career-club-fallback">${esc(initials(station.team_name || "?"))}</span>`}<div><span>${esc(station.season_label || "Season unknown")}${station.career_season_number ? ` · ${num(station.career_season_number)}. Career season` : ""}</span><strong>${station.team_ea_id ? clubLink(station.team_ea_id, station.team_name) : esc(station.team_name || "Unknown club")}</strong><small>${station.first_date ? `${dateText(station.first_date)}${station.last_date && station.last_date !== station.first_date ? ` to ${dateText(station.last_date)}` : ""}` : "Observed season context"}</small></div></div><div class="player-club-station-values"><span>OVR <b>${num(station.overall)}</b></span><span>POT <b>${num(station.potential)}</b></span><span title="${esc(station.market_value_hint || "Estimated market value")}">Market value <b>${money(station.market_value)}</b></span></div></article>`).join("")}</div>` : '<div class="muted">No observed club history yet.</div>';
    const movementTable = movements.length ? table([
        { label: "Season / date" }, { label: "Movement" }, { label: "From" }, { label: "To" }, { label: "Fee / Loan end", cls: "num" }, { label: "Market value", cls: "num" }, { label: "Source" }
    ], movements.map((event) => `<tr><td><strong>${esc(event.season_label || "–")}</strong><small class="table-subline">${dateText(event.date)}</small></td><td>${event.event_type === "loan" ? statusBadge("Loan", "blue") : statusBadge("Transfer", "good")}</td><td>${event.from_team_ea_id ? clubLink(event.from_team_ea_id, event.from_team_name) : esc(event.from_team_name || "–")}</td><td>${event.to_team_ea_id ? clubLink(event.to_team_ea_id, event.to_team_name) : esc(event.to_team_name || "–")}</td><td class="num">${event.event_type === "loan" ? (event.loan_end_date ? `until ${dateText(event.loan_end_date)}` : "Loan end unknown") : (event.fee == null ? "Fee unknown" : money(event.fee))}</td><td class="num">${event.market_value == null ? "–" : money(event.market_value)}${event.market_value_date ? `<small class="table-subline">As of ${dateText(event.market_value_date)}</small>` : ""}</td><td>${movementSourceBadge(event)}</td></tr>`)) : '<div class="card-body muted">No transfers or loans recorded for this player yet.</div>';
    return `<section class="card pad"><div class="card-title-row"><h3 class="card-title">Club history</h3><span>${num(stations.length)} clubs</span></div>${stationCards}</section><section class="card"><header class="card-header"><h2>Transfers and loans</h2><span>${num(movements.length)} movements</span></header>${movementTable}<div class="data-note">${(path?.notes || []).map((note) => esc(note)).join(" · ")}</div></section>`;
}
function inferredAppearanceDetails(stats, playerNames) {
    const labels = participationLabels();
    const lang = atlasLanguage();
    const copy = lang === "pt-BR" ? ["Nota", "Participação", "Entrou no lugar de", "Deu lugar a", "Ver jogador"]
        : lang === "es-ES" ? ["Nota", "Participación", "Sustituyó a", "Sustituido por", "Ver jugador"]
            : ["Rating", "Participation", "Replaced", "Replaced by", "View player"];
    const rows = [];
    if (isInferredMetric(stats, "game_rating")) {
        rows.push(`<div><span>${copy[0]}</span><strong>${appearanceNumber(stats.game_rating)} ${inferredRatingBadge(stats)}</strong></div>`);
    }
    const role = labels.roles[stats.role];
    if (role && isInferredMetric(stats, "role")) {
        rows.push(`<div><span>${copy[1]}</span><strong>${esc(role)}${inferredMetricBadge(stats, "role")}</strong></div>`);
    }
    for (const [key, label] of [["replaced_player_id", copy[2]], ["replaced_by_player_id", copy[3]]]) {
        if (isInferredMetric(stats, key)) {
            rows.push(`<div><span>${label}</span><strong>${playerLink(stats[key], playerNames?.get(Number(stats[key])) || copy[4])}${inferredMetricBadge(stats, key)}</strong></div>`);
        }
    }
    return rows.length ? `<div class="detailed-stat-group"><h4>${esc(labels.title)}</h4>${rows.join("")}</div>` : "";
}
function detailedAggregateGroups(stats, appearance = false) {
    if (!stats || !Object.keys(stats).length)
        return '<span class="muted">No detailed FC26 statistics available.</span>';
    const available = [...detailedStatGroups];
    const passing = matchPassingLabels();
    if (appearance)
        available.splice(1, 0, { label: passing.group, keys: [...detailedPassingKeys, ...extraPlayerPassingKeys] });
    const groups = available.map(g => {
        const keys = g.keys;
        const items = keys.filter(k => stats[k] != null && (Number(stats[k]) !== 0 || k.includes("pct") ||
            k.includes("expected") || (appearance && (k === "xg" || isInferredMetric(stats, k)))));
        if (!items.length)
            return "";
        const rows = items.map(k => {
            const value = appearance ? appearanceMetric(stats, k) : detailedStatText(k, stats[k]);
            return `<div><span>${esc(detailedStatLabels[k] || passing.metrics[k] || k)}</span><strong>${value}</strong></div>`;
        });
        return `<div class="detailed-stat-group"><h4>${esc(g.label)}</h4>${rows.join("")}</div>`;
    });
    if (appearance)
        groups.unshift(inferredAppearanceDetails(stats));
    return `<div class="detailed-stat-groups season">${groups.join("")}</div>`;
}
function playerDetailedSeasonView(detail) {
    if (!detail?.available)
        return `<section class="card pad"><h3 class="card-title">Detailed FC26 statistics</h3><div class="muted">No validated detailed match export is linked for the current season yet.</div></section>`;
    const s = detail.aggregate || {};
    const share = detail.teamShare || {};
    const coverage = detail.coveragePct == null ? `${num(detail.matchesCovered)} detailed matches` : `${num(detail.matchesCovered)} / ${num(detail.knownAppearances ?? detail.officialAppearances)} appearances · ${num(detail.coveragePct, 0)} %`;
    return `<section class="card"><header class="card-header"><div><h2>Detailed season statistics</h2><p>${coverage} · NPK-xG ${num(s.metricCoverage?.npk_expected_goals || 0)}/${num(s.matches)} · xA ${num(s.metricCoverage?.expected_assists || 0)}/${num(s.matches)} matches covered</p></div>${statusBadge("FC26 Detail", "good")}</header><div class="card-body"><div class="grid metrics compact">${metric("Minutes", num(s.minutes_played), `${num(s.minutes_per_match, 1)} per match`)}${metric("Goals / assists", `${num(s.goals_derived)} / ${num(s.assists)}`, `${num(s.npk_expected_goals, 2)} NPK-xG · ${num(s.expected_assists, 2)} xA`, "green")}${metric("xG+xA /90", s.xg_plus_xa_per90 == null ? "–" : num(s.xg_plus_xa_per90, 2), `NPK finishing Δ ${Number(s.npk_finishing_delta) >= 0 ? "+" : ""}${num(s.npk_finishing_delta, 2)}`, "green")}${metric("Avg rating", s.average_game_rating == null ? "–" : num(s.average_game_rating, 2), `${num(s.man_of_the_match)}× MOTM`, "blue")}${metric("Shots /90", s.shots_per90 == null ? "–" : num(s.shots_per90, 2), `${num(s.shot_on_target_pct, 1)} % on target · xG/shot ${num(s.xg_per_shot, 3)}`)}${metric("Key passes /90", s.key_passes_per90 == null ? "–" : num(s.key_passes_per90, 2), `${num(share.key_passes, 1)} % of team key passes`)}${metric("Possession won /90", s.possession_won_per90 == null ? "–" : num(s.possession_won_per90, 2), `${num(share.possession_won, 1)} % team share`)}${metric("Duels", s.combined_duel_success_pct == null ? "–" : `${num(s.combined_duel_success_pct, 1)} %`, `possession balance ${Number(s.possession_balance) >= 0 ? "+" : ""}${num(s.possession_balance)}`)}</div>${detailedAggregateGroups(s)}${(detail.competitions || []).length ? `<details class="season-competition-details"><summary>Break down by competition</summary>${table([{ label: "Competition" }, { label: "Apps", cls: "num" }, { label: "Min.", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "NPK-xG", cls: "num" }, { label: "xA", cls: "num" }, { label: "Avg rating", cls: "num" }], detail.competitions.map((c) => { const x = c.stats || {}; return `<tr><td>${esc(c.competitionName)}</td><td class="num">${num(x.matches)}</td><td class="num">${num(x.minutes_played)}</td><td class="num">${num(x.goals_derived)}</td><td class="num">${num(x.assists)}</td><td class="num">${num(x.npk_expected_goals, 2)}</td><td class="num">${num(x.expected_assists, 2)}</td><td class="num">${x.average_game_rating == null ? "–" : num(x.average_game_rating, 2)}</td></tr>`; }))}</details>` : ""}</div><div class="data-note">xG is the direct non-penalty xG value from FC26. Tracker does not add penalty xG unless penalty attempts can be assigned reliably to the taker.</div></section>`;
}
function detailedSeasonHistoryView(history) {
    if (!history?.length)
        return "";
    return `<section class="card"><header class="card-header"><div><h2>Detailed season history</h2><p>All seasons with unambiguously linked FC26 match data</p></div></header>${table([{ label: "Season" }, { label: "Coverage", cls: "num" }, { label: "Min.", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "NPK-xG", cls: "num" }, { label: "xA", cls: "num" }, { label: "Avg rating", cls: "num" }, { label: "Shots", cls: "num" }, { label: "Key P.", cls: "num" }], history.map((row) => { const x = row.aggregate || {}; return `<tr><td><strong>Season ${num(Number(row.seasonIndex) + 1)}</strong></td><td class="num">${row.coveragePct == null ? num(row.matchesCovered) : `${num(row.matchesCovered)}/${num(row.knownAppearances ?? row.officialAppearances)} · ${num(row.coveragePct, 0)}%`}</td><td class="num">${num(x.minutes_played)}</td><td class="num">${num(x.goals_derived)}</td><td class="num">${num(x.assists)}</td><td class="num">${num(x.npk_expected_goals, 2)}</td><td class="num">${num(x.expected_assists, 2)}</td><td class="num">${x.average_game_rating == null ? "–" : num(x.average_game_rating, 2)}</td><td class="num">${num(x.shots)}</td><td class="num">${num(x.key_passes)}</td></tr>`; }))}<div class="data-note">Season numbers follow the EA career-season index. Only matches with an unambiguous detailed import are aggregated.</div></section>`;
}
function detailedPlayerMatchLabel(match) {
    const score = match.homeScore == null || match.awayScore == null
        ? " – " : ` ${num(match.homeScore)}–${num(match.awayScore)} `;
    return `${match.homeTeamName || "?"}${score}${match.awayTeamName || "?"}`;
}
function partialPlayerMatchBadge() {
    const language = atlasLanguage();
    return statusBadge(language === "pt-BR" ? "Dados parciais"
        : language === "es-ES" ? "Datos parciales" : "Partial data", "warn");
}
function detailedPlayerMatchesView(matches) {
    if (!matches?.length)
        return '<div class="card-body muted">No linked detailed FC26 matches in this season yet.</div>';
    return table([{ label: "Season" }, { label: "Date" }, { label: "Match" }, { label: "Competition" }, { label: "Min.", cls: "num" }, { label: "Rating", cls: "num" }, { label: "G/A", cls: "num" }, { label: "NPK-xG", cls: "num" }, { label: "xA", cls: "num" }, { label: "SoT/Sh", cls: "num" }, { label: "Pass %", cls: "num" }, { label: "Key P.", cls: "num" }, { label: "Duels", cls: "num" }], matches.map((m) => { const s = m.stats || {}; const attempts = Number(s.offense_duels_attempted || 0) + Number(s.defense_duels_attempted || 0) + Number(s.aerial_duels_attempted || 0), wins = Number(s.offense_duels_won || 0) + Number(s.defense_duels_won || 0) + Number(s.aerial_duels_won || 0); return `<tr><td>S${num(Number(m.seasonIndex) + 1)}</td><td>${dateText(m.date)}</td><td>${matchLink(m.fixtureId, detailedPlayerMatchLabel(m))}${m.partialRecovery ? partialPlayerMatchBadge() : ""}<details class="inline-match-detail"><summary>All values</summary>${detailedAggregateGroups(s, true)}</details></td><td>${esc(m.competitionName || "–")}</td><td class="num">${num(s.minutes_played)}</td><td class="num"><b>${appearanceNumber(s.game_rating)}</b>${inferredRatingBadge(s)}</td><td class="num">${num(s.goals_derived)}/${num(s.assists)}</td><td class="num">${num(s.npk_expected_goals, 2)}</td><td class="num">${appearanceXa(s)}</td><td class="num">${num(s.shots_on_target)}/${num(s.shots)}</td><td class="num">${s.pass_accuracy_pct_derived == null ? "–" : num(s.pass_accuracy_pct_derived, 1)}</td><td class="num">${num(s.key_passes)}</td><td class="num">${attempts ? `${num(wins)}/${num(attempts)}` : "–"}</td></tr>`; }));
}
function academyJourneyMarkup(journey) {
    if (!journey)
        return "";
    const language = atlasLanguage(), pt = language === "pt-BR", es = language === "es-ES";
    const w = pt ? { title: "Da academia ao profissional", academy: "Academia", professional: "Elenco profissional observado", outside: "Fora das fases observadas neste corte", date: "Data observada", ovr: "GER", pot: "POT", position: "Posição cadastrada", change: "Variação entre datas", transition: "Passagem observada", last: "Última observação na academia", first: "Primeira observação no elenco profissional", note: "As datas delimitam observações; a data exata da promoção não está registrada. Ausência na academia, sozinha, não prova promoção.", appearance: "Primeira atuação profissional neste histórico", appearanceNote: "Histórico profissional capturado; não confirma a estreia absoluta nem partidas da base.", noSenior: "Sem observação profissional comprovada neste corte." }
        : es ? { title: "De la cantera al profesional", academy: "Cantera", professional: "Plantilla profesional observada", outside: "Fuera de las etapas observadas en este corte", date: "Fecha observada", ovr: "GRL", pot: "POT", position: "Posición registrada", change: "Variación entre fechas", transition: "Transición observada", last: "Última observación en la cantera", first: "Primera observación en la plantilla profesional", note: "Las fechas delimitan observaciones; no se registra la fecha exacta de promoción. La ausencia en la cantera por sí sola no demuestra la promoción.", appearance: "Primera actuación profesional en este historial", appearanceNote: "Historial profesional capturado; no confirma el debut absoluto ni partidos de la cantera.", noSenior: "Sin observación profesional comprobada en este corte." }
            : { title: "From academy to senior squad", academy: "Academy", professional: "Observed senior squad", outside: "Outside the observed stages at this cutoff", date: "Observed date", ovr: "OVR", pot: "POT", position: "Registered position", change: "Change between dates", transition: "Observed transition", last: "Last academy observation", first: "First senior-squad observation", note: "The dates delimit observations; the exact promotion date is not recorded. Academy absence alone does not prove promotion.", appearance: "First professional appearance in this history", appearanceNote: "Captured professional history; this does not confirm the absolute debut or academy matches.", noSenior: "No confirmed senior-squad observation at this cutoff." };
    const value = (v) => v == null ? "–" : num(v);
    const stage = (points, label) => `<h4>${label}</h4>${points.length ? table([
        { label: w.date }, { label: w.ovr, cls: "num" }, { label: w.pot, cls: "num" }, { label: w.position }, { label: `${w.change} · ${w.ovr}`, cls: "num" }, { label: `${w.change} · ${w.pot}`, cls: "num" }
    ], points.map(point => `<tr><td>${dateText(point.career_date)}</td><td class="num">${value(point.overall)}</td><td class="num">${value(point.potential)}</td><td>${positionBadge(point.primary_position)}</td><td class="num">${point.delta?.overall == null ? "–" : delta(point.delta.overall)}</td><td class="num">${point.delta?.potential == null ? "–" : delta(point.delta.potential)}</td></tr>`)) : `<p class="muted">${w.noSenior}</p>`}`;
    const transition = journey.transition;
    const appearance = journey.first_captured_appearance;
    const current = journey.state === "academy" ? w.academy : journey.state === "professional" ? w.professional : w.outside;
    return `<section class="card" data-academy-journey><header class="card-header"><h2>${w.title}</h2><span>${current}</span></header><div class="card-body">
        ${transition ? `<h3>${w.transition}</h3><p>${w.last}: ${dateText(transition.last_academy.date)} · ${w.first}: ${dateText(transition.first_senior.date)}</p>` : ""}
        <p class="data-note">${w.note}</p>${stage(journey.academy || [], w.academy)}${stage(journey.professional || [], w.professional)}
        ${appearance ? `<h4>${w.appearance}</h4><p>${dateText(appearance.date)}${Number(appearance.minutes_played) > 0 ? ` · ${num(appearance.minutes_played)} min` : ""} · ${matchLink(appearance.fixture_id, `${appearance.home_team_name} × ${appearance.away_team_name}`)}</p><p class="data-note">${w.appearanceNote}</p>` : ""}
        </div></section>`;
}
async function renderPlayer(isCurrent) {
    const { snapshotId, routeData } = state;
    const d = await api(`/api/snapshots/${snapshotId}/players/${Number(routeData.id)}`), p = d.player || {}, r = d.roster || {}, raw = p.raw || {}, financial = d.financial || {}, atlasFinance = d.playerFinance || {}, market = atlasFinance.market || financial.market_value || {}, wageModel = atlasFinance.wage || {}, tabs = ["overview", "stats", "matches", "development", "analysis", "attributes", "career"];
    if (!isCurrent())
        return;
    const snapshotWage = ["snapshot_contract", "atlas_snapshot_wage_estimate"].includes(financial.weekly_wage?.source)
        ? financial.weekly_wage : null;
    const wage = { value: wageModel.display ?? snapshotWage?.value, label: wageModel.displayLabel ?? snapshotWage?.label, annual: wageModel.annualDisplay ?? snapshotWage?.annual };
    const weeklyWageText = financial.own_club === false ? moneyFull : money;
    const reviewNotice = d.storedDerivatives?.state === "recovery_pending"
        ? atlasLanguage() === "pt-BR" ? "Estimativas de desempenho do Atlas aguardam verificação."
            : atlasLanguage() === "es-ES" ? "Las estimaciones de rendimiento de Atlas están pendientes de verificación."
                : "Atlas performance estimates are pending verification."
        : "";
    state.playerTab = routeData.tab === "commission" ? "analysis" : tabs.includes(routeData.tab) ? routeData.tab : "overview";
    const postSnapshotAppearances = Number(d.totals.post_snapshot_appearances || 0);
    const knownAppearances = Number(d.totals.appearances || 0) + postSnapshotAppearances;
    const liveAppearancesLabel = atlasLanguage() === "pt-BR" ? "após o snapshot"
        : atlasLanguage() === "es-ES" ? "después del snapshot" : "since the snapshot";
    const appearanceNote = postSnapshotAppearances
        ? `${num(postSnapshotAppearances)} ${liveAppearancesLabel}`
        : "across competitions";
    const playerReading = () => sportReportControl("player", Number(snapshotId), undefined, Number(p.ea_player_id));
    const tabLabels = { overview: tr("playerOverview"), stats: tr("playerSeasonStats"), matches: tr("menuMatches"), development: tr("playerDevelopment"), analysis: tr("playerAnalysis"), attributes: tr("playerAttributes"), career: tr("playerContractHistory") };
    let body = "";
    if (state.playerTab === "overview")
        body = `<div class="grid split-65"><div class="grid"><section class="card pad"><h3 class="card-title">Current status</h3><div class="grid three-col">${metric("Appearances", num(knownAppearances), appearanceNote)}${metric("Goals", num(d.totals.goals), "season total", "green")}${metric("Assists", num(d.totals.assists), "season total", "blue")}</div></section><section class="card"><header class="card-header"><h2>Development</h2><button class="entity-link" data-player-tab="development">Details</button></header><div class="card-body">${lineChart(d.history)}</div></section></div><aside class="grid"><section class="card pad"><h3 class="card-title">Player data</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Club</strong></div>${p.team_ea_id ? clubLink(p.team_ea_id, p.team_name) : "–"}</div><div class="list-row"><div class="list-main"><strong>Shirt number</strong></div><b>${r.jersey_number ? `#${num(r.jersey_number)}` : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Age</strong></div><b>${p.age == null ? "–" : `${num(p.age)} years`}</b></div><div class="list-row"><div class="list-main"><strong>Date of birth</strong></div><b>${p.birth_date ? dateText(p.birth_date) : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Height / weight</strong></div><b>${num(p.height)} cm · ${num(p.weight)} kg</b></div><div class="list-row"><div class="list-main"><strong>Nationality</strong></div>${d.nationality ? nationalityFlag(d.nationality, "nationality-flag-small") : "–"}</div><div class="list-row" title="${financialHint(financial, "market")}"><div class="list-main"><strong>Market value</strong></div><b>${money(market.value)}</b></div><div class="list-row" title="${esc(wage.label || "Tracker wage estimate")}"><div class="list-main"><strong>Wage</strong><small>${esc(wage.label || "per week")}</small></div><b>${weeklyWageText(wage.value)} / week<small class="table-subline">${money(wage.annual)} / year</small></b></div><div class="list-row"><div class="list-main"><strong>Foot</strong></div><b>${Number(p.preferred_foot_id) === 1 ? "Right" : Number(p.preferred_foot_id) === 2 ? "Left" : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Contract until</strong></div><b>${esc(p.contract_valid_until || "–")}</b></div></div></section><section class="card pad"><h3 class="card-title">Status</h3><div class="profile-badges">${p.is_captain ? statusBadge("Captain", "blue") : ""}${d.youth ? statusBadge("Youth player", "good") : ""}${d.loan ? statusBadge("Active loan") : ""}${r.injury ? statusBadge("Injured", "bad") : statusBadge("Available", "good")}${wage.value != null ? statusBadge(`${weeklyWageText(wage.value)} / week`) : ""}</div></section></aside></div>`;
    else if (state.playerTab === "stats")
        body = `<div class="grid">${goalkeeperSeasonView(d.goalkeeperSeason)}${playerDetailedSeasonView(d.detailedSeasonStats)}${detailedSeasonHistoryView(d.detailedSeasonHistory || [])}<section class="card"><header class="card-header"><h2>Official season totals by competition</h2><span class="source-legend">${statusBadge("Imported")} ${statusBadge("Atlas simulation", "blue")} ${statusBadge("Manual", "good")}</span></header>${playerSeasonStatsTable(d.seasonStats || [])}<div class="data-note">Detailed FC26 match data augments the official cumulative season totals. Imported, simulated and manual data remains separate.</div></section></div>`;
    else if (state.playerTab === "matches")
        body = `<div class="grid"><section class="card"><header class="card-header"><div><h2>Detailed matches</h2><p>Direct FC26 metrics for each linked match across the career</p></div>${d.detailedMatches?.length ? statusBadge("FC26 Detail", "good") : ""}</header>${detailedPlayerMatchesView(d.detailedMatches || [])}<div class="data-note">Goals, cards, xG/xA, passes, duels, defending and goalkeeper metrics come from the match exporter. Event minutes are not estimated.</div></section>${!d.detailedMatches?.length ? `<section class="card"><header class="card-header"><h2>Fallback: snapshot match data</h2></header>${d.performances.length ? table([{ label: "Date" }, { label: "Match" }, { label: "Competition" }, { label: "Pos.", cls: "center" }, { label: "Min.", cls: "num" }, { label: "Rating", cls: "num" }], d.performances.map((m) => `<tr><td>${dateText(m.date)}</td><td>${m.fixture_id ? matchLink(m.fixture_id, `${m.home_team_name || "?"} – ${m.away_team_name || "?"}`) : esc(m.fixture_key || "Not linked")}</td><td>${esc(m.competition_name || "–")}</td><td class="center">${positionBadge(observedPositionOf(m) ?? m.primary_position)}</td><td class="num">${num(m.minutes_played)}</td><td class="num">${ratingValue(m.rating, false)}</td></tr>`)) : '<div class="card-body muted">No match data available.</div>'}</section>` : ""}</div>`;
    else if (state.playerTab === "development") {
        const development = d.developmentHistory || d.history || [];
        body = `<div class="grid">${academyJourneyMarkup(d.academyJourney)}<section class="card"><header class="card-header"><h2>OVR and POT</h2><span>${statusBadge("Imported")} ${statusBadge("Manual", "good")}</span></header><div class="card-body">${lineChart(development, ["overall", "potential"], { decimals: 0, min: 1, max: 99, ariaLabel: "OVR and POT development" })}</div></section><section class="card"><header class="card-header"><h2>Market value development</h2><span>estimated</span></header><div class="card-body">${lineChart(development, ["market_value"], { format: "money", ariaLabel: "Estimated market value development" })}</div><div class="data-note">Manual market values use the entry's OVR/POT plus age, position and club from the nearest observed snapshot. Current-state modifiers and remaining contract duration are labelled as assumptions.</div></section><section class="card">${table([{ label: "Season / date" }, { label: "Point in time" }, { label: "Source" }, { label: "Club" }, { label: "OVR", cls: "center" }, { label: "Δ", cls: "num" }, { label: "POT", cls: "center" }, { label: "Market value", cls: "num" }, { label: "Wage", cls: "num" }], development.map((h, i) => `<tr><td><strong>${esc(h.season_label || "Season unknown")}</strong><small class="raw-hint">${dateText(h.effective_date || h.career_date)}${h.career_season_number ? ` · ${num(h.career_season_number)}. Career season` : ""}</small></td><td>${esc(h.stage_label || "Snapshot")}</td><td>${h.source === "manual" ? statusBadge("Manual", "good") : statusBadge("Imported")}</td><td>${h.team_ea_id ? clubLink(h.team_ea_id, h.team_name) : esc(h.team_name || "–")}</td><td class="center">${overallBadge(h.overall)}</td><td class="num">${i && h.overall != null && development[i - 1].overall != null ? delta(Number(h.overall) - Number(development[i - 1].overall)) : "–"}</td><td class="center">${overallBadge(h.potential)}</td><td class="num" title="${financialHint(h.financial, "market")}">${h.market_value == null ? "–" : money(h.market_value)}</td><td class="num">${h.source === "manual" ? "–" : money(h.wage)}</td></tr>`))}</section></div>`;
    }
    else if (state.playerTab === "analysis") {
        const a = d.analysis || {}, performance = a.performance || {}, quality = a.dataQuality || {};
        const scope = state.playerComparisonScope || "club";
        const mode = state.playerComparisonMode || "group";
        const comparison = a.comparisons?.[scope]?.[mode] || a.comparison || {};
        const categoryComparisons = comparison.categoryComparisons || a.categoryComparisons || [];
        const roleRows = (a.roles || []).map((row) => ({ label: row.label, score: row.score }));
        const rankText = (rank, total) => rank && total ? `#${num(rank)} of ${num(total)}` : "–";
        const comparisonTabs = `<div class="comparison-controls"><div class="page-tabs compact"><button class="${scope === "club" ? "active" : ""}" data-player-comparison-scope="club">At club</button><button class="${scope === "league" ? "active" : ""}" data-player-comparison-scope="league">League-wide</button></div><label class="comparison-mode"><span>Compare by</span><select data-player-comparison-mode><option value="group" ${mode === "group" ? "selected" : ""}>Position group</option><option value="position" ${mode === "position" ? "selected" : ""}>Exact position</option></select></label></div>`;
        const p1Text = atlasLanguage() === "en-GB"
            ? { ai: "Technical commission", metrics: "MatchStats / 90 min", coverage: "Available linked detailed matches", without: "No linked detailed FC26 matches in the selected season", contract: "Attribute percentiles by current club/league and registered position, not on-pitch output", peer: "Attribute comparison highlights", }
            : atlasLanguage() === "es-ES"
                ? { ai: "Comisión técnica", metrics: "MatchStats / 90 min", coverage: "Partidos detallados vinculados", without: "Sin partidos detallados vinculados en esta temporada", contract: "Percentiles de atributos por club/liga y posición registrada; no son rendimiento real", peer: "Diferencias de atributos", }
                : { ai: "Comissão Técnica", metrics: "MatchStats / 90 min", coverage: "Partidas detalhadas vinculadas", without: "Sem partidas detalhadas vinculadas nesta temporada", contract: "Percentis de atributos no clube/na liga e por posição cadastrada; não medem rendimento em campo", peer: "Destaques dos atributos", };
        const p1AiCard = `<section class="card pad player-p1-ai"><h2>${esc(p1Text.ai)}</h2>${playerReading()}</section>`;
        const p1DetailedStats = d.detailedSeasonStats?.available ? d.detailedSeasonStats.aggregate || {} : null;
        const p1DetailedFields = [{ label: "xG+xA / 90", key: "xg_plus_xa_per90" }, { label: "Passes-chave / 90", key: "key_passes_per90" }, { label: "Recuperações / 90", key: "possession_won_per90" }, { label: "Finalizações / 90", key: "shots_per90" }];
        const p1DetailStrip = `<section class="card pad player-p1-season"><div class="card-title-row"><div><h3 class="card-title">${esc(p1Text.metrics)}</h3><span class="chart-note">${p1DetailedStats ? `${num(d.detailedSeasonStats.matchesCovered)} ${esc(p1Text.coverage)} · ${num(p1DetailedStats.minutes_played)} min` : esc(p1Text.without)}</span></div></div><div class="player-p1-season-grid">${p1DetailedFields.map(item => `<div><span>${esc(item.label)}</span><strong>${p1DetailedStats ? num(p1DetailedStats[item.key], 2) : "–"}</strong></div>`).join("")}</div></section>`;
        const p1Comparables = Array.isArray(categoryComparisons) ? categoryComparisons : [];
        const p1Percentiles = p1Comparables.filter((item) => item.percentile != null && Number.isFinite(Number(item.percentile)) && Number(item.peer_count || 0) > 0).sort((a, b) => Number(b.percentile) - Number(a.percentile));
        const p1PeerFirst = p1Percentiles[0];
        const p1PeerLast = p1Percentiles[p1Percentiles.length - 1];
        const p1PeerHighlights = p1PeerFirst ? `<div class="player-p1-peer-insights"><strong>${esc(p1Text.peer)} · ${esc(comparison.scope_label || scope)} / ${esc(comparison.mode_label || mode)}</strong><div>${[p1PeerFirst, p1PeerLast].filter((item, index) => index === 0 || item?.label !== p1PeerFirst.label).map(item => `<span>${esc(item.label)} <b>${num(item.percentile)}%</b> <small>n=${num(item.peer_count)}</small></span>`).join("")}</div><small>${esc(p1Text.contract)}</small></div>` : "";
        body = `<div class="player-p1-layout"><section class="card pad player-analysis-radar"><div class="card-title-row"><h3 class="card-title">Attribute profile</h3><span>${esc(a.position_group_label || "Position group")}</span></div>${radarChart(a.categories || [])}</section>${p1AiCard}<section class="card pad player-p1-role"><div class="card-title-row"><h3 class="card-title">Role profile</h3><span>rule-based</span></div>${horizontalBars(roleRows, "score", "label")}</section></div>${p1DetailStrip}
          <div class="grid two-col"><section class="card pad"><h3 class="card-title">Strengths</h3><div class="analysis-trait-list">${(a.strengths || []).map((row, index) => `<div class="analysis-trait strength"><span>${index + 1}</span><div><strong>${esc(row.label)}</strong><small>${num(row.value, 1)} / 99</small></div></div>`).join("") || '<span class="muted">Not enough attributes.</span>'}</div></section><section class="card pad"><h3 class="card-title">Areas to develop</h3><div class="analysis-trait-list">${(a.developmentAreas || []).map((row, index) => `<div class="analysis-trait development"><span>${index + 1}</span><div><strong>${esc(row.label)}</strong><small>${num(row.value, 1)} / 99</small></div></div>`).join("") || '<span class="muted">Not enough attributes.</span>'}</div></section></div>
          <section class="card pad player-comparison-card"><div class="card-title-row"><div><h3 class="card-title">Position comparison</h3><span>${esc(comparison.scope_label || (scope === "club" ? "At club" : "League-wide"))} · ${esc(comparison.mode_label || "Position group")}</span></div><b>${num(comparison.peer_count)} comparison players</b></div>${comparisonTabs}<div class="grid metrics">${metric("OVR rank", rankText(comparison.overall_rank, comparison.peer_count), `among ${num(comparison.peer_count)} comparison players`, "green")}${metric("POT rank", rankText(comparison.potential_rank, comparison.peer_count), `Avg. POT ${num(comparison.average_peer_potential, 1)}`, "blue")}${metric("Physical profile", `${num(a.physical?.height)} cm · ${num(a.physical?.weight)} kg`, `Peer avg ${num(comparison.average_peer_height, 1)} cm · ${num(comparison.average_peer_weight, 1)} kg`)}${metric("Contributions per match", performance.contributions_per_game == null ? "–" : num(performance.contributions_per_game, 2), `${num(performance.goals)} goals · ${num(performance.assists)} assists`, "amber")}</div><div class="percentile-list">${categoryComparisons.map((row) => `<div class="percentile-row"><div><strong>${esc(row.label)}</strong><small>${row.percentile == null ? "Insufficient comparison data" : `better than ${num(row.percentile)} % · peer avg ${num(row.peer_average, 1)} · best ${num(row.peer_best, 1)}`}</small></div><div class="percentile-track"><i style="width:${Math.max(0, Math.min(100, Number(row.percentile) || 0))}%"></i></div><b>${row.percentile == null ? "–" : `${num(row.percentile)} %`}</b></div>`).join("") || '<span class="muted">No suitable comparison values available.</span>'}</div></section>${p1PeerHighlights}
          <div class="grid two-col"><section class="card"><header class="card-header"><h2>Performance profile</h2><span>${num(performance.appearances)} Appearances</span></header>${table([{ label: "Metric" }, { label: "Value", cls: "num" }], [`<tr><td>Goals per match</td><td class="num">${performance.goals_per_game == null ? "–" : num(performance.goals_per_game, 2)}</td></tr>`, `<tr><td>Assists per match</td><td class="num">${performance.assists_per_game == null ? "–" : num(performance.assists_per_game, 2)}</td></tr>`, `<tr><td>Contributions per match</td><td class="num"><strong>${performance.contributions_per_game == null ? "–" : num(performance.contributions_per_game, 2)}</strong></td></tr>`, `<tr><td>Average rating</td><td class="num">${ratingValue(performance.average_rating, true)}</td></tr>`, `<tr><td>Clean sheets</td><td class="num">${num(performance.clean_sheets)}</td></tr>`])}</section><section class="card pad"><h3 class="card-title">Context</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Comparison scope</strong><small>${scope === "club" ? "current club" : "current league"}</small></div><b>${esc(comparison.scope_label || "–")}</b></div><div class="list-row"><div class="list-main"><strong>Position filter</strong></div><b>${esc(comparison.mode_label || "–")}</b></div><div class="list-row"><div class="list-main"><strong>Peer group avg OVR</strong></div><b>${num(comparison.average_peer_overall, 1)}</b></div><div class="list-row"><div class="list-main"><strong>Attribute coverage</strong><small>${num(quality.available_attributes)} of ${num(quality.expected_attributes)} relevant values</small></div><b>${num(quality.coverage, 1)} %</b></div></div></section></div>
          <div class="data-note">This analysis is rule-based and uses attributes, position, height, weight, comparison data and available season statistics. League-wide comparisons use the selected snapshot.</div>`;
    }
    else if (state.playerTab === "attributes") {
        const groups = { Pace: ["acceleration", "sprint_speed", "agility", "balance"], Technique: ["ball_control", "dribbling", "finishing", "shot_power", "long_shots", "volleys", "penalties", "crossing", "free_kick_accuracy", "curve"], BuildUp: ["vision", "short_passing", "long_passing", "positioning", "reactions", "composure"], Defending: ["interceptions", "heading_accuracy", "defensive_awareness", "standing_tackle", "sliding_tackle", "aggression"], Physical: ["jumping", "stamina", "strength"], Goalkeeping: ["gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning"] };
        body = `<div class="grid attribute-groups">${Object.entries(groups).map(([name, fields]) => `<section class="card pad"><h3 class="card-title">${esc(name)}</h3><div class="attribute-list">${fields.map((f) => { const v = Number(raw[f] ?? d.growth?.raw?.[f]); return Number.isFinite(v) ? `<div class="attribute-row"><div><span>${esc(f.replaceAll("_", " "))}</span><div class="attribute-bar"><i style="width:${Math.min(100, v)}%"></i></div></div><strong>${num(v)}</strong></div>` : ""; }).join("")}</div></section>`).join("")}</div>`;
    }
    else
        body = `<div class="grid"><div class="grid two-col"><section class="card pad"><h3 class="card-title">Current contract</h3>${d.contract ? `<div class="list"><div class="list-row"><div class="list-main"><strong>Weekly wage</strong></div><b>${weeklyWageText(d.contract.wage)}</b></div><div class="list-row"><div class="list-main"><strong>Duration</strong></div><b>${num(d.contract.duration_months)} months</b></div><div class="list-row"><div class="list-main"><strong>FC26 squad role</strong><small>technical game value; Tracker makes no playing-time promise</small></div><b>${esc(contractSquadRoleText(d.contract.player_role_raw, d.contract.player_role_label || "Not recorded"))}<small class="raw-hint">Raw value ${d.contract.player_role_raw ?? "–"}</small></b></div><div class="list-row"><div class="list-main"><strong>Signing bonus</strong></div><b>${money(d.contract.raw?.signon_bonus)}</b></div></div>` : '<span class="muted">No contract in the confirmed export scope.</span>'}</section><section class="card pad"><h3 class="card-title">Loan / youth / awards</h3><div class="list">${d.loan ? `<div class="list-row"><div class="list-main"><strong>Active loan</strong><small>until ${dateText(d.loan.loan_end_date)}</small></div>${clubLink(d.loan.loan_team_ea_id, d.loan.raw?.loan_team_name)}</div>` : ""}${d.youth ? `<div class="list-row"><div class="list-main"><strong>Youth export</strong><small>${num(d.youth.raw?.months_in_squad)} months in squad</small></div>${statusBadge(`Tier ${d.youth.raw?.player_tier || "–"}`)}</div>` : ""}${d.awards.map((a) => `<div class="list-row"><div class="list-main"><strong>Award ${esc(a.award_type_id)}</strong><small>Season ${esc(a.season)}</small></div><b>${num(a.count)}×</b></div>`).join("") || (!d.loan && !d.youth ? '<span class="muted">No further records.</span>' : "")}</div></section></div>${playerCareerPathView(d.careerPath || {})}</div>`;
    if (state.playerTab === "overview") {
        const position = d.positionEvidence || {}, observed = position.observed || [];
        const observedText = observed.length ? observed.map((item) => `${positionBadge(item.position)} ${num(item.matches)} jogos · ${num(item.minutes)} min`).join(" · ") : "N/D — nenhuma posição observada confiável";
        const recorded = d.performances?.find((row) => row.fixture_id && row.minutes_played > 0);
        const detailed = d.detailedMatches?.find((match) => match.fixtureId && match.stats?.minutes_played > 0);
        const useDetail = detailed && (!recorded || detailed.date > recorded.date || detailed.fixtureId === recorded.fixture_id
            || (detailed.date === recorded.date && detailed.postSnapshot));
        const recent = useDetail ? {
            fixtureId: detailed.fixtureId, date: detailed.date, label: detailedPlayerMatchLabel(detailed),
            minutes: detailed.stats.minutes_played, rating: detailed.stats.game_rating,
            position: observedPositionOf(d.performances?.find((row) => row.fixture_id === detailed.fixtureId)),
        } : recorded ? {
            fixtureId: recorded.fixture_id, date: recorded.date,
            label: [recorded.home_team_name, recorded.away_team_name].filter(Boolean).join(" × ") || dateText(recorded.date),
            minutes: recorded.minutes_played, rating: recorded.rating, position: observedPositionOf(recorded),
        } : null;
        const appearance = recent ? `<section class="card pad"><h3 class="card-title">${esc(tr("lastAppearance"))}</h3>
            ${matchLink(recent.fixtureId, recent.label)}
            <span class="chip">${esc(dateText(recent.date))}</span>
            ${useDetail && detailed.partialRecovery ? partialPlayerMatchBadge() : ""}${useDetail ? inferredRatingBadge(detailed.stats) : ""}
            <div class="grid three-col">${metric(tr("minutesPlayed"), num(recent.minutes), "")}${metric(tr("matchRating"), num(recent.rating, 1), "")}${metric(tr("matchPosition"), esc(recent.position || "N/D"), "")}</div></section>` : "";
        body = `${appearance}<section class="card pad"><h3 class="card-title">Posição cadastrada e observada</h3><p>${positionBadge(position.registered || p.primary_position)} cadastrada · ${observedText}</p><p class="data-note">A posição observada vem do histórico de atuações do snapshot selecionado; minutos por fase da partida não foram registrados.</p></section>${body}`;
    }
    if (reviewNotice)
        body = `<p class="data-note" role="status">${esc(reviewNotice)}</p>${body}`;
    const activeKit = d.teamIdentity?.kits?.find((k) => Number(k.kitType) === (String(p.primary_position).toUpperCase() === "GK" ? 2 : 0));
    content.innerHTML = `<div class="content-inner">${pageHead(p.display_name || tr("playerOverview"), dateText(d.snapshot.career_date), d.roster?.player_ea_id
        ? `<button class="button" data-route="player-comparison" data-compare-player="${rawId(p.ea_player_id)}">${tr("menuComparePlayers")}</button>` : "")}<section class="card profile-hero media-profile-hero player-profile-banner" ${identityStyle(d.teamIdentity)}><div class="profile-media-stage"><div class="profile-kit-display">${activeKit ? kitCard(activeKit) : ""}</div><div class="profile-portrait-display">${playerPortrait(d.media, p.display_name, "player-portrait-large")}</div></div><div class="profile-copy"><div class="profile-club-line">${d.teamIdentity ? identityLogo(d.teamIdentity, p.team_name, "profile-club-logo") : ""}${p.team_ea_id ? clubLink(p.team_ea_id, p.team_name) : "Free agent"}</div><h1>${esc(p.display_name)}</h1><div class="profile-ea-id">EA ID ${num(p.ea_player_id)}</div><div class="profile-badges">${p.is_captain ? statusBadge("Captain", "blue") : ""}${positionBadge(p.primary_position)}${overallBadge(p.overall)}${overallBadge(p.potential)}${d.nationality ? nationalityFlag(d.nationality) : ""}<span class="chip player-age-chip"><b>Age</b>&nbsp; ${p.age == null ? "–" : `${num(p.age)} years`}</span><span class="chip" title="Estimated by Project Atlas Tracker"><b>Market value</b>&nbsp; ${money(market.value)}</span><span class="chip" title="${esc(wage.label || "Tracker wage estimate")} · ${money(wage.annual)} per year"><b>Wage/week</b>&nbsp; ${weeklyWageText(wage.value)}</span><span class="chip">${num(p.height)} cm</span><span class="chip">${num(p.weight)} kg</span>${d.youth ? statusBadge("Youth", "good") : ""}</div><div class="profile-hero-stats"><div><span>Appearances</span><strong>${num(knownAppearances)}</strong></div><div><span>Goals</span><strong>${num(d.totals.goals)}</strong></div><div><span>Assists</span><strong>${num(d.totals.assists)}</strong></div><div><span>Avg rating</span><strong>${ratingValue(d.totals.average_rating, true)}</strong></div></div></div><div class="profile-number" aria-label="Shirt number ${r.jersey_number ? num(r.jersey_number) : "not assigned"}">${r.jersey_number ? num(r.jersey_number) : "–"}</div></section><div class="tabbar" style="margin-top:14px">${tabs.map((t) => `<button data-player-tab="${t}" class="${state.playerTab === t ? "active" : ""}">${tabLabels[t]}</button>`).join("")}</div>${body}</div>`;
}
function clubLeagueTable(data, currentTeamId, aliases = new Map()) {
    const items = data?.items || [];
    if (!items.length)
        return emptyState("No Atlas league table", "This league is either simulated in greater depth by EA or the Atlas season has not started yet.");
    const rows = items.map((row) => { const displayName = aliases.get(Number(row.team_ea_id)) || row.team_name, partial = !!row.aggregate_only, isFc = row.source === "fc_aggregate"; return `<tr class="${Number(row.team_ea_id) === Number(currentTeamId) ? "current-team" : ""}"><td class="center"><strong>${num(row.position)}</strong></td><td><span class="inline-identity">${identityLogo(row.identity, displayName, "table-club-logo")}${row.team_ea_id ? clubLink(row.team_ea_id, displayName) : esc(displayName || "–")}</span></td><td class="num">${num(row.matches_played)}</td><td class="num">${partial ? "–" : num(row.wins)}</td><td class="num">${partial ? "–" : num(row.draws)}</td><td class="num">${partial ? "–" : num(row.losses)}</td><td class="num">${partial ? "–" : `${num(row.goals_for)}:${num(row.goals_against)}`}</td><td class="num">${partial ? "–" : `${Number(row.goal_difference) > 0 ? "+" : ""}${num(row.goal_difference)}`}</td><td class="num"><strong>${num(row.points)}</strong></td><td>${statusBadge(isFc ? "FC26 table" : (row.source_label || "Atlas simulation"), isFc ? "good" : "blue")}</td></tr>`; });
    const calendar = data.calendar || {};
    const splitTable = (title, splitItems) => {
        if (!splitItems?.length)
            return "";
        const splitRows = splitItems.map((row) => { const displayName = aliases.get(Number(row.team_ea_id)) || row.team_name; return `<tr class="${Number(row.team_ea_id) === Number(currentTeamId) ? "current-team" : ""}"><td class="center"><strong>${num(row.position)}</strong></td><td><span class="inline-identity">${identityLogo(row.identity, displayName, "table-club-logo")}${row.team_ea_id ? clubLink(row.team_ea_id, displayName) : esc(displayName || "–")}</span></td><td class="num">${num(row.matches_played)}</td><td class="num">${num(row.wins)}</td><td class="num">${num(row.draws)}</td><td class="num">${num(row.losses)}</td><td class="num">${num(row.goals_for)}:${num(row.goals_against)}</td><td class="num">${Number(row.goal_difference) > 0 ? "+" : ""}${num(row.goal_difference)}</td><td class="num"><strong>${num(row.points)}</strong></td></tr>`; }).join("");
        return `<details class="league-split-table"><summary>${esc(title)}</summary>${table([{ label: "#", cls: "center" }, { label: "Club" }, { label: "P", cls: "num" }, { label: "W", cls: "num" }, { label: "D", cls: "num" }, { label: "L", cls: "num" }, { label: "Goals", cls: "num" }, { label: "GD", cls: "num" }, { label: "Pts", cls: "num" }], splitRows)}</details>`;
    };
    const splitTables = splitTable("Home table", data.homeItems || []) + splitTable("Away table", data.awayItems || []);
    return `<section class="card club-league-table"><header class="card-header"><div><h2>${esc(data.leagueName || "League table")}</h2><span>${calendar.lastUpdateDate ? `As of ${dateText(calendar.lastUpdateDate)} · ` : ""}${num(calendar.completedRounds)} of ${num(calendar.totalRounds)} rounds</span></div>${statusBadge(data.modelId || "Atlas World Simulation", "blue")}</header>${table([{ label: "#", cls: "center" }, { label: "Club" }, { label: "P", cls: "num" }, { label: "W", cls: "num" }, { label: "D", cls: "num" }, { label: "L", cls: "num" }, { label: "Goals", cls: "num" }, { label: "GD", cls: "num" }, { label: "Pts", cls: "num" }, { label: "Source" }], rows)}${splitTables}<div class="data-note">${esc(data.notice || "")}</div></section>`;
}
async function renderClub(isCurrent) {
    const [d, clubNames] = await Promise.all([
        api(`/api/snapshots/${state.snapshotId}/clubs/${Number(state.routeData.id)}`),
        api(`/api/careers/${state.careerId}/club-names`),
    ]);
    if (!isCurrent())
        return;
    const t = d.team || {}, l = d.leagueState || {}, identity = d.identity || {};
    const managedClub = t.ea_team_id === d.snapshot?.managed_team_ea_id;
    const weeklyWageText = managedClub ? money : moneyFull;
    const aliases = new Map((clubNames.items || []).map((item) => [Number(item.eaTeamId), String(item.displayName)]));
    const clubNameOverride = (clubNames.items || []).find((item) => Number(item.eaTeamId) === Number(t.ea_team_id));
    const displayName = clubNameOverride?.displayName || t.team_name;
    t.team_name = displayName;
    const stadium = identity.stadiums?.[0], stadiumWithImage = identity.stadiums?.find((item) => item.variants?.length), stadiumImage = stadiumWithImage?.variants?.[0];
    const activeTab = state.clubTab || "overview";
    const tabs = [
        ["overview", "Overview"], ["squad", "Squad"], ["matches", "Matches"], ["competitions", "Competitions"],
        ["league", "League & development"], ["media", "Media & name"],
    ];
    const scorer = `<section class="card"><header class="card-header"><h2>Scorer</h2></header><div class="card-body list">${(d.leaders || []).map((p) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.player_ea_id, p.display_name)}<small>${num(p.appearances)} appearances · ${esc(p.source === "hybrid" ? "Snapshot + Atlas league" : p.source === "simulated" ? "Atlas simulation" : "Snapshot")}</small></div><div class="list-value"><strong>${num(p.goals)} G</strong><small>${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No scoring data.</span>'}</div></section>`;
    const competitions = `<section class="card pad"><h3 class="card-title">Competitions</h3><div class="list">${(d.competitions || []).map((c) => `<div class="list-row">${identityLogo(c.identity, c.competition_name, "inline-logo")}<div class="list-main">${c.competition_object_id ? competitionLink(c.competition_object_id, c.competition_name) : esc(c.competition_name || "–")}<small>${num(c.completed)} of ${num(c.matches)} completed${c.source_label ? ` · ${esc(c.source_label)}` : ""}</small></div></div>`).join("") || '<span class="muted">No competitions.</span>'}</div></section>`;
    const squad = `<section class="card"><header class="card-header"><h2>Squad</h2><span>${num(d.squad?.length)} players</span></header>${table([{ label: "#", cls: "center" }, { label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "POT", cls: "center" }, { label: "Market value", cls: "num" }, { label: "Wage", cls: "num" }, { label: "Contract" }], (d.squad || []).map((p) => `<tr><td class="center">${num(p.jersey_number)}</td><td><div class="player-line">${playerPortrait(p.media, p.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(p.ea_player_id, p.display_name)}</div></div></td><td class="center" data-sort="${p.age ?? 999}">${p.age == null ? "–" : num(p.age)}</td><td class="center" data-sort="${positionOrder(p.primary_position, p.raw?.primary_position_id || p.primary_position_id)}">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td class="num" title="${financialHint(p.financial, "market")}">${money(p.market_value)}</td><td class="num" title="${financialHint(p.financial, "wage")}">${weeklyWageText(p.weekly_wage)}</td><td>${esc(p.contract_valid_until || "–")}</td></tr>`))}</section>`;
    const matches = `<section class="card"><header class="card-header"><h2>Matches</h2><span>${num(d.matches?.length)} in snapshot</span></header>${renderMatchRows((d.matches || []).slice().reverse())}</section>`;
    const leagueHistory = `<div class="grid two-col"><section class="card pad"><h3 class="card-title">Club development</h3>${lineChart(d.history || [], ["overall", "attack"])}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">League path</h3><span>${num((d.leagueHistory || []).length)} seasons</span></div>${leaguePositionChart(d.leagueHistory || [])}${(d.leagueHistory || []).length ? `<div class="compact-history-list league-season-results">${d.leagueHistory.map((h) => `<div><strong>${esc(h.season_label)}</strong><span>${esc(h.league_name)}</span><b>${esc(h.position_display || "–")}</b>${h.movement === "promotion" ? statusBadge("Promotion", "good") : h.movement === "relegation" ? statusBadge("Relegation", "bad") : h.movement === "same" ? statusBadge("same league") : statusBadge(h.movement === "first" ? "Start" : "unknown")}${statusBadge(h.source_label, h.source === "manual" ? "good" : "")}</div>`).join("")}</div>` : ""}</section></div>${clubLeagueTable(d.leagueTable || {}, Number(t.ea_team_id), aliases)}`;
    const mediaAndName = `${(identity.kits?.length || identity.stadiums?.length || t.stadium_capacity) ? `<div class="grid two-col"><section class="card pad"><h3 class="card-title">Kits</h3><div class="kit-grid">${(identity.kits || []).map(kitCard).join("") || '<span class="muted">No kits found.</span>'}</div></section><section class="card pad"><h3 class="card-title">Stadium</h3>${identity.stadiums?.length ? identity.stadiums.map((item) => `<div class="stadium-block"><div class="card-title-row"><strong>${esc(item.name)}</strong>${statusBadge(item.stadiumTypeLabel || "Unknown type", item.stadiumType === "authentic" ? "good" : "blue")}</div><div class="stadium-facts"><span>Capacity <b>${t.stadium_capacity == null ? "–" : num(t.stadium_capacity)}</b></span><span>Stadium ID <b>${num(item.stadiumId)}</b></span></div><small>Capacity comes from the selected club snapshot.</small><div class="stadium-gallery">${item.variants?.length ? item.variants.map((v) => `<figure><img src="${esc(v.url)}" alt="${esc(item.name)}" loading="lazy"><figcaption>Variant ${esc(v.variant || "–")}</figcaption></figure>`).join("") : '<span class="muted">No stadium images imported yet.</span>'}</div></div>`).join("") : '<span class="muted">No stadium assigned.</span>'}</section></div>` : ""}<section class="card pad"><div class="card-title-row"><h3 class="card-title">Club name in Tracker</h3>${clubNameOverride?.overridden ? statusBadge("Manually adjusted", "good") : statusBadge("Snapshot")}</div><p>${esc(displayName)}</p><small>Snapshot name: ${esc(t.team_name_original || clubNameOverride?.originalName || t.team_name)}</small>${clubNameOverride?.note ? `<p>${esc(clubNameOverride.note)}</p>` : ""}</section>`;
    let body = "";
    if (activeTab === "overview")
        body = `<div class="grid metrics club-metrics">${metric("Squad", num(d.summary.squad_count), "players")}${metric("Avg. OVR", num(d.summary.average_overall, 1), "squad strength", "green")}${metric("Avg. POT", num(d.summary.average_potential, 1), "squad potential", "blue")}${metric("Squad value", money(t.club_worth), "club value")}${metric("Wages", weeklyWageText(d.summary.wage_total), "per week", "amber")}${metric("Stadium capacity", t.stadium_capacity == null ? "–" : num(t.stadium_capacity), stadium?.name || "snapshot value")}</div><div class="grid two-col">${scorer}${competitions}</div>`;
    else if (activeTab === "squad")
        body = squad;
    else if (activeTab === "matches")
        body = matches;
    else if (activeTab === "competitions")
        body = competitions;
    else if (activeTab === "league")
        body = leagueHistory;
    else
        body = mediaAndName;
    content.innerHTML = `<div class="content-inner wide">${pageHead(displayName, `EA Team ID ${num(t.ea_team_id)} · ${esc(t.league_name || "")}`)}<section class="card hero club-profile-hero" style="--club-primary:${esc(identity.colors?.[0] || '#123653')};--club-secondary:${esc(identity.colors?.[1] || '#0b1929')};--club-accent:${esc(identity.colors?.[2] || identity.colors?.[1] || '#20df83')};${stadiumImage ? `background-image:linear-gradient(90deg,rgba(4,12,22,.94),rgba(4,12,22,.65)),url('${esc(stadiumImage.url)}')` : ''}"><div class="hero-content">${identityLogo(identity, displayName, "hero-club-logo")}<div class="hero-copy"><p>CLUB PROFILE</p><h1>${esc(displayName)}</h1><p>${esc(t.league_name || "League unavailable")} · Table position ${l.current_table_position ? `#${num(l.current_table_position)}` : "–"}${l.position_source_label ? ` · ${esc(l.position_source_label)}` : ""}</p><div class="hero-meta"><span class="chip accent">OVR ${num(t.overall)}</span><span class="chip">ATT ${num(t.attack)}</span><span class="chip">MID ${num(t.midfield)}</span><span class="chip">DEF ${num(t.defence)}</span></div></div></div></section><div class="tabbar club-profile-tabs">${tabs.map(([id, label]) => `<button data-club-tab="${id}" class="${activeTab === id ? "active" : ""}">${label}</button>`).join("")}</div>${body}</div>`;
}
function comparisonLabels() {
    const languages = {
        "pt-BR": {
            filter: "Posição cadastrada", all: "Todas", first: "Jogador 1", second: "Jogador 2", choose: "Selecione",
            action: "Comparar", prompt: "Escolha dois jogadores do elenco para comparar o mesmo período.",
            duplicate: "Selecione dois jogadores diferentes.", empty: "Sem atuações registradas neste período.",
            ratedGames: "Jogos com nota", rating: "Nota média", games: "jogos", minutes: "min",
            production: "Produção por 90 minutos", noCommon: "Sem posição observada em comum neste período.",
            coverage: "Taxas disponíveis com amostra pequena sinalizada.",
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
            coverage: "Available rates retain small-sample warnings.",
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
            coverage: "Tasas disponibles con aviso de muestra pequeña.",
            metric: "Métrica", appearances: "Actuaciones registradas", match: "Partido", date: "Fecha",
            goals_derived: "Goles", assists: "Asistencias", npk_expected_goals: "NPK-xG", expected_assists: "xA",
            tackles: "Entradas", interceptions: "Intercepciones", saves: "Paradas", goals_conceded: "Goles encajados",
        },
    };
    return languages[atlasLanguage()] || languages["pt-BR"];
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
            recent: "Posição cadastrada no corte", sources: "Minutos e notas priorizam o MatchStats vinculado. As atuações mostram também os valores do histórico da carreira quando diferem, ou usam o histórico quando falta o valor no MatchStats.",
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
            recent: "Registered position at cutoff", sources: "Minutes and ratings prioritize linked MatchStats. Appearances also show career record values when they differ, or use the career record when a MatchStats value is missing.",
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
            recent: "Posición registrada en el corte", sources: "Los minutos y las notas priorizan el MatchStats vinculado. Las actuaciones también muestran los valores del historial de carrera cuando difieren, o usan el historial cuando falta el valor en MatchStats.",
            shots: "Remates", shots_on_target: "Remates a puerta", key_passes: "Pases clave", possession_won: "Posesión recuperada",
        },
    };
    return copy[atlasLanguage()] || copy["pt-BR"];
}
function comparisonMonth(month) {
    return month ? new Intl.DateTimeFormat(atlasLanguage(), { month: "long", year: "numeric", timeZone: "UTC" })
        .format(new Date(`${month}-01T00:00:00Z`)) : tr("fullSeason");
}
const comparisonVocabulary = {
    currentAttributes: ["Atributos registrados no corte", "Attributes recorded at cutoff", "Atributos registrados en el corte"],
    currentAttributeHelp: ["Atributos ausentes ou inválidos no corte ficam sem registro.", "Attributes missing or invalid at cutoff remain unrecorded.", "Los atributos ausentes o inválidos en el corte quedan sin registro."],
    unconfirmedAttributes: ["Origem dos atributos não confirmada neste corte.", "Attribute source is unconfirmed at this cutoff.", "Origen de los atributos sin confirmar en este corte."],
    growthReference: ["Referência de crescimento", "Growth reference", "Referencia de crecimiento"],
    growthReferenceHelp: ["Referência importada separada dos valores atuais. Não é usada para calcular evolução ou preencher atributos ausentes.", "Imported reference kept separate from current values. It is not used to calculate development or fill missing attributes.", "Referencia importada separada de los valores actuales. No se usa para calcular evolución ni completar atributos ausentes."],
    growthBaselineUnknown: ["Data-base não informada", "Baseline date not recorded", "Fecha de referencia no registrada"],
    growthBaseline: ["Data-base", "Baseline date", "Fecha de referencia"],
    recordedAtCutoff: ["Registro no corte", "Recorded at cutoff", "Registro en el corte"],
    total: ["Total", "Total", "Total"], per90: ["Por 90 minutos", "Per 90 minutes", "Por 90 minutos"],
    mode: ["Exibição", "Display", "Vista"], general: ["Resumo geral do período", "Whole-period summary", "Resumen general del periodo"],
    filtered: ["Atuações filtradas", "Filtered appearances", "Actuaciones filtradas"], profile: ["Perfil no corte", "Profile at cutoff", "Perfil en el corte"],
    regularity: ["Regularidade das notas", "Rating consistency", "Regularidad de notas"],
    coverage: ["Cobertura completa e fontes", "Full coverage and sources", "Cobertura completa y fuentes"],
    small: ["Amostra pequena", "Small sample", "Muestra pequeña"], missing: ["Sem registro", "Not recorded", "Sin registro"],
    missing_components: ["Componentes ausentes", "Missing components", "Componentes ausentes"],
    missing_minutes: ["Sem minutos no mesmo MatchStats", "No minutes in the same MatchStats", "Sin minutos en el mismo MatchStats"],
    zero_denominator: ["Denominador zero", "Zero denominator", "Denominador cero"],
    relative: ["Diferença relativa", "Relative difference", "Diferencia relativa"],
    neutral: ["Diferenças: jogador 1 − jogador 2. Sinal positivo não indica superioridade.", "Differences: player 1 − player 2. A positive sign does not indicate superiority.", "Diferencias: jugador 1 − jugador 2. Un signo positivo no indica superioridad."],
    sample: ["Taxas usam somente minutos do mesmo MatchStats; menos de 5 jogos ou 450 minutos sinaliza amostra pequena.", "Rates use minutes from the same MatchStats; fewer than 5 games or 450 minutes means a small sample.", "Las tasas usan minutos del mismo MatchStats; menos de 5 partidos o 450 minutos indica muestra pequeña."],
    positionNote: ["Posição observada identifica a atuação inteira; não comprova permanência na posição e não divide estatísticas entre posições.", "Observed position identifies the whole appearance; it does not prove time in position or split statistics between positions.", "La posición observada identifica la actuación completa; no demuestra permanencia ni divide estadísticas entre posiciones."],
    filtersNote: ["Mês e competição definem o resumo geral. Posição, utilização e divisão restringem as atuações filtradas.", "Month and competition define the whole-period summary. Position, usage and division restrict filtered appearances.", "Mes y competición definen el resumen general. Posición, utilización y división restringen las actuaciones filtradas."],
    unavailable: ["Indisponível nas fontes atuais", "Unavailable in current sources", "No disponible en las fuentes actuales"],
    limitations: ["PlayStyles, PlayStyles+, funções/familiaridade tática, distâncias e finalizações sem pênalti não estão comprovados nas fontes atuais. Finalizações sem bola parada não substituem finalizações sem pênalti.", "PlayStyles, PlayStyles+, tactical roles/familiarity, distances and non-penalty shot attempts are not supported by current sources. Non-set-piece shots are not non-penalty shots.", "PlayStyles, PlayStyles+, funciones/familiaridad táctica, distancias y remates sin penalti no están acreditados en las fuentes actuales. Los remates sin balón parado no sustituyen remates sin penalti."],
    utilization: ["Utilização", "Usage", "Utilización"], starter: ["Titular", "Starter", "Titular"], substitute: ["Reserva utilizado", "Used substitute", "Suplente utilizado"],
    opponentDivision: ["Divisão do adversário", "Opponent division", "División del rival"], higher: ["Divisão superior", "Higher division", "División superior"], same: ["Mesma divisão", "Same division", "Misma división"], lower: ["Divisão inferior", "Lower division", "División inferior"],
    unknown: ["Sem classificação", "Unclassified", "Sin clasificación"], attack: ["Ataque e criação", "Attack and creation", "Ataque y creación"], passing: ["Passes", "Passing", "Pases"], possession: ["Condução e posse", "Dribbling and possession", "Conducción y posesión"], defending: ["Defesa e duelos", "Defending and duels", "Defensa y duelos"], discipline: ["Disciplina", "Discipline", "Disciplina"], goalkeeping: ["Goleiros", "Goalkeeping", "Porteros"], derived: ["Indicadores derivados", "Derived indicators", "Indicadores derivados"],
    registeredPositions: ["Posições cadastradas", "Registered positions", "Posiciones registradas"],
    financeUnavailable: ["Estado do modelo indisponível neste corte", "Model state unavailable at this cutoff", "Estado del modelo no disponible en este corte"],
    age: ["Idade", "Age", "Edad"], height: ["Altura (cm)", "Height (cm)", "Altura (cm)"], weight: ["Peso (kg)", "Weight (kg)", "Peso (kg)"], preferredFoot: ["Pé dominante", "Preferred foot", "Pie dominante"], weakFoot: ["Perna ruim", "Weak foot", "Pierna mala"], skillMoves: ["Estrelas de drible", "Skill moves", "Filigranas"],
    right: ["Direito", "Right", "Derecho"], left: ["Esquerdo", "Left", "Izquierdo"], contract: ["Vencimento do contrato", "Contract expiry", "Vencimiento del contrato"], market: ["Valor de mercado", "Market value", "Valor de mercado"], wage: ["Salário semanal", "Weekly wage", "Salario semanal"], estimate: ["Estimativa Atlas", "Atlas estimate", "Estimación Atlas"], observed: ["Contrato importado", "Imported contract", "Contrato importado"], evolution: ["Evolução de GER/POT", "OVR/POT development", "Evolución de GRL/POT"], insufficientHistory: ["Histórico insuficiente para evolução", "Insufficient development history", "Historial insuficiente para evolución"], attributes: ["Atributos individuais", "Individual attributes", "Atributos individuales"], pace: ["Velocidade", "Pace", "Ritmo"], shooting: ["Finalização", "Shooting", "Tiro"], dribbling: ["Condução", "Dribbling", "Regate"], physical: ["Físico", "Physical", "Físico"],
    games: ["Atuações", "Appearances", "Actuaciones"], minutes: ["Minutos", "Minutes", "Minutos"], ratedGames: ["Jogos com nota", "Rated matches", "Partidos con nota"], meanMinutes: ["Minutos por atuação", "Minutes per appearance", "Minutos por actuación"], meanRating: ["Nota média", "Average rating", "Nota media"], medianRating: ["Mediana", "Median", "Mediana"], ratingStdDev: ["Desvio-padrão populacional", "Population standard deviation", "Desviación estándar poblacional"], bestRating: ["Melhor nota", "Best rating", "Mejor nota"], worstRating: ["Pior nota", "Worst rating", "Peor nota"], ratingAtLeast7: ["Notas ≥ 7,0", "Ratings ≥ 7.0", "Notas ≥ 7,0"], ratingAtLeast8: ["Notas ≥ 8,0", "Ratings ≥ 8.0", "Notas ≥ 8,0"], ratingAtLeast9: ["Notas ≥ 9,0", "Ratings ≥ 9.0", "Notas ≥ 9,0"], ratingBelow65: ["Notas < 6,5", "Ratings < 6.5", "Notas < 6,5"],
    goals_derived: ["Gols", "Goals", "Goles"], npk_goals: ["Gols sem pênalti", "Non-penalty goals", "Goles sin penalti"], assists: ["Assistências", "Assists", "Asistencias"], npk_expected_goals: ["NPK-xG", "NPK-xG", "NPK-xG"], expected_assists: ["xA", "xA", "xA"], shots: ["Finalizações", "Shots", "Remates"], shots_on_target: ["Finalizações no alvo", "Shots on target", "Remates a puerta"], key_passes: ["Passes decisivos", "Key passes", "Pases clave"],
    passes: ["Passes tentados", "Pass attempts", "Pases intentados"], passes_completed: ["Passes completos", "Completed passes", "Pases completados"], passes_incomplete_derived: ["Passes incompletos", "Incomplete passes", "Pases incompletos"], passes_under_pressure: ["Passes sob pressão", "Passes under pressure", "Pases bajo presión"], passes_completed_under_pressure: ["Passes completos sob pressão", "Completed passes under pressure", "Pases completados bajo presión"], crosses_attempted: ["Cruzamentos tentados", "Cross attempts", "Centros intentados"], crosses_delivered: ["Cruzamentos completos", "Completed crosses", "Centros completados"],
    dribbles: ["Dribles tentados", "Dribble attempts", "Regates intentados"], dribbles_completed: ["Dribles completos", "Completed dribbles", "Regates completados"], possession_lost: ["Perdas de posse", "Possession lost", "Pérdidas de posesión"], possession_won: ["Recuperações de posse", "Possession won", "Recuperaciones de posesión"], tackles: ["Desarmes", "Tackles", "Entradas"], interceptions: ["Interceptações", "Interceptions", "Intercepciones"], blocks: ["Bloqueios", "Blocks", "Bloqueos"], clearances: ["Cortes", "Clearances", "Despejes"],
    offense_duels_attempted: ["Duelos ofensivos tentados", "Offensive duels attempted", "Duelos ofensivos intentados"], offense_duels_won: ["Duelos ofensivos vencidos", "Offensive duels won", "Duelos ofensivos ganados"], defense_duels_attempted: ["Duelos defensivos tentados", "Defensive duels attempted", "Duelos defensivos intentados"], defense_duels_won: ["Duelos defensivos vencidos", "Defensive duels won", "Duelos defensivos ganados"], aerial_duels_attempted: ["Duelos aéreos tentados", "Aerial duels attempted", "Duelos aéreos intentados"], aerial_duels_won: ["Duelos aéreos vencidos", "Aerial duels won", "Duelos aéreos ganados"],
    fouls_committed: ["Faltas cometidas", "Fouls committed", "Faltas cometidas"], fouls_won: ["Faltas sofridas", "Fouls won", "Faltas recibidas"], yellow_card_events: ["Cartões amarelos", "Yellow cards", "Tarjetas amarillas"], red_dismissals: ["Expulsões", "Red cards", "Expulsiones"], saves: ["Defesas", "Saves", "Paradas"], goals_conceded: ["Gols sofridos", "Goals conceded", "Goles encajados"], penalty_saves: ["Defesas de pênaltis", "Penalty saves", "Penaltis parados"], dives_at_feet: ["Saídas aos pés", "Dives at feet", "Salidas a los pies"], saving_crosses: ["Intervenções em cruzamentos", "Cross interventions", "Intervenciones en centros"],
    shot_accuracy: ["Finalizações no alvo (%)", "Shots on target (%)", "Remates a puerta (%)"], pass_accuracy: ["Precisão geral de passe", "Overall pass accuracy", "Precisión general de pase"], pressure_pass_accuracy: ["Precisão de passe sob pressão", "Pass accuracy under pressure", "Precisión de pase bajo presión"], cross_accuracy: ["Acerto de cruzamentos", "Cross accuracy", "Precisión de centros"], dribble_success: ["Acerto de dribles", "Dribble success", "Éxito de regates"], offense_duel_success: ["Duelos ofensivos vencidos (%)", "Offensive duels won (%)", "Duelos ofensivos ganados (%)"], defense_duel_success: ["Duelos defensivos vencidos (%)", "Defensive duels won (%)", "Duelos defensivos ganados (%)"], aerial_duel_success: ["Duelos aéreos vencidos (%)", "Aerial duels won (%)", "Duelos aéreos ganados (%)"], save_success: ["Aproveitamento de defesas", "Save success", "Porcentaje de paradas"],
    goal_involvements: ["Gols + assistências", "Goals + assists", "Goles + asistencias"], npkxg_plus_xa: ["NPK-xG + xA", "NPK-xG + xA", "NPK-xG + xA"], finishing_balance: ["Gols sem pênalti − NPK-xG", "Non-penalty goals − NPK-xG", "Goles sin penalti − NPK-xG"], assist_balance: ["Assistências − xA", "Assists − xA", "Asistencias − xA"], goal_conversion: ["Conversão de finalizações em gols", "Shot-to-goal conversion", "Conversión de remates en goles"], xa_per_key_pass: ["xA por passe decisivo", "xA per key pass", "xA por pase clave"], minutes_per_goal: ["Minutos por gol", "Minutes per goal", "Minutos por gol"], minutes_per_assist: ["Minutos por assistência", "Minutes per assist", "Minutos por asistencia"], minutes_per_involvement: ["Minutos por participação em gol", "Minutes per goal involvement", "Minutos por participación en gol"], pressure_accuracy_gap: ["Precisão sob pressão − geral", "Under-pressure − overall accuracy", "Precisión bajo presión − general"], minutes_played: ["Minutos no MatchStats", "MatchStats minutes", "Minutos en MatchStats"],
};
function comparisonWord(key) {
    const index = atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0;
    return comparisonVocabulary[key]?.[index] || key;
}
function comparisonSigned(value, suffix = "") {
    return value == null ? "–" : `${value > 0 ? "+" : ""}${num(value, 2)}${suffix}`;
}
function comparisonResults(result, competitionName, mode = "per90") {
    const labels = comparisonLabels(), copy = comparisonCopy(), word = comparisonWord;
    const players = result.players;
    const overallLabel = atlasLanguage() === "pt-BR" ? "GER" : atlasLanguage() === "es-ES" ? "GRL" : "OVR";
    const plainTable = (headings, rows) => table(headings.map(label => ({ label, sortable: false })), rows, "comparison-table");
    const namedColumns = [labels.metric, ...players.map(p => p.display_name || String(p.player_ea_id))];
    const summaryRows = ["games", "minutes", "ratedGames", "meanRating", "meanMinutes"];
    const summary = (filtered) => `<section class="card pad comparison-summary"><h2>${word(filtered ? "filtered" : "general")}</h2>
        ${plainTable(namedColumns, summaryRows.map(key => `<tr><th scope="row">${word(key)}</th>${players.map(p => {
        const sample = filtered ? p.filteredSummary : p.generalSummary;
        const value = key === "minutes" ? appearanceNumber(sample?.[key]) : num(sample?.[key], key.startsWith("mean") ? 2 : 0);
        return `<td>${value}${key === "meanMinutes" ? `<small class="table-subline">n = ${num(sample?.minutesGames)}</small>` : ""}</td>`;
    }).join("")}</tr>`))}</section>`;
    const header = `<section class="card pad comparison-heading"><h2>${esc(comparisonMonth(result.month))}</h2><p>${esc(competitionName)} · ${dateText(result.careerDate)}</p>
        <div class="comparison-facts"><span>${copy.fixtures} <b>${num(result.fixtureCount)}</b></span><span>${copy.gamesTogether} <b>${num(result.sharedFixtures.length)}</b></span>
        <span>${word("filtered")} · ${copy.gamesTogether} <b>${num(result.sharedFilteredFixtures?.length)}</b></span></div>
        <div class="grid two-col">${players.map(p => `<div class="comparison-player-heading"><h3>${playerLink(p.player_ea_id, p.display_name)}</h3><p>${esc(pos(p.registered_position))} · ${positionFamilyText(p.positionFamily)} · ${num(p.overall)} ${overallLabel} · ${num(p.potential)} POT</p>
            <p>${num(p.filteredSummary?.games)} ${labels.games} · ${appearanceNumber(p.filteredSummary?.minutes)} min · ${num(p.filteredSummary?.detailGames)} MatchStats (${appearanceNumber(p.filteredSummary?.detailMinutes)} min)</p></div>`).join("")}</div>
        <p class="data-note">${word("filtersNote")}</p><p class="data-note">${esc(copy.sources)}</p></section>`;
    const profileRows = [
        ...["age", "height", "weight", "weakFoot", "skillMoves"].map(key => [word(key), (p) => num(p.profile?.[key])]),
        [word("preferredFoot"), p => p.profile?.preferredFoot === 1 ? word("right") : p.profile?.preferredFoot === 2 ? word("left") : word("missing")],
        [word("registeredPositions"), p => (p.profile?.positions || []).map((x) => pos(x)).join(" / ") || "–"],
        [word("contract"), p => esc(p.profile?.contractUntil || "–")],
        [word("market"), p => p.profile?.finance?.marketValue == null ? `${word("missing")}<small class="table-subline">${word("financeUnavailable")}</small>` : `${money(p.profile.finance.marketValue)}<small class="table-subline">${word("estimate")} · ${esc(p.profile.finance.modelId)} · ${dateText(p.profile.careerDate)}</small>`],
        [word("wage"), p => p.profile?.finance?.weeklyWage == null ? word("missing") : `${money(p.profile.finance.weeklyWage)}<small class="table-subline">${word(p.profile.finance.wageSource === "snapshot_contract" ? "observed" : "estimate")} · ${dateText(p.profile.careerDate)}</small>`],
        [word("evolution"), p => { const e = p.profile?.evolution; return !e || e.observations < 2 ? word("insufficientHistory") : `${comparisonSigned(e.overallDelta)} ${overallLabel} · ${comparisonSigned(e.potentialDelta)} POT<small class="table-subline">${dateText(e.first.date)} → ${dateText(e.last.date)}</small>`; }],
    ];
    const profile = `<details class="card pad comparison-profile" data-history-detail="comparison-profile"><summary>${word("profile")} · ${dateText(result.careerDate)}</summary>${plainTable(namedColumns, profileRows.map(([label, format]) => `<tr><th scope="row">${esc(label)}</th>${players.map(p => `<td>${format(p)}</td>`).join("")}</tr>`))}
        ${comparisonAttributes(players, plainTable, namedColumns)}</details>`;
    const regularityRows = ["medianRating", "ratingStdDev", "bestRating", "worstRating", "ratingAtLeast7", "ratingAtLeast8", "ratingAtLeast9", "ratingBelow65"];
    const regularity = `<section class="card pad comparison-rates"><h2>${word("regularity")}</h2>${plainTable([...namedColumns, copy.delta, word("relative")], regularityRows.map(key => {
        const values = players.map(p => p.filteredSummary?.[key] ?? null), percent = key.startsWith("ratingAt") || key === "ratingBelow65";
        const delta = values.every(x => x != null) ? values[0] - values[1] : null;
        const observed = key === "bestRating" || key === "worstRating";
        return `<tr><th scope="row">${word(key)}</th>${values.map(x => `<td>${x == null ? word("missing") : observed ? appearanceNumber(x) : num(x, 2) + (percent ? " %" : "")}</td>`).join("")}<td>${comparisonSigned(delta, percent ? " p.p." : "")}</td><td>${comparisonSigned(delta != null && values[1] > 0 ? 100 * delta / values[1] : null, " %")}</td></tr>`;
    }))}</section>`;
    const metricRows = result.metrics;
    const groups = [...new Set(metricRows.map(row => row.group))];
    const metrics = groups.map(group => `<details class="card pad comparison-rates" data-history-detail="comparison-group-${group}"${["attack", "derived", "passing"].includes(group) ? " open" : ""}><summary>${word(group)}</summary>
        ${plainTable([...namedColumns, copy.delta, word("relative")], metricRows.filter(row => row.group === group).map(row => {
        const field = row.kind === "count" ? mode : "total";
        const diff = row.differences[field];
        const unit = row.kind === "percent" ? " %" : row.kind === "pp" ? " p.p." : row.kind === "minutes" ? " min" : "";
        return `<tr><th scope="row">${word(row.metric)}${row.kind === "count" && mode === "per90" ? " /90" : ""}</th>${row.values.map((value, index) => {
            const coverage = field === "per90" ? value.rateCoverage : value, baseline = players[index].filteredSummary;
            const exceptional = coverage.games !== baseline?.detailGames || coverage.minutes !== baseline?.detailMinutes;
            const reason = field === "per90" ? value.rateReason : value.reason;
            const formatted = row.metric === "minutes_played" ? appearanceNumber(value[field]) : num(value[field], 2);
            return `<td>${value[field] == null ? `<span title="${esc(word(reason || "missing_components"))}">${word("missing")}</span>` : formatted + unit}
                    ${exceptional ? `<small class="table-subline">${num(coverage.games)} ${labels.games} · ${appearanceNumber(coverage.minutes)} min</small>` : ""}
                    ${coverage.smallSample ? `<small class="comparison-small">${word("small")}</small>` : ""}
                    ${value.denominator != null ? `<small class="table-subline">n = ${num(value.denominator, 2)}</small>` : ""}</td>`;
        }).join("")}<td>${comparisonSigned(diff.absolute, row.kind === "percent" || row.kind === "pp" ? " p.p." : unit)}</td><td>${comparisonSigned(diff.relative, " %")}</td></tr>`;
    }))}</details>`).join("");
    const coverage = `<details class="card pad comparison-coverage" data-history-detail="comparison-coverage"><summary>${word("coverage")}</summary>${plainTable(namedColumns, metricRows.map(row => `<tr><th scope="row">${word(row.metric)}</th>${row.values.map((value) => `<td><p>MatchStats · ${num(value.games)} ${labels.games} · ${appearanceNumber(value.minutes)} min</p><p>/90 · ${num(value.rateCoverage.games)} ${labels.games} · ${appearanceNumber(value.rateCoverage.minutes)} min</p>
        <small>${value.components.map((key) => esc(word(key))).join(" + ")}</small>${value.reason ? `<p>${word(value.reason)}</p>` : ""}${value.rateReason && value.rateReason !== value.reason ? `<p>/90: ${word(value.rateReason)}</p>` : ""}
        <p>${value.fixtures.map((id) => matchLink(id, result.players.flatMap((p) => p.appearances).find((a) => a.fixture_id === id)?.date || String(id))).join(" · ") || "–"}</p>
        <small>/90: ${value.rateCoverage.fixtures.map((id) => matchLink(id, String(id))).join(" · ") || "–"}</small></td>`).join("")}</tr>`))}
        <p class="data-note">${word("positionNote")}</p></details>`;
    const appearances = players.map(p => `<details class="card pad" data-history-detail="comparison-${p.player_ea_id}"><summary>${esc(p.display_name)} · ${word("filtered")}</summary>
        <p>${word("unknown")}: ${tr("observedPosition")} ${num(p.unknownCounts.position)} · ${word("utilization")} ${num(p.unknownCounts.utilization)} · ${word("opponentDivision")} ${num(p.unknownCounts.opponentDivision)}</p>
        ${plainTable([labels.date, labels.match, tr("observedPosition"), word("utilization"), word("opponentDivision"), word("minutes"), tr("matchRating")], p.filteredAppearances.map((row) => {
        const detailedMinutes = row.minutesSource === "matchstats";
        const detailedRating = row.ratingSource === "matchstats";
        const minutes = appearanceValue(detailedMinutes ? row.historyMinutes : row.minutes, detailedMinutes ? row.minutes : null, true);
        const rating = appearanceValue(detailedRating ? row.historyRating : row.rating, detailedRating ? row.rating : null, true);
        return `<tr><td>${dateText(row.date)}</td><td>${matchLink(row.fixture_id, `${row.home_team_name} × ${row.away_team_name}`, row.observationSnapshotId)}<small class="table-subline">${esc(row.competition_name)}</small></td>
                <td>${row.position ? esc(pos(row.position)) : word("missing")}</td><td>${word(row.utilization || "unknown")}</td><td>${word(row.opponentDivision || "unknown")}</td><td>${minutes}</td><td>${rating}</td></tr>`;
    })) || labels.empty}</details>`).join("");
    return `${header}<div class="grid two-col">${summary(false)}${summary(true)}</div>${profile}${regularity}
        <div class="comparison-controls"><label class="page-filter"><span>${word("mode")}</span><select data-comparison-mode>${temporalOption("per90", word("per90"), mode)}${temporalOption("total", word("total"), mode)}</select></label><p>${word("neutral")}</p></div>
        <p class="data-note">${word("sample")}</p>${metrics}${coverage}<div class="grid two-col comparison-appearances">${appearances}</div><p class="data-note">${word("limitations")}</p>`;
}
function comparisonAttributes(players, plainTable, headings) {
    const names = {
        acceleration: ["Aceleração", "Acceleration", "Aceleración"], sprint_speed: ["Pique", "Sprint speed", "Velocidad"], agility: ["Agilidade", "Agility", "Agilidad"], balance: ["Equilíbrio", "Balance", "Equilibrio"], reactions: ["Reações", "Reactions", "Reacciones"], ball_control: ["Controle de bola", "Ball control", "Control de balón"], dribbling: ["Drible", "Dribbling", "Regate"], composure: ["Compostura", "Composure", "Compostura"], finishing: ["Finalização", "Finishing", "Definición"], shot_power: ["Força do chute", "Shot power", "Potencia de tiro"], long_shots: ["Chutes de longe", "Long shots", "Tiros lejanos"], volleys: ["Voleios", "Volleys", "Voleas"], penalties: ["Pênaltis", "Penalties", "Penaltis"], positioning: ["Posicionamento ofensivo", "Attacking positioning", "Posicionamiento ofensivo"], vision: ["Visão", "Vision", "Visión"], crossing: ["Cruzamento", "Crossing", "Centros"], free_kick_accuracy: ["Cobrança de falta", "Free kick accuracy", "Precisión de faltas"], short_passing: ["Passe curto", "Short passing", "Pase corto"], long_passing: ["Passe longo", "Long passing", "Pase largo"], curve: ["Curva", "Curve", "Efecto"], interceptions: ["Interceptação", "Interceptions", "Intercepciones"], heading_accuracy: ["Cabeceio", "Heading accuracy", "Precisión de cabeza"], defensive_awareness: ["Consciência defensiva", "Defensive awareness", "Conciencia defensiva"], standing_tackle: ["Desarme em pé", "Standing tackle", "Entrada normal"], sliding_tackle: ["Carrinho", "Sliding tackle", "Entrada deslizante"], jumping: ["Impulsão", "Jumping", "Salto"], stamina: ["Fôlego", "Stamina", "Resistencia"], strength: ["Força", "Strength", "Fuerza"], aggression: ["Agressividade", "Aggression", "Agresividad"], gk_diving: ["Elasticidade", "GK diving", "Estirada"], gk_handling: ["Manejo", "GK handling", "Paradas"], gk_kicking: ["Reposição", "GK kicking", "Saque"], gk_reflexes: ["Reflexos", "GK reflexes", "Reflejos"], gk_positioning: ["Posicionamento", "GK positioning", "Colocación"]
    };
    const index = atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0;
    const currentConfirmed = (p) => p.profile?.attributeProvenance?.current?.source === "player_states.raw_json"
        && p.profile.attributeProvenance.current.snapshotId === p.profile.snapshotId;
    const growthConfirmed = (p) => p.profile?.attributeProvenance?.growth?.source === "player_growth_states.raw_json"
        && p.profile.attributeProvenance.growth.recordedSnapshotId === p.profile.snapshotId;
    const renderGroups = (field, confirmed, onlyRecorded) => {
        const groups = [...new Set(players.flatMap(p => Object.keys(p.profile?.[field] || {})))];
        return groups.map(group => {
            const fields = [...new Set(players.flatMap(p => Object.keys(p.profile?.[field]?.[group] || {})))];
            const keys = onlyRecorded ? fields.filter(key => players.some(p => confirmed(p) && p.profile?.[field]?.[group]?.[key] != null)) : fields;
            return keys.length ? `<h3>${comparisonWord(group)}</h3>${plainTable(headings, keys.map(key => `<tr><th scope="row">${esc(names[key]?.[index] || key)}</th>${players.map(p => `<td>${num(confirmed(p) ? p.profile?.[field]?.[group]?.[key] : null)}</td>`).join("")}</tr>`))}` : "";
        }).join("");
    };
    const growthTables = renderGroups("growthAttributes", growthConfirmed, true);
    const growth = growthTables ? `<details data-history-detail="comparison-growth-attributes"><summary>${comparisonWord("growthReference")}</summary>
        <p class="data-note">${comparisonWord("growthReferenceHelp")}</p>
        ${players.map(p => { const source = p.profile?.attributeProvenance?.growth; return `<p class="data-note"><strong>${esc(p.display_name)}</strong> · ${growthConfirmed(p) ? `${source.baselineDate ? `${comparisonWord("growthBaseline")}: ${dateText(source.baselineDate)}` : comparisonWord("growthBaselineUnknown")} · ${comparisonWord("recordedAtCutoff")}: ${dateText(source.recordedCareerDate)}` : comparisonWord("missing")}</p>`; }).join("")}
        ${growthTables}</details>` : "";
    return `<details data-history-detail="comparison-attributes"><summary>${comparisonWord("currentAttributes")}</summary>
        <p class="data-note">${comparisonWord("currentAttributeHelp")}${players.every(currentConfirmed) ? "" : ` ${comparisonWord("unconfirmedAttributes")}`}</p>
        ${renderGroups("attributes", currentConfirmed, false)}${growth}</details>`;
}
async function renderPlayerComparison(isCurrent) {
    const labels = comparisonLabels(), copy = comparisonCopy();
    const snapshot = currentSnapshot();
    if (!snapshot)
        return;
    const routeData = state.routeData;
    const base = `/api/snapshots/${snapshot.id}/player-comparison`;
    const source = await api(base);
    if (!isCurrent())
        return;
    const roster = source.players;
    const months = source.months;
    const competitions = source.competitions;
    const competitionLabel = (id) => competitions.find(item => String(item.id) === id)?.name || tr("everyCompetition");
    const registered = (player) => canonicalPosition(player.registered_position);
    const observedPositions = Object.values(positionById).sort((a, b) => positionOrder(a) - positionOrder(b));
    const positions = [...new Set(roster.map(registered).filter(Boolean))].sort((a, b) => positionOrder(a) - positionOrder(b));
    const knownPlayer = (id) => roster.some(player => player.player_ea_id === Number(id)) ? Number(id) : 0;
    const normalize = (input) => {
        const first = knownPlayer(input.first);
        const second = knownPlayer(input.second);
        return { first, second: first === second ? 0 : second, month: months.includes(input.month) ? input.month : "",
            competition: competitions.some(item => String(item.id) === String(input.competition)) ? String(input.competition) : "",
            position: observedPositions.includes(input.position) ? String(input.position) : "",
            utilization: ["starter", "substitute"].includes(input.utilization) ? input.utilization : "",
            opponentDivision: ["higher", "same", "lower"].includes(input.opponentDivision) ? input.opponentDivision : "" };
    };
    const initial = normalize(routeData.draft || routeData);
    const previous = routeData.applied;
    const remembered = normalize(previous || {});
    const canRestore = previous && remembered.first && remembered.second
        && remembered.month === previous.month && remembered.competition === previous.competition;
    let applied = canRestore ? { ...remembered } : null;
    let displayMode = routeData.mode === "total" ? "total" : "per90";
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
            <label class="page-filter"><span>${tr("observedPosition")}</span><select name="position">${temporalOption("", labels.all, initial.position)}${observedPositions.map(p => temporalOption(p, pos(p), initial.position)).join("")}</select></label>
            <label class="page-filter"><span>${comparisonWord("utilization")}</span><select name="utilization">${temporalOption("", labels.all, initial.utilization)}${["starter", "substitute"].map(v => temporalOption(v, comparisonWord(v), initial.utilization)).join("")}</select></label>
            <label class="page-filter"><span>${comparisonWord("opponentDivision")}</span><select name="opponentDivision">${temporalOption("", labels.all, initial.opponentDivision)}${["higher", "same", "lower"].map(v => temporalOption(v, comparisonWord(v), initial.opponentDivision)).join("")}</select></label>
            <button type="submit" class="button primary">${labels.action}</button>
            <button type="button" class="button" data-comparison-swap>${copy.swap}</button>
            <p role="status" class="comparison-message" hidden></p>
        </form>
        <div id="playerComparisonResults" tabindex="-1" aria-busy="false"></div>`}
    </div>`;
    if (roster.length < 2)
        return;
    const form = $("#playerCompareForm", content);
    const output = $("#playerComparisonResults", content);
    const field = (name) => form.elements.namedItem(name);
    const message = $(".comparison-message", form);
    const swap = $("[data-comparison-swap]", form);
    const read = () => ({
        first: Number(field("first").value), second: Number(field("second").value),
        month: field("month").value, competition: field("competition").value,
        position: field("position").value, utilization: field("utilization").value, opponentDivision: field("opponentDivision").value,
    });
    const fill = (first, second) => {
        const selected = field("filter").value;
        const options = (id, other) => temporalOption("", labels.choose, id || "") + roster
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
        routeData.mode = displayMode;
        const entry = state.history[state.historyIndex];
        if (entry?.route === "player-comparison")
            entry.data = { ...routeData };
    };
    const noteDraft = () => {
        const draft = read();
        const changed = applied && Object.keys(draft).some(key => draft[key] !== applied?.[key]);
        message.textContent = changed ? copy.draft : "";
        message.hidden = !changed;
    };
    let request = 0;
    const load = async (selection, focus = "") => {
        const perfRun = beginPerformanceRun("comparison-results");
        const version = ++request;
        const stillHere = () => version === request && isCurrent() && output.isConnected;
        output.setAttribute("aria-busy", "true");
        output.innerHTML = `<p role="status" class="muted">${copy.pending}</p>`;
        try {
            const params = new URLSearchParams({ ...selection, first: String(selection.first), second: String(selection.second) });
            const data = await api(`${base}?${params}`);
            if (!stillHere())
                return;
            const paint = () => {
                const open = Array.from(output.querySelectorAll("details[data-history-detail][open]")).map(d => d.dataset.historyDetail);
                const painted = !!output.querySelector("[data-comparison-mode]");
                output.innerHTML = comparisonResults(data, competitionLabel(selection.competition), displayMode);
                if (painted)
                    output.querySelectorAll("details[data-history-detail]").forEach(d => d.open = open.includes(d.dataset.historyDetail));
                bindPlayerAndMatchLinks(output);
                bindSortableTables(output);
                const mode = output.querySelector("[data-comparison-mode]");
                if (mode)
                    mode.onchange = () => { displayMode = mode.value === "total" ? "total" : "per90"; save(); paint(); output.querySelector("[data-comparison-mode]")?.focus({ preventScroll: true }); };
            };
            paint();
            if (focus === "results")
                output.focus();
            firstPerformanceData(perfRun);
            finishPerformanceRun(perfRun);
        }
        catch {
            if (!stillHere())
                return;
            output.innerHTML = `<div class="card pad"><p role="alert">${copy.error}</p>
                <button type="button" class="button" data-comparison-retry>${copy.retry}</button></div>`;
            const retry = $("[data-comparison-retry]", output);
            retry.onclick = () => { void load(selection, "results"); };
            if (focus)
                retry.focus();
            finishPerformanceRun(perfRun, "error", true);
        }
        finally {
            if (stillHere())
                output.setAttribute("aria-busy", "false");
        }
    };
    const editPair = (first, second) => {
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
        applied = { ...draft };
        save();
        noteDraft();
        void load(applied, "results");
    };
    if (applied) {
        noteDraft();
        await load(applied);
    }
    else
        output.innerHTML = `<p class="muted">${previous ? copy.unavailableSelection : labels.prompt}</p>`;
}
async function renderCompare(isCurrent) {
    const snaps = state.snapshots.slice().sort((a, b) => a.import_sequence - b.import_sequence);
    if (!state.compareFrom)
        state.compareFrom = Number(snaps[0]?.id);
    if (!state.compareTo)
        state.compareTo = Number(snaps.at(-1)?.id);
    const opts = (id) => snaps.map((s) => `<option value="${s.id}" ${Number(id) === Number(s.id) ? "selected" : ""}>${dateText(s.career_date)} · #${s.import_sequence}</option>`).join("");
    let result = null;
    if (state.compareFrom && state.compareTo && Number(state.compareFrom) !== Number(state.compareTo))
        result = await api(`/api/careers/${state.careerId}/compare?from=${state.compareFrom}&to=${state.compareTo}`);
    if (!isCurrent())
        return;
    content.innerHTML = `<div class="content-inner">${pageHead("Snapshot comparison", "Squad, development, statistics and result changes between two states")}<section class="card pad"><div class="compare-pickers"><label><span class="card-title">From</span><select id="compareFrom" class="filter-select" style="width:100%">${opts(state.compareFrom)}</select></label><div class="compare-arrow">→</div><label><span class="card-title">To</span><select id="compareTo" class="filter-select" style="width:100%">${opts(state.compareTo)}</select></label></div></section>${!result ? `<div style="margin-top:14px">${emptyState("Choose two different snapshots", "At least two imported states are required for a comparison.")}</div>` : `<div class="grid metrics" style="margin-top:14px">${metric("New players", num(result.summary.added_players), "in the squad", "green")}${metric("Departures", num(result.summary.removed_players), "no longer in the squad", "red")}${metric("Changed", num(result.summary.changed_players), "OVR, POT, contract…", "blue")}${metric("New results", num(result.summary.new_results), "completed matches")}${metric("Loan changes", num(result.summary.new_loans + result.summary.ended_loans), "starts and ends", "amber")}</div><div class="grid two-col"><section class="card"><header class="card-header"><h2>New players</h2></header><div class="card-body list">${result.addedPlayers.map((p) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)}</small></div>${overallBadge(p.overall)}</div>`).join("") || '<span class="muted">No arrivals.</span>'}</div></section><section class="card"><header class="card-header"><h2>Departures</h2></header><div class="card-body list">${result.removedPlayers.map((p) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)}</small></div>${overallBadge(p.overall)}</div>`).join("") || '<span class="muted">No departures.</span>'}</div></section></div><section class="card" style="margin-top:14px"><header class="card-header"><h2>Player development and contract changes</h2></header>${table([{ label: "Players" }, { label: "Old OVR", cls: "center" }, { label: "New OVR", cls: "center" }, { label: "Δ", cls: "num" }, { label: "POT Δ", cls: "num" }, { label: "Wage Δ", cls: "num" }, { label: "Changed" }], result.changedPlayers.map((p) => `<tr><td>${playerLink(p.player_id, p.display_name)}</td><td class="center">${overallBadge(p.before.overall)}</td><td class="center">${overallBadge(p.after.overall)}</td><td class="num">${delta(p.overall_delta)}</td><td class="num">${delta(p.potential_delta)}</td><td class="num">${p.wage_delta != null ? `${p.wage_delta > 0 ? "+" : ""}${money(p.wage_delta)}` : "–"}</td><td>${p.changed_fields.map((f) => `<span class="mini-tag">${esc(f)}</span>`).join(" ")}</td></tr>`))}</section><div class="grid two-col" style="margin-top:14px"><section class="card"><header class="card-header"><h2>New results</h2></header>${renderMatchRows(result.newResults)}</section><section class="card"><header class="card-header"><h2>Statistics gained</h2></header><div class="card-body list">${result.statDeltas.slice(0, 20).map((p) => `<div class="list-row"><div class="list-main">${playerLink(p.player_id, p.display_name)}<small>+${num(p.appearances)} apps</small></div><div class="list-value"><strong>+${num(p.goals)} G</strong><small>+${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No statistical changes.</span>'}</div></section></div>`}</div>`;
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
    roleUnset: [CONTRACT_ROLE_UNSET_PT_BR, "Role not set", "Rol no definido"],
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
};
function chronologyText(key) {
    return chronologyLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function chronologyTypeText(type) {
    const labels = {
        match: ["Partida", "Match", "Partido"], contract: ["Contrato", "Contract", "Contrato"],
        loan: ["Empréstimo", "Loan", "Cesión"], transfer: ["Transferência", "Transfer", "Traspaso"],
        season: ["Temporada", "Season", "Temporada"], competition_result: ["Resultado em competição", "Competition result", "Resultado en competición"],
        youth: ["Base", "Academy", "Cantera"], award: ["Premiação", "Award", "Premio"],
        squad: ["Elenco", "Squad", "Plantilla"], development: ["Evolução", "Development", "Evolución"],
        snapshot: ["Snapshot", "Snapshot", "Snapshot"], milestone: ["Marco", "Milestone", "Hito"],
    };
    return labels[String(type)]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? String(type ?? "");
}
function chronologyEventText(event) {
    const legacy = { title: String(event.title ?? ""), description: String(event.description ?? "") };
    const presentation = event.presentation, values = presentation?.values;
    if (!values || typeof values !== "object" || Array.isArray(values))
        return legacy;
    const t = chronologyText, v = values;
    const named = (value, fallback = t("missingValue")) => value == null || value === "" ? fallback : String(value);
    const score = `${num(v.goalsFor)}:${num(v.goalsAgainst)}`;
    const overall = `OVR ${num(v.overall)} · POT ${num(v.potential)}`;
    switch (presentation.key) {
        case "snapshot": return { title: t("snapshotEvent"), description: `Snapshot ${named(v.snapshot)} · ${t("seasonLabel")} ${num(v.season)}` };
        case "match": {
            const knownScore = [v.goalsFor, v.goalsAgainst].every(value => typeof value === "number" && Number.isInteger(value) && value >= 0);
            const outcome = !knownScore ? chronologyTypeText("match") : v.goalsFor > v.goalsAgainst ? t("win") : v.goalsFor < v.goalsAgainst ? t("loss") : t("draw");
            return { title: `${outcome} ${t("versus")} ${named(v.opponent, t("unknownOpponent"))}`,
                description: `${named(v.competition, t("unknownCompetition"))} · ${score}` };
        }
        case "contract": {
            const roles = { 1: ["Crucial", "Crucial", "Crucial"], 2: ["Importante", "Important", "Importante"],
                3: ["Rotação", "Rotation", "Rotación"], 4: ["Elenco", "Squad", "Plantilla"], 5: ["Promessa", "Prospect", "Promesa"] };
            const roleCode = v.role == null || v.role === "" || typeof v.role === "boolean" ? NaN : Number(v.role);
            const role = v.role == null || v.role === "" ? t("missingValue") : roleCode === 0 || roleCode === -1 ? t("roleUnset")
                : roles[roleCode]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? `${t("unknownRole")} (${named(v.role)})`;
            const wage = v.wage == null ? "–" : `${num(v.wage)} €`;
            return { title: `${chronologyTypeText("contract")}: ${named(v.player)}`,
                description: `${role} · ${num(v.months)} ${t("months")} · ${wage} ${t("perWeek")}` };
        }
        case "loan_end":
            if (typeof v.incoming !== "boolean")
                return legacy;
            return { title: `${t(v.incoming ? "loanInEnd" : "loanOutEnd")}: ${named(v.player)}`,
                description: `${t("partnerClub")}: ${named(v.club)}` };
        case "youth": return { title: `${t("youthRecorded")}: ${named(v.player)}`, description: `${named(v.position)} · ${overall}` };
        case "award": return { title: `${t("awardRecorded")}: ${named(v.player)}`, description: `${t("awardCode")} ${named(v.awardType)} · ${t("count")} ${num(v.count)}` };
        case "squad_arrival": return { title: `${t("arrival")}: ${named(v.player)}`, description: overall };
        case "squad_departure": return { title: `${t("departure")}: ${named(v.player)}`, description: `${t("lastClub")}: ${named(v.club)}` };
        case "development": return { title: `${chronologyTypeText("development")}: ${named(v.player)}`, description: `OVR ${num(v.before)} → ${num(v.after)}` };
        case "biggest_win": return { title: t("biggestWin"), description: `${score} ${t("versus")} ${named(v.opponent, t("unknownOpponent"))}` };
        case "best_rating": return { title: t("bestRating"), description: `${named(v.player)} · ${t("rating")} ${num(v.rating, 1)}` };
        default: return legacy;
    }
}
function chronologyDateMarkup(value) {
    const date = calendarDate(value);
    return date ? `<time datetime="${esc(value)}">${new Intl.DateTimeFormat(atlasLanguage(), { timeZone: "UTC" }).format(date)}</time>`
        : `<span title="${esc(value ?? "")}">${chronologyText("noDate")}</span>`;
}
function chronologyPrecisionMarkup(event) {
    if (event.precision === "exact" && calendarDate(event.date))
        return statusBadge(chronologyText("exact"), "good");
    if (event.precision === "snapshot")
        return statusBadge(chronologyText("snapshot"), "");
    if (event.precision === "estimated")
        return statusBadge(chronologyText("estimated"), "warn");
    if (event.precision === "manual")
        return statusBadge(chronologyText("manual"), "");
    return statusBadge(chronologyText("unknownPrecision"), "");
}
function chronologySourceMarkup(value) {
    const source = String(value ?? "").trim();
    const label = source === "snapshot comparison" ? chronologyText("comparisonSource")
        : source === "derived from fixtures" ? chronologyText("fixtureSource") : source || chronologyText("noSource");
    return `<span class="source-note" title="${esc(source)}">${chronologyText("source")}: ${esc(label)}</span>`;
}
function chronologyEntityLink(event) {
    if (event.fixture_id)
        return matchLink(event.fixture_id, chronologyText("matchLink"));
    if (event.player_id)
        return playerLink(event.player_id, chronologyText("playerLink"));
    if (event.competition_id)
        return competitionLink(event.competition_id, chronologyText("competitionLink"));
    if (event.club_id)
        return clubLink(event.club_id, chronologyText("clubLink"));
    return "";
}
function chronologyIcon(type) { const icons = { match: "⚽", contract: "✍", loan: "↔", transfer: "⇄", season: "S", competition_result: "★", youth: "◇", award: "★", squad: "+", development: "↗", snapshot: "●", milestone: "◆" }; return icons[String(type)] || "•"; }
function careerFeedMarkup(feed) {
    const language = atlasLanguage();
    const lexicon = {
        "pt-BR": { title: "Feed da carreira", types: { news: "Notícias", social: "Publicações", chat: "Conversas" }, key: "Código do jogo", count: "Ocorrências", source: "Captura do feed em", empty: "Nenhum registro do feed disponível até este corte.", details: "O arquivo da carreira traz códigos e contagens. O texto e a data de cada ocorrência são indisponíveis." },
        "en-GB": { title: "Career feed", types: { news: "News", social: "Posts", chat: "Conversations" }, key: "Game key", count: "Occurrences", source: "Feed captured on", empty: "No feed records available by this snapshot.", details: "The career file contains game keys and counts. Individual messages and their dates are unavailable." },
        "es-ES": { title: "Actividad de la carrera", types: { news: "Noticias", social: "Publicaciones", chat: "Conversaciones" }, key: "Código del juego", count: "Ocurrencias", source: "Captura de actividad del", empty: "No hay registros de actividad disponibles hasta esta captura.", details: "El archivo de carrera contiene códigos y cantidades. El texto y la fecha de cada aparición no están disponibles." },
    };
    const words = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    if (!feed?.records?.length) {
        return `<section class="card pad"><h2 class="card-title">${words.title}</h2><p class="data-note">${words.empty}</p></section>`;
    }
    const groups = Object.entries(words.types).flatMap(([category, label]) => {
        const records = feed.records.filter((item) => item.category === category);
        if (!records.length)
            return [];
        const rows = records.map((item) => `<tr><td class="mono">${esc(item.key)}</td><td class="num">${num(item.count)}</td></tr>`);
        return [`<details class="match-p0-fold"><summary>${esc(label)} · ${num(feed.countsByCategory[category])} ${esc(words.count.toLowerCase())}</summary>${table([{ label: words.key }, { label: words.count, cls: "num" }], rows)}</details>`];
    });
    return `<section class="card pad" aria-label="${esc(words.title)}"><h2 class="card-title">${esc(words.title)}</h2><p class="data-note">${esc(words.source)} ${dateText(feed.source.observedCareerDate)}. ${esc(words.details)}</p>${groups.join("")}</section>`;
}
async function renderChronology(isCurrent) {
    const d = await api(`/api/careers/${state.careerId}/chronology?snapshot_id=${state.snapshotId}`);
    if (!isCurrent())
        return;
    const t = chronologyText;
    const types = [...new Set([...Object.keys(d.summary.by_type || {}),
            ...(state.chronologyType === "all" ? [] : [state.chronologyType])])].sort();
    const normalize = (value) => value.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
    const events = d.events.map((event, index) => {
        const text = chronologyEventText(event);
        return { event, index, text, search: normalize(`${text.title} ${text.description} ${event.title} ${event.description} ${chronologyTypeText(event.type)}`) };
    });
    const matching = (query, type) => {
        const search = normalize(query.trim());
        return new Set(events.filter((item) => (type === "all" || item.event.type === type)
            && item.search.includes(search)).map((item) => item.index));
    };
    const visible = matching(state.chronologyQuery, state.chronologyType);
    const groups = new Map();
    for (const item of events) {
        const key = calendarDate(item.event.date) ? item.event.date.slice(0, 7) : "no-date";
        if (!groups.has(key))
            groups.set(key, []);
        groups.get(key).push(item);
    }
    content.innerHTML = `<div class="content-inner">${pageHead(t("title"), t("subtitle"), `<button class="button" data-route="compare">${t("compare")}</button>`)}
        <div class="grid metrics">${metric(t("events"), num(d.summary.event_count), t("scope"))}${metric(t("exact"), num(d.summary.exact), t("exactHint"), "green")}${metric(t("snapshot"), num(d.summary.snapshot_based), t("snapshotHint"), "blue")}${metric(t("estimated"), num(d.summary.estimated), t("estimatedHint"), "amber")}${d.summary.unknown > 0 ? metric(t("noDate"), num(d.summary.unknown), t("unknownHint"), "amber") : ""}</div>
        ${careerFeedMarkup(d.saveCareerFeed)}<div class="filter-row"><input id="chronologyQuery" class="filter-input" value="${esc(state.chronologyQuery)}" placeholder="${t("search")}" aria-label="${t("search")}"><select id="chronologyType" class="filter-select" aria-label="${t("events")}"><option value="all">${t("all")}</option>${types.map(type => `<option value="${esc(type)}" ${type === state.chronologyType ? "selected" : ""}>${esc(chronologyTypeText(type))} (${num(d.summary.by_type?.[type] ?? d.events.filter((event) => event.type === type).length)})</option>`).join("")}</select><span class="chip" data-chronology-visible role="status" aria-live="polite" aria-atomic="true">${num(visible.size)} ${t("visible")}</span></div>
        <div class="career-chronology" data-chronology-events ${visible.size ? "" : "hidden"}>${[...groups.entries()].map(([month, items]) => {
        const count = items.filter((item) => visible.has(item.index)).length;
        return `<section class="chronology-month" data-chronology-month ${count ? "" : "hidden"}><header><h2>${month === "no-date" ? t("noDate") : new Intl.DateTimeFormat(atlasLanguage(), { month: "long", year: "numeric", timeZone: "UTC" }).format(calendarDate(`${month}-15`))}</h2><span data-chronology-month-count>${num(count)} ${t("events").toLowerCase()}</span></header><div class="chronology-line">${items.map(({ event, index, text }) => `<article class="chronology-event type-${esc(event.type)} importance-${num(event.importance)}" data-chronology-event="${index}" ${visible.has(index) ? "" : "hidden"}><div class="chronology-marker">${chronologyIcon(event.type)}</div><div class="chronology-card card"><div class="chronology-meta">${chronologyDateMarkup(event.date)}${statusBadge(chronologyTypeText(event.type))}${chronologyPrecisionMarkup(event)}</div><h3>${esc(text.title)}</h3><p>${esc(text.description)}</p><footer>${chronologySourceMarkup(event.source)}${chronologyEntityLink(event)}</footer></div></article>`).join("")}</div></section>`;
    }).join("")}</div><div data-chronology-empty ${visible.size ? "hidden" : ""}>${emptyState(t("empty"), t("adjust"))}</div></div>`;
    const q = $("#chronologyQuery", content), type = $("#chronologyType", content);
    const filter = () => {
        if (!isCurrent())
            return;
        state.chronologyQuery = q.value;
        state.chronologyType = type.value;
        const matches = matching(q.value, type.value);
        for (const card of $$("[data-chronology-event]", content)) {
            card.hidden = !matches.has(Number(card.dataset.chronologyEvent));
        }
        for (const group of $$("[data-chronology-month]", content)) {
            const count = group.querySelectorAll("[data-chronology-event]:not([hidden])").length;
            group.hidden = count === 0;
            const label = group.querySelector("[data-chronology-month-count]");
            if (label)
                label.textContent = `${num(count)} ${t("events").toLowerCase()}`;
        }
        $("[data-chronology-events]", content).hidden = matches.size === 0;
        $("[data-chronology-empty]", content).hidden = matches.size !== 0;
        $("[data-chronology-visible]", content).textContent = `${num(matches.size)} ${t("visible")}`;
    };
    q.oninput = filter;
    type.onchange = filter;
}
async function renderSnapshots(isCurrent) {
    const careerId = Number(state.careerId), snapshotId = Number(state.snapshotId);
    const coverage = await api(`/api/snapshots/${snapshotId}/coverage`);
    if (!isCurrent())
        return;
    content.innerHTML = `<div class="content-inner">${pageHead("Snapshot timeline", "Immutable career states", `<button class="button primary" data-route="compare">Compare snapshots</button>`)}<div class="grid split-65"><section class="card"><header class="card-header"><h2>Career history</h2></header><div class="card-body timeline">${state.snapshots.slice().sort((a, b) => a.import_sequence - b.import_sequence).map((s) => `<div class="timeline-item ${Number(s.id) === Number(state.snapshotId) ? "current" : ""}"><h3><button class="entity-link" data-snapshot="${s.id}">${dateText(s.career_date)}</button></h3><p>Season ${Number(s.season_index) + 1} · Sequence ${num(s.import_sequence)} · ${esc(s.exporter_version || "")}</p></div>`).join("")}</div></section><aside class="grid"><section class="card pad"><h3 class="card-title">Data coverage for the selected snapshot</h3><div class="grid coverage-grid">${Object.entries(coverage.counts).map(([k, v]) => `<div class="coverage-card card"><strong>${num(v)}</strong><small>${esc(k.replaceAll("_", " "))}</small></div>`).join("")}</div></section><section class="card"><header class="card-header"><h2>Imported files</h2></header>${table([{ label: "File" }, { label: "Rows", cls: "num" }, { label: "Size", cls: "num" }, { label: "Status" }], coverage.files.map((f) => `<tr><td class="mono">${esc(f.file_name)}</td><td class="num">${num(f.row_count)}</td><td class="num">${compact(f.byte_size)}B</td><td>${statusBadge(f.status || "–", f.status === "ok" ? "good" : "")}</td></tr>`))}</section></aside></div></div>`;
    const panel = content.querySelector(".coverage-grid")?.parentElement;
    panel?.insertAdjacentHTML("beforeend", snapshotMatchEvidenceMarkup(coverage.matchEvidence || []));
    if (panel)
        bindSnapshotCoverageAudit(panel, isCurrent, careerId, snapshotId);
}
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
};
function importViewText(key) {
    return importViewLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
async function renderImports(isCurrent) {
    const [rows, clock] = await Promise.all([
        api("/api/imports"),
        state.careerId ? api(`/api/careers/${state.careerId}/clock`) : Promise.resolve(null),
    ]), ms = state.status?.matchStats || {};
    if (!isCurrent())
        return;
    if (clock)
        state.careerClock = clock;
    const t = importViewText;
    const count = (value) => typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
    const linked = count(ms.linked), pending = count(ms.pending), pulseCount = count(clock?.pulseCount);
    const clockNote = clock?.source === "transfer_pulse" ? `${t("pulse")} · ${t("snapshotFrom")} ${dateText(clock.snapshotDate)}`
        : clock?.source === "snapshot" ? t("full") : t("unknown");
    const roots = (ms.roots || []).map((root) => `<code>${esc(root)}</code>`).join("<br>") || "–";
    const pulses = clock?.recentPulses || [];
    content.innerHTML = `<div class="content-inner">${pageHead(t("title"), t("subtitle"), `<button class="button primary" data-action="scan">${t("scan")}</button>`)}
      <p class="data-note">${t("scope")}</p>
      <div class="grid metrics">${metric(t("careerDate"), clock?.careerDate ? dateText(clock.careerDate) : "–", clockNote, "green")}
        ${metric(t("pulses"), num(pulseCount), pulses.length ? `${t("latest")} ${dateText(pulses[0]?.career_date)}` : pulseCount === 0 ? t("none") : t("unknown"), "blue")}
        ${metric(t("exports"), num(count(ms.exports)), linked == null ? t("unknown") : `${num(linked)} ${t("linked")}`, "green")}
        ${metric(t("pending"), num(pending), pending == null ? t("unknown") : pending ? t("review") : t("noPending"), pending ? "amber" : "blue")}</div>
      <section class="card pad"><div class="card-title-row"><div><h3 class="card-title">${t("detection")}</h3><span>${t("detectionHelp")}</span></div>${statusBadge("AutoCapture", "good")}</div>
        <p class="chart-note">${t("pulseHelp")} <code>match_stats\\ready</code>.</p><div class="data-note">${t("roots")}:<br>${roots}</div></section>
      <section class="card"><header class="card-header"><h2>${t("recent")}</h2><span>${num(pulses.length)} ${t("shown")}</span></header>${pulses.length ? table([
        { label: t("careerDate") }, { label: t("players"), cls: "num" }, { label: t("loans"), cls: "num" }, { label: t("imported") }, { label: t("pulseId") },
    ], pulses.map((p) => `<tr><td>${dateText(p.career_date)}</td><td class="num">${num(p.player_count)}</td><td class="num">${num(p.loan_count)}</td>${dateTimeCell(p.imported_at)}<td class="mono">${esc(p.public_id || "–")}</td></tr>`))
        : `<div class="card-body muted">${pulseCount === 0 ? t("empty") : t("unknown")}</div>`}</section>
      <section class="card"><header class="card-header"><h2>${t("events")}</h2></header><p class="chart-note" style="padding:0 18px">${t("timeNote")}</p>${table([
        { label: t("time") }, { label: t("level") }, { label: t("code") }, { label: t("message") }, { label: "Snapshot" },
    ], rows.map((e) => `<tr>${dateTimeCell(e.occurred_at)}<td>${statusBadge(e.level, e.level === "error" ? "bad" : e.level === "info" ? "good" : "")}</td><td class="mono">${esc(e.code)}</td><td>${esc(e.message)}</td><td class="mono">${esc(e.snapshot_external_id || "–")}</td></tr>`))}</section></div>`;
    const metrics = content.querySelector(".grid.metrics");
    if (metrics && state.careerId && state.snapshotId) {
        metrics.insertAdjacentHTML("afterend", '<section class="card pad" data-capture-diagnostics-panel></section>');
        const panel = content.querySelector("[data-capture-diagnostics-panel]");
        if (panel)
            bindCaptureDiagnostics(panel, isCurrent, Number(state.careerId), Number(state.snapshotId));
    }
}
function snapshotMatchEvidenceMarkup(rows) {
    const counts = { complete: 0, partial: 0, unlinked: 0, absent: 0 };
    rows.forEach((row) => { if (row.evidence.state in counts)
        counts[row.evidence.state]++; });
    const items = rows.map((row) => `<details class="data-note"><summary>${dateText(row.date)} · ${matchLink(row.fixtureId, `${esc(row.homeTeamName)} × ${esc(row.awayTeamName)}`)} · ${statusBadge(row.evidence.state, row.evidence.state === "complete" ? "good" : "warn")}</summary>${matchEvidenceMarkup(row.evidence)}</details>`).join("");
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
};
function snapshotAuditText(key) {
    return snapshotAuditLabels[key][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function snapshotCoverageAuditMarkup(audit) {
    const states = Object.entries(audit.evidenceStates).map(([key, value]) => `${num(value)} ${snapshotAuditText(key)}`).join(" · ");
    const consumers = Object.entries(audit.consumers).map(([name, consumer]) => `<details class="data-note"><summary>${snapshotAuditText(name)} · ${num(consumer.fixtureIds.length)} fixtures</summary>` +
        table([{ label: snapshotAuditText("metric") }, { label: snapshotAuditText("coverage") },
            { label: snapshotAuditText("zeros") }, { label: snapshotAuditText("denominator") }], consumer.metrics.map((metric) => {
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
function bindSnapshotCoverageAudit(panel, isCurrent, careerId, snapshotId) {
    panel.insertAdjacentHTML("beforeend", `<div class="data-note"><button class="button" data-coverage-audit>${snapshotAuditText("run")}</button><div data-coverage-audit-result role="status"></div></div>`);
    const button = panel.querySelector("[data-coverage-audit]");
    const output = panel.querySelector("[data-coverage-audit-result]");
    if (!button || !output)
        return;
    button.onclick = async () => {
        const perfRun = beginPerformanceRun("coverage-audit");
        button.disabled = true;
        output.textContent = snapshotAuditText("loading");
        try {
            const audit = await api(`/api/careers/${careerId}/coverage-audit?snapshot_id=${snapshotId}`);
            if (!isCurrent() || !output.isConnected)
                return;
            if (Number(audit.careerId) !== careerId || Number(audit.snapshotId) !== snapshotId)
                throw new Error(snapshotAuditText("cutoff"));
            output.innerHTML = snapshotCoverageAuditMarkup(audit);
            const download = output.querySelector("[data-coverage-audit-download]");
            if (download)
                download.onclick = () => {
                    if (isCurrent() && output.isConnected)
                        downloadText(`atlas-cobertura-${careerId}-snapshot-${snapshotId}.json`, JSON.stringify(audit, null, 2), "application/json;charset=utf-8");
                };
            firstPerformanceData(perfRun);
            finishPerformanceRun(perfRun);
        }
        catch (error) {
            if (isCurrent() && output.isConnected)
                output.innerHTML = `<p>${snapshotAuditText("error")}: ${esc(error.message)}</p>`;
            finishPerformanceRun(perfRun, "error", true);
        }
        finally {
            button.disabled = false;
        }
    };
}
const captureDiagnosticLabels = {
    title: ["Dados capturados e pacotes pendentes", "Captured data and pending packages", "Datos capturados y paquetes pendientes"],
    run: ["Diagnosticar capturas", "Diagnose captures", "Diagnosticar capturas"],
    intro: ["Confira o que já está registrado e o que ainda não tem detalhe vinculado. A consulta não importa nem vincula arquivos.", "Check recorded facts and missing linked detail. This read does not import or link files.", "Compruebe los datos registrados y los detalles sin vínculo. La consulta no importa ni vincula archivos."],
    loading: ["Conferindo capturas…", "Checking captures…", "Comprobando capturas…"],
    error: ["Não foi possível conferir. Tente novamente.", "Could not check captures. Try again.", "No se pudieron comprobar. Inténtelo de nuevo."],
    cutoff: ["Resposta de outro corte descartada", "Response from another cutoff discarded", "Respuesta de otro corte descartada"],
    historical: ["Cobertura no corte selecionado", "Coverage at the selected cutoff", "Cobertura en el corte seleccionado"],
    scope: ["Pacotes e erros abaixo são operacionais e atuais. Não são totais históricos do corte acima; pacotes sem carreira continuam sem atribuição.", "Packages and errors below are current operational records, not historical totals for the cutoff above. Packages without a career remain unassigned.", "Los paquetes y errores son registros operativos actuales, no totales históricos del corte anterior. Los paquetes sin carrera siguen sin asignar."],
    retained: ["Placar e registros de minutos/notas do snapshot são preservados mesmo sem MatchStats. Completo descreve o pacote vinculado; cada indicador conserva sua própria cobertura.", "Snapshot score and recorded minutes/ratings are preserved without MatchStats. Complete describes the linked package; each indicator retains its own coverage.", "El marcador y los minutos/notas del snapshot se conservan sin MatchStats. Completo describe el paquete vinculado; cada indicador mantiene su cobertura."],
    fixtures: ["Partidas", "Matches", "Partidos"], score: ["Placar registrado", "Recorded score", "Marcador registrado"],
    records: ["Registros · com minutos · com nota", "Records · with minutes · with rating", "Registros · con minutos · con nota"],
    detail: ["Detalhe no corte", "Detail at cutoff", "Detalle en el corte"],
    packages: ["Pacotes operacionais atuais", "Current operational packages", "Paquetes operativos actuales"],
    packageState: ["Situação atual", "Current state", "Estado actual"],
    failures: ["Falhas de importação atuais", "Current import failures", "Fallos de importación actuales"],
    empty: ["Nenhum registro", "No records", "Sin registros"], download: ["Baixar diagnóstico JSON", "Download diagnostic JSON", "Descargar diagnóstico JSON"],
    included: ["Detalhe elegível no corte", "Detail eligible at cutoff", "Detalle elegible en el corte"],
    rows: ["Participantes · equipes", "Participants · teams", "Participantes · equipos"],
    unassigned: ["Sem carreira atribuída", "Career unassigned", "Sin carrera asignada"],
    linked: ["Vinculado agora", "Currently linked", "Vinculado actualmente"],
    pending: ["Vínculo pendente", "Link pending", "Vínculo pendiente"],
    ambiguous: ["Vínculo ambíguo", "Ambiguous link", "Vínculo ambiguo"],
    career_required: ["Carreira não definida", "Career not defined", "Carrera no definida"],
    career_invalid: ["Carreira informada inválida", "Invalid declared career", "Carrera declarada inválida"],
    superseded: ["Substituído agora", "Currently superseded", "Sustituido actualmente"],
    yes: ["Sim", "Yes", "Sí"], no: ["Não", "No", "No"],
    limited: ["Até 100 pacotes, priorizando os sem vínculo, e 50 erros recentes.", "Up to 100 packages, prioritizing unlinked ones, and 50 recent errors.", "Hasta 100 paquetes, priorizando los no vinculados, y 50 errores recientes."],
    more: ["Há outros pacotes fora desta lista.", "Additional packages are omitted.", "Hay más paquetes fuera de esta lista."],
};
function captureDiagnosticText(key) {
    const labels = captureDiagnosticLabels[key];
    return labels?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] || key;
}
function captureDiagnosticsMarkup(report) {
    const t = captureDiagnosticText;
    const value = (input) => input == null ? "–" : num(input);
    const states = ["complete", "partial", "unlinked", "absent"].map(key => `${snapshotAuditText(key)}: ${num(report.evidenceStates[key] || 0)}`).join(" · ");
    const operational = report.operational;
    return `<h3>${t("historical")} · ${dateText(report.careerDate)} · #${num(report.snapshotId)}</h3>
        <p>${states}</p><p class="chart-note">${t("retained")}</p>
        <details><summary>${t("fixtures")} · ${num(report.fixtureCount)}</summary>
        ${table([{ label: t("fixtures") }, { label: t("score") }, { label: t("detail") }, { label: t("records") }], report.fixtures.map((row) => `<tr><td>${dateText(row.date)} · ${matchLink(row.fixtureId, `${esc(row.homeTeamName)} × ${esc(row.awayTeamName)}`)}</td>
                <td>${value(row.basicResult.homeScore)} : ${value(row.basicResult.awayScore)}</td>
                <td>${snapshotAuditText(row.state)}${row.source.exportId == null ? "" : ` · #${num(row.source.exportId)} / Snapshot #${num(row.source.sourceSnapshotId)}`}</td>
                <td>${num(row.recordedPerformances.recorded_rows)} · ${num(row.recordedPerformances.rows_with_minutes)} · ${num(row.recordedPerformances.rows_with_rating)}</td></tr>`))}</details>
        <h3>${t("packages")}</h3><p class="data-note">${t("scope")}</p><p class="chart-note">${t("limited")}</p>
        ${operational.exports.length ? table([{ label: "ID / Capture" }, { label: t("packageState") }, { label: t("rows") }, { label: t("included") }], operational.exports.map((row) => `<tr><td>#${num(row.exportId)}${row.captureId ? `<br><small>${esc(row.captureId)}</small>` : ""}
                ${row.scope === "workspace_unassigned" ? `<br><small>${t("unassigned")}</small>` : ""}</td>
                <td>${esc(t(row.state))}${row.successorExportId == null ? "" : ` → #${num(row.successorExportId)}`}</td>
                <td>${value(row.participantRows)} · ${value(row.teamRows)}</td><td>${t(row.includedDetailedAtCutoff ? "yes" : "no")}</td></tr>`)) : `<p>${t("empty")}</p>`}
        ${operational.exportsTruncated ? `<p>${t("more")}</p>` : ""}
        <details><summary>${t("failures")} · ${num(operational.failures.length)}</summary>
        ${operational.failures.length ? `<ul>${operational.failures.map((row) => `<li>${esc(row.occurredAt)} · ${esc(row.fileName || "–")} · ${esc(row.message)}</li>`).join("")}</ul>` : `<p>${t("empty")}</p>`}</details>
        <button class="button" data-capture-diagnostics-download>${t("download")}</button>`;
}
function bindCaptureDiagnostics(panel, isCurrent, careerId, snapshotId) {
    const t = captureDiagnosticText;
    panel.insertAdjacentHTML("beforeend", `<h3>${t("title")}</h3><p>${t("intro")}</p>
        <button class="button" data-capture-diagnostics>${t("run")}</button><div data-capture-diagnostics-output role="status"></div>`);
    const button = panel.querySelector("[data-capture-diagnostics]");
    const output = panel.querySelector("[data-capture-diagnostics-output]");
    if (!button || !output)
        return;
    button.onclick = async () => {
        button.disabled = true;
        output.textContent = t("loading");
        try {
            const report = await api(`/api/careers/${careerId}/capture-diagnostics?snapshot_id=${snapshotId}`);
            if (!isCurrent() || !output.isConnected)
                return;
            if (report.version !== "atlas-capture-diagnostics-v1" || Number(report.careerId) !== careerId
                || Number(report.snapshotId) !== snapshotId)
                throw new Error(t("cutoff"));
            output.innerHTML = captureDiagnosticsMarkup(report);
            bindPlayerAndMatchLinks(output);
            const download = output.querySelector("[data-capture-diagnostics-download]");
            if (download)
                download.onclick = () => {
                    if (isCurrent() && output.isConnected)
                        downloadText(`atlas-capturas-${careerId}-snapshot-${snapshotId}.json`, JSON.stringify(report, null, 2), "application/json");
                };
        }
        catch (error) {
            if (isCurrent() && output.isConnected)
                output.innerHTML = `<p>${t("error")} ${esc(error.message)}</p>`;
        }
        finally {
            button.disabled = false;
        }
    };
}
function manualSeasonTitle(season) {
    const years = season.start_year && season.end_year ? `${season.start_year}/${String(season.end_year).slice(-2)}` : "";
    return years ? `${season.label} · ${years}` : season.label;
}
function manualSourceBadge() {
    return statusBadge("manual", "good");
}
function manualUpdated(value) {
    return value ? `<small class="manual-updated">Updated ${dateText(String(value).slice(0, 10))}</small>` : "";
}
function manualPreferenceKey() { return `project-atlas-tracker-manual-${state.careerId || "none"}`; }
function manualPreferences() {
    try {
        return JSON.parse(localStorage.getItem(manualPreferenceKey()) || "{}");
    }
    catch {
        return {};
    }
}
function saveManualPreferences(values) {
    localStorage.setItem(manualPreferenceKey(), JSON.stringify({ ...manualPreferences(), ...values }));
}
function bindManualKeyboard(form, saveNext) {
    form.addEventListener("keydown", event => {
        if (!(event.ctrlKey || event.metaKey) || event.key !== "Enter")
            return;
        event.preventDefault();
        if (event.shiftKey && saveNext instanceof HTMLButtonElement)
            saveNext.click();
        else
            form.requestSubmit();
    });
}
function bindUnknownFee(form) {
    const checkbox = $("[name='feeUnknown']", form);
    const input = $("[name='fee']", form);
    if (!checkbox || !input)
        return;
    const sync = () => { input.disabled = checkbox.checked; if (checkbox.checked)
        input.value = ""; };
    checkbox.addEventListener("change", sync);
    sync();
}
function manualFormActions(cancelLabel = "Cancel", saveNext = false) {
    return `<div class="manual-form-actions"><small>Ctrl+Enter saves${saveNext ? " · Ctrl+Shift+Enter saves and opens the next player" : ""}</small><button type="button" class="button" data-manual-cancel>${esc(cancelLabel)}</button>${saveNext ? `<button type="button" class="button" data-manual-save-next><span data-icon="save"></span>Save & next player</button>` : ""}<button type="submit" class="button primary"><span data-icon="save"></span>Save</button></div>`;
}
function manualPlayerPicker(name = "", playerId = "", requireLinked = false) {
    return `<label class="span-2 manual-player-field"><span>Player</span><div class="manual-player-picker"><input name="displayName" data-manual-player-search required value="${esc(name)}" placeholder="Enter at least two characters" autocomplete="off"><input type="hidden" name="playerEaId" value="${playerId ?? ""}"><div class="manual-player-results" data-manual-player-results hidden></div></div><small data-manual-player-selection>${playerId ? `Linked to EA ID ${num(playerId)}` : requireLinked ? "Choose a search result linked to an EA ID to save development." : "All players in the career are searched; custom names remain possible."}</small></label>`;
}
function manualSeasonForm(season) {
    const current = season || {};
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${season ? "Edit season" : "Create historical season"}</h3>
      <form id="manualSeasonForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}">
        <div class="manual-form-grid">
          <label><span>Season number</span><input name="seasonNumber" type="number" min="1" max="100" required value="${Number.isFinite(Number(current.season_index)) ? Number(current.season_index) + 1 : ""}" placeholder="1"></label>
          <label><span>Label</span><input name="label" required maxlength="120" value="${esc(current.label || "")}" placeholder="e.g. Season 1"></label>
          <label><span>Start year</span><input name="startYear" type="number" min="1900" max="2200" required value="${current.start_year ?? ""}" placeholder="2023"></label>
          <label><span>End year</span><input name="endYear" type="number" min="1900" max="2201" required value="${current.end_year ?? ""}" placeholder="2024"></label>
          <label class="span-2"><span>Managed club</span><input name="managedTeamName" list="manualTeamNames" value="${esc(current.managed_team_name || "")}" placeholder="Club name"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="3" maxlength="2000" placeholder="Optional">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}
function manualCompetitionForm(seasonId, competition) {
    const current = competition || {};
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${competition ? "Edit competition" : "Add competition"}</h3>
      <form id="manualCompetitionForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label><span>Type</span><select name="competitionType"><option value="league" ${current.competition_type === "league" ? "selected" : ""}>League</option><option value="cup" ${current.competition_type === "cup" ? "selected" : ""}>Cup</option><option value="supercup" ${current.competition_type === "supercup" ? "selected" : ""}>Supercup</option><option value="playoff" ${current.competition_type === "playoff" ? "selected" : ""}>Play-offs</option><option value="other" ${!current.competition_type || current.competition_type === "other" ? "selected" : ""}>Other</option></select></label>
          <label><span>Competition name</span><input name="competitionName" list="manualCompetitionNames" required value="${esc(current.competition_name || "")}" placeholder="z. B. 2. Bundesliga"></label>
          <label><span>League position</span><input name="finalPosition" type="number" min="1" max="999" value="${current.final_position ?? ""}" placeholder="league only"></label>
          <label><span>Final result</span><input name="resultText" maxlength="160" value="${esc(current.result_text || "")}" placeholder="e.g. Quarter-final / Winner"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}
function manualStatForm(seasonCompetitions, stat) {
    const current = stat || {};
    const selectedCompetition = Number(current.manual_competition_id || state.manualDraftCompetitionId || seasonCompetitions[0]?.id);
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${stat ? "Edit player statistics" : "Add player statistics"}</h3>
      <form id="manualStatForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}">
        <div class="manual-form-grid">
          <label class="span-2"><span>Competition</span><select name="competitionId" required>${seasonCompetitions.map(c => `<option value="${c.id}" ${selectedCompetition === Number(c.id) ? "selected" : ""}>${esc(c.competition_name)}</option>`).join("")}</select></label>
          ${manualPlayerPicker(current.display_name || "", current.player_ea_id)}
          <label><span>Matches</span><input name="appearances" type="number" min="0" max="999" value="${current.appearances ?? 0}"></label>
          <label><span>Goals</span><input name="goals" type="number" min="0" max="999" value="${current.goals ?? 0}"></label>
          <label><span>Assists</span><input name="assists" type="number" min="0" max="999" value="${current.assists ?? 0}"></label>
          <label><span>Clean sheets</span><input name="cleanSheets" type="number" min="0" max="999" value="${current.clean_sheets ?? 0}"></label>
          <label><span>Avg. rating</span><input name="averageRating" type="text" inputmode="decimal" value="${current.average_rating ?? ""}" placeholder="7,25"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="1000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions("Cancel", !stat)}
      </form></section>`;
}
function manualTransactionForm(seasonId, transaction) {
    const current = transaction || {};
    const prefs = manualPreferences();
    const counterparty = current.direction === "incoming" ? current.from_team_name : current.to_team_name;
    const counterpartyId = current.direction === "incoming" ? current.from_team_ea_id : current.to_team_ea_id;
    const defaultType = current.transaction_type || prefs.transactionType || "transfer";
    const defaultDirection = current.direction || prefs.direction || "incoming";
    const defaultCounterparty = counterparty || prefs.counterpartyTeamName || "";
    const feeUnknown = !transaction ? Boolean(prefs.feeUnknown) : current.fee == null;
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${transaction ? "Edit movement" : "Add transfer or loan"}</h3>
      <form id="manualTransactionForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label><span>Movement</span><select name="transactionType"><option value="transfer" ${defaultType !== "loan" ? "selected" : ""}>Transfer</option><option value="loan" ${defaultType === "loan" ? "selected" : ""}>Loan</option></select></label>
          <label><span>Direction</span><select name="direction"><option value="incoming" ${defaultDirection !== "outgoing" ? "selected" : ""}>Incoming</option><option value="outgoing" ${defaultDirection === "outgoing" ? "selected" : ""}>Outgoing</option></select></label>
          ${manualPlayerPicker(current.display_name || "", current.player_ea_id)}
          <label><span>Other club</span><input name="counterpartyTeamName" list="manualTeamNames" required value="${esc(defaultCounterparty)}" placeholder="selling / buying club"></label>
          <label><span>Other club-ID</span><input name="counterpartyTeamEaId" type="number" min="1" value="${counterpartyId ?? ""}"></label>
          <label><span>Fee</span><input name="fee" type="number" min="0" step="1" value="${current.fee ?? ""}" placeholder="in euros"></label>
          <label class="manual-check"><span>Fee known?</span><span><input name="feeUnknown" type="checkbox" ${feeUnknown ? "checked" : ""}> Unknown</span></label>
          <label><span>Date</span><input name="transactionDate" type="date" value="${esc(current.transaction_date || "")}"></label>
          <label><span>Loan end</span><input name="loanEndDate" type="date" value="${esc(current.loan_end_date || "")}"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions("Cancel", !transaction)}
      </form></section>`;
}
function manualLeagueFinishForm(seasonId, finish) {
    const current = finish || {};
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${finish ? "Edit league finish" : "Add league finish"}</h3>
      <form id="manualLeagueFinishForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label class="span-2"><span>Club</span><input name="teamName" list="manualTeamNames" required value="${esc(current.team_name || "")}" placeholder="Club name"></label>
          <label><span>Club EA ID</span><input name="teamEaId" type="number" min="1" value="${current.team_ea_id ?? ""}" placeholder="optional"></label>
          <label><span>League</span><input name="leagueName" list="manualLeagueNames" required value="${esc(current.league_name || "")}" placeholder="z. B. Bundesliga"></label>
          <label><span>League EA ID</span><input name="leagueEaId" type="number" min="1" value="${current.league_ea_id ?? ""}" placeholder="optional"></label>
          <label><span>Final position</span><input name="finalPosition" type="number" min="1" max="999" required value="${current.final_position ?? ""}" placeholder="1"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}
function manualDataLists(data) {
    return `<datalist id="manualTeamNames">${data.references.teams.map((t) => `<option value="${esc(t.team_name)}">EA-ID ${num(t.ea_team_id)}</option>`).join("")}</datalist>
      <datalist id="manualCompetitionNames">${data.references.competitions.map((c) => `<option value="${esc(c.competition_name)}">Object-ID ${num(c.competition_object_id)}</option>`).join("")}</datalist>
      <datalist id="manualLeagueNames">${data.references.leagues.map((l) => `<option value="${esc(l.league_name)}">EA-ID ${num(l.ea_league_id)}</option>`).join("")}</datalist>`;
}
function manualCompetitionSection(data, season, competitions) {
    const editing = state.manualEditKind === "competition" ? competitions.find(c => Number(c.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "competition" ? manualCompetitionForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="competition">Add competition</button></div>`}
      <section class="card"><header class="card-header"><h2>Competitions</h2><span>${manualSourceBadge()}</span></header>${competitions.length ? table([
        { label: "Competition" }, { label: "Type" }, { label: "Position", cls: "center" }, { label: "Result" }, { label: "Actions", sortable: false }
    ], competitions.map(c => `<tr><td><strong>${esc(c.competition_name)}</strong>${manualUpdated(c.updated_at)}</td><td>${statusBadge(c.competition_type)}</td><td class="center">${c.final_position ? `#${num(c.final_position)}` : "–"}</td><td>${esc(c.result_text || "–")}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="competition" data-id="${c.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="competitions" data-id="${c.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No competitions recorded yet.</span></div>`}</section>`;
}
function manualQuickStatsForm(competitions) {
    const selected = Number(state.manualDraftCompetitionId || manualPreferences().competitionId || competitions[0]?.id);
    const rows = Array.from({ length: 6 }, (_, index) => `<fieldset class="manual-quick-stat-row" data-quick-stat-row><legend>Row ${index + 1}</legend>${manualPlayerPicker()}<div class="quick-stat-numbers"><label><span>Apps</span><input name="appearances" type="number" min="0" max="999" value="0"></label><label><span>G</span><input name="goals" type="number" min="0" max="999" value="0"></label><label><span>A</span><input name="assists" type="number" min="0" max="999" value="0"></label><label><span>CS</span><input name="cleanSheets" type="number" min="0" max="999" value="0"></label><label><span>Avg.</span><input name="averageRating" inputmode="decimal" placeholder="7,25"></label></div></fieldset>`).join("");
    return `<section class="card pad manual-editor-card quick-entry-card"><div class="card-title-row"><div><h3 class="card-title">Quick entry</h3><span>Choose a competition and save several players in one pass.</span></div><button type="button" class="button" data-manual-quick-toggle>Close</button></div><form id="manualQuickStatsForm"><label class="quick-entry-competition"><span>Competition for all rows</span><select name="competitionId">${competitions.map(c => `<option value="${c.id}" ${Number(c.id) === selected ? "selected" : ""}>${esc(c.competition_name)}</option>`).join("")}</select></label><div class="manual-quick-stat-grid">${rows}</div><div class="manual-form-actions"><small>Empty rows are skipped · Ctrl+Enter saves all completed rows</small><button type="submit" class="button primary">Save all completed rows</button></div></form></section>`;
}
function manualStatsSection(data, season, competitions, stats) {
    const editing = state.manualEditKind === "stat" ? stats.find(s => Number(s.id) === Number(state.manualEditId)) : undefined;
    const form = competitions.length ? manualStatForm(competitions, editing) : `<div class="card pad"><span class="muted">Create at least one competition first.</span></div>`;
    return `${state.manualQuickEntry && competitions.length ? manualQuickStatsForm(competitions) : state.manualEditKind === "stat" ? form : `<div class="manual-section-actions"><button class="button" data-manual-quick-toggle ${competitions.length ? "" : "disabled"}>Quick entry</button><button class="button primary" data-manual-new="stat" ${competitions.length ? "" : "disabled"}>Add individual statistics</button></div>`}
      <section class="card"><header class="card-header"><h2>Player statistics by competition</h2><span>${manualSourceBadge()}</span></header>${stats.length ? table([
        { label: "Player" }, { label: "Competition" }, { label: "Apps", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "CS", cls: "num" }, { label: "Avg. rating", cls: "num" }, { label: "Actions", sortable: false }
    ], stats.map(s => `<tr><td>${s.player_ea_id ? `<strong>${playerLink(s.player_ea_id, s.display_name)}</strong><small>EA-ID ${num(s.player_ea_id)}</small>` : `<strong>${esc(s.display_name)}</strong><small class="manual-unlinked">not linked</small>`}${manualUpdated(s.updated_at)}</td><td>${esc(s.competition_name)}</td><td class="num">${num(s.appearances)}</td><td class="num">${num(s.goals)}</td><td class="num">${num(s.assists)}</td><td class="num">${num(s.clean_sheets)}</td><td class="num">${ratingValue(s.average_rating, true)}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="stat" data-id="${s.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="stats" data-id="${s.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No player statistics recorded yet.</span></div>`}</section>`;
}
function manualTransactionsSection(season, transactions) {
    const editing = state.manualEditKind === "transaction" ? transactions.find(t => Number(t.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "transaction" ? manualTransactionForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="transaction">Add transfer or loan</button></div>`}
      <section class="card"><header class="card-header"><h2>Transfers and loans</h2><span>${manualSourceBadge()}</span></header>${transactions.length ? table([
        { label: "Player" }, { label: "Type" }, { label: "Direction" }, { label: "From" }, { label: "To" }, { label: "Fee", cls: "num" }, { label: "Date" }, { label: "Actions", sortable: false }
    ], transactions.map(t => `<tr><td><strong>${t.player_ea_id ? playerLink(t.player_ea_id, t.display_name) : esc(t.display_name)}</strong>${t.player_ea_id ? `<small>EA-ID ${num(t.player_ea_id)}</small>` : `<small class="manual-unlinked">not linked</small>`}${manualUpdated(t.updated_at)}</td><td>${statusBadge(t.transaction_type === "loan" ? "Loan" : "Transfer")}</td><td>${statusBadge(t.direction === "incoming" ? "Incoming" : "Outgoing", t.direction === "incoming" ? "good" : "")}</td><td>${esc(t.from_team_name || "–")}</td><td>${esc(t.to_team_name || "–")}</td><td class="num">${t.fee === null || t.fee === undefined ? "–" : money(t.fee)}</td><td>${t.transaction_date ? dateText(t.transaction_date) : "–"}${t.loan_end_date ? `<small>until ${dateText(t.loan_end_date)}</small>` : ""}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="transaction" data-id="${t.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="transactions" data-id="${t.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No transfers or loans recorded yet.</span></div>`}</section>`;
}
function manualLeagueFinishesSection(season, finishes) {
    const editing = state.manualEditKind === "league-finish" ? finishes.find(f => Number(f.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "league-finish" ? manualLeagueFinishForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="league-finish">Add league finish</button></div>`}
      <section class="card"><header class="card-header"><h2>League finishes aller clubs</h2><span>${manualSourceBadge()}</span></header>${finishes.length ? table([
        { label: "Club" }, { label: "League" }, { label: "Position", cls: "center" }, { label: "Source" }, { label: "Actions", sortable: false }
    ], finishes.map(f => `<tr><td><strong>${f.team_ea_id ? clubLink(f.team_ea_id, f.team_name) : esc(f.team_name)}</strong>${manualUpdated(f.updated_at)}</td><td>${esc(f.league_name)}</td><td class="center"><strong>#${num(f.final_position)}</strong></td><td>${statusBadge("Manual", "good")}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="league-finish" data-id="${f.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="league-finishes" data-id="${f.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No league finishes for other clubs recorded yet.</span></div>`}</section>`;
}
function manualChangesSection(data) {
    const labels = { season: "Season", competition: "Competition", player_stat: "Player statistics", transaction: "Transfer/loan", league_finish: "League finish", season_award: "Season award", season_report: "Season note" };
    return `<section class="card"><header class="card-header"><h2>Change log</h2><span>${num(data.changes.length)} entries</span></header>${data.changes.length ? table([
        { label: "Zeit" }, { label: "Aktion" }, { label: "Bereich" }, { label: "Datensatz" }
    ], data.changes.map((c) => `<tr><td>${esc(c.occurred_at)}</td><td>${statusBadge(c.action)}</td><td>${esc(labels[c.entity_type] || c.entity_type)}</td><td class="mono">#${num(c.entity_id)}</td></tr>`)) : `<div class="card-body"><span class="muted">No manual changes yet.</span></div>`}</section>`;
}
async function renderManualData(isCurrent) {
    const data = await api(`/api/careers/${state.careerId}/manual-data`);
    if (!isCurrent())
        return;
    const clubNames = state.manualTab === "club-names" ? await api(`/api/careers/${state.careerId}/club-names`) : null;
    if (!isCurrent())
        return;
    if (!state.manualSeasonId || !data.seasons.some(s => Number(s.id) === Number(state.manualSeasonId)))
        state.manualSeasonId = data.seasons.length ? Number(data.seasons[0].id) : null;
    const season = data.seasons.find(s => Number(s.id) === Number(state.manualSeasonId));
    const competitions = data.competitions.filter(c => Number(c.manual_season_id) === Number(state.manualSeasonId));
    const stats = data.stats.filter(s => Number(s.manual_season_id) === Number(state.manualSeasonId));
    const transactions = data.transactions.filter(t => Number(t.manual_season_id) === Number(state.manualSeasonId));
    const leagueFinishes = data.leagueFinishes.filter(f => Number(f.manual_season_id) === Number(state.manualSeasonId));
    const totals = { seasons: data.seasons.length, competitions: data.competitions.length, stats: data.stats.length, transactions: data.transactions.length, leagueFinishes: data.leagueFinishes.length };
    const seasonEditing = state.manualEditKind === "season" ? data.seasons.find(s => Number(s.id) === Number(state.manualEditId)) : undefined;
    let main = "";
    if (state.manualTab === "season-review")
        main = manualSeasonReviewSection(data);
    else if (state.manualTab === "club-names")
        main = manualClubNamesSection(clubNames);
    else if (state.manualTab === "development")
        main = manualDevelopmentEditor(data);
    else if (!season)
        main = manualSeasonForm(seasonEditing);
    else if (state.manualEditKind === "season")
        main = manualSeasonForm(state.manualEditId ? seasonEditing : undefined);
    else {
        const tabs = [["competitions", "Competitions"], ["league-finishes", "League finishes"], ["stats", "Player statistics"], ["transactions", "Transfers & loans"], ["changes", "Changes"]];
        let section = manualCompetitionSection(data, season, competitions);
        if (state.manualTab === "league-finishes")
            section = manualLeagueFinishesSection(season, leagueFinishes);
        if (state.manualTab === "stats")
            section = manualStatsSection(data, season, competitions, stats);
        if (state.manualTab === "transactions")
            section = manualTransactionsSection(season, transactions);
        if (state.manualTab === "changes")
            section = manualChangesSection(data);
        const uniquePlayers = new Set(stats.map(s => s.player_ea_id ? `ea:${s.player_ea_id}` : `name:${String(s.display_name).toLowerCase()}`)).size;
        const transfers = transactions.filter(t => t.transaction_type === "transfer").length;
        const loans = transactions.filter(t => t.transaction_type === "loan").length;
        main = `<section class="card manual-season-head"><div><p>HISTORICAL SEASON</p><h2>${esc(manualSeasonTitle(season))}</h2><span>${esc(season.managed_team_name || "Club not specified")}</span></div><div class="row-actions"><button class="button" data-manual-edit="season" data-id="${season.id}">Edit season</button><button class="button danger" data-manual-delete="seasons" data-id="${season.id}">Delete season</button></div></section>
          <div class="grid metrics manual-completeness">${metric("Competitions", num(competitions.length), "recorded")}${metric("Player", num(uniquePlayers), "with statistics", "green")}${metric("Statistic rows", num(stats.length), "player × competition", "blue")}${metric("Transfers / loans", `${transfers} / ${loans}`, "movements", "amber")}${metric("League finishes", num(leagueFinishes.length), "clubs")}</div>
          <div class="tabbar manual-tabs">${tabs.map(([key, label]) => `<button data-manual-tab="${key}" class="${state.manualTab === key ? "active" : ""}">${label}</button>`).join("")}</div>${section}`;
    }
    content.innerHTML = `<div class="content-inner wide">${pageHead("Historical data", "Add old seasons manually without changing imported snapshots", `<button class="button" data-manual-backup>Back up database</button><button class="button primary" data-manual-new="season">New season</button>`)}
      <div class="tabbar manual-tabs">${[["competitions", "Historical seasons"], ["development", "Development"], ["club-names", "Club names"], ["season-review", "Season review & awards"]].map(([key, label]) => `<button data-manual-tab="${key}" class="${state.manualTab === key ? "active" : ""}">${label}</button>`).join("")}</div>
      <div class="manual-safety-note card"><strong>Separate data source</strong><span>All entries on this page are marked as manual. Snapshot data remains unchanged.</span><span>${data.backups.length ? `Latest backup: ${esc(data.backups[0].name)}` : "No backup available yet"}</span></div>
      <div class="grid metrics">${metric("Seasons", num(totals.seasons), "maintained manually", "green")}${metric("Competitions", num(totals.competitions), "leagues and cups", "blue")}${metric("Statistic rows", num(totals.stats), "player × competition")}${metric("Movements", num(totals.transactions), "transfers and loans", "amber")}${metric("League finishes", num(totals.leagueFinishes), "clubs")}</div>
      ${["development", "club-names", "season-review"].includes(state.manualTab) ? `<main class="manual-main">${main}</main>` : `<div class="manual-layout"><aside class="card manual-season-list"><header class="card-header"><h2>Seasons</h2></header><div class="manual-season-buttons">${data.seasons.map(s => `<button data-manual-season="${s.id}" class="${Number(s.id) === Number(state.manualSeasonId) ? "active" : ""}"><strong>${esc(manualSeasonTitle(s))}</strong><span>${esc(s.managed_team_name || "Club unspecified")}</span><small>${num(s.competition_count)} Competitions · ${num(s.stat_count)} statistics · ${num(s.transaction_count)} movements · ${num(s.league_finish_count)} finishes</small></button>`).join("") || `<span class="muted">No historical season yet.</span>`}</div></aside><main class="manual-main">${main}</main></div>`}${manualDataLists(data)}</div>`;
    bindManualData(data);
    if (state.manualTab === "development")
        bindManualDevelopmentEditor(data);
    if (state.manualTab === "club-names")
        bindManualClubNames();
    if (state.manualTab === "season-review")
        bindManualSeasonReview(data);
}
function formPayload(form) {
    const payload = {};
    new FormData(form).forEach((value, key) => payload[key] = typeof value === "string" ? value.trim() : value);
    return payload;
}
function resolveManualReference(data, kind, name) {
    const needle = name.trim().toLocaleLowerCase("de");
    const rows = kind === "team" ? data.references.teams : kind === "competition" ? data.references.competitions : data.references.leagues;
    const field = kind === "team" ? "team_name" : kind === "competition" ? "competition_name" : "league_name";
    return rows.find((row) => String(row[field] || "").trim().toLocaleLowerCase("de") === needle);
}
async function saveManualForm(entity, form, data, keepOpen = false) {
    const payload = formPayload(form);
    if (entity === "seasons") {
        payload.seasonIndex = Number(payload.seasonNumber) - 1;
        const team = resolveManualReference(data, "team", String(payload.managedTeamName || ""));
        if (team)
            payload.managedTeamEaId = team.ea_team_id;
    }
    if (entity === "competitions") {
        const ref = resolveManualReference(data, "competition", String(payload.competitionName || ""));
        if (ref) {
            payload.competitionObjectId = ref.competition_object_id;
            payload.staticCompetitionId = ref.static_competition_id;
        }
    }
    if (entity === "transactions") {
        const team = resolveManualReference(data, "team", String(payload.counterpartyTeamName || ""));
        if (team && !payload.counterpartyTeamEaId)
            payload.counterpartyTeamEaId = team.ea_team_id;
        saveManualPreferences({
            transactionType: payload.transactionType,
            direction: payload.direction,
            counterpartyTeamName: payload.counterpartyTeamName,
            feeUnknown: Boolean(payload.feeUnknown),
        });
    }
    if (entity === "league-finishes") {
        const team = resolveManualReference(data, "team", String(payload.teamName || ""));
        const league = resolveManualReference(data, "league", String(payload.leagueName || ""));
        if (team && !payload.teamEaId)
            payload.teamEaId = team.ea_team_id;
        if (league && !payload.leagueEaId)
            payload.leagueEaId = league.ea_league_id;
    }
    const saved = await api(`/api/careers/${state.careerId}/manual-data/${entity}/save`, { method: "POST", body: JSON.stringify(payload) });
    if (entity === "seasons")
        state.manualSeasonId = Number(saved.id);
    if (entity === "stats")
        state.manualDraftCompetitionId = Number(payload.competitionId);
    state.manualEditKind = keepOpen && entity === "stats" ? "stat" : keepOpen && entity === "transactions" ? "transaction" : null;
    state.manualEditId = null;
    clearApiCache();
    toast(saved.upsertedExisting ? "Existing record updated" : "Manual data saved");
    await render(false);
    if (keepOpen)
        $(entity === "stats" ? "#manualStatForm [name='displayName']" : "#manualTransactionForm [name='displayName']", content)?.focus();
    return saved;
}
function bindManualPlayerPicker(form) {
    const input = $("[data-manual-player-search]", form);
    const hidden = $("[name='playerEaId']", form);
    const results = $("[data-manual-player-results]", form);
    const selection = $("[data-manual-player-selection]", form);
    if (!input || !hidden || !results || !selection)
        return;
    let timer = 0;
    let request = 0;
    const close = () => { results.hidden = true; results.innerHTML = ""; };
    input.addEventListener("input", () => {
        hidden.value = "";
        selection.textContent = "Custom name – not linked to an EA ID yet.";
        window.clearTimeout(timer);
        const query = input.value.trim();
        if (query.length < 2) {
            close();
            return;
        }
        const currentRequest = ++request;
        timer = window.setTimeout(async () => {
            try {
                const rows = await api(`/api/careers/${state.careerId}/players/search?q=${encodeURIComponent(query)}&limit=40`);
                if (currentRequest !== request)
                    return;
                results.innerHTML = rows.length ? rows.map(row => `<button type="button" data-player-result data-id="${row.ea_player_id ?? ""}" data-name="${esc(row.display_name)}"><strong>${esc(row.display_name)}</strong><span>${row.primary_position ? positionBadge(row.primary_position) : statusBadge("manual")} ${row.overall ? overallBadge(row.overall) : ""}</span><small>${esc(row.team_name || (row.source === "manual" ? "Recorded manually" : "Unknown club"))}${row.ea_player_id ? ` · EA-ID ${num(row.ea_player_id)}` : ""}</small></button>`).join("") : `<span class="muted">No matches. The name can still be saved as entered.</span>`;
                results.hidden = false;
                $$("[data-player-result]", results).forEach(button => button.onclick = () => {
                    input.value = button.dataset.name || "";
                    hidden.value = button.dataset.id || "";
                    selection.textContent = hidden.value ? `Linked to EA ID ${hidden.value}` : "Manually entered player name";
                    close();
                });
            }
            catch (error) {
                close();
            }
        }, 180);
    });
    input.addEventListener("blur", () => window.setTimeout(close, 180));
}
function bindManualData(data) {
    $$("[data-manual-season]", content).forEach(button => button.onclick = async () => { state.manualSeasonId = Number(button.dataset.manualSeason); state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$("[data-manual-tab]", content).forEach(button => button.onclick = async () => { state.manualTab = button.dataset.manualTab || "competitions"; state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$("[data-manual-new]", content).forEach(button => button.onclick = async () => { state.manualEditKind = button.dataset.manualNew || null; state.manualEditId = null; if (state.manualEditKind === "season")
        state.manualTab = "competitions"; await render(false); });
    $$("[data-manual-quick-toggle]", content).forEach(button => button.onclick = async () => { state.manualQuickEntry = !state.manualQuickEntry; state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$("[data-manual-edit]", content).forEach(button => button.onclick = async () => { state.manualEditKind = button.dataset.manualEdit || null; state.manualEditId = Number(button.dataset.id); await render(false); });
    $$("[data-manual-cancel]", content).forEach(button => button.onclick = async () => { state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$("[data-manual-delete]", content).forEach(button => button.onclick = async () => {
        const entity = button.dataset.manualDelete || "";
        if (!confirm("Delete this manual record? Related manual entries will also be removed."))
            return;
        try {
            await api(`/api/careers/${state.careerId}/manual-data/${entity}/delete`, { method: "POST", body: JSON.stringify({ id: Number(button.dataset.id) }) });
            if (entity === "seasons" && Number(button.dataset.id) === Number(state.manualSeasonId))
                state.manualSeasonId = null;
            state.manualEditKind = null;
            state.manualEditId = null;
            clearApiCache();
            toast("Manual record deleted");
            await render(false);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        }
    });
    $$("[data-manual-backup]", content).forEach(button => button.onclick = async () => {
        try {
            const result = await api("/api/backups/create", { method: "POST", body: JSON.stringify({ label: "manual_history" }) });
            clearApiCache();
            toast(`Backup created: ${result.name}`);
            await render(false);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        }
    });
    const seasonForm = $("#manualSeasonForm", content);
    if (seasonForm)
        seasonForm.onsubmit = async (event) => { event.preventDefault(); try {
            await saveManualForm("seasons", seasonForm, data);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } };
    const competitionForm = $("#manualCompetitionForm", content);
    if (competitionForm)
        competitionForm.onsubmit = async (event) => { event.preventDefault(); try {
            await saveManualForm("competitions", competitionForm, data);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } };
    const statForm = $("#manualStatForm", content);
    if (statForm) {
        bindManualPlayerPicker(statForm);
        $("[name='competitionId']", statForm)?.addEventListener("change", event => state.manualDraftCompetitionId = Number(event.target.value));
        statForm.onsubmit = async (event) => { event.preventDefault(); try {
            await saveManualForm("stats", statForm, data);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } };
        $("[data-manual-save-next]", statForm)?.addEventListener("click", async () => { try {
            await saveManualForm("stats", statForm, data, true);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } });
    }
    const quickStatsForm = $("#manualQuickStatsForm", content);
    if (quickStatsForm) {
        const competition = $("[name='competitionId']", quickStatsForm);
        $$("[data-quick-stat-row]", quickStatsForm).forEach(row => bindManualPlayerPicker(row));
        competition?.addEventListener("change", () => { state.manualDraftCompetitionId = Number(competition.value); saveManualPreferences({ competitionId: Number(competition.value) }); });
        quickStatsForm.onsubmit = async (event) => {
            event.preventDefault();
            const rows = $$("[data-quick-stat-row]", quickStatsForm);
            const payloads = rows.map(row => ({
                competitionId: Number(competition?.value),
                playerEaId: $("[name='playerEaId']", row)?.value || null,
                displayName: $("[name='displayName']", row)?.value.trim() || "",
                appearances: $("[name='appearances']", row)?.value || "0",
                goals: $("[name='goals']", row)?.value || "0",
                assists: $("[name='assists']", row)?.value || "0",
                cleanSheets: $("[name='cleanSheets']", row)?.value || "0",
                averageRating: $("[name='averageRating']", row)?.value || null,
            })).filter(row => row.displayName);
            if (!payloads.length) {
                toast("Complete at least one player row");
                return;
            }
            try {
                for (const payload of payloads)
                    await api(`/api/careers/${state.careerId}/manual-data/stats/save`, { method: "POST", body: JSON.stringify(payload) });
                state.manualDraftCompetitionId = Number(competition?.value);
                saveManualPreferences({ competitionId: state.manualDraftCompetitionId });
                clearApiCache();
                toast(`${payloads.length} statistics row${payloads.length === 1 ? "" : "n"} saved`);
                await render(false);
            }
            catch (error) {
                toast(error instanceof Error ? error.message : String(error));
            }
        };
        bindManualKeyboard(quickStatsForm);
    }
    const transactionForm = $("#manualTransactionForm", content);
    if (transactionForm) {
        bindManualPlayerPicker(transactionForm);
        bindUnknownFee(transactionForm);
        transactionForm.onsubmit = async (event) => { event.preventDefault(); try {
            await saveManualForm("transactions", transactionForm, data);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } };
        const saveNext = $("[data-manual-save-next]", transactionForm);
        saveNext?.addEventListener("click", async () => { try {
            await saveManualForm("transactions", transactionForm, data, true);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } });
        bindManualKeyboard(transactionForm, saveNext);
    }
    const leagueFinishForm = $("#manualLeagueFinishForm", content);
    if (leagueFinishForm)
        leagueFinishForm.onsubmit = async (event) => { event.preventDefault(); try {
            await saveManualForm("league-finishes", leagueFinishForm, data);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        } };
    [seasonForm, competitionForm, statForm, leagueFinishForm].forEach(form => { if (form)
        bindManualKeyboard(form, $("[data-manual-save-next]", form)); });
}
function developmentStageLabel(row) {
    return row.stage_label || { season_start: "Season start", season_mid: "Mid-season", season_end: "Season end", custom: "Custom point" }[row.stage] || "Custom point";
}
function manualDevelopmentEditor(data) {
    const editor = { seasons: data.developmentSeasons || data.seasons, development: data.developments || [] };
    if (!editor.seasons?.length)
        return `<section class="card pad"><h3 class="card-title">Add historical development</h3><p class="muted">No imported or manual season is available for this career yet.</p></section>`;
    const prefs = manualPreferences();
    return `<section class="card pad manual-editor-card player-development-editor"><h3 class="card-title">Add OVR and POT</h3><p class="muted">Historical maintenance across this career. Choose the player and season explicitly; imported snapshots remain unchanged.</p>
      <form id="playerDevelopmentForm" class="manual-form"><input type="hidden" name="id">
        <div class="manual-form-grid">${manualPlayerPicker("", "", true)}<label><span>Season</span><select name="seasonSelection">${editor.seasons.map((s) => { const value = s.selection_value || `manual:${s.id}`; return `<option value="${esc(value)}" ${String(value) === String(prefs.developmentSeasonSelection || "") ? "selected" : ""}>${esc(manualSeasonTitle(s))} · ${esc(s.source_label || "Season")}</option>`; }).join("")}</select></label><label><span>Point</span><select name="stage"><option value="season_start" ${prefs.developmentStage === "season_start" ? "selected" : ""}>Season start</option><option value="season_mid" ${prefs.developmentStage === "season_mid" ? "selected" : ""}>Mid-season</option><option value="season_end" ${prefs.developmentStage === "season_end" ? "selected" : ""}>Season end</option><option value="custom" ${prefs.developmentStage === "custom" ? "selected" : ""}>Custom date</option></select></label><label><span>Label</span><input name="stageLabel" maxlength="80" placeholder="e.g. before the winter break"></label><label><span>Effective date</span><input name="effectiveDate" type="date"><small>Optional for standard points.</small></label><label><span>OVR</span><input name="overall" type="number" min="1" max="99" required value=""></label><label><span>POT</span><input name="potential" type="number" min="1" max="99" required value=""></label><label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="1000"></textarea></label></div>
        <div class="manual-form-actions"><small>Ctrl+Enter saves</small><button type="button" class="button" data-player-development-reset>Clear</button><button type="submit" class="button primary"><span data-icon="save"></span>Save development</button></div></form>
      ${editor.development?.length ? `<div class="player-manual-existing"><h4>Manual development points</h4>${table([{ label: "Player" }, { label: "Season" }, { label: "Point" }, { label: "Effective date" }, { label: "OVR", cls: "center" }, { label: "POT", cls: "center" }, { label: "Actions", sortable: false }], editor.development.map((row) => `<tr><td>${esc(row.display_name)}<small>${row.player_ea_id ? `EA ID ${num(row.player_ea_id)}` : "Manual"}</small></td><td>${esc(row.season_label)}</td><td>${esc(developmentStageLabel(row))}</td><td>${dateText(row.effective_date)}</td><td class="center">${overallBadge(row.overall)}</td><td class="center">${overallBadge(row.potential)}</td><td><button class="entity-link" data-player-development-edit="${row.id}">Edit</button> <button class="entity-link danger-link" data-player-development-delete="${row.id}">Delete</button></td></tr>`))}</div>` : ""}
    </section>`;
}
function bindManualDevelopmentEditor(data) {
    const editor = { development: data.developments || [] };
    const form = $("#playerDevelopmentForm", content);
    if (!form)
        return;
    bindManualPlayerPicker(form);
    const setPlayer = (name, id) => {
        $("[name='displayName']", form).value = name;
        $("[name='playerEaId']", form).value = id == null ? "" : String(id);
        $("[data-manual-player-selection]", form).textContent = id ? `Linked to EA ID ${num(id)}` : "Manually entered player name";
    };
    const stageSelect = $("[name='stage']", form);
    const labelInput = $("[name='stageLabel']", form);
    const dateInput = $("[name='effectiveDate']", form);
    const updateStage = () => {
        const defaults = { season_start: "Season start", season_mid: "Mid-season", season_end: "Season end" };
        if (stageSelect.value !== "custom" && (!labelInput.value || Object.values(defaults).includes(labelInput.value)))
            labelInput.value = defaults[stageSelect.value] || "";
        dateInput.required = stageSelect.value === "custom";
    };
    const seasonSelection = $("[name='seasonSelection']", form);
    stageSelect.onchange = () => { updateStage(); saveManualPreferences({ developmentStage: stageSelect.value }); };
    seasonSelection.onchange = () => saveManualPreferences({ developmentSeasonSelection: seasonSelection.value });
    const reset = () => {
        ($("[name='id']", form)).value = "";
        setPlayer("", null);
        stageSelect.value = "season_start";
        labelInput.value = "Season start";
        dateInput.value = "";
        ($("[name='overall']", form)).value = "";
        ($("[name='potential']", form)).value = "";
        ($("[name='notes']", form)).value = "";
        updateStage();
    };
    updateStage();
    $("[data-player-development-reset]", form).onclick = reset;
    $$("[data-player-development-edit]", content).forEach(button => button.onclick = () => {
        const row = editor.development.find((item) => Number(item.id) === Number(button.dataset.playerDevelopmentEdit));
        if (!row)
            return;
        setPlayer(row.display_name || "", row.player_ea_id);
        ($("[name='id']", form)).value = String(row.id);
        ($("[name='seasonSelection']", form)).value = `manual:${row.manual_season_id}`;
        stageSelect.value = row.stage;
        labelInput.value = developmentStageLabel(row);
        dateInput.value = row.effective_date || "";
        ($("[name='overall']", form)).value = String(row.overall);
        ($("[name='potential']", form)).value = String(row.potential);
        ($("[name='notes']", form)).value = row.notes || "";
        updateStage();
        form.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    $$("[data-player-development-delete]", content).forEach(button => button.onclick = async () => {
        if (!confirm("Delete this manual development point?"))
            return;
        try {
            await api(`/api/careers/${state.careerId}/manual-data/development/delete`, { method: "POST", body: JSON.stringify({ id: Number(button.dataset.playerDevelopmentDelete) }) });
            clearApiCache();
            toast("Development point deleted");
            await render(false);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        }
    });
    form.onsubmit = async (event) => {
        event.preventDefault();
        if (!Number($("[name='playerEaId']", form).value)) {
            toast("Choose a player linked to an EA ID before saving development.");
            return;
        }
        try {
            const payload = formPayload(form);
            saveManualPreferences({ developmentStage: payload.stage, developmentSeasonSelection: payload.seasonSelection });
            const saved = await api(`/api/careers/${state.careerId}/manual-data/development/save`, { method: "POST", body: JSON.stringify(payload) });
            clearApiCache();
            toast(saved.upsertedExisting ? "Existing development point updated" : "Development point saved");
            await render(false);
        }
        catch (error) {
            toast(error instanceof Error ? error.message : String(error));
        }
    };
    bindManualKeyboard(form);
}
function manualClubNameEditor(item) {
    return `<section class="card pad club-name-editor"><div class="card-title-row"><div><h3 class="card-title">Club name in Tracker</h3><span>Snapshot name: ${esc(item.originalName)}</span></div>${item.overridden ? statusBadge("Manually adjusted", "good") : statusBadge("Snapshot")}</div><form data-club-name-form class="manual-form"><input type="hidden" name="eaTeamId" value="${esc(String(item.eaTeamId))}"><div class="manual-form-grid"><label class="span-2"><span>Display club name</span><input name="displayName" required maxlength="120" value="${esc(item.displayName)}"></label><label class="span-2"><span>Note</span><input name="note" maxlength="300" value="${esc(item.note || "")}" placeholder="e.g. licensed or modded name"></label></div><div class="manual-form-actions">${item.overridden ? `<button type="button" class="button" data-club-name-reset="${esc(String(item.eaTeamId))}">Reset to snapshot name</button>` : ""}<button type="submit" class="button primary">Save club name</button></div></form></section>`;
}
function manualClubNamesSection(data) {
    const items = data?.items || [];
    if (!items.length)
        return '<section class="card pad"><h3 class="card-title">Club names</h3><p>No observed clubs are available for this career.</p></section>';
    const requested = state.manualClubNameId ?? Number(currentSnapshot()?.managed_team_ea_id);
    const item = items.find((row) => Number(row.eaTeamId) === requested) || items[0];
    state.manualClubNameId = Number(item.eaTeamId);
    return `<section class="card pad"><h3 class="card-title">Club names</h3><p class="data-note">Display names apply across this career. Imported club names remain unchanged; this administration is independent of the selected snapshot.</p><label>Club<select data-manual-club-name>${items.map((row) => `<option value="${row.eaTeamId}" ${Number(row.eaTeamId) === state.manualClubNameId ? "selected" : ""}>${esc(row.displayName)} · EA ID ${num(row.eaTeamId)}</option>`).join("")}</select></label></section>${manualClubNameEditor(item)}`;
}
function bindManualClubNames() {
    const careerId = state.careerId;
    const select = $('[data-manual-club-name]', content);
    if (select)
        select.onchange = async () => { state.manualClubNameId = Number(select.value); await render(false); };
    const refresh = async () => {
        if (state.careerId !== careerId)
            return;
        const careers = await api('/api/careers');
        if (state.careerId !== careerId)
            return;
        state.careers = careers;
        await loadSnapshots(true);
        if (state.careerId !== careerId)
            return;
        fillSelectors();
        updateSystemUi();
        await render(false);
    };
    const form = $('[data-club-name-form]', content);
    if (form)
        form.onsubmit = async (event) => {
            event.preventDefault();
            const fd = new FormData(form), teamId = Number(fd.get('eaTeamId')), displayName = String(fd.get('displayName') || '').trim();
            try {
                await api(`/api/careers/${careerId}/club-names/save`, { method: 'POST', body: JSON.stringify({ eaTeamId: teamId, displayName, note: fd.get('note') }) });
                clearApiCache();
                if (state.careerId === careerId) {
                    applyClubAliasLocally(teamId, displayName);
                    toast(`Club name applied: ${displayName}`);
                }
                await refresh();
            }
            catch (error) {
                if (state.careerId === careerId)
                    toast(error instanceof Error ? error.message : String(error));
            }
        };
    $$('[data-club-name-reset]', content).forEach(button => button.onclick = async () => {
        if (!confirm('Remove the custom club name?'))
            return;
        try {
            await api(`/api/careers/${careerId}/club-names/delete`, { method: 'POST', body: JSON.stringify({ eaTeamId: Number(button.dataset.clubNameReset) }) });
            clearApiCache();
            if (state.careerId === careerId)
                toast('Snapshot club name restored');
            await refresh();
        }
        catch (error) {
            if (state.careerId === careerId)
                toast(error instanceof Error ? error.message : String(error));
        }
    });
}
function seasonAwardEditor(report) {
    const manual = report?.manual || {}, categories = manual.categories || [], transfers = manual.transfers || [];
    if (!report?.awards_available)
        return `<section class="card pad award-editor-locked"><h3 class="card-title">Custom awards</h3><p>Season awards can be assigned only after the final match of the season.</p><small>${esc(report?.completion?.label || "Season end not confirmed")}</small></section>`;
    return `<form class="card pad season-award-editor manual-form" data-season-award-form><input type="hidden" name="id"><div class="card-title-row"><h3 class="card-title">Assign custom award</h3><span>does not change the Tracker evaluation</span></div><div class="form-grid three"><label><span>Category</span><select name="awardKey">${categories.map((c) => `<option value="${esc(c.key)}">${esc(c.label)}</option>`).join("")}</select></label><label><span>Custom award name</span><input name="awardLabel" placeholder="only for Custom award"></label>${manualPlayerPicker()}<label><span>Related manual transfer</span><select name="relatedTransactionId"><option value="">None</option>${transfers.filter((t) => t.id).map((t) => `<option value="${t.id}">${esc(t.display_name)} · ${esc(t.from_team_name || "–")} → ${esc(t.to_team_name || "–")}${t.fee != null ? ` · ${money(t.fee)}` : ""}</option>`).join("")}</select></label><label class="span-3"><span>Reason / note</span><textarea name="reason" rows="3" placeholder="Why does this player receive the award?"></textarea></label></div><div class="row-actions"><button class="button primary" type="submit">Save award</button><button class="button" type="button" data-manual-award-clear>Clear form</button></div></form>`;
}
function manualSeasonReviewContext(data) {
    const seasons = data.reportSeasons || [];
    const previous = state.manualReportSeasonSelection.split(":");
    const season = seasons.find(s => s.selection_value === state.manualReportSeasonSelection)
        || (previous[0] === "snapshot" ? seasons.find(s => Number(s.season_index) === Number(previous[1]) && Number(s.start_year) === Number(previous[2])) : null)
        || seasons.find(s => Number(s.season_index) === Number(currentSnapshot()?.season_index)) || seasons[0];
    if (!season)
        return null;
    state.manualReportSeasonSelection = season.selection_value;
    const id = Number(season.id);
    const awards = (data.seasonAwards || []).filter(row => Number(row.manual_season_id) === id);
    const related = new Set(awards.map(row => Number(row.related_transaction_id)));
    return { season, report: { awards_available: season.awardsAllowed === true, completion: { label: season.awardsReason },
            manual: { awards,
                summaryNote: (data.seasonReports || []).find(row => Number(row.manual_season_id) === id)?.summary_note || "",
                categories: data.awardCategories || [],
                transfers: data.transactions.filter(row => Number(row.manual_season_id) === id || related.has(Number(row.id))) } } };
}
function manualSeasonReviewSection(data) {
    const context = manualSeasonReviewContext(data);
    if (!context)
        return '<section class="card pad"><h3 class="card-title">Season review & awards</h3><p>No imported or manual season is available.</p></section>';
    const { report } = context;
    return `<section class="card pad"><h3 class="card-title">Season review & awards</h3>
        <p class="data-note">Historical maintenance across this career, independent of the snapshot cutoff. Changes belong to the season selected here. Manager awards and notes do not change the automatic Tracker evaluation.</p>
        <div class="manual-form"><label><span>Season</span><select data-manual-report-season>${(data.reportSeasons || []).map(s => `<option value="${esc(s.selection_value)}" ${s.selection_value === state.manualReportSeasonSelection ? "selected" : ""}>${esc(manualSeasonTitle(s))} · ${esc(s.source_label)}</option>`).join("")}</select></label></div></section>
        <section class="card pad"><h3 class="card-title">Manager awards</h3>${managerAwardCards(report, true)}</section>
        ${seasonAwardEditor(report)}
        <section class="card pad"><h3 class="card-title">Season review</h3><form data-season-report-note-form class="manual-form">
        <label><span>Manager note</span><textarea name="summaryNote" rows="8" maxlength="6000">${esc(report.manual.summaryNote)}</textarea></label>
        <div class="row-actions"><button class="button primary" type="submit">Save note</button></div></form></section>`;
}
function bindManualSeasonReview(data) {
    const context = manualSeasonReviewContext(data);
    if (!context)
        return;
    const careerId = state.careerId, season = context.season;
    const scope = season.id ? { seasonId: Number(season.id) } : { seasonIndex: Number(season.season_index) };
    const select = $('[data-manual-report-season]', content);
    if (select)
        select.onchange = async () => { state.manualReportSeasonSelection = select.value; await render(false); };
    const saved = async (message) => {
        clearApiCache();
        if (state.careerId !== careerId)
            return;
        toast(message);
        await render(false);
    };
    const failed = (error) => { if (state.careerId === careerId)
        toast(error instanceof Error ? error.message : String(error)); };
    const form = $('[data-season-award-form]', content);
    if (form && context.report.awards_available) {
        bindManualPlayerPicker(form);
        $('[data-manual-award-clear]', form).onclick = () => {
            form.reset();
            $('[data-manual-player-selection]', form).textContent = 'All players in the career are searched; custom names remain possible.';
        };
        $$('[data-season-award-edit]', content).forEach(button => button.onclick = () => {
            const key = JSON.parse(decodeURIComponent(button.dataset.seasonAwardEdit || "{}"));
            const row = context.report.manual.awards.find((award) => Number(award.id) === Number(key.id));
            if (!row)
                return;
            const custom = String(row.award_key).startsWith('custom:');
            const values = { id: row.id, awardKey: custom ? 'custom' : row.award_key, awardLabel: custom ? row.award_label : '',
                playerEaId: row.player_ea_id ?? '', displayName: row.display_name, relatedTransactionId: row.related_transaction_id ?? '', reason: row.reason || '' };
            for (const [name, value] of Object.entries(values))
                $(`[name='${name}']`, form).value = String(value);
            $('[data-manual-player-selection]', form).textContent = row.player_ea_id ? `Linked to EA ID ${row.player_ea_id}` : 'Manually entered player name';
            form.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
        form.onsubmit = async (event) => {
            event.preventDefault();
            try {
                await api(`/api/careers/${careerId}/manual-data/awards/save`, { method: 'POST', body: JSON.stringify({ ...formPayload(form), ...scope }) });
                await saved('Season award saved');
            }
            catch (error) {
                failed(error);
            }
        };
        $$('[data-season-award-delete]', content).forEach(button => button.onclick = async () => {
            if (!confirm('Delete this manager award?'))
                return;
            try {
                await api(`/api/careers/${careerId}/manual-data/awards/delete`, { method: 'POST', body: JSON.stringify({ id: Number(button.dataset.seasonAwardDelete) }) });
                await saved('Season award deleted');
            }
            catch (error) {
                failed(error);
            }
        });
        bindManualKeyboard(form);
    }
    const note = $('[data-season-report-note-form]', content);
    if (note) {
        note.onsubmit = async (event) => {
            event.preventDefault();
            try {
                await api(`/api/careers/${careerId}/manual-data/season-report/save`, { method: 'POST', body: JSON.stringify({ ...scope, summaryNote: formPayload(note).summaryNote }) });
                await saved('Season note saved');
            }
            catch (error) {
                failed(error);
            }
        };
        bindManualKeyboard(note);
    }
}
function mediaProgressMarkup(progress) {
    const processing = progress?.processing || {};
    const total = Number(progress?.total || 0);
    const visited = Number(progress?.visited || 0);
    const pct = total ? Math.min(100, Math.round(visited / total * 100)) : (progress?.phase === "complete" ? 100 : 0);
    const ready = Number(processing.ready || 0);
    const pending = Number(processing.pending || 0);
    const active = Number(processing.processing || 0);
    const failed = Number(processing.failed || 0);
    const phaseLabels = { idle: "Ready", indexing: "Indexing files", complete: "Index complete", cancelled: "Index cancelled", failed: "Index error" };
    const phaseLabel = phaseLabels[String(progress?.phase || "idle")] || progress?.phase || "Ready";
    return `<div class="media-progress-head"><div><strong>${esc(phaseLabel)}</strong><small>${progress?.active ? `${num(visited)} / ${num(total)} files · ${num(progress.filesPerSecond, 1)} files/s` : `${num(ready)} prepared · ${num(pending)} pending`}</small></div><div class="page-actions">${progress?.paused ? '<button class="button small" data-media-control="resume">Resume</button>' : '<button class="button small" data-media-control="pause">Pause</button>'}${progress?.active ? '<button class="button small danger" data-media-control="cancel">Cancel index</button>' : ''}</div></div><div class="progress-track"><span style="width:${pct}%"></span></div><div class="media-progress-stats"><span>Index: <b>${num(progress?.indexed || 0)}</b></span><span>Assigned: <b>${num(progress?.assigned || 0)}</b></span><span>Queue: <b>${num(progress?.queue || 0)}</b></span><span>Active: <b>${num(active)}</b></span><span>Ready: <b>${num(ready)}</b></span><span>Errors: <b>${num(failed)}</b></span></div>${progress?.currentFile ? `<small class="mono muted">${esc(progress.currentFile)}</small>` : ''}`;
}
async function refreshMediaProgress() {
    try {
        const progress = await api("/api/media/progress");
        const previousPhase = lastMediaProgressPhase;
        const previousPending = lastMediaPending;
        lastMediaProgressPhase = progress.phase;
        lastMediaPending = Number(progress.processing?.pending || 0) + Number(progress.processing?.processing || 0);
        const panel = $("#mediaProgress", content);
        if (panel) {
            panel.innerHTML = mediaProgressMarkup(progress);
            $$('[data-media-control]', panel).forEach((button) => button.onclick = () => handleAction(`media-${button.dataset.mediaControl}`));
        }
        const indexJustFinished = previousPhase === "indexing" && !progress.active;
        const queueJustFinished = Number(previousPending || 0) > 0 && lastMediaPending === 0;
        if (indexJustFinished || queueJustFinished)
            clearApiCache();
        if ((indexJustFinished || queueJustFinished) && state.route === "media" && !mediaRefreshPending) {
            mediaRefreshPending = true;
            setTimeout(async () => {
                try {
                    await render(false);
                }
                finally {
                    mediaRefreshPending = false;
                }
            }, 80);
        }
        if (!progress.active && Number(progress.queue || 0) === 0 && Number(progress.processing?.processing || 0) === 0) {
            if (mediaProgressTimer !== null)
                clearInterval(mediaProgressTimer);
            mediaProgressTimer = null;
        }
    }
    catch { }
}
function startMediaProgressPolling() {
    if (mediaProgressTimer)
        return;
    refreshMediaProgress();
    mediaProgressTimer = setInterval(refreshMediaProgress, 900);
}
function llmKeyField(configured, hints, name, label) {
    const saved = Boolean(configured[name]);
    const placeholder = saved ? `Saved ${esc(hints[name] || "")} — type a new key to replace` : "Paste the API key";
    const action = saved
        ? `<div class="page-actions" style="margin:-4px 0 10px"><button class="button small danger" data-remove-llm-key="${name}">Remove saved key</button></div>`
        : `<p class="muted" style="margin:-4px 0 10px">Not configured.</p>`;
    return `<label class="page-filter"><span>${label}</span><input type="password" class="filter-input" data-llm-key="${name}" autocomplete="off" spellcheck="false" placeholder="${placeholder}"></label>${action}`;
}
async function renderMedia(isCurrent) {
    const status = await api("/api/media/status");
    if (!isCurrent())
        return;
    const params = new URLSearchParams();
    if (state.mediaStatus !== "all")
        params.set("status", state.mediaStatus);
    if (state.mediaType !== "all")
        params.set("type", state.mediaType);
    params.set("limit", "500");
    const assets = await api(`/api/media/assets?${params.toString()}`);
    if (!isCurrent())
        return;
    const competitionMappings = state.snapshotId ? await api(`/api/media/competition-mappings?snapshotId=${state.snapshotId}`) : { items: [], choices: [] };
    if (!isCurrent())
        return;
    const types = [["players", "Player portraits"], ["club_logos", "Club logos"], ["competition_logos", "Competition logos"], ["trophies", "Trophies"], ["stadiums", "Stadiums"], ["kits", "Kits"], ["auto", "Mixed folder"]];
    const typeOptions = [["all", "All media types"], ["player_portrait", "Player portraits"], ["club_logo", "Club logos"], ["competition_logo", "Competition logos"], ["trophy", "Trophies"], ["stadium", "Stadiums"], ["kit", "Kits"]];
    const statusOptions = [["all", "All statuses"], ["assigned", "Assigned"], ["conflict", "Conflicts"], ["unknown", "Unknown"], ["ignored", "Ignored"], ["error", "Errors"]];
    const progress = status.progress || {};
    const ready = Number(status.processing?.ready || 0), pending = Number(status.processing?.pending || 0);
    content.innerHTML = `<div class="content-inner wide">${pageHead("Media library", "Fast ID index · WebP generated only when needed and in the background", `<button class="button primary" data-action="scan-media">Quick index</button>`)}
      <div class="grid metrics">${metric("Assigned", num(status.counts?.assigned || 0), "immediately after ID scan", "green")}${metric("Prepared", num(ready), "WebP available", "blue")}${metric("Pending", num(pending), "processed in the background", "amber")}${metric("Unknown", num(status.counts?.unknown || 0), "not converted")}${metric("Sources", num(status.sources?.filter((s) => s.enabled).length || 0), `${num(progress.workers || 0)} Worker`, "blue")}</div>
      <section id="mediaProgress" class="card pad media-progress-panel">${mediaProgressMarkup(progress)}</section>
      <section class="card pad"><div class="media-source-head"><div><h3 class="card-title">Media sources</h3><p class="muted">The index scan reads only the file name, ID, size and modification time. Hashing, copying and WebP generation happen later for assigned images, either in the background or when first displayed.</p></div></div><div class="source-picker-grid">${types.map(([key, label]) => `<button class="source-picker" data-media-source="${key}"><span data-icon="folder"></span><strong>${esc(label)}</strong><small>Choose folder</small></button>`).join("")}</div>${status.sources?.length ? `<div class="source-list">${status.sources.map((source) => `<div class="source-row ${source.enabled ? "" : "disabled"}"><div><strong>${esc(source.label)}</strong><small>${esc(source.path)}</small></div><div class="source-stats"><span>${num(source.last_file_count)} files</span><span>${num(source.last_imported_count)} indexed</span><button class="entity-link" data-remove-source="${source.id}">${source.enabled ? "Disable" : "Disabled"}</button></div></div>`).join("")}</div>` : ""}</section>
      ${competitionMappings.items?.length ? `<section class="card pad competition-mapping-panel"><div class="media-source-head"><div><h3 class="card-title">Competition logo mapping</h3><p class="muted">Career object IDs and the IDs in <span class="mono">l&lt;ID&gt;.png</span> are different. Tracker maps leagues automatically from league IDs and participants. Cup mappings can be confirmed here once.</p></div><button class="button" data-action="rebuild-competition-media">Rebuild automatically</button></div><datalist id="competitionMediaIds">${(competitionMappings.choices || []).map((choice) => `<option value="${choice.mediaCompetitionId}">ID ${choice.mediaCompetitionId}</option>`).join("")}</datalist><div class="competition-mapping-list">${competitionMappings.items.map((item) => `<div class="competition-mapping-row ${item.mediaCompetitionId ? "mapped" : "unmapped"}"><div class="competition-mapping-logo">${item.logo?.url ? `<img src="${esc(item.logo.url)}" alt="">` : `<span data-icon="trophy"></span>`}</div><div class="competition-mapping-copy"><strong>${esc(item.competitionName)}</strong><small>Career ID ${num(item.competitionObjectId)}${item.mappingSource ? ` · ${esc(item.mappingSource)} · ${Math.round(Number(item.mappingConfidence || 0) * 100)} %` : " · unassigned"}</small></div><input class="filter-input mono" list="competitionMediaIds" data-competition-media-id="${item.competitionObjectId}" value="${item.mediaCompetitionId || ""}" placeholder="Logo-ID"><button class="button small" data-save-competition-media="${item.competitionObjectId}">Save</button></div>`).join("")}</div></section>` : ""}
      <div class="filter-row"><select id="mediaType" class="filter-select">${typeOptions.map(([key, label]) => `<option value="${key}" ${state.mediaType === key ? "selected" : ""}>${label}</option>`).join("")}</select><select id="mediaStatus" class="filter-select">${statusOptions.map(([key, label]) => `<option value="${key}" ${state.mediaStatus === key ? "selected" : ""}>${label}</option>`).join("")}</select><span class="chip">${num(assets.length)} media assets</span></div>
      ${assets.length ? `<div class="media-grid">${assets.map((asset) => `<article class="media-card card status-${esc(asset.status)}"><div class="media-preview">${asset.thumbUrl ? `<img src="${esc(asset.thumbUrl)}" alt="${esc(asset.original_name)}" loading="lazy">` : `<span data-icon="media"></span>`}</div><div class="media-card-copy"><div class="media-card-title"><strong>${esc(asset.original_name)}</strong>${statusBadge(asset.status, asset.status === "assigned" ? "good" : asset.status === "error" ? "bad" : asset.status === "conflict" ? "warn" : "")}</div><small>${esc(asset.media_type)} · ${asset.entity_type ? `${esc(asset.entity_type)} ${num(asset.ea_id)}` : "unassigned"}${asset.season_start ? ` · Season ${num(asset.season_start)}` : ""}${asset.variant ? ` · ${esc(asset.variant)}` : ""}</small><small>${asset.processing_state === "ready" ? `${num(asset.width)} × ${num(asset.height)} px · WebP ready` : asset.status === "assigned" ? `Processing: ${esc(asset.processing_state || "pending")}` : esc(asset.source_type || "")}</small>${asset.warning || asset.ignored_reason ? `<p>${esc(asset.warning || asset.ignored_reason)}</p>` : ""}${["conflict", "unknown"].includes(asset.status) ? `<div class="media-assign"><select data-assign-type="${asset.id}"><option value="club">Club</option><option value="competition">Competition</option><option value="player">Player</option><option value="stadium">Stadium</option></select><input data-assign-id="${asset.id}" inputmode="numeric" placeholder="EA-ID" value="${asset.ea_id || ""}"><button class="button small" data-assign-asset="${asset.id}">Assign</button></div>` : ""}</div></article>`).join("")}</div>` : emptyState("No media in this view", "Add sources, start the quick index, or adjust the filters.")}
    </div>`;
    $("#mediaType", content).onchange = (e) => { state.mediaType = e.target.value; void render(false); };
    $("#mediaStatus", content).onchange = (e) => { state.mediaStatus = e.target.value; void render(false); };
    $$('[data-media-control]', content).forEach((button) => button.onclick = () => handleAction(`media-${button.dataset.mediaControl}`));
    if (progress.active || Number(progress.queue || 0) > 0 || Number(progress.processing?.processing || 0) > 0)
        startMediaProgressPolling();
}
async function renderSetup(isCurrent) {
    const [reference, media, workspaces, llm] = await Promise.all([
        api("/api/reference/status"),
        api("/api/media/status"),
        api("/api/workspaces"),
        api("/api/llm/config"),
    ]);
    if (!isCurrent())
        return;
    const llmConfigured = (llm.configured || {});
    const llmHints = (llm.key_hints || {});
    const llmProvider = String(llm.provider || state.llmProvider || "ollama");
    const llmConsentOptions = `<label class="setting-toggle"><input type="checkbox" data-llm-cloud-consent ${llm.cloud_consent ? "checked" : ""}><span><strong>Allow cloud analysis</strong><small>Send report evidence to the selected cloud provider. A saved key alone does not authorize sending.</small></span></label><label class="setting-toggle"><input type="checkbox" data-llm-failover-consent ${llm.cloud_failover_consent ? "checked" : ""}><span><strong>Allow cloud backup provider</strong><small>If the selected cloud provider fails, send the same evidence to the other saved cloud provider.</small></span></label>`;
    const llmConsentNotice = llmProvider !== "ollama" && !llm.cloud_consent
        ? '<p class="muted">Cloud reports are disabled until you allow cloud analysis and save this configuration.</p>'
        : '';
    const llmStorageNotice = llm.migration_pending
        ? '<p class="muted">Existing key migration is pending because protected storage is unavailable. Saved keys were kept unchanged.</p>'
        : Object.values(llm.locked || {}).some(Boolean)
            ? '<p class="muted">A saved key belongs to another Windows user or cannot be unlocked here. Replace it to use cloud analysis.</p>'
            : '';
    const latest = reference.latest || {};
    const workspaceRows = (workspaces.workspaces || []).map((workspace) => {
        const isCurrent = Boolean(workspace.isCurrent);
        const isBranch = ["branch", "sandbox"].includes(String(workspace.kind || ""));
        const archived = Boolean(workspace.archived);
        const badge = isCurrent ? statusBadge("ACTIVE", "good") : isBranch ? statusBadge("BRANCH", "warning") : statusBadge("CAREER", "neutral");
        const pending = workspace.pendingCareerBinding || null;
        const origin = pending?.origin || {};
        const binding = pending
            ? `Assignment awaiting confirmation · ${esc(String(origin.managerDisplayName || "Unknown manager"))} · ${esc(String(origin.initialTeamName || origin.initialTeamId || "Unknown starting club"))}`
            : workspace.careerFingerprint
                ? `Bound · ${esc(String(workspace.careerFingerprint))}`
                : "Not bound yet · confirm the first detected full snapshot";
        const emptyDelete = !isCurrent && !isBranch && Number(workspace.careerCount || 0) === 0
            ? `<button class="button small danger" data-workspace-delete="${esc(workspace.id)}" data-workspace-name="${esc(workspace.name || "Career")}">Delete empty profile</button>`
            : "";
        const pendingActions = isCurrent && pending
            ? `<button class="button small primary" data-workspace-bind-approve="${esc(workspace.id)}">Assign career</button><button class="button small" data-workspace-bind-cancel="${esc(workspace.id)}">Discard</button>`
            : "";
        const actions = isCurrent
            ? `${pendingActions}<span class="muted">Open</span>`
            : archived
                ? `<button class="button small" data-workspace-restore="${esc(workspace.id)}" data-workspace-name="${esc(workspace.name || "Career")}">Restore</button>`
                : `<button class="button small" data-workspace-activate="${esc(workspace.id)}">Open</button><button class="button small" data-workspace-archive="${esc(workspace.id)}" data-workspace-name="${esc(workspace.name || "Career")}">Archive</button>${isBranch ? `<button class="button small danger" data-workspace-delete="${esc(workspace.id)}" data-workspace-name="${esc(workspace.name || "Branch")}">Delete</button>` : emptyDelete}`;
        return `<div class="workspace-row ${isCurrent ? "current" : ""} ${isBranch ? "sandbox" : ""}" style="${archived ? "opacity:.58" : ""}"><div class="workspace-copy"><strong>${badge}<span>${esc(workspace.name || workspace.id)}</span></strong><small>${num(workspace.careerCount || 0)} careers · ${num(workspace.snapshotCount || 0)} snapshots</small><small>${binding}</small><small>${esc(workspace.snapshotRoot || "No dedicated export root")}</small></div><div class="workspace-actions">${actions}</div></div>`;
    }).join("");
    const workspacePanel = `<section id="workspace-section" class="card pad"><div class="card-title-row"><div><h3 class="card-title">Career saves</h3><p class="muted">Each FC26 career uses an isolated Tracker workspace. The first full snapshot must be confirmed before it is assigned.</p></div></div><div class="workspace-panel">${workspaceRows || '<div class="muted">No career saves found.</div>'}</div><form class="workspace-create" data-workspace-create-form><input class="filter-input" name="name" placeholder="New career, e.g. Valencia CF" maxlength="80" required><button class="button primary" type="submit">Create career</button></form><form class="workspace-create" data-workspace-clone-form><input class="filter-input" name="name" placeholder="Branch name" maxlength="80" required><button class="button" type="submit">Clone current state</button></form></section>`;
    content.innerHTML = `<div class="content-inner">${pageHead("Setup", "Snapshot folders, career saves, reference data and media", '<button class="button" data-route="media">Media library</button>')}${workspacePanel}<div class="grid two-col" style="margin-top:14px">
      <section class="card pad"><h3 class="card-title">Snapshot root</h3><p class="muted">The bundled community LUA exporters write to Documents\\FC26 Export\\Snapshots. Tracker watches that path automatically. Change this only to import a legacy or custom export folder; the bundled LUAs will continue writing to their fixed default path.</p><input id="rootPath" class="filter-input" style="width:100%;margin:12px 0" value="${esc(state.status?.snapshotRoot || "")}" placeholder="C:\\Users\\you\\Documents\\FC26 Export\\Snapshots"><div class="page-actions"><button class="button" data-action="pick-folder">Choose folder</button><button class="button primary" data-action="save-root">Save</button></div></section>
      <section class="card pad"><h3 class="card-title">EA FC reference data</h3><p class="muted">Club, competition, kit and stadium references. A verified baseline is included.</p><div class="list"><div class="list-row"><div class="list-main"><strong>${esc(latest.source_label || "Built-in reference")}</strong><small>${latest.is_builtin ? "included baseline" : "imported Main DB"}</small></div>${statusBadge(`${num(reference.counts?.teams)} teams`, "good")}</div><div class="list-row"><div class="list-main"><strong>Competitions / leagues / kits</strong></div><b>${num(reference.counts?.competitions)} / ${num(reference.counts?.leagues)} / ${num(reference.counts?.kits)}</b></div></div><button class="button" data-action="import-main-db">Import a newer Main DB</button></section>
      <section class="card pad"><h3 class="card-title">Media status</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Sources</strong></div><b>${num(media.sources?.filter((s) => s.enabled).length)}</b></div><div class="list-row"><div class="list-main"><strong>Assigned assets</strong></div><b>${num(media.counts?.assigned || 0)}</b></div><div class="list-row"><div class="list-main"><strong>Conflicts / unknown</strong></div><b>${num((media.counts?.conflict || 0) + (media.counts?.unknown || 0))}</b></div></div><div class="page-actions"><button class="button" data-route="media">Manage sources</button><button class="button primary" data-action="scan-media">Scan media</button></div></section>
      <section class="card pad"><h3 class="card-title">${tr("setupLanguage")}</h3><p class="muted">${tr("setupLanguageHelp")}</p><label class="page-filter"><span>${tr("setupLanguage")}</span><select data-atlas-language><option value="pt-BR" ${state.status?.settings?.language === "pt-BR" ? "selected" : ""}>Português (Brasil)</option><option value="en-GB" ${state.status?.settings?.language === "en-GB" ? "selected" : ""}>English (UK)</option><option value="es-ES" ${state.status?.settings?.language === "es-ES" ? "selected" : ""}>Español</option></select></label><div class="page-actions"><button class="button primary" data-save-atlas-language>${tr("saveLanguage")}</button></div></section>
      <section class="card pad"><h3 class="card-title">Visibility</h3><p class="muted">This filter applies across search, views and world simulation. Imported snapshot data is never changed.</p><label class="setting-toggle"><input type="checkbox" data-hide-womens-football ${state.status?.settings?.hideWomensFootball ? "checked" : ""}><span><strong>Hide women’s football</strong><small>Hide women’s competitions, teams and players from Tracker views.</small></span></label></section>
      <section class="card pad"><h3 class="card-title">AI Analysis Engine</h3><p class="muted">Keys are protected for the current Windows user in this career's database. Gemini and Groq can both be saved and switched at any time. The selected provider is used for every Technical Commission report; local Ollama keeps everything on your GPU.</p><label class="page-filter"><span>Provider</span><select data-llm-provider><option value="ollama" ${llmProvider === "ollama" ? "selected" : ""}>Ollama (Local)</option><option value="gemini" ${llmProvider === "gemini" ? "selected" : ""}>Google Gemini (Cloud)${llmConfigured.gemini ? " · key saved" : " · no key"}</option><option value="groq" ${llmProvider === "groq" ? "selected" : ""}>Groq (Cloud)${llmConfigured.groq ? " · key saved" : " · no key"}</option></select></label>${llmStorageNotice}${llmConsentNotice}${llmConsentOptions}<div class="llm-keys-panel">${llmKeyField(llmConfigured, llmHints, "gemini", "Google Gemini key")}${llmKeyField(llmConfigured, llmHints, "groq", "Groq key")}</div><p class="muted">Gemini free tier: 20 requests per day per model. Groq free tier has a much larger daily limit. Saved keys are reused automatically and never removed by saving the other provider. If the selected provider runs out of quota or stops responding, Atlas completes that report with the other saved cloud provider and labels it with the model that answered; your saved provider choice is unchanged.</p><div class="page-actions"><button class="button primary" data-save-llm-config>Save Configuration</button></div></section>
      <section class="card pad"><h3 class="card-title">System status</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Database</strong></div><span class="mono muted">${esc(state.status?.databasePath || "–")}</span></div><div class="list-row"><div class="list-main"><strong>App data</strong></div><span class="mono muted">${esc(state.status?.appDataPath || "–")}</span></div><div class="list-row"><div class="list-main"><strong>Ready snapshots</strong></div><b>${num(state.status?.readyCount)}</b></div><div class="list-row"><div class="list-main"><strong>Last import</strong></div><b>${esc(state.status?.lastImportAt || "–")}</b></div></div></section>
    </div></div>`;
}
function applyClubAliasLocally(teamId, displayName) {
    const patch = (item, idKey, nameKey) => { if (Number(item?.[idKey]) === teamId)
        item[nameKey] = displayName; };
    state.careers.forEach((career) => { patch(career, "initial_team_ea_id", "initial_team_name"); patch(career.latestSnapshot, "managed_team_ea_id", "managed_team_name"); });
    state.snapshots.forEach((snapshot) => patch(snapshot, "managed_team_ea_id", "managed_team_name"));
}
function commissionEvidenceLinks(result, ids, snapshotId) {
    const catalog = new Map((result.fact_catalog || []).map((fact) => [fact.id, fact]));
    const match = catalog.get("match")?.value;
    const appearance = catalog.get("selected_match_player")?.value;
    const academy = catalog.get("youth_profile")?.value;
    return [...new Set(ids || [])].map(id => {
        const fact = catalog.get(id);
        const label = esc(fact?.label || id);
        const section = id === "match" ? "result"
            : id === "matchstats" ? "comparison"
                : id === "match_comparisons" ? "context"
                    : id === "match_evidence" ? "coverage"
                        : id === "selected_match_player" && rawId(appearance?.player_ea_id) ? "appearance" : "";
        if (section && rawId(match?.fixture_id)) {
            const snapshot = rawId(snapshotId);
            return `<button type="button" class="entity-link" data-match="${Number(match.fixture_id)}"
                data-evidence-section="${section}" ${snapshot ? `data-observation-snapshot="${snapshot}"` : ""}
                ${section === "appearance" ? `data-evidence-player="${rawId(appearance.player_ea_id)}"` : ""}>${label}</button>`;
        }
        const youthId = rawId(academy?.player_ea_id);
        if (youthId && ["youth_profile", "youth_trajectory"].includes(id)
            && (!snapshotId || snapshotId === state.snapshotId)) {
            return `<button type="button" class="entity-link" data-evidence-youth="${youthId}">${label}</button>`;
        }
        return `<span>${label}</span>`;
    }).join(" · ");
}
function focusReportEvidence(data) {
    const focusTarget = (target) => {
        if (!target)
            return;
        target.tabIndex = -1;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: "nearest" });
    };
    if (data.evidenceSection === "appearance" && rawId(data.evidencePlayerId)) {
        const detail = $(`[data-history-detail="appearance-${Number(data.evidencePlayerId)}"]`, content);
        const row = $(`[data-match-performance-player="${Number(data.evidencePlayerId)}"]`, content);
        const panel = (detail || row)?.closest("[data-match-performance-panel]");
        if (panel?.hidden && panel.dataset.matchPerformancePanel) {
            $(`[data-match-performance-team="${CSS.escape(panel.dataset.matchPerformancePanel)}"]`, content)?.click();
        }
        if (detail)
            detail.open = true;
        focusTarget(detail?.querySelector("summary") || row || $("#p0-match-players", content));
    }
    else if (data.evidenceSection === "coverage") {
        const detail = $("#p0-match-coverage", content);
        if (detail)
            detail.open = true;
        focusTarget(detail?.querySelector("summary") || null);
    }
    else if (["result", "comparison", "context"].includes(data.evidenceSection)) {
        focusTarget($(`#p0-match-${data.evidenceSection}`, content));
    }
    else if (rawId(data.evidenceYouthId)) {
        const detail = $(`[data-history-detail="youth-development-${Number(data.evidenceYouthId)}"]`, content);
        if (detail)
            detail.open = true;
        focusTarget(detail?.querySelector("summary") || null);
    }
}
function commissionPlayerStatisticsBody(player) {
    const source = (stats, title) => {
        const groups = reportStatGroups(stats);
        return groups ? `<h4>${esc(title)}</h4><div class="detailed-stat-groups">${groups}</div>` : "";
    };
    return `<p class="data-note">${num(player.minutes)} min · ${tr("matchRating")} ${num(player.rating, 2)}
        ${player.position ? ` · ${esc(player.position)}` : ""}</p>
        ${source(player.matchStats, "MatchStats")}${reportGoalkeeperMarkup(player.goalkeeperContext)}${source(player.careerFile, temporalText("saveFile"))}`;
}
function commissionPlayerStatisticsMarkup(players = []) {
    if (!players.length)
        return "";
    const playerName = (item) => item.name || `EA ${item.playerEaId}`;
    return `<details class="report-provenance"><summary>${temporalText("individualStats")}</summary>
        ${players.length > 1 ? `<label class="page-filter"><span>${temporalText("search")}</span><select data-commission-stat-player>
            ${players.map(item => `<option value="${item.playerEaId}">${esc([playerName(item), item.team].filter(Boolean).join(" · "))}</option>`).join("")}
        </select></label>` : `<h4>${esc(playerName(players[0]))}</h4>`}
        <div data-commission-stat-content>${commissionPlayerStatisticsBody(players[0])}</div></details>`;
}
function commissionProviderName(provider) {
    switch (String(provider || "").trim().toLowerCase()) {
        case "ollama": return "Ollama (local)";
        case "gemini": return "Gemini";
        case "groq": return "Groq";
        default: return null;
    }
}
function commissionConfiguredProviderLabel() {
    const language = atlasLanguage();
    const label = language === "pt-BR" ? "Provedor configurado" : language === "es-ES" ? "Proveedor configurado" : "Configured provider";
    const missing = language === "pt-BR" ? "Não informado" : language === "es-ES" ? "No registrado" : "Not recorded";
    return `${label}: ${commissionProviderName(state.llmProvider) || missing}`;
}
function commissionReportOrigin(result) {
    const language = atlasLanguage(), pt = language === "pt-BR", es = language === "es-ES";
    const providerLabel = pt ? "Provedor do relatório" : es ? "Proveedor del informe" : "Report provider";
    const missing = pt ? "Não registrado" : es ? "No registrado" : "Not recorded";
    const deterministic = result.provider === "atlas" || result.fallback ||
        result.validation?.method === "deterministic source-bound match facts";
    const provider = deterministic ? "Atlas" : commissionProviderName(result.provider) || missing;
    const modelLabel = pt ? "Modelo" : es ? "Modelo" : "Model";
    const model = result.model ? ` · ${modelLabel}: ${String(result.model)}` : "";
    return `${providerLabel}: ${provider}${model}`;
}
function commissionReportMarkup(result, snapshotId) {
    const report = result.report || {};
    const pt = atlasLanguage() === "pt-BR", es = atlasLanguage() === "es-ES";
    const reportTiming = result.fallback ? "" : result.cached
        ? (pt ? " · relatório salvo" : es ? " · informe guardado" : " · cached report")
        : (pt ? " · gerado agora" : es ? " · recién generado" : " · generated now");
    if (result.mode === "next_match" && report.formation?.players) {
        const context = result.fact_catalog?.find((item) => item.id === "selection_context")?.value;
        return suggestedLineupMarkup(report.formation, context, true) + `<p class="data-note">${esc(commissionReportOrigin(result))}${reportTiming}</p>`;
    }
    const refs = (ids) => commissionEvidenceLinks(result, ids, snapshotId);
    const sourcesLabel = pt ? "Fontes" : es ? "Fuentes" : "Sources";
    const kindLabel = (kind) => kind === "fact" ? tr("claimFact") : kind === "hypothesis" ? tr("claimHypothesis") : tr("claimInference");
    const items = (values) => values?.length ? `<ul>${values.map((item) => `<li><span class="commission-claim-kind ${esc(item.kind || "inference")}">${esc(kindLabel(item.kind))}</span> ${esc(item.text)}${item.kind === "hypothesis" && item.limitations ? `<small class="commission-claim-limit">${tr("claimLimit")}: ${esc(item.limitations)}</small>` : ""}<small class="table-subline">${sourcesLabel}: ${refs(item.fact_refs)}</small></li>`).join("")}</ul>` : "";
    const list = (values, label) => values?.length ? `<h4>${label}</h4>${items(values)}` : "";
    const note = report.commission_note?.text ? `<p class="commission-note"><strong>${tr("commissionNote")}:</strong> ${esc(report.commission_note.text)}<small>${refs(report.commission_note.fact_refs)}</small></p>` : "";
    const summaryKind = report.summary?.kind || "inference";
    const coverage = result.coverage;
    const evidenceTitle = pt ? "Cobertura e validação" : es ? "Cobertura y validación" : "Evidence coverage and validation";
    const coverageText = coverage?.detailed_match_statistics === "linked"
        ? `MatchStats · ${num(coverage.players_with_detailed_rows)} ${pt ? "jogadores" : es ? "jugadores" : "players"}`
        : result.mode === "youth_development"
            ? (pt ? "Sem estatísticas e minutos de partidas da Base" : es ? "Sin estadísticas ni minutos de partidos de cantera" : "Academy match statistics and minutes unavailable")
            : ["match", "match_player"].includes(result.mode) && coverage?.detailed_match_statistics === "unavailable"
                ? (pt ? "Sem MatchStats vinculado" : es ? "Sin MatchStats vinculado" : "No linked MatchStats") : "";
    const validationText = result.validation ? `${num(result.validation.accepted_claims)} ${pt ? "aceitas" : es ? "aceptadas" : "accepted"} ·
        ${num(result.validation.rejected_claims)} ${pt ? "filtradas" : es ? "filtradas" : "filtered"}` : "";
    const provenanceDetails = [coverageText, validationText].filter(Boolean);
    const provenance = provenanceDetails.length ? `<details class="report-provenance"><summary>${evidenceTitle}</summary>
        <small>${provenanceDetails.map(esc).join(" · ")}</small></details>` : "";
    const summarySource = report.summary?.model_generated === false || result.fallback
        ? tr("dataSummary") : tr("commissionReading");
    const review = result.review_required ? `<p class="data-note">${esc(tr("filteredClaims"))}</p>` : "";
    const providerNote = result.provider_note ? `<p class="data-note">${esc(result.provider_note)}</p>` : "";
    const playerStats = commissionPlayerStatisticsMarkup(result.player_statistics);
    return `<div class="commission-report-head"><strong>${esc(report.summary?.text || "Report generated.")}</strong><small><span class="commission-claim-kind ${esc(summaryKind)}">${esc(kindLabel(summaryKind))}</span> · ${esc(summarySource)}${reportTiming}<br>${esc(commissionReportOrigin(result))}<br>${sourcesLabel}: ${refs(report.summary?.fact_refs)}</small></div>${providerNote}${playerStats}${report.summary?.limitations ? `<p class="commission-claim-limit">${tr("claimLimit")}: ${esc(report.summary.limitations)}</p>` : ""}${note}${report.formation ? `<section class="commission-formation"><span>Suggested formation · based on Atlas squad data</span><strong>${esc(report.formation.shape)}</strong><p>${esc(report.formation.reason)}</p><small>${sourcesLabel}: ${refs(report.formation.fact_refs)}</small></section>` : ""}${list(report.strengths, "Strengths")}${list(report.development_areas, "Development areas")}${list(report.training_suggestions, "Training suggestions")}${list(report.observations, "Observed performance")}${list(report.recommendations, "Staff recommendations")}${review}${provenance}`;
}
function commissionSavedState(cache) {
    cache = cache || {};
    const result = cache?.result;
    const usable = result && result.available !== false && result.report
        && (typeof result.report.summary?.text === "string" && result.report.summary.text.trim()
            || result.mode === "next_match" && Array.isArray(result.report.formation?.players));
    if (cache?.state === "ready")
        return usable ? "ready" : "unavailable";
    if (["missing", "stale"].includes(cache?.state))
        return cache.state;
    if (["queued", "running"].includes(cache?.state)
        && typeof cache.job_id === "string" && cache.job_id.trim())
        return cache.state;
    return "unavailable";
}
function commissionSavedWords() {
    return atlasLanguage() === "en-GB" ? {
        ready: "Up to date", stale: "Outdated", missing: "No eligible report", queued: "Queued", running: "In progress",
        unavailable: "Could not verify", retry: "Check saved report again", generate: "Generate staff reading",
        refresh: "Refresh staff reading", follow: "Follow analysis", pending: "Checking…",
        missingNote: "No eligible saved report at this cut. Statistics remain available.",
        staleNote: "The saved report needs updating after source changes.",
        pendingNote: "Analysis has already been requested. Follow its progress without starting another job.",
        unavailableNote: "The saved report could not be verified. Check again before requesting a reading.",
        review: "Some claims require review; consult the sources."
    } : atlasLanguage() === "es-ES" ? {
        ready: "Actualizado", stale: "Desactualizado", missing: "Sin informe elegible", queued: "En cola", running: "En análisis",
        unavailable: "No se pudo verificar", retry: "Consultar informe guardado", generate: "Generar lectura",
        refresh: "Actualizar lectura", follow: "Seguir análisis", pending: "Consultando…",
        missingNote: "Sin informe guardado elegible en este corte. Las estadísticas siguen disponibles.",
        staleNote: "El informe guardado necesita actualizarse tras cambios en los datos.",
        pendingNote: "El análisis ya fue solicitado. Consulte su progreso sin iniciar otra tarea.",
        unavailableNote: "No se pudo verificar el informe guardado. Consulte de nuevo antes de solicitar una lectura.",
        review: "Algunas afirmaciones requieren revisión; consulte las fuentes."
    } : {
        ready: "Atualizado", stale: "Desatualizado", missing: "Sem relatório elegível", queued: "Na fila", running: "Em análise",
        unavailable: "Não foi possível conferir", retry: "Consultar relatório salvo", generate: "Gerar leitura",
        refresh: "Atualizar leitura", follow: "Acompanhar análise", pending: "Consultando…",
        missingNote: "Sem relatório salvo elegível neste corte. As estatísticas permanecem disponíveis.",
        staleNote: "O relatório salvo precisa ser atualizado após mudanças nos dados.",
        pendingNote: "A análise já foi solicitada. Acompanhe o progresso sem iniciar outro job.",
        unavailableNote: "Não foi possível conferir o relatório salvo. Consulte novamente antes de solicitar uma leitura.",
        review: "Algumas afirmações exigem revisão; consulte as fontes."
    };
}
function commissionSavedPresentation(cache, snapshotId, saved = true) {
    cache = cache || {};
    const status = commissionSavedState(cache), words = commissionSavedWords();
    return { status, label: words[status], tone: status === "ready" ? "good" : "amber",
        note: status === "ready" ? "" : words[status === "queued" || status === "running" ? "pendingNote" : `${status}Note`],
        body: status === "ready" ? commissionReportMarkup({ ...cache.result, cached: saved || !!cache.result.cached }, snapshotId) : "",
        review: status === "ready" && cache.result.review_required ? words.review : "",
        action: words[status === "ready" || status === "stale" ? "refresh"
            : status === "queued" || status === "running" ? "follow" : "generate"],
        retry: words.retry };
}
function updateCommissionSavedCard(card, cache, snapshotId, saved = true) {
    const view = commissionSavedPresentation(cache, snapshotId, saved);
    const badge = $("[data-commission-cache-state]", card);
    if (badge) {
        badge.textContent = view.label;
        badge.className = `status-badge ${view.tone}`;
    }
    for (const [selector, text] of [["[data-commission-cache-note]", view.note], ["[data-commission-cache-review]", view.review]]) {
        const node = $(selector, card);
        if (node) {
            node.textContent = text;
            node.hidden = !text;
        }
    }
    const output = $("[data-commission-report-output]", card);
    if (output) {
        output.innerHTML = view.body;
        bindPlayerAndMatchLinks(output);
    }
    const action = $("[data-commission-report]", card);
    if (action) {
        action.hidden = view.status === "unavailable";
        action.dataset.forceRefresh = view.status === "ready" ? "1" : "0";
        action.textContent = view.action;
    }
    const retry = $("[data-commission-cache-retry]", card);
    if (retry) {
        retry.hidden = view.status !== "unavailable";
        retry.textContent = view.retry;
    }
}
async function openRequestedReport(careerId, scope, checkSaved, visible) {
    const base = `/api/careers/${careerId}/commission`;
    let pending;
    if (checkSaved && !scope.force_refresh) {
        const query = new URLSearchParams({ snapshot_id: String(scope.snapshot_id), mode: String(scope.mode) });
        if (scope.fixture_id)
            query.set("fixture_id", String(scope.fixture_id));
        if (scope.player_ea_id)
            query.set("player_ea_id", String(scope.player_ea_id));
        const saved = await api(`${base}/report-cache?${query}`);
        if (!visible())
            return null;
        const status = commissionSavedState(saved);
        if (status === "ready")
            return { ...saved.result, available: true, cached: true };
        if (status === "unavailable")
            throw new Error(commissionSavedWords().unavailableNote);
        if ((status === "queued" || status === "running") && saved.job_id) {
            pending = { status, job_id: saved.job_id, automatic: saved.automatic };
        }
    }
    let job = pending ?? await api(`${base}/report-jobs`, { method: "POST", body: JSON.stringify(scope) });
    if (!visible())
        return null;
    const id = job.job_id;
    const scopedJob = job.automatic ? `?snapshot_id=${encodeURIComponent(String(scope.snapshot_id))}` : "";
    if (["queued", "running"].includes(job.status) && (typeof id !== "string" || !id.trim()))
        throw new Error(tr("readingFailed"));
    for (let attempt = 0; job.status === "queued" || job.status === "running"; attempt++) {
        if (!visible())
            return null;
        if (attempt >= 240)
            throw new Error(tr("readingTimeout"));
        await new Promise(resolve => setTimeout(resolve, 1500));
        if (!visible())
            return null;
        job = await api(`${base}/report-jobs/${encodeURIComponent(id)}${scopedJob}`);
    }
    if (!visible())
        return null;
    if (job.status === "failed")
        throw new Error(job.error || tr("readingFailed"));
    return job.result || {};
}
function bindCommissionReportActions(root = content) {
    const commissionMode = $('[data-commission-mode]', root);
    const updateCommissionReportControls = () => { const mode = commissionMode?.value || 'match'; const matchWrap = $('[data-commission-fixture-wrap]', root), nextWrap = $('[data-commission-next-wrap]', root), playerWrap = $('[data-commission-player-wrap]', root); if (matchWrap)
        matchWrap.toggleAttribute('hidden', mode !== 'match'); if (nextWrap)
        nextWrap.toggleAttribute('hidden', mode !== 'next_match'); if (playerWrap)
        playerWrap.toggleAttribute('hidden', mode !== 'player'); };
    if (commissionMode) {
        commissionMode.onchange = updateCommissionReportControls;
        updateCommissionReportControls();
    }
    const reportCareerId = state.careerId;
    const viewSnapshot = state.snapshotId, version = pageRenderVersion;
    const visible = (node) => node.isConnected && version === pageRenderVersion
        && reportCareerId === state.careerId && viewSnapshot === state.snapshotId;
    $$('[data-commission-cache-retry]', root).forEach(button => button.onclick = async () => {
        if (!visible(button) || button.disabled)
            return;
        const card = button.closest('[data-commission-card]');
        if (!card)
            return;
        const snapshotId = Number(button.dataset.snapshotId);
        button.disabled = true;
        button.textContent = commissionSavedWords().pending;
        try {
            const cache = await api(`/api/careers/${reportCareerId}/commission/report-cache?snapshot_id=${snapshotId}&mode=team_identity`);
            if (visible(button))
                updateCommissionSavedCard(card, cache, snapshotId);
        }
        catch {
            if (visible(button))
                updateCommissionSavedCard(card, { state: "unavailable" }, snapshotId);
        }
        finally {
            if (visible(button)) {
                button.disabled = false;
                button.textContent = commissionSavedWords().retry;
            }
        }
    });
    $$('[data-commission-report]', root).forEach(button => button.onclick = async () => {
        if (!visible(button) || button.disabled)
            return;
        const card = button.closest('[data-commission-card]');
        const mode = String(button.dataset.mode || commissionMode?.value || 'match');
        const fixture = mode === 'next_match' ? $('[data-commission-next-fixture]', root) : $('[data-commission-fixture]', root);
        const player = $('[data-commission-player]', root);
        const target = String(button.dataset.reportTarget || button.closest('[data-report-slot]')?.getAttribute('data-report-slot') || '');
        const output = target ? $(`[data-report-slot="${target}"]`, root) : $('[data-commission-report-output]', root);
        const payload = { snapshot_id: Number(button.dataset.snapshotId || state.snapshotId), mode, force_refresh: button.dataset.forceRefresh === '1' };
        const fixtureId = Number(button.dataset.fixtureId || fixture?.value || 0), playerId = Number(button.dataset.playerEaId || player?.value || 0);
        if (mode === 'player' || mode === 'player_form' || mode === 'player_season' || mode === 'match_player' || mode === 'youth_development')
            payload.player_ea_id = playerId;
        if (mode === 'match' || mode === 'match_player' || mode === 'next_match')
            payload.fixture_id = fixtureId;
        button.disabled = true;
        const oldLabel = button.textContent;
        button.textContent = tr("readingPending");
        if (output)
            output.textContent = tr("readingPending");
        try {
            const result = await openRequestedReport(Number(reportCareerId), payload, button.hasAttribute("data-sport-reading"), () => visible(button));
            if (!result || !visible(button))
                return;
            if (card) {
                updateCommissionSavedCard(card, result.available
                    ? { state: "ready", result } : { state: result.reason === "source_changed" ? "stale" : "unavailable" }, payload.snapshot_id, false);
                if (!result.available && result.reason !== "source_changed" && result.deterministic && output) {
                    output.innerHTML = commissionReportMarkup(result.deterministic, payload.snapshot_id);
                    bindPlayerAndMatchLinks(output);
                }
                return;
            }
            if (output) {
                const reading = result.available ? result : result.deterministic;
                output.innerHTML = reading ? commissionReportMarkup(reading, payload.snapshot_id)
                    : `<p>${esc(result.message || tr("readingFailed"))}</p>`;
                bindPlayerAndMatchLinks(output);
                const playerPicker = $("[data-commission-stat-player]", output);
                const statsBody = $("[data-commission-stat-content]", output);
                if (playerPicker && statsBody)
                    playerPicker.onchange = () => {
                        const player = (reading?.player_statistics)
                            .find(item => item.playerEaId === Number(playerPicker.value));
                        if (player)
                            statsBody.innerHTML = commissionPlayerStatisticsBody(player);
                    };
                if (mode === "next_match")
                    bindSortableTables(output);
                if (result.available && button.hasAttribute("data-sport-reading"))
                    button.dataset.forceRefresh = "1";
            }
        }
        catch (error) {
            if (!visible(button))
                return;
            if (card)
                updateCommissionSavedCard(card, { state: "unavailable" }, payload.snapshot_id);
            else if (output)
                output.textContent = `${tr("readingFailed")} ${String(error?.message || error)}`;
        }
        finally {
            if (visible(button)) {
                button.disabled = false;
                if (!card)
                    button.textContent = button.dataset.forceRefresh === "1" ? tr("refreshReading") : oldLabel;
            }
        }
    });
}
function bindPlayerAndMatchLinks(root) {
    $$('[data-player]', root).forEach(button => button.onclick = event => {
        event.stopPropagation();
        navigate("player", { id: Number(button.dataset.player), tab: "overview" }, true, button);
    });
    $$('[data-match]', root).forEach(button => button.onclick = event => {
        event.stopPropagation();
        const data = { id: Number(button.dataset.match) };
        if (button.dataset.observationSnapshot) {
            data.observationSnapshotId = Number(button.dataset.observationSnapshot);
            data.cutoffSnapshotId = state.snapshotId;
        }
        if (button.dataset.evidenceSection) {
            data.evidenceSection = button.dataset.evidenceSection;
            data.evidencePlayerId = Number(button.dataset.evidencePlayer);
            const shown = state.routeData.cutoffSnapshotId === state.snapshotId
                ? state.routeData.observationSnapshotId : state.snapshotId;
            if (state.route === "match" && Number(state.routeData.id) === data.id
                && Number(shown) === Number(data.observationSnapshotId || state.snapshotId)) {
                focusReportEvidence(data);
                return;
            }
        }
        navigate("match", data, true, button);
    });
    $$("[data-evidence-youth]", root).forEach(button => button.onclick = () => {
        const data = { evidenceYouthId: Number(button.dataset.evidenceYouth) };
        if (state.route === "youth")
            focusReportEvidence(data);
        else
            navigate("youth", data);
    });
}
function bindContent() {
    bindSortableTables();
    $$('[data-club-tab]', content).forEach((button) => button.onclick = async (event) => { event.preventDefault(); state.clubTab = button.dataset.clubTab || "overview"; await render(false); });
    $$('[data-competition-list-tab]', content).forEach((button) => button.onclick = async (event) => { event.preventDefault(); state.competitionListTab = button.dataset.competitionListTab || "deeper"; await render(false); });
    const womensToggle = $('[data-hide-womens-football]', content);
    if (womensToggle)
        womensToggle.onchange = async () => { const settings = await api('/api/settings', { method: 'POST', body: JSON.stringify({ hideWomensFootball: womensToggle.checked }) }); if (state.status)
            state.status.settings = settings; clearApiCache(); toast(womensToggle.checked ? 'Women’s football is hidden' : 'Women’s football is visible'); await render(); };
    const languageSave = $('[data-save-atlas-language]', content);
    if (languageSave)
        languageSave.onclick = async () => { const language = $('[data-atlas-language]', content)?.value || 'pt-BR'; const settings = await api('/api/settings', { method: 'POST', body: JSON.stringify({ language }) }); if (state.status)
            state.status.settings = settings; clearApiCache(); updateSystemUi(); toast(tr('languageSaved')); await render(); };
    const refreshSetup = async () => { await render(false); };
    const workspaceCreateForm = $('[data-workspace-create-form]', content);
    if (workspaceCreateForm)
        workspaceCreateForm.onsubmit = async (event) => { event.preventDefault(); const name = String(new FormData(workspaceCreateForm).get('name') || '').trim(); if (!name)
            return; await api('/api/workspaces/create', { method: 'POST', body: JSON.stringify({ name }) }); toast(`Career save “${name}” created`); await refreshSetup(); };
    const workspaceCloneForm = $('[data-workspace-clone-form]', content);
    if (workspaceCloneForm)
        workspaceCloneForm.onsubmit = async (event) => { event.preventDefault(); const name = String(new FormData(workspaceCloneForm).get('name') || '').trim(); if (!name)
            return; await api('/api/workspaces/clone', { method: 'POST', body: JSON.stringify({ name }) }); toast(`Branch “${name}” created`); await refreshSetup(); };
    $$('[data-workspace-activate]', content).forEach(button => button.onclick = async () => { const workspaceId = String(button.dataset.workspaceActivate || ''); if (!workspaceId || !confirm('Switch to this career save? Project Atlas Tracker will close cleanly and use it on the next start.'))
        return; toast('Switching career save'); await api('/api/workspaces/activate', { method: 'POST', body: JSON.stringify({ workspaceId, restart: true }) }); });
    $$('[data-workspace-bind-approve]', content).forEach(button => button.onclick = async () => { const workspaceId = String(button.dataset.workspaceBindApprove || ''); if (!workspaceId || !confirm('Assign the detected FC26 career to this career save?'))
        return; const result = await api('/api/workspaces/binding/approve', { method: 'POST', body: JSON.stringify({ workspaceId }) }); clearApiCache(); await refreshCareerBootstrap(false); const imported = Array.isArray(result?.imports) && result.imports.some((item) => ['imported', 'duplicate'].includes(String(item?.status || ''))); if (state.careerId && state.snapshotId) {
        toast(imported ? 'Career assigned · snapshot imported' : 'Career assigned');
        navigate('overview');
    }
    else {
        toast('Assignment saved · import still needs attention');
        await refreshSetup();
    } });
    $$('[data-workspace-bind-cancel]', content).forEach(button => button.onclick = async () => { await api('/api/workspaces/binding/cancel', { method: 'POST', body: JSON.stringify({ workspaceId: String(button.dataset.workspaceBindCancel || '') }) }); toast('Detected assignment discarded'); await refreshSetup(); });
    $$('[data-workspace-archive]', content).forEach(button => button.onclick = async () => { const workspaceId = String(button.dataset.workspaceArchive || ''), name = String(button.dataset.workspaceName || 'Career'); if (!workspaceId || !confirm(`Archive “${name}”? Its data will be retained.`))
        return; await api('/api/workspaces/archive', { method: 'POST', body: JSON.stringify({ workspaceId, archived: true }) }); toast(`“${name}” archived`); await refreshSetup(); });
    $$('[data-workspace-restore]', content).forEach(button => button.onclick = async () => { const workspaceId = String(button.dataset.workspaceRestore || ''), name = String(button.dataset.workspaceName || 'Career'); await api('/api/workspaces/archive', { method: 'POST', body: JSON.stringify({ workspaceId, archived: false }) }); toast(`“${name}” restored`); await refreshSetup(); });
    $$('[data-save-llm-config]', content).forEach(button => button.onclick = async () => {
        const provider = $('[data-llm-provider]', content)?.value;
        if (!provider)
            return;
        const cloudConsent = Boolean($('[data-llm-cloud-consent]', content)?.checked);
        const cloudFailoverConsent = Boolean($('[data-llm-failover-consent]', content)?.checked);
        const keys = {};
        $$('[data-llm-key]', content).forEach(input => {
            const name = String(input.dataset.llmKey || '');
            const value = String(input.value || '').trim();
            if (name && value)
                keys[name] = value;
        });
        try {
            await api('/api/llm/config', { method: 'POST', body: JSON.stringify({
                    provider, keys, cloud_consent: cloudConsent, cloud_failover_consent: cloudFailoverConsent
                }) });
            state.llmProvider = provider;
            const saved = Object.keys(keys).length;
            toast(saved ? `AI configuration saved (${saved} key${saved > 1 ? 's' : ''})` : 'AI provider saved');
        }
        catch (error) {
            toast(`Error saving configuration: ${error.message}`);
        }
        finally {
            $$('[data-llm-key]', content).forEach(input => { input.value = ''; });
        }
        await render(false);
    });
    $$('[data-remove-llm-key]', content).forEach(button => button.onclick = async () => {
        const name = String(button.dataset.removeLlmKey || '');
        if (!name || !confirm(`Remove the saved ${name} key?`))
            return;
        try {
            await api('/api/llm/config', { method: 'POST', body: JSON.stringify({ remove: [name] }) });
            toast(`${name} key removed`);
        }
        catch (error) {
            toast(`Error removing key: ${error.message}`);
        }
        await render(false);
    });
    $$('[data-route]', content).forEach(button => button.onclick = event => {
        event.stopPropagation();
        const data = {};
        if (button.dataset.comparePlayer)
            data.first = Number(button.dataset.comparePlayer);
        if (button.dataset.comparePosition)
            data.filter = button.dataset.comparePosition;
        if (button.hasAttribute("data-open-current-month"))
            data.currentMonth = true;
        navigate(String(button.dataset.route), data, true, button);
    });
    bindPlayerAndMatchLinks(content);
    $$('[data-club]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate('club', { id: Number(n.dataset.club) }); });
    $$('[data-competition]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate('competition', { id: Number(n.dataset.competition), tab: state.competitionTab || 'results' }); });
    $$('[data-world-competition]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate('world-competition', { id: Number(n.dataset.worldCompetition) }); });
    $$('[data-player-tab]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate('player', { ...state.routeData, tab: n.dataset.playerTab }, true); });
    $$('[data-player-comparison-scope]', content).forEach((n) => n.onclick = async (e) => { e.stopPropagation(); state.playerComparisonScope = n.dataset.playerComparisonScope === 'league' ? 'league' : 'club'; await render(false); });
    $$('[data-player-comparison-mode]', content).forEach(select => select.onchange = async () => { state.playerComparisonMode = select.value === 'position' ? 'position' : 'group'; await render(false); });
    $$('[data-competition-tab]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); navigate('competition', { ...state.routeData, tab: n.dataset.competitionTab }, true); });
    $$('[data-loan-scope]', content).forEach((n) => n.onclick = async (e) => { e.stopPropagation(); state.loanScope = n.dataset.loanScope || 'club'; await render(false); });
    $$('[data-movement-season]', content).forEach(select => select.onchange = async () => { state.movementSeasonIndex = Number(select.value); clearApiCache(); await render(false); });
    $$('[data-analysis-season]', content).forEach(select => select.onchange = () => { state.analysisSeasonIndex = Number(select.value); clearApiCache(); void render(); });
    $$('[data-records-season]', content).forEach(select => select.onchange = async () => { state.recordsSeasonIndex = Number(select.value); clearApiCache(); await render(false); });
    $$('[data-season-report-season]', content).forEach(select => select.onchange = () => {
        const snapshot = state.snapshots.find(item => Number(item.season_index) === Number(select.value));
        if (snapshot)
            selectSnapshot(Number(snapshot.id));
    });
    $$('[data-season-report-tab]', content).forEach(button => button.onclick = () => {
        state.seasonReportTab = button.dataset.seasonReportTab || "temporal";
        void render();
    });
    $$('[data-season-report-print]', content).forEach(button => button.onclick = () => window.print());
    $$('[data-season-report-csv]', content).forEach(button => button.onclick = () => exportSeasonReportCsv());
    $$('[data-season-report-image]', content).forEach(button => button.onclick = () => exportSeasonInfographic(button.dataset.seasonReportImage === 'square' ? 'square' : 'portrait'));
    $$('[data-analysis-tab]', content).forEach((n) => n.onclick = (e) => { e.stopPropagation(); state.analysisTab = n.dataset.analysisTab || 'overview'; void render(); });
    $$('[data-commission-ollama]', content).forEach((n) => n.onclick = async () => { const out = $('[data-commission-ai-output]', content); n.disabled = true; n.textContent = 'Analyzing locally…'; if (out)
        out.textContent = 'Waiting for the local model. The Atlas panel remains available.'; try {
        const result = await api(`/api/careers/${state.careerId}/commission/ollama`, { method: 'POST', body: JSON.stringify({ snapshot_id: Number(n.dataset.snapshotId) }) });
        if (out) {
            const notes = result.observations || [];
            out.innerHTML = notes.length ? notes.map((item) => `<p><strong>EA ID ${esc(item.player_ea_id)}</strong> ${esc(item.text)}<small class="table-subline">Evidence: ${esc(item.evidence.join(' · '))}</small></p>`).join('') : esc(result.message || 'No additional observations returned.');
        }
        n.textContent = result.fallback ? 'Try local analysis again' : 'Refresh local analysis';
    }
    catch (error) {
        if (out)
            out.textContent = `Local analysis failed. The Atlas statistics remain available. ${String(error?.message || error)}`;
        n.textContent = 'Try local analysis again';
    }
    finally {
        n.disabled = false;
    } });
    bindCommissionReportActions(content);
    const reportCareerId = state.careerId;
    const retroButton = $('[data-retroactive-reports]', content);
    const retroOutput = $('[data-retroactive-progress]', content);
    const pollRetroactive = async (jobId) => {
        if (!retroButton || retroButton.__pollingJob === jobId)
            return;
        retroButton.__pollingJob = jobId;
        if (retroButton)
            retroButton.disabled = true;
        try {
            let job;
            do {
                if (!retroButton.isConnected)
                    return;
                job = await api(`/api/careers/${reportCareerId}/commission/retroactive-report-jobs/${jobId}`);
                if (retroOutput) {
                    const totalCount = Number(job.total_tasks ?? job.total ?? 0), completedCount = Number(job.completed_tasks ?? job.completed ?? 0), total = num(totalCount), completed = num(completedCount), pct = totalCount ? Math.round(completedCount * 100 / totalCount) : 0;
                    const heading = job.status === 'paused_offline' ? tr('retroPaused') : job.status === 'complete_with_warnings' || job.status === 'failed' ? tr('retroFailed') : job.status === 'complete' ? tr('retroDone') : tr('retroWorking');
                    retroOutput.innerHTML = `<p><strong>${heading}</strong> · ${completed}/${total} (${pct}%)</p><p>${esc(job.current_task || job.current || '')}<br>Generated: ${num(job.generated)} · reused: ${num(job.reused)} · review: ${num(job.review_required)} · failed: ${num(job.failed)} · missing: ${num(job.skipped_missing_data)} · pending: ${num(job.pending)}</p>${job.backup_path ? `<small>${tr('retroBackup')}: ${esc(job.backup_path)}</small>` : ''}${job.error ? `<p class="status-badge amber">${esc(job.error)}</p>` : ''}`;
                    if (retroButton && ['paused_offline', 'paused', 'complete_with_warnings', 'failed'].includes(job.status))
                        retroButton.textContent = tr('retroResume');
                }
                if (['queued', 'running'].includes(job.status))
                    await new Promise(resolve => setTimeout(resolve, 2000));
            } while (['queued', 'running'].includes(job.status));
            sessionStorage.removeItem(`atlas-retro-${reportCareerId}`);
            if (job.status === 'complete')
                toast(tr('retroDone'));
        }
        catch (error) {
            if (retroOutput)
                retroOutput.innerHTML = `<p class="status-badge amber">${esc(String(error?.message || error))}</p>`;
            sessionStorage.removeItem(`atlas-retro-${reportCareerId}`);
        }
        finally {
            delete retroButton.__pollingJob;
            if (retroButton)
                retroButton.disabled = false;
        }
    };
    if (retroButton)
        retroButton.onclick = async () => {
            retroButton.disabled = true;
            if (retroOutput)
                retroOutput.innerHTML = `<p>${tr('retroBackup')}…</p>`;
            try {
                const started = await api(`/api/careers/${reportCareerId}/commission/retroactive-report-jobs`, { method: 'POST', body: JSON.stringify({ season_index: Number(retroButton.dataset.seasonIndex) }) });
                sessionStorage.setItem(`atlas-retro-${reportCareerId}`, started.job_id);
                await pollRetroactive(started.job_id);
            }
            catch (error) {
                retroButton.disabled = false;
                if (retroOutput)
                    retroOutput.innerHTML = `<p class="status-badge amber">${esc(String(error?.message || error))}</p>`;
            }
        };
    const pendingRetro = sessionStorage.getItem(`atlas-retro-${reportCareerId}`);
    if (pendingRetro && retroButton)
        void pollRetroactive(pendingRetro);
    $$('[data-snapshot]', content).forEach((n) => n.onclick = () => selectSnapshot(Number(n.dataset.snapshot)));
    const commissionSeason = $("[data-commission-season]", content);
    if (commissionSeason)
        commissionSeason.onchange = () => selectSnapshot(Number(commissionSeason.value));
    $$('[data-action]', content).forEach((n) => n.onclick = () => handleAction(n.dataset.action));
    $$('[data-media-source]', content).forEach((n) => n.onclick = async () => { const result = await api('/api/media/sources/pick', { method: 'POST', body: JSON.stringify({ sourceType: n.dataset.mediaSource }) }); if (result.ok) {
        toast('Media source added');
        await render(false);
    } });
    $$('[data-remove-source]', content).forEach((n) => n.onclick = async () => { await api('/api/media/sources/remove', { method: 'POST', body: JSON.stringify({ sourceId: Number(n.dataset.removeSource) }) }); await render(false); });
    $$('[data-assign-asset]', content).forEach((n) => n.onclick = async () => { const id = Number(n.dataset.assignAsset), entityType = $(`[data-assign-type="${id}"]`, content).value, eaId = Number($(`[data-assign-id="${id}"]`, content).value); await api('/api/media/assign', { method: 'POST', body: JSON.stringify({ assetId: id, entityType, eaId }) }); clearApiCache(); toast('Media asset assigned'); await render(false); });
    $$('[data-save-competition-media]', content).forEach((n) => n.onclick = async () => { const objectId = Number(n.dataset.saveCompetitionMedia), input = $(`[data-competition-media-id="${objectId}"]`, content), raw = String(input?.value || '').trim(); await api('/api/media/competition-mappings', { method: 'POST', body: JSON.stringify({ snapshotId: state.snapshotId, competitionObjectId: objectId, mediaCompetitionId: raw ? Number(raw) : null }) }); clearApiCache(); toast(raw ? 'Competition logo assigned' : 'Assignment removed'); await render(false); });
}
function bindShell() {
    careerSelect.onchange = () => { void selectCareer(Number(careerSelect.value)); };
    snapshotSelect.onchange = () => selectSnapshot(Number(snapshotSelect.value));
    $("#backButton").onclick = () => goHistory(-1);
    $("#forwardButton").onclick = () => goHistory(1);
    $("#scanButton").onclick = () => handleAction("scan");
    $("#workspaceBadge").onclick = () => navigate("setup");
    $("#globalSearch").onclick = openSearch;
    $("#windowMenu").onclick = toggleStatus;
    const sidebar = $("#atlasSidebar");
    const menu = $("#mobileNavButton");
    const backdrop = $("#mobileNavBackdrop");
    const mobile = matchMedia("(max-width: 1080px)");
    const toggleMenu = (open, returnFocus = false) => {
        sidebar.toggleAttribute("data-mobile-open", open);
        menu.setAttribute("aria-expanded", String(open));
        backdrop.hidden = !open;
        if (open)
            (sidebar.querySelector("[aria-current='page']")
                || sidebar.querySelector(".nav-primary"))?.focus();
        else if (returnFocus)
            menu.focus();
    };
    menu.onclick = () => toggleMenu(!sidebar.hasAttribute("data-mobile-open"), true);
    backdrop.onclick = () => toggleMenu(false, true);
    mobile.addEventListener("change", () => toggleMenu(false));
    $$('[data-route]', sidebar).forEach(button => button.onclick = () => {
        if (mobile.matches)
            toggleMenu(false, true);
        navigate(String(button.dataset.route));
    });
    document.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            if (sidebar.hasAttribute("data-mobile-open"))
                toggleMenu(false);
            openSearch();
        }
        if (e.key === "Tab" && sidebar.hasAttribute("data-mobile-open")) {
            const controls = $$("button, summary", sidebar)
                .filter(element => !element.closest("[hidden], button:disabled")
                && (!element.closest("details:not([open])") || element.tagName === "SUMMARY"));
            const edge = e.shiftKey ? controls[0] : controls.at(-1);
            if (document.activeElement === edge) {
                e.preventDefault();
                (e.shiftKey ? controls.at(-1) : controls[0])?.focus();
            }
        }
        if (e.key === "Escape") {
            if (sidebar.hasAttribute("data-mobile-open"))
                toggleMenu(false, true);
            closeSearch();
            statusPopover.classList.add("hidden");
        }
        if (!searchPalette.classList.contains("hidden")) {
            if (e.key === "ArrowDown") {
                e.preventDefault();
                moveSearch(1);
            }
            if (e.key === "ArrowUp") {
                e.preventDefault();
                moveSearch(-1);
            }
            if (e.key === "Enter") {
                e.preventDefault();
                openSearchSelection();
            }
        }
    });
    document.addEventListener("mousedown", (e) => {
        if (e.button === 3) {
            e.preventDefault();
            goHistory(-1);
        }
        if (e.button === 4) {
            e.preventDefault();
            goHistory(1);
        }
    });
    searchInput.oninput = debounce(runSearch, 160);
}
async function handleAction(action) {
    if (action === "setup") {
        navigate("setup");
        return;
    }
    if (action === "scan") {
        clearApiCache();
        const r = await api("/api/import/scan", { method: "POST", body: "{}" });
        await refreshCareerBootstrap(false);
        const pending = r.some((item) => String(item?.status || "") === "pending");
        toast(pending ? "Career detected · confirm assignment" : `${r.length} export packages processed`);
        if (pending && !state.careers.length) {
            navigate("setup");
            return;
        }
        await render();
        return;
    }
    if (action === "rebuild-competition-media") {
        await api("/api/media/competition-mappings/rebuild", { method: "POST", body: JSON.stringify({ snapshotId: state.snapshotId }) });
        toast("Competition mappings rebuilt");
        if (state.route === "media") {
            await render(false);
        }
        return;
    }
    if (action === "scan-media") {
        const r = await api("/api/media/scan", { method: "POST", body: "{}" });
        toast(r.alreadyRunning ? "A media index is already running" : "Quick media index started");
        startMediaProgressPolling();
        if (state.route === "media") {
            await render(false);
        }
        return;
    }
    if (action === "media-pause") {
        await api("/api/media/pause", { method: "POST", body: "{}" });
        toast("WebP processing paused");
        await refreshMediaProgress();
        return;
    }
    if (action === "media-resume") {
        await api("/api/media/resume", { method: "POST", body: "{}" });
        toast("WebP processing resumed");
        startMediaProgressPolling();
        return;
    }
    if (action === "media-cancel") {
        await api("/api/media/cancel", { method: "POST", body: "{}" });
        toast("Index will stop after the current file block");
        return;
    }
    if (action === "import-main-db") {
        toast("Reading Main DB …");
        const r = await api("/api/reference/pick-main-db", { method: "POST", body: "{}" });
        if (r.ok) {
            state.status = await api("/api/status");
            updateSystemUi();
            toast("EA FC reference data updated");
            await render();
        }
        return;
    }
    if (action === "pick-folder") {
        const r = await api("/api/config/pick-folder", { method: "POST", body: "{}" });
        if (r.path) {
            $("#rootPath", content).value = r.path;
            state.status = await api("/api/status");
            updateSystemUi();
        }
        return;
    }
    if (action === "save-root") {
        const path = $("#rootPath", content).value;
        await api("/api/config/snapshot-root", { method: "POST", body: JSON.stringify({ path }) });
        state.status = await api("/api/status");
        updateSystemUi();
        toast("Snapshot folder saved");
    }
}
const matchStatsRoutes = new Set([
    "overview", "match-center", "schedule", "results", "match", "analysis", "commission",
    "player", "snapshots", "imports", "chronology", "squad", "club", "competition", "competitions",
]);
let statusPollInProgress = false;
function matchStatsChanged(previous, next) {
    if (previous?.revision && next?.revision)
        return previous.revision !== next.revision;
    return previous?.lastImportAt !== next?.lastImportAt ||
        previous?.exports !== next?.exports || previous?.linked !== next?.linked ||
        previous?.pending !== next?.pending;
}
async function pollStatus() {
    if (statusPollInProgress || loadingCareer)
        return;
    statusPollInProgress = true;
    try {
        const previousStatus = state.status;
        const previousCareerId = state.careerId;
        const selection = careerSelectionVersion;
        const followedLatest = Number(state.snapshots[0]?.id) === state.snapshotId;
        const previousSnapshot = state.snapshotId;
        const oldCareerDate = String(state.careerClock?.careerDate || "");
        const nextStatus = await api("/api/status");
        if (selection !== careerSelectionVersion)
            return;
        const snapshotChanged = Number(nextStatus.snapshotCount || 0) !== Number(previousStatus?.snapshotCount || 0);
        const statsChanged = matchStatsChanged(previousStatus?.matchStats, nextStatus.matchStats);
        if (snapshotChanged || statsChanged)
            clearApiCache();
        let clockChanged = false;
        if (snapshotChanged)
            await refreshCareerBootstrap(!followedLatest || state.snapshotId !== previousSnapshot, nextStatus);
        else {
            const careerId = state.careerId;
            if (careerId) {
                const clock = await api(`/api/careers/${careerId}/clock?view=summary`);
                if (state.careerId === careerId) {
                    state.careerClock = clock;
                    clockChanged = careerId === previousCareerId && String(clock.careerDate || "") !== oldCareerDate;
                }
            }
            state.status = nextStatus;
            if (clockChanged)
                fillSelectors();
            updateSystemUi();
        }
        if (selection !== careerSelectionVersion)
            return;
        const refreshMatchStats = statsChanged && matchStatsRoutes.has(state.route);
        if (snapshotChanged || clockChanged || refreshMatchStats || state.pendingLiveRender) {
            state.pendingLiveRender = false;
            await render();
            if (snapshotChanged || clockChanged)
                toast(snapshotChanged ? "New snapshot data loaded" : `Career date updated to ${dateText(state.careerClock?.careerDate)}`);
        }
    }
    catch { }
    finally {
        statusPollInProgress = false;
    }
}
function toggleStatus() { statusPopover.classList.toggle("hidden"); statusPopover.innerHTML = `<div class="status-line"><span>Version</span><b>v${esc(state.status?.version || "–")}</b></div><div class="status-line"><span>Careers</span><b>${num(state.status?.careerCount)}</b></div><div class="status-line"><span>Snapshots</span><b>${num(state.status?.snapshotCount)}</b></div><div class="status-line"><span>Ready</span><b>${num(state.status?.readyCount)}</b></div><div class="status-line"><span>Watcher</span><b class="positive">Active</b></div>`; }
function openSearch() { searchPalette.classList.remove("hidden"); searchInput.value = ""; searchResults.innerHTML = '<div class="muted" style="padding:18px">Enter a name or EA ID.</div>'; state.searchResults = []; state.searchIndex = -1; setTimeout(() => searchInput.focus(), 30); }
function closeSearch() { searchPalette.classList.add("hidden"); state.searchResults = []; state.searchIndex = -1; }
async function runSearch() {
    const q = searchInput.value.trim();
    const snapshotId = state.snapshotId;
    if (!q) {
        state.searchResults = [];
        state.searchIndex = -1;
        searchResults.innerHTML = '<div class="muted" style="padding:18px">Enter a name or EA ID.</div>';
        return;
    }
    const results = await api(`/api/search?snapshot_id=${snapshotId}&q=${encodeURIComponent(q)}`);
    if (state.snapshotId !== snapshotId || searchInput.value.trim() !== q || searchPalette.classList.contains("hidden"))
        return;
    state.searchResults = results;
    state.searchIndex = state.searchResults.length ? 0 : -1;
    renderSearchResults();
}
function renderSearchResults() { searchResults.innerHTML = state.searchResults.map((r, i) => `<button class="palette-result ${i === state.searchIndex ? "active" : ""}" data-search-index="${i}"><span class="avatar ${r.type === "club" ? "club" : ""}">${esc(initials(r.label))}</span><span class="palette-result-copy"><strong>${esc(r.label)}</strong><small>${esc(r.subtitle || r.type)} · ID ${num(r.id)}</small></span><span>${r.type === "player" ? `${positionBadge(r.extra)} ${overallBadge(r.meta)}` : r.type === "club" ? overallBadge(r.meta) : statusBadge("Competition")}</span></button>`).join("") || '<div class="muted" style="padding:18px">No results.</div>'; $$('[data-search-index]', searchResults).forEach((b) => b.onclick = () => { state.searchIndex = Number(b.dataset.searchIndex); openSearchSelection(); }); }
function moveSearch(delta) {
    if (!state.searchResults.length)
        return;
    state.searchIndex = (state.searchIndex + delta + state.searchResults.length) % state.searchResults.length;
    renderSearchResults();
    $('[data-search-index].active', searchResults)?.scrollIntoView({ block: "nearest" });
}
function openSearchSelection() {
    const r = state.searchResults[state.searchIndex];
    if (!r)
        return;
    closeSearch();
    navigate(r.type === "player" ? "player" : r.type === "club" ? "club" : "competition", { id: Number(r.id) });
}
function debounce(fn, ms) { let timer; return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); }; }
bootstrap();
