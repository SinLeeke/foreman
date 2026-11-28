"""Test the runner using synthetic workspaces and process results."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import complejo_runner as runner


class RunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.python = Path(sys.executable)
        self.fixture = self.base / "fixture"
        self.fixture.mkdir()
        for name in ("scaffold", "reference", "hidden_tests"):
            (self.fixture / name).mkdir()
        (self.fixture / "scaffold" / "task.py").write_text("x = 1\n", encoding="utf-8")
        (self.fixture / "scaffold" / ".git").mkdir()
        (self.fixture / "scaffold" / ".git" / "secret").touch()
        (self.fixture / "scaffold" / "README.md").write_text("Implementa la tarea", encoding="utf-8")
        (self.fixture / "reference" / "private.py").touch()
        (self.fixture / "hidden_tests" / "test_private.py").touch()
        (self.fixture / "evaluate.py").touch()
        (self.fixture / "calibrate.py").touch()
        runner.write_json(self.fixture / "manifest.json", {"format": 1, "sha256": {}, "test_ids": {"public": ["atomic"], "hidden": ["hidden"]}})

    def test_export_and_binary_diff_cover_untracked_and_ignored(self):
        manifest, prompt = runner.fixture_info(self.fixture)
        self.assertEqual(prompt, "Implementa la tarea")
        self.assertIn("test_ids", manifest)
        work = self.base / "work"
        runner.fill_works([work], self.fixture / "scaffold")
        for path in (".git", "reference", "hidden_tests"):
            self.assertFalse((work / path).exists())
        (work / ".gitignore").write_text("*.bin\n", encoding="utf-8")
        before = runner.snapshot(work, self.base / "before")
        (work / "new file.bin").write_bytes(b"\0\xff")
        (work / "task.py").unlink()
        after = runner.snapshot(work, self.base / "after")
        self.assertIn("new file.bin", runner.read_json(after / "files.json")["sha256"])
        git = shutil.which("git")
        if git:
            runner.source_diff(before, after, git)
            diff = (after / "full.patch").read_bytes()
            self.assertIn(b"new file.bin", diff)
            self.assertIn(b"GIT binary patch", diff)
            self.assertIn(b"deleted file mode", diff)
        self.assertTrue((before / "source" / "task.py").exists())

    def test_profile_is_identical_between_probe_and_model(self):
        work = self.base / "work"
        work.mkdir()
        other = self.base / "other"
        sandbox = runner.Sandbox("mxc", "codex", self.python, {runner.ROOT, work, other})
        probe, _ = sandbox.probe_command(work, [self.python, "-V"])
        command, env = sandbox.model_command(work, "fake-model", "medium")
        config = lambda args: dict(item.split("=", 1) for key, item in zip(args, args[1:]) if key == "-c")
        settings = config(command)
        self.assertEqual({k: settings[k] for k in config(probe)}, config(probe))
        profile = tomllib.loads("permissions = " + settings["permissions"])["permissions"]["complejo"]
        self.assertEqual(profile["filesystem"][":workspace_roots"], {".": "write"})
        self.assertEqual(profile["filesystem"][other.as_posix()], "deny")
        self.assertEqual(profile["filesystem"][runner.ROOT.as_posix()], "deny")
        self.assertIs(profile["network"]["enabled"], False)
        self.assertEqual(settings["features.view_image"], "false")
        self.assertEqual(settings["features.multi_agent"], "false")
        self.assertEqual(settings["web_search"], '"disabled"')
        self.assertEqual(Path(env["TEMP"]).parent, work)
        self.assertIn("--ignore-user-config", command)
        self.assertNotIn("--sandbox", command)
        with self.assertRaises(ValueError):
            runner.profile_args("unelevated", [], [], [], {})
        with patch.dict(os.environ, {"CODEX_APP_TEST": "test", "CODEX_THREAD_ID": "test", "CODEX_HOME": "normal"}):
            child = runner.child_env(work, self.python)
            self.assertNotIn("CODEX_APP_TEST", child)
            self.assertNotIn("CODEX_THREAD_ID", child)
            self.assertEqual(child["CODEX_HOME"], "normal")

    def test_preflight_requires_both_languages_and_host_nonce(self):
        work, report = self.base / "work", self.base / "report"
        work.mkdir()
        report.mkdir()
        paths = {label: self.base / (label + ".txt")
                 for label in ("hidden_tests", "evaluator", "other_work", "sessions")}
        sandbox = runner.Sandbox("mxc", "codex", self.python, set())

        def fake_process(command, cwd, env, prefix, timeout):
            proof = runner.read_json(report / "host-canaries.json")
            for label, entry in proof.items():
                self.assertEqual(runner.hashlib.sha256(Path(entry["path"]).read_bytes()).hexdigest(),
                                 entry["sha256"])
            own = Path(proof["own"]["path"]).parent
            (own / (prefix.name + "-write.txt")).write_text(prefix.name, encoding="utf-8")
            denial = "\n".join(f"{label} DENIED PermissionError" for label in paths)
            if prefix.name == "python":
                denial = denial.replace("sessions DENIED PermissionError", "sessions READABLE")
            prefix.with_suffix(".stdout").write_text("own READABLE\nown NONCE_OK\n" + denial, encoding="utf-8")
            return {"status": "ok"}

        with patch.object(runner, "run_process", side_effect=fake_process):
            self.assertFalse(runner.preflight(sandbox, work, paths, report))
        checks = runner.read_json(report / "preflight.json")["checks"]
        self.assertTrue(checks["powershell"]["pass"])
        self.assertEqual(checks["python"]["readable_protected"], ["sessions"])

    def test_quota_stop_and_resume_runs_only_pending_phases(self):
        run, work = self.base / "run", self.base / "work"
        run.mkdir()
        work.mkdir()
        plan = {"order": runner.ARMS[:1], "repair": True, "external": str(self.base)}
        sandbox = runner.Sandbox("mxc", "codex", self.python, set())
        manifest, prompt = runner.fixture_info(self.fixture)
        enough = {"5h": {"queda": 20}, "semana": {"queda": 15}}
        low = {"5h": {"queda": 20}, "semana": {"queda": 14}}

        def fake_phase(sandbox, fixture, external, work, phase, spec, task, timeout, quota_before, manifest, limits):
            phase.mkdir()
            failure = {"ok": False, "exit_code": 1, "timed_out": False,
                       "counts": {"fail": 1, "pass": 1}, "tests": [
                           {"id": "atomic", "status": "fail", "traceback": "Garantiza atomicidad."},
                           {"id": "hidden", "status": "pass", "traceback": "secret"}]}
            result = {"process": {"status": "ok"}, "quota_after": enough,
                      "feedback": runner.publishable_feedback(failure, manifest) if timeout == 900 else []}
            runner.write_json(phase / "result.json", result)
            return result

        with patch.object(runner, "quota_state", side_effect=[enough, low, enough]), \
                patch.object(runner, "run_phase", side_effect=fake_phase) as attempt, patch.object(runner, "emit"):
            report = run / "gate-1"
            report.mkdir()
            self.assertEqual(runner.run_experiment(run, plan, [work], sandbox, self.fixture, manifest, prompt, report), 3)
            self.assertEqual(runner.read_json(report / "stop.json")["window"], "semana")
            first = run / plan["order"][0][0] / "first" / "result.json"
            frozen = first.read_bytes()
            self.assertEqual(attempt.call_count, 1)
            report = run / "gate-2"
            report.mkdir()
            self.assertEqual(runner.run_experiment(run, plan, [work], sandbox, self.fixture, manifest, prompt, report), 0)
            self.assertEqual(attempt.call_count, 2)
            self.assertEqual(attempt.call_args.args[7], 300)
            self.assertIn("Garantiza atomicidad.", attempt.call_args.args[6])
            self.assertNotIn("secret", attempt.call_args.args[6])
            self.assertEqual(first.read_bytes(), frozen)
            self.assertEqual(runner.run_experiment(run, plan, [work], sandbox, self.fixture, manifest, prompt, report), 0)
            self.assertEqual(attempt.call_count, 2)

    def test_real_evaluator_schema_validates_all_results(self):
        manifest, _ = runner.fixture_info(self.fixture)
        result = {"ok": True, "exit_code": 0, "timed_out": False,
                  "counts": {"pass": 2}, "tests": [
                      {"id": "atomic", "status": "pass"},
                      {"id": "hidden", "status": "pass"}]}
        self.assertEqual(runner.publishable_feedback(result, manifest), [])
        result["tests"].pop()
        with self.assertRaises(ValueError):
            runner.publishable_feedback(result, manifest)

    def test_frozen_manifest_and_evaluator_failure_trigger_feedback(self):
        manifest, prompt = runner.fixture_info(runner.FIXTURE)
        self.assertTrue(prompt.strip())
        ids = manifest["test_ids"]["public"] + manifest["test_ids"]["hidden"]
        tests = [{"id": name, "status": "pass"} for name in ids]
        tests[-1] = {"id": ids[-1], "status": "error", "traceback": "Traceback: own failure"}
        result = {"ok": False, "exit_code": 1, "timed_out": False,
                  "counts": {"pass": len(ids) - 1, "error": 1}, "tests": tests}
        self.assertEqual(runner.publishable_feedback(result, manifest),
                         [ids[-1] + "\nTraceback: own failure"])

    def test_pilot_arguments_and_invalid_values(self):
        args = runner.parse_args(["--run", "--repair", "--arms", "terra-medium", "sol-medium",
                                  "--first-timeout", "600", "--repair-timeout", "180",
                                  "--min-short-percent", "3"])
        plan = runner.make_plan(args, self.base, {"python": "test"})
        runner.write_json(self.base / "plan.json", plan)
        saved = runner.read_json(self.base / "plan.json")
        self.assertEqual({arm[0] for arm in saved["order"]}, {"terra-medium", "sol-medium"})
        self.assertEqual((saved["first_timeout"], saved["repair_timeout"], saved["min_short_percent"]),
                         (600, 180, 3))
        defaults = runner.make_plan(runner.parse_args([]), self.base, {})
        self.assertEqual((defaults["first_timeout"], defaults["repair_timeout"], defaults["min_short_percent"]),
                         (900, 300, 20))
        self.assertEqual(args.arms, ["terra-medium", "sol-medium"])
        self.assertEqual((args.first_timeout, args.repair_timeout, args.min_short_percent), (600, 180, 3))
        for invalid in (["--arms", "missing"], ["--arms", "terra-medium", "terra-medium"],
                        ["--first-timeout", "0"], ["--repair-timeout", "-1"],
                        ["--min-short-percent", "101"], ["--min-short-percent", "-1"],
                        ["--resume", "a" * 32, "--min-short-percent", "3"]):
            with self.subTest(invalid=invalid), self.assertRaises(SystemExit):
                runner.parse_args(invalid)
        self.assertIsNone(runner.stop_reason({"5h": {"queda": 3}, "semana": {"queda": 15}}, 3))
        self.assertEqual(runner.stop_reason({"5h": {"queda": 3}, "semana": {"queda": 14}}, 3)["window"], "semana")

    def test_timeout_persists_partial_streams_and_exclusive_state(self):
        prefix = self.base / "timeout"
        result = runner.run_process(
            [str(self.python), "-u", "-c", "import time; print('started'); time.sleep(20)"],
            self.base, dict(os.environ), prefix, 1,
        )
        self.assertEqual(result["status"], "timeout")
        self.assertIn("started", prefix.with_suffix(".stdout").read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            runner.write_json(prefix.with_suffix(".json"), {"status": "other"})
        self.assertEqual(runner.read_json(prefix.with_suffix(".json"))["status"], "timeout")

    def test_failed_gate_never_opens_fixture_or_launches_model(self):
        with patch.object(runner, "RESULTS", self.base / "results"), \
                patch.object(runner, "codex_exe", return_value="codex"), \
                patch.object(runner, "run_process") as process, \
                patch.object(runner, "isolation_gate", return_value=None), \
                patch.object(runner, "fixture_info") as inspect, \
                patch.object(runner, "run_experiment") as launch, patch.object(runner, "emit"):

            def fake_version(command, cwd, env, prefix, timeout):
                prefix.with_suffix(".stdout").write_text("codex-cli test", encoding="utf-8")
                return {"status": "ok"}

            process.side_effect = fake_version
            self.assertEqual(runner.main(["--run", "--temp-root", str(self.base)]), 2)
            inspect.assert_not_called()
            launch.assert_not_called()
            self.assertEqual(process.call_args.args[0], ["codex", "--version"])


if __name__ == "__main__":
    unittest.main()
