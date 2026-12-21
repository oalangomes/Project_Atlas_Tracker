async function renderContracts(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/contracts`);
    if (!isCurrent()) return;
    const structure = d.wageStructure || {distribution:[],byPosition:[],topEarners:[],risks:[]};
    const distribution = (structure.distribution || []).map((row:any)=>({...row,season_label:row.label}));
    content.innerHTML = `<div class="content-inner wide">${pageHead("Contracts & wage structure", `Snapshot ${dateText(d.snapshot.career_date)} · imported FC26 contracts only`)}
      <div class="grid metrics">${metric("Contracts", num(d.summary.count), `${num(d.summary.missing_count)} without a wage value`)}${metric("Weekly payroll", money(d.summary.weekly_wage), "managed club export scope", "green")}${metric("Annual payroll", money(d.summary.annual_wage), "52 weeks", "blue")}${metric("Average", money(d.summary.average_wage), `Median ${money(d.summary.median_wage)}`)}${metric("Highest wage", money(d.summary.highest_wage), `lowest ${money(d.summary.lowest_wage)}`, "amber")}${metric("Top-five share", `${num(d.summary.top_five_share,1)} %`, "share of total payroll")}</div>
      <div class="data-note">${esc(structure.sourceLabel || "Imported wages from contracts.csv only")}. Estimated wages for other clubs are never mixed into this table.</div>
      <div class="grid two-col analysis-grid"><section class="card pad"><div class="card-title-row"><h3 class="card-title">Wage distribution</h3><span>players per band</span></div>${simpleBarChart(distribution,[{key:"count",label:"Players"}])}</section><section class="card"><header class="card-header"><h2>Payroll by position group</h2></header>${table([{label:"Group"},{label:"Players",cls:"num"},{label:"Known",cls:"num"},{label:"Total",cls:"num"},{label:"Average",cls:"num"},{label:"Share",cls:"num"}], (structure.byPosition || []).map((row:any)=>`<tr><td><strong>${esc(row.group)}</strong></td><td class="num">${num(row.count)}</td><td class="num">${num(row.known_count)}</td><td class="num">${money(row.weekly_wage)}</td><td class="num">${row.average_wage == null ? "–" : money(row.average_wage)}</td><td class="num">${num(row.share,1)} %</td></tr>`))}</section></div>
      <div class="grid split-65"><section class="card"><header class="card-header"><h2>Top earners</h2><span>read-only imported contract data</span></header>${table([{label:"Player"},{label:"Pos.",cls:"center"},{label:"Age",cls:"num"},{label:"OVR",cls:"center"},{label:"Est. market value",cls:"num"},{label:"Apps",cls:"num"},{label:"Wage",cls:"num"},{label:"Share",cls:"num"}], (structure.topEarners || []).map((c:any)=>`<tr><td>${playerLink(c.player_ea_id,c.display_name)}</td><td class="center">${positionBadge(c.primary_position)}</td><td class="num">${c.age == null ? "–" : num(c.age)}</td><td class="center">${overallBadge(c.overall)}</td><td class="num" title="Project Atlas Tracker estimate">${money(c.market_value)}</td><td class="num">${num(c.appearances)}</td><td class="num"><b>${money(c.wage)}</b></td><td class="num">${d.summary.weekly_wage ? `${num(Number(c.wage||0)/Number(d.summary.weekly_wage)*100,1)} %` : "–"}</td></tr>`))}</section><aside class="grid"><section class="card pad"><h3 class="card-title">Contract watchlist</h3><div class="list">${(structure.risks || []).map((r:any)=>`<div class="list-row"><div class="list-main">${playerLink(r.player_ea_id,r.display_name)}<small>${esc((r.reasons || []).join(" · "))}</small></div><div class="list-value"><strong>${money(r.wage)}</strong><small>${r.duration_months == null ? "Term unknown" : `${num(r.duration_months)} months`}</small></div></div>`).join("") || '<span class="muted">No short-term/high-wage combination detected.</span>'}</div></section></aside></div>
      <section class="card"><header class="card-header"><h2>All contracts</h2><span>snapshot values</span></header>${table([
        { label: "Player" }, { label: "Age", cls: "center" }, { label: "Pos.", cls: "center" }, { label: "OVR", cls: "center" }, { label: "Role" },
        { label: "Wage", cls: "num" }, { label: "Term", cls: "num" }, { label: "Valid until", cls: "center" }, { label: "Signing bonus", cls: "num" }
      ], d.contracts.map((c: any) => `<tr>
        <td><div class="player-line">${playerPortrait(c.media, c.display_name || c.raw?.display_name, "table-portrait")}<div class="player-line-copy">${playerLink(c.player_ea_id, c.display_name || c.raw?.display_name)}<small>#${num(c.jersey_number)}</small></div></div></td>
        <td class="center" data-sort="${c.age ?? 999}">${c.age == null ? "–" : num(c.age)}</td><td class="center" data-sort="${positionOrder(c.primary_position, c.primary_position_id)}">${positionBadge(c.primary_position)}</td><td class="center">${overallBadge(c.overall)}</td>
        <td>${esc(contractSquadRoleText(c.player_role_raw, c.player_role_label || "Not available"))}<small class="raw-hint">Raw value ${c.player_role_raw ?? "–"}</small></td><td class="num"><b>${c.wage == null ? "–" : money(c.wage)}</b></td><td class="num">${c.duration_months == null ? "–" : `${num(c.duration_months)} months`}</td><td class="center">${esc(c.contract_valid_until || "–")}</td><td class="num">${c.raw?.signon_bonus ? money(c.raw.signon_bonus) : "–"}</td>
      </tr>`))}</section>
    </div>`;
}

function seasonPicker(options: any[], selected: number, attr: string): string {
    return `<label class="page-filter"><span>Season</span><select ${attr}>${options.map((option: any) => `<option value="${option.season_index}" ${Number(option.season_index) === Number(selected) ? "selected" : ""}>${esc(option.label)}${option.is_current ? " · current" : ""}</option>`).join("")}</select></label>`;
}

function movementSourceBadge(item: any): string {
    const rawLabel = item.source_label || (item.source === "manual" ? "Manual" : item.source === "snapshot" ? "Imported" : "Derived");
    const translations: Record<string,string> = {
        "Abgeleitet": "Derived", "Beobachtet": "Observed", "Abgeleitet + beobachtet": "Derived + observed",
        "Importiert": "Imported", "Nachgetragen": "Manually added", "Vollzogen": "Completed"
    };
    const label = translations[String(rawLabel)] || String(rawLabel);
    const tone = item.source === "manual" ? "good" : String(item.source || "").includes("presigned") ? "blue" : "";
    return statusBadge(label, tone);
}

async function renderLoans(isCurrent: () => boolean) {
    const fallbackSeason = Number(currentSnapshot()?.season_index ?? 0);
    const selected = state.movementSeasonIndex ?? fallbackSeason;
    const d = await api(`/api/snapshots/${state.snapshotId}/loans?season_index=${selected}`);
    if (!isCurrent()) return;
    state.movementSeasonIndex = Number(d.seasonIndex);
    const scope = state.loanScope || "club";
    const loanCard = (l: any, direction: any) => `<article class="movement-card">
      <div class="movement-player">${playerPortrait(l.media, l.display_name || l.raw?.display_name, "movement-portrait")}<div>${l.player_ea_id ? playerLink(l.player_ea_id, l.display_name || l.raw?.display_name) : `<strong>${esc(l.display_name || "Unknown player")}</strong>`}<small>${l.primary_position ? positionBadge(l.primary_position) : ""} ${l.overall ? overallBadge(l.overall) : ""}</small></div></div>
      <div class="movement-route"><div>${identityLogo(l.parentIdentity, l.parent_team_name, "movement-logo")}${l.parent_team_ea_id ? clubLink(l.parent_team_ea_id, l.parent_team_name || l.raw?.parent_team_name) : esc(l.parent_team_name || "–")}</div><span class="movement-arrow">→</span><div>${identityLogo(l.loanIdentity, l.loan_team_name, "movement-logo")}${l.loan_team_ea_id ? clubLink(l.loan_team_ea_id, l.loan_team_name || l.raw?.loan_team_name) : esc(l.loan_team_name || "–")}</div></div>
      <footer><span>${direction || "Loan"}</span><strong>${l.loan_end_date ? `until ${dateText(l.loan_end_date)}` : l.date ? `from ${dateText(l.date)}` : "Unknown period"}</strong>${l.is_loan_to_buy ? statusBadge("Purchase option", "amber") : ""}${movementSourceBadge(l)}</footer>
    </article>`;
    const ownBody = `<div class="grid two-col"><section class="card"><header class="card-header"><h2>Loans in</h2></header><div class="card-body movement-list">${d.incoming.length ? d.incoming.map((l: any) => loanCard(l, "Loan in")).join("") : '<span class="muted">No loans in this season.</span>'}</div></section><section class="card"><header class="card-header"><h2>Loans out</h2></header><div class="card-body movement-list">${d.outgoing.length ? d.outgoing.map((l: any) => loanCard(l, "Loan out")).join("") : '<span class="muted">No loans out this season.</span>'}</div></section></div>`;
    const allBody = `<section class="card">${table([{ label: "Player" }, { label: "Parent club" }, { label: "Loan club" }, { label: "Start" }, { label: "End" }, { label: "Source" }], d.all.map((l: any) => `<tr><td>${l.player_ea_id ? playerLink(l.player_ea_id, l.display_name) : `<strong>${esc(l.display_name)}</strong>`}</td><td>${l.parent_team_ea_id ? clubLink(l.parent_team_ea_id, l.parent_team_name) : esc(l.parent_team_name || "–")}</td><td>${l.loan_team_ea_id ? clubLink(l.loan_team_ea_id, l.loan_team_name) : esc(l.loan_team_name || "–")}</td><td>${l.date ? dateText(l.date) : "–"}</td><td>${l.loan_end_date ? dateText(l.loan_end_date) : "–"}</td><td>${movementSourceBadge(l)}</td></tr>`))}</section>`;
    content.innerHTML = `<div class="content-inner wide">${pageHead("Loans", `Loan activity for season ${esc(d.seasonLabel || String(Number(d.seasonIndex) + 1))}`, `<button class="button" data-route="transfers">Transfers</button>`)}
      <div class="page-filter-bar">${seasonPicker(d.seasonOptions, d.seasonIndex, "data-movement-season")}</div>
      <div class="grid metrics">${metric("Loans in", num(d.summary.incoming), "players at your club", "green")}${metric("Loans out", num(d.summary.outgoing), "players at other clubs", "blue")}${metric("Imported", num(d.summary.imported), "snapshot observations")}${metric("Manual", num(d.summary.manual), "added manually", "amber")}</div>
      ${d.summaryScope === "visible_records" ? `<p class="muted">${esc(tr("loanSummaryScope"))}</p>` : ""}
      <div class="segmented page-tabs"><button data-loan-scope="club" class="${scope === "club" ? "active" : ""}">Your club</button><button data-loan-scope="all" class="${scope === "all" ? "active" : ""}">All loans</button></div>${scope === "club" ? ownBody : allBody}
    </div>`;
}

function moneyFull(value: any, currency = "EUR"): string {
    if(value==null) return "–";
    const amount=Number(value);
    if(!Number.isFinite(amount)) return "–";
    return new Intl.NumberFormat(atlasLanguage(), {style:"currency", currency, maximumFractionDigits:0}).format(amount);
}
function transferCurrency(item: JsonRecord): string | null {
    const currency = String(item.currency || "EUR").trim().toUpperCase();
    return /^[A-Z]{3}$/.test(currency) ? currency : null;
}
function transferFeeValue(item: JsonRecord): number | null {
    const value = item.fee;
    return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
}

function transferFeeLabels() {
    const words = {
        "pt-BR": {arrivals:"Entradas",departures:"Saídas",balance:"Saldo de transferências",partialBalance:"Saldo parcial",
            partial:"parcial",movement:"movimentação",movements:"movimentações",recorded:"Taxas registradas",
            missing:"Sem registro",unavailable:"Indisponível",noArrivals:"Nenhuma entrada registrada.",
            noDepartures:"Nenhuma saída registrada.",noMovements:"Nenhuma movimentação registrada.",
            balanceRule:"Receitas menos gastos",partialRule:"Receitas conhecidas menos gastos conhecidos",
            verified:"Save FC 26 · histórico conferido",offer:"Valor acordado",
            note:"Os totais usam as taxas em dinheiro registradas para transferências concluídas. Movimentações sem taxa continuam na contagem."},
        "en-GB": {arrivals:"Arrivals",departures:"Departures",balance:"Transfer balance",partialBalance:"Partial balance",
            partial:"partial",movement:"movement",movements:"movements",recorded:"Fees recorded",
            missing:"Not recorded",unavailable:"Unavailable",noArrivals:"No arrivals recorded.",
            noDepartures:"No departures recorded.",noMovements:"No movements recorded.",
            balanceRule:"Income minus spending",partialRule:"Known income minus known spending",
            verified:"FC 26 save · verified history",offer:"Agreed fee",
            note:"Totals use recorded cash fees for completed transfers. Movements without a fee remain in the count."},
        "es-ES": {arrivals:"Llegadas",departures:"Salidas",balance:"Balance de traspasos",partialBalance:"Balance parcial",
            partial:"parcial",movement:"movimiento",movements:"movimientos",recorded:"Importes registrados",
            missing:"Sin registro",unavailable:"No disponible",noArrivals:"No hay llegadas registradas.",
            noDepartures:"No hay salidas registradas.",noMovements:"No hay movimientos registrados.",
            balanceRule:"Ingresos menos gastos",partialRule:"Ingresos conocidos menos gastos conocidos",
            verified:"Partida guardada de FC 26 · historial verificado",offer:"Importe acordado",
            note:"Los totales usan los importes en efectivo registrados para traspasos completados. Los movimientos sin importe permanecen en el recuento."},
    };
    const language = atlasLanguage();
    return words[language === "en-GB" || language === "es-ES" ? language : "pt-BR"];
}
function transferFeeMetrics(incoming: JsonRecord[], outgoing: JsonRecord[]): string {
    const words = transferFeeLabels();
    const summarize = (items: JsonRecord[]) => {
        const completed = items.filter(item => item.event_status !== "Agreed");
        const totals = new Map<string, number>();
        let known = 0;
        for (const item of completed) {
            const amount = transferFeeValue(item);
            const currency = transferCurrency(item);
            if (amount == null || currency == null || item.feeProvenance?.kind === "presigned_offer") continue;
            totals.set(currency, (totals.get(currency) ?? 0) + amount);
            known++;
        }
        return {count:completed.length,known,totals};
    };
    const arrivals = summarize(incoming), departures = summarize(outgoing);
    const coverage = (known: number, count: number) => `${words.recorded}: ${num(known)}/${num(count)}`;
    const side = (label: string, fees: ReturnType<typeof summarize>, empty: string, tone: string) => {
        const partial = fees.known > 0 && fees.known < fees.count;
        const value = fees.count === 0 ? "–" : fees.known === 0 ? words.missing :
            [...fees.totals].sort(([a],[b]) => a.localeCompare(b)).map(([currency,total]) => moneyFull(total,currency)).join(" · ");
        const note = fees.count === 0 ? empty :
            `${num(fees.count)} ${fees.count === 1 ? words.movement : words.movements} · ${coverage(fees.known,fees.count)}`;
        return metric(`${label}${partial ? ` · ${words.partial}` : ""}`,value,note,fees.known ? tone : "");
    };
    const known = arrivals.known + departures.known, count = arrivals.count + departures.count;
    const partial = known > 0 && known < count;
    const currencies = [...new Set([...arrivals.totals.keys(), ...departures.totals.keys()])].sort();
    const balances = currencies.map(currency => ({
        currency, amount:(departures.totals.get(currency) ?? 0) - (arrivals.totals.get(currency) ?? 0),
    }));
    const tone = balances.every(balance => balance.amount >= 0) ? "green" :
        balances.every(balance => balance.amount <= 0) ? "amber" : "blue";
    const value = count === 0 ? "–" : known === 0 ? words.unavailable :
        balances.map(({currency,amount}) => `${amount >= 0 ? "+" : "−"}${moneyFull(Math.abs(amount),currency)}`).join(" · ");
    const note = count === 0 ? words.noMovements : known === 0 ? coverage(known,count) :
        `${partial ? words.partialRule : words.balanceRule} · ${coverage(known,count)}`;
    return `<div class="grid metrics transfer-history-metrics">${side(words.arrivals,arrivals,words.noArrivals,"blue")}${side(words.departures,departures,words.noDepartures,"green")}${metric(partial ? words.partialBalance : words.balance,value,note,known === 0 ? "" : partial ? "blue" : tone)}</div>`;
}
function transferCalendarDisplay(value: any): string {
    const text=String(value||""); const match=text.match(/^(\d{2})-(\d{2})$/);
    return match?`${match[2]}/${match[1]}`:text;
}
function transferClub(teamId:any,name:any,identity:any): string {
    const label=name|| (teamId?`Team ${teamId}`:"–");
    return `<span class="inline-identity transfer-club">${identity?identityLogo(identity,label,"table-club-logo"):""}${teamId?clubLink(teamId,label):esc(label)}</span>`;
}
function transferPlayerCell(item:any): string {
    const player=item.player||item;
    const id=player.playerEaId??item.player_ea_id, name=player.displayName??item.display_name??`Player ${id}`;
    return `<div class="player-line transfer-player-line">${playerPortrait(player.media??item.media,name,"table-portrait")}<div class="player-line-copy">${id?playerLink(id,name):esc(name)}${player.age==null?"":`<small>${num(player.age)} years${player.position?` · ${esc(player.position)}`:""}</small>`}</div></div>`;
}

function transferFeeCell(item: JsonRecord, words: ReturnType<typeof transferFeeLabels>): string {
    const origin = item.feeProvenance?.kind === "fc26_save_transfer_fee" ? words.verified :
        item.feeProvenance?.kind === "presigned_offer" ? words.offer : "";
    const amount = transferFeeValue(item), currency = transferCurrency(item);
    const fee = amount == null ? words.missing : currency ? moneyFull(amount,currency) : `${num(amount)} ${item.currency}`;
    return `<td class="num" data-sort="${amount ?? -1}"><strong class="transfer-fee">${esc(fee)}</strong>${origin && amount != null ? `<small class="table-subline">${esc(origin)}</small>` : ""}</td>`;
}

async function renderLegacyTransfers(isCurrent: () => boolean): Promise<string> {
    const fallbackSeason=Number(currentSnapshot()?.season_index??0), selected=state.movementSeasonIndex??fallbackSeason;
    const d=await api(`/api/snapshots/${state.snapshotId}/transfers?season_index=${selected}`);
    if (!isCurrent()) return "";
    state.movementSeasonIndex=Number(d.seasonIndex);
    const incoming=(d.own||[]).filter((t:any)=>t.direction==="Incoming"), outgoing=(d.own||[]).filter((t:any)=>t.direction==="Outgoing");
    const words = transferFeeLabels();
    const rows=(items:any[])=>items.map((t:any)=>`<tr><td>${transferPlayerCell(t)}</td><td>${transferClub(t.from_team_ea_id,t.from_team_name,t.fromIdentity)}</td><td class="center transfer-arrow" aria-label="moves to">→</td><td>${transferClub(t.to_team_ea_id,t.to_team_name,t.toIdentity)}</td><td>${t.date?dateText(t.date):"–"}</td>${transferFeeCell(t,words)}<td>${movementSourceBadge(t)}</td></tr>`);
    const movementTable=(title:string,items:any[],empty:string)=>`<section class="card transfer-history-section"><header class="card-header"><div><h2>${title}</h2><span>${num(items.length)} movements</span></div></header>${items.length?table([{label:"Player"},{label:"From"},{label:"",cls:"center"},{label:"To"},{label:"Date"},{label:"Fee",cls:"num"},{label:"Source"}],rows(items)):`<div class="card-body muted">${empty}</div>`}</section>`;
    const output=`<div class="page-filter-bar">${seasonPicker(d.seasonOptions,d.seasonIndex,"data-movement-season")}</div>${transferFeeMetrics(incoming,outgoing)}<div class="grid transfer-history-split">${movementTable(words.arrivals,incoming,words.noArrivals)}${movementTable(words.departures,outgoing,words.noDepartures)}</div><div class="data-note">${words.note}</div>`;
    return output;
}

async function renderTransfers(isCurrent: () => boolean) {
    const history = await renderLegacyTransfers(isCurrent);
    if (!isCurrent()) return;
    content.innerHTML = `<div class="content-inner wide">${pageHead("Transfer history", "Observed and manually recorded career movements", `<button class="button" data-route="loans">Loan history</button>`)}${history}</div>`;
}

async function renderYouth(isCurrent: () => boolean) {
    const d = await api(`/api/snapshots/${state.snapshotId}/youth`);
    if (!isCurrent()) return;
    const rows = d.players || [];
    const pt = atlasLanguage() === "pt-BR", es = atlasLanguage() === "es-ES";
    const words = pt ? {trajectory:"Trajetória e posição", reading:"Pedir leitura de posição", game:"Primeira atuação profissional registrada", ovr:"GER", potential:"POT", boundary:"Histórico profissional capturado; não confirma a estreia absoluta nem partidas da base."}
        : es ? {trajectory:"Trayectoria y posición", reading:"Solicitar lectura de posición", game:"Primera actuación profesional registrada", ovr:"GRL", potential:"POT", boundary:"Historial profesional capturado; no confirma el debut absoluto ni partidos de la cantera."}
        : {trajectory:"Development and position", reading:"Request position review", game:"First recorded professional appearance", ovr:"OVR", potential:"POT", boundary:"Captured professional history; this does not confirm the absolute debut or academy matches."};
    const report = (p:any) => {
        const checkpoints = (p.academyCheckpoints || []).slice().reverse();
        const debut = p.firstProfessionalAppearance;
        const slot = `youth-development-${rawId(p.player_ea_id)}`;
        return `<details class="youth-development-report" data-history-detail="${slot}"><summary>${words.trajectory}</summary>
            <ul class="youth-checkpoints">${checkpoints.map((row: any) => `<li><time datetime="${esc(row.career_date)}">${dateText(row.career_date)}</time>
                <span>${words.ovr} ${num(row.overall)} · ${words.potential} ${num(row.potential)}</span></li>`).join("")}</ul>
            ${debut ? `<p><small>${words.game} · ${dateText(debut.date)}${Number(debut.minutes_played)>0 ? ` · ${num(debut.minutes_played)} min` : ""}</small> ${matchLink(debut.fixture_id,`${debut.home_team_name} × ${debut.away_team_name}`)}</p><p class="data-note">${words.boundary}</p>` : ""}
            <button class="button" data-commission-report data-mode="youth_development" data-player-ea-id="${rawId(p.player_ea_id)}"
                data-snapshot-id="${rawId(state.snapshotId)}" data-report-target="${slot}">${words.reading}</button>
            <div class="commission-report-output" data-commission-report-output data-report-slot="${slot}" aria-live="polite"></div>
            </details>`;
    };
    content.innerHTML = `<div class="content-inner wide">${pageHead(tr("menuAcademy"), dateText(d.snapshot.career_date))}
      <div class="grid metrics">${metric("Players",num(d.summary.count),"confirmed in the selected snapshot")}${metric("Average OVR",d.summary.average_overall==null?"–":num(d.summary.average_overall,1),"current ability","green")}${metric("Average POT",d.summary.average_potential==null?"–":num(d.summary.average_potential,1),"FC26 potential","blue")}</div>
      <section class="card"><header class="card-header"><h2>${tr("navYouth")}</h2></header>${rows.length ? table([{label:"Player"},{label:"Age",cls:"center"},{label:"Pos.",cls:"center"},{label:"OVR",cls:"center"},{label:"POT",cls:"center"},{label:words.trajectory},{label:"Est. market value",cls:"num"},{label:"Est. wage",cls:"num"}], rows.map((p:any)=>`<tr><td><div class="player-line">${playerPortrait(p.media,p.display_name,"table-portrait")}<div class="player-line-copy">${p.player_ea_id?playerLink(p.player_ea_id,p.display_name):esc(p.display_name||"Unknown player")}<small>FC26 youth export</small></div></div></td><td class="center">${p.age==null?"–":num(p.age)}</td><td class="center">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td>${report(p)}</td><td class="num" title="Project Atlas Tracker estimate">${money(p.market_value)}</td><td class="num" title="Project Atlas Tracker estimate">${money(p.weekly_wage)}</td></tr>`)) : '<div class="card-body muted">No FC26-confirmed youth players were found in this snapshot.</div>'}</section>
    </div>`;
}

function goalkeeperSeasonView(season:any):string {
    if (!season) return "";
    const sample=season.sample||{}, count=(key:string)=>`${num(sample[key]||0)} / ${num(sample.appearances||0)} matches`;
    const value=(amount:any,precision=1)=>amount==null?"–":num(amount,precision);
    return `<section class="card pad"><h3 class="card-title">Goalkeeper context · linked MatchStats</h3><div class="grid metrics compact">${metric("Save rate",season.saveRatePct==null?"–":`${value(season.saveRatePct)} %`,count("saveRate"))}${metric("Saves / 90",value(season.savesPer90,2),count("savesPer90"))}${metric("Conceded / 90",value(season.goalsConcededPer90,2),count("goalsConceded"))}${metric("xGA − GA",value(season.goalsPrevented,2),count("goalsPrevented"))}${metric("xGA − GA / 90",value(season.goalsPreventedPer90,2),count("goalsPrevented"))}</div><p class="data-note">Save rate uses goalkeeper saves / opponent team shots on target only when the same-match values reconcile. xGA − GA uses conventional opponent xG, not post-shot xG or an individual responsibility estimate. Fixtures with multiple goalkeepers do not contribute team context.</p></section>`;
}

function playerSeasonStatsTable(rows: any[]): string {
    if (!rows.length) return `<div class="card-body muted">No season statistics available yet.</div>`;
    const groups = new Map<string, any[]>();
    for (const row of rows) {
        const key = String(row.start_year ?? row.season_label ?? row.season_index ?? "unknown");
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key)!.push(row);
    }
    const body: string[] = [];
    [...groups.values()].sort((a,b)=>Number(a[0].start_year ?? 9999)-Number(b[0].start_year ?? 9999)).forEach(seasonRows => {
        seasonRows.sort((a,b)=>String(a.competition_name||"").localeCompare(String(b.competition_name||""),"en"));
        const first = seasonRows[0];
        const yearLabel = first.season_label || (first.start_year && first.end_year ? `${first.start_year}/${String(first.end_year).slice(-2)}` : "Season unknown");
        seasonRows.forEach((row,index)=>{
            const competition = row.competition_object_id ? competitionLink(row.competition_object_id,row.competition_name) : esc(row.competition_name || "–");
            const sourceBadge = row.source === "manual" ? statusBadge("Manual","good") : row.source === "atlas_simulation" ? statusBadge("Atlas simulation","blue") : row.source === "fc26_hub" ? statusBadge("FC26 Hub","good") : statusBadge("Imported");
            const shotsFaced=row.saves!=null&&row.goals_conceded!=null?Number(row.saves)+Number(row.goals_conceded):null,savePct=shotsFaced!=null&&shotsFaced>0?`${num(Number(row.saves)/shotsFaced*100,1)} %`:"–";
            body.push(`<tr>${index===0 ? `<td class="season-stat-season" rowspan="${seasonRows.length}"><strong>${esc(yearLabel)}</strong><small>${row.career_season_number ? `${num(row.career_season_number)}. Career season` : ""}</small></td>` : ""}<td>${competition}</td><td>${sourceBadge}</td><td>${row.represented_team_ea_id ? clubLink(row.represented_team_ea_id,row.represented_team_name) : esc(row.represented_team_name || "–")}</td><td class="num">${num(row.appearances)}</td><td class="num"><b>${num(row.goals)}</b></td><td class="num">${num(row.assists)}</td><td class="num">${num(row.man_of_the_match)}</td><td class="num">${num(row.clean_sheets)}</td><td class="num">${ratingValue(row.average_rating,true)}</td><td class="num">${row.saves == null?"–":num(row.saves)}</td><td class="num">${row.goals_conceded == null?"–":num(row.goals_conceded)}</td><td class="num">${savePct}</td><td class="num">${row.yellow_cards == null ? "–" : num(row.yellow_cards)}</td><td class="num">${row.second_yellow_cards == null ? "–" : num(row.second_yellow_cards)}</td><td class="num">${row.red_cards == null ? "–" : num(row.red_cards)}</td></tr>`);
        });
    });
    return `<div class="table-wrap"><table class="data-table season-stat-table"><thead><tr><th>Season</th><th>Competition</th><th>Source</th><th>Team</th><th class="num">Apps</th><th class="num">G</th><th class="num">A</th><th class="num">MOTM</th><th class="num">CS</th><th class="num">Avg. rating</th><th class="num">Saves</th><th class="num">GC</th><th class="num" title="Imported saves / (imported saves + imported goals conceded)">Recorded save %</th><th class="num">YC</th><th class="num">2YC</th><th class="num">RC</th></tr></thead><tbody>${body.join("")}</tbody></table></div>`;
}

function playerCareerPathView(path: any): string {
    const stations = path?.stations || [], movements = path?.movements || [];
    const stationCards = stations.length ? `<div class="player-club-timeline">${stations.map((station:any,index:number)=>`<article class="player-club-station"><div class="player-club-station-index">${index+1}</div><div class="player-club-station-main">${station.identity ? identityLogo(station.identity,station.team_name,"career-club-logo") : `<span class="career-club-fallback">${esc(initials(station.team_name || "?"))}</span>`}<div><span>${esc(station.season_label || "Season unknown")}${station.career_season_number ? ` · ${num(station.career_season_number)}. Career season` : ""}</span><strong>${station.team_ea_id ? clubLink(station.team_ea_id,station.team_name) : esc(station.team_name || "Unknown club")}</strong><small>${station.first_date ? `${dateText(station.first_date)}${station.last_date && station.last_date !== station.first_date ? ` to ${dateText(station.last_date)}` : ""}` : "Observed season context"}</small></div></div><div class="player-club-station-values"><span>OVR <b>${num(station.overall)}</b></span><span>POT <b>${num(station.potential)}</b></span><span title="${esc(station.market_value_hint || "Estimated market value")}">Market value <b>${money(station.market_value)}</b></span></div></article>`).join("")}</div>` : '<div class="muted">No observed club history yet.</div>';
    const movementTable = movements.length ? table([
        {label:"Season / date"},{label:"Movement"},{label:"From"},{label:"To"},{label:"Fee / Loan end",cls:"num"},{label:"Market value",cls:"num"},{label:"Source"}
    ], movements.map((event:any)=>`<tr><td><strong>${esc(event.season_label || "–")}</strong><small class="table-subline">${dateText(event.date)}</small></td><td>${event.event_type === "loan" ? statusBadge("Loan","blue") : statusBadge("Transfer","good")}</td><td>${event.from_team_ea_id ? clubLink(event.from_team_ea_id,event.from_team_name) : esc(event.from_team_name || "–")}</td><td>${event.to_team_ea_id ? clubLink(event.to_team_ea_id,event.to_team_name) : esc(event.to_team_name || "–")}</td><td class="num">${event.event_type === "loan" ? (event.loan_end_date ? `until ${dateText(event.loan_end_date)}` : "Loan end unknown") : (event.fee == null ? "Fee unknown" : money(event.fee))}</td><td class="num">${event.market_value == null ? "–" : money(event.market_value)}${event.market_value_date ? `<small class="table-subline">As of ${dateText(event.market_value_date)}</small>` : ""}</td><td>${movementSourceBadge(event)}</td></tr>`)) : '<div class="card-body muted">No transfers or loans recorded for this player yet.</div>';
    return `<section class="card pad"><div class="card-title-row"><h3 class="card-title">Club history</h3><span>${num(stations.length)} clubs</span></div>${stationCards}</section><section class="card"><header class="card-header"><h2>Transfers and loans</h2><span>${num(movements.length)} movements</span></header>${movementTable}<div class="data-note">${(path?.notes || []).map((note:any)=>esc(note)).join(" · ")}</div></section>`;
}

function inferredAppearanceDetails(stats: any, playerNames?: Map<number, string>): string {
    const labels = participationLabels();
    const lang = atlasLanguage();
    const copy = lang === "pt-BR" ? ["Nota", "Participação", "Entrou no lugar de", "Deu lugar a", "Ver jogador"]
        : lang === "es-ES" ? ["Nota", "Participación", "Sustituyó a", "Sustituido por", "Ver jugador"]
        : ["Rating", "Participation", "Replaced", "Replaced by", "View player"];
    const rows: string[] = [];
    if (isInferredMetric(stats, "game_rating")) {
        rows.push(`<div><span>${copy[0]}</span><strong>${appearanceNumber(stats.game_rating)} ${inferredRatingBadge(stats)}</strong></div>`);
    }
    const role = labels.roles[stats.role as keyof typeof labels.roles];
    if (role && isInferredMetric(stats, "role")) {
        rows.push(`<div><span>${copy[1]}</span><strong>${esc(role)}${inferredMetricBadge(stats, "role")}</strong></div>`);
    }
    for (const [key, label] of [["replaced_player_id", copy[2]], ["replaced_by_player_id", copy[3]]]) {
        if (isInferredMetric(stats, key)) {
            rows.push(`<div><span>${label}</span><strong>${playerLink(stats[key], playerNames?.get(Number(stats[key])) || copy[4])}${inferredMetricBadge(stats, key)}</strong></div>`);
        }
    }
    return rows.length ? `<div class="detailed-stat-group"><h4>${esc(labels.title)}</h4>${rows.join("")}</div>` : "";
}
function detailedAggregateGroups(stats: any, appearance = false): string {
    if (!stats || !Object.keys(stats).length) return '<span class="muted">No detailed FC26 statistics available.</span>';
    const available = [...detailedStatGroups];
    const passing = matchPassingLabels();
    if (appearance) available.splice(1, 0, {label: passing.group, keys: [...detailedPassingKeys, ...extraPlayerPassingKeys]});
    const groups = available.map(g => {
        const keys: string[] = g.keys;
        const items = keys.filter(k => stats[k] != null && (Number(stats[k]) !== 0 || k.includes("pct") ||
            k.includes("expected") || (appearance && (k === "xg" || isInferredMetric(stats, k)))));
        if (!items.length) return "";
        const rows = items.map(k => {
            const value = appearance ? appearanceMetric(stats, k) : detailedStatText(k, stats[k]);
            return `<div><span>${esc(detailedStatLabels[k] || passing.metrics[k] || k)}</span><strong>${value}</strong></div>`;
        });
        return `<div class="detailed-stat-group"><h4>${esc(g.label)}</h4>${rows.join("")}</div>`;
    });
    if (appearance) groups.unshift(inferredAppearanceDetails(stats));
    return `<div class="detailed-stat-groups season">${groups.join("")}</div>`;
}
function playerDetailedSeasonView(detail:any):string {
    if(!detail?.available) return `<section class="card pad"><h3 class="card-title">Detailed FC26 statistics</h3><div class="muted">No validated detailed match export is linked for the current season yet.</div></section>`;
    const s=detail.aggregate||{};
    const share=detail.teamShare||{}; const coverage=detail.coveragePct==null?`${num(detail.matchesCovered)} detailed matches`:`${num(detail.matchesCovered)} / ${num(detail.knownAppearances ?? detail.officialAppearances)} appearances · ${num(detail.coveragePct,0)} %`;
    return `<section class="card"><header class="card-header"><div><h2>Detailed season statistics</h2><p>${coverage} · NPK-xG ${num(s.metricCoverage?.npk_expected_goals||0)}/${num(s.matches)} · xA ${num(s.metricCoverage?.expected_assists||0)}/${num(s.matches)} matches covered</p></div>${statusBadge("FC26 Detail","good")}</header><div class="card-body"><div class="grid metrics compact">${metric("Minutes",num(s.minutes_played),`${num(s.minutes_per_match,1)} per match`)}${metric("Goals / assists",`${num(s.goals_derived)} / ${num(s.assists)}`,`${num(s.npk_expected_goals,2)} NPK-xG · ${num(s.expected_assists,2)} xA`,"green")}${metric("xG+xA /90",s.xg_plus_xa_per90==null?"–":num(s.xg_plus_xa_per90,2),`NPK finishing Δ ${Number(s.npk_finishing_delta)>=0?"+":""}${num(s.npk_finishing_delta,2)}`,"green")}${metric("Avg rating",s.average_game_rating==null?"–":num(s.average_game_rating,2),`${num(s.man_of_the_match)}× MOTM`,"blue")}${metric("Shots /90",s.shots_per90==null?"–":num(s.shots_per90,2),`${num(s.shot_on_target_pct,1)} % on target · xG/shot ${num(s.xg_per_shot,3)}`)}${metric("Key passes /90",s.key_passes_per90==null?"–":num(s.key_passes_per90,2),`${num(share.key_passes,1)} % of team key passes`)}${metric("Possession won /90",s.possession_won_per90==null?"–":num(s.possession_won_per90,2),`${num(share.possession_won,1)} % team share`)}${metric("Duels",s.combined_duel_success_pct==null?"–":`${num(s.combined_duel_success_pct,1)} %`,`possession balance ${Number(s.possession_balance)>=0?"+":""}${num(s.possession_balance)}`)}</div>${detailedAggregateGroups(s)}${(detail.competitions||[]).length?`<details class="season-competition-details"><summary>Break down by competition</summary>${table([{label:"Competition"},{label:"Apps",cls:"num"},{label:"Min.",cls:"num"},{label:"G",cls:"num"},{label:"A",cls:"num"},{label:"NPK-xG",cls:"num"},{label:"xA",cls:"num"},{label:"Avg rating",cls:"num"}],detail.competitions.map((c:any)=>{const x=c.stats||{};return `<tr><td>${esc(c.competitionName)}</td><td class="num">${num(x.matches)}</td><td class="num">${num(x.minutes_played)}</td><td class="num">${num(x.goals_derived)}</td><td class="num">${num(x.assists)}</td><td class="num">${num(x.npk_expected_goals,2)}</td><td class="num">${num(x.expected_assists,2)}</td><td class="num">${x.average_game_rating==null?"–":num(x.average_game_rating,2)}</td></tr>`;}))}</details>`:""}</div><div class="data-note">xG is the direct non-penalty xG value from FC26. Tracker does not add penalty xG unless penalty attempts can be assigned reliably to the taker.</div></section>`;
}
function detailedSeasonHistoryView(history:any[]):string {
    if(!history?.length) return "";
    return `<section class="card"><header class="card-header"><div><h2>Detailed season history</h2><p>All seasons with unambiguously linked FC26 match data</p></div></header>${table([{label:"Season"},{label:"Coverage",cls:"num"},{label:"Min.",cls:"num"},{label:"G",cls:"num"},{label:"A",cls:"num"},{label:"NPK-xG",cls:"num"},{label:"xA",cls:"num"},{label:"Avg rating",cls:"num"},{label:"Shots",cls:"num"},{label:"Key P.",cls:"num"}],history.map((row:any)=>{const x=row.aggregate||{};return `<tr><td><strong>Season ${num(Number(row.seasonIndex)+1)}</strong></td><td class="num">${row.coveragePct==null?num(row.matchesCovered):`${num(row.matchesCovered)}/${num(row.knownAppearances ?? row.officialAppearances)} · ${num(row.coveragePct,0)}%`}</td><td class="num">${num(x.minutes_played)}</td><td class="num">${num(x.goals_derived)}</td><td class="num">${num(x.assists)}</td><td class="num">${num(x.npk_expected_goals,2)}</td><td class="num">${num(x.expected_assists,2)}</td><td class="num">${x.average_game_rating==null?"–":num(x.average_game_rating,2)}</td><td class="num">${num(x.shots)}</td><td class="num">${num(x.key_passes)}</td></tr>`;}))}<div class="data-note">Season numbers follow the EA career-season index. Only matches with an unambiguous detailed import are aggregated.</div></section>`;
}
function detailedPlayerMatchLabel(match:any):string {
    const score = match.homeScore == null || match.awayScore == null
        ? " – " : ` ${num(match.homeScore)}–${num(match.awayScore)} `;
    return `${match.homeTeamName || "?"}${score}${match.awayTeamName || "?"}`;
}
function partialPlayerMatchBadge():string {
    const language = atlasLanguage();
    return statusBadge(language === "pt-BR" ? "Dados parciais"
        : language === "es-ES" ? "Datos parciales" : "Partial data", "warn");
}
function detailedPlayerMatchesView(matches:any[]):string {
    if(!matches?.length) return '<div class="card-body muted">No linked detailed FC26 matches in this season yet.</div>';
    return table([{label:"Season"},{label:"Date"},{label:"Match"},{label:"Competition"},{label:"Min.",cls:"num"},{label:"Rating",cls:"num"},{label:"G/A",cls:"num"},{label:"NPK-xG",cls:"num"},{label:"xA",cls:"num"},{label:"SoT/Sh",cls:"num"},{label:"Pass %",cls:"num"},{label:"Key P.",cls:"num"},{label:"Duels",cls:"num"}],matches.map((m:any)=>{const s=m.stats||{};const attempts=Number(s.offense_duels_attempted||0)+Number(s.defense_duels_attempted||0)+Number(s.aerial_duels_attempted||0),wins=Number(s.offense_duels_won||0)+Number(s.defense_duels_won||0)+Number(s.aerial_duels_won||0);return `<tr><td>S${num(Number(m.seasonIndex)+1)}</td><td>${dateText(m.date)}</td><td>${matchLink(m.fixtureId,detailedPlayerMatchLabel(m))}${m.partialRecovery?partialPlayerMatchBadge():""}<details class="inline-match-detail"><summary>All values</summary>${detailedAggregateGroups(s, true)}</details></td><td>${esc(m.competitionName||"–")}</td><td class="num">${num(s.minutes_played)}</td><td class="num"><b>${appearanceNumber(s.game_rating)}</b>${inferredRatingBadge(s)}</td><td class="num">${num(s.goals_derived)}/${num(s.assists)}</td><td class="num">${num(s.npk_expected_goals,2)}</td><td class="num">${appearanceXa(s)}</td><td class="num">${num(s.shots_on_target)}/${num(s.shots)}</td><td class="num">${s.pass_accuracy_pct_derived==null?"–":num(s.pass_accuracy_pct_derived,1)}</td><td class="num">${num(s.key_passes)}</td><td class="num">${attempts?`${num(wins)}/${num(attempts)}`:"–"}</td></tr>`;}));
}
function academyJourneyMarkup(journey:any):string {
    if (!journey) return "";
    const language=atlasLanguage(),pt=language==="pt-BR",es=language==="es-ES";
    const w=pt ? {title:"Da academia ao profissional",academy:"Academia",professional:"Elenco profissional observado",outside:"Fora das fases observadas neste corte",date:"Data observada",ovr:"GER",pot:"POT",position:"Posição cadastrada",change:"Variação entre datas",transition:"Passagem observada",last:"Última observação na academia",first:"Primeira observação no elenco profissional",note:"As datas delimitam observações; a data exata da promoção não está registrada. Ausência na academia, sozinha, não prova promoção.",appearance:"Primeira atuação profissional neste histórico",appearanceNote:"Histórico profissional capturado; não confirma a estreia absoluta nem partidas da base.",noSenior:"Sem observação profissional comprovada neste corte."}
        :es ? {title:"De la cantera al profesional",academy:"Cantera",professional:"Plantilla profesional observada",outside:"Fuera de las etapas observadas en este corte",date:"Fecha observada",ovr:"GRL",pot:"POT",position:"Posición registrada",change:"Variación entre fechas",transition:"Transición observada",last:"Última observación en la cantera",first:"Primera observación en la plantilla profesional",note:"Las fechas delimitan observaciones; no se registra la fecha exacta de promoción. La ausencia en la cantera por sí sola no demuestra la promoción.",appearance:"Primera actuación profesional en este historial",appearanceNote:"Historial profesional capturado; no confirma el debut absoluto ni partidos de la cantera.",noSenior:"Sin observación profesional comprobada en este corte."}
        :{title:"From academy to senior squad",academy:"Academy",professional:"Observed senior squad",outside:"Outside the observed stages at this cutoff",date:"Observed date",ovr:"OVR",pot:"POT",position:"Registered position",change:"Change between dates",transition:"Observed transition",last:"Last academy observation",first:"First senior-squad observation",note:"The dates delimit observations; the exact promotion date is not recorded. Academy absence alone does not prove promotion.",appearance:"First professional appearance in this history",appearanceNote:"Captured professional history; this does not confirm the absolute debut or academy matches.",noSenior:"No confirmed senior-squad observation at this cutoff."};
    const value=(v:any)=>v==null?"–":num(v);
    const stage=(points:any[],label:string)=>`<h4>${label}</h4>${points.length?table([
        {label:w.date},{label:w.ovr,cls:"num"},{label:w.pot,cls:"num"},{label:w.position},{label:`${w.change} · ${w.ovr}`,cls:"num"},{label:`${w.change} · ${w.pot}`,cls:"num"}],
        points.map(point=>`<tr><td>${dateText(point.career_date)}</td><td class="num">${value(point.overall)}</td><td class="num">${value(point.potential)}</td><td>${positionBadge(point.primary_position)}</td><td class="num">${point.delta?.overall==null?"–":delta(point.delta.overall)}</td><td class="num">${point.delta?.potential==null?"–":delta(point.delta.potential)}</td></tr>`)):`<p class="muted">${w.noSenior}</p>`}`;
    const transition=journey.transition;
    const appearance=journey.first_captured_appearance;
    const current=journey.state==="academy"?w.academy:journey.state==="professional"?w.professional:w.outside;
    return `<section class="card" data-academy-journey><header class="card-header"><h2>${w.title}</h2><span>${current}</span></header><div class="card-body">
        ${transition?`<h3>${w.transition}</h3><p>${w.last}: ${dateText(transition.last_academy.date)} · ${w.first}: ${dateText(transition.first_senior.date)}</p>`:""}
        <p class="data-note">${w.note}</p>${stage(journey.academy||[],w.academy)}${stage(journey.professional||[],w.professional)}
        ${appearance?`<h4>${w.appearance}</h4><p>${dateText(appearance.date)}${Number(appearance.minutes_played)>0?` · ${num(appearance.minutes_played)} min`:""} · ${matchLink(appearance.fixture_id,`${appearance.home_team_name} × ${appearance.away_team_name}`)}</p><p class="data-note">${w.appearanceNote}</p>`:""}
        </div></section>`;
}

async function renderPlayer(isCurrent: () => boolean) {
    const {snapshotId, routeData} = state;
    const d = await api(`/api/snapshots/${snapshotId}/players/${Number(routeData.id)}`), p = d.player || {}, r = d.roster || {}, raw = p.raw || {}, financial = d.financial || {}, atlasFinance = d.playerFinance || {}, market = atlasFinance.market || financial.market_value || {}, wageModel = atlasFinance.wage || {}, tabs = ["overview", "stats", "matches", "development", "analysis", "attributes", "career"];
    if (!isCurrent()) return;
    const snapshotWage = ["snapshot_contract", "atlas_snapshot_wage_estimate"].includes(financial.weekly_wage?.source)
        ? financial.weekly_wage : null;
    const wage = { value: wageModel.display ?? snapshotWage?.value, label: wageModel.displayLabel ?? snapshotWage?.label, annual: wageModel.annualDisplay ?? snapshotWage?.annual };
    const weeklyWageText = financial.own_club === false ? moneyFull : money;
    const reviewNotice = d.storedDerivatives?.state === "recovery_pending"
        ? atlasLanguage() === "pt-BR" ? "Estimativas de desempenho do Atlas aguardam verificação."
            : atlasLanguage() === "es-ES" ? "Las estimaciones de rendimiento de Atlas están pendientes de verificación."
                : "Atlas performance estimates are pending verification."
        : "";
    state.playerTab = routeData.tab === "commission" ? "analysis" : tabs.includes(routeData.tab) ? routeData.tab : "overview";
    const postSnapshotAppearances = Number(d.totals.post_snapshot_appearances || 0);
    const knownAppearances = Number(d.totals.appearances || 0) + postSnapshotAppearances;
    const liveAppearancesLabel = atlasLanguage() === "pt-BR" ? "após o snapshot"
        : atlasLanguage() === "es-ES" ? "después del snapshot" : "since the snapshot";
    const appearanceNote = postSnapshotAppearances
        ? `${num(postSnapshotAppearances)} ${liveAppearancesLabel}`
        : "across competitions";
    const playerReading = () => sportReportControl("player", Number(snapshotId), undefined, Number(p.ea_player_id));
    const tabLabels: Record<string, string> = { overview: tr("playerOverview"), stats: tr("playerSeasonStats"), matches: tr("menuMatches"), development: tr("playerDevelopment"), analysis: tr("playerAnalysis"), attributes: tr("playerAttributes"), career: tr("playerContractHistory") };
    let body = "";
    if (state.playerTab === "overview")
        body = `<div class="grid split-65"><div class="grid"><section class="card pad"><h3 class="card-title">Current status</h3><div class="grid three-col">${metric("Appearances", num(knownAppearances), appearanceNote)}${metric("Goals", num(d.totals.goals), "season total", "green")}${metric("Assists", num(d.totals.assists), "season total", "blue")}</div></section><section class="card"><header class="card-header"><h2>Development</h2><button class="entity-link" data-player-tab="development">Details</button></header><div class="card-body">${lineChart(d.history)}</div></section></div><aside class="grid"><section class="card pad"><h3 class="card-title">Player data</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Club</strong></div>${p.team_ea_id ? clubLink(p.team_ea_id, p.team_name) : "–"}</div><div class="list-row"><div class="list-main"><strong>Shirt number</strong></div><b>${r.jersey_number ? `#${num(r.jersey_number)}` : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Age</strong></div><b>${p.age == null ? "–" : `${num(p.age)} years`}</b></div><div class="list-row"><div class="list-main"><strong>Date of birth</strong></div><b>${p.birth_date ? dateText(p.birth_date) : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Height / weight</strong></div><b>${num(p.height)} cm · ${num(p.weight)} kg</b></div><div class="list-row"><div class="list-main"><strong>Nationality</strong></div>${d.nationality ? nationalityFlag(d.nationality, "nationality-flag-small") : "–"}</div><div class="list-row" title="${financialHint(financial, "market")}"><div class="list-main"><strong>Market value</strong></div><b>${money(market.value)}</b></div><div class="list-row" title="${esc(wage.label||"Tracker wage estimate")}"><div class="list-main"><strong>Wage</strong><small>${esc(wage.label||"per week")}</small></div><b>${weeklyWageText(wage.value)} / week<small class="table-subline">${money(wage.annual)} / year</small></b></div><div class="list-row"><div class="list-main"><strong>Foot</strong></div><b>${Number(p.preferred_foot_id) === 1 ? "Right" : Number(p.preferred_foot_id) === 2 ? "Left" : "–"}</b></div><div class="list-row"><div class="list-main"><strong>Contract until</strong></div><b>${esc(p.contract_valid_until || "–")}</b></div></div></section><section class="card pad"><h3 class="card-title">Status</h3><div class="profile-badges">${p.is_captain ? statusBadge("Captain", "blue") : ""}${d.youth ? statusBadge("Youth player", "good") : ""}${d.loan ? statusBadge("Active loan") : ""}${r.injury ? statusBadge("Injured", "bad") : statusBadge("Available", "good")}${wage.value != null ? statusBadge(`${weeklyWageText(wage.value)} / week`) : ""}</div></section></aside></div>`;
    else if (state.playerTab === "stats")
        body = `<div class="grid">${goalkeeperSeasonView(d.goalkeeperSeason)}${playerDetailedSeasonView(d.detailedSeasonStats)}${detailedSeasonHistoryView(d.detailedSeasonHistory||[])}<section class="card"><header class="card-header"><h2>Official season totals by competition</h2><span class="source-legend">${statusBadge("Imported")} ${statusBadge("Atlas simulation", "blue")} ${statusBadge("Manual", "good")}</span></header>${playerSeasonStatsTable(d.seasonStats || [])}<div class="data-note">Detailed FC26 match data augments the official cumulative season totals. Imported, simulated and manual data remains separate.</div></section></div>`;
    else if (state.playerTab === "matches")
        body = `<div class="grid"><section class="card"><header class="card-header"><div><h2>Detailed matches</h2><p>Direct FC26 metrics for each linked match across the career</p></div>${d.detailedMatches?.length?statusBadge("FC26 Detail","good"):""}</header>${detailedPlayerMatchesView(d.detailedMatches||[])}<div class="data-note">Goals, cards, xG/xA, passes, duels, defending and goalkeeper metrics come from the match exporter. Event minutes are not estimated.</div></section>${!d.detailedMatches?.length?`<section class="card"><header class="card-header"><h2>Fallback: snapshot match data</h2></header>${d.performances.length ? table([{ label: "Date" }, { label: "Match" }, { label: "Competition" }, { label: "Pos.", cls: "center" }, { label: "Min.", cls: "num" }, { label: "Rating", cls: "num" }], d.performances.map((m:any)=>`<tr><td>${dateText(m.date)}</td><td>${m.fixture_id?matchLink(m.fixture_id,`${m.home_team_name||"?"} – ${m.away_team_name||"?"}`):esc(m.fixture_key||"Not linked")}</td><td>${esc(m.competition_name||"–")}</td><td class="center">${positionBadge(observedPositionOf(m) ?? m.primary_position)}</td><td class="num">${num(m.minutes_played)}</td><td class="num">${ratingValue(m.rating,false)}</td></tr>`)):'<div class="card-body muted">No match data available.</div>'}</section>`:""}</div>`;
    else if (state.playerTab === "development") {
        const development = d.developmentHistory || d.history || [];
        body = `<div class="grid">${academyJourneyMarkup(d.academyJourney)}<section class="card"><header class="card-header"><h2>OVR and POT</h2><span>${statusBadge("Imported")} ${statusBadge("Manual","good")}</span></header><div class="card-body">${lineChart(development,["overall","potential"],{decimals:0,min:1,max:99,ariaLabel:"OVR and POT development"})}</div></section><section class="card"><header class="card-header"><h2>Market value development</h2><span>estimated</span></header><div class="card-body">${lineChart(development,["market_value"],{format:"money",ariaLabel:"Estimated market value development"})}</div><div class="data-note">Manual market values use the entry's OVR/POT plus age, position and club from the nearest observed snapshot. Current-state modifiers and remaining contract duration are labelled as assumptions.</div></section><section class="card">${table([{label:"Season / date"},{label:"Point in time"},{label:"Source"},{label:"Club"},{label:"OVR",cls:"center"},{label:"Δ",cls:"num"},{label:"POT",cls:"center"},{label:"Market value",cls:"num"},{label:"Wage",cls:"num"}], development.map((h:any,i:number)=>`<tr><td><strong>${esc(h.season_label || "Season unknown")}</strong><small class="raw-hint">${dateText(h.effective_date || h.career_date)}${h.career_season_number ? ` · ${num(h.career_season_number)}. Career season` : ""}</small></td><td>${esc(h.stage_label || "Snapshot")}</td><td>${h.source === "manual" ? statusBadge("Manual","good") : statusBadge("Imported")}</td><td>${h.team_ea_id ? clubLink(h.team_ea_id,h.team_name) : esc(h.team_name || "–")}</td><td class="center">${overallBadge(h.overall)}</td><td class="num">${i && h.overall != null && development[i-1].overall != null ? delta(Number(h.overall)-Number(development[i-1].overall)) : "–"}</td><td class="center">${overallBadge(h.potential)}</td><td class="num" title="${financialHint(h.financial,"market")}">${h.market_value == null ? "–" : money(h.market_value)}</td><td class="num">${h.source === "manual" ? "–" : money(h.wage)}</td></tr>`))}</section></div>`;
    }
    else if (state.playerTab === "analysis") {
        const a = d.analysis || {}, performance = a.performance || {}, quality = a.dataQuality || {};
        const scope = state.playerComparisonScope || "club";
        const mode = state.playerComparisonMode || "group";
        const comparison = a.comparisons?.[scope]?.[mode] || a.comparison || {};
        const categoryComparisons = comparison.categoryComparisons || a.categoryComparisons || [];
        const roleRows = (a.roles || []).map((row:any)=>({label:row.label,score:row.score}));
        const rankText = (rank:any,total:any) => rank && total ? `#${num(rank)} of ${num(total)}` : "–";
        const comparisonTabs = `<div class="comparison-controls"><div class="page-tabs compact"><button class="${scope === "club" ? "active" : ""}" data-player-comparison-scope="club">At club</button><button class="${scope === "league" ? "active" : ""}" data-player-comparison-scope="league">League-wide</button></div><label class="comparison-mode"><span>Compare by</span><select data-player-comparison-mode><option value="group" ${mode === "group" ? "selected" : ""}>Position group</option><option value="position" ${mode === "position" ? "selected" : ""}>Exact position</option></select></label></div>`;

        const p1Text = atlasLanguage()==="en-GB"
            ? {ai:"Technical commission",metrics:"MatchStats / 90 min",coverage:"Available linked detailed matches",without:"No linked detailed FC26 matches in the selected season",contract:"Attribute percentiles by current club/league and registered position, not on-pitch output",peer:"Attribute comparison highlights",}
            : atlasLanguage()==="es-ES"
            ? {ai:"Comisión técnica",metrics:"MatchStats / 90 min",coverage:"Partidos detallados vinculados",without:"Sin partidos detallados vinculados en esta temporada",contract:"Percentiles de atributos por club/liga y posición registrada; no son rendimiento real",peer:"Diferencias de atributos",}
            : {ai:"Comissão Técnica",metrics:"MatchStats / 90 min",coverage:"Partidas detalhadas vinculadas",without:"Sem partidas detalhadas vinculadas nesta temporada",contract:"Percentis de atributos no clube/na liga e por posição cadastrada; não medem rendimento em campo",peer:"Destaques dos atributos",};
        const p1AiCard = `<section class="card pad player-p1-ai"><h2>${esc(p1Text.ai)}</h2>${playerReading()}</section>`;
        const p1DetailedStats = d.detailedSeasonStats?.available ? d.detailedSeasonStats.aggregate||{} : null;
        const p1DetailedFields = [{label:"xG+xA / 90",key:"xg_plus_xa_per90"},{label:"Passes-chave / 90",key:"key_passes_per90"},{label:"Recuperações / 90",key:"possession_won_per90"},{label:"Finalizações / 90",key:"shots_per90"}];
        const p1DetailStrip = `<section class="card pad player-p1-season"><div class="card-title-row"><div><h3 class="card-title">${esc(p1Text.metrics)}</h3><span class="chart-note">${p1DetailedStats?`${num(d.detailedSeasonStats.matchesCovered)} ${esc(p1Text.coverage)} · ${num(p1DetailedStats.minutes_played)} min`:esc(p1Text.without)}</span></div></div><div class="player-p1-season-grid">${p1DetailedFields.map(item=>`<div><span>${esc(item.label)}</span><strong>${p1DetailedStats?num(p1DetailedStats[item.key],2):"–"}</strong></div>`).join("")}</div></section>`;
        const p1Comparables:any[] = Array.isArray(categoryComparisons)?categoryComparisons:[];
        const p1Percentiles = p1Comparables.filter((item:any)=>item.percentile!=null && Number.isFinite(Number(item.percentile)) && Number(item.peer_count||0)>0).sort((a:any,b:any)=>Number(b.percentile)-Number(a.percentile));
        const p1PeerFirst = p1Percentiles[0];
        const p1PeerLast = p1Percentiles[p1Percentiles.length-1];
        const p1PeerHighlights = p1PeerFirst ? `<div class="player-p1-peer-insights"><strong>${esc(p1Text.peer)} · ${esc(comparison.scope_label||scope)} / ${esc(comparison.mode_label||mode)}</strong><div>${[p1PeerFirst,p1PeerLast].filter((item,index)=>index===0||item?.label!==p1PeerFirst.label).map(item=>`<span>${esc(item.label)} <b>${num(item.percentile)}%</b> <small>n=${num(item.peer_count)}</small></span>`).join("")}</div><small>${esc(p1Text.contract)}</small></div>`:"";

        body = `<div class="player-p1-layout"><section class="card pad player-analysis-radar"><div class="card-title-row"><h3 class="card-title">Attribute profile</h3><span>${esc(a.position_group_label || "Position group")}</span></div>${radarChart(a.categories || [])}</section>${p1AiCard}<section class="card pad player-p1-role"><div class="card-title-row"><h3 class="card-title">Role profile</h3><span>rule-based</span></div>${horizontalBars(roleRows,"score","label")}</section></div>${p1DetailStrip}
          <div class="grid two-col"><section class="card pad"><h3 class="card-title">Strengths</h3><div class="analysis-trait-list">${(a.strengths || []).map((row:any,index:number)=>`<div class="analysis-trait strength"><span>${index+1}</span><div><strong>${esc(row.label)}</strong><small>${num(row.value,1)} / 99</small></div></div>`).join("") || '<span class="muted">Not enough attributes.</span>'}</div></section><section class="card pad"><h3 class="card-title">Areas to develop</h3><div class="analysis-trait-list">${(a.developmentAreas || []).map((row:any,index:number)=>`<div class="analysis-trait development"><span>${index+1}</span><div><strong>${esc(row.label)}</strong><small>${num(row.value,1)} / 99</small></div></div>`).join("") || '<span class="muted">Not enough attributes.</span>'}</div></section></div>
          <section class="card pad player-comparison-card"><div class="card-title-row"><div><h3 class="card-title">Position comparison</h3><span>${esc(comparison.scope_label || (scope === "club" ? "At club" : "League-wide"))} · ${esc(comparison.mode_label || "Position group")}</span></div><b>${num(comparison.peer_count)} comparison players</b></div>${comparisonTabs}<div class="grid metrics">${metric("OVR rank", rankText(comparison.overall_rank,comparison.peer_count), `among ${num(comparison.peer_count)} comparison players`,"green")}${metric("POT rank", rankText(comparison.potential_rank,comparison.peer_count), `Avg. POT ${num(comparison.average_peer_potential,1)}`,"blue")}${metric("Physical profile", `${num(a.physical?.height)} cm · ${num(a.physical?.weight)} kg`, `Peer avg ${num(comparison.average_peer_height,1)} cm · ${num(comparison.average_peer_weight,1)} kg`)}${metric("Contributions per match", performance.contributions_per_game == null ? "–" : num(performance.contributions_per_game,2), `${num(performance.goals)} goals · ${num(performance.assists)} assists`,"amber")}</div><div class="percentile-list">${categoryComparisons.map((row:any)=>`<div class="percentile-row"><div><strong>${esc(row.label)}</strong><small>${row.percentile == null ? "Insufficient comparison data" : `better than ${num(row.percentile)} % · peer avg ${num(row.peer_average,1)} · best ${num(row.peer_best,1)}`}</small></div><div class="percentile-track"><i style="width:${Math.max(0,Math.min(100,Number(row.percentile)||0))}%"></i></div><b>${row.percentile == null ? "–" : `${num(row.percentile)} %`}</b></div>`).join("") || '<span class="muted">No suitable comparison values available.</span>'}</div></section>${p1PeerHighlights}
          <div class="grid two-col"><section class="card"><header class="card-header"><h2>Performance profile</h2><span>${num(performance.appearances)} Appearances</span></header>${table([{label:"Metric"},{label:"Value",cls:"num"}], [`<tr><td>Goals per match</td><td class="num">${performance.goals_per_game == null ? "–" : num(performance.goals_per_game,2)}</td></tr>`,`<tr><td>Assists per match</td><td class="num">${performance.assists_per_game == null ? "–" : num(performance.assists_per_game,2)}</td></tr>`,`<tr><td>Contributions per match</td><td class="num"><strong>${performance.contributions_per_game == null ? "–" : num(performance.contributions_per_game,2)}</strong></td></tr>`,`<tr><td>Average rating</td><td class="num">${ratingValue(performance.average_rating,true)}</td></tr>`,`<tr><td>Clean sheets</td><td class="num">${num(performance.clean_sheets)}</td></tr>`])}</section><section class="card pad"><h3 class="card-title">Context</h3><div class="list"><div class="list-row"><div class="list-main"><strong>Comparison scope</strong><small>${scope === "club" ? "current club" : "current league"}</small></div><b>${esc(comparison.scope_label || "–")}</b></div><div class="list-row"><div class="list-main"><strong>Position filter</strong></div><b>${esc(comparison.mode_label || "–")}</b></div><div class="list-row"><div class="list-main"><strong>Peer group avg OVR</strong></div><b>${num(comparison.average_peer_overall,1)}</b></div><div class="list-row"><div class="list-main"><strong>Attribute coverage</strong><small>${num(quality.available_attributes)} of ${num(quality.expected_attributes)} relevant values</small></div><b>${num(quality.coverage,1)} %</b></div></div></section></div>
          <div class="data-note">This analysis is rule-based and uses attributes, position, height, weight, comparison data and available season statistics. League-wide comparisons use the selected snapshot.</div>`;
    }
    else if (state.playerTab === "attributes") {
        const groups = { Pace: ["acceleration", "sprint_speed", "agility", "balance"], Technique: ["ball_control", "dribbling", "finishing", "shot_power", "long_shots", "volleys", "penalties", "crossing", "free_kick_accuracy", "curve"], BuildUp: ["vision", "short_passing", "long_passing", "positioning", "reactions", "composure"], Defending: ["interceptions", "heading_accuracy", "defensive_awareness", "standing_tackle", "sliding_tackle", "aggression"], Physical: ["jumping", "stamina", "strength"], Goalkeeping: ["gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning"] };
        body = `<div class="grid attribute-groups">${Object.entries(groups).map(([name, fields]: any) => `<section class="card pad"><h3 class="card-title">${esc(name)}</h3><div class="attribute-list">${fields.map((f: any) => { const v = Number(raw[f] ?? d.growth?.raw?.[f]); return Number.isFinite(v) ? `<div class="attribute-row"><div><span>${esc(f.replaceAll("_", " "))}</span><div class="attribute-bar"><i style="width:${Math.min(100, v)}%"></i></div></div><strong>${num(v)}</strong></div>` : ""; }).join("")}</div></section>`).join("")}</div>`;
    }
    else
        body = `<div class="grid"><div class="grid two-col"><section class="card pad"><h3 class="card-title">Current contract</h3>${d.contract ? `<div class="list"><div class="list-row"><div class="list-main"><strong>Weekly wage</strong></div><b>${weeklyWageText(d.contract.wage)}</b></div><div class="list-row"><div class="list-main"><strong>Duration</strong></div><b>${num(d.contract.duration_months)} months</b></div><div class="list-row"><div class="list-main"><strong>FC26 squad role</strong><small>technical game value; Tracker makes no playing-time promise</small></div><b>${esc(contractSquadRoleText(d.contract.player_role_raw, d.contract.player_role_label || "Not recorded"))}<small class="raw-hint">Raw value ${d.contract.player_role_raw ?? "–"}</small></b></div><div class="list-row"><div class="list-main"><strong>Signing bonus</strong></div><b>${money(d.contract.raw?.signon_bonus)}</b></div></div>` : '<span class="muted">No contract in the confirmed export scope.</span>'}</section><section class="card pad"><h3 class="card-title">Loan / youth / awards</h3><div class="list">${d.loan ? `<div class="list-row"><div class="list-main"><strong>Active loan</strong><small>until ${dateText(d.loan.loan_end_date)}</small></div>${clubLink(d.loan.loan_team_ea_id, d.loan.raw?.loan_team_name)}</div>` : ""}${d.youth ? `<div class="list-row"><div class="list-main"><strong>Youth export</strong><small>${num(d.youth.raw?.months_in_squad)} months in squad</small></div>${statusBadge(`Tier ${d.youth.raw?.player_tier || "–"}`)}</div>` : ""}${d.awards.map((a: any) => `<div class="list-row"><div class="list-main"><strong>Award ${esc(a.award_type_id)}</strong><small>Season ${esc(a.season)}</small></div><b>${num(a.count)}×</b></div>`).join("") || (!d.loan && !d.youth ? '<span class="muted">No further records.</span>' : "")}</div></section></div>${playerCareerPathView(d.careerPath || {})}</div>`;
    if (state.playerTab === "overview") {
        const position = d.positionEvidence || {}, observed = position.observed || [];
        const observedText = observed.length ? observed.map((item:any) => `${positionBadge(item.position)} ${num(item.matches)} jogos · ${num(item.minutes)} min`).join(" · ") : "N/D — nenhuma posição observada confiável";
        const recorded = d.performances?.find((row: any) => row.fixture_id && row.minutes_played > 0);
        const detailed = d.detailedMatches?.find((match: any) => match.fixtureId && match.stats?.minutes_played > 0);
        const useDetail = detailed && (!recorded || detailed.date > recorded.date || detailed.fixtureId === recorded.fixture_id
            || (detailed.date === recorded.date && detailed.postSnapshot));
        const recent = useDetail ? {
            fixtureId: detailed.fixtureId, date: detailed.date, label: detailedPlayerMatchLabel(detailed),
            minutes: detailed.stats.minutes_played, rating: detailed.stats.game_rating,
            position: observedPositionOf(d.performances?.find((row: any) => row.fixture_id === detailed.fixtureId)),
        } : recorded ? {
            fixtureId: recorded.fixture_id, date: recorded.date,
            label: [recorded.home_team_name, recorded.away_team_name].filter(Boolean).join(" × ") || dateText(recorded.date),
            minutes: recorded.minutes_played, rating: recorded.rating, position: observedPositionOf(recorded),
        } : null;
        const appearance = recent ? `<section class="card pad"><h3 class="card-title">${esc(tr("lastAppearance"))}</h3>
            ${matchLink(recent.fixtureId, recent.label)}
            <span class="chip">${esc(dateText(recent.date))}</span>
            ${useDetail && detailed.partialRecovery ? partialPlayerMatchBadge() : ""}${useDetail ? inferredRatingBadge(detailed.stats) : ""}
            <div class="grid three-col">${metric(tr("minutesPlayed"),num(recent.minutes),"")}${metric(tr("matchRating"),num(recent.rating,1),"")}${metric(tr("matchPosition"),esc(recent.position || "N/D"),"")}</div></section>` : "";
        body = `${appearance}<section class="card pad"><h3 class="card-title">Posição cadastrada e observada</h3><p>${positionBadge(position.registered || p.primary_position)} cadastrada · ${observedText}</p><p class="data-note">A posição observada vem do histórico de atuações do snapshot selecionado; minutos por fase da partida não foram registrados.</p></section>${body}`;
    }
    if (reviewNotice) body = `<p class="data-note" role="status">${esc(reviewNotice)}</p>${body}`;
    const activeKit = d.teamIdentity?.kits?.find((k: any) => Number(k.kitType) === (String(p.primary_position).toUpperCase() === "GK" ? 2 : 0));
    content.innerHTML = `<div class="content-inner">${pageHead(p.display_name || tr("playerOverview"), dateText(d.snapshot.career_date), d.roster?.player_ea_id
        ? `<button class="button" data-route="player-comparison" data-compare-player="${rawId(p.ea_player_id)}">${tr("menuComparePlayers")}</button>` : "")}<section class="card profile-hero media-profile-hero player-profile-banner" ${identityStyle(d.teamIdentity)}><div class="profile-media-stage"><div class="profile-kit-display">${activeKit ? kitCard(activeKit) : ""}</div><div class="profile-portrait-display">${playerPortrait(d.media, p.display_name, "player-portrait-large")}</div></div><div class="profile-copy"><div class="profile-club-line">${d.teamIdentity ? identityLogo(d.teamIdentity, p.team_name, "profile-club-logo") : ""}${p.team_ea_id ? clubLink(p.team_ea_id, p.team_name) : "Free agent"}</div><h1>${esc(p.display_name)}</h1><div class="profile-ea-id">EA ID ${num(p.ea_player_id)}</div><div class="profile-badges">${p.is_captain?statusBadge("Captain","blue"):""}${positionBadge(p.primary_position)}${overallBadge(p.overall)}${overallBadge(p.potential)}${d.nationality ? nationalityFlag(d.nationality) : ""}<span class="chip player-age-chip"><b>Age</b>&nbsp; ${p.age == null ? "–" : `${num(p.age)} years`}</span><span class="chip" title="Estimated by Project Atlas Tracker"><b>Market value</b>&nbsp; ${money(market.value)}</span><span class="chip" title="${esc(wage.label||"Tracker wage estimate")} · ${money(wage.annual)} per year"><b>Wage/week</b>&nbsp; ${weeklyWageText(wage.value)}</span><span class="chip">${num(p.height)} cm</span><span class="chip">${num(p.weight)} kg</span>${d.youth ? statusBadge("Youth", "good") : ""}</div><div class="profile-hero-stats"><div><span>Appearances</span><strong>${num(knownAppearances)}</strong></div><div><span>Goals</span><strong>${num(d.totals.goals)}</strong></div><div><span>Assists</span><strong>${num(d.totals.assists)}</strong></div><div><span>Avg rating</span><strong>${ratingValue(d.totals.average_rating,true)}</strong></div></div></div><div class="profile-number" aria-label="Shirt number ${r.jersey_number ? num(r.jersey_number) : "not assigned"}">${r.jersey_number ? num(r.jersey_number) : "–"}</div></section><div class="tabbar" style="margin-top:14px">${tabs.map((t: any) => `<button data-player-tab="${t}" class="${state.playerTab === t ? "active" : ""}">${tabLabels[t]}</button>`).join("")}</div>${body}</div>`;
}
function clubLeagueTable(data: any, currentTeamId: number, aliases: Map<number,string>=new Map()): string {
    const items=data?.items||[];
    if(!items.length) return emptyState("No Atlas league table","This league is either simulated in greater depth by EA or the Atlas season has not started yet.");
    const rows=items.map((row:any)=>{const displayName=aliases.get(Number(row.team_ea_id))||row.team_name,partial=!!row.aggregate_only,isFc=row.source==="fc_aggregate";return `<tr class="${Number(row.team_ea_id)===Number(currentTeamId)?"current-team":""}"><td class="center"><strong>${num(row.position)}</strong></td><td><span class="inline-identity">${identityLogo(row.identity,displayName,"table-club-logo")}${row.team_ea_id?clubLink(row.team_ea_id,displayName):esc(displayName||"–")}</span></td><td class="num">${num(row.matches_played)}</td><td class="num">${partial?"–":num(row.wins)}</td><td class="num">${partial?"–":num(row.draws)}</td><td class="num">${partial?"–":num(row.losses)}</td><td class="num">${partial?"–":`${num(row.goals_for)}:${num(row.goals_against)}`}</td><td class="num">${partial?"–":`${Number(row.goal_difference)>0?"+":""}${num(row.goal_difference)}`}</td><td class="num"><strong>${num(row.points)}</strong></td><td>${statusBadge(isFc?"FC26 table":(row.source_label||"Atlas simulation"),isFc?"good":"blue")}</td></tr>`;});
    const calendar=data.calendar||{};
    const splitTable=(title:string,splitItems:any[])=>{
        if(!splitItems?.length) return "";
        const splitRows=splitItems.map((row:any)=>{const displayName=aliases.get(Number(row.team_ea_id))||row.team_name;return `<tr class="${Number(row.team_ea_id)===Number(currentTeamId)?"current-team":""}"><td class="center"><strong>${num(row.position)}</strong></td><td><span class="inline-identity">${identityLogo(row.identity,displayName,"table-club-logo")}${row.team_ea_id?clubLink(row.team_ea_id,displayName):esc(displayName||"–")}</span></td><td class="num">${num(row.matches_played)}</td><td class="num">${num(row.wins)}</td><td class="num">${num(row.draws)}</td><td class="num">${num(row.losses)}</td><td class="num">${num(row.goals_for)}:${num(row.goals_against)}</td><td class="num">${Number(row.goal_difference)>0?"+":""}${num(row.goal_difference)}</td><td class="num"><strong>${num(row.points)}</strong></td></tr>`;}).join("");
        return `<details class="league-split-table"><summary>${esc(title)}</summary>${table([{label:"#",cls:"center"},{label:"Club"},{label:"P",cls:"num"},{label:"W",cls:"num"},{label:"D",cls:"num"},{label:"L",cls:"num"},{label:"Goals",cls:"num"},{label:"GD",cls:"num"},{label:"Pts",cls:"num"}],splitRows)}</details>`;
    };
    const splitTables=splitTable("Home table",data.homeItems||[])+splitTable("Away table",data.awayItems||[]);
    return `<section class="card club-league-table"><header class="card-header"><div><h2>${esc(data.leagueName||"League table")}</h2><span>${calendar.lastUpdateDate?`As of ${dateText(calendar.lastUpdateDate)} · `:""}${num(calendar.completedRounds)} of ${num(calendar.totalRounds)} rounds</span></div>${statusBadge(data.modelId||"Atlas World Simulation","blue")}</header>${table([{label:"#",cls:"center"},{label:"Club"},{label:"P",cls:"num"},{label:"W",cls:"num"},{label:"D",cls:"num"},{label:"L",cls:"num"},{label:"Goals",cls:"num"},{label:"GD",cls:"num"},{label:"Pts",cls:"num"},{label:"Source"}],rows)}${splitTables}<div class="data-note">${esc(data.notice||"")}</div></section>`;
}

async function renderClub(isCurrent: () => boolean) {
    const [d,clubNames]=await Promise.all([
        api(`/api/snapshots/${state.snapshotId}/clubs/${Number(state.routeData.id)}`),
        api(`/api/careers/${state.careerId}/club-names`),
    ]);
    if (!isCurrent()) return;
    const t=d.team||{}, l=d.leagueState||{}, identity=d.identity||{};
    const managedClub=t.ea_team_id===d.snapshot?.managed_team_ea_id;
    const weeklyWageText = managedClub ? money : moneyFull;
    const aliases=new Map<number,string>((clubNames.items||[]).map((item:any)=>[Number(item.eaTeamId),String(item.displayName)]));
    const clubNameOverride=(clubNames.items||[]).find((item:any)=>Number(item.eaTeamId)===Number(t.ea_team_id));
    const displayName=clubNameOverride?.displayName||t.team_name;
    t.team_name=displayName;
    const stadium=identity.stadiums?.[0], stadiumWithImage=identity.stadiums?.find((item:any)=>item.variants?.length), stadiumImage=stadiumWithImage?.variants?.[0];
    const activeTab=state.clubTab||"overview";
    const tabs=[
        ["overview","Overview"],["squad","Squad"],["matches","Matches"],["competitions","Competitions"],
        ["league","League & development"],["media","Media & name"],
    ];
    const scorer=`<section class="card"><header class="card-header"><h2>Scorer</h2></header><div class="card-body list">${(d.leaders||[]).map((p:any)=>`<div class="list-row">${playerPortrait(p.media,p.display_name,"list-portrait")}<div class="list-main">${playerLink(p.player_ea_id,p.display_name)}<small>${num(p.appearances)} appearances · ${esc(p.source==="hybrid"?"Snapshot + Atlas league":p.source==="simulated"?"Atlas simulation":"Snapshot")}</small></div><div class="list-value"><strong>${num(p.goals)} G</strong><small>${num(p.assists)} A</small></div></div>`).join("")||'<span class="muted">No scoring data.</span>'}</div></section>`;
    const competitions=`<section class="card pad"><h3 class="card-title">Competitions</h3><div class="list">${(d.competitions||[]).map((c:any)=>`<div class="list-row">${identityLogo(c.identity,c.competition_name,"inline-logo")}<div class="list-main">${c.competition_object_id?competitionLink(c.competition_object_id,c.competition_name):esc(c.competition_name||"–")}<small>${num(c.completed)} of ${num(c.matches)} completed${c.source_label?` · ${esc(c.source_label)}`:""}</small></div></div>`).join("")||'<span class="muted">No competitions.</span>'}</div></section>`;
    const squad=`<section class="card"><header class="card-header"><h2>Squad</h2><span>${num(d.squad?.length)} players</span></header>${table([{label:"#",cls:"center"},{label:"Player"},{label:"Age",cls:"center"},{label:"Pos.",cls:"center"},{label:"OVR",cls:"center"},{label:"POT",cls:"center"},{label:"Market value",cls:"num"},{label:"Wage",cls:"num"},{label:"Contract"}],(d.squad||[]).map((p:any)=>`<tr><td class="center">${num(p.jersey_number)}</td><td><div class="player-line">${playerPortrait(p.media,p.display_name,"table-portrait")}<div class="player-line-copy">${playerLink(p.ea_player_id,p.display_name)}</div></div></td><td class="center" data-sort="${p.age ?? 999}">${p.age == null ? "–" : num(p.age)}</td><td class="center" data-sort="${positionOrder(p.primary_position,p.raw?.primary_position_id||p.primary_position_id)}">${positionBadge(p.primary_position)}</td><td class="center">${overallBadge(p.overall)}</td><td class="center">${overallBadge(p.potential)}</td><td class="num" title="${financialHint(p.financial,"market")}">${money(p.market_value)}</td><td class="num" title="${financialHint(p.financial,"wage")}">${weeklyWageText(p.weekly_wage)}</td><td>${esc(p.contract_valid_until||"–")}</td></tr>`))}</section>`;
    const matches=`<section class="card"><header class="card-header"><h2>Matches</h2><span>${num(d.matches?.length)} in snapshot</span></header>${renderMatchRows((d.matches||[]).slice().reverse())}</section>`;
    const leagueHistory=`<div class="grid two-col"><section class="card pad"><h3 class="card-title">Club development</h3>${lineChart(d.history||[],["overall","attack"])}</section><section class="card pad"><div class="card-title-row"><h3 class="card-title">League path</h3><span>${num((d.leagueHistory||[]).length)} seasons</span></div>${leaguePositionChart(d.leagueHistory||[])}${(d.leagueHistory||[]).length?`<div class="compact-history-list league-season-results">${d.leagueHistory.map((h:any)=>`<div><strong>${esc(h.season_label)}</strong><span>${esc(h.league_name)}</span><b>${esc(h.position_display||"–")}</b>${h.movement==="promotion"?statusBadge("Promotion","good"):h.movement==="relegation"?statusBadge("Relegation","bad"):h.movement==="same"?statusBadge("same league"):statusBadge(h.movement==="first"?"Start":"unknown")}${statusBadge(h.source_label,h.source==="manual"?"good":"")}</div>`).join("")}</div>`:""}</section></div>${clubLeagueTable(d.leagueTable||{},Number(t.ea_team_id),aliases)}`;
    const mediaAndName=`${(identity.kits?.length||identity.stadiums?.length||t.stadium_capacity)?`<div class="grid two-col"><section class="card pad"><h3 class="card-title">Kits</h3><div class="kit-grid">${(identity.kits||[]).map(kitCard).join("")||'<span class="muted">No kits found.</span>'}</div></section><section class="card pad"><h3 class="card-title">Stadium</h3>${identity.stadiums?.length?identity.stadiums.map((item:any)=>`<div class="stadium-block"><div class="card-title-row"><strong>${esc(item.name)}</strong>${statusBadge(item.stadiumTypeLabel||"Unknown type",item.stadiumType==="authentic"?"good":"blue")}</div><div class="stadium-facts"><span>Capacity <b>${t.stadium_capacity==null?"–":num(t.stadium_capacity)}</b></span><span>Stadium ID <b>${num(item.stadiumId)}</b></span></div><small>Capacity comes from the selected club snapshot.</small><div class="stadium-gallery">${item.variants?.length?item.variants.map((v:any)=>`<figure><img src="${esc(v.url)}" alt="${esc(item.name)}" loading="lazy"><figcaption>Variant ${esc(v.variant||"–")}</figcaption></figure>`).join(""):'<span class="muted">No stadium images imported yet.</span>'}</div></div>`).join(""):'<span class="muted">No stadium assigned.</span>'}</section></div>`:""}<section class="card pad"><div class="card-title-row"><h3 class="card-title">Club name in Tracker</h3>${clubNameOverride?.overridden?statusBadge("Manually adjusted","good"):statusBadge("Snapshot")}</div><p>${esc(displayName)}</p><small>Snapshot name: ${esc(t.team_name_original||clubNameOverride?.originalName||t.team_name)}</small>${clubNameOverride?.note?`<p>${esc(clubNameOverride.note)}</p>`:""}</section>`;
    let body="";
    if(activeTab==="overview") body=`<div class="grid metrics club-metrics">${metric("Squad",num(d.summary.squad_count),"players")}${metric("Avg. OVR",num(d.summary.average_overall,1),"squad strength","green")}${metric("Avg. POT",num(d.summary.average_potential,1),"squad potential","blue")}${metric("Squad value",money(t.club_worth),"club value")}${metric("Wages",weeklyWageText(d.summary.wage_total),"per week","amber")}${metric("Stadium capacity",t.stadium_capacity==null?"–":num(t.stadium_capacity),stadium?.name||"snapshot value")}</div><div class="grid two-col">${scorer}${competitions}</div>`;
    else if(activeTab==="squad") body=squad;
    else if(activeTab==="matches") body=matches;
    else if(activeTab==="competitions") body=competitions;
    else if(activeTab==="league") body=leagueHistory;
    else body=mediaAndName;
    content.innerHTML=`<div class="content-inner wide">${pageHead(displayName,`EA Team ID ${num(t.ea_team_id)} · ${esc(t.league_name||"")}`)}<section class="card hero club-profile-hero" style="--club-primary:${esc(identity.colors?.[0]||'#123653')};--club-secondary:${esc(identity.colors?.[1]||'#0b1929')};--club-accent:${esc(identity.colors?.[2]||identity.colors?.[1]||'#20df83')};${stadiumImage?`background-image:linear-gradient(90deg,rgba(4,12,22,.94),rgba(4,12,22,.65)),url('${esc(stadiumImage.url)}')`:''}"><div class="hero-content">${identityLogo(identity,displayName,"hero-club-logo")}<div class="hero-copy"><p>CLUB PROFILE</p><h1>${esc(displayName)}</h1><p>${esc(t.league_name||"League unavailable")} · Table position ${l.current_table_position?`#${num(l.current_table_position)}`:"–"}${l.position_source_label?` · ${esc(l.position_source_label)}`:""}</p><div class="hero-meta"><span class="chip accent">OVR ${num(t.overall)}</span><span class="chip">ATT ${num(t.attack)}</span><span class="chip">MID ${num(t.midfield)}</span><span class="chip">DEF ${num(t.defence)}</span></div></div></div></section><div class="tabbar club-profile-tabs">${tabs.map(([id,label])=>`<button data-club-tab="${id}" class="${activeTab===id?"active":""}">${label}</button>`).join("")}</div>${body}</div>`;
}
