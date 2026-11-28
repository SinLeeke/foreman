import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bench.complejo_sqlite.harness import ROOT, run_suite


class ComplejoFixture(unittest.TestCase):
    def test_concurrent_evaluations_ignore_candidate_tests_and_report_tracebacks(self):
        with tempfile.TemporaryDirectory() as scratch:
            scratch = Path(scratch)
            children = []
            try:
                for name, source in (("correct", "reference"), ("legacy", "scaffold")):
                    work = scratch / name
                    shutil.copytree(ROOT / source / "durableq", work / "durableq")
                    tests = work / "tests"
                    tests.mkdir()
                    changed_test = tests / "test_public.py"
                    changed_test.write_text("raise RuntimeError('candidate tests were used')\n",
                                            encoding="utf-8")
                    report = scratch / f"{name}.json"
                    process = subprocess.Popen(
                        [sys.executable, "-B", str(ROOT / "evaluate.py"),
                         "--work", str(work), "--output", str(report)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    )
                    children.append((name, process, report, changed_test))
                for name, process, report, changed_test in children:
                    _, error = process.communicate(timeout=55)
                    self.assertEqual(process.returncode, 0 if name == "correct" else 1, error)
                    result = json.loads(report.read_text(encoding="utf-8"))
                    self.assertFalse(result["timed_out"])
                    self.assertEqual(len(result["tests"]), 50)
                    self.assertEqual(result["ok"], name == "correct")
                    if name == "correct":
                        self.assertEqual(result["counts"], {"pass": 50})
                    else:
                        case = next(test for test in result["tests"]
                                    if test["id"].endswith(".test_default_nack_backoff"))
                        self.assertEqual(case["status"], "fail")
                        self.assertIn("AssertionError", case["traceback"])
                    self.assertIn("candidate tests were used", changed_test.read_text(encoding="utf-8"))
                    self.assertEqual(sorted(path.name for path in changed_test.parent.parent.iterdir()),
                                     ["durableq", "tests"])
            finally:
                for _, process, _, _ in children:
                    if process.poll() is None:
                        process.kill()
                    process.communicate(timeout=5)

    def test_timeout_reports_progress_and_removes_staged_project(self):
        with tempfile.TemporaryDirectory() as scratch:
            marker = Path(scratch) / "staged-path"
            source = f"""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

class Timeout(unittest.TestCase):
    def test_a_hang(self):
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        Path({str(marker)!r}).write_text(os.getcwd(), encoding="utf-8")
        time.sleep(60)

    def test_b_never_runs(self):
        raise AssertionError("ran after timeout")
"""
            cases = ["test_timeout.Timeout.test_a_hang", "test_timeout.Timeout.test_b_never_runs"]
            result = run_suite({"__init__.py": b""}, {"test_timeout.py": source.encode()}, cases,
                               timeout=3)
            self.assertTrue(result["timed_out"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["counts"], {"interrupted": 1, "not_run": 1})
            staged = Path(marker.read_text(encoding="utf-8"))
            self.assertFalse(staged.exists())
