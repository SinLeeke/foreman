"""Adapta PreToolUse y PostToolUse de Codex a los hooks de foreman."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__" and not os.environ.get("FOREMAN_ROL"):
    sys.exit(0)

import guarda  # noqa: E402
import turnos  # noqa: E402

RUTA_PARCHE = re.compile(r"\*\*\* (Add File|Delete File|Update File|Move to): (.+)")


def _encargo(transcript):
    # shortcut: depende del JSONL de Codex 0.172.0, si cambia se deniega sin asignación.
    if not transcript:
        return None
    try:
        with open(transcript, encoding="utf-8") as f:
            for linea in f:
                registro = json.loads(linea)
                if registro.get("type") != "event_msg":
                    continue
                evento = registro["payload"]
                if evento.get("type") == "user_message":
                    return evento["message"]
                if evento.get("type") == "item_completed":
                    item = evento["item"]
                    if item.get("type") == "UserMessage":
                        return "\n".join(c["text"] for c in item["content"] if c.get("type") == "text")
    except (OSError, ValueError, KeyError):
        return None
    return None


def _rutas(parche):
    if not isinstance(parche, str):
        return []
    rutas = []
    en_update = False
    for linea in parche.split("\n"):
        # Dentro de un Update, el espacio inicial indica contexto del archivo.
        m = RUTA_PARCHE.fullmatch(linea.rstrip() if en_update else linea.strip())
        if m:
            rutas.append(m[2])
            en_update = m[1] in ("Update File", "Move to")
    return rutas


def _revisar_parche(evento, rutas):
    encargo = _encargo(evento.get("transcript_path"))
    with tempfile.TemporaryDirectory() as tmp:
        # Guarda lee la primera línea de <transcript sin .jsonl>/subagents/agent-<id>.jsonl.
        transcript = Path(tmp) / "sesion.jsonl"
        registro = transcript.with_suffix("") / "subagents" / "agent-codex.jsonl"
        registro.parent.mkdir(parents=True)
        registro.write_text(json.dumps({"message": {"content": encargo}}) + "\n", encoding="utf-8")
        for ruta in rutas:
            salida = guarda.revisar(evento | {"transcript_path": str(transcript), "agent_id": "codex",
                                             "tool_input": {"file_path": ruta}})
            if salida:
                return salida
    return None


def adaptar(d, rol):
    if rol not in turnos.LIMITES:
        return None
    evento = d | {"agent_type": f"foreman:{rol}", "agent_id": d.get("agent_id") or "codex"}
    if evento["hook_event_name"] == "PostToolUse":
        return turnos.post(evento)
    if evento["hook_event_name"] != "PreToolUse":
        return None
    if evento["tool_name"] != "apply_patch":
        return turnos.pre(evento)

    rutas = _rutas((evento.get("tool_input") or {}).get("command"))
    equivalente = evento | {"tool_name": "Edit"}
    if rutas and all(turnos.TRASPASO.search(ruta) for ruta in rutas):
        equivalente["tool_input"] = {"file_path": rutas[0]}
    # Reserva un turno por llamada y revisa cada archivo antes de que se aplique el parche.
    bloqueo = turnos.pre(equivalente)
    if bloqueo:
        return bloqueo
    if not rutas:
        return guarda._denegar("Foreman no pudo identificar los archivos de apply_patch.")
    return _revisar_parche(evento, rutas)


def main():
    try:
        salida = adaptar(json.load(sys.stdin.buffer), os.environ["FOREMAN_ROL"])
    except (OSError, ValueError, KeyError) as error:
        # Codex continúa si el hook falla con un código distinto de 2.
        print(f"Foreman no pudo evaluar la llamada: {error}", file=sys.stderr)
        sys.exit(2)
    if salida:
        # Codex acepta el mismo hookSpecificOutput para denegaciones y avisos.
        print(json.dumps(salida))


if __name__ == "__main__":
    main()
