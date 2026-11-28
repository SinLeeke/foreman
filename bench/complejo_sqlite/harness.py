"""Run frozen unittest suites in their own staged project and process tree."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import traceback
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GROUPS = {
    "contract": "scaffold/README.md",
    "base": "scaffold/durableq/",
    "reference": "reference/durableq/",
    "public": "scaffold/tests/",
    "hidden": "hidden_tests/",
}


def frozen(*groups):
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    result = {}
    for group in groups:
        prefix = GROUPS[group]
        result[group] = {}
        for relative, digest in manifest["sha256"][group].items():
            path = ROOT / relative
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"frozen file changed: {relative}")
            result[group][relative.removeprefix(prefix) if prefix.endswith("/") else path.name] = data
        if not result[group]:
            raise ValueError(f"empty frozen group: {group}")
    return result, manifest["test_ids"]


def write_json(path, content):
    path = Path(path)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
    ) as temporary:
        staging = Path(temporary.name)
        try:
            json.dump(content, temporary, ensure_ascii=True, indent=2)
            temporary.write("\n")
        except BaseException:
            temporary.close()
            staging.unlink()
            raise
    try:
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def package_files(package):
    package = Path(package)
    if not package.is_dir() or package.is_symlink() or package.is_junction():
        raise ValueError(f"expected a real package directory: {package}")
    files = {}
    for root, directories, names in os.walk(package, onerror=_raise):
        root = Path(root)
        for name in directories + names:
            path = root / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"links are unsupported in the candidate package: {path}")
        if "__pycache__" in directories:
            directories.remove("__pycache__")
        for name in names:
            path = root / name
            if not path.is_file():
                raise ValueError(f"expected an ordinary file: {path}")
            if path.suffix not in (".pyc", ".pyo"):
                files[path.relative_to(package).as_posix()] = path.read_bytes()
    return files


def _raise(error):
    raise error


def materialize(directory, files):
    for relative, data in files.items():
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


class WindowsJob:
    """Attach before allowing the interpreter to import the candidate."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.check = lambda: ctypes.WinError(ctypes.get_last_error())
        functions = {
            "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
            "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
            "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        }
        for name, (arguments, result) in functions.items():
            function = getattr(self.kernel, name)
            function.argtypes, function.restype = arguments, result
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise self.check()

    def attach(self, pid):
        process = self.kernel.OpenProcess(0x0100 | 0x0001, False, pid)
        if not process:
            raise self.check()
        try:
            if not self.kernel.AssignProcessToJobObject(self.handle, process):
                raise self.check()
        finally:
            self.kernel.CloseHandle(process)

    def close(self):
        try:
            self.kernel.TerminateJobObject(self.handle, 1)
        finally:
            self.kernel.CloseHandle(self.handle)


def launch(work, tests, events, output, timeout):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PYTHON")}
    env.update(PYTHONPATH=str(work), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    windows = os.name == "nt"
    job = WindowsJob() if windows else None
    child = None
    timed_out = False
    try:
        with output.open("wb") as log:
            child = subprocess.Popen(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(work),
                 str(tests), str(events)],
                cwd=work, env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=not windows,
            )
            if job is not None:
                job.attach(child.pid)
            child.stdin.write(b"G")
            child.stdin.close()
            try:
                child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
    finally:
        if job is not None:
            job.close()
        elif child is not None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if child is not None:
            child.stdin.close()
            if child.poll() is None:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
            child.wait(timeout=5)
    return child.returncode, timed_out


def summarize(ids, events, exit_code, timed_out, output):
    started = set()
    results = {}
    for event in events:
        if event["kind"] == "start":
            started.add(event["id"])
        else:
            results[event["id"]] = event["result"]
    for test_id in ids:
        if test_id not in results:
            results[test_id] = {"status": "interrupted" if test_id in started else "not_run"}
    counts = dict(Counter(row["status"] for row in results.values()))
    return {
        "ok": exit_code == 0 and not timed_out and set(results) == set(ids)
        and counts == {"pass": len(ids)},
        "exit_code": exit_code,
        "timed_out": timed_out,
        "counts": counts,
        "tests": [{"id": name, **row} for name, row in sorted(results.items())],
        "process_output": output,
    }


def run_suite(package, test_files, ids, *, timeout=45):
    with tempfile.TemporaryDirectory(prefix="durableq-bench-") as scratch:
        root = Path(scratch).resolve()
        work, tests = root / "work", root / "tests"
        work.mkdir()
        materialize(work / "durableq", package)
        materialize(tests, test_files)
        events = root / "events.jsonl"
        output = root / "output.log"
        exit_code, timed_out = launch(work, tests, events, output, timeout)
        records = []
        if events.exists():
            with events.open(encoding="utf-8") as stream:
                for line in stream:
                    if line.endswith("\n"):
                        records.append(json.loads(line))
        with output.open("rb") as stream:
            log = stream.read(16_385)
        process_output = log[:16_384].decode("utf-8", errors="replace")
        if len(log) > 16_384:
            process_output += "\n[process output truncated]"
        return summarize(ids, records, exit_code, timed_out, process_output)


class Recorder(unittest.TestResult):
    def __init__(self, stream):
        super().__init__()
        self.stream = stream

    def emit(self, event):
        print(json.dumps(event), file=self.stream, flush=True)

    def startTest(self, test):
        super().startTest(test)
        self.current = {"status": "pass"}
        self.emit({"kind": "start", "id": test.id()})

    def stopTest(self, test):
        self.report(test, self.current)
        super().stopTest(test)

    def report(self, test, result):
        self.emit({"kind": "result", "id": test.id(), "result": result})

    def problem(self, test, status, error):
        detail = "".join(traceback.format_exception(*error))
        self.report(test, {"status": status, "traceback": detail})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.current = {"status": "fail", "traceback": "".join(traceback.format_exception(*err))}

    def addError(self, test, err):
        super().addError(test, err)
        if isinstance(test, unittest.TestCase):
            self.current = {"status": "error", "traceback": "".join(traceback.format_exception(*err))}
        else:
            self.problem(test, "error", err)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            status = "fail" if issubclass(err[0], test.failureException) else "error"
            trace = self.current.get("traceback", "") + str(subtest) + "\n"
            self.current = {"status": status, "traceback": trace + "".join(traceback.format_exception(*err))}

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        if isinstance(test, unittest.TestCase):
            self.current = {"status": "skip", "reason": reason}
        else:
            self.report(test, {"status": "skip", "reason": reason})

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.current = {"status": "xfail", "traceback": "".join(traceback.format_exception(*err))}

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.current = {"status": "xpass"}


def child_main(work, tests, events):
    if sys.stdin.buffer.read(1) != b"G":
        return 2
    sys.path.insert(0, work)
    with open(events, "w", encoding="utf-8") as stream:
        result = Recorder(stream)
        unittest.defaultTestLoader.discover(tests).run(result)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(child_main(*sys.argv[1:]))
