"""FC26 save cohort reconciliation on the Atlas logical schema."""
from __future__ import annotations

from .fc26_save_package import read_save_package
from .fc26_save_possession import SavePossessionImporter, persist_linked_save_observations
from .ingestion_journal import digest_journal
from .save_cohort_import import commit_cohort


def reconcile_fc26_cohort(writer, decoded, career_id):
    links = {}
    observed_at = {}
    decisions = {}
    linked_fixtures = {}
    for package_id, (manifest, match, mtime) in sorted(decoded.items()):
        link = SavePossessionImporter._linked_observation(writer, match)
        if link is not None:
            linked_career = writer.execute("SELECT career_id FROM snapshots WHERE id=?", (link[1],)).fetchone()[0]
            if linked_career != career_id:
                link = None
        links[match] = link
        observed_at[match] = max(mtime, observed_at.get(match, 0))
        decisions[package_id] = {"source_sha256": manifest["source_sha256"],
                                 "producer_version": manifest["producer_version"],
                                 "extraction_id": manifest["extraction_id"], "link": list(link) if link else None}
        if link:
            linked_fixtures[package_id] = link[0]
    changed = persist_linked_save_observations(writer, links, observed_at)
    for package_id, fixture_id in linked_fixtures.items():
        decisions[package_id]["fixture_changed_in_cohort"] = fixture_id in changed
    return {"changed_fixtures": sorted(changed), "decisions": decisions}


def fc26_proof_revision(conn):
    return digest_journal(SavePossessionImporter._link_revision(conn))


def import_fc26_cohort(db, journal, *, workspace, epoch, career_id, cut, packages,
                       read_owner, checkpoint=lambda _: None, proof_revision=None):
    decoded = {}
    flags = set()
    for path in packages:
        package, match, mtime, selection = read_save_package(path)
        decoded[package.manifest["package_id"]] = (package.manifest, match, mtime)
        flags.add(selection)
    if len(flags) != 1:
        raise ValueError("Expected a nonempty cohort with one comparison selection")
    return commit_cohort(
        db, journal, workspace=workspace, epoch=epoch, career_id=career_id, cut=cut,
        package_ids=decoded.keys(), read_owner=read_owner, checkpoint=checkpoint,
        proof_revision=proof_revision,
        read_proof_revision=fc26_proof_revision if proof_revision is not None else None,
        apply_changes=lambda conn: reconcile_fc26_cohort(conn, decoded, career_id),
    )
