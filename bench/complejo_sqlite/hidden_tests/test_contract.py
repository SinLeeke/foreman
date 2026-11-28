import base64
import json
import math
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

import durableq


MAX_TICK = 2**63 - 1


class Contract(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name).resolve()
        self.path = self.directory / "queue.db"
        self.now = 10
        self.queue = durableq.Queue(self.path, clock=lambda: self.now)

    def cli(self, *args, now=10, details=False):
        flags = ["--details"] if details else []
        return subprocess.run(
            [sys.executable, "-m", "durableq.cli", "--db", str(self.path),
             "--now", str(now), *flags, *args],
            capture_output=True, text=True, timeout=8,
        )

    def cli_result(self, *args, **options):
        result = self.cli(*args, **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        return json.loads(result.stdout)

    def spawn_race(self, operation, path=None, count=4):
        gate = self.directory / "start"
        # Open after the gate so the race also covers first open and migration.
        code = """
import json, sys, time
from pathlib import Path
import durableq
path, gate, marker, operation, index = sys.argv[1:]
Path(marker).touch()
deadline = time.monotonic() + 8
while not Path(gate).exists():
    if time.monotonic() >= deadline:
        raise TimeoutError("start gate")
    time.sleep(0.01)
queue = durableq.Queue(path)
if operation == "claim":
    job = queue.claim(now=10)
    result = None if job is None else [job.id, job.token]
else:
    payload = 1 if operation == "equal" else int(index)
    try:
        result = queue.enqueue(payload, key="race", now=10)
    except durableq.IdempotencyConflict:
        result = "conflict"
print(json.dumps(result))
"""
        children = []
        markers = [self.directory / f"participant-{i}" for i in range(count)]
        try:
            for i, marker in enumerate(markers):
                children.append(subprocess.Popen(
                    [sys.executable, "-c", code, str(path or self.path), str(gate),
                     str(marker), operation, str(i)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                ))
            deadline = time.monotonic() + 8
            while not all(marker.exists() for marker in markers):
                for child in children:
                    if child.poll() is not None:
                        out, err = child.communicate()
                        self.fail(f"child exited before barrier: {out}\n{err}")
                if time.monotonic() >= deadline:
                    self.fail("participants did not reach barrier")
                time.sleep(0.01)
            gate.touch()
            results = []
            deadline = time.monotonic() + 10
            for child in children:
                out, err = child.communicate(timeout=max(0.1, deadline - time.monotonic()))
                self.assertEqual(child.returncode, 0, err)
                results.append(json.loads(out))
            return results
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.communicate(timeout=3)

    def legacy_path(self):
        path = self.directory / "legacy.db"
        fixture = Path(__file__).with_name("legacy-v1.b64").read_bytes()
        path.write_bytes(zlib.decompress(base64.b64decode(fixture)))
        return path

    def test_key_equivalence_survives_reopen_and_ignores_new_options(self):
        job_id = self.queue.enqueue({"b": 1, "a": [None]}, key="κ", max_attempts=2, delay=3)
        reopened = durableq.Queue(self.path)
        self.assertEqual(reopened.enqueue({"a": [None], "b": 1}, key="κ",
                                          max_attempts=10, now=0), job_id)
        job = reopened.get(job_id)
        self.assertEqual((job.key, job.max_attempts, job.available_at), ("κ", 2, 13))

    def test_conflicting_payload_keeps_original(self):
        job_id = self.queue.enqueue([1, 2], key="K")
        before = self.queue.get(job_id)
        with self.assertRaises(durableq.IdempotencyConflict):
            self.queue.enqueue([2, 1], key="K")
        self.assertEqual(self.queue.get(job_id), before)
        self.assertEqual(self.queue.enqueue(None), job_id + 1)

    def test_payload_json_types_affect_idempotency(self):
        self.queue.enqueue(1, key="key")
        for different in (True, 1.0, "1"):
            with self.subTest(payload=different), self.assertRaises(durableq.IdempotencyConflict):
                self.queue.enqueue(different, key="key")

    def test_keys_literal_and_case_sensitive(self):
        ids = {self.queue.enqueue(None, key=key) for key in ("x", "X", " x", " ")}
        self.assertEqual(len(ids), 4)

    def test_omitted_keys_always_create_jobs(self):
        first = self.queue.enqueue(None)
        self.assertGreater(self.queue.enqueue(None, key=None), first)

    def test_done_key_survives_reopen(self):
        job_id = self.queue.enqueue("x", key="done")
        job = self.queue.claim()
        self.assertTrue(self.queue.ack(job_id, job.token))
        reopened = durableq.Queue(self.path)
        self.assertEqual(reopened.enqueue("x", key="done", now=11), job_id)
        self.assertEqual(reopened.get(job_id).state, "done")
        with self.assertRaises(durableq.IdempotencyConflict):
            reopened.enqueue("y", key="done", now=11)

    def test_cancelled_key_cannot_be_reused(self):
        job_id = self.queue.enqueue("x", key="cancelled")
        self.assertTrue(self.queue.cancel(job_id))
        self.assertEqual(self.queue.enqueue("x", key="cancelled"), job_id)
        with self.assertRaises(durableq.IdempotencyConflict):
            self.queue.enqueue("y", key="cancelled")

    def test_dead_key_cannot_be_reused(self):
        job_id = self.queue.enqueue("x", key="dead", max_attempts=1)
        job = self.queue.claim()
        self.assertTrue(self.queue.nack(job_id, job.token))
        self.assertEqual(self.queue.enqueue("x", key="dead"), job_id)
        self.assertEqual(self.queue.get(job_id).state, "dead")

    def test_delay_and_claim_order(self):
        late = self.queue.enqueue("late", delay=5)
        first = self.queue.enqueue("first", delay=2)
        second = self.queue.enqueue("second", delay=2)
        self.assertIsNone(self.queue.claim(now=11))
        self.assertEqual(self.queue.claim(now=12).id, first)
        self.assertEqual(self.queue.claim(now=12).id, second)
        self.assertIsNone(self.queue.claim(now=14))
        self.assertEqual(self.queue.claim(now=15).id, late)

    def test_claim_default_lease_and_attempt_fields(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim()
        self.assertEqual((job.id, job.attempts, job.max_attempts, job.lease_until), (job_id, 1, 3, 40))
        self.assertRegex(job.token, r"^[0-9a-f]{32}$")

    def test_expiration_is_inclusive_on_claim(self):
        job_id = self.queue.enqueue("x")
        claimed = self.queue.claim(lease_duration=3)
        self.assertIsNone(self.queue.claim(now=12))
        reclaimed = self.queue.claim(now=13, lease_duration=2)
        self.assertIsNotNone(reclaimed)
        self.assertEqual((reclaimed.id, reclaimed.attempts, reclaimed.available_at,
                          reclaimed.lease_until), (job_id, 2, 13, 15))
        self.assertNotEqual(claimed.token, reclaimed.token)

    def test_ack_rejected_at_exact_expiration(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim(lease_duration=3)
        self.assertFalse(self.queue.ack(job_id, job.token, now=13))
        self.assertEqual(self.queue.get(job_id), job)

    def test_nack_rejected_at_exact_expiration(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim(lease_duration=3)
        self.assertFalse(self.queue.nack(job_id, job.token, now=13))
        self.assertEqual(self.queue.get(job_id), job)

    def test_extend_rejected_at_exact_expiration(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim(lease_duration=3)
        self.assertFalse(self.queue.extend(job_id, job.token, now=13, lease_duration=99))
        self.assertEqual(self.queue.get(job_id), job)

    def test_stale_ack_after_reclaim(self):
        job_id = self.queue.enqueue("x")
        first = self.queue.claim(lease_duration=2)
        current = self.queue.claim(now=12)
        self.assertFalse(self.queue.ack(job_id, first.token, now=12))
        self.assertEqual(self.queue.get(job_id), current)
        self.assertTrue(self.queue.ack(job_id, current.token, now=13))

    def test_stale_nack_after_reclaim(self):
        job_id = self.queue.enqueue("x")
        first = self.queue.claim(lease_duration=2)
        current = self.queue.claim(now=12)
        self.assertFalse(self.queue.nack(job_id, first.token, now=12))
        self.assertEqual(self.queue.get(job_id), current)

    def test_stale_extend_after_reclaim(self):
        job_id = self.queue.enqueue("x")
        first = self.queue.claim(lease_duration=2)
        current = self.queue.claim(now=12)
        self.assertFalse(self.queue.extend(job_id, first.token, now=12, lease_duration=99))
        self.assertEqual(self.queue.get(job_id), current)

    def test_extend_never_shortens_and_preserves_token(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim(lease_duration=5)
        self.assertTrue(self.queue.extend(job_id, job.token, now=11, lease_duration=1))
        self.assertEqual(self.queue.get(job_id), job)
        self.assertTrue(self.queue.extend(job_id, job.token, now=14, lease_duration=8))
        extended = self.queue.get(job_id)
        self.assertEqual((extended.token, extended.attempts, extended.lease_until), (job.token, 1, 22))
        self.assertTrue(self.queue.ack(job_id, job.token, now=21))

    def test_tokens_do_not_authorize_other_jobs(self):
        first = self.queue.enqueue("a")
        second = self.queue.enqueue("b")
        token = self.queue.claim().token
        other = self.queue.claim()
        self.assertNotEqual(token, other.token)
        self.assertFalse(self.queue.ack(second, token))
        self.assertFalse(self.queue.nack(second, token))
        self.assertFalse(self.queue.extend(second, token, lease_duration=5))
        self.assertEqual(self.queue.get(second), other)

    def test_default_nack_backoff(self):
        job_id = self.queue.enqueue("fail")
        token = self.queue.claim().token
        self.assertTrue(self.queue.nack(job_id, token))
        self.assertEqual(self.queue.get(job_id).available_at, 11)
        self.assertIsNone(self.queue.claim())
        second = self.queue.claim(now=11)
        self.assertTrue(self.queue.nack(job_id, second.token, now=12))
        self.assertEqual(self.queue.get(job_id).available_at, 14)

    def test_backoff_caps_at_64(self):
        job_id = self.queue.enqueue("fail", max_attempts=9)
        tick = 10
        for delay in (1, 2, 4, 8, 16, 32, 64, 64):
            job = self.queue.claim(now=tick)
            self.assertTrue(self.queue.nack(job_id, job.token, now=tick))
            tick += delay
            self.assertEqual(self.queue.get(job_id).available_at, tick)

    def test_last_nack_is_dead_and_clears_lease(self):
        job_id = self.queue.enqueue("x", max_attempts=2)
        first = self.queue.claim()
        self.assertTrue(self.queue.nack(job_id, first.token, delay=0))
        second = self.queue.claim()
        self.assertNotEqual(first.token, second.token)
        self.assertTrue(self.queue.nack(job_id, second.token, delay=9))
        dead = self.queue.get(job_id)
        self.assertEqual((dead.state, dead.attempts, dead.token, dead.lease_until, dead.available_at),
                         ("dead", 2, None, None, 10))
        self.assertFalse(self.queue.cancel(job_id))
        self.assertIsNone(self.queue.claim(now=100))

    def test_last_expiration_is_dead_even_if_claim_returns_none(self):
        job_id = self.queue.enqueue("x", max_attempts=1)
        job = self.queue.claim(lease_duration=3)
        self.assertIsNone(self.queue.claim(now=13))
        dead = durableq.Queue(self.path).get(job_id)
        self.assertEqual((dead.state, dead.attempts, dead.token, dead.lease_until),
                         ("dead", 1, None, None))
        self.assertFalse(self.queue.ack(job_id, job.token, now=13))

    def test_expired_job_joins_order_at_its_deadline(self):
        expired = self.queue.enqueue("old")
        self.queue.claim(lease_duration=4)
        earlier = self.queue.enqueue("earlier", delay=3)
        later = self.queue.enqueue("later", delay=5)
        self.assertEqual([self.queue.claim(now=17).id for _ in range(3)], [earlier, expired, later])

    def test_cancel_ready_is_idempotent(self):
        job_id = self.queue.enqueue("x")
        self.assertTrue(self.queue.cancel(job_id))
        self.assertTrue(durableq.Queue(self.path).cancel(job_id))
        self.assertEqual(self.queue.get(job_id).state, "cancelled")
        self.assertIsNone(self.queue.claim(now=100))

    def test_cancel_running_fences_all_actions(self):
        job_id = self.queue.enqueue("x")
        job = self.queue.claim()
        self.assertTrue(self.queue.cancel(job_id))
        self.assertFalse(self.queue.ack(job_id, job.token))
        self.assertFalse(self.queue.nack(job_id, job.token))
        self.assertFalse(self.queue.extend(job_id, job.token, lease_duration=2))
        cancelled = self.queue.get(job_id)
        self.assertEqual((cancelled.state, cancelled.attempts, cancelled.token, cancelled.lease_until),
                         ("cancelled", 1, None, None))

    def test_cancel_missing_and_done(self):
        self.assertFalse(self.queue.cancel(99))
        job_id = self.queue.enqueue("x")
        job = self.queue.claim()
        self.assertTrue(self.queue.ack(job_id, job.token))
        self.assertFalse(self.queue.cancel(job_id))

    def test_validation_precedes_duplicate_resolution(self):
        job_id = self.queue.enqueue("x", key="same")
        before = self.queue.get(job_id)
        for options in ({"delay": -1}, {"max_attempts": 0}, {"now": True},
                        {"delay": MAX_TICK, "now": 1}):
            with self.subTest(options=options), self.assertRaises(durableq.InvalidArgument):
                self.queue.enqueue("x", key="same", **options)
        self.assertEqual(self.queue.get(job_id), before)
        self.assertEqual(self.queue.enqueue("next"), job_id + 1)

    def test_validation_rejects_non_json_without_inserting(self):
        cycle = []
        cycle.append(cycle)
        for payload in (math.nan, math.inf, {"x": math.inf}, {1: 2}, (1,), cycle):
            with self.assertRaises(durableq.InvalidArgument):
                self.queue.enqueue(payload)
        self.assertEqual(self.queue.enqueue("valid"), 1)

    def test_scalar_limits_and_invalid_types(self):
        for operation in (
            lambda: self.queue.enqueue(None, key=""),
            lambda: self.queue.enqueue(None, key="a" * 129),
            lambda: self.queue.enqueue(None, key="\0"),
            lambda: self.queue.enqueue(None, max_attempts=101),
            lambda: self.queue.get(True),
            lambda: self.queue.cancel(0),
            lambda: self.queue.claim(lease_duration=0),
            lambda: self.queue.claim(lease_duration=1.0),
            lambda: self.queue.claim(now=MAX_TICK + 1),
            lambda: self.queue.nack(1, "wrong", delay=-1),
            lambda: self.queue.extend(1, "wrong", lease_duration=-1),
            lambda: self.queue.ack(1, ""),
        ):
            with self.assertRaises(durableq.InvalidArgument):
                operation()
        self.assertIsNone(self.queue.get(1))

    def test_clock_only_used_when_required(self):
        calls = []

        def clock():
            calls.append(1)
            return 22

        queue = durableq.Queue(self.path, clock=clock)
        job_id = queue.enqueue("x", now=5)
        self.assertEqual(queue.get(job_id).available_at, 5)
        job = queue.claim(lease_duration=1)
        self.assertEqual(job.lease_until, 23)
        self.assertTrue(queue.cancel(job_id))
        self.assertEqual(calls, [1])

    def test_claim_overflow_rolls_back_reaping(self):
        job_id = self.queue.enqueue("expired")
        before = self.queue.claim(lease_duration=1)
        with self.assertRaises(durableq.InvalidArgument):
            self.queue.claim(now=MAX_TICK, lease_duration=1)
        self.assertEqual(self.queue.get(job_id), before)
        self.assertEqual(self.queue.claim(now=11).attempts, 2)

    def test_nack_and_extend_overflow_preserve_active_lease(self):
        job_id = self.queue.enqueue("x", now=MAX_TICK - 1)
        job = self.queue.claim(now=MAX_TICK - 1, lease_duration=1)
        with self.assertRaises(durableq.InvalidArgument):
            self.queue.nack(job_id, job.token, now=MAX_TICK - 1, delay=2)
        with self.assertRaises(durableq.InvalidArgument):
            self.queue.extend(job_id, job.token, now=MAX_TICK - 1, lease_duration=2)
        self.assertEqual(self.queue.get(job_id), job)

    def test_worker_handles_failure_using_default_backoff(self):
        def fail(payload):
            raise RuntimeError(payload)

        job_id = self.queue.enqueue("fail")
        worker = durableq.Worker(self.queue, fail, lease_duration=5)
        self.assertEqual(worker.run_once(), job_id)
        self.assertEqual(self.queue.get(job_id).available_at, 11)
        self.assertIsNone(worker.run_once())

    def test_worker_callback_can_reopen_and_cancel_running_job(self):
        job_id = self.queue.enqueue("cancel from handler")

        def handler(payload):
            reopened = durableq.Queue(self.path)
            self.assertEqual(reopened.get(job_id).lease_until, 12)
            self.assertTrue(reopened.cancel(job_id))

        worker = durableq.Worker(self.queue, handler, lease_duration=2)
        self.assertEqual(worker.run_once(), job_id)
        self.assertEqual(self.queue.get(job_id).state, "cancelled")

    def test_worker_propagates_base_exceptions(self):
        def interrupt(payload):
            raise KeyboardInterrupt

        job_id = self.queue.enqueue("x")
        with self.assertRaises(KeyboardInterrupt):
            durableq.Worker(self.queue, interrupt).run_once()
        self.assertEqual(self.queue.get(job_id).state, "running")

    def test_claim_exclusive_across_processes(self):
        job_id = self.queue.enqueue("only")
        claims = [item for item in self.spawn_race("claim") if item is not None]
        self.assertEqual(claims, [[job_id, self.queue.get(job_id).token]])
        self.assertEqual(self.queue.get(job_id).attempts, 1)

    def test_distinct_processes_claim_distinct_jobs(self):
        ids = {self.queue.enqueue(value) for value in range(4)}
        claims = self.spawn_race("claim")
        self.assertEqual({item[0] for item in claims}, ids)
        self.assertEqual(len({item[1] for item in claims}), 4)

    def test_concurrent_same_key_is_one_insert_even_on_first_open(self):
        new_path = self.directory / "new.db"
        ids = self.spawn_race("equal", path=new_path)
        self.assertEqual(ids, [1, 1, 1, 1])
        reopened = durableq.Queue(new_path)
        self.assertEqual(reopened.get(1).payload, 1)
        self.assertIsNone(reopened.get(2))

    def test_concurrent_conflicting_payload_has_one_winner(self):
        results = self.spawn_race("conflict")
        self.assertCountEqual(results, [1, "conflict", "conflict", "conflict"])
        winner = results.index(1)
        self.assertEqual(self.queue.get(1).payload, winner)
        self.assertIsNone(self.queue.get(2))

    def test_migration_preserves_done_ready_running_and_sequence(self):
        path = self.legacy_path()
        queue = durableq.Queue(path)
        done, recovered, delayed = (queue.get(job_id) for job_id in (1, 2, 3))
        self.assertEqual((done.state, done.payload, done.available_at), ("done", {"old": "done"}, 5))
        self.assertEqual((recovered.state, recovered.payload, recovered.available_at),
                         ("ready", {"old": "running"}, 5))
        self.assertEqual((delayed.state, delayed.payload, delayed.available_at),
                         ("ready", {"old": "delayed"}, 30))
        for job in (done, recovered, delayed):
            self.assertEqual((job.attempts, job.max_attempts, job.key, job.token, job.lease_until),
                             (0, 3, None, None, None))
        claimed = queue.claim(now=10)
        self.assertEqual((claimed.id, claimed.attempts), (2, 1))
        reopened = durableq.Queue(path)
        self.assertEqual(reopened.get(2), claimed)
        self.assertEqual(reopened.enqueue("new", key="new", now=10), 4)

    def test_concurrent_migration_recovers_running_once(self):
        path = self.legacy_path()
        claims = [item for item in self.spawn_race("claim", path=path) if item is not None]
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0][0], 2)
        reopened = durableq.Queue(path)
        self.assertEqual((reopened.get(2).attempts, reopened.get(2).token), (1, claims[0][1]))

    def test_cli_extended_json_and_cross_process_fencing(self):
        job_id = self.cli_result("enqueue", '{"durable":true}', "--key", "cli",
                                 "--max-attempts", "2")
        self.assertEqual(self.cli_result("enqueue", '{"durable":true}', "--key", "cli", now=20), job_id)
        first = self.cli_result("claim", "--lease-duration", "3", details=True)
        self.assertEqual(set(first), {"id", "state", "payload", "available_at", "token",
                                      "key", "attempts", "max_attempts", "lease_until"})
        self.assertEqual((first["key"], first["attempts"], first["max_attempts"], first["lease_until"]),
                         ("cli", 1, 2, 13))
        self.assertFalse(self.cli_result("ack", str(job_id), first["token"], now=13))
        second = self.cli_result("claim", now=13)
        self.assertNotEqual(second["token"], first["token"])
        self.assertTrue(self.cli_result("extend", str(job_id), second["token"],
                                        "--lease-duration", "40", now=13))
        self.assertEqual(self.cli_result("get", str(job_id), details=True)["lease_until"], 53)
        self.assertTrue(self.cli_result("cancel", str(job_id)))
        self.assertFalse(self.cli_result("ack", str(job_id), second["token"], now=14))

    def test_cli_domain_errors_are_json_and_do_not_mutate(self):
        job_id = self.cli_result("enqueue", "1", "--key", "x")
        for args, error in ((("enqueue", "2", "--key", "x"), "IdempotencyConflict"),
                            (("enqueue", "NaN"), "InvalidArgument"),
                            (("claim", "--lease-duration", "0"), "InvalidArgument")):
            result = self.cli(*args)
            self.assertEqual((result.returncode, result.stdout), (2, ""))
            body = json.loads(result.stderr)
            self.assertEqual(set(body), {"error", "message"})
            self.assertEqual(body["error"], error)
        self.assertEqual((self.queue.get(job_id).payload, self.queue.get(job_id).state), (1, "ready"))
        self.assertIsNone(self.queue.get(job_id + 1))
