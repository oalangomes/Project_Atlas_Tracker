"""Snapshot-bound report selections shared by HTTP and Sports MCP."""
from .monthly_report_api import report_period, validate_report_period


ATTRIBUTE_LANGUAGES = ("pt-BR", "en-GB", "es-ES")


def performance_interval(start, end, *, other_start=None, other_end=None):
    """Merge overlapping inclusive intervals; reject selections with a gap."""
    validate_report_period(start, end)
    if other_start is None and other_end is None:
        return start, end
    if other_start is None or other_end is None:
        raise ValueError("Use both other_start_month and other_end_month.")
    validate_report_period(other_start, other_end)
    if other_start > end or other_end < start:
        raise ValueError("Report intervals must overlap.")
    return min(start, other_start), max(end, other_end)


def select_performance(season, start=None, end=None, *, standalone_month=False):
    """Keep the preceding baseline only for a standalone calendar month."""
    if start is None and end is None and not standalone_month:
        return season
    if start is None or end is None or (standalone_month and start != end):
        raise ValueError("Select a month or an inclusive report interval.")
    validate_report_period(start, end)
    return report_period(season, start, end, compare_previous_month=standalone_month)


def semester_interval(semester_report):
    """Civil semester bounds for a native semester's month and Markdown views."""
    months = semester_report["includedMonths"]
    if not months:
        return None
    year = months[0][:4]
    if months[-1][:4] != year:
        raise ValueError("Report semester contains months from different years.")
    return (year + "-01", year + "-06") if semester_report["semester"] == 1 else (year + "-07", year + "-12")


def snapshot_attributes(conn, career_id, season_index, snapshot_id, *, private_fields=False,
                        scope="professional", search="", month=None, start_month=None, end_month=None):
    """Apply the snapshot profile before renderers, projections and caches receive the report."""
    from .player_attribute_reports import build_attribute_report
    from .save_playstyles_report import attach_save_playstyles

    report = build_attribute_report(conn, career_id, season_index, snapshot_id, include_finance=private_fields,
                                    scope=scope, search=search, month=month, start_month=start_month, end_month=end_month)
    # The live save reader verifies the manager and club, but cannot pin its
    # observation to this snapshot. Recorded snapshot PlayStyles remain intact.
    attach_save_playstyles(report, "", None)
    report["savePlayStyles"]["reason"] = "snapshot_source_unavailable"
    return report
