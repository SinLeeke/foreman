"""Guarda de archivos asignados: un subagente de foreman solo edita los archivos de su paso.

Hook PreToolUse de Claude Code (Edit, Write, MultiEdit, NotebookEdit), con el JSON del evento por stdin:
  python guarda.py

El encargo que el jefe da al subagente lleva una linea "ARCHIVOS: ruta1, ruta2" (rutas relativas a la
raiz del proyecto). El hook la lee del primer mensaje del registro del subagente, asi que funciona con
varios builders en paralelo. El traspaso en .foreman/traspasos/ siempre se puede escribir.
Si el encargo no trae ARCHIVOS, se deniega toda edicion: mejor fallar a la vista que editar sin guarda.
No cubre escrituras por Bash (sed -i, >): eso lo frena la regla del agente, no este hook.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from turnos import TRASPASO, _rol  # noqa: E402

LINEA = re.compile(r"^\s*ARCHIVOS:\s*(.*)$", re.MULTILINE)


def _primer_mensaje(ruta):
    """Primer mensaje del usuario en un registro .jsonl de Claude Code (el encargo)."""
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            e = json.loads(linea)
            if e.get("type", "user") == "user" and isinstance(e.get("message"), dict):
                return e["message"].get("content")
    return None


def _encargo(d):
    # shortcut: depende del formato del registro de Claude Code 2.1.332 (<sesion>/subagents/agent-<id>.jsonl para
    # subagentes; la sesion misma para un bot de ola sin agent_id); si cambia, la guarda deniega todo y el mensaje lo dice.
    sesion = Path(d.get("transcript_path") or "")
    ruta = sesion.with_suffix("") / "subagents" / f"agent-{d.get('agent_id')}.jsonl" if d.get("agent_id") else sesion
    try:
        contenido = _primer_mensaje(ruta)
    except (OSError, ValueError, AttributeError):
        return None
    if isinstance(contenido, list):
        contenido = "\n".join(c.get("text", "") for c in contenido if isinstance(c, dict))
    return contenido if isinstance(contenido, str) else None


def asignados(texto):
    m = LINEA.search(texto or "")
    if not m:
        return None
    return [a.strip().strip("`'\"") for a in m.group(1).split(",") if a.strip().strip("`'\"")]


def _normal(ruta, base):
    return os.path.normcase(os.path.abspath(os.path.join(base, ruta)))


def _denegar(motivo):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": motivo}}


def revisar(d):
    if not _rol(d):
        return None
    entrada = d.get("tool_input") or {}
    destino = str(entrada.get("file_path") or entrada.get("notebook_path") or "")
    if TRASPASO.search(destino):
        return None
    lista = asignados(_encargo(d))
    if lista is None:
        return _denegar("El encargo no trae la línea ARCHIVOS: no puedes editar. Escribe el traspaso y pide la asignación.")
    base = d.get("cwd") or os.getcwd()
    if _normal(destino, base) in {_normal(a, base) for a in lista}:
        return None
    return _denegar(f"Fuera de tus archivos. Permitidos: {', '.join(lista)}. Si necesitas otro, anótalo en Dudas del traspaso.")


def main():
    salida = revisar(json.load(sys.stdin.buffer))
    if salida:
        print(json.dumps(salida))


if __name__ == "__main__":
    main()
