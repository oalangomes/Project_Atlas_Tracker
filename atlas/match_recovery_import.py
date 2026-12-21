"""Partial MatchStats recovery after normal MatchStats and verified H save ingestion."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import csv
import io
import json
import logging
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .fc26_recovery_facts import InsufficientEvidence, decode_blocks, extract_blocks, require
from .fc26_save_cohort_import import fc26_proof_revision
from .fc26_save_package import read_save_package
from .fc26_save_reconciliation import linked_observation, persist_linked_save_observations
from .ingestion_journal import digest_journal, encode_journal, write_journal
from .match_recovery import reconstruct
from .match_stats import MATCHSTATS_PLAYER_COLUMNS, MATCHSTATS_TEAM_COLUMNS
from .match_stats_importer import PARTICIPANTS_FILE, SUMMARY_FILE, TEAMS_FILE, insert_matchstats_rows
from .save_cohort_import import commit_cohort, read_cohort_cut
from .save_file import read_stable_save, stable_save_signature

LOGGER = logging.getLogger(__name__)
FORMAT = "atlas_match_recovery_v2"
LEGACY_FORMAT = "atlas_match_recovery_v1"
STATUS = "partial_save_recovery"
PREFIX = "FC26_Recovery_"


def _active(conn, fixture):
    return conn.execute(
        """SELECT id,export_status FROM match_stat_exports WHERE fixture_id=? AND linkage_status='linked'
           AND superseded_by_export_id IS NULL LIMIT 1""", (fixture,)).fetchone()


def _read_archive(path):
    require(path.is_file() and path.resolve() == path.absolute(), "invalid archive location")
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
    require(len(raw) <= 2_000_000, "oversize recovery")
    data = json.loads(raw)
    require(data["complete"] is False, "not a partial archive")
    if data.get("format") in (FORMAT, LEGACY_FORMAT):
        checksum = data["checksum"]
        require(data["status"] == STATUS
                and checksum == digest_journal({k: v for k, v in data.items() if k != "checksum"}), "archive checksum")
        hashes = data["snapshotHashes"]
    else:
        # Legacy archive pairs the initial recovery with a checksum manifest.
        require(path.name == "source_recovery.json", "unknown recovery format")
        metadata = path.parent / "archive_manifest.json"
        require(metadata.stat().st_size <= 131072 and metadata.resolve() == metadata.absolute(), "invalid manifest")
        manifest = json.loads(metadata.read_bytes())
        require(manifest["archive_only"] and not manifest["complete"] and manifest["export_status"] == STATUS
                and any(f["name"] == path.name and f["sha256"] == sha256(raw).hexdigest()
                        for f in manifest["files"]), "legacy archive checksum")
        snapshots = data["validation"]["snapshotHashes"]
        hashes = [snapshots[k][1] for k in sorted(snapshots, key=int)]
    blocks = {k: bytes.fromhex(data["rawBlocksHex"][f"fc26-{k}-v1"]) for k in ("mxif", "mflp", "mham")}
    require(len(hashes) == 2 and re.fullmatch("[0-9a-f]{64}", data["validation"]["sourceSaveSha256"])
            and all(sha256(block).hexdigest() == data["validation"][k + "Sha256"]
                    for k, block in blocks.items()), "source integrity mismatch")
    if data.get("format") == FORMAT and path.name == "source_recovery.json":
        for name, content in _matchstats_csvs(data).items():
            companion = path.parent / name
            require(companion.resolve() == companion.absolute(), "invalid MatchStats CSV location")
            with companion.open("rb") as stream:
                require(stream.read(len(content) + 1) == content, f"MatchStats CSV mismatch: {name}")
    return blocks, data["validation"]["sourceSaveSha256"], (data["fixtureKey"], hashes), data


def recovery_document(payload, match, blocks, source_hash):
    payload = dict(payload)
    validation = {"completeParticipantExport": False, "sourceSaveSha256": source_hash,
                  "mxifSha256": match.mxif_sha256, "mflpSha256": match.participation.block_hash,
                  "mhamSha256": sha256(blocks["mham"]).hexdigest(),
                  "expectedAssistsInferred": sum("expected_assists" in p["inferred_fields"]
                                                 for p in payload["participants"]),
                  "ratingsInferred": sum("game_rating" in p["inferred_fields"] for p in payload["participants"])}
    payload.update(format=FORMAT, status=STATUS, complete=False, validation=validation,
                   rawBlocksHex={f"fc26-{k}-v1": v.hex() for k, v in blocks.items()})
    payload["checksum"] = digest_journal(payload)
    return payload


def _reconstruct_verified(conn, fixture, snapshot, match, blocks):
    anchor = conn.execute("SELECT * FROM fc26_save_possession WHERE fixture_id=?", (fixture,)).fetchone()
    require(anchor and anchor["mxif_sha256"] == match.mxif_sha256 and anchor["snapshot_id"] == snapshot
            and (anchor["home_pct"], anchor["away_pct"]) == (match.home_pct, match.away_pct), "save anchor mismatch")
    return reconstruct(conn, fixture, snapshot, match, blocks)


def _stage_live_export(reader, ready, link, source_hash, blocks):
    match = decode_blocks(blocks)
    with reader.database.connect() as conn:
        conn.execute("BEGIN")
        require(linked_observation(conn, match) == link, "fixture changed before export")
        fixture, snapshot = link
        require(conn.execute("SELECT 1 FROM snapshots WHERE id=? AND career_id=?",
                             (snapshot, reader.career_id)).fetchone(), "career mismatch")
        if _active(conn, fixture):
            return
        stats = _reconstruct_verified(conn, fixture, snapshot, match, blocks)
    payload = recovery_document(stats, match, blocks, source_hash)
    digest = sha256(encode_journal(payload)).hexdigest()
    target = ready / _bundle_name(digest)
    if not target.exists():
        ready.mkdir(parents=True, exist_ok=True)
        _publish_matchstats(target, payload)


def _confirmed_export_rows(reconstructed, exported, columns):
    # Recompute to verify the MatchStats values, then import them from the export.
    # Rebuild supplemental provenance with the destination snapshot IDs.
    fields = (*columns, "inferred_fields")
    def identity(row):
        return row["team_index"], row.get("player_id")
    source = {identity(row): row for row in exported}
    require(len(source) == len(exported) == len(reconstructed), "MatchStats row count mismatch")
    imported = []
    for stats in reconstructed:
        row = source.get(identity(stats))
        require(row is not None and all(key in row and row[key] == stats[key] for key in fields),
                "MatchStats fields disagree with recovery evidence")
        imported.append({**stats, **{key: row[key] for key in fields}})
    return imported


def _store(conn, fixture, snapshot, career, match, blocks, source_hash, expected, archive, path):
    require(linked_observation(conn, match) == (fixture, snapshot), "fixture changed")
    require(not _active(conn, fixture), "already linked")
    # Import only the match evidence from the export. Other save domains belong
    # to the normal save ingest.
    persist_linked_save_observations(conn, {match: (fixture, snapshot)}, {match: 0})
    stats = _reconstruct_verified(conn, fixture, snapshot, match, blocks)
    require(expected == (stats["fixtureKey"], stats["snapshotHashes"]), "wrong career or snapshots")
    payload = recovery_document(stats, match, blocks, source_hash)
    if archive.get("format") == FORMAT:
        require(archive["validation"] == payload["validation"], "MatchStats validation mismatch")
        participants = _confirmed_export_rows(stats["participants"], archive["participants"], MATCHSTATS_PLAYER_COLUMNS)
        teams = _confirmed_export_rows(stats["teams"], archive["teams"], MATCHSTATS_TEAM_COLUMNS)
        payload = archive
    else:
        participants, teams = stats["participants"], stats["teams"]
    content = encode_journal(payload)
    digest = sha256(content).hexdigest()
    export_id = conn.execute(
        """INSERT INTO match_stat_exports(
           external_export_id,content_hash,source_path,career_id,fixture_id,snapshot_id,export_status,linkage_status,
           linkage_method,team0_ea_id,team1_ea_id,participant_rows,team_rows,trigger,validation_json,
           imported_at,raw_summary_json) VALUES(?,?,?,?,?,?,?,'linked','save_mham_mxif_mflp_verified',
           ?,?,?,2,'save_fallback',?,?,?)""",
        (PREFIX + digest, digest, str(path), career, fixture, snapshot, STATUS, match.home_id, match.away_id,
         len(participants), json.dumps(payload["validation"]), datetime.now(timezone.utc).isoformat(),
         content.decode())).lastrowid
    insert_matchstats_rows(conn, export_id, participants, teams,
                           team_ids=(match.home_id, match.away_id))
    return {"export_id": export_id, "fixture_id": fixture, "snapshot_id": snapshot,
            "career_id": career, "content_hash": digest}


def _import_archive(reader, path):
    blocks, source_hash, expected, archive = _read_archive(path)
    db = reader.database
    match = decode_blocks(blocks)
    with db.connect() as conn:
        resolved = linked_observation(conn, match)
        require(resolved, "unproven fixture")
        fixture, snapshot = resolved
        require(conn.execute("SELECT 1 FROM snapshots WHERE id=? AND career_id=?",
                             (snapshot, reader.career_id)).fetchone(), "career mismatch")
        if _active(conn, fixture):
            return None
        cut = read_cohort_cut(conn, reader.career_id)
        revision = fc26_proof_revision(conn)

    def apply(writer):
        return _store(writer, fixture, snapshot, reader.career_id, match,
                      blocks, source_hash, expected, archive, path)

    # The H writer validates the cut again and commits the partial MatchStats
    # with the match evidence and its durable receipt.
    identity = digest_journal(archive)
    receipt = commit_cohort(
        db, reader.journal, workspace=reader.workspace, epoch=db.generation.epoch,
        career_id=reader.career_id, cut=cut, package_ids=[identity], read_owner=reader.read_owner,
        apply_changes=apply, proof_revision=revision, read_proof_revision=fc26_proof_revision)
    return {k: receipt[k] for k in ("export_id", "fixture_id", "snapshot_id", "career_id", "content_hash")}


def _live_sources(reader):
    grouped = defaultdict(list)
    for package_id, item in reader.confirmed_matches.items():
        if item["link"]:
            grouped[tuple(item["link"])].append((package_id, item["source_sha256"]))
    with reader.database.connect() as conn:
        # Live recovery concerns the latest completed match only. A folder
        # full of historic saves must not silently backfill the career.
        latest = conn.execute(
            """SELECT fo.fixture_id FROM fixture_observations fo JOIN snapshots s ON s.id=fo.snapshot_id
               WHERE s.career_id=? AND fo.managed_team_involved=1 AND fo.is_completed=1
               AND s.id=(SELECT id FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC,id DESC LIMIT 1)
               ORDER BY fo.date DESC,fo.time DESC LIMIT 1""", (reader.career_id, reader.career_id)).fetchone()
        if not latest or _active(conn, latest[0]):
            return
    for link, candidates in grouped.items():
        if link[0] != latest[0]:
            continue
        sources = {}
        for package_id, digest in candidates:
            package, match, _, _ = read_save_package(reader.spool / "ready" / package_id)
            if match.participation:
                key = (match.mxif_sha256, match.participation.block_hash)
                name = package.manifest["source_file_name"]
                require(Path(name).name == name and name.startswith("CmMgr"), "invalid save name")
                sources[key] = (reader.root / name, digest)
        if len(sources) != 1:
            continue
        path, digest = next(iter(sources.values()))
        signature = stable_save_signature(path)
        require(signature, "save still settling")
        data = read_stable_save(path, signature)
        require(sha256(data).hexdigest() == digest, "save changed since admission")
        yield link, digest, extract_blocks(data)


_PLAYER_COLUMNS = (*MATCHSTATS_PLAYER_COLUMNS, "inferred_fields")
_TEAM_COLUMNS = (*MATCHSTATS_TEAM_COLUMNS, "inferred_fields")
_SUMMARY_COLUMNS = """
snapshot_id tracker_capture_id trigger matchanalysis_objects tracker_participants direct_id_bindings
set_difference_bindings unresolved_objects participant_rows nonparticipant_objects team_rows raw_value_rows
named_direct_fields named_special_float_fields named_tracker_fields derived_fields exporter_version
output_profile pipeline_capture_id career_fingerprint_candidate status
""".split()


def _csv_bytes(columns, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\r\n")
    writer.writeheader()
    for stats in rows:
        row = {key: stats.get(key) for key in columns}
        row["trigger"] = "save_fallback"
        if "inferred_fields" in row:
            row["inferred_fields"] = "|".join(k for k in stats.get("inferred_fields", []) if k in row)
        if row.get("man_of_the_match") is not None:
            row["man_of_the_match"] = str(bool(row["man_of_the_match"])).lower()
        writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


def _matchstats_csvs(payload):
    return {
        PARTICIPANTS_FILE: _csv_bytes(_PLAYER_COLUMNS, payload["participants"]),
        TEAMS_FILE: _csv_bytes(_TEAM_COLUMNS, payload["teams"]),
        SUMMARY_FILE: _csv_bytes(_SUMMARY_COLUMNS, [{
            "snapshot_id": payload["teams"][0].get("snapshot_id"), "status": STATUS,
            "participant_rows": len(payload["participants"]), "team_rows": len(payload["teams"]),
            "output_profile": "archive_partial_save_recovery",
        }]),
    }


def _bundle_name(digest):
    return f"FC26_MatchStats_{digest}_partial"


def _publish_matchstats(target, payload):
    # The folder becomes visible to the importer only after all files exist.
    # MATCH_READY is reserved for complete captures.
    with TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp) / "export"
        folder.mkdir()
        for name, content in _matchstats_csvs(payload).items():
            (folder / name).write_bytes(content)
        write_journal(folder / "source_recovery.json", payload)
        folder.rename(target)


def _publish(reader, imported):
    with reader.database.connect() as conn:
        rows = conn.execute(
            """SELECT id,content_hash FROM match_stat_exports WHERE career_id=? AND export_status=?
               AND external_export_id GLOB 'FC26_Recovery_*'""", (reader.career_id, STATUS)).fetchall()
        for row in rows:
            target = imported / (PREFIX + row["content_hash"] + ".json")
            folder = imported / _bundle_name(row["content_hash"])
            if not target.exists() or not folder.exists():
                data = conn.execute("SELECT raw_summary_json FROM match_stat_exports WHERE id=?",
                                    (row["id"],)).fetchone()[0]
                require(sha256(data.encode()).hexdigest() == row["content_hash"], "stored recovery checksum")
                imported.mkdir(parents=True, exist_ok=True)
                payload = json.loads(data)
                if not target.exists():
                    write_journal(target, payload)
                if not folder.exists():
                    _publish_matchstats(folder, payload)


def scan_recoveries(reader, root, *, live):
    """Separate archive protocol. Never grant a partial a MATCH_READY marker."""
    linked = []
    base = root.parent / "MatchStats" if root.name.casefold() == "snapshots" else root / "MatchStats"
    ready, imported = base / "ready", base / "imported"
    if live:
        try:
            for link, digest, blocks in _live_sources(reader):
                _stage_live_export(reader, ready, link, digest, blocks)
        except (OSError, InsufficientEvidence, KeyError, TypeError) as exc:
            LOGGER.info("Skipped FC26 match recovery: %s", exc)
    archives = list(ready.glob(PREFIX + "*.json")) + list(ready.glob("FC26_MatchStats_*_partial/source_recovery.json"))
    for path in archives:
        try:
            result = _import_archive(reader, path)
            # Move the entire recovery folder as a unit, preserving all companion files.
            source = path.parent if path.name == "source_recovery.json" else path
            canonical = False
            if result:
                canonical = source.name == _bundle_name(result.pop("content_hash"))
                linked.append(result)
            consumed = imported if canonical and not (imported / source.name).exists() else imported / "replayed"
            consumed.mkdir(parents=True, exist_ok=True)
            target = consumed / source.name
            if target.exists():
                target = consumed / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f_") + source.name)
            source.rename(target)
        except (ValueError, KeyError, OSError, TypeError, IndexError, AttributeError, RecursionError) as exc:
            LOGGER.warning("Deferred recovery %s: %s", path, exc)
    if live or archives:
        _publish(reader, imported)
    return linked
