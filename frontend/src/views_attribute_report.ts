interface AttributeChange { initial: number | null; current: number | null; delta: number | null; }
interface AttributePoint { snapshotId: number; date: string; }
interface AttributeComparison {
    initial: AttributePoint | null;
    current: AttributePoint | null;
    values: Record<string, AttributeChange>;
    increased: number;
    decreased: number;
    comparableAttributes: number;
    playStyles?: Record<string, {initial: AttributePlayStyles; current: AttributePlayStyles; added: string[] | null; removed: string[] | null}>;
}
interface AttributePlayStyles { state: string; items: string[]; }
interface AttributeSaveObservation {
    state: string; reason: string | null; candidateCount: number; skippedFiles: number;
    source: {fileName: string; fileModifiedAt: string; readAt: string; managerDisplayName: string} | null;
}
interface AttributeMonth {
    month: string;
    state: string;
    partial: boolean;
    comparison: AttributeComparison;
}
interface AttributeContract {
    state: string; snapshotId: number; date: string; teamEaId: number | null; teamName: string | null;
    weeklyWage: number | null; annualWage: number | null; signedDate: string | null;
    durationMonths: number | null; expires: string | null; role: number | null; signingBonus: number | null;
    remaining: {precision: string; days?: number; years?: number; expired: boolean} | null;
    loans: {parentTeamId: number; loanTeamId: number; parentTeamName: string | null;
        loanTeamName: string | null; endDate: string | null; optionToBuy: boolean | null}[];
}
interface AttributePlayer {
    playerEaId: number; name: string; position: string | null; age: number | null; status: string;
    currentRecorded: boolean; lastObserved: AttributePoint | null; partialSeason: boolean; includesBeforeClub: boolean;
    comparison: AttributeComparison; months: AttributeMonth[]; contract: AttributeContract;
    market: {value: number | null; modelId: string; date: string; snapshotId: number} | null;
    savePlayStyles?: {state: string; identityMatch?: string | null; regular: AttributePlayStyles; plus: AttributePlayStyles};
}
interface AttributeReport {
    snapshotId: number; snapshotCareerDate: string; teamName: string; scope: string; playerCount: number;
    availableMonths: string[]; period: {startMonth: string; endMonth: string};
    groups: Record<string, string[]>; labels: Record<string, readonly string[]>; players: AttributePlayer[];
    savePlayStyles?: AttributeSaveObservation;
}
interface AttributeReportContext { key: string; selection: TemporalSelection; scope: string; search: string; }
let attributeReportContext: AttributeReportContext | null = null;

function attributeReportTitle(): string {
    return ["Evolução de atributos", "Attribute development", "Evolución de atributos"][atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0];
}
function attributeLabel(report: AttributeReport, key: string): string {
    return report.labels[key]?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] ?? key;
}
function attributeValue(value: number | null | undefined): string { return value == null ? "—" : num(value); }
function attributeMoney(value: number | null | undefined): string { return value == null ? "—" : money(value); }
function attributeChange(value: number | null | undefined): string {
    return value == null ? "—" : `<span class="attribute-change ${value > 0 ? "up" : value < 0 ? "down" : ""}">${value > 0 ? "+" : ""}${num(value)}</span>`;
}
function attributePoint(point: AttributePoint | null): string {
    return point ? `${dateText(point.date)} · #${point.snapshotId}` : "—";
}
function attributeSummaryChange(c: AttributeComparison, key: string): string {
    const value = c.values[key];
    return `${attributeValue(value.current)} <small>(${attributeChange(value.delta)})</small>`;
}
function attributePlayStylesMarkup(report: AttributeReport, c: AttributeComparison, monthly: boolean): string {
    if (!Object.values(c.playStyles || {}).some(value => value.initial.state !== "absent" || value.current.state !== "absent")) return "";
    const t = (key: string) => esc(attributeLabel(report, key));
    const list = (value: AttributePlayStyles | undefined) => !value || value.state === "absent" ? "—"
        : value.state === "partial" ? `${value.items.map(esc).join(", ") || "—"} (${t("psPartial")})`
        : value.items.map(esc).join(", ") || t("psNone");
    const changes = (items: string[] | null | undefined) => items == null ? "—" : items.map(esc).join(", ") || "—";
    const columns = ["psTitle", "initial", monthly ? "final" : "current", "psAdded", "psRemoved"]
        .map(key => ({label: t(key), sortable: false}));
    return `<section class="attribute-report-playstyles-history"><h4>${t("psTitle")}</h4>${table(columns, ["regular", "plus"].map(level => {
        const value = c.playStyles?.[level];
        return `<tr><td>${t(level === "regular" ? "psRegular" : "psPlus")}</td><td>${list(value?.initial)}</td><td>${list(value?.current)}</td><td>${changes(value?.added)}</td><td>${changes(value?.removed)}</td></tr>`;
    }))}</section>`;
}
function attributePlayerPlayStylesMarkup(report: AttributeReport, player: AttributePlayer): string {
    const t = (key: string) => esc(attributeLabel(report, key)), saved = player.savePlayStyles;
    const liveAvailable = report.savePlayStyles?.state === "available" && saved?.state === "recorded";
    const fields = (["regular", "plus"] as const).map(level => {
        const live = liveAvailable ? saved?.[level] : undefined;
        const value = live && live.state !== "absent" ? live : player.comparison.playStyles?.[level]?.current;
        const text = !value || value.state === "absent" ? t("missing")
            : value.items.map(esc).join(", ") || (value.state === "recorded" ? t("psNone") : t("missing"));
        return `<div><dt>${t(level === "regular" ? "psRegular" : "psPlus")}</dt><dd>${text}</dd></div>`;
    }).join("");
    return `<section class="attribute-report-playstyles"><h3>${t("psTitle")}</h3><dl class="attribute-contract-grid">${fields}</dl></section>`;
}
function attributeComparisonMarkup(report: AttributeReport, c: AttributeComparison, monthly = false): string {
    const t = (key: string) => esc(attributeLabel(report, key));
    const columns = [{label: t("attribute")}, {label: t("initial"), cls: "num"},
        {label: t(monthly ? "final" : "current"), cls: "num"}, {label: "Δ", cls: "num"}].map(h => ({...h, sortable: false}));
    const group = (title: string, keys: string[]) => `<section class="attribute-report-group"><h4>${title === "overallPotential" ? `${t("overall")} / ${t("potential")}` : t(title)}</h4>${table(columns, keys.map(key => {
        const v = c.values[key];
        return `<tr><td>${t(key)}</td><td class="num">${attributeValue(v.initial)}</td><td class="num">${attributeValue(v.current)}</td><td class="num">${attributeChange(v.delta)}</td></tr>`;
    }))}</section>`;
    return `<p class="muted">${t("initial")}: ${attributePoint(c.initial)} · ${t(monthly ? "final" : "current")}: ${attributePoint(c.current)}</p>
        <div class="attribute-report-groups">${group(monthly ? "overallPotential" : "seasonDelta", ["overall", "potential"])}${Object.entries(report.groups).map(([name, fields]) => group(name, fields)).join("")}</div>${monthly ? attributePlayStylesMarkup(report, c, true) : ""}`;
}
function attributeContractMarkup(report: AttributeReport, player: AttributePlayer): string {
    const t = (key: string) => esc(attributeLabel(report, key)), c = player.contract, r = c.remaining;
    const remaining = r?.expired ? t("expired") : r?.precision === "year" ? `${t("approx")} ${num(r.years)} ${t("years")}`
        : r ? `${num(r.days)} ${t("days")}` : "—";
    const fields: [string, string][] = [
        ["club", esc(c.teamName || c.teamEaId || "—")], ["wage", attributeMoney(c.weeklyWage)],
        ["annualWage", attributeMoney(c.annualWage)], ["signed", c.signedDate ? dateText(c.signedDate) : "—"],
        ["duration", c.durationMonths == null ? "—" : `${num(c.durationMonths)} ${t("months")}`],
        ["expiry", esc(c.expires || "—")], ["remaining", remaining],
        ["role", c.role == null ? "—" : t(`role${c.role}`)], ["signingBonus", attributeMoney(c.signingBonus)],
        ["market", player.market ? attributeMoney(player.market.value) : "—"],
    ];
    return `<section class="attribute-report-contract"><h3>${t("contract")}</h3>
        ${c.state !== "recorded" ? `<p class="muted">${t(c.state === "absent" ? "noContract" : "partialContract")}</p>` : ""}
        <dl class="attribute-contract-grid">${fields.map(([key, value]) => `<div><dt>${t(key)}</dt><dd>${value}</dd></div>`).join("")}</dl>
        <p class="muted">${t("cutoff")}: ${dateText(c.date)} · #${c.snapshotId}. ${t("roleNote")}</p>
        ${r?.precision === "year" ? `<p class="muted">${t("yearOnly")}</p>` : ""}
        <p class="muted">${player.market ? `${esc(player.market.modelId)} · ${dateText(player.market.date)} · #${player.market.snapshotId}` : t("marketMissing")}</p>
        ${c.loans.map(loan => `<p>${t("loan")}: ${esc(loan.parentTeamName || loan.parentTeamId)} → ${esc(loan.loanTeamName || loan.loanTeamId)} · ${loan.endDate ? dateText(loan.endDate) : "—"}<br>
            ${t("optionToBuy")}: ${t(loan.optionToBuy == null ? "missing" : loan.optionToBuy ? "yes" : "no")}</p>`).join("")}
        </section>`;
}
function attributePlayerMarkup(report: AttributeReport, player: AttributePlayer): string {
    const t = (key: string) => esc(attributeLabel(report, key)), c = player.comparison;
    const changes = c.comparableAttributes ? `↑ ${c.increased} · ↓ ${c.decreased}` : t("incomparable");
    return `<details class="story-player attribute-report-player" data-history-detail="attribute-player-${player.playerEaId}" data-attribute-player="${esc(`${player.name} ${player.playerEaId}`)}">
        <summary><span><strong>${esc(player.name)}</strong><small>${esc(player.position || "—")} · ${t(player.status)} · ${t("age")}: ${attributeValue(player.age)}</small></span>
            <span>${t("overall")} <b>${attributeSummaryChange(c, "overall")}</b> · ${t("potential")} <b>${attributeSummaryChange(c, "potential")}</b><small class="table-subline">${changes}</small>
                <small class="table-subline">${t("wage")}: ${attributeMoney(player.contract.weeklyWage)} · ${t("expiry")}: ${esc(player.contract.expires || "—")}</small></span></summary>
        <div class="story-player-body"><div>${playerLink(player.playerEaId, player.name)}</div>
            ${player.partialSeason ? `<p class="muted">${t("partial")}: ${attributePoint(c.initial)}</p>` : ""}
            ${player.includesBeforeClub ? `<p class="muted">${t("beforeClub")}</p>` : ""}
            ${!player.currentRecorded ? `<p class="muted">${t("noCurrent")}. ${t("lastObserved")}: ${attributePoint(player.lastObserved)}</p>` : ""}
            <p>${c.comparableAttributes ? `${num(c.increased)} ${t("increased")} · ${num(c.decreased)} ${t("decreased")}` : t("incomparable")}</p>
            ${attributeComparisonMarkup(report, c)}${attributePlayerPlayStylesMarkup(report, player)}${attributeContractMarkup(report, player)}
            <section><h3>${t("monthDetail")}</h3><p class="muted">${report.period.startMonth} → ${report.period.endMonth}</p>
                ${player.months.map(m => `<details class="attribute-report-month" data-history-detail="attribute-month-${player.playerEaId}-${m.month}" data-attribute-month="${player.playerEaId}:${m.month}">
                    <summary>${esc(temporalMonthLabel(m.month))} <span>${m.state === "absent" ? t("missing") : `${t("overall")}: ${attributeSummaryChange(m.comparison, "overall")} · ↑ ${m.comparison.increased} ↓ ${m.comparison.decreased}`}</span></summary>
                    <div class="attribute-month-body"></div></details>`).join("")}
            </section></div></details>`;
}

async function renderAttributeReport(isCurrent: () => boolean): Promise<void> {
    const snapshot = currentSnapshot();
    if (!snapshot) return;
    const key = `${state.careerId}:${snapshot.id}`;
    const context = attributeReportContext?.key === key ? attributeReportContext
        : {key, selection: {mode: "season"} as TemporalSelection, scope: "professional", search: ""};
    attributeReportContext = context;
    const selection = context.selection, cutMonth = snapshot.career_date.slice(0, 7);
    const params = new URLSearchParams({season_index: String(snapshot.season_index), snapshot_id: String(snapshot.id), scope: context.scope});
    if (selection.mode === "month") params.set("month", selection.month);
    if (selection.mode === "semester" || selection.mode === "range") {
        params.set("start_month", selection.startMonth); params.set("end_month", selection.endMonth);
    }
    const url = `/api/careers/${state.careerId}/sporting-reports/attributes?${params}`;
    const shell = (body: string, controls = "", actions = "") => {
        const seasons = [...new Map(state.snapshots.map(s => [Number(s.season_index), s.season_label || String(s.season_index)])).entries()];
        content.innerHTML = `<div class="content-inner wide season-report-page temporal-report attribute-report">
            ${pageHead(attributeReportTitle(), `${esc(snapshot.managed_team_name || "")} · ${dateText(snapshot.career_date)} · #${snapshot.id}`, actions)}
            ${seasonReportTabs("attributes")}<form class="page-filter-bar temporal-period" data-temporal-period>
                <label class="page-filter"><span>${temporalText("season")}</span><select data-season-report-season>${seasons.map(([id, name]) => temporalOption(id, name, snapshot.season_index)).join("")}</select></label>
                <label class="page-filter"><span>${temporalText("snapshot")}</span><select data-temporal-snapshot>${state.snapshots.filter(s => Number(s.season_index) === Number(snapshot.season_index)).map(s => temporalOption(s.id, `${dateText(s.career_date)} · #${s.id}`, snapshot.id)).join("")}</select></label>
                ${controls}</form>${body}</div>`;
        bindContent();
        const picker = content.querySelector<HTMLSelectElement>("[data-temporal-snapshot]");
        if (picker) picker.onchange = () => selectSnapshot(Number(picker.value));
    };
    shell(`<p role="status">${temporalText("loading")}</p>`);
    let report: AttributeReport;
    try { report = await api<AttributeReport>(url); }
    catch (error) {
        if (!isCurrent()) return;
        shell(emptyState(temporalText("error"), String(error.message), `<button class="button" data-attribute-retry>${temporalText("retry")}</button>`));
        const retry = content.querySelector<HTMLButtonElement>("[data-attribute-retry]");
        if (retry) retry.onclick = () => { void render(); };
        finishPerformanceRun(currentPerformanceRun(), "error", true);
        return;
    }
    if (!isCurrent()) return;
    const t = (word: string) => esc(attributeLabel(report, word));
    const controls = `<label class="page-filter"><span>${t("scope")}</span><select data-attribute-scope>${["professional", "youth", "loans", "season"].map(s => temporalOption(s, attributeLabel(report, s), context.scope)).join("")}</select></label>${temporalControls(selection, report.availableMonths, cutMonth)}`;
    shell(`<p class="data-note">${t("note")}</p><section class="card pad"><div class="story-report-controls"><label>${t("search")}<input type="search" data-attribute-search value="${esc(context.search)}" aria-label="${t("search")}"></label><span data-attribute-count aria-live="polite">${num(report.playerCount)} ${t("scope")}</span></div>
        <p class="muted">${t("period")}: ${report.period.startMonth} → ${report.period.endMonth} · ${t("source")}</p>
        <div class="story-player-list">${report.players.map(p => attributePlayerMarkup(report, p)).join("") || `<p>${t("empty")}</p>`}</div></section>`, controls,
        `<button class="button primary" data-temporal-export>${temporalText("download")}</button>`);
    bindTemporalReport(selection, report.availableMonths, cutMonth, next => {
        attributeReportContext = {...context, selection: next, search: attributeReportContext?.search ?? ""}; void render();
    }, url);
    const scope = content.querySelector<HTMLSelectElement>("[data-attribute-scope]");
    if (scope) scope.onchange = () => { attributeReportContext = {...context, scope: scope.value, search: attributeReportContext?.search ?? ""}; void render(); };
    const search = content.querySelector<HTMLInputElement>("[data-attribute-search]");
    const filter = () => {
        if (!search) return;
        const normalize = (s: string) => s.toLocaleLowerCase(atlasLanguage()).normalize("NFD").replace(/\p{M}/gu, "");
        const cards = $$<HTMLElement>("[data-attribute-player]", content);
        let count = 0;
        cards.forEach(card => { card.hidden = !normalize(card.dataset.attributePlayer || "").includes(normalize(search.value.trim())); if (!card.hidden) count++; });
        const total = content.querySelector("[data-attribute-count]");
        if (total) total.textContent = count ? `${num(count)} / ${num(report.playerCount)} ${attributeLabel(report, "scope")}` : attributeLabel(report, "empty");
        if (attributeReportContext) attributeReportContext = {...attributeReportContext, search: search.value};
    };
    if (search) { search.oninput = filter; filter(); }
    $$<HTMLDetailsElement>("[data-attribute-month]", content).forEach(detail => {
        detail.ontoggle = () => {
            if (!detail.open) return;
            const target = detail.querySelector<HTMLElement>(".attribute-month-body");
            if (!target || target.dataset.loaded) return;
            const [id, month] = detail.dataset.attributeMonth!.split(":");
            const row = report.players.find(p => p.playerEaId === Number(id))?.months.find(m => m.month === month);
            if (!row) return;
            target.innerHTML = row.state === "absent" ? `<p class="muted">${t("missing")}</p>`
                : `${row.partial ? `<p class="muted">${t("partialMonth")}</p>` : ""}${attributeComparisonMarkup(report, row.comparison, true)}`;
            target.dataset.loaded = "true";
        };
    });
    const download = content.querySelector<HTMLButtonElement>("[data-temporal-export]");
    if (download) download.onclick = async () => {
        download.disabled = true;
        const exportParams = new URLSearchParams(params);
        exportParams.set("format", "markdown"); exportParams.set("language", atlasLanguage());
        exportParams.set("q", attributeReportContext?.search ?? "");
        try {
            const data = await api<{fileName: string; content: string}>(`/api/careers/${state.careerId}/sporting-reports/attributes?${exportParams}`);
            if (download.isConnected && isCurrent()) downloadText(data.fileName, data.content, "text/markdown;charset=utf-8");
        } catch (error) { if (download.isConnected) toast(`${temporalText("downloadError")}. ${error.message}`); }
        finally { download.disabled = false; }
    };
}
