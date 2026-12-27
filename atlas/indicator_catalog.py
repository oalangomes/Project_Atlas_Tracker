"""Definition inventory, not a claim of data coverage in any career.

Reuse the producers' field registries. No connection, state generation, model
execution or imported values are needed to describe their public contracts.
"""
from __future__ import annotations

from copy import deepcopy

from . import comparison_metrics as comparison
from . import defense_context as defense
from . import goalkeeper_metrics as goalkeeper
from . import match_stats
from . import metric_evidence as evidence
from . import rotation_analysis as rotation
from .fc26_save_possession import PASS_METRICS, PASS_RATE_METRICS, PLAYER_PASS_KEYS
from .fc26_save_comparison import SHOOTING_DEFENDING_FALLBACK_METRICS
from .monthly_reports import ROLE_FIELDS
from .commission import METRIC_VERSION, REPORT_VERSION, MIN_USABLE_GAMES, MIN_USABLE_MINUTES, RELIABLE_GAMES, RELIABLE_MINUTES
from .player_attribute_reports import VALUE_KEYS
from .report_player_statistics import SAVE_PASS_FIELDS


VERSION = "atlas-indicator-catalog-v6"

# A consumer is an API contract, with its existing presentation entry point.
# Membership means that the API can carry the field; it does not promise that
# every UI card displays every field, or that every fixture supplies a value.
CONSUMERS = {
    "match": ("/api/snapshots/{snapshotId}/matches/{fixtureId}", "atlas/match_stats.py", "detailed_match", "frontend/src/views_matches.ts", "renderMatch"),
    "profile": ("/api/snapshots/{snapshotId}/players/{playerId}", "atlas/match_stats.py", "detailed_player_season_summary", "frontend/src/views_people.ts", "playerDetailedSeasonView"),
    "comparison": ("/api/snapshots/{snapshotId}/player-comparison", "atlas/player_comparison.py", "compare_players", "frontend/src/views_player_comparison.ts", "renderPlayerComparison"),
    "temporal": ("/api/careers/{careerId}/sporting-reports", "atlas/monthly_reports.py", "build_season_report", "frontend/src/views_temporal_report.ts", "renderTemporalSeasonReport"),
    "report-statistics": ("/api/careers/{careerId}/sporting-reports/semester", "atlas/report_player_statistics.py", "player_statistics", "frontend/src/views_temporal_report.ts", "temporalPlayerStatisticsMarkup"),
    "coverage": ("/api/snapshots/{snapshotId}/coverage", "atlas/metric_evidence.py", "snapshot_fixture_evidence", "frontend/src/views_history.ts", "renderSnapshots"),
    "analysis": ("/api/careers/{careerId}/analysis", "atlas/match_stats.py", "detailed_analysis", "frontend/src/views_analysis.ts", "renderAnalysis"),
    "commission": ("/api/careers/{careerId}/commission", "atlas/commission.py", "get_commission", "frontend/src/views_analysis.ts", "renderAnalysis"),
    "rotation": ("/api/careers/{careerId}/analysis/rotation", "atlas/rotation_analysis.py", "rotation_continuity", "frontend/src/views_analysis.ts", "renderAnalysis"),
    "attributes": ("/api/careers/{careerId}/sporting-reports/attributes", "atlas/player_attribute_reports.py", "build_attribute_report", "frontend/src/views_attribute_report.ts", "renderAttributeReport"),
    "squad": ("/api/snapshots/{snapshotId}/squad", "atlas/player_finance.py", "PlayerFinanceService", "frontend/src/views_overview.ts", "renderSquad"),
    "world": ("/api/snapshots/{snapshotId}/world-leagues/{leagueId}", "atlas/world_simulation.py", "WorldSimulationService", "frontend/src/views_matches.ts", "renderWorldCompetition"),
    "competition": ("/api/snapshots/{snapshotId}/competitions/{competitionId}", "atlas/server_query_competitions.py", "_competition", "frontend/src/views_matches.ts", "renderCompetition"),
    "commercial": ("/api/careers/{careerId}/commercial", "atlas/commercial.py", "CommercialService", "", ""),
    "preview": ("/api/snapshots/{snapshotId}/matches/{fixtureId}", "atlas/pre_match_selection.py", "selection_evidence", "frontend/src/views_matches.ts", "renderMatchPreview"),
}

SOURCES = {
    "participants": {"tables": ["match_stat_exports", "match_team_detailed_stats", "match_player_detailed_stats",
                                "player_states"], "origin": "observed",
                     "eligibility": "positive minutes on the exported side; OVR from the same linked snapshot"},
    "matchstats": {"tables": ["match_stat_exports", "match_player_detailed_stats", "match_team_detailed_stats"], "origin": "observed", "eligibility": "linked export, complete participant status, same career/season, import_sequence at or before cutoff; supersession evaluated as of cutoff"},
    "save": {"tables": ["fc26_save_possession", "fc26_save_passes", "fc26_save_player_passes", "fc26_save_passing_comparison"], "origin": "observed", "eligibility": "FC26 mxif/mham identity reconciled to fixture; source snapshot and mxifSha256; availability differs by field and side; shooting/defending fallback is opt-in"},
    "appearances": {"tables": ["player_match_performances", "fixture_observations", "match_player_detailed_stats"], "origin": "observed", "eligibility": "fixture identity and selected observation; detailed contributions can validate short form appearances; no invented starts or substitute minutes"},
    "season-delta": {"tables": ["season_stat_states", "fixture_observations"], "origin": "derived", "eligibility": "successive snapshots with exactly one new completed fixture and coherent competition counters"},
    "snapshot": {"tables": ["player_states", "youth_player_states", "roster_states", "contract_states", "loan_states", "season_stat_states"], "origin": "observed", "eligibility": "same career and season, observed snapshot no later than selected career date/import sequence"},
    "fixtures": {"tables": ["fixture_observations", "fixtures", "team_states", "team_league_states"], "origin": "observed", "eligibility": "completed managed fixtures in the selected snapshot; known results only; competition category preserved; ingestion rejects provided identity columns that contradict a recognized six-part fixture key, preserving exact integer IDs; unresolved calendar slots and missing fields remain allowed without inference; match list/detail read static competition and stadium IDs only from the selected observation, with any club stadium fallback separately labeled; calendar groups retain their actual grouping field and exact integral code (including zero), with match_group_id and stage_id never promoted to an official round or phase and mixed/legacy sources kept neutral; reconstructed standings include distinct identified clubs in explicitly pending calendar fixtures with zero captured-result totals and separate teamsWithoutResults coverage; completed results require two distinct identified teams and nonnegative integral scores, with unavailable ranks for partial results or unresolved points/GD/GF ties; production reconstructed ranks also require an independently identified league and matching selected-cut captured registry population, with disagreement/unavailable or phase population left unranked and valid totals preserved; registry agreement does not certify full capture; opaque legacy keys and historical caches remain unverified"},
    "season": {"tables": ["season_stat_states", "team_league_states"], "origin": "observed", "eligibility": "snapshot totals by player/team and competition; cumulative totals cannot supply missing fixture values"},
    "growth-reference": {"tables": ["player_growth_states"], "origin": "historical_reference", "eligibility": "separate growthAttributes at selected snapshot; recordedCareerDate dates the record only; baselineDate stays null and no current value or delta is inferred"},
    "dynamics": {"tables": ["player_dynamic_states", "derived_generation_receipts"], "origin": "model", "eligibility": "stored model version and performanceSource (observed/hybrid/simulated); v13 MatchStats use linked complete exports from the same career/season at the snapshot import cutoff, one eligible export per fixture; relinking, historical resequencing and world regeneration invalidate dependent states; before generation writes, the writer transaction rechecks canonical predecessor, identity, world context and predecessor readiness, with bounded retries and no partial publication when inputs keep changing; read-only derived audit compares version/player coverage and the reused-identity gate; optional single-cut input fingerprints cover current sources, eligible MatchStats, identity and stored predecessor/world values; new complete generations atomically record input/output receipts with world/predecessor references; read-only receipt verification checks their dependency graph, while legacy/partial repairs remain unverified and ready reads do not rehash; not an FC26 attribute or measured fitness"},
    "finance": {"tables": ["player_states", "contract_states", "player_dynamic_states"], "origin": "model", "eligibility": "Atlas model, factors and optional override; read-only comparison declines estimates with stale tracked world visibility until normal generation; imported wage remains separate from estimated wage"},
    "world": {"tables": ["atlas_simulated_player_stats", "atlas_league_simulations", "atlas_world_simulation_runs", "team_league_states", "season_stat_states", "derived_generation_receipts"], "origin": "simulation", "eligibility": "model/seed and snapshot inputs; club alias changes invalidate world cuts containing that team and dependent dynamics in the same career; after a tracked global visibility change, run metadata also stores visibility-v1:0/1 without changing modelId or seed; legacy input configuration remains unverified; derived audit compares marker/row versions and counts, optionally using an explicit settings payload; optional offline fingerprints hash the selected source tables, fixture identity, aliases and visibility context; new complete generations bind those captured inputs to output hashes in the same transaction; inputs v4 sign represented-club and unambiguous competition selection as well as stable rank/name policies; former-club facts consume that represented club budget, exact competition IDs take precedence over token-boundary name aliases, cups/playoffs and disjoint members cannot identify a domestic league; ambiguous competition identity withholds the player layer with an explicit status while preserving the league table and raw facts; v1/v2/v3 receipts remain incompatible without automatic generation, while explicit undo reproduces their archived guards; model formulas/seeds remain unchanged; verification distinguishes missing/stale/incompatible receipts without retroactively signing old generations; aligned structure is not proof of input freshness; simulated results are not imported fixtures; world table also exposes tableSource for imported alternatives; league descriptors preserve missing/invalid round metadata as unavailable instead of a confirmed zero, and the presentation distinguishes captured tables, estimates, missing dates and an unavailable player layer"},
    "commercial": {"tables": ["commercial_offers", "commercial_contracts"], "origin": "model", "eligibility": "Atlas offers/contracts, commercial model and accepted local state; not FC26 commercial revenue"},
}

CUTOFFS = {
    "fixture": "career + season + selected snapshot/import_sequence + fixture observation; later corrections do not become earlier evidence",
    "period": "eligible fixtures in requested months/seasons up to selected snapshot; each indicator keeps its own sample",
    "snapshot": "selected career/season/snapshot; historical observation is explicitly identified",
    "development": "initial/current observed snapshots in season; monthly reference uses prior observation when present; one observation has no delta",
    "model": "selected snapshot and model/version inputs; catalogue does not ensure or regenerate states",
}

# Ratios are not interchangeable simply because their labels mention accuracy.
RATIO_INPUTS = {
    "pass_accuracy_pct_derived": ("passes_completed", "passes"),
    "dribble_success_pct_derived": ("dribbles_completed", "dribbles"),
    "cross_success_pct_derived": ("crosses_delivered", "crosses_attempted"),
    "stand_tackle_success_pct_derived": ("stand_tackles_won", "stand_tackles"),
    "slide_tackle_success_pct_derived": ("slide_tackles_won", "slide_tackles"),
    "offense_duel_success_pct_derived": ("offense_duels_won", "offense_duels_attempted"),
    "defense_duel_success_pct_derived": ("defense_duels_won", "defense_duels_attempted"),
    "aerial_duel_success_pct_derived": ("aerial_duels_won", "aerial_duels_attempted"),
    "save_success_pct_derived": ("saves", "saves + goals_conceded"),
    "pressure_pass_accuracy_pct": ("passes_completed_under_pressure", "passes_under_pressure"),
    "shot_accuracy_pct": ("shots_on_target", "shots"),
    "shot_on_target_pct": ("shots_on_target", "shots"),
}
PER90_FIELDS = match_stats.PER90_FIELDS
PER_MATCH_FIELDS = (
    "npk_expected_goals", "expected_goals_derived", "penalty_attempts_derived", "expected_assists",
    "shots", "shots_on_target", "passes", "key_passes", "dribbles_completed", "possession_won",
    "possession_lost", "interceptions", "tackles", "aerial_duels_won", "fouls_committed",
    "goals_derived", "npk_goals", "assists",
)


def indicator_catalog() -> dict:
    entries = []

    def add(family, field, source, formula, unit, universe, cutoff, consumers, reference,
            *, origin=None, guard="Missing inputs stay absent; recorded zero is a value."):
        entries.append({"id": f"{family}.{field}", "family": family, "field": field,
                        "source": source, "origin": origin or SOURCES[source]["origin"],
                        "formula": formula, "unit": unit, "universe": universe, "cutoff": cutoff,
                        "consumers": list(consumers), "reference": reference, "guard": guard})

    detail_consumers = ("match", "profile", "analysis", "report-statistics")
    for field in sorted(match_stats._SUM_FIELDS):
        formula = "Imported field; period total = sum of available values, with metricCoverage[field]."
        origin = "observed"
        if field.endswith("_derived"):
            origin = "derived"
            formula = {
                "expected_goals_derived": "Team: NPK-xG + 0.7 * opponent penalties committed. No individual total xG assigned; individual NPK-xG is a separate field.",
                "penalty_attempts_derived": "Team: max(0, round(opponent penalties_committed)); player attribution not established.",
                "goals_derived": "npk_goals + pk_goals (Lua derived_export_values); not fixture score allocated to players.",
                "shots_off_target_derived": "max(0, shots - shots_on_target - shots_blocked)",
                "passes_incomplete_derived": "max(0, passes - passes_completed)",
                "dribbles_failed_derived": "max(0, dribbles - dribbles_completed)",
            }.get(field, "Export-derived counter in stats_json; sum eligible values, do not reconstruct from unrelated source totals.")
        unit = "minutes" if field == "minutes_played" else "expected goals" if field in {"npk_expected_goals", "expected_goals_derived"} else "expected assists" if field == "expected_assists" else "count"
        add("detail", field, "matchstats", formula, unit, "player or team / fixture and period", "period", detail_consumers,
            "atlas/match_stats.py:aggregate_detailed_stats", origin=origin)
    for field, (numerator, denominator) in RATIO_INPUTS.items():
        add("detail", field, "matchstats", f"100 * sum({numerator}) / sum({denominator})", "%", "player or team / eligible period", "period", detail_consumers,
            "atlas/match_stats.py:_recalculate_rates", origin="derived",
            guard="All components cover whole aggregate sample and denominator > 0; not mean of percentages.")
    for field, formula in (("own", "mean OVR of participants on managed side"),
                           ("opponent", "mean OVR of participants on opposing side"),
                           ("gap", "opponent mean OVR minus managed mean OVR")):
        add("report-strength", field, "participants", formula, "overall points",
            "same paired fixtures, equal weight per match; individual restricted to appearances with positive minutes",
            "period", ("temporal", "report-statistics"), "atlas/report_player_statistics.py:strength_summary",
            origin="derived", guard="Positive MatchStats minutes, player_states OVR at export snapshot; show coverage.")
    for field in (*match_stats.REPORT_RATE_FIELDS, *match_stats.REPORT_COMPOSITES, "goalsPrevented"):
        source = "save" if field in SAVE_PASS_FIELDS else "matchstats"
        add("report-rates", field, source, "Source total / covered games or paired minutes, x90 for per90. Coverage = 100 * games / appearances.",
            "per game, per minute and per 90 minutes", "player / source / paired appearances", "period",
            ("temporal", "report-statistics", "commission"), "atlas/report_rates.py:rate_record", origin="derived",
            guard="Positive minutes for every recorded value. Keep save and official deltas separate, using same-fixture time. Preserve keeper eligibility.")
    for field in PER90_FIELDS:
        add("detail", field + "_per90", "matchstats", f"90 * sum({field}) / positive minutes paired to that field", "count/90 min", "player / paired detailed appearances", "period", detail_consumers,
            "atlas/match_stats.py:_add_context_metrics", origin="derived")
    for field in PER_MATCH_FIELDS:
        add("detail", field + "_per_match", "matchstats", f"sum({field}) / metricCoverage[{field}]", "value/match", "player or team / covered matches", "period", detail_consumers,
            "atlas/match_stats.py:_add_context_metrics", origin="derived")
    extra = {
        "npk_xg_per90": ("90 * sum(npk_expected_goals) / paired minutes", "expected goals/90 min"),
        "xa_per90": ("90 * sum(expected_assists) / paired minutes", "expected assists/90 min"),
        "average_game_rating": ("mean of positive recorded game_rating", "rating"),
        "minutes_per_match": ("sum(minutes_played) / matches with minutes", "minutes/match"),
        "man_of_the_match": ("count of recorded true man_of_the_match", "count"),
        "xg_per_shot": ("sum(npk_expected_goals) / sum(shots)", "expected goals/shot"),
        "npk_finishing_delta": ("sum(npk_goals) - sum(npk_expected_goals)", "goals"),
        "xg_plus_xa": ("sum(npk_expected_goals) + sum(expected_assists)", "expected contributions"),
        "xg_plus_xa_per90": ("90 * (sum(npk_expected_goals) + sum(expected_assists)) / minutes", "expected contributions/90 min"),
        "possession_balance": ("sum(possession_won) - sum(possession_lost)", "count"),
        "combined_duel_success_pct": ("100 * sum(offense/defense/aerial duels won) / sum(their attempts)", "%"),
    }
    for field, (formula, unit) in extra.items():
        add("detail", field, "matchstats", formula, unit, "player or team / covered sample", "period", detail_consumers,
            "atlas/match_stats.py:aggregate_detailed_stats", origin="derived")
    for field, formula, unit in (
        ("game_rating", "direct recorded positive rating at fixture level", "rating"),
        ("matches", "count nonempty detailed rows, not all scheduled fixtures", "matches"),
        ("metricCoverage", "count non-null numeric values separately for each sum field", "field -> matches"),
        ("evidence", "established >=8 games/540 min; developing >=3/180; per90 sample >=3/180, leaderboard >=5/300", "sample classification"),
    ):
        add("detail", field, "matchstats", formula, unit, "detailed rows only; thresholds differ from Commission", "period", detail_consumers, "atlas/match_stats.py:aggregate_detailed_stats", origin="observed" if field == "game_rating" else "derived")

    for group, fields in comparison.COUNT_GROUPS.items():
        for field in fields:
            add("comparison", field, "matchstats", f"sum({field}); per90 = 90 * sum on positive-minute rows / their minutes", "count; count/90 min", "two players, independently filtered appearances", "period", ("comparison",), "atlas/comparison_metrics.py:metric_value", origin="derived")
    for field, (_, inputs) in comparison.RATIOS.items():
        denominator = "saves + goals_conceded" if field == "save_success" else inputs[1]
        scale = "" if field == "xa_per_key_pass" else "100 * "
        add("comparison", field, "matchstats", f"{scale}sum({inputs[0]}) / sum({denominator})", "expected assists/key pass" if field == "xa_per_key_pass" else "%", "intersection of component fixtures for each player", "period", ("comparison",), "atlas/comparison_metrics.py:metric_value", origin="derived", guard="Component intersection; denominator > 0; own rateCoverage minutes. Differences use unrounded totals; percent differences are percentage points.")
    formulas = {
        "goal_involvements": "goals_derived + assists", "npkxg_plus_xa": "npk_expected_goals + expected_assists",
        "finishing_balance": "npk_goals - npk_expected_goals", "assist_balance": "assists - expected_assists",
        "minutes_per_goal": "minutes_played / goals_derived", "minutes_per_assist": "minutes_played / assists",
        "minutes_per_involvement": "minutes_played / (goals_derived + assists)",
        "pressure_accuracy_gap": "100 * pressured completions/attempts - 100 * all completions/attempts",
    }
    for field in comparison.COMPOSITES:
        add("comparison", field, "matchstats", formulas[field] + " (component-aligned sums)", "minutes" if field.startswith("minutes_per_") else "p.p." if field == "pressure_accuracy_gap" else "count; count/90 min", "intersection of components; no shared-player sample required", "period", ("comparison",), "atlas/comparison_metrics.py:metric_value", origin="derived")

    for field, _, unit, origin, formula, _ in evidence.METRICS:
        add("evidence", field, "matchstats", formula or "direct eligible team field", unit, "team / fixture", "fixture", ("coverage", "match", "temporal"), "atlas/metric_evidence.py:fixture_evidence", origin=origin)
    for field, _ in PASS_METRICS:
        add("save", field, "save", "validated mxif field; completion pairs additionally reconciled where required", "passes", "team / linked saved match", "fixture", ("coverage", "match", "temporal"), "atlas/fc26_save_possession.py:snapshot_save_passes")
    for field, _, completed, attempted in PASS_RATE_METRICS:
        add("save", field, "save", f"100 * {completed} / {attempted}", "%", "team / saved match", "fixture", ("coverage", "match"), "atlas/fc26_save_possession.py:snapshot_save_passes", origin="derived", guard="Validated inputs and positive denominator; save source is distinct from MatchStats.")
    for field in sorted(set(PLAYER_PASS_KEYS) | set(SAVE_PASS_FIELDS)):
        add("save-player", field, "save", "validated per-player mxif field; sum only covered fixtures", "passes", "reconciled player / fixture", "fixture", ("match", "temporal", "report-statistics"), "atlas/fc26_save_possession.py:fixture_save_player_passes")
    for field, _, unit in SHOOTING_DEFENDING_FALLBACK_METRICS:
        add("save-optional", field, "save", "validated saved field only when optional shooting/defending fallback is enabled", unit, "reconciled fixture and side", "fixture", ("coverage", "match", "temporal"), "atlas/fc26_save_comparison.py:fixture_save_stat_sources", guard="ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK=1; no flag activation by this catalogue. Snapshot coverage projects validated fields with their save provenance; this does not make MatchStats complete.")
    add("save", "possession_pct", "save", "direct saved percent; period average uses covered matches only", "%", "team / whole match, not time on pitch", "fixture", ("match", "coverage", "temporal", "rotation"), "atlas/metric_evidence.py:possession_summary")
    for field in ("minutes", "rating", "observedPosition"):
        add("appearance", field, "appearances", "recorded appearance; position requires trusted actual_position_source", "minutes" if field == "minutes" else "rating" if field == "rating" else "position code", "player / reconciled appearance", "fixture", ("match", "comparison", "temporal", "report-statistics", "commission"), "atlas/monthly_reports.py:build_season_report")
    add("position", "registeredFamily", "snapshot", "canonical registered position -> existing nine detailed position groups; unknown remains unknown", "family code", "player / selected or monthly observed registration", "snapshot", ("comparison", "temporal"), "atlas/positions.py:detailed_position_group", origin="derived", guard="Display family, not tactical function or suitability. Original position and historical observation remain separate; CAM/LAM/RAM are attacking_midfield, not striker.")
    add("position", "observedFamily", "appearances", "trusted observed position -> existing nine detailed position groups; absent/conflicting observation stays unknown", "family code", "player / observed fixture", "fixture", ("comparison",), "atlas/positions.py:detailed_position_group", origin="derived", guard="Never replace missing observed position with registered position; families do not alter comparison filters or football formulas.")
    for field in match_stats.COUNT_FIELDS:
        add("season-delta", field, "season-delta", "current competition counter - previous counter after unique new fixture reconciliation", "count", "player / uniquely attributable fixture", "fixture", ("match", "temporal", "report-statistics"), "atlas/match_stats.py:reconstruct_match_stats", origin="derived")

    keeper_fields = {
        "opponentShotsOnTarget": ("opponent team shots_on_target", "shots"),
        "opponentNpkXg": ("opponent npk_expected_goals", "expected goals"),
        "opponentXg": ("opponent expected_goals_derived", "expected goals"),
        "saveRatePct": ("100 * saves / opponent shots_on_target, reconciled with saves + goals_conceded", "%"),
        "savesPer90": ("90 * saves / keeper minutes", "saves/90 min"),
        "goalsConcededPer90": ("90 * goals_conceded / keeper minutes", "goals/90 min"),
        "goalsPrevented": ("conventional opponent total xG - goals_conceded", "goals"),
        "goalsPreventedPer90": ("90 * (conventional opponent total xG - goals_conceded) / minutes", "goals/90 min"),
    }
    for field, (formula, unit) in keeper_fields.items():
        add("goalkeeper", field, "matchstats", formula, unit, "single eligible goalkeeper; separate sample per contextual metric", "period", ("match", "profile", "report-statistics", "commission"), "atlas/goalkeeper_metrics.py:fixture_goalkeepers", origin="derived", guard="Exactly one positive-minute GK and no uncertain-minute GK; same-match reconciliation. Not post-shot xG or individual responsibility.")
    for field in defense.DIRECT_FIELDS:
        add("defense", field, "matchstats", "sum observed actions; per90 uses only actions paired with positive minutes", "count; count/90 min", "player / detailed appearances", "period", ("analysis", "commission"), "atlas/defense_context.py:build_defense_context", origin="derived")
    for field in defense.CONTEXT_FIELDS:
        add("defense", field + "Per90Estimated", "matchstats", "sum(opponent whole-match value * observed defender minutes / 90) / (covered defender minutes / 90)", "value/90 min (estimated exposure)", "trusted defensive player/sector; sector gates >=270 min and >=3 fixtures", "period", ("analysis", "commission"), "atlas/defense_context.py:_context_output", origin="estimate")
    for field, formula, unit in (
        ("cleanSheetExposurePctEstimated", "100 * minutes in whole matches with zero team concessions / minutes with known team goals", "% (estimated exposure)"),
        ("sameFixtureCount", "count of fixtures with both observed defenders", "matches"),
        ("overlapUpperBoundMinutes", "sum(min(minutes A, minutes B)) in same fixtures", "minutes (upper bound)"),
    ):
        add("defense", field, "matchstats", formula, unit, "observed defender / sector / pair as applicable", "period", ("analysis", "commission"), "atlas/defense_context.py:build_defense_context", origin="estimate", guard="No event timeline; upper bound is not actual overlap and exposure is not player-specific xGA.")
    for field in rotation.METRICS:
        add("rotation", field, "save" if field == "possessionPct" else "appearances" if field in {"goalsFor", "goalsAgainst"} else "matchstats", "mean of known same-field whole-match values; own coveredMatches/groupMatches", "%" if field == "possessionPct" else "value/match", "fixture groups by lineup continuity, venue and opponent context", "period", ("rotation", "commission"), "atlas/rotation_analysis.py:_group_summary", origin="derived", guard="Descriptive groups, minimum comparison sample >=3 games. Same-fixture presence is not causality or exact overlap.")
    for field, formula, unit in (
        ("appearances", "count observed appearance rows", "matches"),
        ("valid_form_games", "count appearances with >=15 minutes OR a recorded goal/assist contribution", "matches"),
        ("minutes", "sum nonnegative recorded appearance minutes", "minutes"),
        ("season_rating", "sum(rating * minutes) / rated minutes across valid form appearances", "rating"),
        ("recent_rating", "same minute-weighted rating, last five valid appearances ordered by fixture", "rating"),
        ("recent_delta", "recent_rating - season_rating", "rating points"),
        ("sample", f"usable >= {MIN_USABLE_GAMES} valid games and {MIN_USABLE_MINUTES} min; reliable >= {RELIABLE_GAMES} and {RELIABLE_MINUTES}", "sample classification"),
        ("moment", "insufficient unless usable; recent_delta >=0.3 rising, <=-0.3 falling, otherwise stable", "classification"),
        ("position_comparisons", "eligible registered-position cohorts; existing minimum sample and peer guards apply", "comparison record"),
        ("function_comparisons", "eligible observed-role cohorts using detailed position samples", "comparison record"),
        ("functional_rival", "eligible same observed role; reliable own and peer minutes/games required", "comparison record"),
    ):
        add("commission-player", field, "matchstats" if field == "function_comparisons" else "appearances", formula, unit, "managed players / observation-backed form and roles", "period", ("commission",), "atlas/commission.py:analyze_players", origin="derived", guard="No formal hierarchy or youth readiness inferred; thresholds are not the detailed-stat sample thresholds.")
    for field, numerator, denominator in (("pass_accuracy_pct", "passes_completed", "passes"),
                                           ("shot_accuracy_pct", "shots_on_target", "shots")):
        add("commission-player", field, "matchstats", f"100 * sum({numerator}) / sum({denominator}); both components required in every detailed appearance", "%", "managed player / complete component coverage across detailed appearances", "period", ("commission",), "atlas/commission.py:_sum_stats", origin="derived", guard="Reuse MatchStats complete-component rate gate. Missing components or zero denominator keep rate unavailable; known zero numerator with positive denominator remains 0%. Recorded count totals remain available independently; no imputation across appearances.")
    team_fields = {"passes_per_match": "passes", "dribbles_completed_per_match": "dribbles_completed",
                   "crosses_attempted_per_match": "crosses_attempted", "through_passes_per_match": "tracker_completed_through_passes_including_lobbed",
                   "shots_per_match": "shots", "npk_xg_per_match": "npk_expected_goals", "tackles_per_match": "tackles", "interceptions_per_match": "interceptions"}
    for field, component in team_fields.items():
        add("commission-team", field, "matchstats", f"mean of available own-team {component} across linked fixtures", "value/match", "managed team / covered detailed fixtures", "period", ("commission",), "atlas/commission.py:analyze_team_identity", origin="derived")
    add("commission-team", "pass_accuracy_pct", "matchstats", "100 * paired sum(passes_completed) / paired sum(passes)", "%", "managed team / fixtures with both inputs", "period", ("commission",), "atlas/commission.py:analyze_team_identity", origin="derived")
    add("commission-team", "possession_share_pct", "save", "mean of saved whole-match possession percentages with independent coverage", "%", "managed completed fixtures with linked save possession", "period", ("commission",), "atlas/commission.py:analyze_team_identity", origin="derived")
    for field in VALUE_KEYS:
        add("attribute", field, "snapshot", "current recorded value; delta = current - initial only with two distinct dated observations", "attribute points", "professional/youth/loan/season scopes; current availability explicit", "development", ("attributes",), "atlas/player_attribute_reports.py:_comparison", origin="observed", guard="No growth-table baseline; no carry-forward as current for departed players. Period filters monthly detail, not current contract or seasonal baseline.")
        if field not in {"overall", "potential"}:
            add("comparison-profile", field, "snapshot", "current player raw_json only; same recorded-attribute validation as the development report", "attribute points", "player at selected snapshot", "snapshot", ("comparison",), "atlas/player_comparison.py:_profile", guard="DAD-06: absent, null or invalid current values stay null; never filled from growthAttributes. Provenance in attributeProvenance.current.")
            add("comparison-growth", field, "growth-reference", "separate recorded growth value; no subtraction, current-value fallback or inferred baseline date", "attribute points (reference)", "player growth row at selected snapshot, baseline date unknown", "snapshot", ("comparison",), "atlas/player_comparison.py:_profile", guard="DAD-06: growthAttributes is not current ability. attributeProvenance.growth separates recorded cutoff from unknown baselineDate.")
    for field, formula, unit in (
        ("averageRating", "arithmetic mean of eligible recorded ratings", "rating"),
        ("minutes", "sum of recorded appearance minutes; null when no minute records", "minutes"),
        ("overallDelta", "current observed GER - previous month's observed GER", "attribute points"),
    ):
        add("monthly", field, "appearances" if field != "overallDelta" else "snapshot", formula, unit, "player / report month", "period", ("temporal",), "atlas/monthly_reports.py:_monthly_player", origin="derived")
    monthly_fields = {field for group in ROLE_FIELDS.values() for field in group} | {
        "npk_goals", "assists", "npk_expected_goals", "expected_assists", "shots", "key_passes", "tackles", "interceptions", "possession_won", "passes"}
    for field in sorted(monthly_fields):
        add("monthly-per90", field, "matchstats", f"90 * precise sum({field}) / detailed minutes; round once at presentation precision", "value/90 min", "player / entire monthly detailed sample", "period", ("temporal",), "atlas/monthly_reports.py:_monthly_player", origin="derived", guard="Field AND minutes must cover every detailed appearance in month. This stricter gate differs from comparison's component intersection.")
    for field, formula, unit in (
        ("pointsLeague", "3 * league wins + league draws, only when league results are all known", "points"),
        ("pointsPct", "100 * (3 * wins + draws) / (3 * known results), including cups", "%"),
        ("goalsFor", "sum managed goals when all results are known", "goals"),
        ("goalsAgainst", "sum opponent goals when all results are known", "goals"),
    ):
        add("monthly-team", field, "fixtures", formula, unit, "completed managed fixtures in month", "period", ("temporal",), "atlas/monthly_reports.py:build_season_report", origin="derived")
    for field in (*match_stats.COUNT_FIELDS, "average_rating"):
        add("season", field, "season", "recorded competition aggregate, not a per-fixture reconstruction", "rating" if field == "average_rating" else "count", "player + competition in selected season snapshot", "snapshot", ("profile", "squad"), "atlas/match_stats.py:detailed_player_season_summary")
    for field, formula in (
        ("medianRating", "median of recorded appearance ratings"),
        ("ratingStdDev", "population standard deviation of recorded appearance ratings"),
        ("ratingAtLeast7", "100 * rated appearances with rating >= 7 / rated appearances"),
        ("ratingAtLeast8", "100 * rated appearances with rating >= 8 / rated appearances"),
        ("ratingAtLeast9", "100 * rated appearances with rating >= 9 / rated appearances"),
        ("ratingBelow65", "100 * rated appearances with rating < 6.5 / rated appearances"),
    ):
        shared = field == "medianRating" or field.startswith("ratingAtLeast")
        add("comparison-regularity", field, "appearances", formula,
            "rating" if field in {"medianRating", "ratingStdDev"} else "%",
            "each player's own filtered appearances", "period",
            ("comparison", "temporal", "report-statistics") if shared else ("comparison",),
            "atlas/report_player_statistics.py:rating_distribution" if shared else "atlas/comparison_metrics.py:regularity",
            origin="derived", guard="One valid rating per fixture (0 < rating <= 10). No ratings means unavailable.")
    for field, formula in (
        ("recent_average_rating", "sum(rating * minutes) / rated minutes across last five eligible player appearances"),
        ("recorded_minutes_last_team_games", "sum(recorded minutes) in last five completed team fixtures; missing is not zero load"),
        ("saved_group", "teamsheet_slot_raw 0..27 starter, 28 bench, 29 reserve; saved XI not actual match usage"),
    ):
        add("preview", field, "appearances" if field != "saved_group" else "snapshot", formula, "rating" if field == "recent_average_rating" else "minutes" if field == "recorded_minutes_last_team_games" else "code", "current squad before selected fixture", "fixture", ("preview", "commission"), "atlas/pre_match_selection.py:selection_evidence", origin="derived")
    add("preview", "suggestedLineup", "appearances", "max legal unique-ID assignment of OVR relative to squad mean + eligible recent form + saved-XI bonus + position fit - rotation workload penalty", "model score / XI", "current squad and eligible formations", "fixture", ("preview", "commission"), "atlas/pre_match_selection.py:_best_assignment", origin="estimate", guard="No measured fitness; missing workload has no advantage. Review remains optional and separate.")
    for field, formula, unit in (
        ("weeklyWage", "contract_states.wage; no estimated fallback", "currency/week"),
        ("annualWage", "weeklyWage * 52", "currency/year"),
        ("signedDate", "raw contract_date parsed as date", "date"),
        ("durationMonths", "contract_states.duration_months", "months"),
        ("expires", "recorded exact date or recorded year only", "date/year"),
        ("remaining", "exact expiry - career date, otherwise approximate year difference", "days/approximate years"),
        ("role", "recorded FC26 player_role in supported codes 1..5", "code"),
        ("signingBonus", "recorded signon_bonus", "currency"),
        ("loans", "recorded parent/loan club, end date and option", "record"),
    ):
        add("contract", field, "snapshot", formula, unit, "player at selected cutoff", "snapshot", ("attributes",), "atlas/player_attribute_reports.py:_contract", origin="derived" if field in {"annualWage", "remaining"} else "observed", guard="Zero, absent and expired are distinct. Duration is not remaining time; role is not an Atlas playing-time promise.")
    for field, formula, unit in (
        ("topScorers", "Rank available exact nonnegative goals descending, then known assists descending, name and integer player ID; at most five players", "ranked player records"),
        ("topAssists", "Rank available exact nonnegative assists descending, then known goals descending, name and integer player ID; at most five players", "ranked player records"),
        ("topRatings", "Rank valid average_rating after weighting disjoint club partitions by rated appearances; ratedAppearances must reach ratingMinimumAppearances", "ranked player records / rating"),
        ("ratingMinimumAppearances", "max(3, round(maximum available player appearances * 0.25)); three when no appearances are available", "rated appearances"),
    ):
        add("competition-leaders", field, "snapshot", formula, unit,
            "player totals from season_stat_states at the exact selected snapshot and competition_object_id",
            "snapshot", ("competition",), "atlas/server_query_competitions.py:_competition", origin="derived",
            guard="Aggregate disjoint represented-club partitions first; no World estimate fallback in this captured consumer. Missing primary counter is ineligible only for its own board; recorded zero remains eligible unless appearances is explicitly zero. Unknown appearances are not zero. Known secondary counters precede missing ones in a primary tie, without replacing missing values. Ratings use ratedAppearances, not unqualified games. This defines observed-data presentation, not complete coverage or an official sporting tie-break.")
    return {"version": VERSION, "coverageMeaning": "definitions_only_not_career_coverage",
            "producerVersions": {"detail": match_stats.DETAILED_MODEL_ID, "season-delta": match_stats.MODEL_ID,
                                 "evidence": evidence.EVIDENCE_VERSION, "goalkeeper": goalkeeper.MODEL_ID,
                                 "defense": defense.MODEL_ID, "rotation": rotation.MODEL_ID,
                                 "commissionMetrics": METRIC_VERSION, "commissionReports": REPORT_VERSION},
            "consumers": {key: dict(zip(("api", "backend", "symbol", "frontend", "presentation"), value)) for key, value in CONSUMERS.items()},
            "sources": deepcopy(SOURCES), "cutoffs": dict(CUTOFFS),
            "indicators": sorted(entries + _model_indicators(), key=lambda row: row["id"])}


def _model_indicators() -> list[dict]:
    from .player_dynamics import MODEL_ID as dynamics_id
    from .player_finance import MODEL_ID as finance_id
    from .financial import MODEL_ID as legacy_id
    from .world_simulation import MODEL_ID as world_id
    from .commercial import MODEL_ID as commercial_id

    definitions = (
        ("dynamics", dynamics_id, "atlas/player_dynamics.py:PlayerDynamicsService", ("squad", "comparison", "commission"),
         ("dynamicOverallExact", "dynamicOverall", "delta", "formScore", "seasonPerformanceScore", "momentumScore", "moraleScore", "fitnessScore"),
         "Versioned position/performance model, damping and seeded state; see breakdown and performanceSource; scores are not measured game fitness/morale.", "model points", "player / stored model snapshot"),
        ("finance", finance_id, "atlas/player_finance.py:PlayerFinanceService", ("squad", "comparison", "attributes"),
         ("market.value", "market.rangeLow", "market.rangeHigh", "market.sellerAsk", "market.sellerFloor", "wage.market", "wage.demandLow", "wage.demandHigh"),
         "Quality anchor * dampened age/potential/position/league/club/reputation/contract factors, rounding and uncertainty; wage uses separate anchors/context. See factors and overridden flag.", "currency (market) / currency per week (wage)", "player / Atlas valuation"),
        ("finance", finance_id, "atlas/player_finance.py:PlayerFinanceService", ("squad", "comparison"),
         ("wage.display", "wage.annualDisplay"),
         "Imported current wage if present, otherwise Atlas market wage; annual = displayed weekly * 52. Read operativeSource, not just displayLabel.", "currency/week or currency/year", "player / observed-or-model display"),
        ("finance", legacy_id, "atlas/financial.py:FinancialService", ("squad",),
         ("market_value.value", "weekly_wage.value"),
         "Versioned EA-transition profile coefficients/thresholds; approximate control model, not a value read from FC26.", "currency / currency per week", "player / legacy control estimate"),
        ("world", world_id, "atlas/world_simulation.py:WorldSimulationService", ("world", "commission"),
         ("items", "topScorers", "topAssists", "topRatings", "ratingMinimumAppearances"), "Table prefers imported FC26 aggregates when present (tableSource=fc_aggregate); otherwise seeded world model. Player rankings aggregate disjoint represented-club partitions within this competition and snapshot; captured rows replace only same-club estimates. representedTeams preserves clubs, counts and source (fc26/atlas_simulation), mixed is explicit, ratings are weighted by rated appearances with a rated-sample gate, and equal ranks use integer player ID. Missing count partitions stay unavailable. Counter boards require their own exact nonnegative primary total and exclude explicitly zero appearances; unknown appearances are not zero, and a missing secondary counter does not block a known primary. Known secondary totals precede missing ones in a primary tie. ratingMinimumAppearances = max(3, round(maximum available appearances * 0.25)), three for empty samples; ratings require this many ratedAppearances. Do not treat model rows as recorded fixtures.", "table / season counts or rating", "world league or player, with source context"),
        ("commercial", commercial_id, "atlas/commercial.py:CommercialService", ("commercial",),
         ("offers", "contracts"), "Model-generated sponsor/supplier bands, seeded offers and accepted local contracts; not imported FC26 income.", "currency and contract records", "Atlas commercial scenario"),
    )
    result = []
    for source, model, reference, consumers, fields, formula, unit, universe in definitions:
        for field in fields:
            field_unit = unit
            if source == "finance":
                field_unit = "currency/year" if "annual" in field else "currency/week" if field.startswith(("wage.", "weekly_wage")) else "currency"
            if source == "world" and field == "ratingMinimumAppearances":
                field_unit = "rated appearances"
            result.append({"id": f"model.{model}.{field}", "family": "model", "field": field, "source": source,
                           "origin": "observed_or_estimate" if field in {"wage.display", "wage.annualDisplay"} else "observed_or_simulation" if source == "world" else SOURCES[source]["origin"],
                           "modelId": model, "formula": formula, "unit": field_unit, "universe": universe, "cutoff": "model",
                           "consumers": ["world"] if source == "world" and field == "ratingMinimumAppearances" else list(consumers), "reference": reference,
                           "guard": "Definition only. Does not generate states, prove accuracy, calibrate model or replace observed sporting totals."})
    return result
