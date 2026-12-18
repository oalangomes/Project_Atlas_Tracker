"""Storage V2 writer ownership for FC26 cohort resources."""
from __future__ import annotations

from .db import StaleGeneration
from .fc26_save_transfer_fees import EVENT_TYPE, SOURCE
from .save_cohort_import import RECEIPTS, initialize_cohort_witness


RESOURCES = (
    "fc26_save_possession", "fc26_save_passes", "fc26_save_player_passes",
    "fc26_save_passing_comparison", "fc26_save_participation", "fc26_save_career_feed",
    "fc26_save_career_setup", "transfer_market_events",
)


def _fee_condition(event):
    return " OR ".join(f"({row}.source='{SOURCE}' AND {row}.event_type='{EVENT_TYPE}')"
                       for row in {"INSERT": ("NEW",), "UPDATE": ("OLD", "NEW"), "DELETE": ("OLD",)}[event])


def _gate(table, event):
    name = f"lab_save_cohort_{table}_{event.lower()}"
    condition = f"({_fee_condition(event)}) AND " if table == "transfer_market_events" else ""
    return name, (f"CREATE TRIGGER {name} BEFORE {event} ON {table} "
                  f"WHEN {condition}atlas_save_cohort_writer() IS NOT 1 "
                  f"BEGIN SELECT RAISE(ABORT, 'Save cohort belongs to the package importer'); END")


_GATES = dict(_gate(table, event) for table in (*RESOURCES, RECEIPTS)
              for event in ("INSERT", "UPDATE", "DELETE"))


def read_save_writer(conn):
    gates = dict(conn.execute("SELECT name,sql FROM sqlite_schema WHERE type='trigger' "
                              "AND name GLOB 'lab_save_cohort_*'"))
    if gates == _GATES:
        return "package"
    if not gates:
        return "unadmitted"
    raise ValueError("The save cohort writer gates are incomplete or modified")


def admit_save_writer(db, *, checkpoint=lambda _: None):
    """Install package-only gates atomically on an explicitly selected H."""
    if db.generation.format != "H":
        raise StaleGeneration("Save writer admission requires Storage V2 H")
    with db.transaction() as conn:
        if read_save_writer(conn) == "package":
            return
        initialize_cohort_witness(conn)
        for ddl in _GATES.values():
            conn.execute(ddl)
        if read_save_writer(conn) != "package":
            raise RuntimeError("Save cohort writer admission did not take effect")
        checkpoint("before_admission_commit")
