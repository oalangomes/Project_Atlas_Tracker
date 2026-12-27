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
    return languages[atlasLanguage() as keyof typeof languages] || languages["pt-BR"];
}

interface CompareRosterPlayer {
    player_ea_id: number;
    display_name: string;
    registered_position: string | null;
    overall: number | null;
    potential: number | null;
}

interface ComparisonDraft {
    first: number;
    second: number;
    month: string;
    competition: string;
    position: string;
    utilization: string;
    opponentDivision: string;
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
    return copy[atlasLanguage() as keyof typeof copy] || copy["pt-BR"];
}

function comparisonMonth(month: string): string {
    return month ? new Intl.DateTimeFormat(atlasLanguage(), {month:"long", year:"numeric", timeZone:"UTC"})
        .format(new Date(`${month}-01T00:00:00Z`)) : tr("fullSeason");
}

// Labels stay local to comparison; imported attribute keys are not UI copy.
const comparisonVocabulary: Record<string, [string, string, string]> = {
    currentAttributes:["Atributos registrados no corte","Attributes recorded at cutoff","Atributos registrados en el corte"],
    currentAttributeHelp:["Atributos ausentes ou inválidos no corte ficam sem registro.","Attributes missing or invalid at cutoff remain unrecorded.","Los atributos ausentes o inválidos en el corte quedan sin registro."],
    unconfirmedAttributes:["Origem dos atributos não confirmada neste corte.","Attribute source is unconfirmed at this cutoff.","Origen de los atributos sin confirmar en este corte."],
    growthReference:["Referência de crescimento","Growth reference","Referencia de crecimiento"],
    growthReferenceHelp:["Referência importada separada dos valores atuais. Não é usada para calcular evolução ou preencher atributos ausentes.","Imported reference kept separate from current values. It is not used to calculate development or fill missing attributes.","Referencia importada separada de los valores actuales. No se usa para calcular evolución ni completar atributos ausentes."],
    growthBaselineUnknown:["Data-base não informada","Baseline date not recorded","Fecha de referencia no registrada"],
    growthBaseline:["Data-base","Baseline date","Fecha de referencia"],
    recordedAtCutoff:["Registro no corte","Recorded at cutoff","Registro en el corte"],
    total:["Total","Total","Total"], per90:["Por 90 minutos","Per 90 minutes","Por 90 minutos"],
    mode:["Exibição","Display","Vista"], general:["Resumo geral do período","Whole-period summary","Resumen general del periodo"],
    filtered:["Atuações filtradas","Filtered appearances","Actuaciones filtradas"], profile:["Perfil no corte","Profile at cutoff","Perfil en el corte"],
    regularity:["Regularidade das notas","Rating consistency","Regularidad de notas"],
    coverage:["Cobertura completa e fontes","Full coverage and sources","Cobertura completa y fuentes"],
    small:["Amostra pequena","Small sample","Muestra pequeña"], missing:["Sem registro","Not recorded","Sin registro"],
    missing_components:["Componentes ausentes","Missing components","Componentes ausentes"],
    missing_minutes:["Sem minutos no mesmo MatchStats","No minutes in the same MatchStats","Sin minutos en el mismo MatchStats"],
    zero_denominator:["Denominador zero","Zero denominator","Denominador cero"],
    relative:["Diferença relativa","Relative difference","Diferencia relativa"],
    neutral:["Diferenças: jogador 1 − jogador 2. Sinal positivo não indica superioridade.","Differences: player 1 − player 2. A positive sign does not indicate superiority.","Diferencias: jugador 1 − jugador 2. Un signo positivo no indica superioridad."],
    sample:["Taxas usam somente minutos do mesmo MatchStats; menos de 5 jogos ou 450 minutos sinaliza amostra pequena.","Rates use minutes from the same MatchStats; fewer than 5 games or 450 minutes means a small sample.","Las tasas usan minutos del mismo MatchStats; menos de 5 partidos o 450 minutos indica muestra pequeña."],
    positionNote:["Posição observada identifica a atuação inteira; não comprova permanência na posição e não divide estatísticas entre posições.","Observed position identifies the whole appearance; it does not prove time in position or split statistics between positions.","La posición observada identifica la actuación completa; no demuestra permanencia ni divide estadísticas entre posiciones."],
    filtersNote:["Mês e competição definem o resumo geral. Posição, utilização e divisão restringem as atuações filtradas.","Month and competition define the whole-period summary. Position, usage and division restrict filtered appearances.","Mes y competición definen el resumen general. Posición, utilización y división restringen las actuaciones filtradas."],
    unavailable:["Indisponível nas fontes atuais","Unavailable in current sources","No disponible en las fuentes actuales"],
    limitations:["PlayStyles, PlayStyles+, funções/familiaridade tática, distâncias e finalizações sem pênalti não estão comprovados nas fontes atuais. Finalizações sem bola parada não substituem finalizações sem pênalti.","PlayStyles, PlayStyles+, tactical roles/familiarity, distances and non-penalty shot attempts are not supported by current sources. Non-set-piece shots are not non-penalty shots.","PlayStyles, PlayStyles+, funciones/familiaridad táctica, distancias y remates sin penalti no están acreditados en las fuentes actuales. Los remates sin balón parado no sustituyen remates sin penalti."],
    utilization:["Utilização","Usage","Utilización"], starter:["Titular","Starter","Titular"], substitute:["Reserva utilizado","Used substitute","Suplente utilizado"],
    opponentDivision:["Divisão do adversário","Opponent division","División del rival"], higher:["Divisão superior","Higher division","División superior"], same:["Mesma divisão","Same division","Misma división"], lower:["Divisão inferior","Lower division","División inferior"],
    unknown:["Sem classificação","Unclassified","Sin clasificación"], attack:["Ataque e criação","Attack and creation","Ataque y creación"], passing:["Passes","Passing","Pases"], possession:["Condução e posse","Dribbling and possession","Conducción y posesión"], defending:["Defesa e duelos","Defending and duels","Defensa y duelos"], discipline:["Disciplina","Discipline","Disciplina"], goalkeeping:["Goleiros","Goalkeeping","Porteros"], derived:["Indicadores derivados","Derived indicators","Indicadores derivados"],
    registeredPositions:["Posições cadastradas","Registered positions","Posiciones registradas"],
    financeUnavailable:["Estado do modelo indisponível neste corte","Model state unavailable at this cutoff","Estado del modelo no disponible en este corte"],
    age:["Idade","Age","Edad"], height:["Altura (cm)","Height (cm)","Altura (cm)"], weight:["Peso (kg)","Weight (kg)","Peso (kg)"], preferredFoot:["Pé dominante","Preferred foot","Pie dominante"], weakFoot:["Perna ruim","Weak foot","Pierna mala"], skillMoves:["Estrelas de drible","Skill moves","Filigranas"],
    right:["Direito","Right","Derecho"], left:["Esquerdo","Left","Izquierdo"], contract:["Vencimento do contrato","Contract expiry","Vencimiento del contrato"], market:["Valor de mercado","Market value","Valor de mercado"], wage:["Salário semanal","Weekly wage","Salario semanal"], estimate:["Estimativa Atlas","Atlas estimate","Estimación Atlas"], observed:["Contrato importado","Imported contract","Contrato importado"], evolution:["Evolução de GER/POT","OVR/POT development","Evolución de GRL/POT"], insufficientHistory:["Histórico insuficiente para evolução","Insufficient development history","Historial insuficiente para evolución"], attributes:["Atributos individuais","Individual attributes","Atributos individuales"], pace:["Velocidade","Pace","Ritmo"], shooting:["Finalização","Shooting","Tiro"], dribbling:["Condução","Dribbling","Regate"], physical:["Físico","Physical","Físico"],
games:["Atuações","Appearances","Actuaciones"], minutes:["Minutos","Minutes","Minutos"], ratedGames:["Jogos com nota","Rated matches","Partidos con nota"], meanMinutes:["Minutos por atuação","Minutes per appearance","Minutos por actuación"], meanRating:["Nota média","Average rating","Nota media"], medianRating:["Mediana","Median","Mediana"], ratingStdDev:["Desvio-padrão populacional","Population standard deviation","Desviación estándar poblacional"], bestRating:["Melhor nota","Best rating","Mejor nota"], worstRating:["Pior nota","Worst rating","Peor nota"], ratingAtLeast7:["Notas ≥ 7,0","Ratings ≥ 7.0","Notas ≥ 7,0"], ratingAtLeast8:["Notas ≥ 8,0","Ratings ≥ 8.0","Notas ≥ 8,0"], ratingAtLeast9:["Notas ≥ 9,0","Ratings ≥ 9.0","Notas ≥ 9,0"], ratingBelow65:["Notas < 6,5","Ratings < 6.5","Notas < 6,5"],
    goals_derived:["Gols","Goals","Goles"], npk_goals:["Gols sem pênalti","Non-penalty goals","Goles sin penalti"], assists:["Assistências","Assists","Asistencias"], npk_expected_goals:["NPK-xG","NPK-xG","NPK-xG"], expected_assists:["xA","xA","xA"], shots:["Finalizações","Shots","Remates"], shots_on_target:["Finalizações no alvo","Shots on target","Remates a puerta"], key_passes:["Passes decisivos","Key passes","Pases clave"],
    passes:["Passes tentados","Pass attempts","Pases intentados"], passes_completed:["Passes completos","Completed passes","Pases completados"], passes_incomplete_derived:["Passes incompletos","Incomplete passes","Pases incompletos"], passes_under_pressure:["Passes sob pressão","Passes under pressure","Pases bajo presión"], passes_completed_under_pressure:["Passes completos sob pressão","Completed passes under pressure","Pases completados bajo presión"], crosses_attempted:["Cruzamentos tentados","Cross attempts","Centros intentados"], crosses_delivered:["Cruzamentos completos","Completed crosses","Centros completados"],
    dribbles:["Dribles tentados","Dribble attempts","Regates intentados"], dribbles_completed:["Dribles completos","Completed dribbles","Regates completados"], possession_lost:["Perdas de posse","Possession lost","Pérdidas de posesión"], possession_won:["Recuperações de posse","Possession won","Recuperaciones de posesión"], tackles:["Desarmes","Tackles","Entradas"], interceptions:["Interceptações","Interceptions","Intercepciones"], blocks:["Bloqueios","Blocks","Bloqueos"], clearances:["Cortes","Clearances","Despejes"],
    offense_duels_attempted:["Duelos ofensivos tentados","Offensive duels attempted","Duelos ofensivos intentados"], offense_duels_won:["Duelos ofensivos vencidos","Offensive duels won","Duelos ofensivos ganados"], defense_duels_attempted:["Duelos defensivos tentados","Defensive duels attempted","Duelos defensivos intentados"], defense_duels_won:["Duelos defensivos vencidos","Defensive duels won","Duelos defensivos ganados"], aerial_duels_attempted:["Duelos aéreos tentados","Aerial duels attempted","Duelos aéreos intentados"], aerial_duels_won:["Duelos aéreos vencidos","Aerial duels won","Duelos aéreos ganados"],
    fouls_committed:["Faltas cometidas","Fouls committed","Faltas cometidas"], fouls_won:["Faltas sofridas","Fouls won","Faltas recibidas"], yellow_card_events:["Cartões amarelos","Yellow cards","Tarjetas amarillas"], red_dismissals:["Expulsões","Red cards","Expulsiones"], saves:["Defesas","Saves","Paradas"], goals_conceded:["Gols sofridos","Goals conceded","Goles encajados"], penalty_saves:["Defesas de pênaltis","Penalty saves","Penaltis parados"], dives_at_feet:["Saídas aos pés","Dives at feet","Salidas a los pies"], saving_crosses:["Intervenções em cruzamentos","Cross interventions","Intervenciones en centros"],
    shot_accuracy:["Finalizações no alvo (%)","Shots on target (%)","Remates a puerta (%)"], pass_accuracy:["Precisão geral de passe","Overall pass accuracy","Precisión general de pase"], pressure_pass_accuracy:["Precisão de passe sob pressão","Pass accuracy under pressure","Precisión de pase bajo presión"], cross_accuracy:["Acerto de cruzamentos","Cross accuracy","Precisión de centros"], dribble_success:["Acerto de dribles","Dribble success","Éxito de regates"], offense_duel_success:["Duelos ofensivos vencidos (%)","Offensive duels won (%)","Duelos ofensivos ganados (%)"], defense_duel_success:["Duelos defensivos vencidos (%)","Defensive duels won (%)","Duelos defensivos ganados (%)"], aerial_duel_success:["Duelos aéreos vencidos (%)","Aerial duels won (%)","Duelos aéreos ganados (%)"], save_success:["Aproveitamento de defesas","Save success","Porcentaje de paradas"],
    goal_involvements:["Gols + assistências","Goals + assists","Goles + asistencias"], npkxg_plus_xa:["NPK-xG + xA","NPK-xG + xA","NPK-xG + xA"], finishing_balance:["Gols sem pênalti − NPK-xG","Non-penalty goals − NPK-xG","Goles sin penalti − NPK-xG"], assist_balance:["Assistências − xA","Assists − xA","Asistencias − xA"], goal_conversion:["Conversão de finalizações em gols","Shot-to-goal conversion","Conversión de remates en goles"], xa_per_key_pass:["xA por passe decisivo","xA per key pass","xA por pase clave"], minutes_per_goal:["Minutos por gol","Minutes per goal","Minutos por gol"], minutes_per_assist:["Minutos por assistência","Minutes per assist","Minutos por asistencia"], minutes_per_involvement:["Minutos por participação em gol","Minutes per goal involvement","Minutos por participación en gol"], pressure_accuracy_gap:["Precisão sob pressão − geral","Under-pressure − overall accuracy","Precisión bajo presión − general"], minutes_played:["Minutos no MatchStats","MatchStats minutes","Minutos en MatchStats"],
};

function comparisonWord(key: string): string {
    const index = atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0;
    return comparisonVocabulary[key]?.[index] || key;
}

function comparisonSigned(value: number | null | undefined, suffix = ""): string {
    return value == null ? "–" : `${value > 0 ? "+" : ""}${num(value, 2)}${suffix}`;
}

function comparisonResults(result: JsonRecord, competitionName: string, mode = "per90"): string {
    const labels = comparisonLabels(), copy = comparisonCopy(), word = comparisonWord;
    const players = result.players as JsonRecord[];
    const overallLabel=atlasLanguage()==="pt-BR"?"GER":atlasLanguage()==="es-ES"?"GRL":"OVR";
    const plainTable = (headings: string[], rows: string[]) => table(headings.map(label => ({label, sortable:false})), rows, "comparison-table");
    const namedColumns = [labels.metric, ...players.map(p => p.display_name || String(p.player_ea_id))];
    const summaryRows = ["games", "minutes", "ratedGames", "meanRating", "meanMinutes"];
    const summary = (filtered: boolean) => `<section class="card pad comparison-summary"><h2>${word(filtered ? "filtered" : "general")}</h2>
        ${plainTable(namedColumns, summaryRows.map(key => `<tr><th scope="row">${word(key)}</th>${players.map(p => {
            const sample = filtered ? p.filteredSummary : p.generalSummary;
            const value = key === "minutes" ? appearanceNumber(sample?.[key]) : num(sample?.[key], key.startsWith("mean") ? 2 : 0);
            return `<td>${value}${key === "meanMinutes" ? `<small class="table-subline">n = ${num(sample?.minutesGames)}</small>` : ""}</td>`;
        }).join("")}</tr>`))}</section>`;
    const header = `<section class="card pad comparison-heading"><h2>${esc(comparisonMonth(result.month))}</h2><p>${esc(competitionName)} · ${dateText(result.careerDate)}</p>
        <div class="comparison-facts"><span>${copy.fixtures} <b>${num(result.fixtureCount)}</b></span><span>${copy.gamesTogether} <b>${num(result.sharedFixtures.length)}</b></span>
        <span>${word("filtered")} · ${copy.gamesTogether} <b>${num(result.sharedFilteredFixtures?.length)}</b></span></div>
        <div class="grid two-col">${players.map(p => `<div class="comparison-player-heading"><h3>${playerLink(p.player_ea_id,p.display_name)}</h3><p>${esc(pos(p.registered_position))} · ${positionFamilyText(p.positionFamily)} · ${num(p.overall)} ${overallLabel} · ${num(p.potential)} POT</p>
            <p>${num(p.filteredSummary?.games)} ${labels.games} · ${appearanceNumber(p.filteredSummary?.minutes)} min · ${num(p.filteredSummary?.detailGames)} MatchStats (${appearanceNumber(p.filteredSummary?.detailMinutes)} min)</p></div>`).join("")}</div>
        <p class="data-note">${word("filtersNote")}</p><p class="data-note">${esc(copy.sources)}</p></section>`;
    const profileRows: [string, (p: JsonRecord) => string][] = [
        ...["age","height","weight","weakFoot","skillMoves"].map(key => [word(key),(p: JsonRecord)=>num(p.profile?.[key])] as [string,(p: JsonRecord)=>string]),
        [word("preferredFoot"), p=> p.profile?.preferredFoot === 1 ? word("right") : p.profile?.preferredFoot === 2 ? word("left") : word("missing")],
        [word("registeredPositions"), p=>(p.profile?.positions || []).map((x:string)=>pos(x)).join(" / ") || "–"],
        [word("contract"),p=>esc(p.profile?.contractUntil || "–")],
        [word("market"),p=>p.profile?.finance?.marketValue == null ? `${word("missing")}<small class="table-subline">${word("financeUnavailable")}</small>` : `${money(p.profile.finance.marketValue)}<small class="table-subline">${word("estimate")} · ${esc(p.profile.finance.modelId)} · ${dateText(p.profile.careerDate)}</small>`],
        [word("wage"),p=>p.profile?.finance?.weeklyWage == null ? word("missing") : `${money(p.profile.finance.weeklyWage)}<small class="table-subline">${word(p.profile.finance.wageSource === "snapshot_contract" ? "observed" : "estimate")} · ${dateText(p.profile.careerDate)}</small>`],
        [word("evolution"),p=> {const e=p.profile?.evolution; return !e || e.observations < 2 ? word("insufficientHistory") : `${comparisonSigned(e.overallDelta)} ${overallLabel} · ${comparisonSigned(e.potentialDelta)} POT<small class="table-subline">${dateText(e.first.date)} → ${dateText(e.last.date)}</small>`;}],
    ];
    const profile = `<details class="card pad comparison-profile" data-history-detail="comparison-profile"><summary>${word("profile")} · ${dateText(result.careerDate)}</summary>${plainTable(namedColumns,profileRows.map(([label,format])=>`<tr><th scope="row">${esc(label)}</th>${players.map(p=>`<td>${format(p)}</td>`).join("")}</tr>`))}
        ${comparisonAttributes(players, plainTable, namedColumns)}</details>`;
    const regularityRows = ["medianRating","ratingStdDev","bestRating","worstRating","ratingAtLeast7","ratingAtLeast8","ratingAtLeast9","ratingBelow65"];
    const regularity = `<section class="card pad comparison-rates"><h2>${word("regularity")}</h2>${plainTable([...namedColumns,copy.delta,word("relative")],regularityRows.map(key=>{
        const values=players.map(p=>p.filteredSummary?.[key] ?? null), percent=key.startsWith("ratingAt") || key === "ratingBelow65";
        const delta=values.every(x=>x!=null)?values[0]-values[1]:null;
        const observed = key === "bestRating" || key === "worstRating";
        return `<tr><th scope="row">${word(key)}</th>${values.map(x=>`<td>${x==null?word("missing"):observed?appearanceNumber(x):num(x,2)+(percent?" %":"")}</td>`).join("")}<td>${comparisonSigned(delta,percent?" p.p.":"")}</td><td>${comparisonSigned(delta!=null&&values[1]>0?100*delta/values[1]:null," %")}</td></tr>`;
    }))}</section>`;
    const metricRows=result.metrics as JsonRecord[];
    const groups=[...new Set(metricRows.map(row=>row.group))];
    const metrics=groups.map(group=>`<details class="card pad comparison-rates" data-history-detail="comparison-group-${group}"${["attack","derived","passing"].includes(group)?" open":""}><summary>${word(group)}</summary>
        ${plainTable([...namedColumns,copy.delta,word("relative")],metricRows.filter(row=>row.group===group).map(row=>{
            const field=row.kind === "count" ? mode : "total";
            const diff=row.differences[field];
            const unit=row.kind === "percent"?" %":row.kind === "pp"?" p.p.":row.kind === "minutes"?" min":"";
            return `<tr><th scope="row">${word(row.metric)}${row.kind === "count" && mode === "per90" ? " /90":""}</th>${row.values.map((value:JsonRecord,index:number)=>{
                const coverage=field === "per90"?value.rateCoverage:value, baseline=players[index].filteredSummary;
                const exceptional=coverage.games!==baseline?.detailGames || coverage.minutes!==baseline?.detailMinutes;
                const reason=field === "per90"?value.rateReason:value.reason;
                const formatted = row.metric === "minutes_played" ? appearanceNumber(value[field]) : num(value[field],2);
                return `<td>${value[field]==null?`<span title="${esc(word(reason || "missing_components"))}">${word("missing")}</span>`:formatted+unit}
                    ${exceptional?`<small class="table-subline">${num(coverage.games)} ${labels.games} · ${appearanceNumber(coverage.minutes)} min</small>`:""}
                    ${coverage.smallSample?`<small class="comparison-small">${word("small")}</small>`:""}
                    ${value.denominator!=null?`<small class="table-subline">n = ${num(value.denominator,2)}</small>`:""}</td>`;
            }).join("")}<td>${comparisonSigned(diff.absolute,row.kind==="percent"||row.kind==="pp"?" p.p.":unit)}</td><td>${comparisonSigned(diff.relative," %")}</td></tr>`;
        }))}</details>`).join("");
    const coverage=`<details class="card pad comparison-coverage" data-history-detail="comparison-coverage"><summary>${word("coverage")}</summary>${plainTable(namedColumns,metricRows.map(row=>`<tr><th scope="row">${word(row.metric)}</th>${row.values.map((value:JsonRecord)=>`<td><p>MatchStats · ${num(value.games)} ${labels.games} · ${appearanceNumber(value.minutes)} min</p><p>/90 · ${num(value.rateCoverage.games)} ${labels.games} · ${appearanceNumber(value.rateCoverage.minutes)} min</p>
        <small>${value.components.map((key:string)=>esc(word(key))).join(" + ")}</small>${value.reason?`<p>${word(value.reason)}</p>`:""}${value.rateReason&&value.rateReason!==value.reason?`<p>/90: ${word(value.rateReason)}</p>`:""}
        <p>${value.fixtures.map((id:number)=>matchLink(id, result.players.flatMap((p:JsonRecord)=>p.appearances).find((a:JsonRecord)=>a.fixture_id===id)?.date || String(id))).join(" · ") || "–"}</p>
        <small>/90: ${value.rateCoverage.fixtures.map((id:number)=>matchLink(id,String(id))).join(" · ") || "–"}</small></td>`).join("")}</tr>`))}
        <p class="data-note">${word("positionNote")}</p></details>`;
    const appearances=players.map(p=>`<details class="card pad" data-history-detail="comparison-${p.player_ea_id}"><summary>${esc(p.display_name)} · ${word("filtered")}</summary>
        <p>${word("unknown")}: ${tr("observedPosition")} ${num(p.unknownCounts.position)} · ${word("utilization")} ${num(p.unknownCounts.utilization)} · ${word("opponentDivision")} ${num(p.unknownCounts.opponentDivision)}</p>
        ${plainTable([labels.date,labels.match,tr("observedPosition"),word("utilization"),word("opponentDivision"),word("minutes"),tr("matchRating")],p.filteredAppearances.map((row:JsonRecord)=>{
            const detailedMinutes = row.minutesSource === "matchstats";
            const detailedRating = row.ratingSource === "matchstats";
            const minutes = appearanceValue(detailedMinutes ? row.historyMinutes : row.minutes, detailedMinutes ? row.minutes : null, true);
            const rating = appearanceValue(detailedRating ? row.historyRating : row.rating, detailedRating ? row.rating : null, true);
            return `<tr><td>${dateText(row.date)}</td><td>${matchLink(row.fixture_id,`${row.home_team_name} × ${row.away_team_name}`,row.observationSnapshotId)}<small class="table-subline">${esc(row.competition_name)}</small></td>
                <td>${row.position?esc(pos(row.position)):word("missing")}</td><td>${word(row.utilization||"unknown")}</td><td>${word(row.opponentDivision||"unknown")}</td><td>${minutes}</td><td>${rating}</td></tr>`;
        })) || labels.empty}</details>`).join("");
    return `${header}<div class="grid two-col">${summary(false)}${summary(true)}</div>${profile}${regularity}
        <div class="comparison-controls"><label class="page-filter"><span>${word("mode")}</span><select data-comparison-mode>${temporalOption("per90",word("per90"),mode)}${temporalOption("total",word("total"),mode)}</select></label><p>${word("neutral")}</p></div>
        <p class="data-note">${word("sample")}</p>${metrics}${coverage}<div class="grid two-col comparison-appearances">${appearances}</div><p class="data-note">${word("limitations")}</p>`;
}

function comparisonAttributes(players: JsonRecord[], plainTable: (headings:string[],rows:string[])=>string, headings:string[]): string {
    const names: Record<string,[string,string,string]> = {
        acceleration:["Aceleração","Acceleration","Aceleración"],sprint_speed:["Pique","Sprint speed","Velocidad"],agility:["Agilidade","Agility","Agilidad"],balance:["Equilíbrio","Balance","Equilibrio"],reactions:["Reações","Reactions","Reacciones"],ball_control:["Controle de bola","Ball control","Control de balón"],dribbling:["Drible","Dribbling","Regate"],composure:["Compostura","Composure","Compostura"],finishing:["Finalização","Finishing","Definición"],shot_power:["Força do chute","Shot power","Potencia de tiro"],long_shots:["Chutes de longe","Long shots","Tiros lejanos"],volleys:["Voleios","Volleys","Voleas"],penalties:["Pênaltis","Penalties","Penaltis"],positioning:["Posicionamento ofensivo","Attacking positioning","Posicionamiento ofensivo"],vision:["Visão","Vision","Visión"],crossing:["Cruzamento","Crossing","Centros"],free_kick_accuracy:["Cobrança de falta","Free kick accuracy","Precisión de faltas"],short_passing:["Passe curto","Short passing","Pase corto"],long_passing:["Passe longo","Long passing","Pase largo"],curve:["Curva","Curve","Efecto"],interceptions:["Interceptação","Interceptions","Intercepciones"],heading_accuracy:["Cabeceio","Heading accuracy","Precisión de cabeza"],defensive_awareness:["Consciência defensiva","Defensive awareness","Conciencia defensiva"],standing_tackle:["Desarme em pé","Standing tackle","Entrada normal"],sliding_tackle:["Carrinho","Sliding tackle","Entrada deslizante"],jumping:["Impulsão","Jumping","Salto"],stamina:["Fôlego","Stamina","Resistencia"],strength:["Força","Strength","Fuerza"],aggression:["Agressividade","Aggression","Agresividad"],gk_diving:["Elasticidade","GK diving","Estirada"],gk_handling:["Manejo","GK handling","Paradas"],gk_kicking:["Reposição","GK kicking","Saque"],gk_reflexes:["Reflexos","GK reflexes","Reflejos"],gk_positioning:["Posicionamento","GK positioning","Colocación"]
    };
    const index=atlasLanguage()==="en-GB"?1:atlasLanguage()==="es-ES"?2:0;
    const currentConfirmed=(p:JsonRecord)=>p.profile?.attributeProvenance?.current?.source==="player_states.raw_json"
        && p.profile.attributeProvenance.current.snapshotId===p.profile.snapshotId;
    const growthConfirmed=(p:JsonRecord)=>p.profile?.attributeProvenance?.growth?.source==="player_growth_states.raw_json"
        && p.profile.attributeProvenance.growth.recordedSnapshotId===p.profile.snapshotId;
    const renderGroups=(field:string,confirmed:(p:JsonRecord)=>boolean,onlyRecorded:boolean)=>{
        const groups=[...new Set(players.flatMap(p=>Object.keys(p.profile?.[field]||{})))];
        return groups.map(group=>{
            const fields=[...new Set(players.flatMap(p=>Object.keys(p.profile?.[field]?.[group]||{})))];
            const keys=onlyRecorded?fields.filter(key=>players.some(p=>confirmed(p)&&p.profile?.[field]?.[group]?.[key]!=null)):fields;
            return keys.length?`<h3>${comparisonWord(group)}</h3>${plainTable(headings,keys.map(key=>`<tr><th scope="row">${esc(names[key]?.[index]||key)}</th>${players.map(p=>`<td>${num(confirmed(p)?p.profile?.[field]?.[group]?.[key]:null)}</td>`).join("")}</tr>`))}`:"";
        }).join("");
    };
    const growthTables=renderGroups("growthAttributes",growthConfirmed,true);
    const growth=growthTables?`<details data-history-detail="comparison-growth-attributes"><summary>${comparisonWord("growthReference")}</summary>
        <p class="data-note">${comparisonWord("growthReferenceHelp")}</p>
        ${players.map(p=>{const source=p.profile?.attributeProvenance?.growth;return `<p class="data-note"><strong>${esc(p.display_name)}</strong> · ${growthConfirmed(p)?`${source.baselineDate?`${comparisonWord("growthBaseline")}: ${dateText(source.baselineDate)}`:comparisonWord("growthBaselineUnknown")} · ${comparisonWord("recordedAtCutoff")}: ${dateText(source.recordedCareerDate)}`:comparisonWord("missing")}</p>`;}).join("")}
        ${growthTables}</details>`:"";
    return `<details data-history-detail="comparison-attributes"><summary>${comparisonWord("currentAttributes")}</summary>
        <p class="data-note">${comparisonWord("currentAttributeHelp")}${players.every(currentConfirmed)?"":` ${comparisonWord("unconfirmedAttributes")}`}</p>
        ${renderGroups("attributes",currentConfirmed,false)}${growth}</details>`;
}

async function renderPlayerComparison(isCurrent: () => boolean) {
    const labels = comparisonLabels(), copy = comparisonCopy();
    const snapshot = currentSnapshot();
    if (!snapshot) return;
    const routeData = state.routeData;
    const base = `/api/snapshots/${snapshot.id}/player-comparison`;
    const source = await api<JsonRecord>(base);
    if (!isCurrent()) return;
    const roster = source.players as CompareRosterPlayer[];
    const months = source.months as string[];
    const competitions = source.competitions as {id:number;name:string}[];
    const competitionLabel = (id: string) => competitions.find(item => String(item.id) === id)?.name || tr("everyCompetition");
    const registered = (player: CompareRosterPlayer) => canonicalPosition(player.registered_position);
    const observedPositions = Object.values(positionById).sort((a,b)=>positionOrder(a)-positionOrder(b));
    const positions = [...new Set(roster.map(registered).filter(Boolean))].sort((a, b) => positionOrder(a) - positionOrder(b));
    const knownPlayer = (id: any) => roster.some(player => player.player_ea_id === Number(id)) ? Number(id) : 0;
    const normalize = (input: JsonRecord): ComparisonDraft => {
        const first = knownPlayer(input.first);
        const second = knownPlayer(input.second);
        return {first, second: first === second ? 0 : second, month: months.includes(input.month) ? input.month : "",
            competition: competitions.some(item => String(item.id) === String(input.competition)) ? String(input.competition) : "",
            position: observedPositions.includes(input.position) ? String(input.position) : "",
            utilization: ["starter","substitute"].includes(input.utilization) ? input.utilization : "",
            opponentDivision: ["higher","same","lower"].includes(input.opponentDivision) ? input.opponentDivision : ""};
    };
    const initial = normalize(routeData.draft || routeData);
    const previous = routeData.applied;
    const remembered = normalize(previous || {});
    const canRestore = previous && remembered.first && remembered.second
        && remembered.month === previous.month && remembered.competition === previous.competition;
    let applied = canRestore ? {...remembered} : null;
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
            <label class="page-filter"><span>${tr("observedPosition")}</span><select name="position">${temporalOption("", labels.all, initial.position)}${observedPositions.map(p=>temporalOption(p,pos(p),initial.position)).join("")}</select></label>
            <label class="page-filter"><span>${comparisonWord("utilization")}</span><select name="utilization">${temporalOption("",labels.all,initial.utilization)}${["starter","substitute"].map(v=>temporalOption(v,comparisonWord(v),initial.utilization)).join("")}</select></label>
            <label class="page-filter"><span>${comparisonWord("opponentDivision")}</span><select name="opponentDivision">${temporalOption("",labels.all,initial.opponentDivision)}${["higher","same","lower"].map(v=>temporalOption(v,comparisonWord(v),initial.opponentDivision)).join("")}</select></label>
            <button type="submit" class="button primary">${labels.action}</button>
            <button type="button" class="button" data-comparison-swap>${copy.swap}</button>
            <p role="status" class="comparison-message" hidden></p>
        </form>
        <div id="playerComparisonResults" tabindex="-1" aria-busy="false"></div>`}
    </div>`;
    if (roster.length < 2) return;
    const form = $<HTMLFormElement>("#playerCompareForm", content);
    const output = $<HTMLElement>("#playerComparisonResults", content);
    const field = (name: string) => form.elements.namedItem(name) as HTMLSelectElement;
    const message = $<HTMLElement>(".comparison-message", form);
    const swap = $<HTMLButtonElement>("[data-comparison-swap]", form);
    const read = () => ({
        first: Number(field("first").value), second: Number(field("second").value),
        month: field("month").value, competition: field("competition").value,
        position: field("position").value, utilization: field("utilization").value, opponentDivision: field("opponentDivision").value,
    });
    const fill = (first: number, second: number) => {
        const selected = field("filter").value;
        const options = (id: number, other: number) => temporalOption("", labels.choose, id || "") + roster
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
        if (entry?.route === "player-comparison") entry.data = {...routeData};
    };
    const noteDraft = () => {
        const draft = read();
        const changed = applied && (Object.keys(draft) as (keyof ComparisonDraft)[]).some(key => draft[key] !== applied?.[key]);
        message.textContent = changed ? copy.draft : "";
        message.hidden = !changed;
    };
    let request = 0;
    const load = async (selection: ComparisonDraft & {position: string}, focus: "results" | "position" | "" = "") => {
        const perfRun = beginPerformanceRun("comparison-results");
        const version = ++request;
        const stillHere = () => version === request && isCurrent() && output.isConnected;
        output.setAttribute("aria-busy", "true");
        output.innerHTML = `<p role="status" class="muted">${copy.pending}</p>`;
        try {
            const params = new URLSearchParams({...selection, first: String(selection.first), second: String(selection.second)});
            const data = await api<JsonRecord>(`${base}?${params}`);
            if (!stillHere()) return;
            const paint = () => {
                const open = Array.from(output.querySelectorAll<HTMLDetailsElement>("details[data-history-detail][open]")).map(d=>d.dataset.historyDetail);
                const painted = !!output.querySelector("[data-comparison-mode]");
                output.innerHTML = comparisonResults(data, competitionLabel(selection.competition), displayMode);
                if (painted) output.querySelectorAll<HTMLDetailsElement>("details[data-history-detail]").forEach(d=>d.open=open.includes(d.dataset.historyDetail));
                bindPlayerAndMatchLinks(output);
                bindSortableTables(output);
                const mode = output.querySelector<HTMLSelectElement>("[data-comparison-mode]");
                if (mode) mode.onchange = () => {displayMode=mode.value === "total"?"total":"per90"; save(); paint(); output.querySelector<HTMLSelectElement>("[data-comparison-mode]")?.focus({preventScroll:true});};
            };
            paint();
            if (focus === "results") output.focus();
            firstPerformanceData(perfRun);
            finishPerformanceRun(perfRun);

        } catch {
            if (!stillHere()) return;
            output.innerHTML = `<div class="card pad"><p role="alert">${copy.error}</p>
                <button type="button" class="button" data-comparison-retry>${copy.retry}</button></div>`;
            const retry = $<HTMLButtonElement>("[data-comparison-retry]", output);
            retry.onclick = () => { void load(selection, "results"); };
            if (focus) retry.focus();
            finishPerformanceRun(perfRun, "error", true);
        } finally {
            if (stillHere()) output.setAttribute("aria-busy", "false");
        }
    };
    const editPair = (first: number, second: number) => {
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
        applied = {...draft};
        save();
        noteDraft();
        void load(applied, "results");
    };
    if (applied) {
        noteDraft();
        await load(applied);
    } else output.innerHTML = `<p class="muted">${previous ? copy.unavailableSelection : labels.prompt}</p>`;
}
