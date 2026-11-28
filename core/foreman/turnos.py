"""Contador de turnos por subagente de foreman: avisos al 60/80/100 %, extension unica y bloqueo.

Hooks de Claude Code (plugins/foreman/hooks/hooks.json), con el JSON del evento por stdin:
  python turnos.py pre    PreToolUse: reserva el turno; pasado limite + extension, deniega todo salvo el traspaso
  python turnos.py post   PostToolUse y PostToolUseFailure: avisa al 60/80/100 % segun el turno reservado

Solo cuenta subagentes de este plugin (agent_type "foreman:<rol>"). El jefe y los agentes del
usuario o de otros plugins no se tocan, aunque se llamen igual.
Limites: userConfig limite_<rol> y extension (Claude los exporta como CLAUDE_PLUGIN_OPTION_<CLAVE>).
Un turno aqui es una llamada a herramienta; maxTurns del agente queda como red de seguridad.
"""
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

LIMITES = {"scout": 15, "builder": 30, "arquitecto": 10}
EXTENSION = 0.5
ESTADO = Path(tempfile.gettempdir()) / "foreman-turnos"
TRASPASO = re.compile(r"(^|[\\/])\.foreman[\\/]traspasos[\\/][^\\/]+\.md$")
VALIDAR = re.compile(r'^python3?\s+"?[^"&|;<>`$]*traspaso\.py"?\s+validar\s+"?[^"&|;<>`$]+"?$')


def _opcion(clave, defecto):
    try:
        return float(os.environ[f"CLAUDE_PLUGIN_OPTION_{clave.upper()}"])
    except (KeyError, ValueError):
        return defecto


def limites(rol):
    lim = max(1, int(_opcion(f"limite_{rol}", LIMITES[rol])))
    return lim, math.ceil(lim * max(0.0, _opcion("extension", EXTENSION)))


def _rol(d):
    plugin, _, rol = (d.get("agent_type") or "").rpartition(":")
    if plugin == "foreman" and rol in LIMITES:
        return rol
    # Bot de una ola (`claude -p` lanzado por ola.py): no es subagente, pero trae FOREMAN_ROL en el entorno.
    env = os.environ.get("FOREMAN_ROL", "")
    return env if not d.get("agent_type") and env in LIMITES else None


def _limpio(s):
    return re.sub(r"[^\w-]", "_", str(s))


def _dir(d, rol):
    # <sesion>/<rol>-<agente>: barra.py lee el rol del nombre de la carpeta.
    return ESTADO / _limpio(d.get("session_id")) / f"{rol}-{_limpio(d.get('agent_id'))}"


def pre(d):
    """Reserva el numero de turno al pedir la herramienta: las llamadas en paralelo de un mismo
    mensaje llegan aqui antes de que termine la primera, asi que contar en post deja pasar de mas."""
    rol = _rol(d)
    if not rol:
        return None
    carpeta = _dir(d, rol)
    carpeta.mkdir(parents=True, exist_ok=True)
    with open(carpeta / "n", "ab") as fh:  # un byte por llamada; append + tell en el mismo proceso
        fh.write(b".")
        n = fh.tell()
    lim, ext = limites(rol)
    if n <= lim + ext:
        (carpeta / f"{_limpio(d.get('tool_use_id'))}.n").write_text(str(n))
        return None
    herramienta, entrada = d.get("tool_name"), d.get("tool_input") or {}
    if herramienta in ("Read", "Write", "Edit") and TRASPASO.search(str(entrada.get("file_path", ""))):
        return None
    if herramienta == "Bash" and VALIDAR.match(str(entrada.get("command", "")).strip()):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": f"Sin turnos ({lim}+{ext}). Solo puedes escribir "
                                                               "el traspaso en .foreman/traspasos/ y responder."}}


def post(d):
    """Avisa con el numero que reservo pre para esta llamada (tambien en PostToolUseFailure)."""
    rol = _rol(d)
    if not rol:
        return None
    reserva = _dir(d, rol) / f"{_limpio(d.get('tool_use_id'))}.n"
    if not reserva.exists():
        return None
    n = int(reserva.read_text())
    reserva.unlink(missing_ok=True)
    lim, ext = limites(rol)
    if n == lim:
        texto = (f"Límite de {lim} turnos alcanzado. Extensión única de {ext}: verifica y escribe el traspaso."
                 if ext else "Límite de turnos alcanzado: escribe el traspaso y termina.")
    elif n in (math.ceil(lim * 0.6), math.ceil(lim * 0.8)) and n < lim:
        texto = f"Quedan {lim - n} turnos: cierra con verificación y traspaso."
    else:
        return None
    return {"hookSpecificOutput": {"hookEventName": d.get("hook_event_name", "PostToolUse"),
                                   "additionalContext": texto}}


def main(argv):
    if argv not in (["pre"], ["post"]):
        sys.exit(__doc__)
    salida = (pre if argv[0] == "pre" else post)(json.load(sys.stdin.buffer))
    if salida:
        print(json.dumps(salida))


if __name__ == "__main__":
    main(sys.argv[1:])
