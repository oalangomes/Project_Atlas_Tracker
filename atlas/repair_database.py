"""Explicit transaction adapter shared by offline derivative repairs."""
from contextlib import contextmanager, closing
from pathlib import Path
import sqlite3


class RepairDatabase:
    """Reuse one connection so recursive model reads see repaired predecessors."""
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.active = None

    @contextmanager
    def connect(self):
        if self.active is not None:
            yield self.active
            return
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=30)) as conn:
            conn.row_factory = sqlite3.Row
            yield conn

    @contextmanager
    def transaction(self):
        if self.active is None:
            raise RuntimeError('Apply requires an explicit guarded repair transaction.')
        yield self.active
