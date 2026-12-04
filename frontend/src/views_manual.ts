function manualSeasonTitle(season: ManualSeason): string {
    const years = season.start_year && season.end_year ? `${season.start_year}/${String(season.end_year).slice(-2)}` : "";
    return years ? `${season.label} · ${years}` : season.label;
}

function manualSourceBadge(): string {
    return statusBadge("manual", "good");
}

function manualUpdated(value: any): string {
    return value ? `<small class="manual-updated">Updated ${dateText(String(value).slice(0, 10))}</small>` : "";
}

function manualPreferenceKey(): string { return `project-atlas-tracker-manual-${state.careerId || "none"}`; }
function manualPreferences(): JsonRecord {
    try { return JSON.parse(localStorage.getItem(manualPreferenceKey()) || "{}"); }
    catch { return {}; }
}
function saveManualPreferences(values: JsonRecord): void {
    localStorage.setItem(manualPreferenceKey(), JSON.stringify({...manualPreferences(), ...values}));
}

function bindManualKeyboard(form: HTMLFormElement, saveNext?: HTMLElement | null): void {
    form.addEventListener("keydown", event => {
        if (!(event.ctrlKey || event.metaKey) || event.key !== "Enter") return;
        event.preventDefault();
        if (event.shiftKey && saveNext instanceof HTMLButtonElement) saveNext.click();
        else form.requestSubmit();
    });
}

function bindUnknownFee(form: ParentNode): void {
    const checkbox = $<HTMLInputElement>("[name='feeUnknown']", form);
    const input = $<HTMLInputElement>("[name='fee']", form);
    if (!checkbox || !input) return;
    const sync = () => { input.disabled = checkbox.checked; if (checkbox.checked) input.value = ""; };
    checkbox.addEventListener("change", sync); sync();
}

function manualFormActions(cancelLabel: string = "Cancel", saveNext: boolean = false): string {
    return `<div class="manual-form-actions"><small>Ctrl+Enter saves${saveNext ? " · Ctrl+Shift+Enter saves and opens the next player" : ""}</small><button type="button" class="button" data-manual-cancel>${esc(cancelLabel)}</button>${saveNext ? `<button type="button" class="button" data-manual-save-next><span data-icon="save"></span>Save & next player</button>` : ""}<button type="submit" class="button primary"><span data-icon="save"></span>Save</button></div>`;
}

function manualPlayerPicker(name: string = "", playerId: any = "", requireLinked: boolean = false): string {
    return `<label class="span-2 manual-player-field"><span>Player</span><div class="manual-player-picker"><input name="displayName" data-manual-player-search required value="${esc(name)}" placeholder="Enter at least two characters" autocomplete="off"><input type="hidden" name="playerEaId" value="${playerId ?? ""}"><div class="manual-player-results" data-manual-player-results hidden></div></div><small data-manual-player-selection>${playerId ? `Linked to EA ID ${num(playerId)}` : requireLinked ? "Choose a search result linked to an EA ID to save development." : "All players in the career are searched; custom names remain possible."}</small></label>`;
}

function manualSeasonForm(season?: ManualSeason): string {
    const current = season || {} as ManualSeason;
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${season ? "Edit season" : "Create historical season"}</h3>
      <form id="manualSeasonForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}">
        <div class="manual-form-grid">
          <label><span>Season number</span><input name="seasonNumber" type="number" min="1" max="100" required value="${Number.isFinite(Number(current.season_index)) ? Number(current.season_index) + 1 : ""}" placeholder="1"></label>
          <label><span>Label</span><input name="label" required maxlength="120" value="${esc(current.label || "")}" placeholder="e.g. Season 1"></label>
          <label><span>Start year</span><input name="startYear" type="number" min="1900" max="2200" required value="${current.start_year ?? ""}" placeholder="2023"></label>
          <label><span>End year</span><input name="endYear" type="number" min="1900" max="2201" required value="${current.end_year ?? ""}" placeholder="2024"></label>
          <label class="span-2"><span>Managed club</span><input name="managedTeamName" list="manualTeamNames" value="${esc(current.managed_team_name || "")}" placeholder="Club name"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="3" maxlength="2000" placeholder="Optional">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}

function manualCompetitionForm(seasonId: number, competition?: ManualCompetition): string {
    const current = competition || {} as ManualCompetition;
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${competition ? "Edit competition" : "Add competition"}</h3>
      <form id="manualCompetitionForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label><span>Type</span><select name="competitionType"><option value="league" ${current.competition_type === "league" ? "selected" : ""}>League</option><option value="cup" ${current.competition_type === "cup" ? "selected" : ""}>Cup</option><option value="supercup" ${current.competition_type === "supercup" ? "selected" : ""}>Supercup</option><option value="playoff" ${current.competition_type === "playoff" ? "selected" : ""}>Play-offs</option><option value="other" ${!current.competition_type || current.competition_type === "other" ? "selected" : ""}>Other</option></select></label>
          <label><span>Competition name</span><input name="competitionName" list="manualCompetitionNames" required value="${esc(current.competition_name || "")}" placeholder="z. B. 2. Bundesliga"></label>
          <label><span>League position</span><input name="finalPosition" type="number" min="1" max="999" value="${current.final_position ?? ""}" placeholder="league only"></label>
          <label><span>Final result</span><input name="resultText" maxlength="160" value="${esc(current.result_text || "")}" placeholder="e.g. Quarter-final / Winner"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}

function manualStatForm(seasonCompetitions: ManualCompetition[], stat?: ManualPlayerStat): string {
    const current = stat || {} as ManualPlayerStat;
    const selectedCompetition = Number(current.manual_competition_id || state.manualDraftCompetitionId || seasonCompetitions[0]?.id);
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${stat ? "Edit player statistics" : "Add player statistics"}</h3>
      <form id="manualStatForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}">
        <div class="manual-form-grid">
          <label class="span-2"><span>Competition</span><select name="competitionId" required>${seasonCompetitions.map(c => `<option value="${c.id}" ${selectedCompetition === Number(c.id) ? "selected" : ""}>${esc(c.competition_name)}</option>`).join("")}</select></label>
          ${manualPlayerPicker(current.display_name || "", current.player_ea_id)}
          <label><span>Matches</span><input name="appearances" type="number" min="0" max="999" value="${current.appearances ?? 0}"></label>
          <label><span>Goals</span><input name="goals" type="number" min="0" max="999" value="${current.goals ?? 0}"></label>
          <label><span>Assists</span><input name="assists" type="number" min="0" max="999" value="${current.assists ?? 0}"></label>
          <label><span>Clean sheets</span><input name="cleanSheets" type="number" min="0" max="999" value="${current.clean_sheets ?? 0}"></label>
          <label><span>Avg. rating</span><input name="averageRating" type="text" inputmode="decimal" value="${current.average_rating ?? ""}" placeholder="7,25"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="1000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions("Cancel", !stat)}
      </form></section>`;
}

function manualTransactionForm(seasonId: number, transaction?: ManualTransaction): string {
    const current = transaction || {} as ManualTransaction;
    const prefs = manualPreferences();
    const counterparty = current.direction === "incoming" ? current.from_team_name : current.to_team_name;
    const counterpartyId = current.direction === "incoming" ? current.from_team_ea_id : current.to_team_ea_id;
    const defaultType = current.transaction_type || prefs.transactionType || "transfer";
    const defaultDirection = current.direction || prefs.direction || "incoming";
    const defaultCounterparty = counterparty || prefs.counterpartyTeamName || "";
    const feeUnknown = !transaction ? Boolean(prefs.feeUnknown) : current.fee == null;
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${transaction ? "Edit movement" : "Add transfer or loan"}</h3>
      <form id="manualTransactionForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label><span>Movement</span><select name="transactionType"><option value="transfer" ${defaultType !== "loan" ? "selected" : ""}>Transfer</option><option value="loan" ${defaultType === "loan" ? "selected" : ""}>Loan</option></select></label>
          <label><span>Direction</span><select name="direction"><option value="incoming" ${defaultDirection !== "outgoing" ? "selected" : ""}>Incoming</option><option value="outgoing" ${defaultDirection === "outgoing" ? "selected" : ""}>Outgoing</option></select></label>
          ${manualPlayerPicker(current.display_name || "", current.player_ea_id)}
          <label><span>Other club</span><input name="counterpartyTeamName" list="manualTeamNames" required value="${esc(defaultCounterparty)}" placeholder="selling / buying club"></label>
          <label><span>Other club-ID</span><input name="counterpartyTeamEaId" type="number" min="1" value="${counterpartyId ?? ""}"></label>
          <label><span>Fee</span><input name="fee" type="number" min="0" step="1" value="${current.fee ?? ""}" placeholder="in euros"></label>
          <label class="manual-check"><span>Fee known?</span><span><input name="feeUnknown" type="checkbox" ${feeUnknown ? "checked" : ""}> Unknown</span></label>
          <label><span>Date</span><input name="transactionDate" type="date" value="${esc(current.transaction_date || "")}"></label>
          <label><span>Loan end</span><input name="loanEndDate" type="date" value="${esc(current.loan_end_date || "")}"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions("Cancel", !transaction)}
      </form></section>`;
}

function manualLeagueFinishForm(seasonId: number, finish?: ManualLeagueFinish): string {
    const current = finish || {} as ManualLeagueFinish;
    return `<section class="card pad manual-editor-card"><h3 class="card-title">${finish ? "Edit league finish" : "Add league finish"}</h3>
      <form id="manualLeagueFinishForm" class="manual-form">
        <input type="hidden" name="id" value="${current.id || ""}"><input type="hidden" name="seasonId" value="${seasonId}">
        <div class="manual-form-grid">
          <label class="span-2"><span>Club</span><input name="teamName" list="manualTeamNames" required value="${esc(current.team_name || "")}" placeholder="Club name"></label>
          <label><span>Club EA ID</span><input name="teamEaId" type="number" min="1" value="${current.team_ea_id ?? ""}" placeholder="optional"></label>
          <label><span>League</span><input name="leagueName" list="manualLeagueNames" required value="${esc(current.league_name || "")}" placeholder="z. B. Bundesliga"></label>
          <label><span>League EA ID</span><input name="leagueEaId" type="number" min="1" value="${current.league_ea_id ?? ""}" placeholder="optional"></label>
          <label><span>Final position</span><input name="finalPosition" type="number" min="1" max="999" required value="${current.final_position ?? ""}" placeholder="1"></label>
          <label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="2000">${esc(current.notes || "")}</textarea></label>
        </div>${manualFormActions()}
      </form></section>`;
}

function manualDataLists(data: ManualDataResponse): string {
    return `<datalist id="manualTeamNames">${data.references.teams.map((t: any) => `<option value="${esc(t.team_name)}">EA-ID ${num(t.ea_team_id)}</option>`).join("")}</datalist>
      <datalist id="manualCompetitionNames">${data.references.competitions.map((c: any) => `<option value="${esc(c.competition_name)}">Object-ID ${num(c.competition_object_id)}</option>`).join("")}</datalist>
      <datalist id="manualLeagueNames">${data.references.leagues.map((l: any) => `<option value="${esc(l.league_name)}">EA-ID ${num(l.ea_league_id)}</option>`).join("")}</datalist>`;
}

function manualCompetitionSection(data: ManualDataResponse, season: ManualSeason, competitions: ManualCompetition[]): string {
    const editing = state.manualEditKind === "competition" ? competitions.find(c => Number(c.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "competition" ? manualCompetitionForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="competition">Add competition</button></div>`}
      <section class="card"><header class="card-header"><h2>Competitions</h2><span>${manualSourceBadge()}</span></header>${competitions.length ? table([
        { label: "Competition" }, { label: "Type" }, { label: "Position", cls: "center" }, { label: "Result" }, { label: "Actions", sortable: false }
      ], competitions.map(c => `<tr><td><strong>${esc(c.competition_name)}</strong>${manualUpdated(c.updated_at)}</td><td>${statusBadge(c.competition_type)}</td><td class="center">${c.final_position ? `#${num(c.final_position)}` : "–"}</td><td>${esc(c.result_text || "–")}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="competition" data-id="${c.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="competitions" data-id="${c.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No competitions recorded yet.</span></div>`}</section>`;
}

function manualQuickStatsForm(competitions: ManualCompetition[]): string {
    const selected = Number(state.manualDraftCompetitionId || manualPreferences().competitionId || competitions[0]?.id);
    const rows = Array.from({length: 6}, (_, index) => `<fieldset class="manual-quick-stat-row" data-quick-stat-row><legend>Row ${index + 1}</legend>${manualPlayerPicker()}<div class="quick-stat-numbers"><label><span>Apps</span><input name="appearances" type="number" min="0" max="999" value="0"></label><label><span>G</span><input name="goals" type="number" min="0" max="999" value="0"></label><label><span>A</span><input name="assists" type="number" min="0" max="999" value="0"></label><label><span>CS</span><input name="cleanSheets" type="number" min="0" max="999" value="0"></label><label><span>Avg.</span><input name="averageRating" inputmode="decimal" placeholder="7,25"></label></div></fieldset>`).join("");
    return `<section class="card pad manual-editor-card quick-entry-card"><div class="card-title-row"><div><h3 class="card-title">Quick entry</h3><span>Choose a competition and save several players in one pass.</span></div><button type="button" class="button" data-manual-quick-toggle>Close</button></div><form id="manualQuickStatsForm"><label class="quick-entry-competition"><span>Competition for all rows</span><select name="competitionId">${competitions.map(c=>`<option value="${c.id}" ${Number(c.id)===selected?"selected":""}>${esc(c.competition_name)}</option>`).join("")}</select></label><div class="manual-quick-stat-grid">${rows}</div><div class="manual-form-actions"><small>Empty rows are skipped · Ctrl+Enter saves all completed rows</small><button type="submit" class="button primary">Save all completed rows</button></div></form></section>`;
}

function manualStatsSection(data: ManualDataResponse, season: ManualSeason, competitions: ManualCompetition[], stats: ManualPlayerStat[]): string {
    const editing = state.manualEditKind === "stat" ? stats.find(s => Number(s.id) === Number(state.manualEditId)) : undefined;
    const form = competitions.length ? manualStatForm(competitions, editing) : `<div class="card pad"><span class="muted">Create at least one competition first.</span></div>`;
    return `${state.manualQuickEntry && competitions.length ? manualQuickStatsForm(competitions) : state.manualEditKind === "stat" ? form : `<div class="manual-section-actions"><button class="button" data-manual-quick-toggle ${competitions.length ? "" : "disabled"}>Quick entry</button><button class="button primary" data-manual-new="stat" ${competitions.length ? "" : "disabled"}>Add individual statistics</button></div>`}
      <section class="card"><header class="card-header"><h2>Player statistics by competition</h2><span>${manualSourceBadge()}</span></header>${stats.length ? table([
        { label: "Player" }, { label: "Competition" }, { label: "Apps", cls: "num" }, { label: "G", cls: "num" }, { label: "A", cls: "num" }, { label: "CS", cls: "num" }, { label: "Avg. rating", cls: "num" }, { label: "Actions", sortable: false }
      ], stats.map(s => `<tr><td>${s.player_ea_id ? `<strong>${playerLink(s.player_ea_id, s.display_name)}</strong><small>EA-ID ${num(s.player_ea_id)}</small>` : `<strong>${esc(s.display_name)}</strong><small class="manual-unlinked">not linked</small>`}${manualUpdated(s.updated_at)}</td><td>${esc(s.competition_name)}</td><td class="num">${num(s.appearances)}</td><td class="num">${num(s.goals)}</td><td class="num">${num(s.assists)}</td><td class="num">${num(s.clean_sheets)}</td><td class="num">${ratingValue(s.average_rating, true)}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="stat" data-id="${s.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="stats" data-id="${s.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No player statistics recorded yet.</span></div>`}</section>`;
}

function manualTransactionsSection(season: ManualSeason, transactions: ManualTransaction[]): string {
    const editing = state.manualEditKind === "transaction" ? transactions.find(t => Number(t.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "transaction" ? manualTransactionForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="transaction">Add transfer or loan</button></div>`}
      <section class="card"><header class="card-header"><h2>Transfers and loans</h2><span>${manualSourceBadge()}</span></header>${transactions.length ? table([
        { label: "Player" }, { label: "Type" }, { label: "Direction" }, { label: "From" }, { label: "To" }, { label: "Fee", cls: "num" }, { label: "Date" }, { label: "Actions", sortable: false }
      ], transactions.map(t => `<tr><td><strong>${t.player_ea_id ? playerLink(t.player_ea_id, t.display_name) : esc(t.display_name)}</strong>${t.player_ea_id ? `<small>EA-ID ${num(t.player_ea_id)}</small>` : `<small class="manual-unlinked">not linked</small>`}${manualUpdated(t.updated_at)}</td><td>${statusBadge(t.transaction_type === "loan" ? "Loan" : "Transfer")}</td><td>${statusBadge(t.direction === "incoming" ? "Incoming" : "Outgoing", t.direction === "incoming" ? "good" : "")}</td><td>${esc(t.from_team_name || "–")}</td><td>${esc(t.to_team_name || "–")}</td><td class="num">${t.fee === null || t.fee === undefined ? "–" : money(t.fee)}</td><td>${t.transaction_date ? dateText(t.transaction_date) : "–"}${t.loan_end_date ? `<small>until ${dateText(t.loan_end_date)}</small>` : ""}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="transaction" data-id="${t.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="transactions" data-id="${t.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No transfers or loans recorded yet.</span></div>`}</section>`;
}

function manualLeagueFinishesSection(season: ManualSeason, finishes: ManualLeagueFinish[]): string {
    const editing = state.manualEditKind === "league-finish" ? finishes.find(f => Number(f.id) === Number(state.manualEditId)) : undefined;
    return `${state.manualEditKind === "league-finish" ? manualLeagueFinishForm(season.id, editing) : `<div class="manual-section-actions"><button class="button primary" data-manual-new="league-finish">Add league finish</button></div>`}
      <section class="card"><header class="card-header"><h2>League finishes aller clubs</h2><span>${manualSourceBadge()}</span></header>${finishes.length ? table([
        { label: "Club" }, { label: "League" }, { label: "Position", cls: "center" }, { label: "Source" }, { label: "Actions", sortable: false }
      ], finishes.map(f => `<tr><td><strong>${f.team_ea_id ? clubLink(f.team_ea_id, f.team_name) : esc(f.team_name)}</strong>${manualUpdated(f.updated_at)}</td><td>${esc(f.league_name)}</td><td class="center"><strong>#${num(f.final_position)}</strong></td><td>${statusBadge("Manual", "good")}</td><td><div class="row-actions"><button class="entity-link" data-manual-edit="league-finish" data-id="${f.id}">Edit</button><button class="entity-link danger-link" data-manual-delete="league-finishes" data-id="${f.id}">Delete</button></div></td></tr>`)) : `<div class="card-body"><span class="muted">No league finishes for other clubs recorded yet.</span></div>`}</section>`;
}

function manualChangesSection(data: ManualDataResponse): string {
    const labels: Record<string, string> = { season: "Season", competition: "Competition", player_stat: "Player statistics", transaction: "Transfer/loan", league_finish: "League finish", season_award: "Season award", season_report: "Season note" };
    return `<section class="card"><header class="card-header"><h2>Change log</h2><span>${num(data.changes.length)} entries</span></header>${data.changes.length ? table([
      { label: "Zeit" }, { label: "Aktion" }, { label: "Bereich" }, { label: "Datensatz" }
    ], data.changes.map((c: any) => `<tr><td>${esc(c.occurred_at)}</td><td>${statusBadge(c.action)}</td><td>${esc(labels[c.entity_type] || c.entity_type)}</td><td class="mono">#${num(c.entity_id)}</td></tr>`)) : `<div class="card-body"><span class="muted">No manual changes yet.</span></div>`}</section>`;
}

async function renderManualData(isCurrent: () => boolean): Promise<void> {
    const data = await api<ManualDataResponse>(`/api/careers/${state.careerId}/manual-data`);
    if (!isCurrent()) return;
    const clubNames = state.manualTab === "club-names" ? await api(`/api/careers/${state.careerId}/club-names`) : null;
    if (!isCurrent()) return;
    if (!state.manualSeasonId || !data.seasons.some(s => Number(s.id) === Number(state.manualSeasonId))) state.manualSeasonId = data.seasons.length ? Number(data.seasons[0].id) : null;
    const season = data.seasons.find(s => Number(s.id) === Number(state.manualSeasonId));
    const competitions = data.competitions.filter(c => Number(c.manual_season_id) === Number(state.manualSeasonId));
    const stats = data.stats.filter(s => Number(s.manual_season_id) === Number(state.manualSeasonId));
    const transactions = data.transactions.filter(t => Number(t.manual_season_id) === Number(state.manualSeasonId));
    const leagueFinishes = data.leagueFinishes.filter(f => Number(f.manual_season_id) === Number(state.manualSeasonId));
    const totals = { seasons: data.seasons.length, competitions: data.competitions.length, stats: data.stats.length, transactions: data.transactions.length, leagueFinishes: data.leagueFinishes.length };
    const seasonEditing = state.manualEditKind === "season" ? data.seasons.find(s => Number(s.id) === Number(state.manualEditId)) : undefined;
    let main = "";
    if (state.manualTab === "season-review") main = manualSeasonReviewSection(data);
    else if (state.manualTab === "club-names") main = manualClubNamesSection(clubNames);
    else if (state.manualTab === "development") main = manualDevelopmentEditor(data);
    else if (!season) main = manualSeasonForm(seasonEditing);
    else if (state.manualEditKind === "season") main = manualSeasonForm(state.manualEditId ? seasonEditing : undefined);
    else {
        const tabs = [["competitions", "Competitions"], ["league-finishes", "League finishes"], ["stats", "Player statistics"], ["transactions", "Transfers & loans"], ["changes", "Changes"]];
        let section = manualCompetitionSection(data, season, competitions);
        if (state.manualTab === "league-finishes") section = manualLeagueFinishesSection(season, leagueFinishes);
        if (state.manualTab === "stats") section = manualStatsSection(data, season, competitions, stats);
        if (state.manualTab === "transactions") section = manualTransactionsSection(season, transactions);
        if (state.manualTab === "changes") section = manualChangesSection(data);
        const uniquePlayers = new Set(stats.map(s => s.player_ea_id ? `ea:${s.player_ea_id}` : `name:${String(s.display_name).toLowerCase()}`)).size;
        const transfers = transactions.filter(t => t.transaction_type === "transfer").length;
        const loans = transactions.filter(t => t.transaction_type === "loan").length;
        main = `<section class="card manual-season-head"><div><p>HISTORICAL SEASON</p><h2>${esc(manualSeasonTitle(season))}</h2><span>${esc(season.managed_team_name || "Club not specified")}</span></div><div class="row-actions"><button class="button" data-manual-edit="season" data-id="${season.id}">Edit season</button><button class="button danger" data-manual-delete="seasons" data-id="${season.id}">Delete season</button></div></section>
          <div class="grid metrics manual-completeness">${metric("Competitions", num(competitions.length), "recorded")}${metric("Player", num(uniquePlayers), "with statistics", "green")}${metric("Statistic rows", num(stats.length), "player × competition", "blue")}${metric("Transfers / loans", `${transfers} / ${loans}`, "movements", "amber")}${metric("League finishes", num(leagueFinishes.length), "clubs")}</div>
          <div class="tabbar manual-tabs">${tabs.map(([key, label]) => `<button data-manual-tab="${key}" class="${state.manualTab === key ? "active" : ""}">${label}</button>`).join("")}</div>${section}`;
    }
    content.innerHTML = `<div class="content-inner wide">${pageHead("Historical data", "Add old seasons manually without changing imported snapshots", `<button class="button" data-manual-backup>Back up database</button><button class="button primary" data-manual-new="season">New season</button>`)}
      <div class="tabbar manual-tabs">${[["competitions","Historical seasons"],["development","Development"],["club-names","Club names"],["season-review","Season review & awards"]].map(([key,label])=>`<button data-manual-tab="${key}" class="${state.manualTab===key?"active":""}">${label}</button>`).join("")}</div>
      <div class="manual-safety-note card"><strong>Separate data source</strong><span>All entries on this page are marked as manual. Snapshot data remains unchanged.</span><span>${data.backups.length ? `Latest backup: ${esc(data.backups[0].name)}` : "No backup available yet"}</span></div>
      <div class="grid metrics">${metric("Seasons", num(totals.seasons), "maintained manually", "green")}${metric("Competitions", num(totals.competitions), "leagues and cups", "blue")}${metric("Statistic rows", num(totals.stats), "player × competition")}${metric("Movements", num(totals.transactions), "transfers and loans", "amber")}${metric("League finishes", num(totals.leagueFinishes), "clubs")}</div>
      ${["development","club-names","season-review"].includes(state.manualTab) ? `<main class="manual-main">${main}</main>` : `<div class="manual-layout"><aside class="card manual-season-list"><header class="card-header"><h2>Seasons</h2></header><div class="manual-season-buttons">${data.seasons.map(s => `<button data-manual-season="${s.id}" class="${Number(s.id) === Number(state.manualSeasonId) ? "active" : ""}"><strong>${esc(manualSeasonTitle(s))}</strong><span>${esc(s.managed_team_name || "Club unspecified")}</span><small>${num(s.competition_count)} Competitions · ${num(s.stat_count)} statistics · ${num(s.transaction_count)} movements · ${num(s.league_finish_count)} finishes</small></button>`).join("") || `<span class="muted">No historical season yet.</span>`}</div></aside><main class="manual-main">${main}</main></div>`}${manualDataLists(data)}</div>`;
    bindManualData(data);
    if (state.manualTab === "development") bindManualDevelopmentEditor(data);
    if (state.manualTab === "club-names") bindManualClubNames();
    if (state.manualTab === "season-review") bindManualSeasonReview(data);
}

function formPayload(form: HTMLFormElement): JsonRecord {
    const payload: JsonRecord = {};
    new FormData(form).forEach((value, key) => payload[key] = typeof value === "string" ? value.trim() : value);
    return payload;
}

function resolveManualReference(data: ManualDataResponse, kind: "team" | "competition" | "league", name: string): JsonRecord | undefined {
    const needle = name.trim().toLocaleLowerCase("de");
    const rows = kind === "team" ? data.references.teams : kind === "competition" ? data.references.competitions : data.references.leagues;
    const field = kind === "team" ? "team_name" : kind === "competition" ? "competition_name" : "league_name";
    return rows.find((row: any) => String(row[field] || "").trim().toLocaleLowerCase("de") === needle);
}

async function saveManualForm(entity: string, form: HTMLFormElement, data: ManualDataResponse, keepOpen: boolean = false): Promise<JsonRecord> {
    const payload = formPayload(form);
    if (entity === "seasons") {
        payload.seasonIndex = Number(payload.seasonNumber) - 1;
        const team = resolveManualReference(data, "team", String(payload.managedTeamName || ""));
        if (team) payload.managedTeamEaId = team.ea_team_id;
    }
    if (entity === "competitions") {
        const ref = resolveManualReference(data, "competition", String(payload.competitionName || ""));
        if (ref) { payload.competitionObjectId = ref.competition_object_id; payload.staticCompetitionId = ref.static_competition_id; }
    }
    if (entity === "transactions") {
        const team = resolveManualReference(data, "team", String(payload.counterpartyTeamName || ""));
        if (team && !payload.counterpartyTeamEaId) payload.counterpartyTeamEaId = team.ea_team_id;
        saveManualPreferences({
            transactionType: payload.transactionType,
            direction: payload.direction,
            counterpartyTeamName: payload.counterpartyTeamName,
            feeUnknown: Boolean(payload.feeUnknown),
        });
    }
    if (entity === "league-finishes") {
        const team = resolveManualReference(data, "team", String(payload.teamName || ""));
        const league = resolveManualReference(data, "league", String(payload.leagueName || ""));
        if (team && !payload.teamEaId) payload.teamEaId = team.ea_team_id;
        if (league && !payload.leagueEaId) payload.leagueEaId = league.ea_league_id;
    }
    const saved = await api<JsonRecord>(`/api/careers/${state.careerId}/manual-data/${entity}/save`, { method: "POST", body: JSON.stringify(payload) });
    if (entity === "seasons") state.manualSeasonId = Number(saved.id);
    if (entity === "stats") state.manualDraftCompetitionId = Number(payload.competitionId);
    state.manualEditKind = keepOpen && entity === "stats" ? "stat" : keepOpen && entity === "transactions" ? "transaction" : null;
    state.manualEditId = null;
    clearApiCache();
    toast(saved.upsertedExisting ? "Existing record updated" : "Manual data saved");
    await render(false);
    if (keepOpen) $<HTMLInputElement>(entity === "stats" ? "#manualStatForm [name='displayName']" : "#manualTransactionForm [name='displayName']", content)?.focus();
    return saved;
}

function bindManualPlayerPicker(form: HTMLFormElement): void {
    const input = $<HTMLInputElement>("[data-manual-player-search]", form);
    const hidden = $<HTMLInputElement>("[name='playerEaId']", form);
    const results = $<HTMLElement>("[data-manual-player-results]", form);
    const selection = $<HTMLElement>("[data-manual-player-selection]", form);
    if (!input || !hidden || !results || !selection) return;
    let timer = 0;
    let request = 0;
    const close = () => { results.hidden = true; results.innerHTML = ""; };
    input.addEventListener("input", () => {
        hidden.value = "";
        selection.textContent = "Custom name – not linked to an EA ID yet.";
        window.clearTimeout(timer);
        const query = input.value.trim();
        if (query.length < 2) { close(); return; }
        const currentRequest = ++request;
        timer = window.setTimeout(async () => {
            try {
                const rows = await api<JsonRecord[]>(`/api/careers/${state.careerId}/players/search?q=${encodeURIComponent(query)}&limit=40`);
                if (currentRequest !== request) return;
                results.innerHTML = rows.length ? rows.map(row => `<button type="button" data-player-result data-id="${row.ea_player_id ?? ""}" data-name="${esc(row.display_name)}"><strong>${esc(row.display_name)}</strong><span>${row.primary_position ? positionBadge(row.primary_position) : statusBadge("manual")} ${row.overall ? overallBadge(row.overall) : ""}</span><small>${esc(row.team_name || (row.source === "manual" ? "Recorded manually" : "Unknown club"))}${row.ea_player_id ? ` · EA-ID ${num(row.ea_player_id)}` : ""}</small></button>`).join("") : `<span class="muted">No matches. The name can still be saved as entered.</span>`;
                results.hidden = false;
                $$<HTMLButtonElement>("[data-player-result]", results).forEach(button => button.onclick = () => {
                    input.value = button.dataset.name || "";
                    hidden.value = button.dataset.id || "";
                    selection.textContent = hidden.value ? `Linked to EA ID ${hidden.value}` : "Manually entered player name";
                    close();
                });
            } catch (error) { close(); }
        }, 180);
    });
    input.addEventListener("blur", () => window.setTimeout(close, 180));
}

function bindManualData(data: ManualDataResponse): void {
    $$<HTMLButtonElement>("[data-manual-season]", content).forEach(button => button.onclick = async () => { state.manualSeasonId = Number(button.dataset.manualSeason); state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$<HTMLButtonElement>("[data-manual-tab]", content).forEach(button => button.onclick = async () => { state.manualTab = button.dataset.manualTab || "competitions"; state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$<HTMLButtonElement>("[data-manual-new]", content).forEach(button => button.onclick = async () => { state.manualEditKind = button.dataset.manualNew || null; state.manualEditId = null; if (state.manualEditKind === "season") state.manualTab = "competitions"; await render(false); });
    $$<HTMLButtonElement>("[data-manual-quick-toggle]", content).forEach(button => button.onclick = async () => { state.manualQuickEntry = !state.manualQuickEntry; state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$<HTMLButtonElement>("[data-manual-edit]", content).forEach(button => button.onclick = async () => { state.manualEditKind = button.dataset.manualEdit || null; state.manualEditId = Number(button.dataset.id); await render(false); });
    $$<HTMLButtonElement>("[data-manual-cancel]", content).forEach(button => button.onclick = async () => { state.manualEditKind = null; state.manualEditId = null; await render(false); });
    $$<HTMLButtonElement>("[data-manual-delete]", content).forEach(button => button.onclick = async () => {
        const entity = button.dataset.manualDelete || "";
        if (!confirm("Delete this manual record? Related manual entries will also be removed.")) return;
        try {
            await api(`/api/careers/${state.careerId}/manual-data/${entity}/delete`, { method: "POST", body: JSON.stringify({ id: Number(button.dataset.id) }) });
            if (entity === "seasons" && Number(button.dataset.id) === Number(state.manualSeasonId)) state.manualSeasonId = null;
            state.manualEditKind = null; state.manualEditId = null; clearApiCache(); toast("Manual record deleted");
            await render(false);
        } catch (error) { toast(error instanceof Error ? error.message : String(error)); }
    });
    $$<HTMLButtonElement>("[data-manual-backup]", content).forEach(button => button.onclick = async () => {
        try { const result = await api<JsonRecord>("/api/backups/create", { method: "POST", body: JSON.stringify({ label: "manual_history" }) }); clearApiCache(); toast(`Backup created: ${result.name}`); await render(false); }
        catch (error) { toast(error instanceof Error ? error.message : String(error)); }
    });
    const seasonForm = $<HTMLFormElement>("#manualSeasonForm", content);
    if (seasonForm) seasonForm.onsubmit = async event => { event.preventDefault(); try { await saveManualForm("seasons", seasonForm, data); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } };
    const competitionForm = $<HTMLFormElement>("#manualCompetitionForm", content);
    if (competitionForm) competitionForm.onsubmit = async event => { event.preventDefault(); try { await saveManualForm("competitions", competitionForm, data); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } };
    const statForm = $<HTMLFormElement>("#manualStatForm", content);
    if (statForm) {
        bindManualPlayerPicker(statForm);
        $<HTMLSelectElement>("[name='competitionId']", statForm)?.addEventListener("change", event => state.manualDraftCompetitionId = Number((event.target as HTMLSelectElement).value));
        statForm.onsubmit = async event => { event.preventDefault(); try { await saveManualForm("stats", statForm, data); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } };
        $<HTMLButtonElement>("[data-manual-save-next]", statForm)?.addEventListener("click", async () => { try { await saveManualForm("stats", statForm, data, true); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } });
    }
    const quickStatsForm = $<HTMLFormElement>("#manualQuickStatsForm", content);
    if (quickStatsForm) {
        const competition = $<HTMLSelectElement>("[name='competitionId']", quickStatsForm);
        $$<HTMLElement>("[data-quick-stat-row]", quickStatsForm).forEach(row => bindManualPlayerPicker(row as unknown as HTMLFormElement));
        competition?.addEventListener("change", () => { state.manualDraftCompetitionId = Number(competition.value); saveManualPreferences({competitionId:Number(competition.value)}); });
        quickStatsForm.onsubmit = async event => {
            event.preventDefault();
            const rows = $$<HTMLElement>("[data-quick-stat-row]", quickStatsForm);
            const payloads = rows.map(row => ({
                competitionId: Number(competition?.value),
                playerEaId: $<HTMLInputElement>("[name='playerEaId']", row)?.value || null,
                displayName: $<HTMLInputElement>("[name='displayName']", row)?.value.trim() || "",
                appearances: $<HTMLInputElement>("[name='appearances']", row)?.value || "0",
                goals: $<HTMLInputElement>("[name='goals']", row)?.value || "0",
                assists: $<HTMLInputElement>("[name='assists']", row)?.value || "0",
                cleanSheets: $<HTMLInputElement>("[name='cleanSheets']", row)?.value || "0",
                averageRating: $<HTMLInputElement>("[name='averageRating']", row)?.value || null,
            })).filter(row => row.displayName);
            if (!payloads.length) { toast("Complete at least one player row"); return; }
            try {
                for (const payload of payloads) await api(`/api/careers/${state.careerId}/manual-data/stats/save`, {method:"POST",body:JSON.stringify(payload)});
                state.manualDraftCompetitionId = Number(competition?.value); saveManualPreferences({competitionId:state.manualDraftCompetitionId});
                clearApiCache(); toast(`${payloads.length} statistics row${payloads.length === 1 ? "" : "n"} saved`); await render(false);
            } catch (error) { toast(error instanceof Error ? error.message : String(error)); }
        };
        bindManualKeyboard(quickStatsForm);
    }
    const transactionForm = $<HTMLFormElement>("#manualTransactionForm", content);
    if (transactionForm) {
        bindManualPlayerPicker(transactionForm); bindUnknownFee(transactionForm);
        transactionForm.onsubmit = async event => { event.preventDefault(); try { await saveManualForm("transactions", transactionForm, data); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } };
        const saveNext = $<HTMLButtonElement>("[data-manual-save-next]", transactionForm);
        saveNext?.addEventListener("click", async () => { try { await saveManualForm("transactions", transactionForm, data, true); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } });
        bindManualKeyboard(transactionForm, saveNext);
    }
    const leagueFinishForm = $<HTMLFormElement>("#manualLeagueFinishForm", content);
    if (leagueFinishForm) leagueFinishForm.onsubmit = async event => { event.preventDefault(); try { await saveManualForm("league-finishes", leagueFinishForm, data); } catch (error) { toast(error instanceof Error ? error.message : String(error)); } };

    [seasonForm, competitionForm, statForm, leagueFinishForm].forEach(form => { if (form) bindManualKeyboard(form, $<HTMLElement>("[data-manual-save-next]", form)); });
}

function developmentStageLabel(row: any): string {
    return row.stage_label || ({season_start:"Season start", season_mid:"Mid-season", season_end:"Season end", custom:"Custom point"} as Record<string,string>)[row.stage] || "Custom point";
}

function manualDevelopmentEditor(data: ManualDataResponse): string {
    const editor = {seasons: data.developmentSeasons || data.seasons, development: data.developments || []};
    if (!editor.seasons?.length) return `<section class="card pad"><h3 class="card-title">Add historical development</h3><p class="muted">No imported or manual season is available for this career yet.</p></section>`;
    const prefs = manualPreferences();
    return `<section class="card pad manual-editor-card player-development-editor"><h3 class="card-title">Add OVR and POT</h3><p class="muted">Historical maintenance across this career. Choose the player and season explicitly; imported snapshots remain unchanged.</p>
      <form id="playerDevelopmentForm" class="manual-form"><input type="hidden" name="id">
        <div class="manual-form-grid">${manualPlayerPicker("", "", true)}<label><span>Season</span><select name="seasonSelection">${editor.seasons.map((s:any)=>{const value=s.selection_value||`manual:${s.id}`;return `<option value="${esc(value)}" ${String(value)===String(prefs.developmentSeasonSelection||"")?"selected":""}>${esc(manualSeasonTitle(s))} · ${esc(s.source_label || "Season")}</option>`;}).join("")}</select></label><label><span>Point</span><select name="stage"><option value="season_start" ${prefs.developmentStage==="season_start"?"selected":""}>Season start</option><option value="season_mid" ${prefs.developmentStage==="season_mid"?"selected":""}>Mid-season</option><option value="season_end" ${prefs.developmentStage==="season_end"?"selected":""}>Season end</option><option value="custom" ${prefs.developmentStage==="custom"?"selected":""}>Custom date</option></select></label><label><span>Label</span><input name="stageLabel" maxlength="80" placeholder="e.g. before the winter break"></label><label><span>Effective date</span><input name="effectiveDate" type="date"><small>Optional for standard points.</small></label><label><span>OVR</span><input name="overall" type="number" min="1" max="99" required value=""></label><label><span>POT</span><input name="potential" type="number" min="1" max="99" required value=""></label><label class="span-2"><span>Notes</span><textarea name="notes" rows="2" maxlength="1000"></textarea></label></div>
        <div class="manual-form-actions"><small>Ctrl+Enter saves</small><button type="button" class="button" data-player-development-reset>Clear</button><button type="submit" class="button primary"><span data-icon="save"></span>Save development</button></div></form>
      ${editor.development?.length ? `<div class="player-manual-existing"><h4>Manual development points</h4>${table([{label:"Player"},{label:"Season"},{label:"Point"},{label:"Effective date"},{label:"OVR",cls:"center"},{label:"POT",cls:"center"},{label:"Actions",sortable:false}], editor.development.map((row:any)=>`<tr><td>${esc(row.display_name)}<small>${row.player_ea_id?`EA ID ${num(row.player_ea_id)}`:"Manual"}</small></td><td>${esc(row.season_label)}</td><td>${esc(developmentStageLabel(row))}</td><td>${dateText(row.effective_date)}</td><td class="center">${overallBadge(row.overall)}</td><td class="center">${overallBadge(row.potential)}</td><td><button class="entity-link" data-player-development-edit="${row.id}">Edit</button> <button class="entity-link danger-link" data-player-development-delete="${row.id}">Delete</button></td></tr>`))}</div>` : ""}
    </section>`;
}

function bindManualDevelopmentEditor(data: ManualDataResponse): void {
    const editor = {development: data.developments || []};
    const form = $<HTMLFormElement>("#playerDevelopmentForm", content);
    if (!form) return;
    bindManualPlayerPicker(form);
    const setPlayer = (name: string, id: any) => {
        $<HTMLInputElement>("[name='displayName']", form).value = name;
        $<HTMLInputElement>("[name='playerEaId']", form).value = id == null ? "" : String(id);
        $<HTMLElement>("[data-manual-player-selection]", form).textContent = id ? `Linked to EA ID ${num(id)}` : "Manually entered player name";
    };
    const stageSelect = $<HTMLSelectElement>("[name='stage']", form);
    const labelInput = $<HTMLInputElement>("[name='stageLabel']", form);
    const dateInput = $<HTMLInputElement>("[name='effectiveDate']", form);
    const updateStage = () => {
        const defaults: Record<string,string> = {season_start:"Season start",season_mid:"Mid-season",season_end:"Season end"};
        if (stageSelect.value !== "custom" && (!labelInput.value || Object.values(defaults).includes(labelInput.value))) labelInput.value = defaults[stageSelect.value] || "";
        dateInput.required = stageSelect.value === "custom";
    };
    const seasonSelection = $<HTMLSelectElement>("[name='seasonSelection']", form);
    stageSelect.onchange = () => { updateStage(); saveManualPreferences({developmentStage:stageSelect.value}); };
    seasonSelection.onchange = () => saveManualPreferences({developmentSeasonSelection:seasonSelection.value});
    const reset = () => {
        ($<HTMLInputElement>("[name='id']", form)).value = "";
        setPlayer("", null);
        stageSelect.value = "season_start";
        labelInput.value = "Season start";
        dateInput.value = "";
        ($<HTMLInputElement>("[name='overall']", form)).value = "";
        ($<HTMLInputElement>("[name='potential']", form)).value = "";
        ($<HTMLTextAreaElement>("[name='notes']", form)).value = "";
        updateStage();
    };
    updateStage();
    $<HTMLButtonElement>("[data-player-development-reset]", form).onclick = reset;
    $$<HTMLButtonElement>("[data-player-development-edit]", content).forEach(button => button.onclick = () => {
        const row = editor.development.find((item:any)=>Number(item.id)===Number(button.dataset.playerDevelopmentEdit));
        if (!row) return;
        setPlayer(row.display_name || "", row.player_ea_id);
        ($<HTMLInputElement>("[name='id']", form)).value = String(row.id);
        ($<HTMLSelectElement>("[name='seasonSelection']", form)).value = `manual:${row.manual_season_id}`;
        stageSelect.value = row.stage;
        labelInput.value = developmentStageLabel(row);
        dateInput.value = row.effective_date || "";
        ($<HTMLInputElement>("[name='overall']", form)).value = String(row.overall);
        ($<HTMLInputElement>("[name='potential']", form)).value = String(row.potential);
        ($<HTMLTextAreaElement>("[name='notes']", form)).value = row.notes || "";
        updateStage();
        form.scrollIntoView({behavior:"smooth",block:"start"});
    });
    $$<HTMLButtonElement>("[data-player-development-delete]", content).forEach(button => button.onclick = async () => {
        if (!confirm("Delete this manual development point?")) return;
        try { await api(`/api/careers/${state.careerId}/manual-data/development/delete`, {method:"POST",body:JSON.stringify({id:Number(button.dataset.playerDevelopmentDelete)})}); clearApiCache(); toast("Development point deleted"); await render(false); }
        catch (error) { toast(error instanceof Error ? error.message : String(error)); }
    });
    form.onsubmit = async event => {
        event.preventDefault();
        if (!Number($<HTMLInputElement>("[name='playerEaId']", form).value)) { toast("Choose a player linked to an EA ID before saving development."); return; }
        try { const payload=formPayload(form); saveManualPreferences({developmentStage:payload.stage,developmentSeasonSelection:payload.seasonSelection}); const saved=await api<JsonRecord>(`/api/careers/${state.careerId}/manual-data/development/save`,{method:"POST",body:JSON.stringify(payload)}); clearApiCache(); toast(saved.upsertedExisting ? "Existing development point updated" : "Development point saved"); await render(false); }
        catch (error) { toast(error instanceof Error ? error.message : String(error)); }
    };
    bindManualKeyboard(form);
}

function manualClubNameEditor(item: any): string {
    return `<section class="card pad club-name-editor"><div class="card-title-row"><div><h3 class="card-title">Club name in Tracker</h3><span>Snapshot name: ${esc(item.originalName)}</span></div>${item.overridden?statusBadge("Manually adjusted","good"):statusBadge("Snapshot")}</div><form data-club-name-form class="manual-form"><input type="hidden" name="eaTeamId" value="${esc(String(item.eaTeamId))}"><div class="manual-form-grid"><label class="span-2"><span>Display club name</span><input name="displayName" required maxlength="120" value="${esc(item.displayName)}"></label><label class="span-2"><span>Note</span><input name="note" maxlength="300" value="${esc(item.note||"")}" placeholder="e.g. licensed or modded name"></label></div><div class="manual-form-actions">${item.overridden?`<button type="button" class="button" data-club-name-reset="${esc(String(item.eaTeamId))}">Reset to snapshot name</button>`:""}<button type="submit" class="button primary">Save club name</button></div></form></section>`;
}

function manualClubNamesSection(data: any): string {
    const items = data?.items || [];
    if (!items.length) return '<section class="card pad"><h3 class="card-title">Club names</h3><p>No observed clubs are available for this career.</p></section>';
    const requested = state.manualClubNameId ?? Number(currentSnapshot()?.managed_team_ea_id);
    const item = items.find((row:any)=>Number(row.eaTeamId)===requested) || items[0];
    state.manualClubNameId = Number(item.eaTeamId);
    return `<section class="card pad"><h3 class="card-title">Club names</h3><p class="data-note">Display names apply across this career. Imported club names remain unchanged; this administration is independent of the selected snapshot.</p><label>Club<select data-manual-club-name>${items.map((row:any)=>`<option value="${row.eaTeamId}" ${Number(row.eaTeamId)===state.manualClubNameId?"selected":""}>${esc(row.displayName)} · EA ID ${num(row.eaTeamId)}</option>`).join("")}</select></label></section>${manualClubNameEditor(item)}`;
}

function bindManualClubNames(): void {
    const careerId = state.careerId;
    const select = $<HTMLSelectElement>('[data-manual-club-name]',content);
    if (select) select.onchange = async()=>{state.manualClubNameId=Number(select.value);await render(false);};
    const refresh = async()=>{
        if (state.careerId !== careerId) return;
        const careers = await api<CareerSummary[]>('/api/careers');
        if (state.careerId !== careerId) return;
        state.careers=careers;
        await loadSnapshots(true);
        if (state.careerId !== careerId) return;
        fillSelectors();updateSystemUi();await render(false);
    };
    const form = $<HTMLFormElement>('[data-club-name-form]',content);
    if (form) form.onsubmit = async(event:SubmitEvent)=>{
        event.preventDefault();
        const fd=new FormData(form),teamId=Number(fd.get('eaTeamId')),displayName=String(fd.get('displayName')||'').trim();
        try {
            await api(`/api/careers/${careerId}/club-names/save`,{method:'POST',body:JSON.stringify({eaTeamId:teamId,displayName,note:fd.get('note')})});
            clearApiCache();
            if (state.careerId===careerId) {applyClubAliasLocally(teamId,displayName);toast(`Club name applied: ${displayName}`);}
            await refresh();
        } catch(error) {if(state.careerId===careerId)toast(error instanceof Error?error.message:String(error));}
    };
    $$<HTMLButtonElement>('[data-club-name-reset]',content).forEach(button=>button.onclick=async()=>{
        if(!confirm('Remove the custom club name?'))return;
        try {
            await api(`/api/careers/${careerId}/club-names/delete`,{method:'POST',body:JSON.stringify({eaTeamId:Number(button.dataset.clubNameReset)})});
            clearApiCache();
            if(state.careerId===careerId)toast('Snapshot club name restored');
            await refresh();
        } catch(error) {if(state.careerId===careerId)toast(error instanceof Error?error.message:String(error));}
    });
}

function seasonAwardEditor(report: any): string {
    const manual = report?.manual || {}, categories = manual.categories || [], transfers = manual.transfers || [];
    if (!report?.awards_available) return `<section class="card pad award-editor-locked"><h3 class="card-title">Custom awards</h3><p>Season awards can be assigned only after the final match of the season.</p><small>${esc(report?.completion?.label || "Season end not confirmed")}</small></section>`;
    return `<form class="card pad season-award-editor manual-form" data-season-award-form><input type="hidden" name="id"><div class="card-title-row"><h3 class="card-title">Assign custom award</h3><span>does not change the Tracker evaluation</span></div><div class="form-grid three"><label><span>Category</span><select name="awardKey">${categories.map((c:any)=>`<option value="${esc(c.key)}">${esc(c.label)}</option>`).join("")}</select></label><label><span>Custom award name</span><input name="awardLabel" placeholder="only for Custom award"></label>${manualPlayerPicker()}<label><span>Related manual transfer</span><select name="relatedTransactionId"><option value="">None</option>${transfers.filter((t:any)=>t.id).map((t:any)=>`<option value="${t.id}">${esc(t.display_name)} · ${esc(t.from_team_name || "–")} → ${esc(t.to_team_name || "–")}${t.fee != null ? ` · ${money(t.fee)}` : ""}</option>`).join("")}</select></label><label class="span-3"><span>Reason / note</span><textarea name="reason" rows="3" placeholder="Why does this player receive the award?"></textarea></label></div><div class="row-actions"><button class="button primary" type="submit">Save award</button><button class="button" type="button" data-manual-award-clear>Clear form</button></div></form>`;
}

function manualSeasonReviewContext(data: ManualDataResponse): any {
    const seasons = data.reportSeasons || [];
    const previous = state.manualReportSeasonSelection.split(":");
    const season = seasons.find(s=>s.selection_value===state.manualReportSeasonSelection)
        || (previous[0]==="snapshot" ? seasons.find(s=>Number(s.season_index)===Number(previous[1]) && Number(s.start_year)===Number(previous[2])) : null)
        || seasons.find(s=>Number(s.season_index)===Number(currentSnapshot()?.season_index)) || seasons[0];
    if (!season) return null;
    state.manualReportSeasonSelection = season.selection_value;
    const id = Number(season.id);
    const awards = (data.seasonAwards||[]).filter(row=>Number(row.manual_season_id)===id);
    const related = new Set(awards.map(row=>Number(row.related_transaction_id)));
    return {season, report:{awards_available:season.awardsAllowed===true, completion:{label:season.awardsReason},
        manual:{awards,
            summaryNote:(data.seasonReports||[]).find(row=>Number(row.manual_season_id)===id)?.summary_note || "",
            categories:data.awardCategories || [],
            transfers:data.transactions.filter(row=>Number(row.manual_season_id)===id || related.has(Number(row.id)))}}};
}

function manualSeasonReviewSection(data: ManualDataResponse): string {
    const context = manualSeasonReviewContext(data);
    if (!context) return '<section class="card pad"><h3 class="card-title">Season review & awards</h3><p>No imported or manual season is available.</p></section>';
    const {report} = context;
    return `<section class="card pad"><h3 class="card-title">Season review & awards</h3>
        <p class="data-note">Historical maintenance across this career, independent of the snapshot cutoff. Changes belong to the season selected here. Manager awards and notes do not change the automatic Tracker evaluation.</p>
        <div class="manual-form"><label><span>Season</span><select data-manual-report-season>${(data.reportSeasons||[]).map(s=>`<option value="${esc(s.selection_value)}" ${s.selection_value===state.manualReportSeasonSelection?"selected":""}>${esc(manualSeasonTitle(s as ManualSeason))} · ${esc(s.source_label)}</option>`).join("")}</select></label></div></section>
        <section class="card pad"><h3 class="card-title">Manager awards</h3>${managerAwardCards(report,true)}</section>
        ${seasonAwardEditor(report)}
        <section class="card pad"><h3 class="card-title">Season review</h3><form data-season-report-note-form class="manual-form">
        <label><span>Manager note</span><textarea name="summaryNote" rows="8" maxlength="6000">${esc(report.manual.summaryNote)}</textarea></label>
        <div class="row-actions"><button class="button primary" type="submit">Save note</button></div></form></section>`;
}

function bindManualSeasonReview(data: ManualDataResponse): void {
    const context = manualSeasonReviewContext(data);
    if (!context) return;
    const careerId = state.careerId, season = context.season;
    // Capture the administrative selection, never the global snapshot's season.
    const scope = season.id ? {seasonId:Number(season.id)} : {seasonIndex:Number(season.season_index)};
    const select = $<HTMLSelectElement>('[data-manual-report-season]',content);
    if (select) select.onchange=async()=>{state.manualReportSeasonSelection=select.value;await render(false);};
    const saved = async(message:string)=>{
        clearApiCache();
        if(state.careerId!==careerId)return;
        toast(message);await render(false);
    };
    const failed = (error:unknown)=>{if(state.careerId===careerId)toast(error instanceof Error?error.message:String(error));};
    const form = $<HTMLFormElement>('[data-season-award-form]',content);
    if (form && context.report.awards_available) {
        bindManualPlayerPicker(form);
        $<HTMLButtonElement>('[data-manual-award-clear]',form).onclick=()=>{
            form.reset();
            $<HTMLElement>('[data-manual-player-selection]',form).textContent='All players in the career are searched; custom names remain possible.';
        };
        $$<HTMLButtonElement>('[data-season-award-edit]',content).forEach(button=>button.onclick=()=>{
            const key=JSON.parse(decodeURIComponent(button.dataset.seasonAwardEdit||"{}"));
            const row=context.report.manual.awards.find((award:any)=>Number(award.id)===Number(key.id));
            if(!row)return;
            const custom=String(row.award_key).startsWith('custom:');
            const values:JsonRecord={id:row.id,awardKey:custom?'custom':row.award_key,awardLabel:custom?row.award_label:'',
                playerEaId:row.player_ea_id??'',displayName:row.display_name,relatedTransactionId:row.related_transaction_id??'',reason:row.reason||''};
            for(const [name,value] of Object.entries(values))$<HTMLInputElement>(`[name='${name}']`,form).value=String(value);
            $<HTMLElement>('[data-manual-player-selection]',form).textContent=row.player_ea_id?`Linked to EA ID ${row.player_ea_id}`:'Manually entered player name';
            form.scrollIntoView({behavior:'smooth',block:'start'});
        });
        form.onsubmit=async(event:SubmitEvent)=>{
            event.preventDefault();
            try {
                await api(`/api/careers/${careerId}/manual-data/awards/save`,{method:'POST',body:JSON.stringify({...formPayload(form),...scope})});
                await saved('Season award saved');
            } catch(error){failed(error);}
        };
        $$<HTMLButtonElement>('[data-season-award-delete]',content).forEach(button=>button.onclick=async()=>{
            if(!confirm('Delete this manager award?'))return;
            try {
                await api(`/api/careers/${careerId}/manual-data/awards/delete`,{method:'POST',body:JSON.stringify({id:Number(button.dataset.seasonAwardDelete)})});
                await saved('Season award deleted');
            } catch(error){failed(error);}
        });
        bindManualKeyboard(form);
    }
    const note = $<HTMLFormElement>('[data-season-report-note-form]',content);
    if(note) {
        note.onsubmit=async(event:SubmitEvent)=>{
            event.preventDefault();
            try {
                await api(`/api/careers/${careerId}/manual-data/season-report/save`,{method:'POST',body:JSON.stringify({...scope,summaryNote:formPayload(note).summaryNote})});
                await saved('Season note saved');
            } catch(error){failed(error);}
        };
        bindManualKeyboard(note);
    }
}
