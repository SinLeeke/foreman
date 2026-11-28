"""Barra de estado de foreman para Claude Code (statusLine de tipo command, JSON por stdin).

  modelo | ctx 84k | claude 33/3 codex 100/84 agy ?/97 | scout 3/15
Cuota: porcentaje que queda en la ventana de 5 h / en la semanal. Turnos: subagentes de foreman con
actividad en los ultimos 10 min. Guarda los rate_limits de Claude en ~/.foreman/cuotas/claude.json
para cuota.py. No llama a ninguna CLI: Codex y Antigravity salen de lo que guardo cuota.py (o de la ultima sesion de Codex).
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cuota  # noqa: E402
import turnos  # noqa: E402

ACTIVO = 600


def _guardar_claude(rl):
    try:
        cuota.DIR.mkdir(parents=True, exist_ok=True)
        (cuota.DIR / "claude.json").write_text(json.dumps(
            {"actualizado": datetime.now(timezone.utc).isoformat(), "rate_limits": rl}), encoding="utf-8")
    except OSError:
        pass


def turnos_activos(sesion, ahora=None):
    ahora = ahora or time.time()
    salida = []
    for carpeta in sorted((turnos.ESTADO / turnos._limpio(sesion)).glob("*-*")):
        contador, rol = carpeta / "n", carpeta.name.split("-", 1)[0]
        if rol in turnos.LIMITES and contador.exists() and ahora - contador.stat().st_mtime < ACTIVO:
            salida.append(f"{rol} {contador.stat().st_size}/{turnos.limites(rol)[0]}")
    return " ".join(salida)


def linea(datos):
    partes = []
    modelo = (datos.get("model") or {}).get("display_name")
    if modelo:
        partes.append(modelo)
    uso = (datos.get("context_window") or {}).get("current_usage") or {}
    tokens = sum(uso.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    if tokens:
        partes.append(f"ctx {tokens / 1000:.0f}k")
    if datos.get("rate_limits"):
        _guardar_claude(datos["rate_limits"])
    pct = lambda v: "?" if v["queda"] is None else f"{v['queda']:.0f}"
    est = {"claude": cuota.claude(), "codex": cuota.codex(preguntar=False), "agy": cuota.antigravity(preguntar=False)}
    partes.append(" ".join(f"{n} {pct(d['5h'])}/{pct(d['semana'])}" for n, d in est.items()))
    activos = turnos_activos(datos.get("session_id"))
    if activos:
        partes.append(activos)
    return " | ".join(partes)


def main():
    crudo = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")  # PowerShell antepone BOM
    try:
        datos = json.loads(crudo or "{}")
    except ValueError:
        datos = {}
    sys.stdout.reconfigure(encoding="utf-8")
    print(linea(datos))


if __name__ == "__main__":
    main()
