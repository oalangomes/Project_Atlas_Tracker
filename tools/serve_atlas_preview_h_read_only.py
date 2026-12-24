"""Serve the isolated Preview from the existing H without starting Atlas workers."""

from argparse import ArgumentParser
from contextlib import ExitStack, closing, nullcontext
import os
from pathlib import Path
import sys
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.paths import current_workspace_id, workspace_data_dir
from atlas.reference import ReferenceImporter
from atlas.remote_web import RemoteHandler, RemoteWebServer
from atlas.server import AppState, AtlasHttpServer
from scripts.atlas_cycle9_authority import Authority, FencedHybrid


class ReadOnlyH(FencedHybrid):
    def write_guard(self):
        raise PermissionError("The isolated Preview cannot write to H")


class PreviewHandler(RemoteHandler):
    def do_POST(self):
        self._reject(405, "preview_read_only")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, help="Expected active Atlas workspace ID")
    parser.add_argument("--epoch", type=int, required=True, help="Expected published H epoch")
    args = parser.parse_args()

    workspace = current_workspace_id()
    if workspace != args.workspace:
        raise RuntimeError("The active Atlas workspace differs from the requested Preview workspace")
    authority = Authority.for_workspace(workspace_data_dir(workspace), workspace)
    if authority is None:
        raise RuntimeError("The requested workspace has no published storage authority")
    generation = authority.current()
    if generation.format != "H" or generation.epoch != args.epoch:
        raise RuntimeError("The published storage is outside the requested H generation")
    database = ReadOnlyH(authority, generation)
    with closing(database.connect()) as connection:
        if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
            raise RuntimeError("The Preview connection must be read-only")

    # Reuse the same read-only initialization as the local Preview smoke check.
    with ExitStack() as stack:
        stack.enter_context(patch.object(database, "write_guard", nullcontext))
        for target in (
            "atlas.server_state.initialize_storage",
            "atlas.media.media_originals_dir",
            "atlas.media.media_cache_dir",
            "atlas.media.media_thumbnails_dir",
            "atlas.media.MediaLibrary._start_workers",
            "atlas.media.MediaLibrary._repair_processing_states",
            "atlas.media.MediaLibrary.reconcile_assignments",
            "atlas.media.MediaLibrary.queue_pending_assets",
        ):
            stack.enter_context(patch(target, return_value=None))
        state = AppState(database, SimpleNamespace(thread_running=False), Path(__file__).resolve().parents[1] / "atlas" / "static",
                         Event(), reference=ReferenceImporter(database))

    origin = os.environ["ATLAS_WEB_ORIGINS"]
    with AtlasHttpServer(("127.0.0.1", 0), state) as desktop:
        with RemoteWebServer(8878, desktop, os.environ["ATLAS_WEB_TOKEN"], {origin}) as server:
            server.RequestHandlerClass = PreviewHandler
            print(f"Atlas Preview read-only H origin active on 127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    main()
