import json
import time
import uuid

from .models import Job
from .store import Store


def as_job(row):
    if row is None:
        return None
    return Job(row["id"], json.loads(row["payload"]), row["state"],
               row["available_at"], row["token"])


class Queue:
    def __init__(self, path, *, clock=None):
        self.store = Store(path)
        self.clock = clock if clock is not None else lambda: int(time.time())

    def _now(self, now):
        return self.clock() if now is None else now

    def enqueue(self, payload, *, now=None):
        encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        with self.store.transaction() as db:
            return db.execute(
                "INSERT INTO jobs(payload, state, available_at) VALUES (?, 'ready', ?)",
                (encoded, self._now(now)),
            ).lastrowid

    def get(self, job_id):
        with self.store.transaction() as db:
            return as_job(db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())

    def claim(self, *, now=None):
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT id FROM jobs WHERE state = 'ready' AND available_at <= ? "
                "ORDER BY available_at, id LIMIT 1", (self._now(now),)
            ).fetchone()
            if row is None:
                return None
            claimed = db.execute(
                "UPDATE jobs SET state = 'running', token = ? WHERE id = ? RETURNING *",
                (uuid.uuid4().hex, row["id"]),
            ).fetchone()
            return as_job(claimed)

    def ack(self, job_id, token, *, now=None):
        with self.store.transaction() as db:
            return db.execute(
                "UPDATE jobs SET state = 'done', token = NULL "
                "WHERE id = ? AND state = 'running' AND token = ?", (job_id, token)
            ).rowcount == 1

    def nack(self, job_id, token, *, now=None, delay=0):
        with self.store.transaction() as db:
            return db.execute(
                "UPDATE jobs SET state = 'ready', available_at = ?, token = NULL "
                "WHERE id = ? AND state = 'running' AND token = ?",
                (self._now(now) + delay, job_id, token),
            ).rowcount == 1
