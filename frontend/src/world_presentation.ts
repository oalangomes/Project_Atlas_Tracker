function worldLabels(): any {
    const labels: any = {
        "pt-BR": {
            league:"Liga",leagueId:"ID da liga",clubs:"Clubes",rounds:"Rodadas",progress:"Progresso",matches:"Jogos por clube",
            season:"Temporada",table:"Classificação",home:"Tabela em casa",away:"Tabela fora",club:"Clube",played:"J",wins:"V",draws:"E",losses:"D",goals:"Gols",gd:"SG",points:"Pts",
            all:"Todas as competições",participants:"Clubes registrados na tabela",scorers:"Artilheiros",assists:"Assistências",ratings:"Maiores notas",minimum:"Amostra mínima de jogos com nota",logo:"Logo da competição atribuído",noLogo:"Logo indisponível",
            captured:"Tabela capturada FC26",estimated:"Tabela estimada Atlas",unknown:"Origem da tabela indisponível",
            capturedDate:"Data da tabela capturada",estimatedDate:"Estado da estimativa em",recordedDate:"Data registrada",noDate:"Data de atualização indisponível",
            capturedHint:"Tabela capturada do FC26. As listas individuais identificam dados capturados e estimativas Atlas por clube.",
            partialHint:"Este corte contém apenas posição, pontos e jogos da tabela FC26; os demais totais estão indisponíveis.",
            estimatedHint:"Tabela estimada pelo Atlas, atualizada aos sábados. Não representa partidas individuais capturadas.",
            unknownHint:"A origem da tabela não está disponível neste corte.",
            ambiguous:"Estatísticas individuais indisponíveis: a competição capturada está ambígua.",unavailable:"Estatísticas individuais indisponíveis neste corte.",
            empty:"Sem estatísticas elegíveis para esta lista.",noTable:"Tabela indisponível para esta liga no corte selecionado.",
        },
        "en-GB": {
            league:"League",leagueId:"League ID",clubs:"Clubs",rounds:"Rounds",progress:"Progress",matches:"Matches per team",
            season:"Season",table:"League table",home:"Home table",away:"Away table",club:"Club",played:"P",wins:"W",draws:"D",losses:"L",goals:"Goals",gd:"GD",points:"Pts",
            all:"All competitions",participants:"Clubs recorded in the table",scorers:"Top scorers",assists:"Top assists",ratings:"Top ratings",minimum:"Minimum rated appearances",logo:"Competition logo assigned",noLogo:"No logo found",
            captured:"Captured FC26 table",estimated:"Atlas estimated table",unknown:"Table source unavailable",
            capturedDate:"Captured table date",estimatedDate:"Estimated state as of",recordedDate:"Recorded date",noDate:"Update date unavailable",
            capturedHint:"Table captured from FC26. Individual lists identify captured data and Atlas estimates by club.",
            partialHint:"This snapshot contains only FC26 position, points and matches; the other totals are unavailable.",
            estimatedHint:"Atlas estimated table, updated on Saturdays. It does not represent captured individual matches.",
            unknownHint:"The table source is unavailable at this cutoff.",
            ambiguous:"Player statistics unavailable: the captured competition is ambiguous.",unavailable:"Player statistics unavailable at this cutoff.",
            empty:"No eligible statistics for this list.",noTable:"No table is available for this league at the selected cutoff.",
        },
        "es-ES": {
            league:"Liga",leagueId:"ID de liga",clubs:"Clubes",rounds:"Jornadas",progress:"Progreso",matches:"Partidos por club",
            season:"Temporada",table:"Clasificación",home:"Tabla en casa",away:"Tabla fuera",club:"Club",played:"PJ",wins:"G",draws:"E",losses:"P",goals:"Goles",gd:"DG",points:"Pts",
            all:"Todas las competiciones",participants:"Clubes registrados en la tabla",scorers:"Goleadores",assists:"Asistencias",ratings:"Mejores notas",minimum:"Muestra mínima de partidos con nota",logo:"Logo de la competición asignado",noLogo:"Logo no disponible",
            captured:"Tabla capturada FC26",estimated:"Tabla estimada Atlas",unknown:"Origen de la tabla no disponible",
            capturedDate:"Fecha de la tabla capturada",estimatedDate:"Estado de la estimación al",recordedDate:"Fecha registrada",noDate:"Fecha de actualización no disponible",
            capturedHint:"Tabla capturada de FC26. Las listas individuales identifican datos capturados y estimaciones Atlas por club.",
            partialHint:"Este corte contiene solo posición, puntos y partidos de FC26; los demás totales no están disponibles.",
            estimatedHint:"Tabla estimada por Atlas, actualizada los sábados. No representa partidos individuales capturados.",
            unknownHint:"El origen de la tabla no está disponible en este corte.",
            ambiguous:"Estadísticas individuales no disponibles: la competición capturada es ambigua.",unavailable:"Estadísticas individuales no disponibles en este corte.",
            empty:"Sin estadísticas elegibles para esta lista.",noTable:"Tabla no disponible para esta liga en el corte seleccionado.",
        },
    };
    return labels[atlasLanguage()] || labels["en-GB"];
}

function worldCount(value: any): number | null {
    if ((typeof value !== "number" && typeof value !== "string") || String(value).trim() === "") return null;
    const number=Number(value);
    return Number.isSafeInteger(number) && number >= 0 ? number : null;
}
function worldProgress(value: any): string {
    if ((typeof value !== "number" && typeof value !== "string") || String(value).trim() === "") return "–";
    const number=Number(value);
    return Number.isFinite(number) && number >= 0 && number <= 1 ? `${num(number*100)} %` : "–";
}
function worldDate(value: any): string {
    const date=calendarDate(value);
    return date ? new Intl.DateTimeFormat(atlasLanguage(),{timeZone:"UTC"}).format(date) : "–";
}
function worldPresentation(data: any, calendar: any = data): any {
    const t=worldLabels(),captured=data.tableSource==="fc_aggregate",estimated=data.tableSource==="atlas_simulation";
    const partial=(data.items||[]).some((row:any)=>row.aggregate_only===true);
    const unavailable=data.playerStatisticsStatus!=null&&data.playerStatisticsStatus!=="ready";
    const playerNotice=data.playerStatisticsStatus==="unavailable_competition_ambiguity"?t.ambiguous:unavailable?t.unavailable:"";
    const source=captured?t.captured:estimated?t.estimated:String(data.tableSourceLabel||t.unknown);
    const date=worldDate(calendar.lastUpdateDate);
    return {t,captured,estimated,unavailable,playerNotice,source,tone:captured?"good":estimated?"blue":"",
        rounds:`${num(worldCount(calendar.completedRounds))} / ${num(worldCount(calendar.totalRounds))}`,
        progress:worldProgress(calendar.progress),season:`${worldDate(calendar.seasonStart)}–${worldDate(calendar.seasonEnd)}`,
        update:date==="–"?t.noDate:`${captured?t.capturedDate:estimated?t.estimatedDate:t.recordedDate}: ${date}`,
        notice:captured?(partial?t.partialHint:t.capturedHint):estimated?t.estimatedHint:t.unknownHint};
}
function worldAdditionalNotice(data: any): string {
    const raw=String(data.notice||"");
    if (!["fc_aggregate","atlas_simulation"].includes(data.tableSource)) return raw;
    const base=raw.replace(/ Player statistics are unavailable because the captured competition identity is ambiguous\.$/,"");
    const known=[
        "Overall, home and away tables come from FC26 leagueteamlinks. Atlas simulates only unexported player season statistics for this league and anchors goals and appearances to those team values.",
        "This older snapshot contains only position, points and matches from FC26. AutoCapture v1.6.1 or newer is required for complete W/D/L/GF/GA and home/away data.",
        "Atlas updates this table on Saturdays between late August and late May. No individual matches are claimed.",
    ];
    return known.includes(base)?"":raw;
}
function worldCompetitionCard(league: any): string {
    const view=worldPresentation(league),t=view.t;
    return `<button class="competition-card card atlas-world-card" data-world-competition="${rawId(league.leagueEaId)}">
        <div class="competition-top">${identityLogo(league.identity,league.leagueName,"competition-logo-card")}<div><h3>${esc(league.leagueName)}</h3><p>${esc(t.leagueId)} ${num(league.leagueEaId)} · ${num(worldCount(league.teamCount))} ${esc(t.clubs)}</p></div></div>
        <div class="competition-format-line">${statusBadge(view.source,view.tone)}</div>
        <div class="competition-stats"><div><strong>${num(worldCount(league.matchesPlayed))}</strong><small>${esc(t.matches)}</small></div><div><strong>${view.rounds}</strong><small>${esc(t.rounds)}</small></div><div><strong>${view.progress}</strong><small>${esc(t.progress)}</small></div></div>
        <div class="data-note">${esc(t.season)} ${view.season} · ${esc(view.update)}</div>${view.playerNotice?`<div class="data-note">${esc(view.playerNotice)}</div>`:""}
    </button>`;
}
