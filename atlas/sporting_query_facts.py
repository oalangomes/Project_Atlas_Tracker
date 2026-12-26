"""Common facts and sample bounds for sporting projections."""
from datetime import date
from itertools import islice
from math import isfinite


MAX_SAMPLE = 500


class QueryError(ValueError):
    pass


def require_native_history_cut(conn, cut):
    """A sequence-only native reader needs a cut with compatible dates and IDs."""
    incompatible = conn.execute("""SELECT 1 FROM snapshots WHERE career_id=? AND import_sequence<=?
        AND ((import_sequence,id)>(?,?) OR career_date>?) LIMIT 1""",
        (cut["career_id"], cut["import_sequence"], cut["import_sequence"], cut["id"], cut["career_date"])).fetchone()
    if incompatible:
        raise QueryError("cut_unavailable")


def period(args, cut, prefix="", *, schedule=False):
    first, last = args.get(prefix + "from_date"), args.get(prefix + "through_date", cut["career_date"])
    try:
        for value in (first, last):
            if value is not None and date.fromisoformat(value).isoformat() != value:
                raise ValueError
    except ValueError:
        raise QueryError("invalid_period") from None
    if (not schedule and last > cut["career_date"]) or (first and first > last):
        raise QueryError("invalid_period")
    return first or "", last


def capped(cursor):
    rows = list(islice(cursor, MAX_SAMPLE + 1))
    if len(rows) > MAX_SAMPLE:
        raise QueryError("budget_exceeded")
    return rows


def fact(key, value, metric, source, *, kind="observed", unit=None, coverage="available", denominator=None):
    return {"item_id": str(key), "value": value, "metric_id": metric, "metric_version": 1,
            "value_kind": kind, "unit": unit, "coverage": coverage, "denominator": denominator, "source": source}


def snapshot(cut):
    return {"kind": "snapshot", "snapshot_id": cut["id"], "content_sha256": cut["content_hash"]}


def page(rows, project, size):
    return [project(row) for row in islice(rows, size + 1)]


def numeric(value):
    return value if type(value) in (int, float) and isfinite(value) else None
