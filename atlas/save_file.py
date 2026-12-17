"""Shared acquisition guards for the legacy save scan and the explicit pilot."""
from __future__ import annotations

import os
import time
from pathlib import Path


MAX_SAVE_BYTES = 64 * 1024 * 1024
SAVE_SETTLE_NS = 1_000_000_000
SaveSignature = tuple[int, int, int]


def _signature(stat: os.stat_result) -> SaveSignature:
    return stat.st_size, stat.st_mtime_ns, stat.st_ino


def fc26_save_directory() -> Path | None:
    app_data = os.environ.get("LOCALAPPDATA")
    return Path(app_data) / "EA SPORTS FC 26" / "settings" if app_data else None


def stable_save_signature(path: Path) -> SaveSignature | None:
    before = path.stat()
    if (not path.is_file() or not 0 < before.st_size <= MAX_SAVE_BYTES
            or time.time_ns() - before.st_mtime_ns < SAVE_SETTLE_NS):
        return None
    return _signature(before)


def read_stable_save(path: Path, before: SaveSignature) -> bytes:
    with path.open("rb") as save:
        data = save.read(MAX_SAVE_BYTES + 1)
    after = _signature(path.stat())
    if before != after or len(data) != after[0]:
        raise OSError("Save changed during the read")
    return data


class SaveCohortDeferred(OSError):
    """The watcher must allow the save selection to settle and retry."""
