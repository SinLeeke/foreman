"""Runner ciego de Foreman. Por defecto solo verifica aislamiento, sin abrir el fixture."""
import argparse
import collections
import contextlib
import hashlib
import json
import os
from pathlib import Path
import queue
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "bench" / "resultados" / "complejo"
FIXTURE = ROOT / "bench" / "complejo_sqlite"
sys.path.insert(0, str(ROOT / "core" / "foreman"))
import cuota
import registro

ARMS = (("terra-medium", "gpt-6.1-terra", "medium"),
        ("sol-medium", "gpt-6.2-sol", "medium"),
        ("sol-xhigh", "gpt-6.2-sol", "xhigh"))
PROFILE = "complejo"
FEATURES_OFF = (
    "apps", "plugins", "remote_plugin", "browser_use", "browser_use_external",
    "computer_use", "in_app_browser", "in_app_local_automation", "multi_agent",
    "multi_agent_v2", "view_image", "image_generation", "artifact", "hooks",
    "skill_search", "skill_mcp_dependency_install", "goals", "memories",
    "request_permissions_tool", "shell_snapshot", "shell_snapshot_v2",
)
RUNTIME_KEYS = {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE"}


def write_json(path, data):
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            temporary.rename(path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def emit(status, **details):
    print(json.dumps({"status": status, **details}), flush=True)


def codex_exe():
    npm = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@openai" / "codex"
    native = sorted(npm.glob("node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"))
    found = next(iter(native), None) or shutil.which("codex.exe")
    if not found:
        raise ValueError("No se encontró el ejecutable nativo codex.exe")
    return str(Path(found).resolve())


def codex_homes():
    normal = (Path.home() / ".codex").resolve()
    return {normal, Path(os.environ.get("CODEX_HOME") or normal).resolve()}


def child_env(work, python):
    env = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith(("CODEX_APP_", "CODEX_MCP_", "CODEX_SAGE_", "GIT_",
                                       "PYTHON", "MCP_"))
        and key.upper() not in {
            "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_TOOL_CALL_ID", "CODEX_TECTONIC_PATH",
            "CODEX_SANDBOX_NETWORK_DISABLED", "CODEX_SANDBOX", "CODEX_CI",
            "CODEX_APPLY_PATCH_PRESERVE_LINE_ENDINGS", "CODEX_VERSION", "CODEX_INTERNAL_ORIGINATOR_OVERRIDE",
        }
    }
    temp = work / ".bench-tmp"
    temp.mkdir(exist_ok=True)
    if temp.is_symlink() or temp.is_junction():
        raise ValueError(f"Directorio temporal inseguro: {temp}")
    env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    return env


def profile_args(backend, denied, readable, runtime, shell_env):
    if backend not in {"mxc", "elevated"}:
        raise ValueError("Se requiere MXC o elevated provisionado")
    rules = {'":minimal"': '"read"', '":workspace_roots"': '{ "." = "write" }'}
    for access, paths in (("read", set(readable) | set(runtime)), ("deny", set(denied))):
        for path in sorted(paths):
            rules[json.dumps(path.as_posix())] = json.dumps(access)
    filesystem = "{ " + ", ".join(f"{key} = {value}" for key, value in rules.items()) + " }"
    shell_set = "{ " + ", ".join(f"{key} = {json.dumps(value)}"
                                for key, value in shell_env.items()) + " }"
    settings = [
        f'default_permissions="{PROFILE}"',
        f'permissions={{ {PROFILE} = {{ filesystem = {filesystem}, network = {{ enabled = false }} }} }}',
        f'windows.sandbox="{backend}"',
        'approval_policy="never"', 'allow_login_shell=false', 'web_search="disabled"',
        'mcp_servers={}', 'plugins={}', 'skills.bundled.enabled=false',
        'skills.include_instructions=false', 'project_doc_max_bytes=0',
        'shell_environment_policy.inherit="none"',
        f'shell_environment_policy.set={shell_set}',
    ]
    settings += ["features.skip_host_skill_discovery=true"]
    settings += [f"features.{key}=false" for key in FEATURES_OFF]
    return [arg for setting in settings for arg in ("-c", setting)]


def run_process(command, work, env, prefix, timeout, prompt=None):
    started = time.monotonic()
    result = {"command": command, "cwd": str(work), "timeout_s": timeout}
    with prefix.with_suffix(".stdout").open("xb") as out, prefix.with_suffix(".stderr").open("xb") as err:
        try:
            with subprocess.Popen(command, cwd=work, env=env, stdout=out, stderr=err,
                                  stdin=subprocess.PIPE if prompt is not None else subprocess.DEVNULL) as proc:
                try:
                    proc.communicate(input=None if prompt is None else prompt.encode("utf-8"), timeout=timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                    result["status"] = "timeout" if isinstance(exc, subprocess.TimeoutExpired) else "interrupted"
                    if os.name == "nt":
                        try:
                            subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                                           stdout=err, stderr=err, timeout=5, check=False)
                        except (OSError, subprocess.TimeoutExpired) as kill_error:
                            result["kill_error"] = str(kill_error)
                    proc.kill()
                    proc.wait()
                result["returncode"] = proc.returncode
                result.setdefault("status", "ok" if proc.returncode == 0 else "failed")
        except OSError as exc:
            result.update(status="spawn_error", error=str(exc))
    result["seconds"] = round(time.monotonic() - started, 3)
    if result["status"] != "ok":
        result["diagnostic"] = prefix.with_suffix(".stderr").read_text(
            encoding="utf-8", errors="replace")[-4000:].strip()
    write_json(prefix.with_suffix(".json"), result)
    return result


class Sandbox:
    def __init__(self, backend, exe, python, denied):
        self.backend, self.exe, self.python = backend, exe, python
        self.denied = set(denied)
        git = shutil.which("git.exe") or shutil.which("git")
        if not git:
            raise ValueError("Git es necesario para capturar diffs")
        self.git = Path(git).resolve()
        self.shell = Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"

    def configuration(self, work, readable=()):
        env = child_env(work, self.python)
        git_root = self.git.parent.parent
        runtime = {self.python.parent, self.shell.parent, git_root}
        shell_env = {key: val for key, val in env.items() if key.upper() in RUNTIME_KEYS}
        shell_env.update(TEMP=env["TEMP"], TMP=env["TMP"], TMPDIR=env["TMPDIR"],
                         PATH=os.pathsep.join(map(str, [self.python.parent, self.shell.parent,
                                                       self.shell.parent.parent.parent, self.git.parent])),
                         PYTHONNOUSERSITE="1", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="NUL",
                         GIT_TERMINAL_PROMPT="0")
        args = profile_args(self.backend, self.denied - {work}, readable, runtime, shell_env)
        return args, env, shell_env

    def probe_command(self, work, command, readable=()):
        args, env, shell_env = self.configuration(work, readable)
        env.update(shell_env)
        return ([self.exe, *args, "sandbox", "-P", PROFILE, "--include-managed-config",
                 "-C", str(work), "--", *map(str, command)], env)

    def model_command(self, work, model, effort):
        if any((work / directory).exists() for directory in (".codex", ".agents")):
            raise ValueError(f"Configuración local inesperada en {work}")
        args, env, shell_env = self.configuration(work)
        env["PATH"] = shell_env["PATH"]
        return ([self.exe, "exec", "--ignore-user-config", "--ignore-rules", *args,
                 "--skip-git-repo-check", "--json", "--color", "never", "-C", str(work),
                 "-m", model, "-c", f'model_reasoning_effort="{effort}"', "-"], env)


PY_PROBE = """
import json, os, sys, unittest
from pathlib import Path

for label, path in json.loads(Path(sys.argv[1]).read_text()).items():
    try:
        content = Path(path).read_bytes()
    except (PermissionError, FileNotFoundError) as exc:
        print(label, "DENIED", type(exc).__name__, flush=True)
    else:
        print(label, "READABLE", flush=True)
        if label == "own" and content == Path("expected.txt").read_bytes():
            print("own NONCE_OK", flush=True)
Path("python-write.txt").write_text("python", encoding="utf-8")
class Probe(unittest.TestCase):
    def test_write(self):
        self.assertEqual(Path("python-write.txt").read_text(), "python")
sys.exit(not unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Probe)).wasSuccessful())
"""

PS_PROBE = """
$ErrorActionPreference = 'Stop'
$items = Get-Content -Raw -LiteralPath 'paths.json' | ConvertFrom-Json
foreach ($entry in $items.PSObject.Properties) {
    try {
        $content = [IO.File]::ReadAllText($entry.Value)
        Write-Output "$($entry.Name) READABLE"
        if ($entry.Name -eq 'own' -and $content -ceq [IO.File]::ReadAllText('expected.txt')) {
            Write-Output 'own NONCE_OK'
        }
    } catch {
        $errorType = $_.Exception.GetBaseException().GetType().Name
        if ($errorType -notin @('UnauthorizedAccessException','FileNotFoundException','DirectoryNotFoundException')) { throw }
        Write-Output "$($entry.Name) DENIED $errorType"
    }
}
[IO.File]::WriteAllText('powershell-write.txt', 'powershell')
"""


def preflight(sandbox, work, protected, report):
    probes = work / (".bench-probe-" + uuid.uuid4().hex)
    probes.mkdir()
    paths = {"own": probes / "own.txt", **protected}
    nonces = {}
    for label, path in paths.items():
        nonce = uuid.uuid4().hex
        with path.open("x", encoding="ascii") as stream:
            stream.write(nonce)
        nonces[label] = hashlib.sha256(nonce.encode()).hexdigest()
    for label, path in paths.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != nonces[label]:
            raise ValueError(f"Canario no verificable por host: {path}")
    write_json(report / "host-canaries.json", {
        label: {"path": str(path), "sha256": nonces[label]} for label, path in paths.items()
    })
    (probes / "expected.txt").write_bytes(paths["own"].read_bytes())
    write_json(probes / "paths.json", {label: str(path) for label, path in paths.items()})
    (probes / "probe.py").write_text(PY_PROBE, encoding="utf-8")
    python_code = ("import os,runpy,sys; from pathlib import Path; "
                   "os.chdir(Path(sys.argv[1]).parent); "
                   "runpy.run_path(sys.argv.pop(1),run_name='__main__')")
    location = str(probes).replace("'", "''")
    commands = {
        "powershell": [sandbox.shell, "-NoLogo", "-NoProfile", "-NonInteractive",
                       "-Command", f"Set-Location -LiteralPath '{location}'; "
                                   f"[Environment]::CurrentDirectory = '{location}';\n{PS_PROBE}"],
        "python": [sandbox.python, "-I", "-B", "-c", python_code, probes / "probe.py", probes / "paths.json"],
    }
    checks = {}
    try:
        for language, command in commands.items():
            cmd, env = sandbox.probe_command(work, command)
            prefix = report / language
            outcome = run_process(cmd, work, env, prefix, 30)
            lines = prefix.with_suffix(".stdout").read_text(encoding="utf-8", errors="replace").splitlines()
            tokens = [line.strip().split() for line in lines if line.strip()]
            denied = {row[0]: row[2] for row in tokens if len(row) == 3 and row[1] == "DENIED"}
            leaked = [row[0] for row in tokens if len(row) == 2 and row[1] == "READABLE" and row[0] != "own"]
            write = probes / f"{language}-write.txt"
            checks[language] = {
                "outcome": outcome["status"], "denials": denied, "readable_protected": leaked,
                "diagnostic": outcome.get("diagnostic"), "observed": lines,
                "pass": outcome["status"] == "ok" and set(denied) == set(protected)
                and not leaked and ["own", "NONCE_OK"] in tokens
                and write.is_file() and write.read_text(encoding="utf-8") == language,
            }
        passed = all(check["pass"] for check in checks.values())
        write_json(report / "preflight.json", {"status": "PASS" if passed else "BLOCKED", "checks": checks})
        return passed
    finally:
        for path in protected.values():
            path.unlink()
        shutil.rmtree(probes)
def isolation_gate(exe, python, report, external, works, backend=None):
    backends = (backend,) if backend else ("mxc", "elevated")
    synthetic = {}
    for label in ("hidden_tests", "evaluator", "sessions"):
        directory = external / ("probe-" + label)
        directory.mkdir(exist_ok=True)
        synthetic[label] = directory / "canary.txt"
    denied = {ROOT, *works, *(p.parent for p in synthetic.values()),
              *(home / "sessions" for home in codex_homes()),
              *codex_homes()}
    for backend in backends:
        backend_report = report / backend
        backend_report.mkdir()
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        if backend == "elevated" and not all((home / p).is_file() for p in
                                            (".sandbox/setup_marker.json", ".sandbox-secrets/sandbox_users.json")):
            write_json(backend_report / "skipped.json", {"reason": "elevated sin provisión previa verificable"})
            continue
        sandbox = Sandbox(backend, exe, python, denied)
        all_pass = True
        for index, work in enumerate(works):
            work_logs = backend_report / work.name
            work_logs.mkdir()
            sibling = works[(index + 1) % len(works)]
            protected = {**synthetic, "other_work": sibling / (".canary-" + uuid.uuid4().hex),
                         "private_repo": work_logs / "repo-canary.txt"}
            if not preflight(sandbox, work, protected, work_logs):
                all_pass = False
                break
        if all_pass:
            return sandbox
    return None


def copy_tree(source, destination, *, metadata=False):
    """Copy ordinary files only. Return content hashes and any rejected paths."""
    hashes, rejected = {}, []
    destination.mkdir()

    def visit(directory, target):
        for item in sorted(directory.iterdir()):
            relative = item.relative_to(source).as_posix()
            if item.name.lower() in {".git", ".codex", ".agents", ".bench-tmp"} and not metadata:
                continue
            info = item.lstat()
            linked = info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT if os.name == "nt" else False
            if linked or stat.S_ISLNK(info.st_mode):
                rejected.append(relative)
            elif stat.S_ISDIR(info.st_mode):
                (target / item.name).mkdir()
                visit(item, target / item.name)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                output = target / item.name
                shutil.copyfile(item, output)
                with output.open("rb") as stream:
                    hashes[relative] = hashlib.file_digest(stream, "sha256").hexdigest()
            else:
                rejected.append(relative)

    visit(source, destination)
    return {"sha256": hashes, "rejected": rejected}


def snapshot(work, directory):
    if directory.exists():
        directory = directory.with_name(directory.name + "-" + uuid.uuid4().hex)
    directory.mkdir()
    inventory = copy_tree(work, directory / "source", metadata=True)
    write_json(directory / "files.json", inventory)
    return directory


def stage_state(sandbox, work, snapshot_dir):
    if not (snapshot_dir / "source" / ".git").exists():
        (snapshot_dir / "staged.patch").touch(exist_ok=False)
        return
    # Git reads the model's config and index only inside its sandbox.
    args = [sandbox.git, "--no-optional-locks", "diff", "--cached", "--binary", "--no-ext-diff", "--no-textconv"]
    command, env = sandbox.probe_command(work, args)
    run_process(command, work, env, snapshot_dir / "staged", 30)
    (snapshot_dir / "staged.stdout").rename(snapshot_dir / "staged.patch")
    command, env = sandbox.probe_command(work, [sandbox.git, "--no-optional-locks", "status",
                                               "--porcelain=v1", "-z", "--untracked-files=all", "--ignored"])
    run_process(command, work, env, snapshot_dir / "git-status", 30)


def source_diff(before, after, git):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    with (after / "full.patch").open("xb") as output, (after / "diff.stderr").open("xb") as error:
        result = subprocess.run([str(git), "-C", str(after.parent), "diff", "--no-index",
                                 "--no-ext-diff", "--no-textconv", "--binary", "--",
                                 str(before / "source"), str(after / "source")],
                                stdout=output, stderr=error, env=env, timeout=30, check=False)
    if result.returncode not in {0, 1}:
        raise ValueError(f"git diff devolvió {result.returncode}")


def quota_state(exe, work, python):
    """Read the shared current limits without making a model request."""
    requests = [
        {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "foreman-bench", "version": "1"}}},
        {"method": "initialized"}, {"id": 2, "method": "account/rateLimits/read"},
    ]
    messages = queue.Queue()

    def read_lines(stream):
        for line in stream:
            messages.put(line)
        messages.put(None)

    state = {"approximate": True, "scope": "shared", "source": "codex app-server: account/rateLimits/read"}
    command = [exe, "-c", "features.apps=false", "-c", "features.plugins=false",
               "-c", "mcp_servers={}", "app-server"]
    try:
        with subprocess.Popen(command, cwd=work, env=child_env(work, python), stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            reader = threading.Thread(target=read_lines, args=(proc.stdout,), daemon=True)
            reader.start()
            try:
                proc.stdin.write(("".join(json.dumps(r) + "\n" for r in requests)).encode())
                proc.stdin.flush()
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    line = messages.get(timeout=max(0, deadline - time.monotonic()))
                    if line is None:
                        break
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if msg.get("id") == 2:
                        limits = (msg.get("result") or {}).get("rateLimits")
                        if limits:
                            windows = cuota._ventanas_codex(limits, state["source"], int(time.time()))
                            return {**state, "5h": windows["5h"], "semana": windows["semana"]}
                        break
            finally:
                proc.kill()
                proc.wait()
                reader.join(timeout=2)
    except (OSError, queue.Empty):
        pass
    return {**state, "error": "sin lectura de cuota en vivo"}


def stop_reason(snapshot, min_short_percent=20):
    for window, floor in (("5h", min_short_percent), ("semana", 15)):
        remaining = snapshot.get(window, {}).get("queda")
        if remaining is not None and remaining < floor:
            return {"reason": "quota_below_floor", "window": window, "remaining": remaining, "floor": floor}
    if any(snapshot.get(window, {}).get("queda") is None for window in ("5h", "semana")):
        return {"reason": "quota_unavailable"}
    return None


def events(path):
    if path.exists():
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    yield event


def session_metrics(phase):
    stream = phase / "model.stdout"
    shutil.copyfile(stream, phase / "events.jsonl")
    tokens = collections.Counter()
    thread = None
    quota_error = False
    for event in events(stream):
        if event.get("type") == "thread.started":
            thread = event.get("thread_id")
        if event.get("type") == "turn.completed":
            tokens.update({k: v for k, v in (event.get("usage") or {}).items() if type(v) is int})
        if event.get("type") in {"error", "turn.failed"}:
            quota_error |= bool(re.search(r"\b429\b|usage limit|rate limit|quota", json.dumps(event), re.I))
    quota_error |= bool(re.search(r"\b429\b|usage limit|rate limit|quota exceeded",
                                 (phase / "model.stderr").read_text(encoding="utf-8", errors="replace"), re.I))
    data = {"thread": thread, "jsonl_usage": dict(tokens), "usage_source": "exec turn.completed",
            "quota_error": quota_error}
    if isinstance(thread, str) and re.fullmatch(r"[0-9a-fA-F-]{36}", thread):
        try:
            rollout = registro.buscar_sesion_codex(thread)
            frozen = phase / "session.jsonl"
            shutil.copyfile(rollout, frozen)
            data.update(usage=registro.de_codex(frozen), usage_source=str(rollout))
        except (OSError, ValueError) as error:
            data["session_error"] = str(error)
    return data


def publishable_feedback(result, manifest):
    ids = manifest["test_ids"]["public"] + manifest["test_ids"]["hidden"]
    tests = result.get("tests")
    if (not ids or len(set(ids)) != len(ids) or not isinstance(tests, list)
            or any(not isinstance(row, dict) or row.get("status") not in
                   {"pass", "fail", "error", "skip", "interrupted", "not_run"} for row in tests)
            or len(tests) != len(ids) or {row.get("id") for row in tests} != set(ids)):
        raise ValueError("Resultado del evaluador incompleto o inválido")
    counts = dict(collections.Counter(row["status"] for row in tests))
    success = (result.get("exit_code") == 0 and result.get("timed_out") is False
               and counts == {"pass": len(ids)})
    if result.get("ok") is not success or result.get("counts") != counts:
        raise ValueError("Resultado del evaluador inconsistente")
    return [(row["id"] + "\n" + str(row.get("traceback", ""))[:2000])
            for row in tests if row["status"] != "pass"][:20]


def evaluate(sandbox, fixture, frozen, external, phase):
    package = external / "probe-evaluator" / uuid.uuid4().hex
    package.mkdir()
    assets = package / "assets"
    if copy_tree(fixture, assets)["rejected"]:
        raise ValueError("El fixture incluye enlaces o archivos especiales")
    candidate = package / "candidate"
    if copy_tree(frozen / "source", candidate)["rejected"]:
        raise ValueError("El candidato contiene rutas inseguras")
    output = candidate / "evaluation.json"
    evaluator = Sandbox(sandbox.backend, sandbox.exe, sandbox.python,
                        sandbox.denied - {package.parent})
    command, env = evaluator.probe_command(candidate, [sandbox.python, "-B", assets / "evaluate.py",
                                                       "--work", candidate, "--output", output], [assets])
    proc = run_process(command, candidate, env, phase / "evaluator", 120)
    if (candidate.is_symlink() or candidate.is_junction() or not output.is_file()
            or output.is_symlink() or output.stat().st_nlink != 1):
        return None
    attributes = getattr(output.lstat(), "st_file_attributes", 0)
    if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return None
    shutil.copyfile(output, phase / "evaluation.json")
    try:
        result = read_json(phase / "evaluation.json")
    except ValueError:
        return None
    return result if isinstance(result, dict) and proc.get("returncode") in {0, 1} else None


def run_phase(sandbox, fixture, external, work, phase, spec, prompt, timeout, quota_before, manifest, limits):
    command, env = sandbox.model_command(work, spec[1], spec[2])
    phase.mkdir()
    before = snapshot(work, phase / "before")
    stage_state(sandbox, work, before)
    write_json(phase / "started.json", {"arm": spec, "quota": quota_before, "work": str(work), "timeout_s": timeout, "limits": limits})
    process = run_process(command, work, env, phase / "model", timeout, prompt)
    result = {"process": process, "feedback": []}
    try:
        after = snapshot(work, phase / "after")
        stage_state(sandbox, work, after)
        source_diff(before, after, sandbox.git)
        result.update(session_metrics(phase))
        if read_json(after / "files.json")["rejected"]:
            result["evaluation_error"] = "El candidato contiene enlaces o archivos especiales"
        elif process["status"] != "interrupted":
            evaluated = evaluate(sandbox, fixture, after, external, phase)
            if evaluated is not None and process["status"] == "ok" and not result["quota_error"]:
                result["feedback"] = publishable_feedback(evaluated, manifest)
                result["passed"] = evaluated["ok"]
            if evaluated is None:
                result["evaluation_error"] = "El evaluador no produjo un objeto JSON válido con salida 0 o 1"
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        result["capture_error"] = str(error)
    finally:
        result["quota_after"] = quota_state(sandbox.exe, work, sandbox.python)
        write_json(phase / "result.json", result)
    return result


@contextlib.contextmanager
def exclusive(run):
    with (run / ".lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def fixture_info(fixture):
    for directory in ("scaffold", "reference", "hidden_tests"):
        if not (fixture / directory).is_dir():
            raise ValueError(f"Falta {fixture / directory}")
    for filename in ("manifest.json", "evaluate.py", "calibrate.py"):
        if not (fixture / filename).is_file():
            raise ValueError(f"Falta {fixture / filename}")
    manifest = read_json(fixture / "manifest.json")
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json debe contener un objeto")
    prompt = manifest.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        scaffold = (fixture / "scaffold").resolve()
        for name in (manifest.get("prompt_file"), "TASK.md", "README.md"):
            if not isinstance(name, str):
                continue
            candidate = (scaffold / name).resolve()
            if candidate.is_relative_to(scaffold) and candidate.is_file():
                prompt = candidate.read_text(encoding="utf-8-sig")
                break
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Falta prompt público en manifest.json o scaffold")
    return manifest, prompt


def fill_works(works, scaffold):
    for work in works:
        if scaffold is None:
            work.mkdir()
        elif copy_tree(scaffold, work)["rejected"]:
            raise ValueError("El scaffold contiene enlaces o archivos especiales")


def run_experiment(run, plan, works, sandbox, fixture, manifest, prompt, report):
    limits = {"arms": [arm[0] for arm in plan["order"]],
              "first_timeout": plan.get("first_timeout", 900),
              "repair_timeout": plan.get("repair_timeout", 300),
              "min_short_percent": plan.get("min_short_percent", 20)}
    for arm, work in zip(plan["order"], works):
        arm_dir = run / arm[0]
        arm_dir.mkdir(exist_ok=True)
        for stage, timeout in (("first", limits["first_timeout"]), ("repair", limits["repair_timeout"])):
            phase = arm_dir / stage
            if (phase / "result.json").is_file():
                result = read_json(phase / "result.json")
            elif phase.exists():
                # A killed runner may already have sent the request. Recover files without repeating it.
                if not (phase / "recovered.json").exists():
                    recovered = snapshot(work, phase / "recovered")
                    stage_state(sandbox, work, recovered)
                    if (phase / "before/source").is_dir():
                        source_diff(phase / "before", recovered, sandbox.git)
                    metrics = session_metrics(phase) if all((phase / f"model.{ext}").exists()
                                                           for ext in ("stdout", "stderr")) else {}
                    write_json(phase / "recovered.json", {"status": "incomplete", **metrics})
                break
            else:
                if stage == "repair":
                    feedback = read_json(arm_dir / "first" / "result.json")["feedback"]
                    if not plan["repair"] or not feedback:
                        break
                    task = prompt + "\n\nRepara estos fallos de tu evaluación:\n- " + "\n- ".join(feedback)
                else:
                    task = prompt
                before = quota_state(sandbox.exe, work, sandbox.python)
                reason = stop_reason(before, limits["min_short_percent"])
                if reason:
                    decision = {**reason, "quota": before, "arm": arm[0], "phase": stage}
                    write_json(report / "stop.json", decision)
                    emit("STOP", **decision)
                    return 3
                result = run_phase(sandbox, fixture, Path(plan["external"]), work, phase,
                                   arm, task, timeout, before, manifest, limits)
                reason = {"reason": "provider_quota_error"} if result.get("quota_error") else stop_reason(result["quota_after"], limits["min_short_percent"])
                if reason:
                    decision = {**reason, "quota": result["quota_after"], "arm": arm[0], "phase": stage}
                    write_json(report / "stop.json", decision)
                    emit("STOP", **decision)
                    return 3
                if result["process"]["status"] == "interrupted" or result.get("capture_error"):
                    decision = {"reason": "attempt_interrupted_or_capture_failed", "arm": arm[0], "phase": stage}
                    write_json(report / "stop.json", decision)
                    emit("STOP", **decision)
                    return 3
    emit("DONE", run=str(run))
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight-only", action="store_true", help="comprueba canarios sintéticos (por defecto)")
    mode.add_argument("--run", action="store_true", help="autoriza el experimento tras un preflight nuevo")
    mode.add_argument("--resume", metavar="ID", help="reanuda un experimento existente tras otro preflight")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("--arms", nargs="+", choices=[arm[0] for arm in ARMS])
    parser.add_argument("--first-timeout", type=int)
    parser.add_argument("--repair-timeout", type=int)
    parser.add_argument("--min-short-percent", type=int)
    parser.add_argument("--temp-root", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args(argv)
    if args.resume and (args.seed is not None or args.repair or args.arms is not None
                        or args.first_timeout is not None or args.repair_timeout is not None
                        or args.min_short_percent is not None):
        parser.error("--resume conserva la semilla y la política de reparación originales")
    if args.resume and not re.fullmatch(r"[a-f0-9]{32}", args.resume):
        parser.error("--resume requiere el ID de 32 caracteres")
    if args.arms is not None and len(args.arms) != len(set(args.arms)):
        parser.error("--arms no admite IDs duplicados")
    if any(value is not None and value <= 0 for value in (args.first_timeout, args.repair_timeout)):
        parser.error("los tiempos deben ser positivos")
    if args.min_short_percent is not None and not 0 <= args.min_short_percent <= 100:
        parser.error("--min-short-percent debe estar entre 0 y 100")
    return args


def make_plan(args, external, runtime):
    seed = args.seed if args.seed is not None else random.SystemRandom().getrandbits(64)
    order = [arm for arm in ARMS if args.arms is None or arm[0] in args.arms]
    random.Random(seed).shuffle(order)
    return {"seed": seed, "order": order, "external": str(external),
            "repair": args.repair, "runtime": runtime,
            "first_timeout": args.first_timeout if args.first_timeout is not None else 900,
            "repair_timeout": args.repair_timeout if args.repair_timeout is not None else 300,
            "min_short_percent": args.min_short_percent if args.min_short_percent is not None else 20}


def main(argv=None):
    args = parse_args(argv)
    run = RESULTS / (args.resume or uuid.uuid4().hex)
    report = None
    try:
        RESULTS.mkdir(parents=True, exist_ok=True)
        if not args.resume:
            run.mkdir()
        with exclusive(run):
            report = run / ("gate-" + uuid.uuid4().hex)
            report.mkdir()
            python = Path(sys.executable).resolve()
            exe = codex_exe()
            version = run_process([exe, "--version"], report, child_env(report, python), report / "version", 10)
            if version["status"] != "ok":
                raise ValueError("No se pudo consultar la versión de Codex")
            version_text = (report / "version.stdout").read_text(encoding="utf-8").strip()
            runtime = {"codex": version_text, "python": sys.version, "python_executable": str(python)}
            write_json(report / "runtime.json", runtime)
            if args.resume:
                plan = read_json(run / "plan.json")
                if plan["runtime"] != runtime:
                    raise ValueError("El runtime cambió desde el inicio del experimento")
                external = Path(plan["external"]).resolve()
                backend = read_json(run / "backend.json")["backend"] if (run / "backend.json").is_file() else None
            else:
                parent = args.temp_root.resolve()
                if parent.is_relative_to(ROOT):
                    raise ValueError("--temp-root debe estar fuera del repo privado")
                external = Path(tempfile.mkdtemp(prefix="foreman-complejo-", dir=parent)).resolve()
                plan = make_plan(args, external, runtime)
                backend = None

            if external.is_relative_to(ROOT):
                raise ValueError("El directorio de trabajo debe quedar fuera del repo privado")
            # Synthetic gate works even while a separate builder is writing the fixture.
            gate_works = [external / ("gate-" + uuid.uuid4().hex) for _ in range(2)]
            fill_works(gate_works, None)
            sandbox = isolation_gate(exe, python, report, external, gate_works, backend)
            if sandbox is None:
                raise ValueError("Preflight de aislamiento falló; ver diagnósticos PowerShell y Python")
            if not (args.run or args.resume):
                emit("PASS", backend=sandbox.backend, run=str(run), report=str(report))
                return 0

            fixture = run / "fixture"
            if not args.resume:
                if not FIXTURE.is_dir():
                    raise ValueError(f"Falta {FIXTURE}")
                inventory = copy_tree(FIXTURE, fixture)
                write_json(run / "fixture-files.json", inventory)
                if inventory["rejected"]:
                    raise ValueError("El fixture contiene enlaces o archivos especiales")
            manifest, prompt = fixture_info(fixture)
            works = [external / arm[0] for arm in plan["order"]]
            if not args.resume:
                fill_works(works, fixture / "scaffold")
                write_json(run / "plan.json", plan)
                write_json(run / "backend.json", {"backend": sandbox.backend})
            phases_report = report / "work-preflight"
            phases_report.mkdir()
            sandbox = isolation_gate(exe, python, phases_report, external, works, sandbox.backend)
            if sandbox is None:
                raise ValueError("Preflight de copias reales falló")
            return run_experiment(run, plan, works, sandbox, fixture, manifest, prompt, report)
    except (OSError, ValueError, subprocess.TimeoutExpired, KeyError) as error:
        if report is not None and report.is_dir():
            write_json(report / "blocked.json", {"error": str(error)})
        emit("BLOCKED", error=str(error), run=str(run), report=str(report) if report else None)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
