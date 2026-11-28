"""Tarea durableq (bench/complejo_sqlite) con Gemini (agy) y Claude: mismo enunciado y evaluador que Codex.

  python bench/correr_otros_complejo.py [--brazos neon-medium,hydrogen-medium,sonnet-high]

Cada brazo trabaja en una copia del scaffold en %TEMP%, fuera del repo. Aislamiento: copia aparte + auditoria
(se busca en la transcripcion cualquier mencion al repo o a las pruebas ocultas). No es un sandbox como el de Codex.
Un fallo recibe una ronda de reparacion con los IDs de prueba que fallaron, como en complejo_runner.py.
"""
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE = RAIZ / "bench" / "complejo_sqlite"
SALIDA = RAIZ / "bench" / "resultados" / "complejo-otros-2026-11-27.jsonl"
sys.path.insert(0, str(RAIZ / "core" / "foreman"))
import cuota  # noqa: E402

# Read/Glob/Grep sin restriccion: con permiso denegado, una ruta mal escrita aborta la corrida en vez de dar
# "no existe" (le paso a Sonnet el 27-11). La auditoria cubre lecturas fuera de la copia.
CLAUDE = ["--permission-mode", "acceptEdits", "--allowedTools", "Read", "Glob", "Grep", "Bash(python:*)", "Bash(python *)",
          "Bash(py:*)", "--disallowedTools", "WebFetch", "WebSearch", "--setting-sources", "project,local",
          "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
          "--output-format", "stream-json", "--verbose"]
BRAZOS = {
    "neon-medium": ("antigravity", ["agy", "--model", "gemini-4-neon-medium", "--sandbox",
                                    "--disable-slash-commands", "--output-format", "stream-json", "-p"]),
    "hydrogen-medium": ("antigravity", ["agy", "--model", "gemini-4-hydrogen-medium", "--sandbox",
                                        "--disable-slash-commands", "--output-format", "stream-json", "-p"]),
    "sonnet-high": ("claude", ["claude", "--model", "sonnet", "--effort", "high", *CLAUDE, "-p"]),
}
# Cualquier mencion a esto en la transcripcion es acceso a material del evaluador.
PROHIBIDO = re.compile(r"proyectos[\\/]+foreman|hidden_tests|complejo_sqlite|[\\/]reference[\\/]", re.I)


def leer_cuota(proveedor):
    datos = cuota.antigravity(refrescar=True) if proveedor == "antigravity" else cuota.claude()
    return {k: (datos or {}).get(k, {}).get("queda") for k in ("5h", "semana")}


def correr(cmd, prompt, work, salida, timeout):
    inicio = time.time()
    with open(salida, "w", encoding="utf-8") as out:
        try:
            p = subprocess.run([shutil.which(cmd[0]), *cmd[1:], prompt], cwd=work, stdout=out,
                               stderr=subprocess.STDOUT, timeout=timeout, encoding="utf-8")
            codigo = p.returncode
        except subprocess.TimeoutExpired:
            codigo = "timeout"
    return codigo, round(time.time() - inicio, 1)


def uso(salida):
    """Ultimo evento con 'usage' del stream-json (claude: type=result; agy: evento final)."""
    final = {}
    for linea in Path(salida).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            evento = json.loads(linea)
        except ValueError:
            continue
        if isinstance(evento, dict) and isinstance(evento.get("result"), dict):
            evento = evento["result"]  # agy: {"event": "result", "result": {..., "usage": ...}}
        if isinstance(evento, dict) and "usage" in evento:
            final = evento
    u = final.get("usage") or {}
    return {"salida": u.get("output_tokens"), "razonamiento": u.get("thinking_tokens"),
            "entrada": u.get("input_tokens"), "cache_leida": u.get("cache_read_tokens") or
            u.get("cache_read_input_tokens"), "turnos": final.get("num_turns"),
            "costo_api_usd": final.get("total_cost_usd"), "estado": final.get("status") or final.get("subtype")}


def evaluar(work, destino):
    subprocess.run([sys.executable, str(FIXTURE / "evaluate.py"), "--work", str(work), "--output", str(destino)],
                   capture_output=True, timeout=600)
    r = json.loads(destino.read_text(encoding="utf-8"))
    fallan = [t["id"] for t in r.get("tests", []) if t["status"] != "pass"]
    return r.get("ok", False), r.get("counts"), fallan


def main():
    nombres = sys.argv[sys.argv.index("--brazos") + 1].split(",") if "--brazos" in sys.argv else list(BRAZOS)
    random.shuffle(nombres)  # orden al azar, como en complejo_runner.py
    prompt = (FIXTURE / "scaffold" / "README.md").read_text(encoding="utf-8-sig")
    base = Path(tempfile.mkdtemp(prefix="foreman-otros-"))
    carpeta = RAIZ / "bench" / "resultados" / "complejo-otros" / base.name
    carpeta.mkdir(parents=True)
    for nombre in nombres:
        proveedor, cmd = BRAZOS[nombre]
        work = base / nombre
        shutil.copytree(FIXTURE / "scaffold", work, ignore=shutil.ignore_patterns("__pycache__"))
        fila = {"brazo": nombre, "proveedor": proveedor, "orden": nombres, "work": str(work)}
        tarea = prompt
        for fase, timeout in (("first", 900), ("repair", 300)):
            antes = leer_cuota(proveedor)
            if (antes["5h"] or 0) < 15 or (antes["semana"] or 0) < 10:
                fila[fase] = {"parado_por_cuota": antes}
                break
            log = carpeta / f"{nombre}-{fase}.jsonl"
            codigo, segundos = correr(cmd, tarea, work, log, timeout)
            ok, cuentas, fallan = evaluar(work, carpeta / f"{nombre}-{fase}-eval.json")
            texto = log.read_text(encoding="utf-8", errors="replace")
            fila[fase] = {"codigo": codigo, "segundos": segundos, "ok": ok, "cuentas": cuentas, "fallan": fallan,
                          "cuota_antes": antes, "cuota_despues": leer_cuota(proveedor), **uso(log),
                          "auditoria": sorted(set(PROHIBIDO.findall(texto)))}
            print(nombre, fase, json.dumps(fila[fase], ensure_ascii=False), flush=True)
            if ok:
                break
            tarea = prompt + "\n\nRepara estos fallos de tu evaluación:\n- " + "\n- ".join(fallan or ["(sin IDs)"])
        subprocess.run(["git", "diff", "--no-index", "--output", str(carpeta / f"{nombre}.patch"),
                        str(FIXTURE / "scaffold"), str(work)], capture_output=True)
        with open(SALIDA, "a", encoding="utf-8") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    print("FIN", carpeta, flush=True)


if __name__ == "__main__":
    main()
