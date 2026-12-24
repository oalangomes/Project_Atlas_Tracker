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
        state.status = await api<StatusResponse>("/api/status");
        
        // Load LLM configuration from DB
        const llmConfig = await api<JsonRecord>("/api/llm/config");
        if (llmConfig) {
            state.llmProvider = llmConfig.provider || "ollama";
        }

        applyAtlasLanguage();
        state.careers = await api<CareerSummary[]>("/api/careers");
        if (state.careers.length) {
            state.careerId = Number(state.careers[0].id);
            await loadSnapshots();
        }
        fillSelectors();
        updateSystemUi();
        if (initialView === "commission") state.analysisTab = "commission";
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
        api<SnapshotSummary[]>(`/api/careers/${careerId}/snapshots`),
        api<CareerClock>(`/api/careers/${careerId}/clock?view=summary`),
    ]);
    if (request !== snapshotListRequest || careerId !== state.careerId) return;
    const selected = state.snapshotId;
    state.snapshots = snapshots;
    state.careerClock = clock;
    state.snapshotId = (preserve || selected !== old) && snapshots.some(s => Number(s.id) === selected)
        ? selected : (snapshots.length ? Number(snapshots[0].id) : null);
    state.compareFrom = state.snapshots.length > 1 ? Number(state.snapshots.at(-1)?.id) : state.snapshotId;
    state.compareTo = state.snapshotId;
}
function currentCareer() { return state.careers.find((c: any) => Number(c.id) === Number(state.careerId)); }
function currentSnapshot() { return state.snapshots.find((s: any) => Number(s.id) === Number(state.snapshotId)); }
function selectSnapshot(id: number) {
    const next = state.snapshots.find(s => Number(s.id) === id);
    if (!next) return;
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
async function selectCareer(id: number) {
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
    } catch (error) {
        if (selection === careerSelectionVersion) {
            loadingCareer = false;
            content.innerHTML = errorState("Career could not be loaded", error.message);
        }
        return;
    }
    if (selection !== careerSelectionVersion) return;
    loadingCareer = false;
    fillSelectors();
    updateSystemUi();
    renderBreadcrumbs();
    await render();
}
function fillSelectors() {
    careerSelect.innerHTML = state.careers.length ? state.careers.map((c: any) => `<option value="${c.id}">${esc(c.initial_team_name || c.display_name)}</option>`).join("") : '<option>No career</option>';
    if (state.careerId)
        careerSelect.value = String(state.careerId);
    snapshotSelect.innerHTML = state.snapshots.length ? state.snapshots.map((s: any) => {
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
    } else {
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
let displayedHistoryEntry: AtlasHistoryEntry | undefined;

function rememberHistoryEntry(trigger?: HTMLElement) {
    const entry = state.history[state.historyIndex];
    if (!entry || entry !== displayedHistoryEntry) return;
    entry.scrollTop = content.scrollTop;
    entry.details = $$<HTMLDetailsElement>("details[data-history-detail][open]", content)
        .map(detail => detail.dataset.historyDetail!);
    if (entry.route === "season-report") {
        entry.reportTab = state.seasonReportTab;
        entry.reportContext = temporalContext;
        entry.attributeReportContext = attributeReportContext;
    }
    if (entry.route === "results" || entry.route === "schedule") entry.matchCompetition = state.matchCompetition;
    if (entry.route === "chronology") entry.chronologyFilters = {query: state.chronologyQuery, type: state.chronologyType};
    if (entry.route === "match") {
        entry.performanceTeam = content.querySelector<HTMLElement>("[data-match-performance-team].active")?.dataset.matchPerformanceTeam;
    }
    if (trigger) {
        if (trigger.dataset.route) {
            entry.focus = `[data-route="${CSS.escape(trigger.dataset.route)}"]`;
            entry.focusIndex = Math.max(0, $$<HTMLElement>(entry.focus, content).indexOf(trigger));
        }
        for (const key of ["match", "player"]) {
            const id = trigger.dataset[key];
            if (!id || !/^\d+$/.test(id)) continue;
            const panel = trigger.closest<HTMLElement>("[data-match-performance-panel]")?.dataset.matchPerformancePanel;
            const detail = trigger.closest<HTMLElement>("details[data-history-detail]")?.dataset.historyDetail;
            const scope = panel ? `[data-match-performance-panel="${CSS.escape(panel)}"] `
                : detail ? `[data-history-detail="${CSS.escape(detail)}"] ` : "";
            entry.focus = `${scope}[data-${key}="${id}"]`;
            entry.focusIndex = Math.max(0, $$<HTMLElement>(entry.focus, content).indexOf(trigger));
            break;
        }
    }
}

function restoreHistoryPosition(entry: AtlasHistoryEntry) {
    if (entry.performanceTeam) {
        content.querySelector<HTMLButtonElement>(`[data-match-performance-team="${CSS.escape(entry.performanceTeam)}"]`)?.click();
    }
    if (entry.details) {
        for (const detail of $$<HTMLDetailsElement>("details[data-history-detail]", content)) {
            detail.open = entry.details.includes(detail.dataset.historyDetail!);
        }
    }
    if (entry.focus) {
        const target = $$<HTMLElement>(entry.focus, content)[entry.focusIndex ?? 0];
        if (target && target.tabIndex < 0) target.tabIndex = -1;
        target?.focus({preventScroll: true});
    }
    content.scrollTop = entry.scrollTop ?? 0;
}

function navigate(route: string, data: JsonRecord = {}, push = true, trigger?: HTMLElement, sourceSnapshot?: number) {
    if (push) rememberHistoryEntry(trigger);
    if (sourceSnapshot != null && sourceSnapshot !== state.snapshotId) {
        if (!state.snapshots.some(s => Number(s.id) === sourceSnapshot)) return;
        state.snapshotId = state.compareTo = sourceSnapshot;
        state.analysisSeasonIndex = state.movementSeasonIndex = null;
        snapshotSelect.value = String(sourceSnapshot);
        updateSystemUi();
    }
    const entry = {route, data: {...data}, careerId: state.careerId, snapshotId: state.snapshotId};
    if (push) {
        state.history = state.history.slice(0, state.historyIndex + 1);
        state.history.push(entry);
        state.historyIndex = state.history.length - 1;
    } else if (state.historyIndex >= 0) {
        state.history[state.historyIndex] = entry;
    }
    state.route = route;
    state.routeData = { ...data };
    if (route === "season-report" && (data.currentMonth || /^\d{4}-\d{2}$/.test(data.reportMonth || ""))) {
        const snapshot = currentSnapshot();
        if (snapshot) {
            const key = `${state.careerId}:${snapshot.id}`;
            const selection: TemporalSelection = {mode: "month", month: data.reportMonth || snapshot.career_date.slice(0, 7)};
            if (data.attributes) {
                state.seasonReportTab = "attributes";
                attributeReportContext = {key, selection, scope: "professional", search: ""};
            } else {
                state.seasonReportTab = "temporal";
                temporalContext = {key, selection, search: ""};
            }
        }
    }
    setActiveNav();
    renderBreadcrumbs();
    void render();
}
function goHistory(delta: number) {
    const next = state.historyIndex + delta;
    if (next < 0 || next >= state.history.length)
        return;
    const e = state.history[next];
    if (e.careerId !== state.careerId || (e.snapshotId != null && !state.snapshots.some(s => Number(s.id) === e.snapshotId))) return;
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
    if (e.matchCompetition !== undefined) state.matchCompetition = e.matchCompetition;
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
    const aliases: Record<string, string> = {player: "squad", club: "overview", match: "match-center", competition: "competitions", "world-competition": "competitions"};
    const active = aliases[state.route] || state.route;
    const buttons = $$<HTMLButtonElement>("#mainNav button[data-route]");
    const current = buttons.find(button => button.classList.contains("nav-child") && button.dataset.route === active)
        || buttons.find(button => button.dataset.route === active);
    const currentGroup = current?.closest<HTMLElement>(".nav-group");
    $$(".nav-group").forEach(group => {
        const submenu = group.querySelector<HTMLElement>(".nav-submenu");
        if (submenu) submenu.hidden = group !== currentGroup;
    });
    if (current?.closest("#dataNavigation")) $<HTMLDetailsElement>("#dataNavigation").open = true;
    buttons.forEach(button => {
        const selected = button === current;
        const section = button.classList.contains("nav-primary") && button.parentElement === currentGroup;
        button.classList.toggle("active", selected);
        button.classList.toggle("nav-section-active", section);
        if (selected) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
    });
    $<HTMLButtonElement>("#backButton").disabled = state.historyIndex <= 0;
    $<HTMLButtonElement>("#forwardButton").disabled = state.historyIndex + 1 >= state.history.length;
}
function renderBreadcrumbs() { const labels: Record<string, string> = { overview:tr("crumbOverview"), "match-center":tr("crumbMatches"), schedule:tr("navSchedule"), results:tr("navResults"), match:tr("crumbMatch"), competitions:tr("navCompetitions"), competition:tr("navCompetitions"), "world-competition":tr("navCompetitions"), squad:tr("menuSquad"), "player-comparison":tr("menuComparePlayers"), player:tr("crumbPlayer"), club:tr("crumbOverview"), contracts:tr("navContracts"), loans:tr("navLoans"), transfers:tr("navTransfers"), youth:tr("navYouth"), compare:tr("navCompare"), chronology:tr("navChronology"), "manual-data":tr("navManual"), analysis:tr("crumbAnalysis"), commission:tr("crumbCommission"), intelligence:"Atlas Intelligence", records:tr("navRecords"), "season-report":tr("navSeasonReport"), snapshots:tr("navSnapshots"), imports:tr("navImports"), media:tr("navMedia"), setup:tr("crumbSetup") }; const club = currentSnapshot()?.managed_team_name || currentCareer()?.initial_team_name || "Career"; $("#breadcrumbs").innerHTML = `<button data-crumb="overview">${esc(club)}</button><span>›</span><b>${labels[state.route] || esc(state.route)}</b>`; $$('[data-crumb]').forEach((b: any) => b.onclick = () => navigate(b.dataset.crumb || "overview")); }
async function refreshCareerBootstrap(preserveSnapshot = true, status?: StatusResponse) {
    const selection = careerSelectionVersion, snapshotId = state.snapshotId;
    const [nextStatus, careers] = await Promise.all([status ?? api<StatusResponse>("/api/status"), api<CareerSummary[]>("/api/careers")]);
    if (selection !== careerSelectionVersion || loadingCareer) return;
    state.status = nextStatus;
    state.careers = careers;
    const currentStillExists = state.careers.some((career: any) => Number(career.id) === Number(state.careerId));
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
async function render(resetScroll = true, restore?: AtlasHistoryEntry) {
    const version = ++pageRenderVersion;
    const {route, careerId, snapshotId} = state;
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
    const routes: Record<string, (current: () => boolean) => Promise<void>> = { overview: renderOverview, analysis: renderAnalysis, commission: renderAnalysis, intelligence: renderIntelligence, records: renderRecords, "season-report": renderSeasonReport, squad: renderSquad, "player-comparison": renderPlayerComparison, "match-center": renderMatchCenter, schedule: current => renderMatchList("schedule", current), results: current => renderMatchList("results", current), match: renderMatch, competitions: renderCompetitions, competition: renderCompetition, "world-competition": renderWorldCompetition, contracts: renderContracts, loans: renderLoans, transfers: renderTransfers, youth: renderYouth, compare: renderCompare, chronology: renderChronology, "manual-data": renderManualData, snapshots: renderSnapshots, imports: renderImports, media: renderMedia, setup: renderSetup, player: renderPlayer, club: renderClub };
    try {
        await (routes[route] || renderOverview)(isCurrent);
        if (!isCurrent()) return;
        if (resetScroll) content.scrollTop = 0;
        applyIcons(content);
        bindContent();
        displayedHistoryEntry = state.history[state.historyIndex];
        if (displayedHistoryEntry) displayedHistoryEntry.snapshotId = state.snapshotId;
        if (restore) restoreHistoryPosition(restore);
        else focusReportEvidence(state.routeData);
        // The comparison form is ready before a comparison has been requested.
        if (route !== "player-comparison") firstPerformanceData(perfRun);
        finishPerformanceRun(perfRun, route === "player-comparison" ? "controls_ready" : "ready");
    } catch (error) {
        if (isCurrent()) content.innerHTML = errorState("Page could not be loaded", error.message);
        finishPerformanceRun(perfRun, isCurrent() ? "error" : "superseded", true);
    }
}
function renderNoData() { const configured = Boolean(state.status?.snapshotRoot); content.innerHTML = `<div class="content-inner">${pageHead("Welcome to Project Atlas Tracker", "FC26 career statistics and world tracking")}${emptyState(configured ? "No career imported yet" : "Set up the snapshot folder", configured ? "Place a complete export in the ready folder and start a scan." : "Choose the shared root folder used by the LUA exporter and Project Atlas Tracker.", `<button class="button primary" data-action="${configured ? "scan" : "setup"}">${configured ? "Scan now" : "Open setup"}</button>`)}</div>`; applyIcons(content); bindContent(); }
function renderMatchRows(rows: any, limit: any = Infinity) {
    if (!rows.length)
        return `<div class="muted" style="font-size:11px;padding:12px">No matches available.</div>`;
    return rows.slice(0, limit).map((m: any) => {
        const result = fixtureResult(m);
        return `<div class="match-card" data-match="${m.fixture_id}"><div class="match-date"><strong>${dateText(m.date)}</strong>${esc(timeText(m.time))}<br><span class="inline-identity">${m.competitionIdentity ? identityLogo(m.competitionIdentity, m.competition_name, "inline-logo") : ""}${competitionLink(m.competition_object_id, m.competition_name)}</span>${m.detailedStatsAvailable ? `<br><span class="status-badge good match-detail-badge">Detailed FC26 data</span>` : ""}</div><div class="match-teams"><div class="match-team"><span class="inline-identity">${identityLogo(m.homeIdentity, m.home_team_name, "match-logo-small")}${clubLink(m.home_team_ea_id, m.home_team_name)}</span><b>${result.completed ? num(result.home) : ""}</b></div><div class="match-team"><span class="inline-identity">${identityLogo(m.awayIdentity, m.away_team_name, "match-logo-small")}${clubLink(m.away_team_ea_id, m.away_team_name)}</span><b>${result.completed ? num(result.away) : ""}</b></div></div><div class="score">${result.completed ? resultPill(m.managed_team_result) : matchLink(m.fixture_id, "Open")}</div></div>`;
    }).join("");
}
function lineChart(points: any, keys: any = ["overall", "potential"], options: any = {}) {
    if (!points?.length) return '<div class="muted">Not enough data points yet.</div>';
    const W = 720, H = 250, left = 54, right = 22, top = 28, bottom = 50;
    const values = points.flatMap((p: any) => keys.map((k: any) => Number(p[k])).filter(Number.isFinite));
    if (!values.length) return '<div class="muted">No values are available for this chart.</div>';
    const rawMin = Math.min(...values), rawMax = Math.max(...values);
    const margin = options.margin ?? Math.max(options.decimals ? .5 : 2, (rawMax - rawMin) * .12);
    const min = options.min ?? Math.max(0, rawMin - margin), max = options.max ?? rawMax + margin, span = Math.max(.1, max - min);
    const x = (i: number) => left + i * (W-left-right) / Math.max(1, points.length-1);
    const y = (value: number) => top + (max-value) * (H-top-bottom) / span;
    const decimals = Number(options.decimals ?? 1);
    const format = (value: number) => options.format === "money" ? money(value) : `${num(value, decimals)}${options.unit || ""}`;
    const ticks = Array.from({length: 5}, (_, i) => max - i * span / 4);
    const labelsEvery = Math.max(1, Math.ceil(points.length / 7));
    const lines = keys.map((key: string, series: number) => {
        const coords = points.map((point: any, index: number) => ({point, index, value: Number(point[key])})).filter((item: any) => Number.isFinite(item.value));
        return `<polyline class="chart-line ${series ? "secondary" : ""}" points="${coords.map((item: any) => `${x(item.index)},${y(item.value)}`).join(" ")}"/>${coords.map((item: any) => `<circle class="chart-point ${series ? "secondary" : ""}" cx="${x(item.index)}" cy="${y(item.value)}" r="4"><title>${esc(item.point.season_label || item.point.career_date || item.point.effective_date || "")}: ${esc(format(item.value))}</title></circle><text class="chart-value-label ${series ? "secondary" : ""}" x="${x(item.index)}" y="${y(item.value) - (series ? -16 : 10)}" text-anchor="middle">${esc(format(item.value))}</text>`).join("")}`;
    }).join("");
    return `<div class="chart analysis-chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(options.ariaLabel || "Timeline")}">${ticks.map(t => `<line class="chart-grid-line" x1="${left}" y1="${y(t)}" x2="${W-right}" y2="${y(t)}"/><text class="chart-axis-label" x="${left-8}" y="${y(t)+4}" text-anchor="end">${esc(format(t))}</text>`).join("")}${lines}${points.map((point: any, index: number) => index % labelsEvery === 0 || index === points.length-1 ? `<text class="chart-axis-label" x="${x(index)}" y="${H-15}" text-anchor="middle">${esc(point.season_label || dateText(point.career_date || point.effective_date))}</text>` : "").join("")}</svg></div>`;
}
