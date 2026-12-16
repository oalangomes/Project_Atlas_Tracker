function applyClubAliasLocally(teamId:number, displayName:string):void {
    const patch=(item:any,idKey:string,nameKey:string)=>{if(Number(item?.[idKey])===teamId)item[nameKey]=displayName;};
    state.careers.forEach((career:any)=>{patch(career,"initial_team_ea_id","initial_team_name");patch(career.latestSnapshot,"managed_team_ea_id","managed_team_name");});
    state.snapshots.forEach((snapshot:any)=>patch(snapshot,"managed_team_ea_id","managed_team_name"));
}

function commissionEvidenceLinks(result: JsonRecord, ids: string[], snapshotId?: number): string {
    const catalog = new Map<string, JsonRecord>((result.fact_catalog || []).map((fact: JsonRecord) => [fact.id, fact]));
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

function focusReportEvidence(data: JsonRecord): void {
    const focusTarget = (target: HTMLElement | null) => {
        if (!target) return;
        target.tabIndex = -1;
        target.focus({preventScroll: true});
        target.scrollIntoView({block: "nearest"});
    };
    if (data.evidenceSection === "appearance" && rawId(data.evidencePlayerId)) {
        const detail = $<HTMLDetailsElement>(`[data-history-detail="appearance-${Number(data.evidencePlayerId)}"]`, content);
        const row = $<HTMLElement>(`[data-match-performance-player="${Number(data.evidencePlayerId)}"]`, content);
        const panel = (detail || row)?.closest<HTMLElement>("[data-match-performance-panel]");
        if (panel?.hidden && panel.dataset.matchPerformancePanel) {
            $<HTMLButtonElement>(`[data-match-performance-team="${CSS.escape(panel.dataset.matchPerformancePanel)}"]`, content)?.click();
        }
        if (detail) detail.open = true;
        focusTarget(detail?.querySelector<HTMLElement>("summary") || row || $<HTMLElement>("#p0-match-players", content));
    } else if (data.evidenceSection === "coverage") {
        const detail = $<HTMLDetailsElement>("#p0-match-coverage", content);
        if (detail) detail.open = true;
        focusTarget(detail?.querySelector<HTMLElement>("summary") || null);
    } else if (["result", "comparison", "context"].includes(data.evidenceSection)) {
        focusTarget($<HTMLElement>(`#p0-match-${data.evidenceSection}`, content));
    } else if (rawId(data.evidenceYouthId)) {
        const detail = $<HTMLDetailsElement>(`[data-history-detail="youth-development-${Number(data.evidenceYouthId)}"]`, content);
        if (detail) detail.open = true;
        focusTarget(detail?.querySelector<HTMLElement>("summary") || null);
    }
}

interface CommissionMatchPlayerStatistics {
    playerEaId: number;
    name: string | null;
    team: string | null;
    minutes: number | null;
    rating: number | null;
    position: string | null;
    matchStats: ReportStatSource;
    careerFile: ReportStatSource;
    goalkeeperContext?: ReportGoalkeeping | null;
}

function commissionPlayerStatisticsBody(player: CommissionMatchPlayerStatistics): string {
    const source = (stats: ReportStatSource, title: string) => {
        const groups = reportStatGroups(stats);
        return groups ? `<h4>${esc(title)}</h4><div class="detailed-stat-groups">${groups}</div>` : "";
    };
    return `<p class="data-note">${num(player.minutes)} min · ${tr("matchRating")} ${num(player.rating, 2)}
        ${player.position ? ` · ${esc(player.position)}` : ""}</p>
        ${source(player.matchStats, "MatchStats")}${reportGoalkeeperMarkup(player.goalkeeperContext)}${source(player.careerFile, temporalText("saveFile"))}`;
}

function commissionPlayerStatisticsMarkup(players: CommissionMatchPlayerStatistics[] = []): string {
    if (!players.length) return "";
    const playerName = (item: CommissionMatchPlayerStatistics) => item.name || `EA ${item.playerEaId}`;
    return `<details class="report-provenance"><summary>${temporalText("individualStats")}</summary>
        ${players.length > 1 ? `<label class="page-filter"><span>${temporalText("search")}</span><select data-commission-stat-player>
            ${players.map(item => `<option value="${item.playerEaId}">${esc([playerName(item), item.team].filter(Boolean).join(" · "))}</option>`).join("")}
        </select></label>` : `<h4>${esc(playerName(players[0]))}</h4>`}
        <div data-commission-stat-content>${commissionPlayerStatisticsBody(players[0])}</div></details>`;
}

function commissionProviderName(provider: unknown): string | null {
    switch (String(provider || "").trim().toLowerCase()) {
        case "ollama": return "Ollama (local)";
        case "gemini": return "Gemini";
        case "groq": return "Groq";
        default: return null;
    }
}

function commissionConfiguredProviderLabel(): string {
    const language = atlasLanguage();
    const label = language === "pt-BR" ? "Provedor configurado" : language === "es-ES" ? "Proveedor configurado" : "Configured provider";
    const missing = language === "pt-BR" ? "Não informado" : language === "es-ES" ? "No registrado" : "Not recorded";
    return `${label}: ${commissionProviderName(state.llmProvider) || missing}`;
}

function commissionReportOrigin(result: JsonRecord): string {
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

function commissionReportMarkup(result:any, snapshotId?: number):string {
    const report=result.report||{};
    const pt = atlasLanguage() === "pt-BR", es = atlasLanguage() === "es-ES";
    const reportTiming = result.fallback ? "" : result.cached
        ? (pt ? " · relatório salvo" : es ? " · informe guardado" : " · cached report")
        : (pt ? " · gerado agora" : es ? " · recién generado" : " · generated now");
    if (result.mode === "next_match" && report.formation?.players) {
        const context = result.fact_catalog?.find((item: any) => item.id === "selection_context")?.value;
        return suggestedLineupMarkup(report.formation, context, true) + `<p class="data-note">${esc(commissionReportOrigin(result))}${reportTiming}</p>`;
    }
    const refs=(ids:string[])=>commissionEvidenceLinks(result, ids, snapshotId);
    const sourcesLabel = pt ? "Fontes" : es ? "Fuentes" : "Sources";
    const kindLabel=(kind:string)=>kind==="fact"?tr("claimFact"):kind==="hypothesis"?tr("claimHypothesis"):tr("claimInference");
    const items=(values:any[])=>values?.length?`<ul>${values.map((item:any)=>`<li><span class="commission-claim-kind ${esc(item.kind||"inference")}">${esc(kindLabel(item.kind))}</span> ${esc(item.text)}${item.kind==="hypothesis"&&item.limitations?`<small class="commission-claim-limit">${tr("claimLimit")}: ${esc(item.limitations)}</small>`:""}<small class="table-subline">${sourcesLabel}: ${refs(item.fact_refs)}</small></li>`).join("")}</ul>`:"";
    const list=(values:any[],label:string)=>values?.length?`<h4>${label}</h4>${items(values)}`:"";
    const note=report.commission_note?.text?`<p class="commission-note"><strong>${tr("commissionNote")}:</strong> ${esc(report.commission_note.text)}<small>${refs(report.commission_note.fact_refs)}</small></p>`:"";
    const summaryKind=report.summary?.kind||"inference";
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
    const providerNote=result.provider_note?`<p class="data-note">${esc(result.provider_note)}</p>`:"";
    const playerStats = commissionPlayerStatisticsMarkup(result.player_statistics);
    return `<div class="commission-report-head"><strong>${esc(report.summary?.text||"Report generated.")}</strong><small><span class="commission-claim-kind ${esc(summaryKind)}">${esc(kindLabel(summaryKind))}</span> · ${esc(summarySource)}${reportTiming}<br>${esc(commissionReportOrigin(result))}<br>${sourcesLabel}: ${refs(report.summary?.fact_refs)}</small></div>${providerNote}${playerStats}${report.summary?.limitations?`<p class="commission-claim-limit">${tr("claimLimit")}: ${esc(report.summary.limitations)}</p>`:""}${note}${report.formation?`<section class="commission-formation"><span>Suggested formation · based on Atlas squad data</span><strong>${esc(report.formation.shape)}</strong><p>${esc(report.formation.reason)}</p><small>${sourcesLabel}: ${refs(report.formation.fact_refs)}</small></section>`:""}${list(report.strengths,"Strengths")}${list(report.development_areas,"Development areas")}${list(report.training_suggestions,"Training suggestions")}${list(report.observations,"Observed performance")}${list(report.recommendations,"Staff recommendations")}${review}${provenance}`;
}

function commissionSavedState(cache: JsonRecord | null): string {
    cache = cache || {};
    const result = cache?.result;
    const usable = result && result.available !== false && result.report
        && (typeof result.report.summary?.text === "string" && result.report.summary.text.trim()
            || result.mode === "next_match" && Array.isArray(result.report.formation?.players));
    if (cache?.state === "ready") return usable ? "ready" : "unavailable";
    if (["missing", "stale"].includes(cache?.state)) return cache.state;
    if (["queued", "running"].includes(cache?.state)
            && typeof cache.job_id === "string" && cache.job_id.trim()) return cache.state;
    return "unavailable";
}

function commissionSavedWords(): JsonRecord {
    return atlasLanguage() === "en-GB" ? {
        ready:"Up to date", stale:"Outdated", missing:"No eligible report", queued:"Queued", running:"In progress",
        unavailable:"Could not verify", retry:"Check saved report again", generate:"Generate staff reading",
        refresh:"Refresh staff reading", follow:"Follow analysis", pending:"Checking…",
        missingNote:"No eligible saved report at this cut. Statistics remain available.",
        staleNote:"The saved report needs updating after source changes.",
        pendingNote:"Analysis has already been requested. Follow its progress without starting another job.",
        unavailableNote:"The saved report could not be verified. Check again before requesting a reading.",
        review:"Some claims require review; consult the sources."
    } : atlasLanguage() === "es-ES" ? {
        ready:"Actualizado", stale:"Desactualizado", missing:"Sin informe elegible", queued:"En cola", running:"En análisis",
        unavailable:"No se pudo verificar", retry:"Consultar informe guardado", generate:"Generar lectura",
        refresh:"Actualizar lectura", follow:"Seguir análisis", pending:"Consultando…",
        missingNote:"Sin informe guardado elegible en este corte. Las estadísticas siguen disponibles.",
        staleNote:"El informe guardado necesita actualizarse tras cambios en los datos.",
        pendingNote:"El análisis ya fue solicitado. Consulte su progreso sin iniciar otra tarea.",
        unavailableNote:"No se pudo verificar el informe guardado. Consulte de nuevo antes de solicitar una lectura.",
        review:"Algunas afirmaciones requieren revisión; consulte las fuentes."
    } : {
        ready:"Atualizado", stale:"Desatualizado", missing:"Sem relatório elegível", queued:"Na fila", running:"Em análise",
        unavailable:"Não foi possível conferir", retry:"Consultar relatório salvo", generate:"Gerar leitura",
        refresh:"Atualizar leitura", follow:"Acompanhar análise", pending:"Consultando…",
        missingNote:"Sem relatório salvo elegível neste corte. As estatísticas permanecem disponíveis.",
        staleNote:"O relatório salvo precisa ser atualizado após mudanças nos dados.",
        pendingNote:"A análise já foi solicitada. Acompanhe o progresso sem iniciar outro job.",
        unavailableNote:"Não foi possível conferir o relatório salvo. Consulte novamente antes de solicitar uma leitura.",
        review:"Algumas afirmações exigem revisão; consulte as fontes."
    };
}

function commissionSavedPresentation(cache: JsonRecord | null, snapshotId: number, saved = true): JsonRecord {
    cache = cache || {};
    const status = commissionSavedState(cache), words = commissionSavedWords();
    return {status, label:words[status], tone:status === "ready" ? "good" : "amber",
        note:status === "ready" ? "" : words[status === "queued" || status === "running" ? "pendingNote" : `${status}Note`],
        body:status === "ready" ? commissionReportMarkup({...cache.result, cached:saved || !!cache.result.cached}, snapshotId) : "",
        review:status === "ready" && cache.result.review_required ? words.review : "",
        action:words[status === "ready" || status === "stale" ? "refresh"
            : status === "queued" || status === "running" ? "follow" : "generate"],
        retry:words.retry};
}

function updateCommissionSavedCard(card: HTMLElement, cache: JsonRecord, snapshotId: number, saved = true): void {
    const view = commissionSavedPresentation(cache, snapshotId, saved);
    const badge = $<HTMLElement>("[data-commission-cache-state]", card);
    if (badge) { badge.textContent = view.label; badge.className = `status-badge ${view.tone}`; }
    for (const [selector, text] of [["[data-commission-cache-note]",view.note], ["[data-commission-cache-review]",view.review]]) {
        const node = $<HTMLElement>(selector, card);
        if (node) { node.textContent = text; node.hidden = !text; }
    }
    const output = $<HTMLElement>("[data-commission-report-output]", card);
    if (output) { output.innerHTML = view.body; bindPlayerAndMatchLinks(output); }
    const action = $<HTMLButtonElement>("[data-commission-report]", card);
    if (action) {
        action.hidden = view.status === "unavailable";
        action.dataset.forceRefresh = view.status === "ready" ? "1" : "0";
        action.textContent = view.action;
    }
    const retry = $<HTMLButtonElement>("[data-commission-cache-retry]", card);
    if (retry) { retry.hidden = view.status !== "unavailable"; retry.textContent = view.retry; }
}

async function openRequestedReport(careerId: number, scope: JsonRecord, checkSaved: boolean, visible: () => boolean): Promise<JsonRecord | null> {
    const base = `/api/careers/${careerId}/commission`;
    let pending: JsonRecord | undefined;
    if (checkSaved && !scope.force_refresh) {
        const query = new URLSearchParams({snapshot_id: String(scope.snapshot_id), mode: String(scope.mode)});
        if (scope.fixture_id) query.set("fixture_id", String(scope.fixture_id));
        if (scope.player_ea_id) query.set("player_ea_id", String(scope.player_ea_id));
        const saved = await api(`${base}/report-cache?${query}`);
        if (!visible()) return null;
        const status = commissionSavedState(saved);
        if (status === "ready") return {...saved.result, available: true, cached: true};
        if (status === "unavailable") throw new Error(commissionSavedWords().unavailableNote);
        if ((status === "queued" || status === "running") && saved.job_id) {
            pending = {status, job_id: saved.job_id, automatic: saved.automatic};
        }
    }
    let job: JsonRecord = pending ?? await api<JsonRecord>(`${base}/report-jobs`, {method: "POST", body: JSON.stringify(scope)});
    if (!visible()) return null;
    const id = job.job_id;
    const scopedJob = job.automatic ? `?snapshot_id=${encodeURIComponent(String(scope.snapshot_id))}` : "";
    if (["queued", "running"].includes(job.status) && (typeof id !== "string" || !id.trim()))
        throw new Error(tr("readingFailed"));
    for (let attempt = 0; job.status === "queued" || job.status === "running"; attempt++) {
        if (!visible()) return null;
        if (attempt >= 240) throw new Error(tr("readingTimeout"));
        await new Promise(resolve => setTimeout(resolve, 1500));
        if (!visible()) return null;
        job = await api(`${base}/report-jobs/${encodeURIComponent(id)}${scopedJob}`);
    }
    if (!visible()) return null;
    if (job.status === "failed") throw new Error(job.error || tr("readingFailed"));
    return job.result || {};
}

function bindCommissionReportActions(root: ParentNode = content): void {
    const commissionMode=$<HTMLSelectElement>('[data-commission-mode]',root);
    const updateCommissionReportControls=()=>{const mode=commissionMode?.value||'match';const matchWrap=$('[data-commission-fixture-wrap]',root),nextWrap=$('[data-commission-next-wrap]',root),playerWrap=$('[data-commission-player-wrap]',root);if(matchWrap)matchWrap.toggleAttribute('hidden',mode!=='match');if(nextWrap)nextWrap.toggleAttribute('hidden',mode!=='next_match');if(playerWrap)playerWrap.toggleAttribute('hidden',mode!=='player');};
    if(commissionMode){commissionMode.onchange=updateCommissionReportControls;updateCommissionReportControls();}
    const reportCareerId = state.careerId;
    const viewSnapshot = state.snapshotId, version = pageRenderVersion;
    // A historic appearance can use an older source snapshot than the global cut.
    const visible = (node: HTMLElement) => node.isConnected && version === pageRenderVersion
        && reportCareerId === state.careerId && viewSnapshot === state.snapshotId;
    $$<HTMLButtonElement>('[data-commission-cache-retry]',root).forEach(button=>button.onclick=async()=>{
        if (!visible(button) || button.disabled) return;
        const card = button.closest<HTMLElement>('[data-commission-card]');
        if (!card) return;
        const snapshotId = Number(button.dataset.snapshotId);
        button.disabled = true; button.textContent = commissionSavedWords().pending;
        try {
            const cache = await api(`/api/careers/${reportCareerId}/commission/report-cache?snapshot_id=${snapshotId}&mode=team_identity`);
            if (visible(button)) updateCommissionSavedCard(card, cache, snapshotId);
        } catch {
            if (visible(button)) updateCommissionSavedCard(card, {state:"unavailable"}, snapshotId);
        } finally {
            if (visible(button)) { button.disabled = false; button.textContent = commissionSavedWords().retry; }
        }
    });
    $$<HTMLButtonElement>('[data-commission-report]',root).forEach(button=>button.onclick=async()=>{
      if (!visible(button) || button.disabled) return;
      const card = button.closest<HTMLElement>('[data-commission-card]');
      const mode=String(button.dataset.mode||commissionMode?.value||'match');
      const fixture=mode==='next_match'?$<HTMLSelectElement>('[data-commission-next-fixture]',root):$<HTMLSelectElement>('[data-commission-fixture]',root);
      const player=$<HTMLSelectElement>('[data-commission-player]',root);
      const target=String(button.dataset.reportTarget||button.closest('[data-report-slot]')?.getAttribute('data-report-slot')||'');
      const output=target?$(`[data-report-slot="${target}"]`,root):$('[data-commission-report-output]',root);
      const payload:any={snapshot_id:Number(button.dataset.snapshotId||state.snapshotId),mode,force_refresh:button.dataset.forceRefresh==='1'};
      const fixtureId=Number(button.dataset.fixtureId||fixture?.value||0),playerId=Number(button.dataset.playerEaId||player?.value||0);
      if(mode==='player'||mode==='player_form'||mode==='player_season'||mode==='match_player'||mode==='youth_development')payload.player_ea_id=playerId;
      if(mode==='match'||mode==='match_player'||mode==='next_match')payload.fixture_id=fixtureId;
      button.disabled=true;const oldLabel=button.textContent;button.textContent=tr("readingPending");if(output)output.textContent=tr("readingPending");
      try{
        const result=await openRequestedReport(Number(reportCareerId), payload, button.hasAttribute("data-sport-reading"), () => visible(button));
        if (!result || !visible(button)) return;
        if (card) {
            updateCommissionSavedCard(card, result.available
                ? {state:"ready",result} : {state:result.reason === "source_changed" ? "stale" : "unavailable"}, payload.snapshot_id, false);
            if (!result.available && result.reason !== "source_changed" && result.deterministic && output) {
                output.innerHTML = commissionReportMarkup(result.deterministic, payload.snapshot_id);
                bindPlayerAndMatchLinks(output);
            }
            return;
        }
        if(output){
          const reading = result.available ? result : result.deterministic;
          output.innerHTML = reading ? commissionReportMarkup(reading, payload.snapshot_id)
              : `<p>${esc(result.message || tr("readingFailed"))}</p>`;
          bindPlayerAndMatchLinks(output);
          const playerPicker = $<HTMLSelectElement>("[data-commission-stat-player]", output);
          const statsBody = $<HTMLElement>("[data-commission-stat-content]", output);
          if (playerPicker && statsBody) playerPicker.onchange = () => {
            const player = (reading?.player_statistics as CommissionMatchPlayerStatistics[])
                .find(item => item.playerEaId === Number(playerPicker.value));
            if (player) statsBody.innerHTML = commissionPlayerStatisticsBody(player);
          };
          if (mode === "next_match") bindSortableTables(output);
          if (result.available && button.hasAttribute("data-sport-reading")) button.dataset.forceRefresh = "1";
        }
      }catch(error:any){
        if (!visible(button)) return;
        if (card) updateCommissionSavedCard(card, {state:"unavailable"}, payload.snapshot_id);
        else if(output)output.textContent=`${tr("readingFailed")} ${String(error?.message||error)}`;}
      finally{
        if (visible(button)) {
            button.disabled=false;
            if (!card) button.textContent = button.dataset.forceRefresh === "1" ? tr("refreshReading") : oldLabel;
        }
      }
    });
}

function bindPlayerAndMatchLinks(root: ParentNode) {
    $$<HTMLButtonElement>('[data-player]', root).forEach(button => button.onclick = event => {
        event.stopPropagation();
        navigate("player", {id: Number(button.dataset.player), tab: "overview"}, true, button);
    });
    $$<HTMLButtonElement>('[data-match]', root).forEach(button => button.onclick = event => {
        event.stopPropagation();
        const data: JsonRecord = {id: Number(button.dataset.match)};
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
    $$<HTMLButtonElement>("[data-evidence-youth]", root).forEach(button => button.onclick = () => {
        const data = {evidenceYouthId: Number(button.dataset.evidenceYouth)};
        if (state.route === "youth") focusReportEvidence(data);
        else navigate("youth", data);
    });
}

function bindContent() {
    bindSortableTables();
    $$('[data-club-tab]', content).forEach((button:any)=>button.onclick=async(event:Event)=>{event.preventDefault();state.clubTab=button.dataset.clubTab||"overview";await render(false);});
    $$('[data-competition-list-tab]', content).forEach((button:any)=>button.onclick=async(event:Event)=>{event.preventDefault();state.competitionListTab=button.dataset.competitionListTab||"deeper";await render(false);});
    const womensToggle=$<HTMLInputElement>('[data-hide-womens-football]',content);
    if(womensToggle) womensToggle.onchange=async()=>{const settings=await api('/api/settings',{method:'POST',body:JSON.stringify({hideWomensFootball:womensToggle.checked})});if(state.status)state.status.settings=settings;clearApiCache();toast(womensToggle.checked?'Women’s football is hidden':'Women’s football is visible');await render();};
    const languageSave=$<HTMLButtonElement>('[data-save-atlas-language]',content);
    if(languageSave)languageSave.onclick=async()=>{const language=$<HTMLSelectElement>('[data-atlas-language]',content)?.value||'pt-BR';const settings=await api('/api/settings',{method:'POST',body:JSON.stringify({language})});if(state.status)state.status.settings=settings;clearApiCache();updateSystemUi();toast(tr('languageSaved'));await render();};

    const refreshSetup=async()=>{await render(false);};
    const workspaceCreateForm=$<HTMLFormElement>('[data-workspace-create-form]',content);
    if(workspaceCreateForm) workspaceCreateForm.onsubmit=async(event:SubmitEvent)=>{event.preventDefault();const name=String(new FormData(workspaceCreateForm).get('name')||'').trim();if(!name)return;await api('/api/workspaces/create',{method:'POST',body:JSON.stringify({name})});toast(`Career save “${name}” created`);await refreshSetup();};
    const workspaceCloneForm=$<HTMLFormElement>('[data-workspace-clone-form]',content);
    if(workspaceCloneForm) workspaceCloneForm.onsubmit=async(event:SubmitEvent)=>{event.preventDefault();const name=String(new FormData(workspaceCloneForm).get('name')||'').trim();if(!name)return;await api('/api/workspaces/clone',{method:'POST',body:JSON.stringify({name})});toast(`Branch “${name}” created`);await refreshSetup();};
    $$<HTMLButtonElement>('[data-workspace-activate]',content).forEach(button=>button.onclick=async()=>{const workspaceId=String(button.dataset.workspaceActivate||'');if(!workspaceId||!confirm('Switch to this career save? Project Atlas Tracker will close cleanly and use it on the next start.'))return;toast('Switching career save');await api('/api/workspaces/activate',{method:'POST',body:JSON.stringify({workspaceId,restart:true})});});
    $$<HTMLButtonElement>('[data-workspace-bind-approve]',content).forEach(button=>button.onclick=async()=>{const workspaceId=String(button.dataset.workspaceBindApprove||'');if(!workspaceId||!confirm('Assign the detected FC26 career to this career save?'))return;const result=await api('/api/workspaces/binding/approve',{method:'POST',body:JSON.stringify({workspaceId})});clearApiCache();await refreshCareerBootstrap(false);const imported=Array.isArray(result?.imports)&&result.imports.some((item:any)=>['imported','duplicate'].includes(String(item?.status||'')));if(state.careerId&&state.snapshotId){toast(imported?'Career assigned · snapshot imported':'Career assigned');navigate('overview');}else{toast('Assignment saved · import still needs attention');await refreshSetup();}});
    $$<HTMLButtonElement>('[data-workspace-bind-cancel]',content).forEach(button=>button.onclick=async()=>{await api('/api/workspaces/binding/cancel',{method:'POST',body:JSON.stringify({workspaceId:String(button.dataset.workspaceBindCancel||'')})});toast('Detected assignment discarded');await refreshSetup();});
    $$<HTMLButtonElement>('[data-workspace-archive]',content).forEach(button=>button.onclick=async()=>{const workspaceId=String(button.dataset.workspaceArchive||''),name=String(button.dataset.workspaceName||'Career');if(!workspaceId||!confirm(`Archive “${name}”? Its data will be retained.`))return;await api('/api/workspaces/archive',{method:'POST',body:JSON.stringify({workspaceId,archived:true})});toast(`“${name}” archived`);await refreshSetup();});
    $$<HTMLButtonElement>('[data-workspace-restore]',content).forEach(button=>button.onclick=async()=>{const workspaceId=String(button.dataset.workspaceRestore||''),name=String(button.dataset.workspaceName||'Career');await api('/api/workspaces/archive',{method:'POST',body:JSON.stringify({workspaceId,archived:false})});toast(`“${name}” restored`);await refreshSetup();});
    $$<HTMLButtonElement>('[data-save-llm-config]', content).forEach(button => button.onclick = async () => {
        const provider = $<HTMLSelectElement>('[data-llm-provider]', content)?.value;
        if (!provider) return;
        const cloudConsent = Boolean($<HTMLInputElement>('[data-llm-cloud-consent]', content)?.checked);
        const cloudFailoverConsent = Boolean($<HTMLInputElement>('[data-llm-failover-consent]', content)?.checked);
        const keys: Record<string, string> = {};
        $$<HTMLInputElement>('[data-llm-key]', content).forEach(input => {
            const name = String(input.dataset.llmKey || '');
            const value = String(input.value || '').trim();
            if (name && value) keys[name] = value;
        });
        try {
            await api('/api/llm/config', { method: 'POST', body: JSON.stringify({
                provider, keys, cloud_consent: cloudConsent, cloud_failover_consent: cloudFailoverConsent
            }) });
            state.llmProvider = provider;
            const saved = Object.keys(keys).length;
            toast(saved ? `AI configuration saved (${saved} key${saved > 1 ? 's' : ''})` : 'AI provider saved');
        } catch (error: any) {
            toast(`Error saving configuration: ${error.message}`);
        } finally {
            $$<HTMLInputElement>('[data-llm-key]', content).forEach(input => { input.value = ''; });
        }
        await render(false);
    });

    $$<HTMLButtonElement>('[data-remove-llm-key]', content).forEach(button => button.onclick = async () => {
        const name = String(button.dataset.removeLlmKey || '');
        if (!name || !confirm(`Remove the saved ${name} key?`)) return;
        try {
            await api('/api/llm/config', { method: 'POST', body: JSON.stringify({ remove: [name] }) });
            toast(`${name} key removed`);
        } catch (error: any) {
            toast(`Error removing key: ${error.message}`);
        }
        await render(false);
    });

    $$<HTMLButtonElement>('[data-route]', content).forEach(button => button.onclick = event => {
        event.stopPropagation();
        const data: JsonRecord = {};
        if (button.dataset.comparePlayer) data.first = Number(button.dataset.comparePlayer);
        if (button.dataset.comparePosition) data.filter = button.dataset.comparePosition;
        if (button.hasAttribute("data-open-current-month")) data.currentMonth = true;
        navigate(String(button.dataset.route), data, true, button);
    });
    bindPlayerAndMatchLinks(content);
    $$('[data-club]', content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();navigate('club',{id:Number(n.dataset.club)});});
    $$('[data-competition]', content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();navigate('competition',{id:Number(n.dataset.competition),tab:state.competitionTab||'results'});});
    $$('[data-world-competition]', content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();navigate('world-competition',{id:Number(n.dataset.worldCompetition)});});
    $$('[data-player-tab]', content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();navigate('player',{...state.routeData,tab:n.dataset.playerTab},true);});
    $$('[data-player-comparison-scope]',content).forEach((n:any)=>n.onclick=async(e:any)=>{e.stopPropagation();state.playerComparisonScope=n.dataset.playerComparisonScope==='league'?'league':'club';await render(false);});
    $$<HTMLSelectElement>('[data-player-comparison-mode]',content).forEach(select=>select.onchange=async()=>{state.playerComparisonMode=select.value==='position'?'position':'group';await render(false);});
    $$('[data-competition-tab]',content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();navigate('competition',{...state.routeData,tab:n.dataset.competitionTab},true);});
    $$('[data-loan-scope]',content).forEach((n:any)=>n.onclick=async(e:any)=>{e.stopPropagation();state.loanScope=n.dataset.loanScope||'club';await render(false);});
    $$<HTMLSelectElement>('[data-movement-season]',content).forEach(select=>select.onchange=async()=>{state.movementSeasonIndex=Number(select.value);clearApiCache();await render(false);});

    $$<HTMLSelectElement>('[data-analysis-season]',content).forEach(select=>select.onchange=()=>{state.analysisSeasonIndex=Number(select.value);clearApiCache();void render();});
    $$<HTMLSelectElement>('[data-records-season]',content).forEach(select=>select.onchange=async()=>{state.recordsSeasonIndex=Number(select.value);clearApiCache();await render(false);});
    $$<HTMLSelectElement>('[data-season-report-season]', content).forEach(select => select.onchange = () => {
        const snapshot = state.snapshots.find(item => Number(item.season_index) === Number(select.value));
        if (snapshot) selectSnapshot(Number(snapshot.id));
    });
    $$<HTMLButtonElement>('[data-season-report-tab]', content).forEach(button => button.onclick = () => {
        state.seasonReportTab = button.dataset.seasonReportTab || "temporal";
        void render();
    });
    $$<HTMLButtonElement>('[data-season-report-print]',content).forEach(button=>button.onclick=()=>window.print());
    $$<HTMLButtonElement>('[data-season-report-csv]',content).forEach(button=>button.onclick=()=>exportSeasonReportCsv());
    $$<HTMLButtonElement>('[data-season-report-image]',content).forEach(button=>button.onclick=()=>exportSeasonInfographic(button.dataset.seasonReportImage==='square'?'square':'portrait'));

    const resetCareerButton=$<HTMLButtonElement>('[data-reset-career]',content);
    if(resetCareerButton)resetCareerButton.onclick=async()=>{
        const targetSelect=$<HTMLSelectElement>('[data-reset-target]',content);
        const deleteFiles=$<HTMLInputElement>('[data-reset-delete-files]',content);
        const targetId=Number(targetSelect?.value||0);
        const target=state.snapshots.find((item:any)=>Number(item.id)===targetId);
        if(!targetId||!target)return;
        const mode=deleteFiles?.checked?'permanently delete':'archive';
        const warning=`Reset this career to ${dateText(target.career_date)} (Snapshot #${num(target.import_sequence)})?\n\nAll later snapshots, MatchStats, transfer pulses and derived career state will be removed. Raw export folders inside the configured export locations will be ${mode}d. Files outside those locations are preserved. A database backup is created first.`;
        if(!confirm(warning))return;
        resetCareerButton.disabled=true;
        resetCareerButton.textContent='Resetting…';
        try{
            const result=await api<JsonRecord>(`/api/careers/${state.careerId}/reset`,{method:'POST',body:JSON.stringify({snapshotId:targetId,deleteRawFiles:Boolean(deleteFiles?.checked)})});
            clearApiCache();
            state.snapshotId=targetId;
            await refreshCareerBootstrap(true);
            fillSelectors();updateSystemUi();
            const rawWarnings=Array.isArray(result.rawFileWarnings)?result.rawFileWarnings.length:0;
            toast(`Career reset · ${num(result.removedSnapshots)} later snapshot${Number(result.removedSnapshots)===1?'':'s'} removed${rawWarnings?` · ${num(rawWarnings)} raw-file warning${rawWarnings===1?'':'s'}`:''}`);
            await render();
        }catch(error:any){
            const message=String(error?.message||error||'Unknown reset error');
            toast(`Reset failed: ${message}`);
            alert(`Career reset failed.\n\n${message}\n\nThe database backup was kept and the live career was not changed.`);
        }finally{
            resetCareerButton.disabled=false;
            resetCareerButton.textContent='Reset to selected snapshot';
        }
    };

    $$('[data-analysis-tab]',content).forEach((n:any)=>n.onclick=(e:any)=>{e.stopPropagation();state.analysisTab=n.dataset.analysisTab||'overview';void render();});
    $$('[data-commission-ollama]',content).forEach((n:any)=>n.onclick=async()=>{const out=$('[data-commission-ai-output]',content);n.disabled=true;n.textContent='Analyzing locally…';if(out)out.textContent='Waiting for the local model. The Atlas panel remains available.';try{const result:any=await api(`/api/careers/${state.careerId}/commission/ollama`,{method:'POST',body:JSON.stringify({snapshot_id:Number(n.dataset.snapshotId)})});if(out){const notes=result.observations||[];out.innerHTML=notes.length?notes.map((item:any)=>`<p><strong>EA ID ${esc(item.player_ea_id)}</strong> ${esc(item.text)}<small class="table-subline">Evidence: ${esc(item.evidence.join(' · '))}</small></p>`).join(''):esc(result.message||'No additional observations returned.');}n.textContent=result.fallback?'Try local analysis again':'Refresh local analysis';}catch(error:any){if(out)out.textContent=`Local analysis failed. The Atlas statistics remain available. ${String(error?.message||error)}`;n.textContent='Try local analysis again';}finally{n.disabled=false;}});
    bindCommissionReportActions(content);
    const reportCareerId = state.careerId;
    const retroButton=$<HTMLButtonElement>('[data-retroactive-reports]',content);
    const retroOutput=$<HTMLElement>('[data-retroactive-progress]',content);
    const pollRetroactive=async(jobId:string)=>{
      if(!retroButton || (retroButton as any).__pollingJob === jobId) return;
      (retroButton as any).__pollingJob = jobId;
      if(retroButton)retroButton.disabled=true;
      try{
        let job:any;
        do{
          if (!retroButton.isConnected) return;
          job=await api(`/api/careers/${reportCareerId}/commission/retroactive-report-jobs/${jobId}`);
          if(retroOutput){
            const totalCount=Number(job.total_tasks??job.total??0),completedCount=Number(job.completed_tasks??job.completed??0),total=num(totalCount),completed=num(completedCount),pct=totalCount?Math.round(completedCount*100/totalCount):0;
            const heading=job.status==='paused_offline'?tr('retroPaused'):job.status==='complete_with_warnings'||job.status==='failed'?tr('retroFailed'):job.status==='complete'?tr('retroDone'):tr('retroWorking');
            retroOutput.innerHTML=`<p><strong>${heading}</strong> · ${completed}/${total} (${pct}%)</p><p>${esc(job.current_task||job.current||'')}<br>Generated: ${num(job.generated)} · reused: ${num(job.reused)} · review: ${num(job.review_required)} · failed: ${num(job.failed)} · missing: ${num(job.skipped_missing_data)} · pending: ${num(job.pending)}</p>${job.backup_path?`<small>${tr('retroBackup')}: ${esc(job.backup_path)}</small>`:''}${job.error?`<p class="status-badge amber">${esc(job.error)}</p>`:''}`;
            if(retroButton&&['paused_offline','paused','complete_with_warnings','failed'].includes(job.status))retroButton.textContent=tr('retroResume');
          }
          if(['queued','running'].includes(job.status))await new Promise(resolve=>setTimeout(resolve,2000));
        }while(['queued','running'].includes(job.status));
        sessionStorage.removeItem(`atlas-retro-${reportCareerId}`);
        if(job.status==='complete')toast(tr('retroDone'));
      }catch(error:any){
        if(retroOutput)retroOutput.innerHTML=`<p class="status-badge amber">${esc(String(error?.message||error))}</p>`;
        sessionStorage.removeItem(`atlas-retro-${reportCareerId}`);
      }finally{
        delete (retroButton as any).__pollingJob;
        if(retroButton)retroButton.disabled=false;
      }
    };
    if(retroButton)retroButton.onclick=async()=>{
      retroButton.disabled=true;
      if(retroOutput)retroOutput.innerHTML=`<p>${tr('retroBackup')}…</p>`;
      try{
        const started:any=await api(`/api/careers/${reportCareerId}/commission/retroactive-report-jobs`,{method:'POST',body:JSON.stringify({season_index:Number(retroButton.dataset.seasonIndex)})});
        sessionStorage.setItem(`atlas-retro-${reportCareerId}`,started.job_id);
        await pollRetroactive(started.job_id);
      }catch(error:any){
        retroButton.disabled=false;
        if(retroOutput)retroOutput.innerHTML=`<p class="status-badge amber">${esc(String(error?.message||error))}</p>`;
      }
    };
    const pendingRetro=sessionStorage.getItem(`atlas-retro-${reportCareerId}`);
    if(pendingRetro&&retroButton)void pollRetroactive(pendingRetro);
    $$('[data-snapshot]',content).forEach((n:any)=>n.onclick=()=>selectSnapshot(Number(n.dataset.snapshot)));
    const commissionSeason = $<HTMLSelectElement>("[data-commission-season]", content);
    if (commissionSeason) commissionSeason.onchange = () => selectSnapshot(Number(commissionSeason.value));
    $$('[data-action]',content).forEach((n:any)=>n.onclick=()=>handleAction(n.dataset.action));
    $$('[data-media-source]',content).forEach((n:any)=>n.onclick=async()=>{const result=await api('/api/media/sources/pick',{method:'POST',body:JSON.stringify({sourceType:n.dataset.mediaSource})});if(result.ok){toast('Media source added');await render(false);}});
    $$('[data-remove-source]',content).forEach((n:any)=>n.onclick=async()=>{await api('/api/media/sources/remove',{method:'POST',body:JSON.stringify({sourceId:Number(n.dataset.removeSource)})});await render(false);});
    $$('[data-assign-asset]',content).forEach((n:any)=>n.onclick=async()=>{const id=Number(n.dataset.assignAsset),entityType=$(`[data-assign-type="${id}"]`,content).value,eaId=Number($(`[data-assign-id="${id}"]`,content).value);await api('/api/media/assign',{method:'POST',body:JSON.stringify({assetId:id,entityType,eaId})});clearApiCache();toast('Media asset assigned');await render(false);});
    $$('[data-save-competition-media]',content).forEach((n:any)=>n.onclick=async()=>{const objectId=Number(n.dataset.saveCompetitionMedia),input=$(`[data-competition-media-id="${objectId}"]`,content),raw=String(input?.value||'').trim();await api('/api/media/competition-mappings',{method:'POST',body:JSON.stringify({snapshotId:state.snapshotId,competitionObjectId:objectId,mediaCompetitionId:raw?Number(raw):null})});clearApiCache();toast(raw?'Competition logo assigned':'Assignment removed');await render(false);});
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
    const sidebar = $<HTMLElement>("#atlasSidebar");
    const menu = $<HTMLButtonElement>("#mobileNavButton");
    const backdrop = $<HTMLButtonElement>("#mobileNavBackdrop");
    const mobile = matchMedia("(max-width: 1080px)");
    const toggleMenu = (open: boolean, returnFocus = false) => {
        sidebar.toggleAttribute("data-mobile-open", open);
        menu.setAttribute("aria-expanded", String(open));
        backdrop.hidden = !open;
        if (open) (sidebar.querySelector<HTMLElement>("[aria-current='page']")
            || sidebar.querySelector<HTMLElement>(".nav-primary"))?.focus();
        else if (returnFocus) menu.focus();
    };
    menu.onclick = () => toggleMenu(!sidebar.hasAttribute("data-mobile-open"), true);
    backdrop.onclick = () => toggleMenu(false, true);
    mobile.addEventListener("change", () => toggleMenu(false));
    $$<HTMLButtonElement>('[data-route]', sidebar).forEach(button => button.onclick = () => {
        if (mobile.matches) toggleMenu(false, true);
        navigate(String(button.dataset.route));
    });
    document.addEventListener("keydown", (e: any) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
            e.preventDefault();
            if (sidebar.hasAttribute("data-mobile-open")) toggleMenu(false);
            openSearch();
        }
        if (e.key === "Tab" && sidebar.hasAttribute("data-mobile-open")) {
            const controls = $$<HTMLElement>("button, summary", sidebar)
                .filter(element => !element.closest("[hidden], button:disabled")
                    && (!element.closest("details:not([open])") || element.tagName === "SUMMARY"));
            const edge = e.shiftKey ? controls[0] : controls.at(-1);
            if (document.activeElement === edge) {
                e.preventDefault();
                (e.shiftKey ? controls.at(-1) : controls[0])?.focus();
            }
        }
        if (e.key === "Escape") {
            if (sidebar.hasAttribute("data-mobile-open")) toggleMenu(false, true);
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
    document.addEventListener("mousedown", (e: any) => {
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
async function handleAction(action: any) {
    if (action === "setup") { navigate("setup"); return; }
    if (action === "scan") {
        clearApiCache();
        const r = await api<JsonRecord[]>("/api/import/scan", { method: "POST", body: "{}" });
        await refreshCareerBootstrap(false);
        const pending = r.some((item: any) => String(item?.status || "") === "pending");
        toast(pending ? "Career detected · confirm assignment" : `${r.length} export packages processed`);
        if (pending && !state.careers.length) { navigate("setup"); return; }
        await render(); return;
    }
    if (action === "rebuild-competition-media") {
        await api("/api/media/competition-mappings/rebuild", { method: "POST", body: JSON.stringify({ snapshotId: state.snapshotId }) });
        toast("Competition mappings rebuilt");
        if (state.route === "media") { await render(false); }
        return;
    }
    if (action === "scan-media") {
        const r = await api("/api/media/scan", { method: "POST", body: "{}" });
        toast(r.alreadyRunning ? "A media index is already running" : "Quick media index started");
        startMediaProgressPolling();
        if (state.route === "media") { await render(false); }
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
        if (r.ok) { state.status = await api<StatusResponse>("/api/status"); updateSystemUi(); toast("EA FC reference data updated"); await render(); }
        return;
    }
    if (action === "pick-folder") {
        const r = await api("/api/config/pick-folder", { method: "POST", body: "{}" });
        if (r.path) { $("#rootPath", content).value = r.path; state.status = await api<StatusResponse>("/api/status"); updateSystemUi(); }
        return;
    }
    if (action === "save-root") {
        const path = $("#rootPath", content).value;
        await api("/api/config/snapshot-root", { method: "POST", body: JSON.stringify({ path }) });
        state.status = await api<StatusResponse>("/api/status"); updateSystemUi(); toast("Snapshot folder saved");
    }
}

const matchStatsRoutes = new Set([
    "overview", "match-center", "schedule", "results", "match", "analysis", "commission",
    "player", "snapshots", "imports", "chronology", "squad", "club", "competition", "competitions",
]);
let statusPollInProgress = false;

function matchStatsChanged(
    previous: StatusResponse["matchStats"], next: StatusResponse["matchStats"],
): boolean {
    if (previous?.revision && next?.revision)
        return previous.revision !== next.revision;
    return previous?.lastImportAt !== next?.lastImportAt ||
        previous?.exports !== next?.exports || previous?.linked !== next?.linked ||
        previous?.pending !== next?.pending;
}

async function pollStatus() {
    if (statusPollInProgress || loadingCareer) return;
    statusPollInProgress = true;
    try {
        const previousStatus = state.status;
        const previousCareerId = state.careerId;
        const selection = careerSelectionVersion;
        const followedLatest = Number(state.snapshots[0]?.id) === state.snapshotId;
        const previousSnapshot = state.snapshotId;
        const oldCareerDate = String(state.careerClock?.careerDate || "");
        const nextStatus = await api<StatusResponse>("/api/status");
        if (selection !== careerSelectionVersion) return;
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
                const clock = await api<CareerClock>(`/api/careers/${careerId}/clock?view=summary`);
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
        if (selection !== careerSelectionVersion) return;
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
    const results = await api<SearchResult[]>(`/api/search?snapshot_id=${snapshotId}&q=${encodeURIComponent(q)}`);
    if (state.snapshotId !== snapshotId || searchInput.value.trim() !== q || searchPalette.classList.contains("hidden")) return;
    state.searchResults = results;
    state.searchIndex = state.searchResults.length ? 0 : -1;
    renderSearchResults();
}
function renderSearchResults() { searchResults.innerHTML = state.searchResults.map((r: any, i: any) => `<button class="palette-result ${i === state.searchIndex ? "active" : ""}" data-search-index="${i}"><span class="avatar ${r.type === "club" ? "club" : ""}">${esc(initials(r.label))}</span><span class="palette-result-copy"><strong>${esc(r.label)}</strong><small>${esc(r.subtitle || r.type)} · ID ${num(r.id)}</small></span><span>${r.type === "player" ? `${positionBadge(r.extra)} ${overallBadge(r.meta)}` : r.type === "club" ? overallBadge(r.meta) : statusBadge("Competition")}</span></button>`).join("") || '<div class="muted" style="padding:18px">No results.</div>'; $$('[data-search-index]', searchResults).forEach((b: any) => b.onclick = () => { state.searchIndex = Number(b.dataset.searchIndex); openSearchSelection(); }); }
function moveSearch(delta: any) {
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
function debounce(fn: any, ms: any) { let timer: number | undefined; return (...args: any[]) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); }; }
