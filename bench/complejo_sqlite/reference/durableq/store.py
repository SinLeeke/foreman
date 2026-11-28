import sqlite3
from contextlib import closing, contextmanager

from .errors import SchemaError


SCHEMA = """
CREATE TABLE jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL,
    state TEXT NOT NULL,
    available_at INTEGER NOT NULL,
    token TEXT,
    key TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    lease_until INTEGER
)
"""


class Store:
    def __init__(self, path):
        self.path = path
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 2:
                return
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'").fetchone():
                    raise SchemaError("expected an empty database at version 0")
                db.execute(SCHEMA)
            elif version == 1:
                db.execute("ALTER TABLE jobs ADD COLUMN key TEXT")
                db.execute("ALTER TABLE jobs ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
                db.execute("ALTER TABLE jobs ADD COLUMN max_attempts INTEGER NOT NULL DEFAULT 3")
                db.execute("ALTER TABLE jobs ADD COLUMN lease_until INTEGER")
                db.execute("UPDATE jobs SET state = 'ready', token = NULL WHERE state = 'running'")
            else:
                raise SchemaError(f"unsupported schema version {version}")
            db.execute("CREATE UNIQUE INDEX jobs_key ON jobs(key)")
            db.execute("PRAGMA user_version = 2")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            yield db

    @contextmanager
    def transaction(self):
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db
