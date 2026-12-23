interface IntelligenceAgent { id: string; title: string; qualification: string }
interface IntelligenceJob {
    id: string;
    agent: string;
    model: string;
    status: string;
    qualification: string;
    created_at: string;
    career_id: number;
    snapshot_id: number;
    season_index: number | null;
    player_id?: number;
    comparison_id?: number;
    fixture_id?: number;
    include_experimental?: boolean;
    has_candidate?: boolean;
    error?: string;
    memory_status?: string;
    review?: {decision: string; reviewer: string; note: string; created_at: string} | null;
    markdown?: string;
    evidence?: unknown;
}
interface IntelligenceIndex {
    agents: IntelligenceAgent[];
    jobs: IntelligenceJob[];
    models: string[];
    memory: boolean;
    disabled_reason?: string;
}

const intelligenceLabels: Record<string, [string, string, string]> = {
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
function intelText(key: string): string {
    const lang = atlasLanguage();
    return intelligenceLabels[key]?.[lang === "en-GB" ? 1 : lang === "es-ES" ? 2 : 0] ?? key;
}

function intelSynthesis(agent: string) {
    return agent === "director" || agent === "commission";
}
function intelBody(career_id: number, snapshot_id: number, agent: string, model: string,
                   player: string, comparison: string, fixture: string, includeDrafts = false) {
    const scope = {career_id, snapshot_id, agent, model};
    if (intelSynthesis(agent) && includeDrafts) return {...scope, include_experimental: true};
    if (agent === "match") return {...scope, fixture_id: Number(fixture)};
    if (agent !== "player" && agent !== "scout") return scope;
    if (comparison && Number(player) === Number(comparison)) throw new Error(comparisonLabels().duplicate);
    return {...scope, player_id: Number(player), ...(comparison && {comparison_id: Number(comparison)})};
}

function intelPending(job: IntelligenceJob) {
    return job.status === "queued" || job.status === "running";
}
function intelRefused(job: IntelligenceJob) {
    return job.status === "failed" && job.has_candidate === true && job.qualification === "rejected";
}
function intelTime(iso: string) {
    const date = new Date(iso);
    return esc(Number.isNaN(date.getTime()) ? iso : date.toLocaleString(atlasLanguage()));
}
function intelHeading(job: IntelligenceJob, agents: IntelligenceAgent[]) {
    const name = agents.find(a => a.id === job.agent)?.title || job.agent;
    const cut = state.snapshots.find(s => s.id === job.snapshot_id);
    const subject = job.player_id ? ` · EA ${esc(job.player_id)}${job.comparison_id ? " × EA " + esc(job.comparison_id) : ""}`
        : job.fixture_id ? ` · ${tr("crumbMatch")} #${esc(job.fixture_id)}` : "";
    const grade = job.qualification === "approved" ? "good" : job.qualification === "rejected" ? "bad" : "";
    return `<div><strong>${esc(name)}${subject}</strong> <span class="status-badge ${grade}">${esc(intelText(job.qualification))}</span>
        <small>${esc(job.agent)} · ${esc(job.model)} · ${intelTime(job.created_at)}</small>
        <small>${esc(cut?.season_label || "T" + (job.season_index ?? cut?.season_index ?? "–"))} · Snapshot #${esc(job.snapshot_id)} ${cut ? "· " + dateText(cut.career_date) : ""}
        ${job.memory_status ? " · ai-memory " + esc(intelText(job.memory_status === "empty" ? "memoryEmpty" : job.memory_status)) : ""}</small>
        ${job.include_experimental ? `<small class="warning">${intelText("draftsRequested")}</small>` : ""}</div>`;
}
function intelHistory(jobs: IntelligenceJob[], agents: IntelligenceAgent[]) {
    const t = intelText;
    return jobs.map(job => `<div class="intel-job">
        ${intelHeading(job, agents)}
        <div><b>${esc(t(job.status))}</b>${job.error && job.error !== job.status ? `<small class="negative">${esc(t(job.error))}</small>` : ""}</div>
        ${intelPending(job) ? `<button class="button" data-intel-cancel="${esc(job.id)}">${t("cancel")}</button>`
        : job.status === "completed" || intelRefused(job)
            ? `<button class="button" data-intel-read="${esc(job.id)}">${t(intelRefused(job) ? "examine" : "read")}</button>` : ""}
    </div>`).join("") || `<p class="card-body muted">${t("empty")}</p>`;
}

// Never parse model HTML or links. Fold Atlas JSON without altering the downloaded edition.
function intelDocument(job: IntelligenceJob, agents: IntelligenceAgent[]) {
    const t = intelText;
    const paragraphs = (job.markdown || "").split(/^```json\r?\n([\s\S]*?)^```\s*$/gm).map((block, i) => {
        if (i % 2) return `<details><summary>${t("facts")}</summary><pre>${esc(block)}</pre></details>`;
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
        <div class="intel-document">${paragraphs}</div>
        ${job.evidence != null ? `<details class="card-body"><summary>${t("evidence")}</summary><pre>${esc(JSON.stringify(job.evidence, null, 2))}</pre></details>` : ""}
        ${job.status === "completed" ? `<div class="card-body"><h3 class="card-title">${t("review")}</h3>
        ${review ? `<strong>${esc(t(review.decision))} · ${esc(review.reviewer)} · ${intelTime(review.created_at)}</strong><p>${esc(review.note)}</p>`
        : job.qualification === "experimental" ? `<form data-intel-review class="intel-fields">
          <label>${t("reviewer")}<input class="filter-input" required name="reviewer" maxlength="100"></label>
          <label>${t("note")}<textarea class="filter-input" required name="note" maxlength="1500"></textarea></label>
          <label>${t("decision")}<select class="filter-select" name="decision" required>
            <option value="">${comparisonLabels().choose}</option><option value="approved">${t("approved")}</option><option value="rejected">${t("rejected")}</option>
          </select></label>
          <button class="button" type="submit">${t("save")}</button></form>` : ""}
          <div role="alert" class="negative"></div></div>` : ""}`;
}

async function renderIntelligence(isCurrent: () => boolean) {
    const career = state.careerId, snapshot = state.snapshotId, cut = currentSnapshot();
    if (!career || !snapshot || !cut) return;
    const base = "/api/intelligence", path = `${base}?career_id=${career}&snapshot_id=${snapshot}`;
    const index = await api<IntelligenceIndex>(path);
    if (!isCurrent()) return;
    const t = intelText, option = (id: string | number, label: string) => temporalOption(id, label, "");
    content.innerHTML = `<div class="content-inner intel">
        ${pageHead("Atlas Intelligence", [cut.managed_team_name, cut.season_label, cut.career_date, "Snapshot #" + snapshot].filter(Boolean).join(" · "),
          `<button class="button" data-route="commission">${tr("navCommission")}</button>`)}
        <section class="card">
          <header class="card-header"><h2>${t("request")}</h2><span class="chip">ai-memory · ${t(index.memory ? "memory" : "noMemory")}</span></header>
          <div class="card-body"><form class="intel-fields" data-intel-request>
            <label><span>${t("specialist")} · <strong class="warning" data-intel-grade></strong></span>
              <select class="filter-select" name="agent" required>
              ${index.agents.map(a => option(a.id, a.title)).join("")}</select></label>
            <label>${t("model")}<select class="filter-select" name="model" required>
              ${index.models.map(model => option(model, model)).join("") || option("", t("missing"))}</select></label>
            <label hidden>${t("search")}<input class="filter-input" type="search" name="query" maxlength="80"></label>
            <label hidden>${t("player")}<select class="filter-select" name="player" required></select></label>
            <label hidden>${t("comparison")}<select class="filter-select" name="comparison"></select></label>
            <label hidden>${t("fixture")}<select class="filter-select" name="fixture" required></select></label>
            <label class="intel-drafts" hidden><input type="checkbox" name="drafts"><span>${t("compareDrafts")}</span>
              <small>${t("draftNote")}</small></label>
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
    const form = $<HTMLFormElement>("[data-intel-request]", content);
    const select = (name: string) => $<HTMLSelectElement>(`[name="${name}"]`, form);
    const agent = select("agent"), model = select("model"), player = select("player");
    const grade = $<HTMLElement>("[data-intel-grade]", form);
    const comparison = select("comparison"), fixture = select("fixture");
    const query = $<HTMLInputElement>("[name=query]", form);
    const drafts = $<HTMLInputElement>("[name=drafts]", form);
    const submit = $<HTMLButtonElement>("button", form);
    const error = $<HTMLElement>("[data-intel-error]", content);
    const warning = $<HTMLElement>("[data-intel-warning]", content);
    const jobs = $<HTMLElement>("[data-intel-jobs]", content);
    const reader = $<HTMLElement>("[data-intel-reader]", content);
    const endpoint = (id: string) => base + "/" + encodeURIComponent(id);
    const post = (url: string, data: JsonRecord) =>
        api<IntelligenceJob>(url, {method: "POST", body: JSON.stringify(data)});
    let selectionVersion = 0, loading = false, sending = false;
    let roster: string | undefined;
    function updateSubmit() {
        submit.disabled = !!index.disabled_reason || sending || loading || !agent.value || !model.value
            || (!player.disabled && !player.value) || (!fixture.disabled && !fixture.value);
    }
    function display(field: HTMLSelectElement | HTMLInputElement, visible: boolean) {
        field.parentElement!.hidden = field.disabled = !visible;
    }
    async function loadChoices() {
        const mode = agent.value, term = query.value.trim(), version = ++selectionVersion;
        grade.textContent = t(index.agents.find(a => a.id === mode)?.qualification || "experimental");
        if (index.disabled_reason) return;
        const individual = mode === "player" || mode === "scout";
        display(player, individual);
        display(comparison, individual);
        display(query, mode === "scout");
        display(fixture, mode === "match");
        display(drafts, intelSynthesis(mode));
        drafts.checked = false;
        error.textContent = "";
        loading = true;
        updateSubmit();
        const fresh = () => version === selectionVersion && isCurrent();
        const options = (html: string) => option("", html ? comparisonLabels().choose : t("none")) + html;
        try {
            if (individual) {
                player.innerHTML = option("", t("waiting"));
                if (roster === undefined) {
                    const data = await api<{players: CompareRosterPlayer[]}>(`/api/snapshots/${snapshot}/player-comparison`);
                    if (!fresh()) return;
                    roster = data.players.map(p => option(p.player_ea_id,
                        [p.display_name, p.registered_position, "EA " + p.player_ea_id].filter(Boolean).join(" · "))).join("");
                }
                comparison.innerHTML = option("", "—") + roster;
                if (mode === "scout" && term) {
                    const found = await api<SearchResult[]>(`/api/search?snapshot_id=${snapshot}&q=${encodeURIComponent(term)}`);
                    if (!fresh()) return;
                    player.innerHTML = options(found.filter(p => p.type === "player")
                        .map(p => option(p.id, [p.label, p.subtitle, "EA " + p.id].filter(Boolean).join(" · "))).join(""));
                } else player.innerHTML = options(roster);
            } else if (mode === "match") {
                fixture.innerHTML = option("", t("waiting"));
                const data = await api(`/api/snapshots/${snapshot}/matches`);
                if (!fresh()) return;
                fixture.innerHTML = options(data.completed.slice().reverse().map((m: JsonRecord) => option(m.fixture_id,
                    `${m.date} · ${m.home_team_name} × ${m.away_team_name}${m.detailedStatsAvailable ? " · MatchStats" : ""}`)).join(""));
            }
        } catch (e) {
            if (fresh()) error.textContent = e.message;
        } finally {
            if (fresh()) { loading = false; updateSubmit(); }
        }
    }
    agent.onchange = loadChoices;
    const search = debounce(() => { if (isCurrent() && agent.value === "scout") void loadChoices(); }, 280);
    query.oninput = () => { ++selectionVersion; loading = true; updateSubmit(); search(); };
    player.onchange = fixture.onchange = updateSubmit;
    void loadChoices();

    let readerVersion = 0;
    async function readDossier(id: string) {
        const version = ++readerVersion;
        reader.hidden = false;
        reader.textContent = t("waiting");
        reader.focus();
        const fresh = () => isCurrent() && readerVersion === version;
        try {
            const job = await api<IntelligenceJob>(`${endpoint(id)}?career_id=${career}`);
            if (!fresh()) return;
            if (job.id !== id || job.career_id !== career || !(job.status === "completed" || intelRefused(job)))
                throw new Error(t("failed"));
            reader.innerHTML = intelDocument(job, index.agents);
            $("[data-intel-close]", reader).onclick = () => { reader.hidden = true; reader.textContent = ""; };
            $("[data-intel-download]", reader).onclick = () => {
                const link = document.createElement("a");
                link.href = URL.createObjectURL(new Blob([job.markdown || ""], {type: "text/markdown;charset=utf-8"}));
                link.download = `atlas-${intelRefused(job) ? "rejected-" : ""}${job.id}.md`;
                link.click();
                setTimeout(() => URL.revokeObjectURL(link.href), 1000);
            };
            const review = $<HTMLFormElement>("[data-intel-review]", reader);
            if (review) review.onsubmit = async event => {
                event.preventDefault();
                if (!fresh()) return;
                const button = $<HTMLButtonElement>("button", review);
                button.disabled = true;
                try {
                    await post(endpoint(id) + "/review", {...Object.fromEntries(new FormData(review)), career_id: career});
                    if (fresh()) void readDossier(id);
                    if (isCurrent()) void refresh();
                } catch (e) {
                    if (fresh()) { $("[role=alert]", reader).textContent = e.message; button.disabled = false; }
                }
            };
        } catch (e) { if (fresh()) reader.textContent = e.message; }
    }

    // Poll only while this view is active. Never replace a review draft or form during a refresh.
    let historyVersion = 0, timer: number | undefined;
    function showJobs(rows: IntelligenceJob[]) {
        const html = intelHistory(rows.filter(job => job.career_id === career), index.agents);
        if (jobs.innerHTML !== html) jobs.innerHTML = html;
        window.clearTimeout(timer);
        if (rows.some(intelPending)) timer = window.setTimeout(refresh, 3000);
    }
    async function refresh() {
        if (!isCurrent()) return;
        const version = ++historyVersion;
        window.clearTimeout(timer);
        try {
            const data = await api<IntelligenceIndex>(path);
            if (!isCurrent() || version !== historyVersion) return;
            warning.textContent = "";
            showJobs(data.jobs);
        } catch (e) {
            if (isCurrent() && version === historyVersion) warning.textContent = e.message;
        }
    }
    $("[data-intel-refresh]", content).onclick = refresh;
    jobs.onclick = async event => {
        if (!isCurrent() || !(event.target instanceof HTMLButtonElement)) return;
        const button = event.target, {intelRead, intelCancel} = button.dataset;
        if (intelRead) void readDossier(intelRead);
        if (!intelCancel) return;
        button.disabled = true;
        try {
            await post(endpoint(intelCancel) + "/cancel", {career_id: career});
            await refresh();
        } catch (e) {
            if (isCurrent()) warning.textContent = e.message;
        } finally { button.disabled = false; }
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (!isCurrent() || submit.disabled) return;
        sending = true;
        updateSubmit();
        error.textContent = "";
        try {
            await post(base, intelBody(career, snapshot, agent.value, model.value,
                player.value, comparison.value, fixture.value, drafts.checked));
            drafts.checked = false;
            if (!isCurrent()) return;
            toast(t("queued"));
            await refresh();
        } catch (e) {
            if (isCurrent()) error.textContent = e.message;
        } finally { sending = false; updateSubmit(); }
    };
    showJobs(index.jobs);
}
