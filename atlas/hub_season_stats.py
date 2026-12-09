"""Import official club totals published by the Hub after a verified match."""

import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path

from .metric_evidence import COMPLETE_EXPORT_STATUSES


COUNTERS = (
    "appearances", "man_of_the_match", "goals", "assists", "yellow_cards",
    "second_yellow_cards", "red_cards", "saves", "goals_conceded", "clean_sheets",
)
FIELDS = (
    "capture_id", "represented_team_id", "player_ea_id", "competition_object_id",
    "competition_name", "average_rating", *COUNTERS,
)
MAX_BYTES = 256 * 1024
CAPTURE_ID = re.compile(r"pmc_[0-9]{8}_[0-9]{6}_[0-9a-f]{8}")
COMPLETE_STATUSES = tuple(sorted(COMPLETE_EXPORT_STATUSES))


def parse_hub_season_stats(data: bytes, capture_id: str, team_id: int) -> list[dict]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid Hub season stats size")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != list(FIELDS):
        raise ValueError("Invalid Hub season stats header")
    result = []
    keys = set()
    for record in reader:
        if None in record or None in record.values() or record["capture_id"] != capture_id:
            raise ValueError("Invalid Hub season stats row")
        player, competition = int(record["player_ea_id"]), int(record["competition_object_id"])
        key = (player, competition)
        if int(record["represented_team_id"]) != team_id or min(key) <= 0 or key in keys:
            raise ValueError("Unexpected team or player/competition in Hub season stats")
        rating = float(record["average_rating"])
        counters = {field: int(record[field]) for field in COUNTERS}
        if (not math.isfinite(rating) or not 0 <= rating <= 10 or counters["appearances"] <= 0
                or not all(0 <= value <= 100_000 for value in counters.values())
                or max(counters["man_of_the_match"], counters["clean_sheets"]) > counters["appearances"]):
            raise ValueError("Invalid Hub season stats counters")
        competition_name = record["competition_name"].strip()
        if len(competition_name) > 200 or any(ord(char) < 32 for char in competition_name):
            raise ValueError("Invalid competition name in Hub season stats")
        keys.add(key)
        result.append({
            "player_ea_id": player, "competition_object_id": competition,
            "competition_name": competition_name or None, "average_rating": rating, **counters,
        })
    if not result:
        raise ValueError("Empty Hub season stats export")
    return result


_CANDIDATES = """SELECT r.capture_id,r.snapshot_id,s.managed_team_ea_id
FROM hub_match_results r JOIN snapshots s ON s.id=r.snapshot_id
JOIN match_stat_exports e ON e.snapshot_id=r.snapshot_id AND e.fixture_id=r.fixture_id
    AND e.pipeline_capture_id=r.capture_id AND e.linkage_method='hub_fixture_verified'
    AND e.linkage_status='linked' AND e.superseded_by_export_id IS NULL
    AND e.export_status IN (?,?)
WHERE NOT EXISTS (
    SELECT 1 FROM snapshots newer WHERE newer.career_id=s.career_id
    AND (newer.import_sequence,newer.id)>(s.import_sequence,s.id)
) AND NOT EXISTS (
    SELECT 1 FROM current_hub_season_stats h
    WHERE h.snapshot_id=r.snapshot_id AND h.capture_id>=r.capture_id
)
ORDER BY r.capture_id DESC"""


def _includes_hub_appearances(conn, snapshot_id: int, capture_id: str, team_id: int, stats: list[dict]) -> bool:
    # GetPlayersStats may still reflect the pre-match totals when the Hub opens.
    # Each known participant must have the appearances that the raw cut lacks.
    confirmed = conn.execute(
        """SELECT p.player_ea_id,f.competition_object_id,COUNT(DISTINCT r.fixture_id) added,
                  COALESCE(old.appearances,0) baseline
           FROM hub_match_results r JOIN fixtures f ON f.id=r.fixture_id
           JOIN match_stat_exports e ON e.snapshot_id=r.snapshot_id AND e.fixture_id=r.fixture_id
                AND e.pipeline_capture_id=r.capture_id AND e.linkage_status='linked'
                AND e.superseded_by_export_id IS NULL AND e.export_status IN (?,?)
           JOIN match_player_detailed_stats p ON p.export_id=e.id AND p.minutes_played>0
                AND CASE p.team_index WHEN 0 THEN e.team0_ea_id ELSE e.team1_ea_id END=?
           LEFT JOIN season_stat_states old ON old.snapshot_id=r.snapshot_id AND old.player_ea_id=p.player_ea_id
                AND old.competition_object_id=f.competition_object_id AND old.represented_team_ea_id=?
           WHERE r.snapshot_id=? AND r.capture_id<=?
           GROUP BY p.player_ea_id,f.competition_object_id,old.appearances""",
        (*COMPLETE_STATUSES, team_id, team_id, snapshot_id, capture_id),
    ).fetchall()
    appearances = {(row["player_ea_id"], row["competition_object_id"]): row["appearances"] for row in stats}
    return bool(confirmed) and all(
        appearances.get((row["player_ea_id"], row["competition_object_id"]), 0) >= row["baseline"] + row["added"]
        for row in confirmed
    )


def import_hub_season_stats(database, match_roots: list[Path]) -> None:
    receipt_roots = [root.parent / "hub-results" for root in match_roots if root.name == "ready"]
    if not any(root.is_dir() for root in receipt_roots):
        return
    with database.connect() as conn:
        candidates = conn.execute(_CANDIDATES, COMPLETE_STATUSES).fetchall()
    for candidate in candidates:
        capture_id = candidate["capture_id"]
        if not CAPTURE_ID.fullmatch(capture_id):
            continue
        for root in receipt_roots:
            try:
                with (root / f"{capture_id}.season.csv").open("rb") as file:
                    data = file.read(MAX_BYTES + 1)
                stats = parse_hub_season_stats(data, capture_id, candidate["managed_team_ea_id"])
            except (OSError, ValueError, csv.Error):
                # Receipts from a previous attempt may arrive before the final stats.
                continue
            with database.transaction() as conn:
                # Revalidate after acquiring the writer guard. A newer snapshot or
                # concurrent import can change eligibility between scan and write.
                if not any(row["capture_id"] == capture_id
                           for row in conn.execute(_CANDIDATES, COMPLETE_STATUSES)):
                    break
                if _includes_hub_appearances(conn, candidate["snapshot_id"], capture_id,
                                            candidate["managed_team_ea_id"], stats):
                    conn.execute("INSERT INTO hub_season_stat_batches VALUES(?,?,?)",
                                 (capture_id, hashlib.sha256(data).hexdigest(), json.dumps(stats)))
                    break
