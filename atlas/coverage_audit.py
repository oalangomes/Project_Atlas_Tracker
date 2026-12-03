"""Read-only reconciliation of actual sporting consumers at an explicit cutoff.

Catalogue IDs describe semantics; samples below come from the consumers, never
from cumulative season counters. Different universes and gates stay visible.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations
import math
import sqlite3

from .commission import analyze_team_identity
from .fc26_save_comparison import fixture_save_stat_sources, save_shooting_defending_fallback_enabled
from .fc26_save_possession import snapshot_save_passes, snapshot_save_possession
from .indicator_catalog import indicator_catalog
from .match_stats import _SUM_FIELDS, detailed_match
from .metric_evidence import saved_possession_pct, snapshot_fixture_evidence
from .monthly_report_api import _TEAM_METRICS, compact_report
from .monthly_reports import build_season_report
from .report_player_statistics import player_statistics
from .rotation_analysis import rotation_continuity

VERSION = "atlas-coverage-audit-v1"


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _sample(indicator, rows, field, *, source=None):
    known = [(fid, values[field]) for fid, values in rows.items() if _number(values.get(field))]
    return {"indicatorId": indicator["id"], "source": source or indicator["source"],
            "unit": indicator["unit"], "guard": indicator["guard"],
            "fixtureIds": sorted(fid for fid, _ in known),
            "coveredMatches": len(known), "totalMatches": len(rows),
            "missingFixtureIds": sorted(set(rows) - {fid for fid, _ in known}),
            "zeroFixtureIds": sorted(fid for fid, value in known if value == 0),
            "values": [{"fixtureId": fid, "value": value} for fid, value in known],
            "denominator": {"kind": "covered_fixtures", "value": len(known)}}


def audit_career_coverage(conn, career_id: int, snapshot_id: int) -> dict:
    """Read one SQLite snapshot, including when the caller has a transaction.

    SAVEPOINT establishes a consistent read on the first SELECT and neither
    commits nor rolls back work belonging to an enclosing caller transaction.
    """
    previous_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    conn.execute("SAVEPOINT atlas_coverage_audit")
    try:
        return _audit(conn, career_id, snapshot_id)
    finally:
        conn.execute("RELEASE SAVEPOINT atlas_coverage_audit")
        conn.row_factory = previous_factory


def _audit(conn, career_id, snapshot_id):
    snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?",
                            (snapshot_id, career_id)).fetchone()
    if snapshot is None:
        raise ValueError("Snapshot does not belong to the selected career")
    if snapshot["managed_team_ea_id"] is None:
        raise ValueError("Selected snapshot has no managed team")
    snapshot = dict(snapshot)
    team = snapshot["managed_team_ea_id"]
    season = snapshot["season_index"]
    catalogue = indicator_catalog()
    definitions = {entry["id"]: entry for entry in catalogue["indicators"]}
    evidence = snapshot_fixture_evidence(conn, snapshot)
    universe = {row["fixtureId"] for row in evidence}
    commission = analyze_team_identity(conn, career_id, snapshot_id)
    rotation = rotation_continuity(conn, career_id, snapshot, [season])
    report = build_season_report(conn, career_id, season, snapshot_id)
    projected = compact_report(report)
    temporal = {game["fixtureId"]: game for month in projected["months"] for game in month["matches"]}
    saved_passing = snapshot_save_passes(conn, snapshot)
    saved_possession = snapshot_save_possession(conn, snapshot)

    match_rows, report_rows, save_rows = {}, {}, {}
    sources = []
    for item in evidence:
        fid = item["fixtureId"]
        detail = detailed_match(conn, fid, career_id=career_id, season_index=season,
                                as_of_import_sequence=snapshot["import_sequence"])
        match_rows[fid] = next((row["stats"] for row in (detail or {}).get("teams", [])
                                if row["teamEaId"] == team), {})
        # Independently use the same save readers as Partida. Do not treat the
        # /coverage projection as evidence of what another consumer received.
        saved = saved_passing.get(fid) or saved_possession.get(fid) or {}
        side = "home" if saved.get("homeTeamEaId") == team else "away"
        save_rows[fid] = dict(saved_passing.get(fid, {}).get(side, {}))
        possession = saved_possession_pct(saved_possession.get(fid), team)
        if possession is not None:
            save_rows[fid]["possession_pct"] = possession
        backup = fixture_save_stat_sources(conn, snapshot, fid, detail).get("saveShootingDefendingFallback")
        if backup:
            side = "home" if backup["homeTeamEaId"] == team else "away"
            save_rows[fid].update(backup[side])
        sources.append({"fixtureId": fid, "date": item["date"],
                        "state": item["evidence"]["state"], "reason": item["evidence"]["reason"],
                        "source": item["evidence"]["source"],
                        "savedIndicators": [indicator for side in item["evidence"]["teams"]
                                            if side["teamEaId"] == team for indicator in side["indicators"]
                                            if indicator["source"]["kind"] == "fc26_save_mxif"]})
    for fid, game in temporal.items():
        report_rows[fid] = game.get("teamStats") or {}
    rotation_rows = {row["fixtureId"]: row["metrics"] for row in rotation["matches"]}

    consumers = {}
    # Only team counters and rates carried by the match payload are comparable
    # here. Player form, models and positional aggregates are not team samples.
    fields = [entry for entry in definitions.values() if entry["family"] == "detail"
              and entry["field"] in _SUM_FIELDS]
    for name, rows in (("match", match_rows), ("temporal", report_rows)):
        metrics = ([_sample(entry, rows, entry["field"]) for entry in fields] if name == "match" else
                   [_sample(definitions[f"evidence.{field}"], rows, field) for field in _TEAM_METRICS])
        for entry in definitions.values():
            if (entry["family"] in {"save", "save-optional"} and name in entry["consumers"]
                    and (name == "match" or entry["field"] == "possession_pct")):
                eligible = ({fid: save_rows.get(fid, {}) for fid in rows} if name == "match" else
                            {fid: {"possession_pct": temporal[fid].get("possessionPct")} for fid in rows})
                sample = _sample(entry, eligible, entry["field"])
                if entry["family"] == "save-optional":
                    sample["eligibility"] = "enabled" if save_shooting_defending_fallback_enabled() else "disabled_by_flag"
                metrics.append(sample)
        consumers[name] = {"fixtureIds": sorted(rows), "metrics": metrics}
    consumers["rotation"] = {
        "fixtureIds": sorted(rotation_rows), "metrics": [
            _sample(entry, rotation_rows, entry["field"]) for entry in definitions.values()
            if entry["family"] == "rotation"],
        "groupCoverage": rotation["coverage"],
        "excludedFromGroups": [{key: row[key] for key in ("fixtureId", "exclusionReason")}
                               for row in rotation["excluded"]],
        "groups": rotation["groups"], "comparisonEligible": rotation["comparisonEligible"],
        "observations": [{key: row[key] for key in
                          ("fixtureId", "observationSnapshotId", "sourceExportId", "sourceSnapshotId")}
                         for row in rotation["matches"]]}
    commission_metrics = []
    for field, coverage in commission["metric_samples"].items():
        entry = definitions[f"commission-team.{field}"]
        commission_metrics.append({"indicatorId": entry["id"], "source": entry["source"],
            "unit": entry["unit"], "value": commission["metrics"][field],
            "fixtureIds": sorted(coverage["fixture_ids"]),
            "coveredMatches": coverage["covered_matches"],
            "totalMatches": coverage["completed_matches"], "zeroMatches": coverage["zero_matches"],
            "denominator": {"kind": "passes" if field == "pass_accuracy_pct" else "covered_fixtures",
                            "value": coverage.get("denominator", coverage["covered_matches"])},
            "numerator": coverage.get("numerator")})
    consumers["commission"] = {"completedMatches": commission["completed_matches"],
                               "metrics": commission_metrics}

    # Recover the exact universe used by the Commission's date/season gate.
    # Its public coverage is now emitted directly by analyze_team_identity.
    consumers["commission"]["fixtureIds"] = commission["completed_fixture_ids"]
    differences = []
    for fixture in sources:
        evidence_save = {row["key"]: row["value"] for row in fixture["savedIndicators"]}
        direct_save = save_rows[fixture["fixtureId"]]
        if evidence_save != direct_save:
            differences.append({"kind": "save_projection", "fixtureId": fixture["fixtureId"],
                                "coverage": evidence_save, "match": direct_save})
    for name, consumer in consumers.items():
        ids = set(consumer["fixtureIds"])
        for metric in consumer["metrics"]:
            metric["missingFixtureIds"] = sorted(ids - set(metric["fixtureIds"]))
        consumer["outsideSelectedSnapshot"] = sorted(ids - universe)
        consumer["missingFromSelectedSnapshot"] = sorted(universe - ids)
        if ids != universe:
            differences.append({"kind": "fixture_universe", "consumer": name,
                                "extraFixtureIds": sorted(ids - universe), "missingFixtureIds": sorted(universe - ids)})
    # These pairs have equivalent raw meaning, not merely similar labels.
    comparable = {
        "shots": {"match": "detail.shots", "temporal": "evidence.shots", "rotation": "rotation.shotsFor", "commission": "commission-team.shots_per_match"},
        "npk_expected_goals": {"match": "detail.npk_expected_goals", "temporal": "evidence.npk_expected_goals", "rotation": "rotation.npkXgFor", "commission": "commission-team.npk_xg_per_match"},
        "passes": {"match": "detail.passes", "temporal": "evidence.passes", "commission": "commission-team.passes_per_match"},
        "possession_pct": {"match": "save.possession_pct", "temporal": "save.possession_pct", "rotation": "rotation.possessionPct", "commission": "commission-team.possession_share_pct"},
    }
    for semantic, mapping in comparable.items():
        for (left, lid), (right, rid) in combinations(mapping.items(), 2):
            a = next(row for row in consumers[left]["metrics"] if row["indicatorId"] == lid)
            b = next(row for row in consumers[right]["metrics"] if row["indicatorId"] == rid)
            if a["fixtureIds"] != b["fixtureIds"]:
                differences.append({"kind": "metric_sample", "field": semantic, "left": left, "right": right,
                                    "leftOnlyFixtureIds": sorted(set(a["fixtureIds"]) - set(b["fixtureIds"])),
                                    "rightOnlyFixtureIds": sorted(set(b["fixtureIds"]) - set(a["fixtureIds"]))})
            if "values" in a and "values" in b:
                av = {r["fixtureId"]: r["value"] for r in a["values"]}
                bv = {r["fixtureId"]: r["value"] for r in b["values"]}
                for fid in sorted(av.keys() & bv.keys()):
                    if not math.isclose(av[fid], bv[fid], rel_tol=1e-9, abs_tol=1e-6):
                        differences.append({"kind": "metric_value", "field": semantic, "fixtureId": fid,
                                            "left": left, "right": right, "leftValue": av[fid], "rightValue": bv[fid]})
    monthly = []
    player_coverage = []
    for month in report["months"]:
        for player in month["players"]:
            appearances_all = player["appearances"]
            statistics = player_statistics(appearances_all)
            source_coverage = {}
            for source, key in (("matchStats", "detail"), ("careerFile", "saveStats"), ("officialDeltas", "reconstructed")):
                values = statistics[source]
                aliases = {"goals_derived": "goals"} if key == "reconstructed" else {}
                families = (("detail",) if source == "matchStats" else ("save-player", "save-optional")
                            if source == "careerFile" else ("season-delta",))
                ids = {field: [f"{family}.{aliases.get(field, field)}" for family in families
                               if f"{family}.{aliases.get(field, field)}" in definitions]
                       for field in values["coverage"]}
                source_coverage[source] = {**values, "indicatorIds": ids,
                    "uncataloguedFields": [field for field, refs in ids.items() if not refs],
                    "fixtureIds": [row["fixtureId"] for row in appearances_all if row.get(key)],
                    "zeroFixtureIds": {
                    field: [row["fixtureId"] for row in appearances_all
                            if (row.get(key) or {}).get(aliases.get(field, field)) == 0]
                    for field in values["coverage"]}}
            player_coverage.append({"month": month["month"], "playerEaId": player["playerEaId"],
                                    "sources": source_coverage, "fixtures": statistics["fixtures"]})
            appearances = [row for row in player["appearances"] if row.get("detail")]
            for entry in definitions.values():
                field = entry["field"]
                if entry["family"] != "monthly-per90" or field not in player["detailedStats"]:
                    continue
                paired = [row for row in appearances if _number(row["detail"].get(field))
                          and _number(row["detail"].get("minutes_played")) and row["detail"]["minutes_played"] > 0]
                monthly.append({"month": month["month"], "playerEaId": player["playerEaId"],
                    "indicatorId": entry["id"], "value": player["per90"].get(field),
                    "detailedMatches": len(appearances), "fieldMatches": player["detailedCoverage"].get(field, 0),
                    "minutesMatches": player["detailedCoverage"].get("minutes_played", 0),
                    "pairedPositiveMinuteFixtureIds": [row["fixtureId"] for row in paired],
                    "pairedPositiveMinutes": sum(row["detail"]["minutes_played"] for row in paired),
                    "denominatorMinutes": sum(row["detail"].get("minutes_played") or 0 for row in appearances)
                                          if field in player["per90"] else None,
                    "gate": "whole_month_detailed_sample; comparison uses component intersection"})
    for name, consumer in consumers.items():
        audited = {row["indicatorId"] for row in consumer["metrics"]}
        consumer["outsideTeamAuditIndicatorIds"] = sorted(entry["id"] for entry in definitions.values()
                                                   if name in entry["consumers"] and entry["id"] not in audited)
    states = Counter(item["state"] for item in sources)
    unassigned = [dict(row) for row in conn.execute(
        """SELECT e.id exportId,e.snapshot_id sourceSnapshotId,e.export_status exportStatus,
                  e.linkage_status linkageStatus
           FROM match_stat_exports e JOIN snapshots s ON s.id=e.snapshot_id
           WHERE e.career_id=? AND s.career_id=? AND s.season_index=?
             AND s.import_sequence<=? AND e.fixture_id IS NULL
             AND (e.superseded_by_export_id IS NULL OR EXISTS (
                 SELECT 1 FROM match_stat_exports successor JOIN snapshots ss ON ss.id=successor.snapshot_id
                 WHERE successor.id=e.superseded_by_export_id AND ss.import_sequence>?))
           ORDER BY e.id""", (career_id, career_id, season, snapshot["import_sequence"], snapshot["import_sequence"]))]
    return {"version": VERSION, "catalogVersion": catalogue["version"],
            "careerId": career_id, "snapshotId": snapshot_id, "seasonIndex": season,
            "careerDate": snapshot["career_date"], "importSequence": snapshot["import_sequence"], "teamEaId": team,
            "flags": {"saveShootingDefendingFallback": save_shooting_defending_fallback_enabled()},
            "fixtureIds": sorted(universe), "fixtureCount": len(universe),
            "evidenceStates": {key: states[key] for key in ("complete", "partial", "unlinked", "absent")},
            "fixtures": sources, "consumers": consumers, "monthlyDenominators": monthly,
            "unassignedExports": unassigned,
            "reportPlayerCoverage": player_coverage,
            "differences": differences, "status": ("differences_found" if differences else
                                                     "aligned" if universe else "empty"),
            "limitations": ["Team counters, saved team fields, rotation groups, report player sources and monthly /90; outsideTeamAuditIndicatorIds lists catalogue fields outside each consumer's team comparison.",
                            "Export completeness is not completeness of every field. Missing is never zero.",
                            "Unassigned exports cannot be attributed to a fixture; listed separately, never added to completed fixtures.",
                            "Differences describe real consumer samples; they are not automatically data loss or formula bugs.",
                            "Rotation uses latest observations up to cutoff; other consumers use selected snapshot and their date gates."]}


def audit_markdown(audit: dict) -> str:
    lines = ["# Conferência de cobertura", "",
             f"Carreira {audit['careerId']} · snapshot {audit['snapshotId']} · temporada {audit['seasonIndex']} · "
             f"data {audit['careerDate']} · importação {audit['importSequence']}", "",
             f"Catálogo `{audit['catalogVersion']}` · contrato `{audit['version']}` · estado `{audit['status']}`.", "",
             f"Fixtures: {audit['fixtureCount']}. Exportações: " + ", ".join(f"{k}={v}" for k, v in audit["evidenceStates"].items()), "",
             f"Fallback opcional do save: {audit['flags']['saveShootingDefendingFallback']}.", "",
             "| Consumidor / indicador | Cobertura | Zeros | Denominador |",
             "| --- | --- | --- | --- |"]
    for name, consumer in audit["consumers"].items():
        for metric in consumer["metrics"]:
            lines.append(f"| {name} / `{metric['indicatorId']}` | {metric['coveredMatches']}/{metric['totalMatches']} | "
                         f"{metric.get('zeroMatches', len(metric.get('zeroFixtureIds', [])))} | {metric['denominator']['value']} {metric['denominator']['kind']} |")
    lines += ["", "## Diferenças", ""]
    import json
    lines += [f"- `{json.dumps(row, ensure_ascii=False, sort_keys=True)}`" for row in audit["differences"]] or ["Sem diferenças nas amostras comparáveis auditadas."]
    lines += ["", "## Denominadores mensais", "",
              "| Mês / jogador / indicador | Valor /90 | Campo / detalhe | Minutos / detalhe | Denominador publicado | Minutos pareados positivos |",
              "| --- | --- | --- | --- | --- | --- |"]
    for row in audit["monthlyDenominators"]:
        lines.append(f"| {row['month']} / {row['playerEaId']} / `{row['indicatorId']}` | {row['value']} | "
                     f"{row['fieldMatches']}/{row['detailedMatches']} | {row['minutesMatches']}/{row['detailedMatches']} | "
                     f"{row['denominatorMinutes']} | {row['pairedPositiveMinutes']} |")
    lines += ["", "## Limites", "", *[f"- {item}" for item in audit["limitations"]], "",
              "O JSON inclui fixtures, fontes, grupos, diferenças e IDs do catálogo fora do recorte auditado.", ""]
    return "\n".join(lines)
