"""Calibra mi-numeric-range sin modelos: python bench/calibrar_numeric_range.py."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from armar_tareas_more_itertools import BENCH, REPO, TAREAS, git
from correr_modelos_codex import medir

TAREA = BENCH / "tareas" / "mi-numeric-range"
EXTRA = "tests.test_extra_numeric_range"
OCULTAS_FALLAN_EN_BASE = ["test_contains_items_with_inexact_step", "test_len_matches_iteration"]
EXTRAS_FALLAN_EN_BASE = ["test_cada_elemento_es_miembro_y_se_ubica",
                        "test_len_y_posiciones_coinciden_con_lo_producido"]


def pruebas(wd, nombres, total):
    r = subprocess.run([sys.executable, "-m", "unittest", *nombres], cwd=wd,
                       capture_output=True, encoding="utf-8", errors="replace", timeout=300)
    fallas = sorted(set(re.findall(r"^FAIL: (test_\w+) ", r.stderr, re.M)))
    if (not re.search(rf"^Ran {total} tests? in ", r.stderr, re.M)
            or re.search(r"^ERROR:", r.stderr, re.M) or r.returncode != bool(fallas)):
        raise RuntimeError(r.stdout + r.stderr)
    return fallas


def main():
    tarea = TAREAS[TAREA.name]
    base = (TAREA / "commit_base").read_text().strip()
    arreglo = tarea["arreglo"]
    if base != git("rev-parse", f"{arreglo}^").decode().strip():
        raise RuntimeError("commit_base no es el padre del arreglo")

    env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    valido = True
    for etiqueta, commit, codigo in (("base", base, 1), ("fix", arreglo, 0)):
        with tempfile.TemporaryDirectory(prefix=f"foreman-numeric-range-{etiqueta}-") as d:
            wd = Path(d)
            medir._exportar(REPO, commit, wd)
            verificador = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(TAREA / "verificar.ps1"), str(wd)],
                cwd=wd, env=env, capture_output=True, text=True, errors="replace", timeout=900)
            if verificador.returncode != codigo or verificador.stderr:
                raise RuntimeError(f"{etiqueta}: verificar.ps1 salio {verificador.returncode}\n"
                                   f"{verificador.stdout}{verificador.stderr}")

            ocultas = pruebas(wd, tarea["f2p"], len(tarea["f2p"]))
            robustez = medir._robustez(TAREA, wd)
            extras = pruebas(wd, [EXTRA], 5)
            print(f"{etiqueta} {commit[:7]}: verificar.ps1={verificador.returncode}; "
                  f"ocultas fallidas={ocultas}; robustez={robustez[0]}/{robustez[1]}; fallidas={extras}")
            ocultas_esperadas = OCULTAS_FALLAN_EN_BASE if codigo else []
            extras_esperadas = EXTRAS_FALLAN_EN_BASE if codigo else []
            valido &= (ocultas == ocultas_esperadas and extras == extras_esperadas
                       and robustez == (5 - len(extras_esperadas), 5))
    if not valido:
        raise SystemExit("La calibracion no coincide con los resultados esperados")


if __name__ == "__main__":
    main()
