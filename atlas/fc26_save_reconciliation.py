"""Fixture proof and transactional materialization for FC26 save packages."""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import Mapping

from .fc26_save_career_setup import SavedCareerSetup, persist_save_career_setup
from .fc26_save_feed import SavedCareerFeed, persist_save_career_feed
from .fc26_save_match import READER_REVISION
from .fc26_save_observations import SavedMatchPossession
from .fc26_save_participation import persist_save_participation
from .fc26_save_transfer_fees import persist_transfer_fees
from .possession_link import PossessionEvidence, resolve_possession_link


LOGGER = logging.getLogger(__name__)


def link_revision(conn: sqlite3.Connection) -> tuple:
    return (
        tuple(tuple(row) for row in conn.execute(
            "SELECT id,career_id,import_sequence,season_index,managed_team_ea_id FROM snapshots ORDER BY id")),
        tuple(tuple(row) for row in conn.execute(
            "SELECT snapshot_id,fixture_id,capture_id,home_score,away_score FROM hub_match_results ORDER BY snapshot_id,fixture_id")),
        tuple(tuple(row) for row in conn.execute(
            "SELECT id,content_hash,career_id,fixture_id,snapshot_id,linkage_status,export_status,"
            "pipeline_capture_id,team0_ea_id,team1_ea_id,superseded_by_export_id FROM match_stat_exports ORDER BY id")),
    )


def linked_observation(conn: sqlite3.Connection, match: SavedMatchPossession) -> tuple[int, int] | None:
    evidence = PossessionEvidence(match.match_date, match.home_id, match.away_id, match.home_score,
                                  match.away_score, match.home_players, match.away_players)
    link = resolve_possession_link(conn, evidence)
    return (link.fixture_id, link.snapshot_id) if link else None


def persist_linked_save_observations(
    conn: sqlite3.Connection,
    linked: Mapping[SavedMatchPossession, tuple[int, int] | None],
    career_times: Mapping[SavedMatchPossession, int],
) -> set[int]:
    """Apply a complete observation cohort through the existing transaction's logical schema."""
    saved: set[int] = set()
    matches = linked.keys()
    candidates: dict[int, list[tuple[int, SavedMatchPossession]]] = {}
    feeds: dict[int, list[tuple[str, int, int, SavedCareerFeed]]] = {}
    setups: dict[int, list[tuple[int, int, SavedCareerSetup]]] = {}
    def source_order(match: SavedMatchPossession) -> tuple[str, str]:
        negotiations = match.transfer_negotiations
        return match.mxif_sha256, negotiations.save_sha256 if negotiations else ""

    # Distinct saved files can share an MXIF and corroborate the same fee.
    # The first writer of a fee keeps its origin. Order corroborations by
    # their stable source identity, independent of a set or package order.
    for match in sorted(matches, key=source_order):
        candidate = linked[match]
        if candidate:
            fixture_id, snapshot_id = candidate
            candidates.setdefault(fixture_id, []).append((snapshot_id, match))
            if match.transfer_negotiations and persist_transfer_fees(
                conn, snapshot_id, fixture_id, match.match_date, match.transfer_negotiations,
            ):
                saved.add(fixture_id)
    for fixture_id, sources in candidates.items():
        if len({(item.home_pct, item.away_pct) for _, item in sources}) != 1:
            LOGGER.info("FC26 saves disagree on possession for Atlas fixture %s", fixture_id)
            continue
        snapshot_id, match = sources[0]
        inserted = conn.execute(
            """INSERT INTO fc26_save_possession (fixture_id,snapshot_id,mxif_sha256,home_pct,away_pct)
               VALUES (?,?,?,?,?) ON CONFLICT(fixture_id) DO NOTHING""",
            (fixture_id, snapshot_id, match.mxif_sha256, match.home_pct, match.away_pct),
        ).rowcount
        passing = {(item.home_passes, item.away_passes) for _, item in sources}
        player_passing = {item.player_passes for _, item in sources}
        enriched = individual_imported = 0
        # A legacy possession row can only be enriched by the same
        # mxif that supplied it, without replacing historical evidence.
        anchor = conn.execute(
            """SELECT p.mxif_sha256,p.snapshot_id,s.career_id
               FROM fc26_save_possession p JOIN snapshots s ON s.id=p.snapshot_id WHERE p.fixture_id=?""",
            (fixture_id,),
        ).fetchone()
        anchored_sources = [item for _, item in sources if item.mxif_sha256 == anchor["mxif_sha256"]]
        original = next(iter(anchored_sources), None)
        if original is not None and len(passing) == 1:
            home, away = original.home_passes, original.away_passes
            if home or away:
                enriched = conn.execute(
                    """INSERT INTO fc26_save_passes (fixture_id,reader_revision,stats_json)
                       VALUES (?,?,?) ON CONFLICT(fixture_id) DO UPDATE
                       SET stats_json=json_patch(excluded.stats_json,fc26_save_passes.stats_json)
                       WHERE length(json_patch(excluded.stats_json,fc26_save_passes.stats_json))
                             > length(json(fc26_save_passes.stats_json))""",
                    (fixture_id, READER_REVISION, json.dumps({"home": dict(home), "away": dict(away)})),
                ).rowcount
        elif len(passing) > 1:
            LOGGER.info("FC26 saves disagree on passing for Atlas fixture %s", fixture_id)
        if original is not None and original.player_passes and len(player_passing) == 1:
            payload = {p.player_id: {"teamEaId": p.team_id, **dict(p.stats)} for p in original.player_passes}
            individual_imported = conn.execute(
                """INSERT INTO fc26_save_player_passes (fixture_id,reader_revision,stats_json)
                   VALUES (?,?,?) ON CONFLICT(fixture_id) DO UPDATE
                   SET stats_json=json_patch(excluded.stats_json,fc26_save_player_passes.stats_json)
                   WHERE length(json_patch(excluded.stats_json,fc26_save_player_passes.stats_json))
                         > length(json(fc26_save_player_passes.stats_json))""",
                (fixture_id, READER_REVISION, json.dumps(payload)),
            ).rowcount
        elif len(player_passing) > 1:
            LOGGER.info("FC26 saves disagree on individual passing for Atlas fixture %s", fixture_id)
        comparison_imported = 0
        if original is not None and original.comparison_json:
            comparisons = {item.comparison_json for _, item in sources}
            if len(comparisons) == 1:
                comparison_imported = conn.execute(
                    """INSERT INTO fc26_save_passing_comparison (fixture_id,reader_revision,stats_json)
                       VALUES (?,?,?) ON CONFLICT(fixture_id) DO UPDATE
                       SET stats_json=json_patch(excluded.stats_json,fc26_save_passing_comparison.stats_json)
                       WHERE length(json_patch(excluded.stats_json,fc26_save_passing_comparison.stats_json))
                             > length(json(fc26_save_passing_comparison.stats_json))""",
                    (fixture_id, READER_REVISION, original.comparison_json),
                ).rowcount
            else:
                LOGGER.info("FC26 saves disagree on comparable statistics for Atlas fixture %s", fixture_id)
        participation_imported = 0
        states = [item.participation for item in anchored_sources if item.participation is not None]
        if states and len({(state.team_id, state.players) for state in states}) == 1:
            state = min(states, key=lambda candidate: candidate.block_hash)
            participation_imported = persist_save_participation(conn, fixture_id, anchor["snapshot_id"], state)
        if inserted or enriched or individual_imported or comparison_imported or participation_imported:
            saved.add(fixture_id)
        observed_date = conn.execute("SELECT career_date FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()[0]
        for source in anchored_sources:
            if source.match_date > observed_date:
                # A Hub receipt admits fixture facts, not a new career
                # snapshot. Do not backdate tactics or career feed into it.
                continue
            if source.career_feed:
                feeds.setdefault(anchor["career_id"], []).append(
                    (source.match_date, career_times[source], fixture_id, source.career_feed))
            if source.career_setup:
                setups.setdefault(snapshot_id, []).append((career_times[source], fixture_id, source.career_setup))
    for career_id, candidates_for_career in feeds.items():
        newest = max(item[:2] for item in candidates_for_career)
        at_newest = [item for item in candidates_for_career if item[:2] == newest]
        if len({item[3].sha256 for item in at_newest}) != 1:
            LOGGER.info("FC26 saves disagree on career feed for Atlas career %s", career_id)
            continue
        day, mtime, fixture_id, feed = min(at_newest, key=lambda item: item[2])
        if persist_save_career_feed(conn, career_id, fixture_id, day, mtime, feed):
            saved.add(fixture_id)
    for snapshot_id, options in setups.items():
        newest = max(item[0] for item in options)
        latest = {(fixture_id, setup) for mtime, fixture_id, setup in options if mtime == newest}
        if len(latest) != 1:
            LOGGER.info("FC26 saves disagree on career setup for Atlas snapshot %s", snapshot_id)
            continue
        fixture_id, setup = latest.pop()
        if persist_save_career_setup(conn, snapshot_id, fixture_id, newest, setup):
            saved.add(fixture_id)
    return saved
