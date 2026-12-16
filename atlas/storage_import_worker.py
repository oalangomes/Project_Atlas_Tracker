"""A persistent snapshot importer outside the Atlas HTTP interpreter."""

from contextlib import closing
import logging
from multiprocessing import get_context
from threading import Lock

from .db import StaleGeneration
from .paths import initialize_workspace_context, read_snapshot_root


def _serve(pipe, directory, generation, workspace_id, profile_database, contract):
    from scripts.atlas_cycle6_hybrid import HybridImporter
    from scripts.atlas_cycle9_authority import Authority
    from .manifest import SnapshotContract, SnapshotValidator

    initialize_workspace_context(workspace_id, sync_export_config=False)
    database = Authority(directory).database(generation)
    importer = HybridImporter(database, SnapshotValidator(SnapshotContract(contract)),
                              profile_database=profile_database)
    with closing(pipe):
        while True:
            try:
                root = pipe.recv()
                with database.write_guard():
                    if root != read_snapshot_root():
                        pipe.send(("error", "The configured snapshot folder changed during the scan."))
                        continue
                    results = importer.import_ready_root(root)
                pipe.send(("ok", results))
            except (EOFError, BrokenPipeError):
                return
            except StaleGeneration as error:
                pipe.send(("stale", str(error)))
                return
            except Exception:
                logging.exception("The separate Atlas snapshot importer failed")
                pipe.send(("error", "The separate snapshot importer failed."))


class StorageImportWorker:
    def __init__(self, database, workspace_id, contract):
        self.arguments = (database.registry.directory, database.generation, workspace_id,
                          database.profile_database, contract)
        self.context = get_context("spawn")
        self.lock = Lock()
        self.process = None
        self.pipe = None
        self.closed = False

    def scan(self, root):
        with self.lock:
            if self.closed:
                return []
            if self.process is None or not self.process.is_alive():
                self._close_process()
                parent, child = self.context.Pipe()
                process = self.context.Process(target=_serve, args=(child, *self.arguments),
                                               name="atlas-snapshot-importer", daemon=True)
                try:
                    process.start()
                except BaseException:
                    parent.close()
                    raise
                finally:
                    child.close()
                self.process, self.pipe = process, parent
            try:
                self.pipe.send(root)
                state, result = self.pipe.recv()
            except (EOFError, OSError, BrokenPipeError) as error:
                self._close_process()
                raise RuntimeError("The snapshot worker stopped; the next scan can retry.") from error
            if state == "stale":
                raise StaleGeneration(result)
            if state != "ok":
                raise RuntimeError(result)
            return result

    def _close_process(self):
        if self.process is not None:
            self.pipe.close()
            self.process.join()
            self.process.close()
            self.process = self.pipe = None

    def stop(self):
        with self.lock:
            self.closed = True
            self._close_process()
