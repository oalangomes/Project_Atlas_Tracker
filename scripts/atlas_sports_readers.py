"""Bounded projections of the Atlas logical readers for Sports MCP v2."""
from collections import Counter

from atlas import sporting_domain_reads as domain_reads, sporting_match_queries as matches_domain
from atlas.sporting_domain_reads import RATES, identity_for, performance_summary, player_fixture_quality, profile_row
from atlas.sporting_query_facts import QueryError, capped, fact, page, period, snapshot


def career_context(legacy, conn, cut, args, offset, size):
    return domain_reads.career_context(conn, cut, args, offset, size)


def snapshots(legacy, conn, cut, args, offset, size):
    return domain_reads.snapshots(conn, cut, args, offset, size)


def indicator_definitions(legacy, conn, cut, args, offset, size):
    return domain_reads.indicator_definitions(conn, cut, args, offset, size)


def capture_quality(legacy, conn, cut, args, offset, size):
    return domain_reads.capture_quality(conn, cut, args, offset, size)


def coverage_summary(legacy, conn, cut, args, offset, size):
    return domain_reads.coverage_summary(conn, cut, args, offset, size)


def matches(legacy, conn, cut, args, offset, size):
    return matches_domain.matches(conn, cut, args, offset, size)


def match_details(legacy, conn, cut, args, offset, size):
    return matches_domain.match_details(conn, cut, args, offset, size)


def match_statistics(legacy, conn, cut, args, offset, size):
    return matches_domain.match_statistics(conn, cut, args, offset, size)


def search_players(legacy, conn, cut, args, offset, size):
    return domain_reads.search_players(conn, cut, args, offset, size, visible_player=legacy.player)


def comparison_facets(legacy, conn, cut, args, offset, size):
    return domain_reads.comparison_facets(conn, cut, args, offset, size)


def club_summary(legacy, conn, cut, args, offset, size):
    return domain_reads.club_summary(conn, cut, args, offset, size)


def profile(legacy, conn, cut, args, offset, size):
    return domain_reads.player_profile(conn, cut, args, offset, size)


def player_analysis(legacy, conn, cut, args, offset, size):
    return domain_reads.player_analysis(conn, cut, args, offset, size)


def history(legacy, conn, cut, args, offset, size):
    return domain_reads.player_history(conn, cut, args, offset, size)


def performance(legacy, conn, cut, args, offset, size):
    return domain_reads.player_performance(conn, cut, args, offset, size)


def compare_periods(legacy, conn, cut, args, offset, size):
    return domain_reads.compare_player_periods(conn, cut, args, offset, size)


def quality_report(legacy, conn, cut, args, offset, size):
    rows, warnings = legacy._coverage(conn, cut)
    counts = dict(Counter(r["coverage"] for r in rows))
    counts_by_source = {
        key: conn.execute(sql, (cut["id"],)).fetchone()[0] for key, sql in (
            ("player_profiles", "SELECT count(*) FROM player_states WHERE snapshot_id=?"),
            ("roster_registrations", "SELECT count(*) FROM roster_states WHERE snapshot_id=?"),
            ("individual_history_rows", "SELECT count(*) FROM player_match_performances WHERE snapshot_id=?"),
            ("observed_competitions", "SELECT count(*) FROM competition_states WHERE snapshot_id=?"),
        )
    }
    result = fact("coverage", {"matchstats": counts, **counts_by_source}, "sporting.coverage", snapshot(cut),
                  kind="deterministic_calculation", denominator={"completed_managed_fixtures": len(rows)},
                  coverage="partial" if any(k != "complete" for k in counts) else "available")
    return [result], {"managed_fixture_matchstats_coverage": {"completed_managed_fixtures_at_cut": len(rows),
                                                               "fixtures_by_matchstats_state": counts},
                      "eligible_fixtures": len(rows), "states": counts}, warnings


def compare_players(legacy, conn, cut, args, offset, size):
    return domain_reads.compare_players(conn, cut, args, offset, size)


def compare_snapshots(legacy, conn, cut, args, offset, size):
    return domain_reads.compare_snapshots(conn, cut, args, offset, size)


def compare_matches(legacy, conn, cut, args, offset, size):
    return matches_domain.compare_matches(conn, cut, args, offset, size)


def squad(legacy, conn, cut, args, offset, size):
    if args.get("section") in domain_reads.SQUAD_CONTEXT_SECTIONS:
        return domain_reads.squad_context(conn, cut, args, offset, size)
    return domain_reads.squad_registrations(conn, cut, args, offset, size)


def team_performance(legacy, conn, cut, args, offset, size):
    return domain_reads.team_performance(conn, cut, args, offset, size)


def compare_team_periods(legacy, conn, cut, args, offset, size):
    return domain_reads.compare_team_periods(conn, cut, args, offset, size)


def team_trends(legacy, conn, cut, args, offset, size):
    return domain_reads.team_trends(conn, cut, args, offset, size)


def rotation(legacy, conn, cut, args, offset, size):
    return domain_reads.rotation(conn, cut, args, offset, size)


def commission_ratings(legacy, conn, cut, args, offset, size):
    return domain_reads.commission_ratings(conn, cut, args, offset, size)
