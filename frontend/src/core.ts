"use strict";
let mediaProgressTimer: number | null = null;
let lastMediaProgressPhase: string | null = null;
let lastMediaPending: number | null = null;
let mediaRefreshPending = false;
const apiCache = new Map<string, { time: number; value: Promise<any> }>();
const pendingApiReads = new Map<string, Promise<any>>();

interface AtlasState {
    status: StatusResponse | null;
    careers: CareerSummary[];
    snapshots: SnapshotSummary[];
    careerClock: CareerClock | null;
    careerId: number | null;
    snapshotId: number | null;
    route: string;
    routeData: JsonRecord;
    history: AtlasHistoryEntry[];
    historyIndex: number;
    searchResults: SearchResult[];
    searchIndex: number;
    playerTab: string;
    playerComparisonScope: "club" | "league";
    playerComparisonMode: "group" | "position";
    squadQuery: string;
    squadPosition: string;
    squadSort: string;
    competitionQuery: string;
    matchCompetition: string;
    compareFrom: number | null;
    compareTo: number | null;
    competitionTab: string;
    chronologyType: string;
    chronologyQuery: string;
    loanScope: string;
    transferScope: string;
    movementSeasonIndex: number | null;
    analysisSeasonIndex: number | null;
    recordsSeasonIndex: number | null;
    seasonReportTab: string;
    analysisTab: string;
    clubTab: string;
    competitionListTab: string;
    mediaType: string;
    mediaStatus: string;
    mediaSources: JsonRecord[] | null;
    manualSeasonId: number | null;
    manualClubNameId: number | null;
    manualReportSeasonSelection: string;
    manualTab: string;
    manualEditKind: string | null;
    manualEditId: number | null;
    manualDraftCompetitionId: number | null;
    manualQuickEntry: boolean;
    pendingLiveRender: boolean;
    llmProvider: string;
}

const state: AtlasState = {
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

const $ = <T extends Element = any>(selector: string, root: ParentNode = document): T => root.querySelector(selector) as T;
const $$ = <T extends Element = HTMLElement>(selector: string, root: ParentNode = document): T[] => Array.from(root.querySelectorAll<T>(selector));
const content = $<HTMLElement>("#content");
const toastEl = $<HTMLElement>("#toast");

function toast(message: string) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.add("visible");
    setTimeout(() => {
        toastEl.classList.remove("visible");
    }, 3000);
}

const careerSelect = $<HTMLSelectElement>("#careerSelect");
const snapshotSelect = $<HTMLSelectElement>("#snapshotSelect");
const searchPalette = $<HTMLElement>("#searchPalette");
const searchInput = $<HTMLInputElement>("#searchInput");
const searchResults = $<HTMLElement>("#searchResults");
const statusPopover = $<HTMLElement>("#statusPopover");
const iconSvg = (path: string): string => `<svg viewBox="0 0 24 24" fill="none"><path d="${path}" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const ICONS: Record<string, string> = {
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
function applyIcons(root: ParentNode = document): void {
    $$('[data-icon]', root).forEach((n: any) => {
        const key = n.dataset.icon;
        if (key && ICONS[key])
            n.innerHTML = ICONS[key];
    });
}
const ATLAS_TEXT: Record<string, Record<string, string>> = {
  "pt-BR": {
        careerHistoryValue: "Histórico da carreira", readingTimeout: "A análise continua em segundo plano. Consulte-a novamente mais tarde.", playerOverview: "Resumo", lastAppearance: "Última atuação registrada", minutesPlayed: "Minutos", matchRating: "Nota", matchPosition: "Posição na partida", unidentifiedTeam: "Equipe não identificada", matchReading: "Leitura da partida", dataSummary: "Resumo pelos dados do jogo", commissionReading: "Comissão técnica", filteredClaims: "O Atlas filtrou afirmações sem suporte nas fontes.", refreshReading: "Atualizar análise", readingPending: "Preparando análise…", readingFailed: "Análise indisponível.", readAppearance: "Analisar esta atuação", readMatch: "Analisar esta partida", readPlayer: "Analisar este jogador",navOverview:"Visão geral",navChronology:"Linha do tempo",navManual:"Dados históricos",navMatches:"Central de partidas",navSchedule:"Calendário",navResults:"Resultados",navCompetitions:"Competições",navSquad:"Elenco",navContracts:"Contratos",navTransfers:"Transferências",navLoans:"Empréstimos",navYouth:"Base FC26",navCommission:"Comissão técnica",navAnalysis:"Análises",navRecords:"Recordes",navSeasonReport:"Relatórios",navCompare:"Comparar snapshots",navSnapshots:"Snapshots",navImports:"Importações",navMedia:"Biblioteca de mídia",navSetup:"Configurações",crumbOverview:"Visão geral",crumbCommission:"Comissão técnica",crumbAnalysis:"Análises",crumbMatches:"Partidas",crumbMatch:"Partida",crumbSquad:"Elenco",crumbPlayer:"Perfil do jogador",crumbSetup:"Configurações",setupLanguage:"Idioma do Atlas",setupLanguageHelp:"Define o idioma da interface principal e das análises da Comissão Técnica.",saveLanguage:"Salvar idioma",languageSaved:"Idioma do Atlas atualizado.",commissionNote:"Nota da comissão",claimFact:"Fato observado",claimInference:"Inferência baseada em evidências",claimHypothesis:"Hipótese esportiva",claimLimit:"Limite da evidência",claimsFiltered:"Afirmações filtradas",interpretationNotScored:"Qualidade interpretativa não avaliada independentemente",reportOnDemand:"Análises sob demanda",generateReport:"Gerar análise",retroTitle:"Analisar histórico da carreira",retroHelp:"Gera relatórios da temporada selecionada em ordem cronológica. Atualiza partidas, jogadores e avaliações acumuladas; retoma após interrupções e sinaliza dados ausentes.",retroStart:"Gerar análises históricas",retroResume:"Retomar análises históricas",retroWorking:"Processando análises históricas",retroPaused:"Pausado: provedor indisponível. O progresso foi salvo; clique em retomar.",retroFailed:"Concluído com falhas ou dados ausentes",retroDone:"Análises históricas concluídas",retroBackup:"Backup criado antes da geração"},
  "en-GB": {
        careerHistoryValue: "Career record", readingTimeout: "The analysis continues in the background. Check again later.", playerOverview: "Overview", lastAppearance: "Last recorded appearance", minutesPlayed: "Minutes", matchRating: "Rating", matchPosition: "Match position", unidentifiedTeam: "Unidentified team", matchReading: "Match reading", dataSummary: "Summary from recorded data", commissionReading: "Technical commission", filteredClaims: "Atlas filtered claims unsupported by the evidence.", refreshReading: "Refresh analysis", readingPending: "Preparing analysis…", readingFailed: "Analysis unavailable.", readAppearance: "Analyze this appearance", readMatch: "Analyze this match", readPlayer: "Analyze this player",navOverview:"Overview",navChronology:"Career timeline",navManual:"Historical data",navMatches:"Match Centre",navSchedule:"Schedule",navResults:"Results",navCompetitions:"Competitions",navSquad:"Squad",navContracts:"Contracts",navTransfers:"Transfer history",navLoans:"Loans",navYouth:"FC26 youth",navCommission:"Technical commission",navAnalysis:"Analysis",navRecords:"Records",navSeasonReport:"Reports",navCompare:"Snapshot comparison",navSnapshots:"Snapshots",navImports:"Imports",navMedia:"Media library",navSetup:"Settings",crumbOverview:"Overview",crumbCommission:"Technical commission",crumbAnalysis:"Analysis",crumbMatches:"Matches",crumbMatch:"Match",crumbSquad:"Squad",crumbPlayer:"Player profile",crumbSetup:"Settings",setupLanguage:"Atlas language",setupLanguageHelp:"Sets the main interface and Technical Commission analysis language.",saveLanguage:"Save language",languageSaved:"Atlas language updated.",commissionNote:"Commission note",claimFact:"Observed fact",claimInference:"Evidence-based inference",claimHypothesis:"Sports hypothesis",claimLimit:"Evidence limitation",claimsFiltered:"Claims filtered",interpretationNotScored:"Interpretation quality not independently scored",reportOnDemand:"On-demand analysis",generateReport:"Generate analysis",retroTitle:"Analyse career history",retroHelp:"Generate reports for the selected season in chronological order. Update match, player and accumulated assessments; resume after interruptions and flag missing data.",retroStart:"Generate historical reports",retroResume:"Resume historical reports",retroWorking:"Processing historical reports",retroPaused:"Paused: the provider is unavailable. Progress is saved; select resume to continue.",retroFailed:"Completed with failures or missing data",retroDone:"Historical reports complete",retroBackup:"Backup created before generation"},
  "es-ES": {
        careerHistoryValue: "Historial de carrera", readingTimeout: "El análisis continúa en segundo plano. Consúltalo más tarde.", playerOverview: "Resumen", lastAppearance: "Última actuación registrada", minutesPlayed: "Minutos", matchRating: "Nota", matchPosition: "Posición en el partido", unidentifiedTeam: "Equipo sin identificar", matchReading: "Lectura del partido", dataSummary: "Resumen según los datos del juego", commissionReading: "Comisión técnica", filteredClaims: "Atlas filtró afirmaciones sin respaldo en los datos.", refreshReading: "Actualizar análisis", readingPending: "Preparando análisis…", readingFailed: "Análisis no disponible.", readAppearance: "Analizar esta actuación", readMatch: "Analizar este partido", readPlayer: "Analizar este jugador",navOverview:"Resumen",navChronology:"Cronología",navManual:"Datos históricos",navMatches:"Centro de partidos",navSchedule:"Calendário",navResults:"Resultados",navCompetitions:"Competiciones",navSquad:"Plantilla",navContracts:"Contratos",navTransfers:"Historial de traspasos",navLoans:"Cesiones",navYouth:"Cantera FC26",navCommission:"Comisión técnica",navAnalysis:"Análisis",navRecords:"Récords",navSeasonReport:"Informes",navCompare:"Comparar snapshots",navSnapshots:"Snapshots",navImports:"Importaciones",navMedia:"Biblioteca multimedia",navSetup:"Ajustes",crumbOverview:"Resumen",crumbCommission:"Comisión técnica",crumbAnalysis:"Análise",crumbMatches:"Partidos",crumbMatch:"Partido",crumbSquad:"Plantilla",crumbPlayer:"Perfil del jugador",crumbSetup:"Ajustes",setupLanguage:"Idioma de Atlas",setupLanguageHelp:"Define el idioma de la interfaz principal y de los análisis de la Comisión Técnica.",saveLanguage:"Guardar idioma",languageSaved:"Idioma de Atlas actualizado.",commissionNote:"Nota de la comisión",claimFact:"Hecho observado",claimInference:"Inferencia basada en evidencias",claimHypothesis:"Hipótesis deportiva",claimLimit:"Límite de la evidencia",claimsFiltered:"Afirmaciones filtradas",interpretationNotScored:"Calidad interpretativa no evaluada de forma independiente",reportOnDemand:"Análisis bajo demanda",generateReport:"Generar análisis",retroTitle:"Analizar el historial de la carrera",retroHelp:"Genera informes para la temporada seleccionada em ordem cronológica. Actualiza partidos, jugadores y valoraciones acumuladas; reanuda después de interrupciones y señala datos ausentes.",retroStart:"Generar informes históricos",retroResume:"Reanudar informes históricos",retroWorking:"Procesando informes históricos",retroPaused:"Pausado: el proveedor no está disponible. El progreso está guardado; pulse reanudar.",retroFailed:"Terminado con fallos o datos ausentes",retroDone:"Informes históricos terminados",retroBackup:"Copia de seguridad creada antes de gen..."},
}
Object.assign(ATLAS_TEXT["pt-BR"],{moreContextTitle:"A comissão pediu mais contexto",moreContextHelp:"Responda apenas o que souber. Sua resposta será enviada separada das estatísticas importadas.",yourContext:"Sua resposta",sendContext:"Enviar contexto à comissão",contextSent:"Contexto enviado ao Ollama; atualizando a análise…"});
Object.assign(ATLAS_TEXT["en-GB"],{moreContextTitle:"The commission needs more context",moreContextHelp:"Answer only what you know. Your response is sent separately from imported statistics.",yourContext:"Your answer",sendContext:"Send context to the commission",contextSent:"Context sent to Ollama; refreshing the analysis…"});
Object.assign(ATLAS_TEXT["es-ES"],{moreContextTitle:"La comisión necesita más contexto",moreContextHelp:"Responde solo lo que sepas. Tu respuesta se envía por separado de las estatísticas importadas.",yourContext:"Tu respuesta",sendContext:"Enviar contexto a la comisión",contextSent:"Contexto enviado a Ollama; atualizando el análisis…"});
function atlasLanguage(): string { const selected=String(state.status?.settings?.language||"pt-BR");return ATLAS_TEXT[selected]?selected:"pt-BR"; }
const CONTRACT_ROLE_UNSET_PT_BR = "a definir";
function contractSquadRoleText(rawRole: number | null | undefined, label: string): string {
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
function tr(key: string): string { return ATLAS_TEXT[atlasLanguage()][key]||ATLAS_TEXT["en-GB"][key]||key; }
function applyAtlasLanguage(): void {
    const language = atlasLanguage();
    document.documentElement.lang = language;
    $$<HTMLElement>("[data-nav-key]").forEach(item => {
        if (item.dataset.navKey) item.textContent = tr(item.dataset.navKey);
    });
    const [back, forward] = language === "en-GB" ? ["Back", "Forward"]
        : language === "es-ES" ? ["Atrás", "Adelante"] : ["Voltar", "Avançar"];
    for (const [selector, label] of [["#backButton", back], ["#forwardButton", forward]]) {
        const button = $<HTMLButtonElement>(selector);
        button.title = label;
        button.setAttribute("aria-label", label);
    }
    const menu = $<HTMLButtonElement>("#mobileNavButton");
    if (menu) {
        menu.title = tr("menuToggle");
        menu.setAttribute("aria-label", tr("menuToggle"));
    }
}
function esc(value: any) { return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;"); }
function num(value: any, digits: any = 0) { if(value==null||value==="")return "–";const n = Number(value); return Number.isFinite(n) ? new Intl.NumberFormat(atlasLanguage(), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n) : "–"; }
function rawNumber(value: any): string { const n = Number(value); return Number.isFinite(n) ? String(n) : ""; }
function sportReportOutput(mode: string, fixtureId?: number, playerId?: number): string {
    const slot = `sport-${mode}-${fixtureId || 0}-${playerId || 0}`;
    return `<div data-report-slot="${slot}" data-commission-report-output class="commission-report-output" aria-live="polite"></div>`;
}

function sportReportControl(mode: "match" | "match_player" | "player" | "next_match", snapshotId: number, fixtureId?: number, playerId?: number, buttonOnly = false): string {
    const slot = `sport-${mode}-${fixtureId || 0}-${playerId || 0}`;
    const label = mode === "next_match" ? lineupLabels().review : tr(mode === "match_player" ? "readAppearance" : mode === "match" ? "readMatch" : "readPlayer");
    return `<button class="button" data-commission-report data-sport-reading data-report-target="${slot}" data-mode="${mode}"
        data-snapshot-id="${snapshotId}" ${fixtureId ? `data-fixture-id="${fixtureId}"` : ""}
        ${playerId ? `data-player-ea-id="${playerId}"` : ""}>${esc(label)}</button>
        ${buttonOnly ? "" : sportReportOutput(mode, fixtureId, playerId)}`;
}
function rawId(value: any): string { const n = Number(value); return Number.isSafeInteger(n) && n > 0 ? String(n) : ""; }
function compact(value: any) { const n = Number(value); return Number.isFinite(n) ? new Intl.NumberFormat(atlasLanguage(), { notation: "compact", maximumFractionDigits: 1 }).format(n) : "–"; }
function money(value: any) {
    const n = Number(value);
    if (!Number.isFinite(n))
        return "–";
    if (Math.abs(n) >= 1e6)
        return `€${num(n / 1e6, 1)}m`;
    if (Math.abs(n) >= 1e3)
        return `€${num(n / 1e3, 0)}k`;
    return `€${num(n)}`;
}
function financialHint(financial: any, kind: "market" | "wage") {
    const item = kind === "market" ? financial?.market_value : financial?.weekly_wage;
    if (!item) return "";
    const parts: string[] = [];
    if (item.label) parts.push(String(item.label));
    if (item.profitability_value_source === "observed") parts.push(`Profitability ${item.profitability_value}: observed`);
    if (item.profitability_value_source === "inferred_from_later_snapshot") parts.push(`Profitability ${item.profitability_value}: inferred from a later snapshot`);
    if (item.warning) parts.push(String(item.warning));
    if (item.profile_id) parts.push(`Profile ${item.profile_id}`);
    return esc(parts.join(" · "));
}
function dateText(value: any) {
    if (!value)
        return "–";
    const d = new Date(`${value}T12:00:00`);
    return Number.isNaN(d.getTime()) ? esc(value) : new Intl.DateTimeFormat(atlasLanguage()).format(d);
}
function calendarDate(value: any): Date | null {
    // Career dates are calendar days, never operational instants or local-zone guesses.
    return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
        ? timestampDate(`${value}T12:00:00Z`) : null;
}
function timestampDate(value: any): Date | null {
    const raw = String(value ?? "").trim();
    // Operational instants need an explicit offset. Career dates and unknown
    // timezone strings must not silently become instants in the browser zone.
    const parts = raw.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$/);
    if (!parts) return null;
    const [year, month, day, hour, minute, second] = parts.slice(1, 7).map(Number);
    const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
    const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (year < 1 || month < 1 || month > 12 || day < 1 || day > days[month - 1]
        || hour > 23 || minute > 59 || second > 59) return null;
    const parsed = new Date(raw);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
}
function dateTimeText(value: any): string {
    const raw = String(value ?? "").trim(), date = timestampDate(raw);
    if (!date) return raw ? esc(raw) : "–";
    return new Intl.DateTimeFormat(atlasLanguage(), {year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZoneName: "short"}).format(date);
}
function dateTimeCell(value: any): string {
    const raw = String(value ?? "").trim(), date = timestampDate(raw);
    // Numeric sort keys keep chronological order after translating the display.
    return date ? `<td data-sort="${date.getTime()}"><time datetime="${esc(raw)}" title="${esc(raw)}">${dateTimeText(raw)}</time></td>`
        : `<td>${dateTimeText(raw)}</td>`;
}
function timeText(v: any) { return v ? String(v).slice(0, 5) : ""; }
function initials(value: any) { const p = String(value || "AT").trim().split(/\s+/).filter(Boolean); return p.length > 1 ? `${p[0]?.[0] || ""}${p.at(-1)?.[0] || ""}`.toUpperCase() : (p[0] || "AT").slice(0, 2).toUpperCase(); }
const positionAliases: Record<string, string> = {
    TW:"GK", TORWART:"GK", LIB:"SW", LIBERO:"SW", RAV:"RWB", RV:"RB", RIV:"RCB", IV:"CB", LIV:"LCB", LV:"LB", LAV:"LWB",
    ZDM:"CDM", RZM:"RCM", ZM:"CM", LZM:"LCM", ROM:"RAM", ZOM:"CAM", LOM:"LAM", HS:"CF", MS:"CF", LST:"LS", RST:"RS"
};
const positionById: Record<number, string> = {0:"GK",1:"SW",2:"RWB",3:"RB",4:"RCB",5:"CB",6:"LCB",7:"LB",8:"LWB",9:"RDM",10:"CDM",11:"LDM",12:"RM",13:"RCM",14:"CM",15:"LCM",16:"LM",17:"RAM",18:"CAM",19:"LAM",20:"RF",21:"CF",22:"LF",23:"RW",24:"RS",25:"ST",26:"LS",27:"LW"};
function positionFamilyText(family: string | null | undefined): string {
    const labels: Record<string, readonly string[]> = {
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
function canonicalPosition(value: any, explicitId: any = null) {
    const raw = String(value || "").trim().toUpperCase();
    const hasExplicitId = explicitId !== null && explicitId !== undefined && String(explicitId).trim() !== "";
    const id = hasExplicitId ? Number(explicitId) : Number.NaN;
    return positionAliases[raw] || raw || (Number.isInteger(id) ? positionById[id] : "");
}
function pos(v: any) { return canonicalPosition(v) || "–"; }
function observedPositionOf(p: any) {
    const source = String(p?.actual_position_source || "");
    const position = String(p?.actual_position || "").trim();
    if (!position) return null;
    return (source === "career_playermatchratinghistory_position" || source === "career_playerlastmatchhistory_latest_match") ? position : null;
}
function positionClass(v: any) { const value = canonicalPosition(v); if (value === "GK") return "pos-gk"; if (["SW","RWB","RB","RCB","CB","LCB","LB","LWB"].includes(value)) return "pos-def"; if (["RDM","CDM","LDM","RM","RCM","CM","LCM","LM","RAM","CAM","LAM"].includes(value)) return "pos-mid"; return "pos-att"; }
function positionOrder(value: any, explicitId: any = null) {
    const rank: Record<string, number> = {
        GK:0, SW:5,
        RWB:10, RB:11, RCB:20, CB:21, LCB:22, LB:30, LWB:31,
        RDM:40, CDM:41, LDM:42, RCM:50, CM:51, LCM:52,
        RAM:60, CAM:61, LAM:62, RM:70, RF:71, RW:72, LM:80, LF:81, LW:82,
        CF:90, RS:100, ST:101, LS:102
    };
    const canonical = canonicalPosition(value, explicitId);
    return rank[canonical] ?? 999;
}
function overallClass(v: any) { const n = Number(v); return n >= 75 ? "overall-high" : n >= 68 ? "overall-mid" : "overall-low"; }
function resultCode(v: any) { const s = String(v || "").toUpperCase(); return s.startsWith("W") ? "W" : s.startsWith("D") ? "D" : s.startsWith("L") ? "L" : "–"; }
function resultPill(v: any) { const c = resultCode(v); return `<span class="result-pill ${c}">${c}</span>`; }
function fixtureScoreValue(value: any): number | null {
    // API scores are numbers; older payloads may contain decimal integer strings.
    // Reject coercions (empty strings, booleans, fractions) before formatting.
    if (typeof value === "string") {
        if (!/^[+-]?\d+(?:\.0*)?$/.test(value.trim())) return null;
    } else if (typeof value !== "number") return null;
    const number = Number(value);
    return Number.isSafeInteger(number) && number >= 0 ? number : null;
}
function fixtureResult(fixture: any) {
    const completed = [1, true, "1"].includes(fixture?.is_completed);
    const pending = [0, false, "0"].includes(fixture?.is_completed);
    const home = completed ? fixtureScoreValue(fixture?.home_score) : null;
    const away = completed ? fixtureScoreValue(fixture?.away_score) : null;
    return {completed, pending, home, away, validScore: home != null && away != null};
}
function fixtureScoreText(fixture: any, separator = " : ", pending = "–"): string {
    const result = fixtureResult(fixture);
    return result.completed ? `${num(result.home)}${separator}${num(result.away)}` : pending;
}
function boolText(v: any) { return Number(v) === 1 ? "Yes" : Number(v) === 0 ? "No" : "–"; }
function entityMark(name: any, kind: any = "club") { return `<span class="entity-mark ${kind}">${esc(initials(name))}</span>`; }
function mediaImg(asset: any, alt: any, cls: any = "media-image", thumb: any = true) {
    if (!asset) return "";
    const url = thumb ? (asset.thumbUrl || asset.url) : asset.url;
    return url ? `<img class="${esc(cls)}" src="${esc(url)}" alt="${esc(alt || "")}" loading="lazy">` : "";
}
function playerPortrait(media: any, name: any, cls: any = "player-portrait") {
    const portrait = media?.portrait;
    return portrait ? mediaImg(portrait, name, cls, cls !== "player-portrait-large") : `<span class="generated-avatar ${esc(cls)}" style="--seed:${Number(media?.placeholderSeed || 0) % 360}">${esc(initials(name))}</span>`;
}
function identityLogo(identity: any, name: any, cls: any = "identity-logo") {
    return identity?.logo ? mediaImg(identity.logo, name, cls) : `<span class="identity-fallback ${esc(cls)}">${esc(initials(name))}</span>`;
}
function trophyImage(identity: any, name: any, cls: any = "trophy-image") { return identity?.trophy ? mediaImg(identity.trophy, name, cls) : ""; }
function identityStyle(identity: any) { const colors = identity?.colors || []; return colors.length ? `style="--club-primary:${esc(colors[0])};--club-secondary:${esc(colors[1] || colors[0])};--club-accent:${esc(colors[2] || colors[1] || colors[0])}"` : ""; }
function kitCard(kit: any) { const image = kit.image ? mediaImg(kit.image, kit.label, "kit-image", false) : `<span class="kit-placeholder" style="--kit-1:${esc(kit.colors?.[0] || "#d7e1ec")};--kit-2:${esc(kit.colors?.[1] || "#233b57")}"></span>`; return `<div class="kit-card">${image}<strong>${esc(kit.label)}</strong><small>${kit.image?.season_start ? `Season ${kit.image.season_start}/${String(kit.image.season_start + 1).slice(-2)}` : kit.image?.usedFallback ? "Default kit" : "Reference colours"}</small></div>`; }
function playerLink(id: any, name: any) { return `<button class="entity-link" data-player="${Number(id)}">${esc(name || `Player ${id}`)}</button>`; }
function clubLink(id: any, name: any) { return `<button class="entity-link" data-club="${Number(id)}">${esc(name || `Club ${id}`)}</button>`; }
function competitionLink(id: any, name: any) { return `<button class="entity-link" data-competition="${Number(id)}">${esc(name || `Competition ${id}`)}</button>`; }
function matchLink(id: any, label: any = "Open match", observationSnapshotId?: number) {
    const observation = observationSnapshotId == null ? "" : ` data-observation-snapshot="${Number(observationSnapshotId)}"`;
    return `<button class="entity-link" data-match="${Number(id)}"${observation}>${esc(label)}</button>`;
}
function positionBadge(v: any) { return `<span class="position-badge ${positionClass(v)}">${esc(pos(v))}</span>`; }
function overallBadge(v: any) { return `<span class="overall-badge ${overallClass(v)}">${num(v)}</span>`; }
function potentialRangeBadge(low: any, high: any) {
    const lo = Number(low), hi = Number(high);
    if (!Number.isFinite(lo) && !Number.isFinite(hi)) return "–";
    const a = Number.isFinite(lo) ? lo : hi, b = Number.isFinite(hi) ? hi : lo;
    if (a === b) return `<span class="potential-range single">${overallBadge(a)}</span>`;
    return `<span class="potential-range">${overallBadge(a)}<span class="range-separator">–</span>${overallBadge(b)}</span>`;
}
function nationalityFlag(nationality: any, cls: any = "nationality-flag") {
    if (!nationality) return "";
    const isSmall = String(cls || "").includes("small");
    const frameClass = `nationality-flag-frame${isSmall ? " small" : ""}`;
    const visual = nationality.flagUrl
      ? `<span class="${frameClass}"><img class="${esc(cls)}" src="${esc(nationality.flagUrl)}" alt="${esc(nationality.name || "Nationality")}" loading="lazy"></span>`
      : `<span class="${frameClass}"><span class="flag-fallback ${esc(cls)}">${esc((nationality.isoCode || nationality.flagCode || "–").slice(0, 3))}</span></span>`;
    return `<span class="nationality-chip">${visual}<span>${esc(nationality.name || "Unknown")}</span></span>`;
}
function statusBadge(text: any, cls: any = "") { return `<span class="status-badge ${cls}">${esc(text)}</span>`; }
function pageHead(title: any, subtitle: any, actions: any = "") { return `<div class="page-head"><div class="page-head-copy"><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div><div class="page-actions">${actions}</div></div>`; }
function metric(label: any, value: any, note: any = "", cls: any = "") { return `<div class="card metric-card"><span class="metric-label">${esc(label)}</span><strong class="metric-value ${cls}">${value}</strong><small class="metric-note">${esc(note)}</small></div>`; }
function emptyState(title: any, text: any, action: any = "") { return `<div class="card empty"><div><div class="empty-icon" data-icon="empty"></div><h2>${esc(title)}</h2><p>${esc(text)}</p>${action}</div></div>`; }
function errorState(title: any, text: any) { return `<div class="content-inner">${pageHead(title, "Loading error")}<div class="card empty error-card"><div><h2>${esc(title)}</h2><p>${esc(text)}</p></div></div></div>`; }
function card(title: any, body: any, extra: any = "") { return `<section class="card"><header class="card-header"><div><h2>${esc(title)}</h2>${extra}</div></header><div class="card-body">${body}</div></section>`; }
let tableSequence = 0;
function table(headers: TableHeader[], rows: string[] | string | null | undefined, classes: any = "") { const tableId = `atlas-table-${++tableSequence}`; const body = Array.isArray(rows) ? rows.join("") : typeof rows === "string" ? rows : ""; return `<div class="table-wrap"><table id="${tableId}" class="data-table sortable-table ${classes}"><thead><tr>${headers.map((h: any, index: any) => `<th class="${h.cls || ""}" data-column="${index}" data-sortable="${h.sortable === false || !h.label ? "0" : "1"}">${h.sortable === false || !h.label ? esc(h.label) : `<button class="sort-button" type="button">${esc(h.label)}<span class="sort-indicator">↕</span></button>`}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`; }
function parseSortValue(cell: HTMLTableCellElement): SortValue { const explicit = cell.dataset.sort; if (explicit !== undefined) {
    const numeric = Number(explicit);
    return explicit !== "" && Number.isFinite(numeric) ? { type: "number", value: numeric } : { type: "text", value: explicit };
} const raw = (cell.textContent || "").trim(); if (!raw || raw === "–" || raw === "Not recorded")
    return { type: "empty", value: null }; const dateMatch = raw.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/); if (dateMatch)
    return { type: "number", value: Number(`${dateMatch[3]}${dateMatch[2].padStart(2, "0")}${dateMatch[1].padStart(2, "0")}`) }; const moneyMatch = raw.replaceAll(",", "").match(/^€?([+-]?[\d.]+)\s*([mk])?$/i); if (moneyMatch) {
    let value = Number(moneyMatch[1]);
    if (/m/i.test(moneyMatch[2] || ""))
        value *= 1e6;
    if (/k/i.test(moneyMatch[2] || ""))
        value *= 1e3;
    return { type: "number", value };
} const normalized = raw.replace(/^#/, "").replace(/\s*(months|apps|matches|G|A)$/i, "").replaceAll(",", ""); if (/^[+-]?\d+(?:\.\d+)?$/.test(normalized))
    return { type: "number", value: Number(normalized) }; return { type: "text", value: raw.toLocaleLowerCase("en-GB") }; }
function bindSortableTables(root: ParentNode = content) {
    $$("table.sortable-table", root).forEach((tableEl: any) => {
        const tbody = $("tbody", tableEl);
        if (!tbody) return;

        const original = [...tbody.rows];
        original.forEach((row: any, index: any) => row.dataset.originalIndex = String(index));

        $$("th[data-sortable='1']", tableEl).forEach((th: any) => {
            th.onclick = () => {
                const column = Number(th.dataset.column);
                const previousColumn = Number(tableEl.dataset.sortColumn ?? -1);
                const previousDirection = tableEl.dataset.sortDirection || "none";
                let direction = previousColumn !== column ? "asc" : previousDirection === "asc" ? "desc" : previousDirection === "desc" ? "none" : "asc";

                tableEl.dataset.sortColumn = String(column);
                tableEl.dataset.sortDirection = direction;

                $$("th", tableEl).forEach((header: any) => {
                    header.classList.remove("sort-asc", "sort-desc");
                    const indicator = $(".sort-indicator", header);
                    if (indicator) indicator.textContent = "↕";
                });

                if (direction === "none") {
                    original.sort((a: any, b: any) => Number(a.dataset.originalIndex) - Number(b.dataset.originalIndex)).forEach((row: any) => tbody.appendChild(row));
                    return;
                }

                th.classList.add(direction === "asc" ? "sort-asc" : "sort-desc");
                const indicator = $(".sort-indicator", th);
                if (indicator) indicator.textContent = direction === "asc" ? "↑" : "↓";

                const rows = [...tbody.rows];
                rows.sort((a: any, b: any) => {
                    const av = parseSortValue(a.cells[column]);
                    const bv = parseSortValue(b.cells[column]);
                    if (av.type === "empty" && bv.type === "empty") return 0;
                    if (av.type === "empty") return 1;
                    if (bv.type === "empty") return -1;

                    let res = 0;
                    if (av.type === "number" && bv.type === "number") {
                        res = Number(av.value) - Number(bv.value);
                    } else {
                        res = String(av.value).localeCompare(String(bv.value), "en", { numeric: true, sensitivity: "base" });
                    }
                    return direction === "asc" ? res : -res;
                });
                rows.forEach((row: any) => tbody.appendChild(row));
            };
        });
    });
}
function ratingValue(value: any, average: any = false) { const n = Number(value); if (!Number.isFinite(n) || n <= 0)
    return "–"; if (average)
    return num(n, 2); return Number.isInteger(n) ? num(n, 0) : num(n, 1); }
function delta(v: any) { if (v == null || v === "") return '<span class="delta muted">–</span>'; const n = Number(v); return Number.isFinite(n) ? `<span class="delta ${n > 0 ? "pos positive" : n < 0 ? "negative" : "muted"}">${num(n)}</span>` : '<span class="delta muted">–</span>'; }
function matchEvidenceMarkup(evidence: any) {
    if (!evidence) return "";
    const states: Record<string, string> = { complete: "Complete", partial: "Partial", unlinked: "Unlinked", absent: "Absent" };
    const source = evidence.source || {};
    const decimalIndicators = new Set(["npk_expected_goals", "expected_goals_derived", "expected_assists"]);
    const careerFileLabel = {"pt-BR": "Arquivo da carreira", "es-ES": "Archivo de la carrera", "en-GB": "Career file"}[atlasLanguage()];
    const rows = (evidence.teams || []).flatMap((team: any) => (team.indicators || []).map((indicator: any) => {
        const originLabel = indicator.origin === "derived" ? "Derived"
            : indicator.source?.kind === "fc26_save_mxif" ? careerFileLabel : "FC26";
        return `<tr><td>${team.teamIndex === 0 ? "Home" : "Away"}</td><td>${esc(indicator.label)}</td><td class="num">${indicator.value == null ? "–" : num(indicator.value, decimalIndicators.has(indicator.key) ? 3 : 0)}</td><td>${esc(indicator.unit)}</td><td>${indicator.state === "available" ? statusBadge(originLabel, indicator.origin === "derived" ? "blue" : "good") : statusBadge("Absent", "warn")}</td><td><small>${esc(indicator.reason || indicator.formula || "")}</small></td></tr>`;
    }));
    const positions = evidence.positions || [];
    const observed = positions.filter((position: any) => position.state === "observed").length;
    return `<div class="data-note">MatchStats: ${statusBadge(states[evidence.state] || evidence.state, evidence.state === "complete" ? "good" : "warn")} · career ${num(evidence.careerId)} · snapshot ${num(evidence.snapshotId)} · fixture ${num(evidence.fixtureId)} · contract ${esc(evidence.version)} · source snapshot ${source.sourceSnapshotId == null ? "–" : num(source.sourceSnapshotId)} · export ${source.exportId == null ? "–" : num(source.exportId)}${evidence.reason ? ` · ${esc(evidence.reason)}` : ""}</div>${rows.length ? table([{label:"Side"},{label:"Indicator"},{label:"Value",cls:"num"},{label:"Unit"},{label:"Origin"},{label:"Method / absence"}],rows) : ""}${positions.length ? `<p class="data-note">Observed match positions: ${num(observed)} / ${num(positions.length)}. Natural position is kept separate; ${num(positions.filter((position: any) => position.backfilledFromEarlierSnapshot).length)} positions came from an earlier eligible snapshot.</p>` : ""}`;
}
function clearApiCache() {
    apiCache.clear();
    pendingApiReads.clear();
}
function cacheableApiPath(path: string, options?: RequestInit): boolean {
    const method = String(options?.method || "GET").toUpperCase();
    if (method !== "GET") return false;
    return /^\/api\/snapshots\/\d+\/(competitions\/\d+|world-leagues\/\d+|players\/\d+|clubs\/\d+|matches(?:\/\d+)?)$/.test(path);
}
const pendingRemoteWrites = new Map<string, { key: string; expires: number }>();
function isPrivateWeb(): boolean {
    return state.status?.remote === true
        || document.querySelector?.('meta[name="atlas-mode"]')?.getAttribute?.("content") === "private-web";
}
async function api<T = JsonRecord>(path: string, options?: RequestInit): Promise<T> {
    const cacheable = cacheableApiPath(path, options);
    const cached = cacheable ? apiCache.get(path) : null;
    if (cached && Date.now() - cached.time < 300000) {
        const measured = performanceCollector()?.request(path, "memory");
        if (!measured) return cached.value;
        try { const value = await cached.value; measured(); return value; }
        catch (error) { measured(undefined, undefined, true); throw error; }
    }
    // These views can change under the same snapshot ID. Share only an in-flight read.
    const sharePending = !options && (
        /^\/api\/careers\/\d+\/(?:analysis(?:\/rotation)?|commission\/report-cache)\?/.test(path)
        || /^\/api\/snapshots\/\d+\/squad(?:\?view=roster)?$/.test(path)
    );
    const pending = sharePending ? pendingApiReads.get(path) : undefined;
    if (pending) {
        const measured = performanceCollector()?.request(path, "inflight");
        if (!measured) return pending;
        try { const value = await pending; measured(); return value; }
        catch (error) { measured(undefined, undefined, true); throw error; }
    }
    const request = (async () => {
        const measured = String(options?.method || "GET").toUpperCase() === "GET"
            ? performanceCollector()?.request(path, "network") : undefined;
        let status: number | undefined, bytes: number | undefined, failed = false;
        try {
            const headers = { "Content-Type": "application/json", ...(options?.headers || {}) } as Record<string, string>;
            const remoteWrite = options?.method?.toUpperCase() === "POST" && isPrivateWeb();
            const identity = remoteWrite ? JSON.stringify([path, options.body]) : "";
            if (remoteWrite) {
                const now = Date.now();
                for (const [existing, entry] of pendingRemoteWrites) {
                    if (entry.expires < now) pendingRemoteWrites.delete(existing);
                }
                const entry = pendingRemoteWrites.get(identity) ?? { key: crypto.randomUUID(), expires: now + 600000 };
                pendingRemoteWrites.set(identity, entry);
                headers["X-Atlas-Intent"] = "write";
                headers["Idempotency-Key"] = entry.key;
            }
            let r = await fetch(path, { ...options, headers });
            let p = await r.json().catch(() => ({}));
            if (remoteWrite && r.status === 202 && typeof p.remoteJobId === "string") {
                const job = p.remoteJobId;
                const deadline = Date.now() + 540000;
                do {
                    await new Promise(resolve => setTimeout(resolve, 1500));
                    r = await fetch(`/api/web/jobs/${encodeURIComponent(job)}`);
                    p = await r.json().catch(() => ({}));
                } while (r.status === 202 && Date.now() < deadline);
                if (r.status === 202) throw new Error("O Atlas ainda está processando esta solicitação.");
            }
            status = r.status;
            if (remoteWrite && (r.ok || (r.status < 500 && r.status !== 409 && r.status !== 429)))
                pendingRemoteWrites.delete(identity);
            const length = r.headers?.get("Content-Length");
            if (length !== null && length !== undefined) bytes = Number(length);
            if (!r.ok) throw new Error(p.error || `HTTP ${r.status}`);
            return p;
        } catch (error) { failed = true; throw error; }
        finally { measured?.(status, bytes, failed); }
    })();
    if (cacheable) apiCache.set(path, { time: Date.now(), value: request });
    if (sharePending) pendingApiReads.set(path, request);
    try { return await request as T; }
    catch (error) {
        if (cacheable && apiCache.get(path)?.value === request) apiCache.delete(path);
        throw error;
    }
    finally {
        if (sharePending && pendingApiReads.get(path) === request) pendingApiReads.delete(path);
    }
}
function setLLMProvider(provider: string): void {
    state.llmProvider = provider;
}
function loadLLMConfig(): void {
    // Removed localStorage fallback to prioritize DB config
}
