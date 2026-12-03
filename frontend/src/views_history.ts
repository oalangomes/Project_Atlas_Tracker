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
function chronologyEntityLink(event: any) { if (event.fixture_id)
    return matchLink(event.fixture_id, "Open match"); if (event.player_id)
    return playerLink(event.player_id, "Player profile"); if (event.competition_id)
    return competitionLink(event.competition_id, "Competition"); if (event.club_id)
    return clubLink(event.club_id, "Club profile"); return ""; }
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
async function renderChronology(isCurrent: () => boolean) { const d = await api(`/api/careers/${state.careerId}/chronology?snapshot_id=${state.snapshotId}`);
    if (!isCurrent()) return;
    const types = Object.keys(d.summary.by_type || {}).sort(); const query = state.chronologyQuery.toLowerCase(); const events = d.events.filter((event: any) => (state.chronologyType === "all" || event.type === state.chronologyType) && (!query || `${event.title} ${event.description}`.toLowerCase().includes(query))); const groups = new Map(); events.forEach((event: any) => { const key = event.date ? event.date.slice(0, 7) : "no-date"; if (!groups.has(key))
    groups.set(key, []); groups.get(key).push(event); }); content.innerHTML = `<div class="content-inner">${pageHead("Career timeline", "Events recorded or derived from career imports up to the selected snapshot", `<button class="button" data-route="compare">Compare snapshots</button>`)}<div class="grid metrics">${metric("Events", num(d.summary.event_count), "up to the selected snapshot")}${metric("Exact dates", num(d.summary.exact), "source includes a date", "green")}${metric("Snapshot-based", num(d.summary.snapshot_based), "detected between snapshots", "blue")}${metric("Estimated", num(d.summary.estimated), "clearly labelled", "amber")}</div>${careerFeedMarkup(d.saveCareerFeed)}<div class="filter-row"><input id="chronologyQuery" class="filter-input" value="${esc(state.chronologyQuery)}" placeholder="Search timeline…"><select id="chronologyType" class="filter-select"><option value="all">All events</option>${types.map((type: any) => `<option value="${esc(type)}" ${type === state.chronologyType ? "selected" : ""}>${esc(type)} (${num(d.summary.by_type[type])})</option>`).join("")}</select><span class="chip">${num(events.length)} visible</span></div>${events.length ? `<div class="career-chronology">${[...groups.entries()].map(([month, monthEvents]: any) => `<section class="chronology-month"><header><h2>${month === "no-date" ? "No date" : new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric" }).format(new Date(`${month}-15T12:00:00`))}</h2><span>${num(monthEvents.length)} events</span></header><div class="chronology-line">${monthEvents.map((event: any) => `<article class="chronology-event type-${esc(event.type)} importance-${num(event.importance)}"><div class="chronology-marker">${chronologyIcon(event.type)}</div><div class="chronology-card card"><div class="chronology-meta"><time>${dateText(event.date)}</time>${statusBadge(event.type)}${event.precision === "estimated" ? statusBadge("estimated", "warn") : event.precision === "snapshot" ? statusBadge("Snapshot", "") : event.precision === "manual" ? statusBadge("manual", "good") : statusBadge("exact", "good")}</div><h3>${esc(event.title)}</h3><p>${esc(event.description)}</p><footer><span class="source-note">Source: ${esc(event.source)}</span>${chronologyEntityLink(event)}</footer></div></article>`).join("")}</div></section>`).join("")}</div>` : emptyState("No matching events", "Adjust the filters or search term.")}</div>`; const q = $("#chronologyQuery", content), type = $("#chronologyType", content); q.oninput = () => { state.chronologyQuery = q.value; void render(false); }; type.onchange = () => { state.chronologyType = type.value; void render(false); }; }
async function renderSnapshots(isCurrent: () => boolean) { const careerId = Number(state.careerId), snapshotId = Number(state.snapshotId); const coverage = await api(`/api/snapshots/${snapshotId}/coverage`);
    if (!isCurrent()) return;
    content.innerHTML = `<div class="content-inner">${pageHead("Snapshot timeline", "Immutable career states", `<button class="button primary" data-route="compare">Compare snapshots</button>`)}<div class="grid split-65"><section class="card"><header class="card-header"><h2>Career history</h2></header><div class="card-body timeline">${state.snapshots.slice().sort((a: any, b: any) => a.import_sequence - b.import_sequence).map((s: any) => `<div class="timeline-item ${Number(s.id) === Number(state.snapshotId) ? "current" : ""}"><h3><button class="entity-link" data-snapshot="${s.id}">${dateText(s.career_date)}</button></h3><p>Season ${Number(s.season_index) + 1} · Sequence ${num(s.import_sequence)} · ${esc(s.exporter_version || "")}</p></div>`).join("")}</div></section><aside class="grid"><section class="card pad"><h3 class="card-title">Data coverage for the selected snapshot</h3><div class="grid coverage-grid">${Object.entries(coverage.counts).map(([k, v]: any) => `<div class="coverage-card card"><strong>${num(v)}</strong><small>${esc(k.replaceAll("_", " "))}</small></div>`).join("")}</div></section><section class="card"><header class="card-header"><h2>Imported files</h2></header>${table([{ label: "File" }, { label: "Rows", cls: "num" }, { label: "Size", cls: "num" }, { label: "Status" }], coverage.files.map((f: any) => `<tr><td class="mono">${esc(f.file_name)}</td><td class="num">${num(f.row_count)}</td><td class="num">${compact(f.byte_size)}B</td><td>${statusBadge(f.status || "–", f.status === "ok" ? "good" : "")}</td></tr>`))}</section></aside></div></div>`; const panel = content.querySelector(".coverage-grid")?.parentElement; panel?.insertAdjacentHTML("beforeend", snapshotMatchEvidenceMarkup(coverage.matchEvidence || [])); if (panel) bindSnapshotCoverageAudit(panel, isCurrent, careerId, snapshotId); }
async function renderImports(isCurrent: () => boolean) {
    const [rows, clock] = await Promise.all([
        api<JsonRecord[]>("/api/imports"),
        state.careerId ? api<CareerClock>(`/api/careers/${state.careerId}/clock`) : Promise.resolve(null),
    ]), ms = state.status?.matchStats || {};
    if (!isCurrent()) return;
    if (clock) state.careerClock = clock;
    const roots = (ms.roots || []).map((root:string)=>`<code>${esc(root)}</code>`).join("<br>") || "–";
    const pulses = clock?.recentPulses || [];
    const resetSnapshots = state.snapshots.slice().sort((a:any,b:any)=>a.import_sequence-b.import_sequence);
    const resetOptions = resetSnapshots.map((s:any)=>`<option value="${s.id}">${dateText(s.career_date)} · Snapshot #${num(s.import_sequence)}${s.import_sequence===1?" · first snapshot":""}</option>`).join("");
    content.innerHTML = `<div class="content-inner">${pageHead("Import log", "Snapshots, daily/transfer pulses and detailed FC26 match data", `<button class="button primary" data-action="scan">Scan now</button>`)}
      <div class="grid metrics">${metric("Career date",clock?.careerDate?dateText(clock.careerDate):"–",clock?.source==="transfer_pulse"?`Transfer pulse · snapshot data from ${dateText(clock.snapshotDate)}`:"Full snapshot","green")}${metric("Daily/transfer pulses",num(clock?.pulseCount||0),pulses.length?`latest ${dateText(pulses[0]?.career_date)}`:"none imported yet","blue")}${metric("MatchStats exports",num(ms.exports||0),`${num(ms.linked||0)} linked unambiguously`,"green")}${metric("Unlinked exports",num(ms.pending||0),Number(ms.pending||0)?"left unlinked for review":"no unlinked detailed matches",Number(ms.pending||0)?"amber":"blue")}</div>
      <section class="card pad"><div class="card-title-row"><div><h3 class="card-title">AutoCapture and import detection</h3><span>Tracker handles full snapshots, lightweight daily pulses and MatchStats separately.</span></div>${statusBadge("AutoCapture","good")}</div><p class="chart-note">Transfer pulses advance the global career clock between full snapshots and record transfers and loans. Full snapshots remain the source for attributes, statistics and squad state. MatchStats are imported separately from <code>match_stats\\ready</code>.</p><div class="data-note">Watched MatchStats paths:<br>${roots}</div></section>
      <section class="card"><header class="card-header"><h2>Latest daily/transfer pulses</h2><span>${num(pulses.length)} shown</span></header>${pulses.length?table([{label:"Career date"},{label:"Players",cls:"num"},{label:"Loans",cls:"num"},{label:"Imported"},{label:"Pulse-ID"}],pulses.map((p:any)=>`<tr><td>${dateText(p.career_date)}</td><td class="num">${num(p.player_count)}</td><td class="num">${num(p.loan_count)}</td><td>${dateText(p.imported_at)}</td><td class="mono">${esc(p.public_id||"–")}</td></tr>`)):'<div class="card-body muted">No daily/transfer pulse has been imported yet.</div>'}</section>
      <section class="card"><header class="card-header"><h2>Snapshot and importer events</h2></header>${table([{ label: "Time" }, { label: "Level" }, { label: "Code" }, { label: "Message" }, { label: "Snapshot" }], rows.map((e: any) => `<tr><td>${esc(e.occurred_at)}</td><td>${statusBadge(e.level, e.level === "error" ? "bad" : e.level === "info" ? "good" : "")}</td><td class="mono">${esc(e.code)}</td><td>${esc(e.message)}</td><td class="mono">${esc(e.snapshot_external_id || "–")}</td></tr>`))}</section>
      <section class="card pad" style="margin-top:14px"><div class="card-title-row"><div><h3 class="card-title">Reset career data</h3><span>For testing or a clean restart from an earlier full snapshot.</span></div>${statusBadge("destructive","warn")}</div><p class="chart-note">A hard reset keeps all full snapshots up to and including the selected target. Later snapshots, daily/transfer pulses, MatchStats and career-specific Tracker state are removed. Global settings, reference data and media are retained. Tracker creates a database backup before every reset.</p><div class="grid two-col" style="margin-top:12px"><label><span class="card-title">Keep target state</span><select class="filter-select" style="width:100%;margin-top:6px" data-reset-target>${resetOptions}</select></label><label class="setting-toggle" style="margin-top:18px"><input type="checkbox" data-reset-delete-files><span><strong>Permanently delete raw files</strong><small>By default, Tracker moves removed export folders into a reset archive and only removes them from the active career.</small></span></label></div><div class="workspace-warning" style="margin-top:12px"><strong>Hard reset:</strong> Career-specific Tracker data created after the selected import is also reset. Recovery is possible only from the automatic database backup or the reset archive.</div><div class="page-actions" style="margin-top:12px"><button class="button danger" data-reset-career>Reset to selected snapshot</button></div></section></div>`;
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
