async function renderOverview(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/dashboard`), team = d.team || {}, snap = d.snapshot, league = d.leagueState || {}, strength = d.squadStrength || {};
    if (!isCurrent()) return;
    const matchShortcut = (label: string, fixture: any, empty: string) => `<section class="card pad home-match-shortcut">
        <h2>${esc(label)}</h2>${fixture ? `
            ${matchLink(fixture.fixture_id, `${fixture.home_team_name} ${fixture.is_completed ? `${num(fixture.home_score)} × ${num(fixture.away_score)}` : "×"} ${fixture.away_team_name}`)}
            <small>${dateText(fixture.date)} · ${esc(fixture.competition_name || "")}</small>` : `<p class="muted">${esc(empty)}</p>`}
    </section>`;
    const next = (d.upcoming || []).find((fixture: any) => fixture.date >= snap.career_date);
    const last = d.recent?.[0];
    content.innerHTML = `<div class="content-inner">${pageHead(tr("menuHome"), `${dateText(snap.career_date)} · ${esc(snap.season_label || "")}`,
          `<button class="button" data-route="season-report" data-open-current-month>${tr("monthReport")}</button>`)}
      <div class="grid two-col home-matches">${matchShortcut(tr("nextGame"), next, tr("noNextGame"))}${matchShortcut(tr("lastGame"), last, tr("noLastGame"))}</div>
      <div class="grid metrics">${metric("Squad OVR", strength.overall==null?"–":num(strength.overall,2), `${num(strength.overallSum)} OVR ÷ ${num(strength.playerCount)} first-team players`)}${metric("League position", league.current_table_position ? `#${num(league.current_table_position)}` : "–", `${team.league_name || "League"}${league.position_source_label ? ` · ${league.position_source_label}` : ""}`, "green")}${metric("Squad", num(d.squadCount), "players in the current roster")}${metric("Club value", money(team.club_worth), "snapshot value", "blue")}${metric("Weekly payroll", money(d.contractSummary?.wage_total), `${num(d.contractSummary?.count)} contracts`, "amber")}</div>
      <div class="data-note"><b>Squad OVR:</b> ${esc(strength.formula||"Average OVR of the current first-team squad")}. The EA base team rating${strength.eaBaseOverall==null?"":` ${num(strength.eaBaseOverall)}`} is not used.</div>
      <div class="grid dashboard-layout"><div class="dashboard-main"><section class="card hero identity-hero" ${identityStyle(d.teamIdentity)}><div class="hero-content">${identityLogo(d.teamIdentity, team.team_name, "hero-club-logo")}<div class="hero-copy"><p>CURRENT CLUB</p><h1>${clubLink(team.ea_team_id, team.team_name)}</h1><p>${esc(team.league_name || "League unavailable")} · Manager ${esc(snap.manager_name || "–")}</p><div class="hero-meta"><span class="chip accent">Snapshot ${esc(snap.external_snapshot_id)}</span><span class="chip">EA Team ID ${num(team.ea_team_id)}</span><span class="chip">${num(d.completedMatches)} completed matches</span></div></div></div></section>

      <section class="card"><header class="card-header"><h2>Competitions</h2><button class="entity-link" data-route="competitions">Open all</button></header><div class="card-body grid competition-grid">${d.competitions.length ? d.competitions.map((c: any) => `<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity, c.competition_name, "competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>${num(c.played)} played · ${num(c.upcoming)} remaining</p></div></div></button>`).join("") : '<span class="muted">No competitions available.</span>'}</div></section></div>
      <aside class="dashboard-side"><section class="card"><header class="card-header"><h2>Top players</h2><button class="entity-link" data-route="squad">Squad</button></header><div class="card-body list">${d.topPlayers.map((p: any) => `<div class="list-row">${playerPortrait(p.media, p.display_name, "list-portrait")}<div class="list-main">${playerLink(p.ea_player_id, p.display_name)}<small>${pos(p.primary_position)} · #${num(p.jersey_number)}</small></div>${overallBadge(p.overall)}</div>`).join("")}</div></section><section class="card"><header class="card-header"><h2>Top scorers</h2></header><div class="card-body list">${d.leaders.map((p: any) => `<div class="list-row"><div class="list-main">${playerLink(p.player_ea_id, p.display_name)}<small>${num(p.appearances)} apps · ${ratingValue(p.average_rating, true)} avg.</small></div><div class="list-value"><strong>${num(p.goals)} G</strong><small>${num(p.assists)} A</small></div></div>`).join("") || '<span class="muted">No season statistics.</span>'}</div></section><section class="card"><header class="card-header"><h2>Snapshot timeline</h2><button class="entity-link" data-route="snapshots">Open</button></header><div class="card-body timeline">${d.timeline.slice(-6).reverse().map((s: any) => `<div class="timeline-item ${Number(s.id) === Number(state.snapshotId) ? "current" : ""}"><h3>${dateText(s.career_date)}</h3><p>${esc(s.season_label || "Season unknown")}${s.career_season_number ? ` · Career season ${num(s.career_season_number)}` : ""} · Sequence ${num(s.import_sequence)}</p></div>`).join("")}</div></section></aside></div></div>`;
}

type SquadFinanceState = "ready" | "loading" | "failed";
type SavedSquadPlayer = {
    ea_player_id: number;
    display_name: string;
    teamsheet_slot_raw?: number | null;
};


async function renderSquad(isCurrent: () => boolean) {
    const perfRun = currentPerformanceRun();
    const snapshotId = state.snapshotId;
    const path = `/api/snapshots/${snapshotId}/squad`;
    const full = api(path).then(data => ({data, error: null}), error => ({data: null, error}));
    let timer = 0;
    const preview = new Promise<JsonRecord | null>(resolve => {
        timer = window.setTimeout(() => {
            if (isCurrent()) api(`${path}?view=roster`).then(resolve, () => resolve(null));
            else resolve(null);
        }, 300);
    });
    const first = await Promise.race([
        full.then(result => ({kind: "full", result} as const)),
        preview.then(data => ({kind: "preview", data} as const)),
    ]);
    window.clearTimeout(timer);
    if (!isCurrent()) return;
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
    if (!isCurrent()) return;
    if (!result.data) throw result.error;
    mountSquad(result.data, "ready");
}

function renderSavedSquadLineup(players: SavedSquadPlayer[], snapshotDate: string | null): string {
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
    const xi: Array<{player: SavedSquadPlayer; slot: number}> = [];
    const bench: SavedSquadPlayer[] = [];
    const reserves: SavedSquadPlayer[] = [];
    for (const player of players) {
        const slot = player.teamsheet_slot_raw;
        if (slot === 28) bench.push(player);
        else if (slot === 29) reserves.push(player);
        else if (typeof slot === "number" && Object.hasOwn(positionById, slot)) xi.push({player, slot});
    }
    const assigned = xi.length + bench.length + reserves.length;
    if (assigned === 0) {
        return `<section class="card pad saved-squad-lineup"><h2>${labels.title}</h2><p class="muted">${labels.unavailable}</p></section>`;
    }
    const partial = assigned < players.length || xi.length !== 11 || new Set(xi.map(({slot}) => slot)).size !== 11;
    xi.sort((a, b) => a.slot - b.slot);
    const groups = [
        {label: labels.xi, count: xi.length, items: xi.map(({player, slot}) =>
            `<li>${positionBadge(positionById[slot])}${playerLink(player.ea_player_id, player.display_name)}</li>`)},
        {label: labels.bench, count: bench.length, items: bench.map(player =>
            `<li>${playerLink(player.ea_player_id, player.display_name)}</li>`)},
        {label: labels.reserves, count: reserves.length, items: reserves.map(player =>
            `<li>${playerLink(player.ea_player_id, player.display_name)}</li>`)},
    ];
    return `<details class="card pad saved-squad-lineup" data-history-detail="saved-lineup">
      <summary>${labels.title}${snapshotDate ? ` · ${dateText(snapshotDate)}` : ""}${partial ? ` <span class="muted">· ${labels.partial}</span>` : ""}</summary>
      <p class="muted">${labels.source}</p>
      <div class="grid saved-squad-groups">${groups.map(({label, count, items}) => `<section>
        <h3 class="card-title">${label} · ${num(count)}</h3>
        ${items.length ? `<ul>${items.join("")}</ul>` : `<p class="muted">${labels.empty}</p>`}
      </section>`).join("")}</div>
    </details>`;
}

function savedTacticsMarkup(tactics: any, roster: Array<{ea_player_id: number; display_name: string}>): string {
    const lexicon = {
        "pt-BR": {title:"Tática gravada", source:"Arquivo da carreira", players:"XI gravado", unavailable:"Nenhuma predefinição tática registrada neste corte.", emptySheet:"Sem predefinições registradas nesta escalação.", incomplete:"XI completo indisponível neste corte."},
        "en-GB": {title:"Saved tactics", source:"Career file", players:"Saved XI", unavailable:"No tactical preset recorded at this snapshot.", emptySheet:"No presets recorded for this team sheet.", incomplete:"Full XI unavailable at this snapshot."},
        "es-ES": {title:"Táctica guardada", source:"Archivo de la carrera", players:"Once guardado", unavailable:"No hay preajustes tácticos registrados en esta captura.", emptySheet:"Sin preajustes registrados en esta alineación.", incomplete:"Once completo no disponible en esta captura."},
    };
    const language = atlasLanguage();
    const labels = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    if (!tactics?.sheets?.length) {
        return `<section class="card pad"><h2 class="card-title">${labels.title}</h2><p class="muted">${labels.unavailable}</p></section>`;
    }
    const byId = new Map(roster.map(player => [player.ea_player_id, player]));
    const sheets = tactics.sheets.map((sheet: any) => `<section>
        <h3 class="card-title">${esc(sheet.name)}</h3>
        ${sheet.presets.map((preset: any) => {
            const lineup = preset.players.filter((slot: any) => byId.has(slot.playerId));
            const name = esc(preset.name);
            if (lineup.length !== 11) return `<p>${name} · <span class="muted">${labels.incomplete}</span></p>`;
            return `<details class="youth-development-report"><summary>${name} <span class="muted">· ${labels.players}</span></summary>
              <ul>${lineup.map((slot: any) => `<li>${slot.position ? `${positionBadge(slot.position)} ` : ""}${playerLink(slot.playerId, byId.get(slot.playerId)!.display_name)}</li>`).join("")}</ul>
            </details>`;
        }).join("") || `<p class="muted">${labels.emptySheet}</p>`}
    </section>`).join("");
    return `<details class="card pad"><summary>${labels.title}</summary>
      <p class="muted">${labels.source} · ${dateText(tactics.source.observedCareerDate)}</p>
      <div class="grid two-col">${sheets}</div>
    </details>`;
}

function mountSquad(d: JsonRecord, financeState: SquadFinanceState) {
    const positions = [...new Set(d.players.map((p: any) => pos(p.primary_position)))].sort((a: any, b: any) => positionOrder(a) - positionOrder(b));
    const sorters: Record<string, (a: any, b: any) => number> = {
        number: (a: any, b: any) => (a.jersey_number || 999) - (b.jersey_number || 999),
        position: (a: any, b: any) => positionOrder(a.primary_position, a.raw?.primary_position_id || a.primary_position_id) - positionOrder(b.primary_position, b.raw?.primary_position_id || b.primary_position_id) || (b.overall || 0) - (a.overall || 0) || a.display_name.localeCompare(b.display_name, "en"),
        overall: (a: any, b: any) => (b.overall || 0) - (a.overall || 0),
        potential: (a: any, b: any) => (b.potential || 0) - (a.potential || 0),
        age: (a: any, b: any) => (a.age ?? 999) - (b.age ?? 999) || a.display_name.localeCompare(b.display_name, "en"),
        name: (a: any, b: any) => a.display_name.localeCompare(b.display_name, "en"),
    };
    content.innerHTML = `<div class="content-inner wide">${pageHead(tr("menuSquad"), "", `<button class="button primary" data-route="player-comparison" data-compare-position="${esc(state.squadPosition)}">${tr("menuComparePlayers")}</button>`)}
      ${renderSavedSquadLineup(d.players, d.snapshot?.career_date)}
      ${savedTacticsMarkup(d.saveTactics, d.players)}
      <div class="filter-row"><input class="filter-input" id="squadQuery" value="${esc(state.squadQuery)}" placeholder="Search players…"><select class="filter-select" id="squadPosition"><option value="all">All positions</option>${positions.map((p: any) => `<option ${p === state.squadPosition ? "selected" : ""}>${esc(p)}</option>`).join("")}</select><select class="filter-select" id="squadSort"><option value="number" ${state.squadSort === "number" ? "selected" : ""}>By shirt number</option><option value="position" ${state.squadSort === "position" ? "selected" : ""}>By position</option><option value="overall" ${state.squadSort === "overall" ? "selected" : ""}>By OVR</option><option value="potential" ${state.squadSort === "potential" ? "selected" : ""}>By POT</option><option value="age" ${state.squadSort === "age" ? "selected" : ""}>By age</option><option value="name" ${state.squadSort === "name" ? "selected" : ""}>By name</option></select></div>
      <div data-squad-finance-status class="data-note" aria-live="polite" hidden></div>
      <section class="card" data-squad-results></section>
    </div>`;
    const subtitle = $<HTMLElement>(".page-head-copy p", content);
    const status = $<HTMLElement>("[data-squad-finance-status]", content);
    const results = $<HTMLElement>("[data-squad-results]", content);
    const draw = () => {
        const comparison = $<HTMLButtonElement>('[data-route="player-comparison"]', content);
        if (comparison) comparison.dataset.comparePosition = state.squadPosition;

        const rows = d.players.filter((p: any) =>
            (state.squadPosition === "all" || pos(p.primary_position) === state.squadPosition)
            && (!state.squadQuery || p.display_name.toLowerCase().includes(state.squadQuery.toLowerCase()))
        );
        rows.sort(sorters[state.squadSort] || sorters.position);
        subtitle.textContent = `${num(rows.length)} of ${num(d.players.length)} players · ${d.team?.team_name || ""}`;
        status.hidden = financeState === "ready";
        status.innerHTML = financeState === "loading" ? "Calculating market values and wages…" :
            financeState === "failed" ? 'Market values and wages could not be loaded. <button class="button" data-squad-retry>Try again</button>' : "";
        const retry = status.querySelector<HTMLButtonElement>("[data-squad-retry]");
        if (retry) retry.onclick = () => navigate("squad", state.routeData, false);
        results.innerHTML = table([{ label: "#", cls: "center" }, { label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "POT", cls: "center" }, { label: "Est. value", cls: "num" }, { label: "Apps", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "Avg", cls: "num" }, { label: "Est. wage", cls: "num" }, { label: "Contract", cls: "center" }, { label: "Status" }], rows.map((p: any) => `<tr><td class="center"><b>${p.jersey_number ? num(p.jersey_number) : "–"}</b></td><td><div class="player-line">${playerPortrait(p.media, p.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(p.ea_player_id, p.display_name)}<small>${p.is_captain?"Captain · ":""}EA ID ${num(p.ea_player_id)}</small></div></div></td><td class="center" data-sort="${p.age ?? 999}">${p.age == null ? "–" : num(p.age)}</td><td class="center" data-sort="${positionOrder(p.primary_position, p.raw?.primary_position_id || p.primary_position_id)}">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td class="num" title="${financialHint(p.financial, "market")}">${money(p.market_value)}</td><td class="num">${num(p.appearances)}</td><td class="num">${num(p.goals)}</td><td class="num">${num(p.assists)}</td><td class="num">${ratingValue(p.average_rating, true)}</td><td class="num" title="${financialHint(p.financial, "wage")}">${money(p.weekly_wage)}</td><td class="center">${esc(p.contract_valid_until || "–")}</td><td>${p.injury ? statusBadge("Injured", "bad") : p.is_on_loan ? statusBadge("On loan") : statusBadge("Available", "good")}${p.is_captain?` ${statusBadge("Captain","blue")}`:""}</td></tr>`));
        applyIcons(content);
        bindContent();
    };
    const q = $<HTMLInputElement>("#squadQuery", content), pp = $<HTMLSelectElement>("#squadPosition", content), ss = $<HTMLSelectElement>("#squadSort", content);
    q.oninput = () => { state.squadQuery = q.value; draw(); };
    pp.onchange = () => { state.squadPosition = pp.value; draw(); };
    ss.onchange = () => { state.squadSort = ss.value; draw(); };
    draw();
    return (next: JsonRecord, nextFinanceState: SquadFinanceState) => {
        d = next;
        financeState = nextFinanceState;
        draw();
    };
}
