const captureDiagnosticLabels = {
    title: ["Dados capturados e pacotes pendentes", "Captured data and pending packages", "Datos capturados y paquetes pendientes"],
    run: ["Diagnosticar capturas", "Diagnose captures", "Diagnosticar capturas"],
    intro: ["Confira o que já está registrado e o que ainda não tem detalhe vinculado. A consulta não importa nem vincula arquivos.", "Check recorded facts and missing linked detail. This read does not import or link files.", "Compruebe los datos registrados y los detalles sin vínculo. La consulta no importa ni vincula archivos."],
    loading: ["Conferindo capturas…", "Checking captures…", "Comprobando capturas…"],
    error: ["Não foi possível conferir. Tente novamente.", "Could not check captures. Try again.", "No se pudieron comprobar. Inténtelo de nuevo."],
    cutoff: ["Resposta de outro corte descartada", "Response from another cutoff discarded", "Respuesta de otro corte descartada"],
    historical: ["Cobertura no corte selecionado", "Coverage at the selected cutoff", "Cobertura en el corte seleccionado"],
    scope: ["Pacotes e erros abaixo são operacionais e atuais. Não são totais históricos do corte acima; pacotes sem carreira continuam sem atribuição.", "Packages and errors below are current operational records, not historical totals for the cutoff above. Packages without a career remain unassigned.", "Los paquetes y errores son registros operativos actuales, no totales históricos del corte anterior. Los paquetes sin carrera siguen sin asignar."],
    retained: ["Placar e registros de minutos/notas do snapshot são preservados mesmo sem MatchStats. Completo descreve o pacote vinculado; cada indicador conserva sua própria cobertura.", "Snapshot score and recorded minutes/ratings are preserved without MatchStats. Complete describes the linked package; each indicator retains its own coverage.", "El marcador y los minutos/notas del snapshot se conservan sin MatchStats. Completo describe el paquete vinculado; cada indicador mantiene su cobertura."],
    fixtures: ["Partidas", "Matches", "Partidos"], score: ["Placar registrado", "Recorded score", "Marcador registrado"],
    records: ["Registros · com minutos · com nota", "Records · with minutes · with rating", "Registros · con minutos · con nota"],
    detail: ["Detalhe no corte", "Detail at cutoff", "Detalle en el corte"],
    packages: ["Pacotes operacionais atuais", "Current operational packages", "Paquetes operativos actuales"],
    packageState: ["Situação atual", "Current state", "Estado actual"],
    failures: ["Falhas de importação atuais", "Current import failures", "Fallos de importación actuales"],
    empty: ["Nenhum registro", "No records", "Sin registros"], download: ["Baixar diagnóstico JSON", "Download diagnostic JSON", "Descargar diagnóstico JSON"],
    included: ["Detalhe elegível no corte", "Detail eligible at cutoff", "Detalle elegible en el corte"],
    rows: ["Participantes · equipes", "Participants · teams", "Participantes · equipos"],
    unassigned: ["Sem carreira atribuída", "Career unassigned", "Sin carrera asignada"],
    linked: ["Vinculado agora", "Currently linked", "Vinculado actualmente"],
    pending: ["Vínculo pendente", "Link pending", "Vínculo pendiente"],
    ambiguous: ["Vínculo ambíguo", "Ambiguous link", "Vínculo ambiguo"],
    career_required: ["Carreira não definida", "Career not defined", "Carrera no definida"],
    career_invalid: ["Carreira informada inválida", "Invalid declared career", "Carrera declarada inválida"],
    superseded: ["Substituído agora", "Currently superseded", "Sustituido actualmente"],
    yes: ["Sim", "Yes", "Sí"], no: ["Não", "No", "No"],
    limited: ["Até 100 pacotes, priorizando os sem vínculo, e 50 erros recentes.", "Up to 100 packages, prioritizing unlinked ones, and 50 recent errors.", "Hasta 100 paquetes, priorizando los no vinculados, y 50 errores recientes."],
    more: ["Há outros pacotes fora desta lista.", "Additional packages are omitted.", "Hay más paquetes fuera de esta lista."],
};
function captureDiagnosticText(key: string): string {
    const labels = captureDiagnosticLabels[key as keyof typeof captureDiagnosticLabels];
    return labels?.[atlasLanguage() === "en-GB" ? 1 : atlasLanguage() === "es-ES" ? 2 : 0] || key;
}
function captureDiagnosticsMarkup(report: JsonRecord): string {
    const t = captureDiagnosticText;
    const value = (input: any) => input == null ? "–" : num(input);
    const states = (["complete", "partial", "unlinked", "absent"] as const).map(key =>
        `${snapshotAuditText(key)}: ${num(report.evidenceStates[key] || 0)}`).join(" · ");
    const operational = report.operational;
    return `<h3>${t("historical")} · ${dateText(report.careerDate)} · #${num(report.snapshotId)}</h3>
        <p>${states}</p><p class="chart-note">${t("retained")}</p>
        <details><summary>${t("fixtures")} · ${num(report.fixtureCount)}</summary>
        ${table([{label:t("fixtures")},{label:t("score")},{label:t("detail")},{label:t("records")}],
            report.fixtures.map((row: any) => `<tr><td>${dateText(row.date)} · ${matchLink(row.fixtureId, `${esc(row.homeTeamName)} × ${esc(row.awayTeamName)}`)}</td>
                <td>${value(row.basicResult.homeScore)} : ${value(row.basicResult.awayScore)}</td>
                <td>${snapshotAuditText(row.state)}${row.source.exportId == null ? "" : ` · #${num(row.source.exportId)} / Snapshot #${num(row.source.sourceSnapshotId)}`}</td>
                <td>${num(row.recordedPerformances.recorded_rows)} · ${num(row.recordedPerformances.rows_with_minutes)} · ${num(row.recordedPerformances.rows_with_rating)}</td></tr>`))}</details>
        <h3>${t("packages")}</h3><p class="data-note">${t("scope")}</p><p class="chart-note">${t("limited")}</p>
        ${operational.exports.length ? table([{label:"ID / Capture"},{label:t("packageState")},{label:t("rows")},{label:t("included")}],
            operational.exports.map((row: any) => `<tr><td>#${num(row.exportId)}${row.captureId ? `<br><small>${esc(row.captureId)}</small>` : ""}
                ${row.scope === "workspace_unassigned" ? `<br><small>${t("unassigned")}</small>` : ""}</td>
                <td>${esc(t(row.state))}${row.successorExportId == null ? "" : ` → #${num(row.successorExportId)}`}</td>
                <td>${value(row.participantRows)} · ${value(row.teamRows)}</td><td>${t(row.includedDetailedAtCutoff ? "yes" : "no")}</td></tr>`)) : `<p>${t("empty")}</p>`}
        ${operational.exportsTruncated ? `<p>${t("more")}</p>` : ""}
        <details><summary>${t("failures")} · ${num(operational.failures.length)}</summary>
        ${operational.failures.length ? `<ul>${operational.failures.map((row: any) =>
            `<li>${esc(row.occurredAt)} · ${esc(row.fileName || "–")} · ${esc(row.message)}</li>`).join("")}</ul>` : `<p>${t("empty")}</p>`}</details>
        <button class="button" data-capture-diagnostics-download>${t("download")}</button>`;
}
function bindCaptureDiagnostics(panel: Element, isCurrent: () => boolean, careerId: number, snapshotId: number): void {
    const t = captureDiagnosticText;
    panel.insertAdjacentHTML("beforeend", `<h3>${t("title")}</h3><p>${t("intro")}</p>
        <button class="button" data-capture-diagnostics>${t("run")}</button><div data-capture-diagnostics-output role="status"></div>`);
    const button = panel.querySelector<HTMLButtonElement>("[data-capture-diagnostics]");
    const output = panel.querySelector<HTMLElement>("[data-capture-diagnostics-output]");
    if (!button || !output) return;
    button.onclick = async () => {
        button.disabled = true;
        output.textContent = t("loading");
        try {
            const report = await api(`/api/careers/${careerId}/capture-diagnostics?snapshot_id=${snapshotId}`);
            if (!isCurrent() || !output.isConnected) return;
            if (report.version !== "atlas-capture-diagnostics-v1" || Number(report.careerId) !== careerId
                    || Number(report.snapshotId) !== snapshotId) throw new Error(t("cutoff"));
            output.innerHTML = captureDiagnosticsMarkup(report);
            bindPlayerAndMatchLinks(output);
            const download = output.querySelector<HTMLButtonElement>("[data-capture-diagnostics-download]");
            if (download) download.onclick = () => {
                if (isCurrent() && output.isConnected) downloadText(`atlas-capturas-${careerId}-snapshot-${snapshotId}.json`, JSON.stringify(report, null, 2), "application/json");
            };
        } catch (error) {
            if (isCurrent() && output.isConnected) output.innerHTML = `<p>${t("error")} ${esc(error.message)}</p>`;
        } finally { button.disabled = false; }
    };
}
