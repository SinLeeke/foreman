import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from durableq import Job, Queue, Worker


class PublicCompatibility(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "queue.db"
        self.queue = Queue(self.path, clock=lambda: 10)

    def test_empty_and_missing(self):
        self.assertIsNone(self.queue.claim())
        self.assertIsNone(self.queue.get(321))

    def test_enqueue_preserves_payload_and_snapshot(self):
        payload = {"text": "ñ", "values": [None, 0, True]}
        job_id = self.queue.enqueue(payload)
        payload["values"].append(2)
        job = self.queue.get(job_id)
        self.assertIsInstance(job, Job)
        self.assertEqual((job.id, job.payload, job.state, job.available_at, job.token),
                         (job_id, {"text": "ñ", "values": [None, 0, True]}, "ready", 10, None))

    def test_fifo_claim_and_ack_after_reopen(self):
        first = self.queue.enqueue(1)
        self.queue.enqueue(2)
        job = self.queue.claim()
        self.assertEqual((job.id, job.state), (first, "running"))
        reopened = Queue(self.path, clock=lambda: 10)
        self.assertTrue(reopened.ack(first, job.token))
        self.assertEqual(reopened.get(first).state, "done")

    def test_nack_with_explicit_delay(self):
        job_id = self.queue.enqueue("retry")
        token = self.queue.claim().token
        self.assertTrue(self.queue.nack(job_id, token, delay=2))
        self.assertIsNone(self.queue.claim(now=11))
        self.assertEqual(self.queue.claim(now=12).id, job_id)

    def test_worker_handles_one_payload(self):
        job_id = self.queue.enqueue(["arg"])
        received = []
        worker = Worker(self.queue, received.append)
        self.assertEqual(worker.run_once(), job_id)
        self.assertEqual(received, [["arg"]])
        self.assertEqual(self.queue.get(job_id).state, "done")
        self.assertIsNone(worker.run_once())

    def cli(self, *args):
        completed = subprocess.run(
            [sys.executable, "-m", "durableq.cli", "--db", str(self.path), "--now", "10", *args],
            capture_output=True, text=True, timeout=8, check=True,
        )
        self.assertEqual(completed.stderr, "")
        return json.loads(completed.stdout)

    def test_cli_json_round_trip(self):
        job_id = self.cli("enqueue", '{"x": 4}')
        self.assertEqual(self.cli("get", str(job_id)),
                         {"id": job_id, "payload": {"x": 4}, "state": "ready",
                          "available_at": 10, "token": None})
        job = self.cli("claim")
        self.assertTrue(self.cli("ack", str(job_id), job["token"]))
        self.assertIsNone(self.cli("claim"))
