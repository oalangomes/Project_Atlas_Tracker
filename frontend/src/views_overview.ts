async function renderOverview(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/dashboard`), team = d.team || {}, snap = d.snapshot, league = d.leagueState || {}, strength = d.squadStrength || {};
    if (!isCurrent()) return;
    const matchShortcut = (label: string, fixture: any, empty: string) => `<section class="card pad home-match-shortcut">
        <h2>${esc(label)}</h2>${fixture ? `
            ${matchLink(fixture.fixture_id, `${fixture.home_team_name} ${fixtureScoreText(fixture, " × ", "×")} ${fixture.away_team_name}`)}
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

function renderSavedSquadLineup(players: SavedSquadPlayer[], snapshotDate: string | null,
                                presentation: {title?: string; note?: string} = {}): string {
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
        return `<section class="card pad saved-squad-lineup"><h2>${title}</h2><p class="muted">${labels.unavailable}</p>${note}</section>`;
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
      <summary>${title}${snapshotDate ? ` · ${dateText(snapshotDate)}` : ""}${partial ? ` <span class="muted">· ${labels.partial}</span>` : ""}</summary>
      <p class="muted">${labels.source}</p>
      ${note}
      <div class="grid saved-squad-groups">${groups.map(({label, count, items}) => `<section>
        <h3 class="card-title">${label} · ${num(count)}</h3>
        ${items.length ? `<ul>${items.join("")}</ul>` : `<p class="muted">${labels.empty}</p>`}
      </section>`).join("")}</div>
    </details>`;
}

type SavedSheetSlot = {playerId: number; group: "xi" | "bench" | "reserve" | "outside_xi"; position?: string | null};
type SavedTacticalSlot = {playerId: number | null; position: string | null; role?: string; focus?: string};
type SavedTacticalPreset = {
    name: string; formation?: string | null; buildUp?: string | null;
    lineHeight?: number | null; active?: boolean; players: SavedTacticalSlot[];
};
type SavedTeamSheet = {name: string; isDefault?: boolean | null; lineup?: SavedSheetSlot[]; presets: SavedTacticalPreset[]};
type SavedTactics = {
    source: {observedCareerDate: string};
    sheets: SavedTeamSheet[];
};

const savedTeamText: Record<string, [string, string, string]> = {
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

function savedTeamLabel(key?: string | null): string {
    const language = atlasLanguage();
    return (key && Object.hasOwn(savedTeamText, key) ? savedTeamText[key] : savedTeamText.unavailable)[
        language === "en-GB" ? 1 : language === "es-ES" ? 2 : 0
    ];
}

function savedTeamPlayer(playerId: number | null, names: Map<number, string>): string {
    if (playerId == null) return savedTeamLabel("unavailable");
    const name = names.get(playerId);
    return name ? playerLink(playerId, name) : `${savedTeamLabel("player")} #${num(playerId)}`;
}

function savedTeamSetupMarkup(tactics: SavedTactics | undefined, roster: SavedSquadPlayer[], snapshotDate: string | null): string {
    if (!tactics?.sheets?.length) {
        return renderSavedSquadLineup(roster, snapshotDate, {title: savedTeamLabel("setup"), note: savedTeamLabel("emptyTactics")});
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
          renderSavedSquadLineup(roster, snapshotDate, {title: savedTeamLabel("snapshotLineup")})}
    </details>`;
}

function savedTeamSheetMarkup(sheet: SavedTeamSheet, preset: SavedTacticalPreset | undefined, names: Map<number, string>): string {
    const starters = sheet.lineup?.filter(slot => slot.group === "xi") || [];
    const players = preset?.players || [];
    const sameXI = players.length === 11 && starters.length === 11 && players.every(slot =>
        slot.position && starters.some(starter => starter.playerId === slot.playerId && starter.position === slot.position)
    );
    const groups = (["xi", "bench", "reserve", "outside_xi"] as const).map(group => ({
        group,
        slots: sameXI && group === "xi" ? [] : sheet.lineup?.filter(slot => slot.group === group) || [],
    })).filter(({slots}) => slots.length);
    const slotsTitle = !sameXI ? "savedSlots" :
        groups.some(({group}) => group === "outside_xi") ? "outside_xi" : "substitutes";
    const slotsMarkup = groups.length ? `<div class="grid saved-squad-groups">${groups.map(({group, slots}) => `<section>
        <h3 class="card-title">${savedTeamLabel(group)} · ${num(slots.length)}</h3>
        <ul>${slots.map(slot => `<li>${slot.position ? positionBadge(slot.position) : ""}${savedTeamPlayer(slot.playerId, names)}</li>`).join("")}</ul>
      </section>`).join("")}</div>` : "";
    if (!preset) return `<p class="muted">${savedTeamLabel("emptySheet")}</p>${slotsMarkup}`;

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

function bindSavedTeamSetup(root: HTMLElement, tactics: SavedTactics, roster: SavedSquadPlayer[]) {
    const sheetSelect = $<HTMLSelectElement>("[data-saved-sheet]", root);
    const presetSelect = $<HTMLSelectElement>("[data-saved-preset]", root);
    const detail = $<HTMLElement>("[data-saved-team-detail]", root);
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
        presetSelect.innerHTML = sheet.presets.map((preset, index) =>
            `<option value="${index}">${esc(preset.name)}${preset === activePreset ? ` · ${savedTeamLabel("active")}` : ""}</option>`
        ).join("") || `<option>${savedTeamLabel("unavailable")}</option>`;
        presetSelect.disabled = !sheet.presets.length;
        if (!presetSelect.disabled) presetSelect.value = String(activePreset ? sheet.presets.indexOf(activePreset) : 0);
        drawPreset();
    };
    sheetSelect.onchange = drawSheet;
    presetSelect.onchange = drawPreset;
    sheetSelect.value = String(Math.max(0, tactics.sheets.findIndex(sheet => sheet.isDefault)));
    drawSheet();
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
      <div class="filter-row"><input class="filter-input" id="squadQuery" value="${esc(state.squadQuery)}" placeholder="Search players…"><select class="filter-select" id="squadPosition"><option value="all">All positions</option>${positions.map((p: any) => `<option ${p === state.squadPosition ? "selected" : ""}>${esc(p)}</option>`).join("")}</select><select class="filter-select" id="squadSort"><option value="number" ${state.squadSort === "number" ? "selected" : ""}>By shirt number</option><option value="position" ${state.squadSort === "position" ? "selected" : ""}>By position</option><option value="overall" ${state.squadSort === "overall" ? "selected" : ""}>By OVR</option><option value="potential" ${state.squadSort === "potential" ? "selected" : ""}>By POT</option><option value="age" ${state.squadSort === "age" ? "selected" : ""}>By age</option><option value="name" ${state.squadSort === "name" ? "selected" : ""}>By name</option></select></div>
      <div data-squad-finance-status class="data-note" aria-live="polite" hidden></div>
      <section class="card" data-squad-results></section>
      <div class="squad-saved-team">${savedTeamSetupMarkup(d.saveTactics, d.players, d.snapshot?.career_date)}</div>
    </div>`;
    const subtitle = $<HTMLElement>(".page-head-copy p", content);
    const status = $<HTMLElement>("[data-squad-finance-status]", content);
    const results = $<HTMLElement>("[data-squad-results]", content);
    const savedTeam = $<HTMLElement>("[data-saved-team]", content);
    if (savedTeam) bindSavedTeamSetup(savedTeam, d.saveTactics, d.players);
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
