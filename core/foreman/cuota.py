"""Cuota que le queda a Claude, Codex y Antigravity (porcentaje restante por ventana).

  python cuota.py               JSON: {proveedor: {"5h": {queda, reinicio}, "semana": {...}, "queda", ...}}
  python cuota.py --tabla       una fila por proveedor
  python cuota.py --refrescar   vuelve a preguntar a Codex y a agy aunque el dato guardado sea reciente

Fuentes (archivos locales y la propia CLI; nunca credenciales):
  claude       rate_limits que Claude Code pasa a la barra de estado. Lo guarda barra.py en
               ~/.foreman/cuotas/claude.json; tambien se lee el de orquestar-agentes (~/.orquestar), el mas nuevo.
  codex        `codex app-server`, metodo account/rateLimits/read (lo mismo que /status), guardado 10 min en
               ~/.foreman/cuotas/codex.json; si no responde, los rate_limits de la ultima sesion en ~/.codex/sessions.
  antigravity  `agy -p /usage` (local, no llama al modelo), guardado 10 min en ~/.foreman/cuotas/antigravity.json.
               "antigravity" es la cuota de Gemini; la de Claude y GPT dentro de agy va en "otros".
reinicio es epoch en segundos. queda = None significa sin dato.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

DIR = Path.home() / ".foreman" / "cuotas"
CLAUDE_ORQUESTAR = Path.home() / ".orquestar" / "cuotas" / "claude.json"
VIGENCIA = 600  # s que vale un dato pedido a una CLI
COLA_CODEX = 256 * 1024  # los rate_limits recientes estan al final; las sesiones pueden pesar MB


def _epoch(valor):
    if valor in (None, "", 0):
        return None
    if isinstance(valor, (int, float)):
        return int(valor / 1000 if valor > 1e12 else valor) or None
    try:
        e = int(datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None
    return e if e > 0 else None


def ventana(queda, reinicio=None, ahora=None):
    reinicio = _epoch(reinicio)
    if reinicio and reinicio <= (ahora or time.time()):
        return {"queda": 100.0, "reinicio": None}  # la ventana ya se reinicio
    return {"queda": None if queda is None else max(0.0, round(float(queda), 1)), "reinicio": reinicio}


def _proveedor(cinco, semana, fuente, actualizado, **extra):
    conocidos = [v["queda"] for v in (cinco, semana) if v["queda"] is not None]
    return {"5h": cinco, "semana": semana, "queda": min(conocidos) if conocidos else None,
            "fuente": fuente, "actualizado": actualizado, **extra}


def _sin_dato(fuente):
    return _proveedor(ventana(None), ventana(None), fuente, None)


def _leer_json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def claude(ahora=None):
    rutas = [p for p in (DIR / "claude.json", CLAUDE_ORQUESTAR) if p.exists()]
    datos = _leer_json(max(rutas, key=lambda p: p.stat().st_mtime)) if rutas else None
    if not datos or not datos.get("rate_limits"):
        return _sin_dato("sin datos: la barra de estado aun no paso rate_limits")
    rl = datos["rate_limits"]
    v = lambda k: ventana(None if (rl.get(k) or {}).get("used_percentage") is None
                          else 100 - rl[k]["used_percentage"], (rl.get(k) or {}).get("resets_at"), ahora)
    return _proveedor(v("five_hour"), v("seven_day"), "barra de estado", _epoch(datos.get("actualizado")))


def _sesiones_codex(base, maximo=15):
    """Las sesiones mas recientes, recorriendo AAAA/MM/DD de la mas nueva hacia atras."""
    dias = []
    for anio in sorted((p for p in base.iterdir() if p.is_dir()), reverse=True):
        for mes in sorted((p for p in anio.iterdir() if p.is_dir()), reverse=True):
            dias += sorted((p for p in mes.iterdir() if p.is_dir()), reverse=True)
            if len(dias) >= 3:
                break
        if len(dias) >= 3:
            break
    archivos = [f for d in dias[:3] for f in d.glob("rollout-*.jsonl")]
    return sorted(archivos, key=lambda p: p.stat().st_mtime, reverse=True)[:maximo]


def _rate_limits_codex(ruta):
    with open(ruta, "rb") as f:
        f.seek(max(0, f.seek(0, 2) - COLA_CODEX))
        lineas = f.read().decode("utf-8", errors="replace").splitlines()
    for linea in reversed(lineas):
        if '"rate_limits"' not in linea:
            continue
        try:
            o = json.loads(linea)
        except ValueError:
            continue  # la primera linea de la cola puede venir cortada
        rl = (o.get("payload") or {}).get("rate_limits") or {}
        # Hay rate_limits de otros limites ("premium") sin ventanas: no son la cuota de Codex.
        if rl.get("limit_id", "codex") == "codex" and (rl.get("primary") or rl.get("secondary")):
            return rl, _epoch(o.get("timestamp"))
    return None, None


def _ventanas_codex(rl, fuente, momento, ahora=None):
    """Acepta el formato de las sesiones (used_percent) y el del app-server (usedPercent)."""
    cinco = semana = ventana(None)
    for v in (rl.get("primary"), rl.get("secondary")):
        usado = (v or {}).get("used_percent", (v or {}).get("usedPercent"))
        if usado is None:
            continue
        w = ventana(100 - usado, v.get("resets_at", v.get("resetsAt")), ahora)
        # Se clasifica por duracion: la semanal a veces llega como primary.
        if (v.get("window_minutes") or v.get("windowDurationMins") or 0) > 360:
            semana = w
        else:
            cinco = w
    return _proveedor(cinco, semana, fuente, momento)


def _preguntar_codex():
    """Lo mismo que muestra /status, en vivo: `codex app-server` por stdio, metodo account/rateLimits/read."""
    exe = shutil.which("codex")
    if not exe:
        return None
    pedido = "\n".join(json.dumps(o) for o in (
        {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "foreman", "version": "0.1.0"}}},
        {"method": "initialized"}, {"id": 2, "method": "account/rateLimits/read"})) + "\n"
    try:
        p = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        p.stdin.write(pedido)
        p.stdin.flush()
        fin = time.time() + 20
        while time.time() < fin:  # el servidor no se cierra solo: se lee hasta la respuesta 2
            linea = p.stdout.readline()
            if not linea:
                break
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            if o.get("id") == 2:
                rl = (o.get("result") or {}).get("rateLimits")
                return _ventanas_codex(rl, "codex app-server", int(time.time())) if rl else None
    except OSError:
        pass
    finally:
        p.kill()
    return None


def _codex_sesiones(ahora=None):
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    if not base.is_dir():
        return _sin_dato("sin sesiones de Codex")
    for ruta in _sesiones_codex(base):
        rl, momento = _rate_limits_codex(ruta)
        if rl:
            return _ventanas_codex(rl, "sesion de Codex", momento, ahora)
    return _sin_dato("sin rate_limits en las sesiones recientes de Codex")


def codex(refrescar=False, preguntar=True, ahora=None):
    """En vivo por el app-server (guardado 10 min); si no responde, la ultima sesion local."""
    guardado = _leer_json(DIR / "codex.json")
    viejo = not guardado or time.time() - (guardado.get("actualizado") or 0) > VIGENCIA
    if preguntar and (refrescar or viejo):
        nuevo = _preguntar_codex()
        if nuevo:
            DIR.mkdir(parents=True, exist_ok=True)
            (DIR / "codex.json").write_text(json.dumps(nuevo), encoding="utf-8")
            guardado = nuevo
    local = _codex_sesiones(ahora)
    if not guardado or (local["actualizado"] or 0) > (guardado.get("actualizado") or 0):
        return local  # una sesion local posterior al ultimo dato en vivo es mas fresca
    for k in ("5h", "semana"):
        guardado[k] = ventana(guardado[k]["queda"], guardado[k]["reinicio"], ahora)
    return guardado


def leer_usage_agy(texto, ahora=None):
    """Interpreta `agy -p /usage`: grupo <TAB> ventana <TAB> NN% <TAB> reinicio ISO."""
    grupos = {"gemini": {}, "otros": {}}
    for linea in texto.splitlines():
        partes = [p.strip() for p in linea.split("\t")]
        if len(partes) < 4 or not partes[2].endswith("%"):
            continue
        clave = "semana" if "week" in partes[1].lower() else "5h" if "five" in partes[1].lower() else None
        if clave:
            grupo = "gemini" if "gemini" in partes[0].lower() else "otros"
            grupos[grupo][clave] = ventana(float(partes[2].rstrip("%")), partes[3], ahora)
    if not grupos["gemini"] and not grupos["otros"]:
        return None
    g, o = grupos["gemini"], grupos["otros"]
    otros = _proveedor(o.get("5h", ventana(None)), o.get("semana", ventana(None)), "agy /usage", int(time.time()))
    return _proveedor(g.get("5h", ventana(None)), g.get("semana", ventana(None)), "agy /usage",
                      int(time.time()), otros=otros)


def _preguntar_agy():
    exe = shutil.which("agy")
    if not exe:
        return None
    try:
        # Lista de argumentos, sin shell: Git Bash convertiria "/usage" en una ruta y agy se lo mandaria al modelo.
        r = subprocess.run([exe, "-p", "/usage", "--print-timeout", "30s"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60, cwd=tempfile.gettempdir())
    except (OSError, subprocess.SubprocessError):
        return None
    return leer_usage_agy(r.stdout)


def antigravity(refrescar=False, preguntar=True):
    guardado = _leer_json(DIR / "antigravity.json")
    viejo = not guardado or time.time() - (guardado.get("actualizado") or 0) > VIGENCIA
    if preguntar and (refrescar or viejo):
        nuevo = _preguntar_agy()
        if nuevo:
            DIR.mkdir(parents=True, exist_ok=True)
            (DIR / "antigravity.json").write_text(json.dumps(nuevo), encoding="utf-8")
            guardado = nuevo
    if not guardado:
        return _sin_dato("agy no respondio /usage")
    # Revalida las ventanas guardadas: puede que alguna ya se haya reiniciado.
    for d in (guardado, guardado.get("otros") or {}):
        for k in ("5h", "semana"):
            if k in d:
                d[k] = ventana(d[k]["queda"], d[k]["reinicio"])
    return guardado


def estado(refrescar=False):
    return {"claude": claude(), "codex": codex(refrescar), "antigravity": antigravity(refrescar)}


def _fmt(v):
    queda = "?" if v["queda"] is None else f"{v['queda']:g}%"
    hora = datetime.fromtimestamp(v["reinicio"]).strftime(" (%d-%m %H:%M)") if v["reinicio"] else ""
    return f"{queda}{hora}"


def tabla(est):
    filas = [f"{'proveedor':<12} {'queda 5h':<22} {'queda semana':<22} fuente"]
    for prov, d in est.items():
        hora = datetime.fromtimestamp(d["actualizado"]).strftime(" %d-%m %H:%M") if d.get("actualizado") else ""
        filas.append(f"{prov:<12} {_fmt(d['5h']):<22} {_fmt(d['semana']):<22} {d['fuente']}{hora}")
    return "\n".join(filas)


def main(argv):
    if set(argv) - {"--tabla", "--refrescar"}:
        sys.exit(__doc__)
    est = estado(refrescar="--refrescar" in argv)
    print(tabla(est) if "--tabla" in argv else json.dumps(est))


if __name__ == "__main__":
    main(sys.argv[1:])
