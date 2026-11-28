import sqlite3
from contextlib import closing, contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL,
    state TEXT NOT NULL,
    available_at INTEGER NOT NULL,
    token TEXT
)
"""


class Store:
    def __init__(self, path):
        self.path = path
        with self.transaction() as db:
            db.execute(SCHEMA)
            db.execute("PRAGMA user_version = 1")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
