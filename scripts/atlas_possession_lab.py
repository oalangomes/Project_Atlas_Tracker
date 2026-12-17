"""Disposable, authority-fenced possession import rehearsal. No runtime entry point."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from uuid import uuid4

from atlas.db import Database, StaleGeneration
from atlas.fc26_possession_extraction import verify_possession_package
from atlas.possession_link import PossessionEvidence, resolve_possession_link
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority


_PREFIX = "atlas-possession-lab-"
_REVISION = "possession-lab-import-v1"
_ANCHOR = ("fixture_id", "snapshot_id", "mxif_sha256", "home_pct", "away_pct")
_LAB_GATES = {
    f"lab_possession_{event.lower()}": f"""CREATE TRIGGER lab_possession_{event.lower()}
                    BEFORE {event} ON fc26_save_possession
                    WHEN atlas_possession_lab_writer() IS NOT 1
                    BEGIN SELECT RAISE(ABORT, 'Possession anchor belongs to the lab importer'); END"""
    for event in ("INSERT", "UPDATE", "DELETE")
}


@dataclass(frozen=True)
class _Candidate:
    package_id: str
    source_sha256: str
    evidence: PossessionEvidence
    mxif_sha256: str
    home_pct: int
    away_pct: int


def _encode(data: dict) -> bytes:
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def _digest(data: dict) -> str:
    return hashlib.sha256(_encode(data)).hexdigest()


def _write_journal(path: Path, data: dict) -> None:
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as file:
            file.write(_encode(data))
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
        if os.name != "nt":
            descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def _read_journal(path: Path) -> dict | None:
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return None


@contextmanager
def create_possession_lab(representation: str, seed):
    """Build fixture seeds and register a private A or H copy in a new temp directory."""
    if representation not in ("A", "H"):
        raise ValueError("Expected storage representation A or H")
    with TemporaryDirectory(prefix=_PREFIX) as directory:
        root = Path(directory).resolve()
        workspace_id = _PREFIX + uuid4().hex
        a_seed = Database(root / "seed-a.sqlite3")
        seed(a_seed)
        a_copy = root / "generation-a.sqlite3"
        copy_database(a_seed.path, a_copy)
        authority = Authority(root)
        generation = authority.initialize(a_copy, workspace_id=workspace_id)
        if representation == "H":
            h_seed = install_database(root / "seed-h.sqlite3")
            seed(h_seed)
            h_copy = root / "generation-h.sqlite3"
            copy_database(h_seed.path, h_copy)
            generation = authority.switch(generation, lambda _: h_copy)
        with authority.database(generation).transaction() as conn:
            # The stock legacy writer cannot bypass the lab gate on another connection.
            for statement in _LAB_GATES.values():
                conn.execute(statement)
        (root / "journal").mkdir()
        _write_journal(root / "storage-authority.json", {"directory": str(root), "workspaceId": workspace_id})
        yield root, workspace_id, generation


def _lab_database(root: Path, workspace_id: str, epoch: int, *, allow_missing_journal=False):
    directory = root.resolve(strict=True)
    if (directory != root or directory.parent != Path(gettempdir()).resolve()
            or not directory.name.startswith(_PREFIX) or not workspace_id.startswith(_PREFIX)):
        raise ValueError("Expected the private temporary possession lab")
    binding = directory / "storage-authority.json"
    if binding.is_symlink() or _read_journal(binding) != {
            "directory": str(directory), "workspaceId": workspace_id}:
        raise ValueError("Expected a binding to this possession lab only")
    authority = Authority.for_workspace(directory, workspace_id)
    if authority is None:
        raise ValueError("Possession lab has no authority binding")
    generation = authority.current()
    if generation.path != directory / f"generation-{generation.format.lower()}.sqlite3":
        raise ValueError("Unexpected possession lab generation")
    if generation.epoch != epoch:
        raise StaleGeneration(f"Expected lab epoch {epoch}, found {generation.epoch}")
    journal = directory / "journal"
    if os.path.lexists(journal) or not allow_missing_journal:
        if journal.resolve(strict=True) != journal or not journal.is_dir():
            raise ValueError("Unexpected possession lab journal")
    return authority.database(generation), journal


def _writer_owner(conn) -> str:
    gates = dict(conn.execute(
        "SELECT name,sql FROM sqlite_schema WHERE type='trigger' AND name IN (?,?,?)", tuple(_LAB_GATES)
    ))
    if gates == _LAB_GATES:
        return "package"
    if not gates:
        return "legacy"
    raise ValueError("Possession lab writer gates are missing or modified")


def transfer_possession_writer(root: Path, workspace_id: str, *, epoch: int, expected: str, target: str) -> str:
    """Atomically change the sole owner of the anchor in a private lab generation."""
    if {expected, target} != {"legacy", "package"}:
        raise ValueError("Expected a transfer between legacy and package ownership")
    db, _ = _lab_database(root, workspace_id, epoch)
    with db.transaction() as conn:
        if _writer_owner(conn) != expected:
            raise ValueError("Unexpected current possession writer")
        if target == "package":
            for statement in _LAB_GATES.values():
                conn.execute(statement)
        else:
            for name in _LAB_GATES:
                conn.execute(f"DROP TRIGGER {name}")
        if _writer_owner(conn) != target:
            raise RuntimeError("Possession writer transfer did not take effect")
    return target


def _candidates(packages) -> list[_Candidate]:
    candidates = {}
    fixture_keys = set()
    for path in packages:
        package = verify_possession_package(path)
        manifest = package.manifest
        if any(manifest[key] is not None for key in ("workspace_id", "career_id", "epoch_id",
                                                     "snapshot_id", "cut", "revision")):
            raise ValueError("The lab expects unbound Phase 2A possession packages")
        home, away = package.records
        match = home["match"]
        evidence = PossessionEvidence(match["date"], match["home_team_id"], match["away_team_id"],
                                      match["home_score"], match["away_score"],
                                      frozenset(home["player_slots"]), frozenset(away["player_slots"]))
        identity = manifest["package_id"]
        candidates[identity] = _Candidate(identity, manifest["source_sha256"], evidence,
                                          home["source_locator"]["block_sha256"], home["value"], away["value"])
        fixture_keys.add((evidence.match_date, evidence.home_id, evidence.away_id))
    if len(fixture_keys) != 1:
        raise ValueError("Supply the complete competing package set for one fixture")
    return sorted(candidates.values(), key=lambda candidate: (candidate.mxif_sha256, candidate.package_id))


def _outcome(scope: dict, status: str, reason: str, **details) -> dict:
    return {"scope": scope, "status": status, "reason": reason, **details}


def _plan(conn, candidates: list[_Candidate], scope: dict) -> dict:
    plans = []
    denied = []
    for candidate in candidates:
        link = resolve_possession_link(conn, candidate.evidence)
        if link is None:
            continue
        snapshot = conn.execute(
            "SELECT career_id, season_index, import_sequence, content_hash FROM snapshots WHERE id=?",
            (link.snapshot_id,),
        ).fetchone()
        if snapshot["career_id"] != scope["career_id"]:
            denied.append(candidate.package_id)
            continue
        evidence = asdict(candidate.evidence)
        evidence["home_players"] = sorted(evidence["home_players"])
        evidence["away_players"] = sorted(evidence["away_players"])
        proof = {"link": asdict(link), "snapshot": dict(snapshot), "evidence": evidence}
        plans.append({
            "package_id": candidate.package_id,
            "source_sha256": candidate.source_sha256,
            "anchor": dict(zip(_ANCHOR, (link.fixture_id, link.snapshot_id, candidate.mxif_sha256,
                                         candidate.home_pct, candidate.away_pct))),
            "proof_source": link.source,
            "proof_revision": _digest(proof),
            "cut": snapshot["import_sequence"],
        })
    if denied:
        return _outcome(scope, "rejected", "career_scope_mismatch", packages=denied)
    if not plans:
        return _outcome(scope, "pending", "no_unique_eligible_link")
    values = {(plan["anchor"]["home_pct"], plan["anchor"]["away_pct"]) for plan in plans}
    if len(values) != 1:
        return _outcome(scope, "conflict", "packages_disagree_on_possession", candidates=plans)
    present = _load_anchor(conn, plans[0]["anchor"]["fixture_id"])
    selected = next((candidate for candidate in plans if candidate["anchor"] == present), plans[0])
    return _outcome(scope, "planned", "eligible_link", selected=selected, candidates=plans)


def _load_anchor(conn, fixture_id: int) -> dict | None:
    row = conn.execute(
        "SELECT fixture_id,snapshot_id,mxif_sha256,home_pct,away_pct FROM fc26_save_possession WHERE fixture_id=?",
        (fixture_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def apply_possession_packages(root: Path, workspace_id: str, *, epoch: int, career_id: int, packages,
                              checkpoint=lambda stage: None) -> dict:
    """Reconcile a closed set of packages for one fixture inside a private lab."""
    if type(career_id) is not int or career_id < 1 or type(epoch) is not int or epoch < 1:
        raise ValueError("Career and epoch must be positive integer Atlas identifiers")
    candidates = _candidates(packages)
    db, journal = _lab_database(root, workspace_id, epoch)
    scope = {"workspace_id": workspace_id, "epoch": epoch, "representation": db.generation.format,
             "career_id": career_id, "domain": "possession", "importer_revision": _REVISION,
             "package_ids": sorted(candidate.package_id for candidate in candidates)}
    key = _digest(scope)
    intent_path = journal / f"{key}.intent.json"
    receipt_path = journal / f"{key}.receipt.json"
    with db.write_guard():
        with db.connect() as conn:
            if _writer_owner(conn) != "package":
                raise ValueError("The legacy writer owns the possession anchor")
            plan = _plan(conn, candidates, scope)
            if plan["status"] != "planned":
                return plan
            anchor = plan["selected"]["anchor"]
            present = _load_anchor(conn, anchor["fixture_id"])
        intent = _read_journal(intent_path)
        receipt = _read_journal(receipt_path)
        # A previously accepted plan cannot silently move to a different cut after a crash.
        if intent is not None and intent != plan:
            return _outcome(scope, "conflict", "intent_proof_changed", prior=intent, current=plan)
        if receipt is not None:
            if (intent is not None and receipt.get("plan") == plan and receipt.get("scope") == scope
                    and receipt.get("status") in ("inserted", "verified_existing_effect") and present == anchor):
                return receipt
            return _outcome(scope, "conflict", "receipt_or_effect_changed")
        if present is not None and present != anchor:
            return _outcome(scope, "conflict", "existing_anchor_differs", expected=anchor, actual=present)
        if intent is None:
            _write_journal(intent_path, plan)
        if present is None:
            with db.transaction() as conn:
                if _plan(conn, candidates, scope) != plan or _load_anchor(conn, anchor["fixture_id"]) is not None:
                    raise RuntimeError("Possession evidence or target changed at commit")
                conn.create_function("atlas_possession_lab_writer", 0, lambda: 1)
                conn.execute("""INSERT INTO fc26_save_possession
                                (fixture_id,snapshot_id,mxif_sha256,home_pct,away_pct)
                                VALUES(:fixture_id,:snapshot_id,:mxif_sha256,:home_pct,:away_pct)""", anchor)
                checkpoint("before_commit")
            checkpoint("after_commit")
            with db.connect() as conn:
                if _load_anchor(conn, anchor["fixture_id"]) != anchor:
                    raise RuntimeError("Committed possession effect could not be verified")
            status, reason = "inserted", "commit_confirmed"
        else:
            status, reason = "verified_existing_effect", "intent_recovered" if intent else "anchor_already_present"
        receipt = _outcome(scope, status, reason, plan=plan,
                           recorded_at=datetime.now(timezone.utc).isoformat())
        _write_journal(receipt_path, receipt)
        return receipt
