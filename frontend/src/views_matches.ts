async function renderMatchCenter(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/matches`);
    if (!isCurrent()) return;
    const recent = d.completed.slice(-5).reverse(), upcoming = d.upcoming.slice(0, 5), form = d.completed.slice(-10).map((m: any) => resultCode(m.managed_team_result));
    const next = upcoming[0]; content.innerHTML = `<div class="content-inner">${pageHead(tr("menuMatches"), dateText(d.snapshot?.career_date), `<button class="button" data-route="schedule">${tr("navSchedule")}</button><button class="button" data-route="results">${tr("navResults")}</button>`)}<div class="grid metrics">${metric("Played", num(d.completed.length), "completed matches")}${metric("Open", num(d.upcoming.length), "upcoming matches", "blue")}${metric("Last 5", form.slice(-5).map(resultPill).join(" "), "across all competitions")}${metric("Last 10", form.map((c: any) => c).join(" · "), "Form sequence")}${metric("Competitions", num(d.competitions.length), "featuring your club", "green")}</div>${next ? `<section class="card fixture-hero"><div class="fixture-meta">NEXT MATCH · ${competitionLink(next.competition_object_id, next.competition_name)} · ${dateText(next.date)} ${esc(timeText(next.time))}</div><div class="fixture-scoreboard"><div class="fixture-club">${identityLogo(next.homeIdentity, next.home_team_name, "fixture-club-logo")}<h2>${clubLink(next.home_team_ea_id, next.home_team_name)}</h2></div><div class="fixture-score">VS<small>${matchLink(next.fixture_id, "Open match")}</small></div><div class="fixture-club">${identityLogo(next.awayIdentity, next.away_team_name, "fixture-club-logo")}<h2>${clubLink(next.away_team_ea_id, next.away_team_name)}</h2></div></div></section>` : ""}<div class="grid two-col" style="margin-top:14px"><section class="card"><header class="card-header"><h2>${tr("navResults")}</h2><button class="entity-link" data-route="results">All</button></header>${renderMatchRows(recent)}</section><section class="card"><header class="card-header"><h2>Upcoming matches</h2><button class="entity-link" data-route="schedule">All</button></header>${renderMatchRows(upcoming)}</section></div><section class="card" style="margin-top:14px"><header class="card-header"><h2>Competition status</h2></header><div class="card-body grid competition-grid">${d.competitions.map((c: any) => `<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity, c.competition_name, "competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>${num(c.completed)} of ${num(c.total)} completed</p></div></div></button>`).join("")}</div></section></div>`; }
async function renderMatchList(mode: any, isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/matches`);
    if (!isCurrent()) return;
    const source = mode === "results" ? d.completed.slice().reverse() : d.upcoming;
    const comps: JsonRecord[] = Array.from(new Map<number, JsonRecord>(d.competitions.map((c: JsonRecord) => [Number(c.competition_object_id), c] as [number, JsonRecord])).values());
    const rows = state.matchCompetition === "all" ? source : source.filter((m: any) => String(m.competition_object_id) === String(state.matchCompetition));
    const title = tr(mode === "results" ? "navResults" : "navSchedule");
    const subtitle = dateText(d.snapshot?.career_date);
    content.innerHTML = `<div class="content-inner wide">${pageHead(title, subtitle, `<button class="button" data-route="match-center">${tr("menuMatches")}</button>`)}
      <div class="filter-row"><select id="matchCompetition" class="filter-select"><option value="all">${tr("everyCompetition")}</option>${comps.map((c: any) => `<option value="${c.competition_object_id}" ${String(state.matchCompetition) === String(c.competition_object_id) ? "selected" : ""}>${esc(c.competition_name)}</option>`).join("")}</select><span class="chip">${num(rows.length)} matches</span></div>
      <section class="card">${table([
        { label: comparisonLabels().date }, { label: lineupLabels().competition }, { label: previewLabels().home }, { label: tr("navResults"), cls: "center" },
        { label: previewLabels().away }, { label: tr("fixtureStatus"), cls: "center" }, { label: "" }
      ], rows.map((m: any) => `<tr>
        <td data-sort="${esc(m.date || "")}">${dateText(m.date)} <span class="muted">${esc(timeText(m.time))}</span></td>
        <td><span class="inline-identity">${identityLogo(m.competitionIdentity, m.competition_name, "inline-logo")}${competitionLink(m.competition_object_id, m.competition_name)}</span></td>
        <td><span class="inline-identity">${identityLogo(m.homeIdentity, m.home_team_name, "table-club-logo")}${clubLink(m.home_team_ea_id, m.home_team_name)}</span></td>
        <td class="center"><b>${fixtureScoreText(m)}</b></td>
        <td><span class="inline-identity">${identityLogo(m.awayIdentity, m.away_team_name, "table-club-logo")}${clubLink(m.away_team_ea_id, m.away_team_name)}</span></td>
        <td class="center">${fixtureResult(m).completed ? resultPill(m.managed_team_result) : statusBadge(fixtureResult(m).pending ? matchHistoryLabels().scheduled : matchHistoryLabels().unavailable)}${m.detailedStatsAvailable ? `<small class="table-subline">${statusBadge("FC26 Detail","good")}</small>` : ""}</td>
        <td>${matchLink(m.fixture_id, tr("openFixture"))}</td>
      </tr>`))}</section></div>`;
    $("#matchCompetition", content).onchange = (e: any) => { state.matchCompetition = e.target.value; void render(false); };
}
const detailedStatLabels:Record<string,string>={
    goals_derived:"Goals",assists:"Assists",npk_expected_goals:"NPK-xG",expected_assists:"xA",shots:"Shots",shots_on_target:"Shots on target",shots_off_target_derived:"Off target",shots_blocked:"Blocked shots",key_passes:"Key passes",assists_from_shots:"Shot Assists",assists_from_dummy:"Dummy Assists",fk_goals:"Free-kick goals",pk_goals:"Penalty goals",offsides:"Offsides",offsides_caused:"Offsides caused",corners_won:"Corners won",
    passes:"Passes",passes_completed:"Completed passes",pass_accuracy_pct_derived:"Pass accuracy",passes_under_pressure:"Passes under pressure",passes_completed_under_pressure:"Completed passes under pressure",offside_passes:"Offside passes",passes_intercepted:"Passes intercepted",crosses_attempted:"Crosses",crosses_delivered:"Completed crosses",crosses_blocked:"Blocked crosses",cross_success_pct_derived:"Cross success",
    dribbles:"Dribbles",dribbles_completed:"Successful dribbles",dribbles_failed_derived:"Failed dribbles",dribble_success_pct_derived:"Dribble success",skillmove_beats:"Beaten with a skill move",nutmegs:"Nutmegs",knock_ons:"Knock-ons",beaten_by_opponent:"Beaten by opponent",beaten_in_defensive_third:"Beaten in defensive third",beaten_in_box:"Beaten in the box",tackled_by_opponent:"Tackled by opponent",beat_with_pass:"Beaten by a pass",
    tackles:"Tackles",tackles_won:"Tackles won",stand_tackles:"Standing tackles",stand_tackles_won:"Standing tackles won",stand_tackle_success_pct_derived:"Standing tackle success",slide_tackles:"Sliding tackles",slide_tackles_won:"Sliding tackles won",slide_tackle_success_pct_derived:"Sliding tackle success",interceptions:"Interceptions",blocks:"Blocks",clearances:"Clearances",possession_won:"Possession won",possession_lost:"Possession lost",
    opense_duels_attempted:"Attacking duels",offense_duels_won:"Attacking duels won",offense_duel_success_pct_derived:"Attacking duel success",defense_duels_attempted:"Defensive duels",defense_duels_won:"Defensive duels won",defense_duel_success_pct_derived:"Defensive duel success",aerial_duels_attempted:"Aerial duels",aerial_duels_won:"Aerial duels won",aerial_duel_success_pct_derived:"Aerial duel success",
    fouls_committed:"Fouls",fouls_won:"Fouls won",yellow_card_events:"Yellow cards",red_dismissals:"Red cards",penalties_committed:"Penalties conceded",penalties_won:"Penalties won",
    saves:"Saves",shots_against:"Shots faced",saving_shots_on_target:"Shots on target faced",save_success_pct_derived:"Save percentage",penalty_saves:"Penalty saves",shootout_saves:"Shoot-out saves",punches:"Punches",dives_at_feet:"Dives at feet",saving_crosses:"Crosses claimed",save_punch_to_clearance:"Punch to clearance",goals_conceded:"Goals conceded",penalty_goals_conceded:"Penalty goals conceded",shootout_goals_conceded:"Shootout goals conceded"
};
const detailedStatGroups:any[]=[
    {label:"Attack & chances",keys:["goals_derived","assists","npk_expected_goals","expected_assists","shots","shots_on_target","shots_off_target_derived","shots_blocked","key_passes","fk_goals","pk_goals","offsides","corners_won"]},
    {label:"Dribbling & possession",keys:["dribbles","dribbles_completed","dribble_success_pct_derived","skillmove_beats","nutmegs","possession_won","possession_lost","beaten_by_opponent","beat_with_pass"]},
    {label:"Defending",keys:["tackles","tackles_won","stand_tackles","stand_tackles_won","stand_tackle_success_pct_derived","slide_tackles","slide_tackles_won","slide_tackle_success_pct_derived","interceptions","blocks","clearances"]},
    {label:"Duels",keys:["offense_duels_attempted","offense_duels_won","offense_duel_success_pct_derived","defense_duels_attempted","defense_duels_won","defense_duel_success_pct_derived","aerial_duels_attempted","aerial_duels_won","aerial_duel_success_pct_derived"]},
    {label:"Discipline",keys:["fouls_committed","fouls_won","yellow_card_events","red_dismissals","penalties_committed","penalties_won"]},
    {label:"Goalkeeping",keys:["saves","shots_against","saving_shots_on_target","save_success_pct_derived","penalty_saves","shootout_saves","punches","dives_at_feet","saving_crosses","goals_conceded"]}
];
const detailedPassingKeys = ["passes", "passes_completed", "pass_accuracy_pct_derived", "passes_under_pressure",
    "passes_completed_under_pressure", "crosses_attempted", "crosses_delivered", "cross_success_pct_derived"];
const extraPlayerPassingKeys = ["through_passes_completed", "lobbed_through_passes_completed",
    "ground_passes_completed", "lobbed_passes_completed", "set_piece_passes_completed"] as const;
function detailedStatText(key:string,value:any):string {
    if(value==null||value==="") return "–";
    if(key.includes("pct")) return `${num(value,1)} %`;
    if(key==="npk_expected_goals"||key==="expected_assists") return num(value,2);
    return num(value,Number(value)%1?2:0);
}
function participationLabels() {
    const lexicon = {
        "pt-BR": {title:"Participação na partida", position:"Posição registrada", minutes:"Minutos internos", entry:"Minuto interno de entrada", paired:"Saída pareada por posição e minuto",
            roles:{starter_finished:"Titular, terminou a partida", starter_substituted:"Titular, saiu durante a partida", substitute_entered:"Reserva utilizado"}},
        "en-GB": {title:"Match participation", position:"Recorded position", minutes:"Internal minutes", entry:"Internal entry minute", paired:"Outgoing player matched by position and minute",
            roles:{starter_finished:"Starter, finished the match", starter_substituted:"Starter, substituted off", substitute_entered:"Substitute, played"}},
        "es-ES": {title:"Participación en el partido", position:"Posición registrada", minutes:"Minutos internos", entry:"Minuto interno de entrada", paired:"Salida emparejada por posición y minuto",
            roles:{starter_finished:"Titular, terminó el partido", starter_substituted:"Titular, fue sustituido", substitute_entered:"Suplente utilizado"}},
    };
    const language = atlasLanguage();
    return language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
}
function savedParticipationMarkup(participation: any, playerNames: Map<number, string>): string {
    if (!participation) return "";
    const labels = participationLabels();
    const role = labels.roles[participation.role as keyof typeof labels.roles];
    if (!role) return "";
    const rows = [[labels.minutes, num(participation.minutesPlayedInternal)]];
    if (participation.position) rows.unshift([labels.position, pos(participation.position)]);
    if (participation.entryMinuteInternal != null) rows.push([labels.entry, num(participation.entryMinuteInternal)]);
    const replaced = playerNames.get(participation.replacedPlayerEaId);
    if (replaced) rows.push([labels.paired, replaced]);
    return `<section class="detailed-stat-group" aria-label="${esc(labels.title)}"><h4>${esc(labels.title)}</h4><p>${esc(role)}</p>${rows.map(([label,value])=>`<div><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join("")}</section>`;
}
function detailedPlayerDrawer(p:any,analysis="",goalkeeperContext="",playerNames = new Map<number,string>()):string {
    const s=p.detailedStats||{};
    const hasDetailed = Object.keys(s).length > 0;
    const savedStats = p.saveShootingDefending;
    const extraPassing = p.savePasses || {};
    const passingLabels = matchPassingLabels();
    const extraPassingKeys = extraPlayerPassingKeys.filter(key => extraPassing[key] != null || s[key] != null);
    const participation = savedParticipationMarkup(p.saveParticipation,playerNames);
    if(!hasDetailed&&!extraPassingKeys.length&&!analysis&&!goalkeeperContext&&!participation&&!savedStats) return "";
    const context=[
      ["xG+xA /90",s.xg_plus_xa_per90==null?"–":num(s.xg_plus_xa_per90,2)],
      ["xG per shot",s.xg_per_shot==null?"–":num(s.xg_per_shot,3)],
      ["Passes under pressure",s.pressure_pass_accuracy_pct==null?"–":`${num(s.pressure_pass_accuracy_pct,1)} %`],
      ["Duels",s.combined_duel_success_pct==null?"–":`${num(s.combined_duel_success_pct,1)} %`],
      ["Possession balance",Number(s.possession_balance)>=0?`+${num(s.possession_balance)}`:num(s.possession_balance)]
    ];
    const summary = goalkeeperContext ? "Análise do goleiro e métricas" : extraPassingKeys.length && !hasDetailed && !analysis && !participation && !savedStats
        ? passingLabels.group : "Match profile & all metrics";
    const labels = {...detailedStatLabels, ...passingLabels.metrics};
    const groups = [...detailedStatGroups];
    groups.splice(1, 0, {label: passingLabels.group, keys: [...detailedPassingKeys, ...extraPassingKeys]});
    const stats = {...savedStats, ...s};
    for (const key of extraPassingKeys) stats[key] = s[key] ?? extraPassing[key];
    return `<details class="match-player-details" data-history-detail="appearance-${Number(p.player_ea_id)}"><summary>${esc(summary)}</summary>${goalkeeperContext}${hasDetailed&&!goalkeeperContext?`<div class="match-context-strip">${context.map((x:any)=>`<div><span>${esc(x[0])}</span><strong>${esc(x[1])}</strong></div>`).join("")}</div>`:""}<div class="detailed-stat-groups">${participation}${groups.map(g=>{const items=g.keys.filter((k:string)=>stats[k]!=null);return items.length?`<div class="detailed-stat-group"><h4>${esc(g.label)}</h4>${items.map((k:string)=>`<div><span>${esc(labels[k]||k)}</span><strong>${appearanceMetric(stats,k)}</strong></div>`).join("")}</div>`:"";}).join("")}</div>${analysis}</details>`;
}
function matchComparisonRow(label:string,left:any,right:any,format:(v:any)=>string=(v:any)=>num(v)):string {
    const home = Number(left), away = Number(right);
    const homeValue = Number.isFinite(home) ? home : 0, awayValue = Number.isFinite(away) ? away : 0;
    const max = Math.max(homeValue, awayValue, 0.0001);
    const barWidth = (value:number) => value > 0 ? Math.max(2, value / max * 100) : 0;
    const bars = `<div class="match-stat-bars"><i class="home" style="width:${barWidth(homeValue)}%"></i><i class="away" style="width:${barWidth(awayValue)}%"></i></div>`;
    return `<div class="match-stat-row"><strong class="left">${left == null ? "–" : format(homeValue)}</strong><div class="match-stat-label"><span>${esc(label)}</span>${bars}</div><strong>${right == null ? "–" : format(awayValue)}</strong></div>`;
}

function appearanceNumber(value: number | null | undefined): string {
    if (value == null || !Number.isFinite(value)) return "–";
    return new Intl.NumberFormat(atlasLanguage(), {maximumFractionDigits: 20}).format(value);
}

function isInferredMetric(stats: any, key: string): boolean {
    if (stats?.[key] == null || stats[key] === "") return false;
    if (key === "game_rating" && (stats.rating_is_inferred || stats.game_rating_inference?.estimated)) return true;
    return !!stats[key + "_inferred"] || (Array.isArray(stats.inferred_fields) && stats.inferred_fields.includes(key));
}
function inferredMetricBadge(stats: any, key: string): string {
    if (!isInferredMetric(stats, key)) return "";
    const lang = atlasLanguage();
    const label = lang === "pt-BR" ? "Inferido" : lang === "es-ES" ? "Estimado" : "Estimated";
    return " " + statusBadge(label, "warn");
}
function appearanceMetric(stats: any, key: string): string {
    return detailedStatText(key, stats[key]) + inferredMetricBadge(stats, key);
}
function appearanceXa(stats: any): string {
    return appearanceMetric(stats, "expected_assists");
}
function inferredRatingBadge(stats: any): string {
    if (!isInferredMetric(stats, "game_rating"))
        return "";
    const lang = atlasLanguage();
    return statusBadge(lang === "pt-BR" ? "Nota inferida" : lang === "es-ES" ? "Nota estimada" : "Estimated rating", "warn");
}
function appearanceValue(recorded: number | null | undefined, detailed: number | null | undefined, showSource = false): string {
    if (recorded == null || detailed == null || recorded === detailed) {
        const value = detailed ?? recorded;
        const formatted = appearanceNumber(value);
        if (!showSource || value == null) return formatted;
        const source = detailed != null ? "MatchStats" : tr("careerHistoryValue");
        return `<strong>${formatted}</strong><small class="table-subline">${esc(source)}</small>`;
    }
    return `<strong>${appearanceNumber(detailed)}</strong><small class="table-subline">MatchStats</small>
        <small class="table-subline">${esc(tr("careerHistoryValue"))} · ${appearanceNumber(recorded)}</small>`;
}

function matchPassingLabels(): {group: string; metrics: Record<string, string>} {
    const language = atlasLanguage();
    return language === "es-ES" ? {group: "Pases y creación", metrics: {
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
    }} : language === "en-GB" ? {group: "Passing & creation", metrics: {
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
    }} : {group: "Passes e criação", metrics: {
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
    }};
}

function matchSourceAudit(comparison: any, match: any, performances: any[],
                          kind: "passing" | "shootingDefending"): string {
    if (!comparison) return "";
    const lexicon = {
        "pt-BR": {metric:"Métrica", file:"Arquivo da carreira", players:"Comparação por jogador",
            passing:{title:"Comparação de fontes dos passes", labels:["Passes tentados","Passes completos","Precisão de passe","Passes interceptados","Impedimentos","Passes-chave","Cruzamentos tentados","Cruzamentos completos","Precisão dos cruzamentos","Total de enfiadas completas"]},
            shootingDefending:{title:"Comparação de finalizações e defesa", labels:["Finalizações","Finalizações no alvo","Finalizações para fora","Finalizações bloqueadas","Bloqueios defensivos","Cortes","Duelos aéreos disputados","Duelos aéreos ganhos","Defesas do goleiro"]}},
        "es-ES": {metric:"Métrica", file:"Archivo de la carrera", players:"Comparación por jugador",
            passing:{title:"Comparación de fuentes de pases", labels:["Pases intentados","Pases completados","Precisión de pase","Pases interceptados","Fueras de juego","Pases clave","Centros intentados","Centros completados","Precisión de centros","Total de pases filtrados completados"]},
            shootingDefending:{title:"Comparación de remates y defensa", labels:["Remates","Remates a puerta","Remates fuera","Remates bloqueados","Bloqueos defensivos","Despejes","Duelos aéreos disputados","Duelos aéreos ganados","Paradas"]}},
        "en-GB": {metric:"Metric", file:"Career file", players:"Player comparison",
            passing:{title:"Passing source comparison", labels:["Pass attempts","Completed passes","Pass accuracy","Passes intercepted","Offsides","Key passes","Cross attempts","Completed crosses","Cross accuracy","Total completed through passes"]},
            shootingDefending:{title:"Shooting and defending comparison", labels:["Shots","Shots on target","Shots off target","Blocked shots","Defensive blocks","Clearances","Aerial duels contested","Aerial duels won","Goalkeeper saves"]}},
    };
    const language = atlasLanguage();
    const words = language === "en-GB" || language === "es-ES" ? lexicon[language] : lexicon["pt-BR"];
    const {title, labels} = words[kind];
    const keys = kind === "passing"
        ? ["passes","passes_completed","pass_accuracy_pct_derived","passes_intercepted","offsides","key_passes",
           "crosses_attempted","crosses_delivered","cross_success_pct_derived","tracker_completed_through_passes_including_lobbed"]
        : ["shots","shots_on_target","shots_off_target_derived","shots_blocked","blocks","clearances",
           "aerial_duels_attempted","aerial_duels_won","saves"];
    const values = (stats: any) => {
        const rows = keys.flatMap((key, index) => {
            const pair = stats?.[key];
            return pair ? [`<tr><th scope="row">${esc(labels[index])}</th><td class="num">${detailedStatText(key,pair.careerFile)}</td><td class="num">${detailedStatText(key,pair.liveEditor)}</td></tr>`] : [];
        });
        return rows.length ? table([{label:words.metric,sortable:false},{label:words.file,cls:"num",sortable:false},{label:"Live Editor",cls:"num",sortable:false}],rows) : "";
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

function goalkeeperPlayerContext(side:any,keeper:any,interpretationLimit:string):string {
    const reasons:Record<string,string>={multiple_goalkeepers:"Mais de um goleiro atuou; os dados coletivos não podem ser atribuídos individualmente.",uncertain_minutes:"Minutos dos goleiros incompletos.",no_goalkeeper:"Goleiro não identificado.",missing_save_rate_input:"Faltam defesas, gols sofridos ou chutes no alvo.",team_saves_mismatch:"Defesas individuais diferem do total da equipe.",goal_concession_mismatch:"Gols sofridos pelo jogador e pela equipe diferem.",shots_on_target_mismatch:"Defesas mais gols sofridos não correspondem aos chutes no alvo.",no_shots_on_target:"O adversário não finalizou no alvo.",missing_goal_concession_pair:"Falta o número de gols sofridos pelo jogador ou pela equipe.",missing_total_opponent_xg:"xG total do adversário indisponível."};
    const values=side.metrics||{};
    const show=(value:any,precision=1)=>value==null?"–":num(value,precision);
    const row=(label:string,value:string)=>`<div><span>${label}</span><strong>${value}</strong></div>`;
    const limits=[side.saveRateReason,side.goalsPreventedReason].filter(Boolean).filter((reason:string,index:number,items:string[])=>items.indexOf(reason)===index).map((reason:string)=>reasons[reason]||reason);
    return `<section class="goalkeeper-player-context" aria-label="Análise do goleiro">
      <div class="goalkeeper-player-context-head"><h4>Análise do goleiro</h4><span>${keeper.minutes==null?"Minutos N/D":`${show(keeper.minutes,0)} min`} · ${keeper.saves==null?"Defesas N/D":`${show(keeper.saves,0)} defesas`} · ${keeper.goalsConceded==null?"Gols sofridos N/D":`${show(keeper.goalsConceded,0)} gols sofridos`}</span></div>
      <div class="goalkeeper-player-key">
        <div><span>Taxa de defesa</span><strong>${values.saveRatePct==null?"–":`${show(values.saveRatePct)} %`}</strong><small>Defesas ÷ finalizações no alvo do adversário</small></div>
        <div><span>xGA − gols sofridos</span><strong>${show(values.goalsPrevented,2)}</strong><small>Contexto das chances; não mede mérito individual</small></div>
      </div>
      <div class="goalkeeper-player-support">${row("Finalizações no alvo do adversário",show(values.opponentShotsOnTarget,0))}${row("Defesas / 90",show(values.savesPer90,2))}${row("Gols sofridos / 90",show(values.goalsConcededPer90,2))}${row("xG do adversário",show(values.opponentXg,2))}${row("xGA − gols sofridos / 90",show(values.goalsPreventedPer90,2))}</div>
      ${limits.length?`<p class="goalkeeper-player-limit">${esc(limits.join(" "))}</p>`:""}
      <p class="goalkeeper-player-source">Fonte: atuação do goleiro e estatísticas coletivas FC26. ${esc(interpretationLimit||"")}</p>
    </section>`;
}

function matchHistoryLabels() {
    const labels = {
        "pt-BR": {preview:"Pré-jogo", scheduled:"Agendado", center:"Central de partidas", meetings:"Confrontos anteriores", recent:"Últimos jogos", through:"Corte da carreira", noMeeting:"Nenhum confronto anterior registrado neste calendário.", noRecent:"Sem resultados anteriores neste corte.", penalties:"pênaltis", participation:"Participação no arquivo da carreira", recorded:"Registrada", unavailable:"Sem registro"},
        "en-GB": {preview:"Match preview", scheduled:"Scheduled", center:"Match centre", meetings:"Previous meetings", recent:"Recent results", through:"Career data as of", noMeeting:"No previous meeting recorded in this calendar.", noRecent:"No earlier results at this cutoff.", penalties:"penalties", participation:"Career file participation", recorded:"Recorded", unavailable:"No record"},
        "es-ES": {preview:"Previa del partido", scheduled:"Programado", center:"Central de partidos", meetings:"Enfrentamientos anteriores", recent:"Últimos partidos", through:"Fecha de la carrera", noMeeting:"Ningún enfrentamiento anterior registrado en este calendario.", noRecent:"Sin resultados anteriores en este corte.", penalties:"penaltis", participation:"Participación en el archivo de la carrera", recorded:"Registrada", unavailable:"Sin registro"},
    };
    return labels[atlasLanguage() as keyof typeof labels] || labels["pt-BR"];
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
    return translations[atlasLanguage() as keyof typeof translations] || translations["pt-BR"];
}

function suggestedLineupMarkup(lineup: any, context: any, ai = false): string {
    const labels = lineupLabels();
    const label = (key: keyof ReturnType<typeof lineupLabels>) => labels[key] || labels.missing;
    const matches = context?.recent_team_game_count || 0;
    return `<section class="lineup-suggestion"><h3 class="card-title">${ai ? labels.ai : labels.atlas}</h3>
      ${lineup ? `<p><strong>${esc(lineup.shape)} · ${esc(label(lineup.approach))}</strong>${lineup.factor ? ` · ${esc(label(lineup.factor))}` : ""}</p>
        ${lineup.factor === "final_priority" && !lineup.rotation_changes?.length ? `<p class="data-note">${esc(labels.unchangedXI)}</p>` : ""}
        ${table([
            {label: labels.slot}, {label: labels.player}, {label: labels.saved}, {label: `${labels.minutes} · ${num(matches)} ${labels.games}`},
            {label: labels.rating}, {label: labels.reason},
        ], lineup.players.map((p: any) => {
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
            context:"Contexto da partida", preparation:"Preparar o XI", form:"Forma recente", schedule:"Calendário", venue:"Estádio",
            home:"Mandante", away:"Visitante", standings:"Classificação de liga", calendarOrder:"º jogo de liga no calendário",
            previous:"Jogo anterior", following:"Jogo seguinte", days:"dias", points:"pts", overall:"GER médio do elenco",
            scheduled:"Agendado", completed:"Concluído",
            dataThrough:"Classificação em", noRank:"Tabela sem cobertura suficiente", noPhase:"Rodada ou fase sem registro",
            noRivalry:"Rivalidade sem registro", recentSample:"resultados no Atlas", pastPending:"Resultado indisponível no corte",
            decision:"Orientação para a escalação",
            overallGap:"Diferença de GER médio", sameOverall:"Mesmo GER médio", lowForm:"Amostra insuficiente para comparar a forma",
            formPoints:"pontos de forma", beforeLeague:"antes do jogo de liga", afterLeague:"depois do jogo de liga",
            venueUnknown:"Estádio de referência do mandante", results:"Histórico de resultados",
        },
        "en-GB": {
            context:"Match context", preparation:"Plan the XI", form:"Recent form", schedule:"Calendar", venue:"Stadium",
            home:"Home", away:"Away", standings:"League standings", calendarOrder:" in league calendar order",
            previous:"Previous match", following:"Following match", days:"days", points:"pts", overall:"Average squad OVR",
            scheduled:"Scheduled", completed:"Completed",
            dataThrough:"Standings as of", noRank:"Insufficient league coverage", noPhase:"Round or stage unavailable",
            noRivalry:"Rivalry unavailable", recentSample:"results in Atlas", pastPending:"Result unavailable at this cutoff",
            decision:"Line-up approach",
            overallGap:"Average OVR difference", sameOverall:"Same average OVR", lowForm:"Too few results to compare form",
            formPoints:"form points", beforeLeague:"before the league match", afterLeague:"after the league match",
            venueUnknown:"Home club's reference stadium", results:"Result history",
        },
        "es-ES": {
            context:"Contexto del partido", preparation:"Preparar el once", form:"Forma reciente", schedule:"Calendario", venue:"Estadio",
            home:"Local", away:"Visitante", standings:"Clasificación de liga", calendarOrder:".º partido de liga en el calendario",
            previous:"Partido anterior", following:"Partido siguiente", days:"días", points:"pts", overall:"GRL medio de la plantilla",
            scheduled:"Programado", completed:"Finalizado",
            dataThrough:"Clasificación a", noRank:"Cobertura de liga insuficiente", noPhase:"Jornada o fase sin registro",
            noRivalry:"Rivalidad sin registro", recentSample:"resultados en Atlas", pastPending:"Resultado no disponible en este corte",
            decision:"Criterio para la alineación",
            overallGap:"Diferencia de GRL medio", sameOverall:"Mismo GRL medio", lowForm:"Muestra insuficiente para comparar la forma",
            formPoints:"puntos de forma", beforeLeague:"antes del partido de liga", afterLeague:"después del partido de liga",
            venueUnknown:"Estadio de referencia del club local", results:"Historial de resultados",
        },
    };
    return translations[atlasLanguage() as keyof typeof translations] || translations["pt-BR"];
}

interface PreviewResult {
    fixture_id: number;
    date: string;
    competition_name: string;
    home_team_ea_id: number;
    away_team_ea_id: number;
    home_team_name: string;
    away_team_name: string;
    home_score: number;
    away_score: number;
    home_penalties: number | null;
    away_penalties: number | null;
    outcome?: -1 | 0 | 1;
}

function previewMatchContext(d: any, snapshotId: number, ownName: string, rivalName: string): string {
    const words = previewLabels(), labels = lineupLabels();
    const context = d.preMatch?.selectionContext;
    const fixtureInfo = (row: any, title: string, gap: number | null) => row ? `<div class="preview-calendar-row">
        <span>${esc(title)}${gap == null ? "" : ` · ${num(gap)} ${words.days}`}</span>
        ${matchLink(row.fixture_id, `${row.home_team_name} × ${row.away_team_name}`, snapshotId)}
        <small>${dateText(row.date)} · ${esc(row.competition_name || "–")}${row.phase ? ` · ${esc(row.phase)}` : ""}${row.is_completed === 1 ? ` · ${esc(words.completed)}` : row.is_completed === 0 ? ` · ${esc(row.date < d.snapshot?.career_date ? words.pastPending : words.scheduled)}` : ""}</small>
    </div>` : "";
    const team = (name: string, league: string, table: any, overall: number | null) => `<div class="preview-standing">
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
                    <b>${esc(labels[(final ? "final_priority" : recommendation.approach) as keyof typeof labels])}</b>
                    ${[finalText || labels[recommendation.factor as keyof typeof labels], overallText, formText].filter(Boolean)
                        .map(reason => `<small>${esc(reason)}</small>`).join("")}</div>` : ""}
            </div>
            ${context ? `<div class="preview-context-block"><h3>${words.standings}</h3><div class="preview-standings">
                ${team(ownName, context.own_league, context.own_table, context.own_squad_overall)}
                ${team(rivalName, context.opponent_league, context.opponent_table, context.opponent_squad_overall)}
            </div></div>` : ""}
            ${previous || following ? `<div class="preview-context-block"><h3>${words.schedule}</h3>${previous}${following}</div>` : ""}
        </div></section>`;
}

function previewResults(rows: PreviewResult[], snapshotId: number, perspective?: number): string {
    const words = previewLabels(), labels = matchHistoryLabels();
    if (!rows.length) return `<p class="muted preview-empty">${perspective == null ? labels.noMeeting : labels.noRecent}</p>`;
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

function matchStadiumMarkup(d: any): string {
    const stadium = d.stadium;
    return stadium ? `<section class="card stadium-match-card"><header class="card-header"><div><h2>${esc(stadium.name || "Stadium")}</h2><p>${d.stadiumSource === "fixture" ? "Stadium exported for this match" : "Home stadium fallback — the actual venue may differ for neutral finals"}</p></div><div class="row-actions">${statusBadge(stadium.stadiumTypeLabel || "Unknown type", stadium.stadiumType === "authentic" ? "good" : stadium.stadiumType === "generic" ? "blue" : "")}${statusBadge(d.stadiumSource === "fixture" ? "Fixture data" : "Fallback", d.stadiumSource === "fixture" ? "good" : "")}</div></header><div class="stadium-gallery">${(stadium.variants || []).length ? (stadium.variants || []).map((variant: any, index: any) => `<figure class="stadium-variant ${index === 0 ? "primary" : ""}">${mediaImg(variant, stadium.name, "stadium-match-image", false)}<figcaption>Variant ${esc(variant.variant || index + 1)}</figcaption></figure>`).join("") : `<div class="card-body muted">A stadium is assigned, but no image has been imported yet.</div>`}</div></section>` : "";
}

function renderMatchPreview(d: any, snapshotId: number): string {
    const labels = matchHistoryLabels(), words = previewLabels(), m = d.match, history = d.preMatch || {};
    const isHome = !history.savedSquad || Number(m.home_team_ea_id) === Number(d.snapshot?.managed_team_ea_id);
    const ownName = isHome ? m.home_team_name : m.away_team_name;
    const rivalName = isHome ? m.away_team_name : m.home_team_name;
    const ownId = Number(isHome ? m.home_team_ea_id : m.away_team_ea_id);
    const rivalId = Number(isHome ? m.away_team_ea_id : m.home_team_ea_id);
    const cutoff = d.snapshot?.career_date;
    const kickoff = [m.date && dateText(m.date), timeText(m.time)].filter(Boolean).join(" · ");
    const status = cutoff && m.date && m.date < cutoff ? words.pastPending : labels.scheduled;
    const team = (side: "home" | "away", identity: any) => `<div class="preview-club">
        ${identityLogo(identity, m[`${side}_team_name`], "fixture-club-logo")}
        <div><small>${words[side]}</small><h2>${clubLink(m[`${side}_team_ea_id`], m[`${side}_team_name`])}</h2></div>
    </div>`;
    const form = (name: string, id: number, rows: PreviewResult[]) => `<section class="preview-form-team"><h3>${esc(name)}</h3>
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

function participationCoverageMarkup(teamId: number | null | undefined, match: any, matchStatsPlayers: any[] = []): string {
    const labels = matchHistoryLabels();
    const coverageLabels = {
        "pt-BR": {matchStats: "Participação no MatchStats", unverified: "Sem participação validada para esta partida"},
        "en-GB": {matchStats: "MatchStats participation", unverified: "No verified participation for this match"},
        "es-ES": {matchStats: "Participación en MatchStats", unverified: "Sin participación verificada para este partido"},
    };
    const coverage = coverageLabels[atlasLanguage() as keyof typeof coverageLabels] || coverageLabels["pt-BR"];
    const sides = [
        {id: match.home_team_ea_id, name: match.home_team_name},
        {id: match.away_team_ea_id, name: match.away_team_name},
    ];
    const savedSide = sides.find(side => teamId != null && side.id === teamId);
    const savedCoverage = savedSide ? `${savedSide.name || "–"} (${labels.recorded})` : coverage.unverified;
    const matchStatsCoverage = sides.flatMap(side => {
        const appeared = new Set(matchStatsPlayers.filter(player =>
            side.id != null && player.teamEaId === side.id && player.playerEaId > 0 && player.stats?.minutes_played > 0
        ).map(player => player.playerEaId));
        return appeared.size ? [`${esc(side.name || "–")} (${num(appeared.size)})`] : [];
    });
    return `<div class="data-note" data-match-participation-sources>
        ${matchStatsCoverage.length ? `<div><strong>${esc(coverage.matchStats)}</strong> · ${matchStatsCoverage.join(" · ")}</div>` : ""}
        <div><strong>${esc(labels.participation)}</strong> · ${esc(savedCoverage)}</div>
    </div>`;
}

function followAutomaticMatchReport(section: HTMLElement, careerId: number, fixtureId: number,
                                    snapshotId: number, isCurrent: () => boolean): void {
    const note = $<HTMLElement>("[data-automatic-match-status]", section);
    const output = $<HTMLElement>("[data-commission-report-output]", section);
    const button = $<HTMLButtonElement>("[data-commission-report]", section);
    if (!note || !output || !button) return;
    const labels = {
        "pt-BR": {wait: "Aguardando o MatchStats", pending: "Análise automática em andamento",
            update: "Atualizando a análise com o MatchStats", limited: "Análise inicial com os dados disponíveis",
            failed: "A geração automática falhou. Você pode solicitar a análise novamente.", paused: "Análise automática pausada"},
        "en-GB": {wait: "Waiting for MatchStats", pending: "Automatic analysis in progress",
            update: "Updating the analysis with MatchStats", limited: "Initial analysis using available data",
            failed: "Automatic analysis failed. You can request a new analysis.", paused: "Automatic analysis paused"},
        "es-ES": {wait: "Esperando MatchStats", pending: "Análisis automático en curso",
            update: "Actualizando el análisis con MatchStats", limited: "Análisis inicial con los datos disponibles",
            failed: "El análisis automático falló. Puedes solicitar un nuevo análisis.", paused: "Análisis automático en pausa"},
    };
    const words = labels[atlasLanguage() as keyof typeof labels] ?? labels["pt-BR"];
    let revision = "";
    const visible = () => section.isConnected && isCurrent();
    const schedule = () => setTimeout(() => void poll(), 5000);
    const poll = async () => {
        if (!visible()) return;
        if (document.hidden || button.disabled) { schedule(); return; }
        try {
            const query = new URLSearchParams({snapshot_id: String(snapshotId), known: revision});
            const status = await api(`/api/careers/${careerId}/commission/automatic-matches/${fixtureId}?${query}`);
            if (!visible()) return;
            if (status.result && !button.disabled) {
                output.innerHTML = commissionReportMarkup(status.result, Number(status.snapshot_id));
                bindPlayerAndMatchLinks(output);
                revision = status.revision;
            }
            const messages: Record<string, string> = {
                waiting_matchstats: words.wait, queued: revision ? words.update : words.pending,
                running: revision ? words.update : words.pending,
                ready: revision && !status.complete ? words.limited : "", historical: revision ? words.limited : "",
                failed: words.failed, paused: words.paused,
            };
            note.textContent = messages[status.state] || "";
            note.hidden = !note.textContent;
            if (!["waiting_matchstats", "queued", "running"].includes(status.state)) return;
        } catch {
            // The manual control stays available while the next status check retries.
        }
        schedule();
    };
    void poll();
}

async function renderMatch(isCurrent: () => boolean) {
    const {routeData} = state;
    // Rotation can include an earlier season whose fixtures are absent from this snapshot's calendar.
    const cutoff = currentSnapshot();
    const observation = routeData.cutoffSnapshotId === state.snapshotId && cutoff
        ? state.snapshots.find(item => Number(item.id) === routeData.observationSnapshotId && item.import_sequence <= cutoff.import_sequence)
        : undefined;
    const snapshotId = observation ? Number(observation.id) : state.snapshotId;
    const d = await api(`/api/snapshots/${snapshotId}/matches/${Number(routeData.id)}`), m = d.match;
    if (!isCurrent()) return;
    if (!fixtureResult(m).completed && !fixtureResult(m).pending) {
        content.innerHTML = `<div class="content-inner">${pageHead(`${m.home_team_name || "–"} × ${m.away_team_name || "–"}`, dateText(m.date))}${emptyState(tr("fixtureStatus"), matchHistoryLabels().unavailable, `<button class="button" data-route="match-center">${matchHistoryLabels().center}</button>`)}</div>`;
        return;
    }
    if (!fixtureResult(m).completed) {
        content.innerHTML = renderMatchPreview(d, Number(snapshotId));
        return;
    }
    const detailed=d.detailedStats||{}, hasDetailed=!!detailed.available;
    const partialRecovery=!!detailed.partialRecovery||detailed.status==="partial_save_recovery";
    const recoveryLabel=atlasLanguage()==="pt-BR"?"Recuperação parcial":atlasLanguage()==="es-ES"?"Recuperación parcial":"Partial recovery";
    const recoveryNote=atlasLanguage()==="pt-BR"
        ?"Dados recuperados do arquivo da carreira. Os acumulados de MatchStats usam partidas com export completo."
        :atlasLanguage()==="es-ES"
            ?"Datos recuperados del archivo de la carrera. Los acumulados de MatchStats usan partidos con exportación completa."
            :"Data recovered from the career file. MatchStats aggregates use matches with a complete export.";
    const stadiumSection = matchStadiumMarkup(d);
    const hero = `<section class="card fixture-hero" id="p0-match-result"><div class="fixture-meta"><span class="inline-identity">${identityLogo(d.competitionIdentity,m.competition_name,"inline-logo")}${competitionLink(m.competition_object_id,m.competition_name)}</span> · ${fixtureResult(m).completed?"COMPLETED":matchHistoryLabels().scheduled}${partialRecovery?` · ${statusBadge(recoveryLabel,"warn")}`:""}</div><div class="fixture-scoreboard"><div class="fixture-club">${identityLogo(d.homeIdentity,m.home_team_name,"fixture-club-logo")}<h2>${clubLink(m.home_team_ea_id,m.home_team_name)}</h2></div><div class="fixture-score">${fixtureScoreText(m, " : ", "VS")}<small>${m.home_penalties!=null||m.away_penalties!=null?`Penalty shoot-out ${num(fixtureScoreValue(m.home_penalties))}:${num(fixtureScoreValue(m.away_penalties))}`:esc(m.managed_team_result||"")}</small></div><div class="fixture-club">${identityLogo(d.awayIdentity,m.away_team_name,"fixture-club-logo")}<h2>${clubLink(m.away_team_ea_id,m.away_team_name)}</h2></div></div></section>`;
    const teamById=new Map<number,any>((detailed.teams||[]).map((t:any)=>[Number(t.teamEaId),t] as [number,any]));
    const savedTeamStats = d.saveShootingDefendingFallback;
    const homeStats=teamById.get(Number(m.home_team_ea_id))?.stats||savedTeamStats?.home||{};
    const awayStats=teamById.get(Number(m.away_team_ea_id))?.stats||savedTeamStats?.away||{};
    const savedStatsLabels = atlasLanguage() === "en-GB" ? {file:"Career file",note:"Shooting and defending from the career file",blocks:"Defensive blocks",clearances:"Clearances"}
        : atlasLanguage() === "es-ES" ? {file:"Archivo de la carrera",note:"Remates y defensa del archivo de la carrera",blocks:"Bloqueos defensivos",clearances:"Despejes"}
        : {file:"Arquivo da carreira",note:"Finalizações e defesa do arquivo da carreira",blocks:"Bloqueios defensivos",clearances:"Cortes"};
    const savePossession = d.savePossession;
    const possessionLabel = atlasLanguage() === "pt-BR" ? "Posse de bola" : atlasLanguage() === "es-ES" ? "Posesión del balón" : "Ball possession";
    const extraTeamPassing = d.savePasses;
    const statComparisons:[string,any,any,(v:any)=>string][]=[];
    statComparisons.push([`${possessionLabel} · ${savedStatsLabels.file}`,savePossession?.homePct,savePossession?.awayPct,(v:any)=>`${num(v)}%`]);
    statComparisons.push([partialRecovery?"xG (MXIF)":"Team-xG",partialRecovery?homeStats.xg:homeStats.expected_goals_derived,partialRecovery?awayStats.xg:awayStats.expected_goals_derived,(v:any)=>num(v,2)]);
    if(!partialRecovery){
        statComparisons.push(["NPK-xG",homeStats.npk_expected_goals,awayStats.npk_expected_goals,(v:any)=>num(v,2)]);
        statComparisons.push(["NPK-xG per shot",homeStats.xg_per_shot,awayStats.xg_per_shot,(v:any)=>num(v,3)]);
        statComparisons.push(["xA",homeStats.expected_assists,awayStats.expected_assists,(v:any)=>num(v,2)]);
    }
    if (partialRecovery) {
        for (const key of ["offsides", "offsides_caused", "beaten_by_opponent", "tackles_won", "shots_against"]) {
            statComparisons.push([detailedStatLabels[key], homeStats[key], awayStats[key], (v:any)=>num(v)]);
        }
    }
    statComparisons.push(["Shots",homeStats.shots,awayStats.shots,(v:any)=>num(v)]);
    statComparisons.push(["On target",homeStats.shots_on_target,awayStats.shots_on_target,(v:any)=>num(v)]);
    statComparisons.push(["Passes",homeStats.passes,awayStats.passes,(v:any)=>num(v)]);
    statComparisons.push(["Pass accuracy",homeStats.pass_accuracy_pct_derived,awayStats.pass_accuracy_pct_derived,(v:any)=>`${num(v,1)} %`]);
    statComparisons.push(["Passes under pressure",homeStats.pressure_pass_accuracy_pct,awayStats.pressure_pass_accuracy_pct,(v:any)=>`${num(v,1)} %`]);
    statComparisons.push(["Key passes",homeStats.key_passes,awayStats.key_passes,(v:any)=>num(v)]);
    if (extraTeamPassing) {
        for (const [key, label] of Object.entries(matchPassingLabels().metrics)) {
            statComparisons.push([label, extraTeamPassing.home[key], extraTeamPassing.away[key], (value:any)=>detailedStatText(key,value)]);
        }
    }
    statComparisons.push(["Dribbles completed",homeStats.dribbles_completed,awayStats.dribbles_completed,(v:any)=>num(v)]);
    statComparisons.push(["Possession won",homeStats.possession_won,awayStats.possession_won,(v:any)=>num(v)]);
    statComparisons.push(["Possession lost",homeStats.possession_lost,awayStats.possession_lost,(v:any)=>num(v)]);
    statComparisons.push(["Interceptions",homeStats.interceptions,awayStats.interceptions,(v:any)=>num(v)]);
    statComparisons.push(["Tackles",homeStats.tackles,awayStats.tackles,(v:any)=>num(v)]);
    statComparisons.push(["Defensive duel success",homeStats.defense_duel_success_pct_derived,awayStats.defense_duel_success_pct_derived,(v:any)=>`${num(v,1)} %`]);
    statComparisons.push(["Aerial duels won",homeStats.aerial_duels_won,awayStats.aerial_duels_won,(v:any)=>num(v)]);
    if (savedTeamStats) {
        statComparisons.push([savedStatsLabels.blocks,homeStats.blocks,awayStats.blocks,(v:any)=>num(v)]);
        statComparisons.push([savedStatsLabels.clearances,homeStats.clearances,awayStats.clearances,(v:any)=>num(v)]);
    }
    statComparisons.push(["Fouls",homeStats.fouls_committed,awayStats.fouls_committed,(v:any)=>num(v)]);
    const comparisonRows=statComparisons.filter(([,left,right])=>left!=null||right!=null).map(([label,left,right,format])=>matchComparisonRow(label,left,right,format));
    const comparisonNote=partialRecovery?recoveryNote:hasDetailed
        ?"Direct FC26 match data · team xG augments the direct NPK-xG base only when penalty context is reliable"
        :savedTeamStats?savedStatsLabels.note:"";
    const comparison=hasDetailed||comparisonRows.length?`<section class="card match-comparison-card"><header class="card-header"><div><h2>Match statistics</h2>${comparisonNote?`<p>${esc(comparisonNote)}</p>`:""}</div></header><div class="match-comparison-head"><span>${esc(m.home_team_name)}</span><b>Comparison</b><span>${esc(m.away_team_name)}</span></div><div class="match-stat-comparison">${comparisonRows.join("")||'<p class="muted">No comparable team metrics were exported for this match.</p>'}</div><div class="data-note">${esc(detailed.xgNote||"")} ${esc(detailed.eventTimingNote||"")}</div></section>`:"";
    const eventNames=new Map<number,string>(d.performances.map((p:any)=>[Number(p.player_ea_id),p.display_name]));
    const teamByIndex=new Map<number,any>((detailed.teams||[]).map((t:any)=>[Number(t.teamIndex),t] as [number,any]));
    const eventTeamName=(idx:any)=>{const team=teamByIndex.get(Number(idx)),id=Number(team?.teamEaId);return id===Number(m.home_team_ea_id)?m.home_team_name:id===Number(m.away_team_ea_id)?m.away_team_name:`Team ${num(Number(idx)+1)}`;};
    const events=hasDetailed?`<section class="card"><header class="card-header"><div><h2>Event overview</h2><p>Exported events — no inferred chronology or match minute</p></div></header><div class="match-event-grid">${(detailed.events||[]).length?(detailed.events||[]).map((e:any)=>`<div class="match-event ${esc(e.type)}"><span class="event-icon">${e.type==="yellow_card"?"▰":e.type==="red_card"?"■":e.type==="motm"?"★":e.type==="goal"||e.type==="penalty_goal"?"●":"•"}</span><div><strong>${esc(eventNames.get(Number(e.playerEaId))||e.displayName||`Player ${e.playerEaId}`)}</strong><small>${esc(e.label)}${Number(e.count)>1?` ×${num(e.count)}`:""}</small></div><span>${esc(eventTeamName(e.teamIndex))}</span></div>`).join(""):`<div class="card-body muted">No exported events for this match.</div>`}</div><div class="data-note">${esc(detailed.eventTimingNote||"")}</div></section>`:"";
    const ownGoalkeeperSide=(detailed.goalkeeperEvidence?.sides||[]).find((side:any)=>Number(side.teamEaId)===Number(d.snapshot?.managed_team_ea_id));
    const goalkeeperContextFor=(p:any)=>{
        if(Number(p.match_team_ea_id)!==Number(d.snapshot?.managed_team_ea_id))return "";
        const keeper=ownGoalkeeperSide?.keepers?.find((item:any)=>Number(item.playerEaId)===Number(p.player_ea_id));
        if(!keeper||keeper.minutes===0)return "";
        if(ownGoalkeeperSide.state==="single_goalkeeper"&&Number(ownGoalkeeperSide.eligibleKeeperId)!==Number(p.player_ea_id))return "";
        return goalkeeperPlayerContext(ownGoalkeeperSide,keeper,detailed.goalkeeperEvidence?.interpretationLimit||"");
    };
    const positionCopy = {
        "pt-BR": {saved: "Arquivo da carreira", registered: "Cadastrada · posição na partida N/D"},
        "en-GB": {saved: "Career save", registered: "Registered · match N/D"},
        "es-ES": {saved: "Archivo de la carrera", registered: "Registrada · posición en el partido N/D"},
    };
    const positionLabels = positionCopy[atlasLanguage() as keyof typeof positionCopy] ?? positionCopy["pt-BR"];
    const performanceRow=(p:any)=>{const s=p.detailedStats||p.reconstructedStats||{};const detailedRow=!!p.detailedStats;const shots=detailedRow?s:p.saveShootingDefending;
        const observedPosition = observedPositionOf(p);
        const savedPosition = p.saveParticipation?.source?.kind === "fc26_save_mflp" ? p.saveParticipation.position : null;
        const position = observedPosition || savedPosition || p.primary_position;
        const positionLabel = observedPosition ? tr("careerHistoryValue") : savedPosition ? positionLabels.saved : positionLabels.registered;
        const savedSourceBadges = [s.source ? statusBadge("Snapshot-Delta","blue") : "",
            p.saveShootingDefending ? statusBadge(savedStatsLabels.file,"blue") : ""].filter(Boolean).join(" ");
        const sourceBadge = detailedRow ? statusBadge(partialRecovery?recoveryLabel:"FC26 Detail",partialRecovery?"warn":"good") : savedSourceBadges || statusBadge(p.join_status||"Direct");
        return `<tr data-match-performance-player="${rawId(p.player_ea_id)}">
        <td><div class="player-line">${playerPortrait(p.media,p.display_name,"table-portrait")}<div class="player-line-copy">${playerLink(p.player_ea_id,p.display_name)}${detailedPlayerDrawer(p,m.is_completed&&participants.has(Number(p.player_ea_id))?sportReportControl("match_player", Number(snapshotId), Number(m.fixture_id), Number(p.player_ea_id)):"",goalkeeperContextFor(p),eventNames)}</div></div></td>
        <td class="center" data-sort="${positionOrder(position,p.primary_position_id)}">${positionBadge(position)}<small class="match-position-source">${esc(positionLabel)}</small></td>
        <td class="num" data-sort="${rawNumber(s.minutes_played ?? p.minutes_played)}">${appearanceValue(p.minutes_played, s.minutes_played)}</td>
        <td class="num" data-sort="${rawNumber(s.game_rating ?? p.rating)}">${appearanceValue(p.rating, s.game_rating)}${inferredRatingBadge(s)}</td>
        <td class="num">${detailedRow?`${num(s.goals_derived)}/${num(s.assists)}`:s.source?`${num(s.goals)}/${num(s.assists)}`:"–"}</td><td class="num">${detailedRow?num(partialRecovery?s.xg:s.npk_expected_goals,2):"–"}</td><td class="num">${detailedRow?appearanceXa(s):"–"}</td><td class="num">${detailedRow||shots?.shots!=null||shots?.shots_on_target!=null?`${num(shots.shots_on_target)}/${num(shots.shots)}`:"–"}</td><td class="num">${detailedRow&&s.pass_accuracy_pct_derived!=null?`${num(s.pass_accuracy_pct_derived,1)} %`:"–"}</td><td class="num">${detailedRow?num(s.key_passes):"–"}</td><td class="num">${detailedRow?num(s.possession_won):"–"}</td><td class="num">${detailedRow?num(s.possession_lost):"–"}</td><td>${sourceBadge}</td></tr>`;};
    const performanceHeaders=[{label:"Player"},{label:"Pos.",cls:"center"},{label:"Min.",cls:"num"},{label:"Rating",cls:"num"},{label:"G/A",cls:"num"},{label:partialRecovery?"xG (MXIF)":"NPK-xG",cls:"num"},{label:"xA",cls:"num"},{label:"SoT/Sh",cls:"num"},{label:"Pass %",cls:"num"},{label:"Key P.",cls:"num"},{label:"Ball +",cls:"num"},{label:"Ball -",cls:"num"},{label:"Source"}];
    const homeTeamId=Number(m.home_team_ea_id),awayTeamId=Number(m.away_team_ea_id),managedTeamId=Number(d.snapshot?.managed_team_ea_id);
    const primaryTeamId=managedTeamId===homeTeamId||managedTeamId===awayTeamId?managedTeamId:homeTeamId;
    const secondaryTeamId=primaryTeamId===homeTeamId?awayTeamId:homeTeamId;
    const teamName=(id:number)=>id===homeTeamId?m.home_team_name:id===awayTeamId?m.away_team_name:`Team ${id}`;
    const performanceTeam=(p:any)=>Number(p.match_team_ea_id ?? NaN);
    const primaryPerformances=d.performances.filter((p:any)=>performanceTeam(p)===primaryTeamId);
    const secondaryPerformances=d.performances.filter((p:any)=>performanceTeam(p)===secondaryTeamId);
    const unknownPerformances=d.performances.filter((p:any)=>!Number.isFinite(performanceTeam(p))||![homeTeamId,awayTeamId].includes(performanceTeam(p)));
    const detailedPlayers=new Map<number,any>((detailed.players||[]).map((p:any)=>[Number(p.playerEaId),p] as [number,any]));
    const participants=new Map<number,any>();
    for(const p of d.performances||[]){if(performanceTeam(p)===managedTeamId&&Number(p.minutes_played||0)>0)participants.set(Number(p.player_ea_id),{...p,detailedStats:p.detailedStats||detailedPlayers.get(Number(p.player_ea_id))?.stats||null});}
    for(const p of detailed.players||[]){if(Number(p.teamEaId)===managedTeamId&&Number(p.stats?.minutes_played||0)>0&&!participants.has(Number(p.playerEaId)))participants.set(Number(p.playerEaId),{player_ea_id:Number(p.playerEaId),display_name:p.displayName||`Player ${p.playerEaId}`,minutes_played:p.stats?.minutes_played,actual_position:"",primary_position:p.primaryPosition,detailedStats:p.stats,match_team_ea_id:primaryTeamId});}
    const ownPlayers=[...participants.values()].sort((a:any,b:any)=>Number(b.minutes_played||0)-Number(a.minutes_played||0));
    const performanceTable=(items:any[])=>items.length?table(performanceHeaders,items.map(performanceRow)):`<div class="card-body muted">No player performances were exported for this team.</div>`;
    const duplicateNote=Number(d.performanceDiagnostics?.suppressedSnapshotDuplicates||0)>0?`<div class="data-note">Tracker combined ${num(d.performanceDiagnostics.suppressedSnapshotDuplicates)} duplicate snapshot rating row${Number(d.performanceDiagnostics.suppressedSnapshotDuplicates)===1?"":"s"} for this match.</div>`:"";
    const phaseCopy=atlasLanguage()==="en-GB"?{start:"Estimated starting formation",startLines:"Initial XI lines",note:"From recorded positions of the starting XI; later role changes are not assessed."}:atlasLanguage()==="es-ES"?{start:"Formación inicial estimada",startLines:"Líneas del XI inicial",note:"Según las posiciones registradas del XI inicial; no se evalúan cambios posteriores."}:{start:"Formação inicial estimada",startLines:"Linhas do XI inicial",note:"Pelas posições registradas do XI inicial; mudanças posteriores não são avaliadas."};
    const lineupHint=(teamId:number)=>{const phase=(d.lineupPhases?.teams||[]).find((item:any)=>Number(item.teamEaId)===teamId);return phase?.initialFormation?`<div class="match-lineup-hint"><strong>${esc(phase.initialPrecision==="role_bands"?phaseCopy.start:phaseCopy.startLines)} ${esc(phase.initialFormation)}</strong><small>${esc(phaseCopy.note)}</small></div>`:"";};
    const performanceGroups = [
        {key: "primary", title: teamName(primaryTeamId), rows: primaryPerformances, lineup: lineupHint(primaryTeamId)},
        {key: "secondary", title: teamName(secondaryTeamId), rows: secondaryPerformances, lineup: lineupHint(secondaryTeamId)},
        {key: "unknown", title: tr("unidentifiedTeam"), rows: unknownPerformances, lineup: ""}
    ].filter(group => group.rows.length);
    const teamTabs = performanceGroups.map((group, index) =>
        `<button class="${index === 0 ? "active" : ""}" data-match-performance-team="${group.key}">${esc(group.title)} <b>${num(group.rows.length)}</b></button>`);
    const performanceBody = `<div class="tabbar match-performance-tabs">${teamTabs.join("")}</div>` +
        performanceGroups.map((group, index) => `<div data-match-performance-panel="${group.key}" ${index ? "hidden" : ""}>${group.lineup}${performanceTable(group.rows)}</div>`).join("") + duplicateNote;
    const matchReportSection = m.is_completed
        ? `<section id="p0-match-commission" class="card pad"><h2>${esc(tr("matchReading"))}</h2><p class="data-note" data-automatic-match-status role="status" hidden></p>${sportReportControl("match", Number(snapshotId), Number(m.fixture_id))}</section>` : "";

    // P0: uses only canonical MatchStats and pre-match evidence already available in Atlas.
    const p0Lexicon = {
        "pt-BR":{nav:"Seções da partida",stats:"Estatísticas",commission:"Comissão técnica",players:"Jogadores",key:"Indicadores da partida",npkxg:"NPK-xG",shots:"Finalizações",target:"No alvo",passing:"Passes certos",keypasses:"Passes-chave",won:"Recuperações de posse",match:"Nesta partida",last5:"Até 5 anteriores",season:"Histórico anterior",indicator:"Indicador",context:"Partida em contexto",contextNote:"Médias por partida, calculadas apenas sobre registros anteriores vinculados.",noHistory:"Sem partidas anteriores com dados comparáveis neste corte.",noStats:"MatchStats detalhados indisponíveis; os dados existentes permanecem acessíveis.",highlights:"Destaques objetivos",highlightsNote:"Líderes estatísticos, não classificação tática.",rating:"Maior nota registrada",xg:"Maior NPK-xG individual",recovery:"Mais recuperações registradas",noPlayers:"Sem desempenho individual detalhado suficiente.",coverage:"Cobertura e proveniência"},
        "en-GB":{nav:"Match sections",stats:"Statistics",commission:"Technical commission",players:"Players",key:"Match indicators",npkxg:"NPK-xG",shots:"Shots",target:"On target",passing:"Pass accuracy",keypasses:"Key passes",won:"Possession won",match:"This match",last5:"Up to 5 earlier",season:"Prior history",indicator:"Indicator",context:"Match in context",contextNote:"Per-match averages from linked records strictly before this fixture.",noHistory:"No earlier matches with comparable data in this snapshot.",noStats:"Detailed MatchStats unavailable; existing records remain accessible.",highlights:"Objective highlights",highlightsNote:"Statistical leaders, not a tactical ranking.",rating:"Highest recorded rating",xg:"Highest individual NPK-xG",recovery:"Most possession won",noPlayers:"Insufficient detailed player data.",coverage:"Coverage and provenance"},
        "es-ES":{nav:"Secciones del partido",stats:"Estadísticas",commission:"Comisión técnica",players:"Jugadores",key:"Indicadores del partido",npkxg:"NPK-xG",shots:"Remates",target:"A puerta",passing:"Precisión de pase",keypasses:"Pases clave",won:"Recuperaciones",match:"Este partido",last5:"Hasta 5 anteriores",season:"Historial anterior",indicator:"Indicador",context:"Partido en contexto",contextNote:"Medias por partido de registros anteriores vinculados.",noHistory:"Sin partidos anteriores con datos comparables en este corte.",noStats:"MatchStats detallados no disponibles; los registros existentes siguen accesibles.",highlights:"Destacados objetivos",highlightsNote:"Líderes estadísticos, no una clasificación táctica.",rating:"Mayor nota registrada",xg:"Mayor NPK-xG individual",recovery:"Más recuperaciones",noPlayers:"Sin datos individuales detallados suficientes.",coverage:"Cobertura y procedencia"}
    };
    const p0T = atlasLanguage()==="en-GB" ? p0Lexicon["en-GB"] : atlasLanguage()==="es-ES" ? p0Lexicon["es-ES"] : p0Lexicon["pt-BR"];
    const p0Metrics = [
        {label:p0T.npkxg,home:homeStats.npk_expected_goals,away:awayStats.npk_expected_goals,precision:2,suffix:""},
        {label:p0T.shots,home:homeStats.shots,away:awayStats.shots,precision:0,suffix:""},
        {label:p0T.target,home:homeStats.shots_on_target,away:awayStats.shots_on_target,precision:0,suffix:""},
        {label:p0T.passing,home:homeStats.pass_accuracy_pct_derived,away:awayStats.pass_accuracy_pct_derived,precision:1,suffix:"%"}
    ];
    const p0QuickStats = hasDetailed ? `<section class="match-p0-metrics"><div class="match-p0-legend"><strong>${esc(m.home_team_name)}</strong><span>${esc(p0T.key)}</span><strong>${esc(m.away_team_name)}</strong></div><div class="match-p0-metric-grid">${p0Metrics.map(item=>`<article class="match-p0-metric"><span>${esc(item.label)}</span><div class="match-p0-values"><b>${num(item.home,item.precision)}${item.home==null?"":item.suffix}</b><i aria-hidden="true">/</i><b>${num(item.away,item.precision)}${item.away==null?"":item.suffix}</b></div></article>`).join("")}</div></section>`
        : savedTeamStats ? "" : `<section class="card pad match-p0-unavailable">${esc(p0T.noStats)}</section>`;
    const p0History = d.priorMatchContext;
    const p0LastFiveAverages = p0History?.last_five_reference?.for?.metrics_per_match || {};
    const p0SeasonAverages = p0History?.season_to_date_reference?.for?.metrics_per_match || {};
    const p0ManagedHome = Number(m.home_team_ea_id)===Number(d.snapshot?.managed_team_ea_id);
    const p0ManagedStats = p0ManagedHome ? homeStats : awayStats;
    const p0HistoricalIndicators = [
        {label:p0T.npkxg,key:"npk_expected_goals",digits:2},
        {label:p0T.shots,key:"shots",digits:1},
        {label:p0T.keypasses,key:"key_passes",digits:1},
        {label:p0T.won,key:"possession_won",digits:1}
    ];
    const p0HistoricalTable = hasDetailed && p0History && Number(p0History.lookback_matches||0)>0
        ? `<div class="match-p0-table-scroll"><table class="match-p0-context-table"><thead><tr><th scope="col">${esc(p0T.indicator)}</th><th scope="col">${esc(p0T.match)}</th><th scope="col">${esc(p0T.last5)} (${num((p0History.recent_five||[]).length)})</th><th scope="col">${esc(p0T.season)} (${num(p0History.lookback_matches)})</th></tr></thead><tbody>${p0HistoricalIndicators.map(item=>`<tr><th scope="row">${esc(item.label)}</th><td>${num(p0ManagedStats[item.key],item.digits)}</td><td>${num(p0LastFiveAverages[item.key],item.digits)}</td><td>${num(p0SeasonAverages[item.key],item.digits)}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="match-p0-empty muted">${esc(p0T.noHistory)}</p>`;
    const p0ContextPanel = `<section class="card match-p0-context" id="p0-match-context"><header class="card-header"><div><h2>${esc(p0T.context)}</h2><p>${esc(p0T.contextNote)}</p></div></header>${p0HistoricalTable}</section>`;
    const displayRating = (p: any) => p?.detailedStats?.game_rating ?? p?.rating;
    const p0HighestRating = ownPlayers.filter(p => displayRating(p) != null).sort((a, b) => displayRating(b) - displayRating(a))[0];
    const xgValue=(p:any)=>Number(p.detailedStats?.[partialRecovery?"xg":"npk_expected_goals"]||0);
    const p0HighestXg = ownPlayers.filter((p: any)=>xgValue(p)>0).sort((a: any,b: any)=>xgValue(b)-xgValue(a))[0];
    const p0HighestWon = ownPlayers.filter((p: any)=>p.detailedStats?.possession_won!=null).sort((a: any,b: any)=>Number(b.detailedStats.possession_won)-Number(a.detailedStats.possession_won))[0];
    const p0Leaders = [
        {label:p0T.rating,player:p0HighestRating,value:appearanceNumber(displayRating(p0HighestRating))},
        {label:partialRecovery?"Maior xG (MXIF)":p0T.xg,player:p0HighestXg,value:p0HighestXg==null?"":num(xgValue(p0HighestXg),2)},
        {label:p0T.recovery,player:p0HighestWon,value:p0HighestWon==null?"":num(p0HighestWon.detailedStats?.possession_won)}
    ].filter(item=>item.player);
    const p0HighlightsPanel = `<section class="card match-p0-highlights"><header class="card-header"><div><h2>${esc(p0T.highlights)}</h2><p>${esc(p0T.highlightsNote)}</p></div></header><div class="match-p0-leaders">${p0Leaders.length?p0Leaders.map(item=>`<div class="match-p0-leader"><span>${esc(item.label)}</span><strong>${playerLink(item.player.player_ea_id,item.player.display_name)}</strong><b>${item.value}</b></div>`).join(""):`<p class="muted">${esc(p0T.noPlayers)}</p>`}</div></section>`;
    const p0Navigation = `<nav class="match-p0-nav" aria-label="${esc(p0T.nav)}"><a href="#p0-match-comparison">${esc(p0T.stats)}</a><a href="#p0-match-players">${esc(p0T.players)}</a>${m.is_completed ? `<a href="#p0-match-commission">${esc(p0T.commission)}</a>` : ""}</nav>`;

    const observationLabel = observation && snapshotId !== state.snapshotId
        ? ` · ${temporalText("observation")} #${snapshotId} (${dateText(observation.career_date)})` : "";
    content.innerHTML = `<div class="content-inner wide">${pageHead("Match report", `${dateText(m.date)} · ${esc(timeText(m.time))}${observationLabel}`, `<button class="button" data-route="match-center">Match Center</button>`)}
      ${hero}
      ${p0Navigation}${p0QuickStats}
      <section id="p0-match-players" class="card match-performance-section"><header class="card-header"><div><h2>Player performances</h2><p>${esc(partialRecovery?recoveryNote:hasDetailed?"Direct FC26 match data for exported participants":"Detailed MatchStats unavailable; ratings and conservative snapshot reconstruction are shown when recorded")}</p></div></header>${participationCoverageMarkup(d.saveParticipationTeamId, m, hasDetailed && !partialRecovery ? detailed.players : [])}${d.performances.length?performanceBody:`<div class="card-body muted">No player performances were exported for this match.</div>`}</section>
      <div class="match-p0-main"><div class="match-p0-primary" id="p0-match-comparison">${comparison||`<section class="card pad">${esc(p0T.noStats)}</section>`}${p0ContextPanel}</div><aside class="match-p0-secondary">${p0HighlightsPanel}</aside></div>
      ${events}${matchReportSection}${stadiumSection}<details class="match-p0-fold match-p0-provenance" id="p0-match-coverage" data-history-detail="match-coverage"><summary>${esc(p0T.coverage)}</summary><section class="card pad match-coverage-section"><h3 class="card-title">Data coverage</h3><div class="grid metrics compact">${metric("Match ratings",d.capabilities?.matchRatings?"Available":"Partial","ratings and minutes")}${metric("Detailed FC26 data",hasDetailed?"Available":"Not available",hasDetailed?`${num(detailed.players?.length||0)} participants`:"snapshot data fallback",hasDetailed?"green":"amber")}${metric("Events",hasDetailed?num(detailed.events?.length||0):"–",hasDetailed?"not chronological · no confirmed minutes":"no detailed source")}${metric("Link confidence",hasDetailed?`${num(detailed.linkageConfidence*100,0)} %`:"–","import linkage metadata")}${metric("xG model",hasDetailed?(homeStats.expected_goals_derived!=null||awayStats.expected_goals_derived!=null?"Team-xG + NPK-xG":"NPK-xG"):"–",hasDetailed?(homeStats.expected_goals_derived!=null||awayStats.expected_goals_derived!=null?"Team-xG = NPK-xG + 0.7 × penalty attempts":"direct FC26 NPK value"):"")}</div><p class="data-note">${esc(detailed.xgNote||"")} ${esc(detailed.eventTimingNote||"")}</p>${matchSourceAudit(d.savePassingComparison,m,d.performances,"passing")}${matchSourceAudit(d.saveShootingDefendingComparison,m,d.performances,"shootingDefending")}${matchEvidenceMarkup(d.evidence)}</section></details>
    </div>`;
    if (d.automaticMatchAnalysis && state.careerId) {
        const section = $<HTMLElement>("#p0-match-commission", content);
        if (section) followAutomaticMatchReport(section, Number(state.careerId), Number(m.fixture_id), Number(snapshotId), isCurrent);
    }
    $$("[data-match-performance-team]",content).forEach((button:any)=>button.onclick=()=>{
        const key=button.dataset.matchPerformanceTeam;
        $$("[data-match-performance-team]",content).forEach((item:any)=>item.classList.toggle("active",item.dataset.matchPerformanceTeam===key));
        $$("[data-match-performance-panel]",content).forEach((panel:any)=>panel.hidden=panel.dataset.matchPerformancePanel!==key);
    });
}
function competitionSquadOverview(data: any, identities: Map<number, any>) {
    if (!data?.clubs?.length) return {cards: "", ranking: ""};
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
    const t = labels[atlasLanguage() as keyof typeof labels] || labels["en-GB"];
    const metrics = [
        {key: "weeklyPayroll", count: "payrollCount", label: t.payroll, average: t.avgPayroll, format: moneyFull},
        {key: "averageOverall", count: "overallCount", label: t.overall, average: t.avgOverall, format: (value: number | null) => num(value, 1)},
        {key: "marketValue", count: "marketCount", label: t.market, average: t.avgMarket, format: moneyFull},
        {key: "averageAge", count: "ageCount", label: t.age, average: t.avgAge, format: (value: number | null) => num(value, 1)},
    ];
    const cards = metrics.map(field => {
        const summary = data.averages?.[field.key];
        return metric(field.average, field.format(summary?.value ?? null),
                      `${num(summary?.clubCount ?? 0)}/${num(data.clubs.length)} ${t.clubs}`);
    }).join("");
    const rows = data.clubs.map((club: any) => {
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
          ${table([{label:t.club}, ...metrics.map(field => ({label:field.label, cls:"num"}))], rows)}
        </section>`,
    };
}

async function renderCompetitions(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/competitions`);
    if (!isCurrent()) return;
    const mode=state.competitionListTab||"deeper";
    const q = state.competitionQuery.toLowerCase();
    const deeper=(d.competitions||[]).filter((c:any)=>!q||String(c.competition_name||"").toLowerCase().includes(q));
    const atlas=(d.worldCompetitions||[]).filter((c:any)=>!q||String(c.leagueName||"").toLowerCase().includes(q));
    const tabs=`<div class="tabbar"><button data-competition-list-tab="deeper" class="${mode==="deeper"?"active":""}">Deeper Simulation <b>${num((d.competitions||[]).length)}</b></button><button data-competition-list-tab="atlas" class="${mode==="atlas"?"active":""}">Atlas World <b>${num((d.worldCompetitions||[]).length)}</b></button></div>`;
    const deeperCards=`<div class="grid competition-grid">${deeper.map((c:any)=>`<button class="competition-card card" data-competition="${c.competition_object_id}"><div class="competition-top">${identityLogo(c.identity,c.competition_name,"competition-logo-card")}<div><h3>${esc(c.competition_name)}</h3><p>Object ID ${num(c.competition_object_id)}${c.identity?.mediaCompetitionId?` · Media ID ${num(c.identity.mediaCompetitionId)}`:""}</p></div></div><div class="competition-format-line">${statusBadge(c.notStarted?"Not started":(c.format?.label||"Detecting format"),c.notStarted?"blue":c.format?.type==="league"?"good":c.format?.type==="hybrid"?"amber":"")}</div><div class="competition-stats"><div><strong>${num(c.fixture_count)}</strong><small>Matches</small></div><div><strong>${num(c.completed)}</strong><small>Completed</small></div><div><strong>${num(c.managed_matches)}</strong><small>Your club</small></div></div><div class="change-fields">${(c.sources||[]).map((source:any)=>`<span class="mini-tag">${esc(source)}</span>`).join("")}</div></button>`).join("")}</div>`;
    const worldPending = {"pt-BR":"A tabela do Atlas World aguarda verificação.", "en-GB":"The Atlas World table is pending verification.", "es-ES":"La tabla de Atlas World está pendiente de verificación."}[atlasLanguage()];
    const atlasCards=d.worldPending ? `<section class="card pad muted">${esc(worldPending)}</section>`
        : `<div class="grid competition-grid">${atlas.map(worldCompetitionCard).join("")}</div>`;
    const count=mode==="deeper"?deeper.length:atlas.length;
    content.innerHTML=`<div class="content-inner">${pageHead("Competitions","Reliable EA competitions and clearly separated Atlas league models")}${tabs}<div class="filter-row"><input id="competitionQuery" class="filter-input" value="${esc(state.competitionQuery)}" placeholder="Search competitions…"><span class="chip">${num(count)} competitions</span></div>${mode==="deeper"?deeperCards:atlasCards}</div>`;
    $("#competitionQuery",content).oninput=(event:any)=>{state.competitionQuery=event.target.value;render();};
}
async function renderWorldCompetition(isCurrent: () => boolean) {
    const d=await api(`/api/snapshots/${state.snapshotId}/world-leagues/${Number(state.routeData.id)}`);
    if (!isCurrent()) return;
    const view=worldPresentation(d,d.calendar||{}),t=view.t,items=d.items||[];
    const squads = competitionSquadOverview(d.squadOverview, new Map(items.map((team: any) => [team.team_ea_id, team.identity])));
    const counts=items.map((item:any)=>worldCount(item.matches_played));
    const matches=counts.length&&counts.every((value:any)=>value!=null)?Math.max(...counts):null;
    const additional=worldAdditionalNotice(d);
    const rows=(d.items||[]).map((r:any)=>`<tr><td class="center"><b>${num(r.position)}</b></td><td><span class="inline-identity">${identityLogo(r.identity,r.team_name,"table-club-logo")}${clubLink(r.team_ea_id,r.team_name)}</span></td><td class="num">${num(r.matches_played)}</td><td class="num">${r.aggregate_only?"–":num(r.wins)}</td><td class="num">${r.aggregate_only?"–":num(r.draws)}</td><td class="num">${r.aggregate_only?"–":num(r.losses)}</td><td class="num">${r.aggregate_only?"–":`${num(r.goals_for)}:${num(r.goals_against)}`}</td><td class="num">${r.aggregate_only?"–":`${Number(r.goal_difference)>0?"+":""}${num(r.goal_difference)}`}</td><td class="num"><b>${num(r.points)}</b></td></tr>`);
    const split=(title:string,items:any[])=>items?.length?`<details class="league-split-table"><summary>${esc(title)}</summary>${table([{label:"#",cls:"center"},{label:t.club},{label:t.played,cls:"num"},{label:t.wins,cls:"num"},{label:t.draws,cls:"num"},{label:t.losses,cls:"num"},{label:t.goals,cls:"num"},{label:t.gd,cls:"num"},{label:t.points,cls:"num"}],items.map((r:any)=>`<tr><td class="center"><b>${num(r.position)}</b></td><td><span class="inline-identity">${identityLogo(r.identity,r.team_name,"table-club-logo")}${clubLink(r.team_ea_id,r.team_name)}</span></td><td class="num">${num(r.matches_played)}</td><td class="num">${num(r.wins)}</td><td class="num">${num(r.draws)}</td><td class="num">${num(r.losses)}</td><td class="num">${num(r.goals_for)}:${num(r.goals_against)}</td><td class="num">${Number(r.goal_difference)>0?"+":""}${num(r.goal_difference)}</td><td class="num"><b>${num(r.points)}</b></td></tr>`).join(""))}</details>`:"";
    const leaders=(rows:any,metricName:string,formatter:any)=>view.unavailable?`<span class="muted">${esc(view.playerNotice)}</span>`
        :leaderList(rows,metricName,formatter);
    content.innerHTML=`<div class="content-inner wide">${pageHead(d.leagueName||`${t.league} ${num(d.leagueEaId)}`,`Atlas World · ${t.leagueId} ${num(d.leagueEaId)}`,`<button class="button" data-route="competitions">${esc(t.all)}</button>`)}
      <section class="card competition-identity-hero" ${identityStyle(d.identity)}><div>${identityLogo(d.identity,d.leagueName,"competition-hero-logo")}</div><div><p>ATLAS WORLD</p><h2>${esc(d.leagueName||`${t.league} ${d.leagueEaId}`)}</h2><div class="profile-badges"><span class="chip">${esc(t.leagueId)} ${num(d.leagueEaId)}</span>${d.identity?.logo?statusBadge(t.logo,"good"):statusBadge(t.noLogo)}${statusBadge(view.source,view.tone)}</div></div>${trophyImage(d.identity,d.leagueName,"competition-trophy")}</section>
      ${squads.cards}
      <div class="grid metrics">${metric(t.clubs,items.length?num(items.length):"–",t.participants)}${metric(t.rounds,view.rounds,view.update,"green")}${metric(t.progress,view.progress,view.season,"blue")}${metric(t.matches,num(matches),view.source)}</div>
      <div class="grid split-65">
        <div class="grid"><section class="card"><header class="card-header"><div><h2>${esc(t.table)}</h2><p>${esc(view.notice)}</p></div>${statusBadge(view.source,view.tone)}</header>${rows.length?table([{label:"#",cls:"center"},{label:t.club},{label:t.played,cls:"num"},{label:t.wins,cls:"num"},{label:t.draws,cls:"num"},{label:t.losses,cls:"num"},{label:t.goals,cls:"num"},{label:t.gd,cls:"num"},{label:t.points,cls:"num"}],rows):`<div class="card-body muted">${esc(t.noTable)}</div>`}${split(t.home,d.homeItems||[])}${split(t.away,d.awayItems||[])}${view.playerNotice?`<div class="data-note">${esc(view.playerNotice)}</div>`:""}${additional?`<div class="data-note">${esc(additional)}</div>`:""}</section>
          ${squads.ranking}
        </div>
        <aside class="grid">
          <section class="card"><header class="card-header"><h2>${esc(t.scorers)}</h2></header><div class="card-body list">${leaders(d.topScorers,"Goals",(p:any)=>num(p.goals))}</div></section>
          <section class="card"><header class="card-header"><h2>${esc(t.assists)}</h2></header><div class="card-body list">${leaders(d.topAssists,"Assists",(p:any)=>num(p.assists))}</div></section>
          <section class="card"><header class="card-header"><div><h2>${esc(t.ratings)}</h2><p>${esc(t.minimum)}: ${num(worldCount(d.ratingMinimumAppearances))}</p></div></header><div class="card-body list">${leaders(d.topRatings,"Avg rating",(p:any)=>ratingValue(p.average_rating,true))}</div></section>
        </aside>
      </div>
    </div>`;
}


function leaderList(rows: any, metricName: any, formatter: any) {
    const labels: any = {
        "pt-BR": {appearances:"jogos",rated:"jogos com nota",fc26:"Capturado",atlas_simulation:"Estimativa Atlas",Goals:"Gols",Assists:"Assistências","Avg rating":"Nota média",counterNote:"Totais disponíveis; jogadores com zero jogos registrados não entram."},
        "en-GB": {appearances:"appearances",rated:"rated appearances",fc26:"Captured",atlas_simulation:"Atlas estimate",Goals:"Goals",Assists:"Assists","Avg rating":"Average rating",counterNote:"Available totals; players with zero recorded appearances are excluded."},
        "es-ES": {appearances:"partidos",rated:"partidos con nota",fc26:"Capturado",atlas_simulation:"Estimación Atlas",Goals:"Goles",Assists:"Asistencias","Avg rating":"Nota media",counterNote:"Totales disponibles; se excluyen jugadores con cero partidos registrados."},
    };
    const text=labels[atlasLanguage()]||labels["en-GB"];
    const note=metricName==="Goals"||metricName==="Assists"?`<p class="chart-note">${esc(text.counterNote)}</p>`:"";
    const list=rows?.length ? rows.map((p: any, index: any) => {
        const parts=Array.isArray(p.representedTeams)?p.representedTeams:[];
        const clubs=parts.length?parts.map((part: any)=>`${clubLink(part.team_ea_id,part.team_name)} ${esc(text[part.source]||"")}`).join(" · ")
            : p.represented_team_ea_id?clubLink(p.represented_team_ea_id,p.represented_team_name):esc(p.represented_team_name||"–");
        const rated=metricName==="Avg rating"&&p.ratedAppearances!=null?` · ${num(p.ratedAppearances)} ${esc(text.rated)}`:"";
        return `<div class="list-row leader-row"><span class="leader-rank">${index + 1}</span>${playerPortrait(p.media,p.display_name,"list-portrait")}<div class="list-main">${playerLink(p.player_ea_id,p.display_name)}<small>${clubs} · ${num(p.appearances)} ${esc(text.appearances)}${rated}</small></div><div class="list-value"><strong>${formatter(p)}</strong><small>${esc(text[metricName]||metricName)}</small></div></div>`;
    }).join("") : `<span class="muted">${esc(worldLabels().empty)}</span>`;
    return note+list;
}
function competitionFixtureTable(fixtures: any) {
    return table(
      [{ label: "Date" }, { label: "Home" }, { label: "Result", cls: "center" }, { label: "Away" }, { label: "Status" }, { label: "", sortable: false }],
      fixtures.map((m: any) => {
        const result = fixtureResult(m);
        const advanced = Number(m.advanced_team_id);
        const homeAdvanced = result.completed && advanced > 0 && advanced === Number(m.home_team_ea_id);
        const awayAdvanced = result.completed && advanced > 0 && advanced === Number(m.away_team_ea_id);
        const homeWon = result.validScore && result.home! > result.away!;
        const awayWon = result.validScore && result.away! > result.home!;
        const decision = m.decision_label || "Advanced";
        const homePenalties = fixtureScoreValue(m.home_penalties ?? m.penalty_home_score);
        const awayPenalties = fixtureScoreValue(m.away_penalties ?? m.penalty_away_score);
        const scoreExtra = !result.completed ? "" : m.aggregate_score ? `<small class="aggregate-note">Aggregate ${esc(m.aggregate_score)}</small>` : (homePenalties != null || awayPenalties != null ? `<small class="aggregate-note">${num(homePenalties)}:${num(awayPenalties)} pens</small>` : "");
        const teamCell = (side: any, isAdvanced: any, isWinner: any) => {
          const identity = side === "home" ? m.homeIdentity : m.awayIdentity;
          const id = side === "home" ? m.home_team_ea_id : m.away_team_ea_id;
          const name = side === "home" ? m.home_team_name : m.away_team_name;
          return `<span class="inline-identity knockout-team ${isAdvanced ? "knockout-advanced" : isWinner ? "match-winner" : ""}">${identityLogo(identity, name, "table-club-logo")}${clubLink(id, name)}${isAdvanced ? statusBadge(decision, decision === "Cup winner" ? "winner" : "good") : ""}</span>`;
        };
        return `<tr class="${homeAdvanced || awayAdvanced ? "knockout-decided" : ""}"><td data-sort="${esc(m.date || "")}">${dateText(m.date)}</td><td>${teamCell("home", homeAdvanced, homeWon)}</td><td class="center"><b>${fixtureScoreText(m, ":")}</b>${scoreExtra}</td><td>${teamCell("away", awayAdvanced, awayWon)}</td><td>${result.completed ? statusBadge("Completed", "good") : result.pending ? statusBadge(matchHistoryLabels().scheduled) : statusBadge(matchHistoryLabels().unavailable)}</td><td>${matchLink(m.fixture_id, "Details")}</td></tr>`;
      })
    );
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
    return translations[atlasLanguage() as keyof typeof translations] || translations["pt-BR"];
}
function competitionGroupLabel(group: any): string {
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
    // Older payloads have only a key/label. Never promote their generic round label.
    const day = group.source === "date" ? group.value : key.startsWith("date-") ? key.slice(5) : null;
    if (typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day)) return dateText(day);
    return key.startsWith("date-") ? labels.missing : labels.unknown;
}
function competitionGroups(groups: any, mode: any) {
    const filtered = groups.map((group: any) => ({ ...group, fixtures: group.fixtures.filter((match: any) => mode === "results" ? match.is_completed : !match.is_completed) })).filter((group: any) => group.fixtures.length);
    if (!filtered.length) return { html: '<div class="card-body muted">No matches in this view.</div>', groups: [] };
    const defaultIndex = mode === "results" ? filtered.length - 1 : 0;
    const html = `<div class="fixture-groups">${filtered.map((group: any, index: any) => `<details class="fixture-group" data-fixture-group="${index}" ${index === defaultIndex ? "open" : ""}><summary><div><strong>${esc(competitionGroupLabel(group))}</strong><small>${num(group.fixtures.length)} matches</small></div><span>${mode === "results" ? `${num(group.fixtures.filter((m: any) => m.is_completed).length)} Results` : `${num(group.fixtures.filter((m: any) => !m.is_completed).length)} open`}</span></summary><div class="fixture-group-lazy" data-loaded="${index === defaultIndex ? "1" : "0"}">${index === defaultIndex ? competitionFixtureTable(group.fixtures) : '<div class="lazy-fixture-placeholder">Load when opened</div>'}</div></details>`).join("")}</div>`;
    return { html, groups: filtered };
}
function bindCompetitionGroups(view: any) {
    $$<HTMLDetailsElement>('.fixture-group[data-fixture-group]', content).forEach((details: any) => details.addEventListener('toggle', () => {
        if (!details.open) return;
        const host = $('.fixture-group-lazy', details);
        if (!host || host.dataset.loaded === '1') return;
        const index = Number(details.dataset.fixtureGroup);
        const group = view.groups[index];
        if (!group) return;
        host.innerHTML = competitionFixtureTable(group.fixtures);
        host.dataset.loaded = '1';
        bindSortableTables();
        $$('[data-player]', host).forEach((n: any) => n.onclick = (e: any) => { e.stopPropagation(); navigate("player", { id: Number(n.dataset.player), tab: "overview" }); });
        $$('[data-club]', host).forEach((n: any) => n.onclick = (e: any) => { e.stopPropagation(); navigate("club", { id: Number(n.dataset.club) }); });
        $$('[data-match]', host).forEach((n: any) => n.onclick = (e: any) => { e.stopPropagation(); navigate("match", { id: Number(n.dataset.match) }); });
    }));
}
function standingsCoverageMarkup(coverage: any): string {
    if (!coverage) return "";
    const valid = (value: any) => typeof value === "number" && Number.isInteger(value) && value >= 0;
    const { completedFixtures: completed, eligibleCompletedFixtures: eligible,
        excludedCompletedFixtures: excluded, unresolvedTieTeams: tied } = coverage;
    if (![completed, eligible, excluded, tied].every(valid) || eligible + excluded !== completed) return "";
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
    const labels = translations[atlasLanguage() as keyof typeof translations] || translations["pt-BR"];
    const notes = [labels.scope, completed ? `${labels.scores}: ${num(eligible)}/${num(completed)}.` : labels.empty];
    if (valid(coverage.teamsWithoutResults) && coverage.teamsWithoutResults > 0) {
        notes.push(`${labels.unplayed}: ${num(coverage.teamsWithoutResults)}. ${labels.zeros}`);
    }
    const population = coverage.participants;
    if (population?.source === "captured_league_registry" && valid(population.tableTeams)) {
        if (population.status === "unavailable" && population.registeredTeams == null) notes.push(labels.populationUnknown);
        else if (valid(population.registeredTeams) && population.registeredTeams > 0) {
            const ids = (values: any) => Array.isArray(values) && values.every((id: any) => Number.isSafeInteger(id) && id > 0) && new Set(values).size === values.length;
            const missing = population.missingTeamIds, unexpected = population.unexpectedTeamIds;
            if (ids(missing) && ids(unexpected) && !missing.some((id: number) => unexpected.includes(id))
                && population.tableTeams - unexpected.length + missing.length === population.registeredTeams
                && unexpected.length <= population.tableTeams && missing.length <= population.registeredTeams) {
                if (population.status === "matched_registry" && !missing.length && !unexpected.length) {
                    notes.push(`${labels.population}: ${num(population.tableTeams)}/${num(population.registeredTeams)}. ${labels.populationScope}`);
                } else if (population.status === "registry_mismatch" && (missing.length || unexpected.length)) {
                    notes.push(`${labels.population}: ${num(population.tableTeams)}/${num(population.registeredTeams)}. ${labels.populationMismatch}`);
                }
            }
        }
    }
    if (excluded) notes.push(labels.partial);
    if (tied) notes.push(labels.ties);
    return `<div class="data-note" data-standings-coverage>${notes.map(esc).join(" ")}</div>`;
}

async function renderCompetition(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/competitions/${Number(state.routeData.id)}`), c = d.competition;
    if (!isCurrent()) return;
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
    const identities = new Map<number, any>(
        [...d.participants, ...d.standings].map((team: any) => [team.team_id, team.identity]),
    );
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
          ], d.standings.map((r: any) => `<tr>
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
          <section class="card"><header class="card-header"><h2>${esc(leaderLabels.scorers)}</h2></header><div class="card-body list">${leaderList(d.topScorers, "Goals", (p: any) => num(p.goals))}</div></section>
          <section class="card"><header class="card-header"><h2>${esc(leaderLabels.assists)}</h2></header><div class="card-body list">${leaderList(d.topAssists, "Assists", (p: any) => num(p.assists))}</div></section>
          <section class="card"><header class="card-header"><div><h2>${esc(leaderLabels.ratings)}</h2><p>${esc(leaderLabels.minimum)}: ${num(d.ratingMinimumAppearances)}</p></div></header><div class="card-body list">${leaderList(d.topRatings, "Avg rating", (p: any) => ratingValue(p.average_rating, true))}</div></section>
          <section class="card"><header class="card-header"><h2>Participants</h2></header><div class="card-body list compact-list">${d.participants.slice(0, 30).map((t: any) => `<div class="list-row">${identityLogo(t.identity, t.team_name, "list-club-logo")}<div class="list-main">${clubLink(t.team_id, t.team_name)}<small>EA Team ID ${num(t.team_id)}</small></div></div>`).join("")}</div></section>
          ${d.progress.length ? `<section class="card pad"><h3 class="card-title">Competition progress</h3><div class="list">${d.progress.map((p: any) => `<div class="list-row"><div class="list-main">${clubLink(p.team_ea_id, p.team_name || p.raw?.team_name)}<small>Stage ${num(p.stage_id)} · Season ${num(p.season)}</small></div>${statusBadge(p.has_team_won ? "Winner" : "Active")}</div>`).join("")}</div></section>` : ""}
        </aside>
      </div>
    </div>`;
    bindCompetitionGroups(groupView);
}
