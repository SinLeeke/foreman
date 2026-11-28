import json
import os
import time
import uuid

from .errors import IdempotencyConflict, InvalidArgument
from .models import Job
from .store import Store

MAX_TICK = 2**63 - 1
MAX_ATTEMPTS = 100
DEFAULT_LEASE = 30


def integer(value, name, minimum=0, maximum=MAX_TICK):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InvalidArgument(f"{name} must be an integer in [{minimum}, {maximum}]")
    return value


def lease_length(value):
    return integer(value, "lease_duration", minimum=1)


def label(value, name, *, ascii_only=False):
    if type(value) is not str or not 1 <= len(value) <= 128 or "\x00" in value:
        raise InvalidArgument(f"{name} must contain 1 to 128 characters without NUL")
    try:
        value.encode("ascii" if ascii_only else "utf-8")
    except UnicodeError as exc:
        raise InvalidArgument(f"{name} contains unsupported characters") from exc
    return value


def check_json(value, ancestors):
    kind = type(value)
    if value is None or kind in (bool, int, float, str):
        return
    if kind not in (list, dict) or id(value) in ancestors:
        raise InvalidArgument("payload must be an acyclic JSON value")
    if kind is dict and any(type(key) is not str for key in value):
        raise InvalidArgument("payload object keys must be strings")
    ancestors.add(id(value))
    for item in value.values() if kind is dict else value:
        check_json(item, ancestors)
    ancestors.remove(id(value))


def encode(payload):
    try:
        check_json(payload, set())
        return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                          allow_nan=False)
    except (ValueError, RecursionError) as exc:
        raise InvalidArgument("payload must be a serializable JSON value") from exc


def as_job(row):
    if row is None:
        return None
    data = dict(row)
    data["payload"] = json.loads(data["payload"])
    return Job(**data)


class Queue:
    def __init__(self, path, *, clock=None):
        try:
            filename = os.fspath(path)
        except TypeError as exc:
            raise InvalidArgument("path must name an on-disk database") from exc
        if not isinstance(filename, str) or not filename or filename == ":memory:" or "\x00" in filename:
            raise InvalidArgument("path must name an on-disk database")
        if clock is not None and not callable(clock):
            raise InvalidArgument("clock must be callable")
        self.clock = clock if clock is not None else lambda: int(time.time())
        self.store = Store(filename)

    def _now(self, now):
        return integer(self.clock() if now is None else now, "now")

    def enqueue(self, payload, *, key=None, max_attempts=3, delay=0, now=None):
        encoded = encode(payload)
        if key is not None:
            label(key, "key")
        integer(max_attempts, "max_attempts", 1, MAX_ATTEMPTS)
        available_at = integer(self._now(now) + integer(delay, "delay"), "available_at")
        with self.store.transaction() as db:
            if key is not None:
                existing = db.execute("SELECT id, payload FROM jobs WHERE key = ?", (key,)).fetchone()
                if existing is not None:
                    if existing["payload"] != encoded:
                        raise IdempotencyConflict(f"key already used: {key!r}")
                    return existing["id"]
            return db.execute(
                "INSERT INTO jobs(payload, key, state, available_at, max_attempts) "
                "VALUES (?, ?, 'ready', ?, ?)", (encoded, key, available_at, max_attempts)
            ).lastrowid

    def get(self, job_id):
        integer(job_id, "job_id", 1)
        with self.store.connection() as db:
            return as_job(db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())

    def claim(self, *, lease_duration=DEFAULT_LEASE, now=None):
        lease_length(lease_duration)
        now = self._now(now)
        with self.store.transaction() as db:
            db.execute(
                "UPDATE jobs SET state = CASE WHEN attempts >= max_attempts THEN 'dead' ELSE 'ready' END, "
                "available_at = CASE WHEN attempts >= max_attempts THEN available_at ELSE lease_until END, "
                "token = NULL, lease_until = NULL WHERE state = 'running' AND lease_until <= ?", (now,)
            )
            row = db.execute(
                "SELECT id FROM jobs WHERE state = 'ready' AND available_at <= ? "
                "ORDER BY available_at, id LIMIT 1", (now,)
            ).fetchone()
            if row is None:
                return None
            deadline = integer(now + lease_duration, "lease_until")
            claimed = db.execute(
                "UPDATE jobs SET state = 'running', attempts = attempts + 1, token = ?, "
                "lease_until = ? WHERE id = ? RETURNING *", (uuid.uuid4().hex, deadline, row["id"])
            ).fetchone()
            return as_job(claimed)

    def _finish_lease(self, job_id, token, now, action, value=None):
        integer(job_id, "job_id", 1)
        label(token, "token", ascii_only=True)
        now = self._now(now)
        with self.store.transaction() as db:
            job = db.execute(
                "SELECT attempts, max_attempts, lease_until, available_at FROM jobs "
                "WHERE id = ? AND state = 'running' AND token = ? AND lease_until > ?",
                (job_id, token, now)
            ).fetchone()
            if job is None:
                return False
            if action == "extend":
                deadline = integer(max(job["lease_until"], now + value), "lease_until")
                db.execute("UPDATE jobs SET lease_until = ? WHERE id = ?", (deadline, job_id))
                return True
            available_at = job["available_at"]
            if action == "ack":
                state = "done"
            elif job["attempts"] >= job["max_attempts"]:
                state = "dead"
            else:
                state = "ready"
                delay = value if value is not None else 2 ** min(job["attempts"] - 1, 6)
                available_at = integer(now + delay, "available_at")
            db.execute(
                "UPDATE jobs SET state = ?, available_at = ?, token = NULL, lease_until = NULL WHERE id = ?",
                (state, available_at, job_id)
            )
            return True

    def ack(self, job_id, token, *, now=None):
        return self._finish_lease(job_id, token, now, "ack")

    def nack(self, job_id, token, *, delay=None, now=None):
        if delay is not None:
            integer(delay, "delay")
        return self._finish_lease(job_id, token, now, "nack", delay)

    def extend(self, job_id, token, *, lease_duration, now=None):
        return self._finish_lease(job_id, token, now, "extend", lease_length(lease_duration))

    def cancel(self, job_id):
        integer(job_id, "job_id", 1)
        with self.store.transaction() as db:
            row = db.execute(
                "UPDATE jobs SET state = 'cancelled', token = NULL, lease_until = NULL "
                "WHERE id = ? AND state IN ('ready', 'running', 'cancelled') RETURNING id", (job_id,)
            ).fetchone()
            return row is not None
