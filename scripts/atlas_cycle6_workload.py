"""Inventory retained imports in one read transaction against the operator's database."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3


def inventory(database, *, checkpointed=False):
    def signature():
        stamp = database.stat()
        journals = [entry for suffix in ("-wal", "-journal")
                    if (entry := Path(str(database) + suffix)).exists() and entry.stat().st_size]
        if journals:
            raise ValueError("Checkpointed inspection requires a source without pending WAL or journal bytes")
        return stamp.st_size, stamp.st_mtime_ns

    stamp = signature() if checkpointed else None
    uri = database.as_uri() + ("?mode=ro&immutable=1" if checkpointed else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        cuts = conn.execute("""SELECT id,career_id,season_index,import_sequence,imported_at
            FROM snapshots ORDER BY career_id,id""").fetchall()
        primary, observed = {}, []
        for cut in cuts:
            sid, career, season, sequence, imported = cut
            previous = primary.get(career)
            if previous is None:
                kind = "initial"
            elif sequence < previous["import_sequence"]:
                kind = "historical"
            elif season > previous["season_index"]:
                kind = "season_transition"
            else:
                kind = "incremental"
            if previous is None or sequence > previous["import_sequence"]:
                primary[career] = cut
            observed.append({"id": sid, "career": career, "season": season, "sequence": sequence,
                             "imported_at": imported, "kind": kind})

        predecessors = {}
        for cut in sorted(observed, key=lambda entry: (entry["career"], entry["sequence"], entry["id"])):
            sid, career = cut["id"], cut["career"]
            pred = predecessors.get(career)
            fresh, changed, reused = conn.execute("""SELECT
                count(*) FILTER (WHERE old.ea_player_id IS NULL),
                count(*) FILTER (WHERE old.ea_player_id IS NOT NULL AND p.raw_json IS NOT old.raw_json),
                count(*) FILTER (WHERE old.ea_player_id IS NOT NULL AND p.raw_json IS old.raw_json)
                FROM player_states p LEFT JOIN player_states old
                ON old.snapshot_id=? AND old.ea_player_id=p.ea_player_id WHERE p.snapshot_id=?""", (pred, sid)).fetchone()
            cut.update(previous_chronological=pred, additions=fresh, changed=changed, identical_to_previous=reused)
            predecessors[career] = sid
        events = dict(conn.execute("""SELECT code,count(*) FROM import_events
            WHERE code IN ('duplicate_snapshot','snapshot_imported') GROUP BY code"""))
        db_bytes = conn.execute("PRAGMA page_count").fetchone()[0] * conn.execute("PRAGMA page_size").fetchone()[0]
        bounds = {kind: sum(c["kind"] == kind for c in observed)
                  for kind in ("initial", "historical", "season_transition", "incremental")}
        result = {"observed_at": datetime.now().astimezone().isoformat(), "database_bytes": db_bytes,
                  "classes": bounds, "import_events": events, "cuts": observed}
    if checkpointed and signature() != stamp:
        raise ValueError("Checkpointed source changed during workload inspection")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpointed", action="store_true", help="Inspect a closed file without creating sidecars")
    args = parser.parse_args()
    args.output.write_text(json.dumps(inventory(args.database.resolve(strict=True), checkpointed=args.checkpointed),
                                      indent=2), encoding="utf-8")
