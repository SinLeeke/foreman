"""Experimento del 27-11-2026: que modelo y esfuerzo de Codex resuelve tareas medias con menos cuota.

  python bench/correr_modelos_codex.py [--reps 2] [--tareas mi-bucket,mi-peekable] [--salida archivo.jsonl]

Brazos: A GPT-6.2 Sol xhigh (dato de Artificial Analysis en pesos.md), B GPT-6.2 Sol medium,
C GPT-6.1 Terra medium (lo que propone la especificacion). Corridas intercaladas por tarea y brazo.
Se detiene si a Codex le queda menos de 20 % en 5 h o de 15 % en la semana.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "core" / "foreman"))
import cuota  # noqa: E402
import medir  # noqa: E402

BRAZOS = {
    "A": ["-m", "gpt-6.2-sol", "-c", "model_reasoning_effort=xhigh", "-s", "workspace-write"],
    "B": ["-m", "gpt-6.2-sol", "-c", "model_reasoning_effort=medium", "-s", "workspace-write"],
    "C": ["-m", "gpt-6.1-terra", "-c", "model_reasoning_effort=medium", "-s", "workspace-write"],
}
TAREAS = ["mi-bucket", "mi-peekable", "mi-numeric-range"]
REPO = RAIZ / "bench" / "repos" / "more-itertools"
SALIDA = RAIZ / "bench" / "resultados" / "modelos-codex-2026-11-27-bench-dificil.jsonl"


def main():
    opcion = lambda n, d: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    reps = int(opcion("--reps", 2))
    tareas = opcion("--tareas", ",".join(TAREAS)).split(",")
    salida = RAIZ / "bench" / "resultados" / opcion("--salida", SALIDA.name)
    version = subprocess.run([shutil.which("codex"), "--version"], capture_output=True, text=True).stdout.strip()
    salida.parent.mkdir(parents=True, exist_ok=True)
    for rep in range(1, reps + 1):
        for tarea in tareas:
            for brazo, args in BRAZOS.items():
                c = cuota._preguntar_codex()
                if c and ((c["5h"]["queda"] or 0) < 20 or (c["semana"]["queda"] or 0) < 15):
                    print(f"PARO por cuota: 5h {c['5h']['queda']}%, semana {c['semana']['queda']}%", flush=True)
                    return
                fila = medir.correr_una(RAIZ / "bench" / "tareas" / tarea, "codex", brazo, rep, args, REPO,
                                        1800, version)
                with open(salida, "a", encoding="utf-8") as f:
                    f.write(json.dumps(fila) + "\n")
                print(f"{tarea} {brazo} rep {rep}: resuelta={fila['resuelta']} regresion={fila['regresion']}"
                      f" 5h={fila['consumo_5h']} sem={fila['consumo_semana']} turnos={fila['turnos']}"
                      f" salida_tok={fila['salida']} razon={fila['razonamiento']} codigo={fila.get('lineas_codigo')}"
                      f" pruebas={fila.get('lineas_pruebas')} robustez={fila.get('robustez_ok')}/{fila.get('robustez_total')}"
                      f" {fila['duracion_total_s']}s{' ERROR' if fila['error'] else ''}", flush=True)


if __name__ == "__main__":
    main()
