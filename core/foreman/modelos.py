"""Modelos que ofrece cada CLI, para que el usuario elija a mano quien hace scout, builder o arquitecto.

  python modelos.py            una linea por modelo: proveedor, id, esfuerzos
  python modelos.py --json

Fuentes (locales, sin credenciales):
  codex        ~/.codex/models_cache.json, que la propia CLI mantiene (solo los modelos visibles)
  antigravity  `agy models`; en agy el esfuerzo va dentro del id (gemini-4-neon-medium)
  claude       los alias que acepta `claude --model`; el esfuerzo va aparte con --effort
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ESFUERZOS_CLAUDE = ["low", "medium", "high", "xhigh", "max"]
CLAUDE = [{"id": a, "nombre": n, "esfuerzos": ESFUERZOS_CLAUDE}
          for a, n in (("haiku", "Claude Haiku"), ("sonnet", "Claude Sonnet"), ("opus", "Claude Opus"))]


def leer_cache_codex(texto):
    """Modelos visibles de models_cache.json: [{id, nombre, esfuerzos}]."""
    salida = []
    for m in json.loads(texto).get("models", []):
        if m.get("visibility") != "list":
            continue
        niveles = m.get("supported_reasoning_levels") or []
        salida.append({"id": m["slug"], "nombre": m.get("display_name") or m["slug"],
                       "esfuerzos": [n["effort"] if isinstance(n, dict) else n for n in niveles]})
    return salida


def codex():
    cache = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "models_cache.json"
    try:
        return leer_cache_codex(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return []


def leer_agy_models(texto):
    """Salida de `agy models`: id <TAB> nombre, una por linea (la primera es un aviso)."""
    return [{"id": a.strip(), "nombre": b.strip(), "esfuerzos": []}
            for a, sep, b in (linea.partition("\t") for linea in texto.splitlines()) if sep and a.strip()]


def antigravity():
    exe = shutil.which("agy")
    if not exe:
        return []
    try:
        r = subprocess.run([exe, "models"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60, cwd=tempfile.gettempdir())
    except (OSError, subprocess.SubprocessError):
        return []
    return leer_agy_models(r.stdout)


def catalogo():
    return {"claude": CLAUDE if shutil.which("claude") else [], "codex": codex(), "antigravity": antigravity()}


def interpretar(spec):
    """'proveedor:modelo[:esfuerzo]' -> (proveedor, modelo, esfuerzo o None)."""
    partes = [p.strip() for p in spec.split(":")]
    if len(partes) not in (2, 3) or not all(partes):
        raise ValueError(f"usa proveedor:modelo[:esfuerzo], no {spec!r}")
    return partes[0], partes[1], partes[2] if len(partes) == 3 else None


def validar(prov, modelo, esfuerzo, cat):
    """Motivo por el que la eleccion no sirve, o None si sirve."""
    if prov not in cat:
        return f"proveedor desconocido: {prov} (claude, codex o antigravity)"
    modelos = {m["id"]: m for m in cat[prov]}
    if not modelos:
        return f"no se pudo leer la lista de modelos de {prov} (la CLI no esta o no respondio)"
    if modelo not in modelos:
        return f"{prov} no ofrece {modelo}; disponibles: {', '.join(modelos)}"
    niveles = modelos[modelo]["esfuerzos"]
    if esfuerzo and not niveles:
        return f"en {prov} el esfuerzo va dentro del id del modelo; quita :{esfuerzo}"
    if esfuerzo and esfuerzo not in niveles:
        return f"{modelo} no acepta esfuerzo {esfuerzo}; acepta: {', '.join(niveles)}"
    return None


def main(argv):
    cat = catalogo()
    if "--json" in argv:
        print(json.dumps(cat, ensure_ascii=False))
        return
    for prov, modelos in cat.items():
        for m in modelos:
            print(f"{prov:12} {m['id']:32} {' '.join(m['esfuerzos']) or '(esfuerzo en el id)'}")
        if not modelos:
            print(f"{prov:12} (sin datos: la CLI no esta instalada o no respondio)")


if __name__ == "__main__":
    main(sys.argv[1:])
