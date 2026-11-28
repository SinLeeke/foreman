"""Banco de medicion: corre una tarea por brazo y repeticion, y resume el costo por tarea resuelta.

  python medir.py correr <dir de tarea> --proveedor claude|codex --brazo A [--reps 3] [--repo RUTA] -- <args de la CLI>
  python medir.py informe [corridas.jsonl]

Una tarea es una carpeta con:
  tarea.md       el enunciado (se pasa por stdin a la CLI)
  commit_base    opcional: SHA de la base; exige --repo. Se copia el arbol de la base sin historial.
  verificar.ps1  opcional: recibe la carpeta de trabajo. Salida 0 = resuelta, 2 = regresion, otra = no resuelta.
Todo lo que va despues de `--` se pasa tal cual a la CLI (modelo, esfuerzo, perfil, permisos).
"""
import argparse
import io
import json
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cuota  # noqa: E402
import registro  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
RESULTADOS = RAIZ / "bench" / "resultados" / "corridas.jsonl"
DIFFS = RAIZ / "bench" / "resultados" / "diffs"

# Pesos relativos al token de entrada sin cache, segun la API publica.
# shortcut: proporciones fijas (Claude 5.5: lectura 0,1, escritura 5 min 1,25, 1 h 2, salida 5;
# GPT-6.x: lectura 0,05, salida 5); actualizar si cambian los precios.
# cache_escrita_1h pesa 0,75 extra porque ya esta contada dentro de cache_escrita a 1,25.
PESOS = {
    "claude": {"entrada": 1, "cache_leida": 0.1, "cache_escrita": 1.25, "cache_escrita_1h": 0.75, "salida": 5},
    "codex": {"entrada": 1, "cache_leida": 0.05, "cache_escrita": 1, "cache_escrita_1h": 0, "salida": 5},
}


def ponderado(r: dict) -> float:
    return sum(peso * (r.get(k) or 0) for k, peso in PESOS[r["proveedor"]].items())


def _comando(proveedor, exe, extra):
    if proveedor == "claude":
        return [exe, "-p", "--output-format", "json", *extra]
    return [exe, "exec", "--json", "--skip-git-repo-check", *extra, "-"]


def _registro(proveedor, salida):
    if proveedor == "claude":
        return registro.de_claude(json.loads(salida))
    for linea in salida.splitlines():
        if linea.startswith("{"):
            e = json.loads(linea)
            if e.get("type") == "thread.started":
                return registro.de_codex(registro.buscar_sesion_codex(e["thread_id"]))
    raise ValueError("codex exec no informo thread.started")


def es_prueba(ruta):
    return re.search(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.py$)", ruta.replace("\\", "/")) is not None


def _diff(wd):
    """Diff completo del modelo y lineas cambiadas, separando codigo de pruebas."""
    def git(*a):
        return subprocess.run(["git", "-C", str(wd), *a], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout
    git("add", "-A", "-N")
    codigo = pruebas = 0
    for a, b, ruta in (l.split("\t", 2) for l in git("diff", "--numstat").splitlines()):
        n = int(a) + int(b) if a != "-" else 0
        if es_prueba(ruta):
            pruebas += n
        else:
            codigo += n
    return git("diff"), codigo, pruebas


def _robustez(tarea, wd):
    """Pruebas de robustez de la tarea (extra/test_*.py): no deciden si esta resuelta, miden que tan bien quedo.

    shortcut: solo tareas Python con unittest y carpeta tests/; generalizar cuando haya tareas JS."""
    archivos = sorted((tarea / "extra").glob("test_*.py"))
    if not archivos:
        return None, None
    ok = total = 0
    for f in archivos:
        n = len(re.findall(r"^\s+def test_", f.read_text(encoding="utf-8"), re.M))
        shutil.copy(f, wd / "tests" / f.name)
        try:
            r = subprocess.run([sys.executable, "-m", "unittest", f"tests.{f.stem}"], cwd=wd, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired:
            total += n  # se cuelga: ninguna cuenta como pasada
            continue
        fallas = set(re.findall(r"^(?:FAIL|ERROR): (\w+)", r.stderr, re.M))
        ok, total = ok + (n - len(fallas) if "Ran " in r.stderr else 0), total + n
    return ok, total


def correr_una(tarea: Path, proveedor, brazo, rep, extra, repo=None, timeout=1800, version=None):
    exe = shutil.which(proveedor)
    if not exe:
        raise SystemExit(f"no encuentro la CLI {proveedor} en el PATH")
    base = (tarea / "commit_base").read_text().strip() if (tarea / "commit_base").exists() else None
    if base and not repo:
        raise SystemExit(f"{tarea.name} tiene commit_base: falta --repo")
    # No usar tempfile.mkdtemp: en Windows (Python 3.13+) su ACL deja fuera a CodexSandboxUsers
    # y el sandbox de Codex no puede escribir.
    wd = Path(tempfile.gettempdir()) / f"foreman-{tarea.name}-{uuid.uuid4().hex[:8]}"
    wd.mkdir()
    fila = {"fecha": datetime.now().isoformat(timespec="seconds"), "tarea": tarea.name, "brazo": brazo,
            "rep": rep, "args": extra, "version_cli": version}
    try:
        if base:
            _exportar(repo, base, wd)
        antes = _cuota_en_vivo(proveedor)
        t0 = time.monotonic()
        try:
            p = subprocess.run(_comando(proveedor, exe, extra),
                               input=(tarea / "tarea.md").read_text(encoding="utf-8-sig"),
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=wd, timeout=timeout)
            codigo, salida, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            codigo, salida, err = None, "", f"timeout de {timeout} s"
        fila["codigo_salida"] = codigo
        fila["duracion_total_s"] = round(time.monotonic() - t0, 1)
        despues = _cuota_en_vivo(proveedor)
        for k in ("5h", "semana"):
            a, d = (antes or {}).get(k), (despues or {}).get(k)
            # Puntos de ventana gastados (enteros en Codex); None si no hay dato o la ventana se reinicio.
            fila[f"consumo_{k}"] = round(a - d, 1) if a is not None and d is not None and d <= a else None
        try:
            fila.update(_registro(proveedor, salida))
        except (ValueError, FileNotFoundError) as e:
            fila.update(registro._vacio(proveedor), error=True, detalle=f"{e}; stderr: {err[-300:]}")
        fila["resuelta"] = fila["regresion"] = None
        # Antes de verificar: verificar.ps1 copia las pruebas ocultas y no deben contar como cambio.
        if base:
            texto, fila["lineas_codigo"], fila["lineas_pruebas"] = _diff(wd)
            fila["lineas_diff"] = fila["lineas_codigo"] + fila["lineas_pruebas"]
            DIFFS.mkdir(parents=True, exist_ok=True)
            fila["diff_archivo"] = f"{fila['fecha'].replace(':', '')}-{tarea.name}-{brazo}-{rep}.patch"
            (DIFFS / fila["diff_archivo"]).write_text(texto, encoding="utf-8")
        verificar = tarea / "verificar.ps1"
        if verificar.exists():
            try:
                v = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                    str(verificar.resolve()), str(wd)], cwd=wd, capture_output=True, timeout=900)
                fila["resuelta"], fila["regresion"] = v.returncode == 0, v.returncode == 2
            except subprocess.TimeoutExpired:
                fila["resuelta"], fila["regresion"] = False, False
        fila["robustez_ok"], fila["robustez_total"] = _robustez(tarea, wd) if base else (None, None)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    return fila


def _exportar(repo, base, wd):
    """Copia el arbol de la base SIN historial: con un worktree, `git log --all` mostraria el arreglo."""
    tar = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", base],
                         capture_output=True, check=True).stdout
    tarfile.open(fileobj=io.BytesIO(tar)).extractall(wd, filter="data")
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=foreman", "-c", "user.email=foreman@local", "commit", "-qm", "base"]):
        subprocess.run(["git", "-C", str(wd), *args], check=True, capture_output=True)


def _cuota_en_vivo(proveedor):
    """Porcentaje que queda en 5 h y en la semana, leido en vivo (solo Codex por ahora)."""
    if proveedor != "codex":
        return None  # shortcut: Claude no tiene fuente en vivo fuera de la barra; ver paso de calibracion
    d = cuota._preguntar_codex()
    return {"5h": d["5h"]["queda"], "semana": d["semana"]["queda"]} if d else None


def _rango(valores):
    v = [x for x in valores if x is not None]
    if not v:
        return "-"
    return f"{statistics.median(v):,.0f} [{min(v):,.0f}-{max(v):,.0f}]"


def resumir(filas):
    """Agrupa por (tarea, proveedor, brazo). Costo por resuelta = gasto total (fallidas incluidas) / resueltas.

    Con consumo de ventana medido en todas las corridas, el costo es en puntos de la ventana de 5 h: es lo unico
    comparable entre modelos distintos. Si no, tokens ponderados (validos solo dentro de un mismo modelo)."""
    grupos = defaultdict(list)
    for f in filas:
        grupos[(f["tarea"], f["proveedor"], f["brazo"])].append(f)
    salida = []
    for (tarea, prov, brazo), fs in sorted(grupos.items()):
        resueltas = sum(1 for f in fs if f.get("resuelta"))
        verificadas = any(f.get("resuelta") is not None for f in fs)
        con_ventana = all(f.get("consumo_5h") is not None for f in fs)
        total = sum(f["consumo_5h"] for f in fs) if con_ventana else sum(ponderado(f) for f in fs)
        # Calidad completa: pasa las ocultas, no rompe las existentes y pasa toda la robustez (si la tarea la tiene).
        con_calidad = sum(1 for f in fs if f.get("resuelta") and not f.get("regresion")
                          and (f.get("robustez_total") is None or f.get("robustez_ok") == f["robustez_total"]))
        rob = [f for f in fs if f.get("robustez_total")]
        s = {"tarea": tarea, "proveedor": prov, "brazo": brazo, "n": len(fs), "resueltas": resueltas,
             "regresiones": sum(1 for f in fs if f.get("regresion")), "con_calidad": con_calidad,
             "robustez": (f"{sum(f['robustez_ok'] for f in rob)}/{sum(f['robustez_total'] for f in rob)}"
                          if rob else "-"),
             "unidad": "puntos de 5 h" if con_ventana else "tokens ponderados",
             "costo_por_resuelta": (total / resueltas) if resueltas else None,
             "costo_por_calidad": (total / con_calidad) if con_calidad else None,
             "consumo_5h_total": sum(f["consumo_5h"] for f in fs) if con_ventana else None,
             "consumo_semana_total": sum(f.get("consumo_semana") or 0 for f in fs) if con_ventana else None,
             "ponderado_mediana": statistics.median(ponderado(f) for f in fs),
             "verificadas": verificadas}
        for k in ("turnos", *registro.CAMPOS, "lineas_codigo", "lineas_pruebas", "lineas_diff"):
            s[k] = _rango(f.get(k) for f in fs)
        s["duracion_s"] = _rango(f.get("duracion_total_s") for f in fs)
        salida.append(s)
    # Comparacion pareada contra el brazo A de la misma tarea y proveedor: costo por tarea con calidad completa.
    ref = {(s["tarea"], s["proveedor"]): s for s in salida if s["brazo"] == "A"}
    for s in salida:
        a = ref.get((s["tarea"], s["proveedor"]))
        clave = "costo_por_calidad" if s["verificadas"] else "ponderado_mediana"
        misma_unidad = a and a["unidad"] == s["unidad"]
        s["vs_A"] = (s[clave] / a[clave]) if misma_unidad and a is not s and s[clave] and a[clave] else None
    return salida


def informe(ruta: Path):
    filas = [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
    for s in resumir(filas):
        fmt = lambda v: f"{v:,.1f} {s['unidad']}" if v is not None else "-"  # noqa: E731
        vs = f"  vs A: {s['vs_A']:.2f}x" if s["vs_A"] else ""
        print(f"\n{s['tarea']} | {s['proveedor']} | brazo {s['brazo']}: n={s['n']}"
              f" costo/tarea con calidad={fmt(s['costo_por_calidad'])}{vs}")
        print(f"  calidad           resueltas {s['resueltas']}/{s['n']}, sin regresion y robustas {s['con_calidad']}/"
              f"{s['n']}, robustez {s['robustez']}, regresiones {s['regresiones']}")
        if s["consumo_5h_total"] is not None:
            print(f"  ventana gastada   5 h: {s['consumo_5h_total']:g} puntos, semana: {s['consumo_semana_total']:g}")
        print(f"  ponderado         {s['ponderado_mediana']:,.0f} (mediana)")
        for k in ("turnos", *registro.CAMPOS, "lineas_codigo", "lineas_pruebas", "duracion_s"):
            print(f"  {k:<17} {s[k]}")


def main(argv):
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("correr")
    c.add_argument("tarea", type=Path)
    c.add_argument("--proveedor", choices=("claude", "codex"), required=True)
    c.add_argument("--brazo", required=True)
    c.add_argument("--reps", type=int, default=1)
    c.add_argument("--repo", type=Path)
    c.add_argument("--timeout", type=int, default=1800)
    c.add_argument("--salida", type=Path, default=RESULTADOS)
    i = sub.add_parser("informe")
    i.add_argument("ruta", type=Path, nargs="?", default=RESULTADOS)
    a = ap.parse_args(argv)
    if a.cmd == "informe":
        return informe(a.ruta)
    version = subprocess.run([shutil.which(a.proveedor) or a.proveedor, "--version"],
                             capture_output=True, text=True).stdout.strip()
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    for rep in range(1, a.reps + 1):
        fila = correr_una(a.tarea.resolve(), a.proveedor, a.brazo, rep, extra, a.repo, a.timeout, version)
        with open(a.salida, "a", encoding="utf-8") as f:
            f.write(json.dumps(fila) + "\n")
        print(f"{fila['tarea']} {a.proveedor} {a.brazo} rep {rep}: salida={fila['codigo_salida']}"
              f" resuelta={fila['resuelta']} turnos={fila['turnos']} entrada={fila['entrada']}"
              f" cache_leida={fila['cache_leida']} cache_escrita={fila['cache_escrita']}"
              f" salida_tok={fila['salida']} razonamiento={fila['razonamiento']}"
              f" ponderado={ponderado(fila):,.0f}{' ERROR' if fila['error'] else ''}")


if __name__ == "__main__":
    main(sys.argv[1:])
