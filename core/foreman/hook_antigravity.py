"""Traductor de hooks de Antigravity (agy) para turnos.py y guarda.py de foreman.

Convierte el payload JSON (camelCase) que Antigravity envia por stdin al formato
que ya consumen turnos.py y guarda.py, y traduce la respuesta al contrato de
Antigravity ({"decision": "allow"|"deny", "reason": ...} en PreToolUse, {} en PostToolUse).

Solo actua cuando FOREMAN_ROL esta definida en el entorno; sin ella permite todo
sin tocar estado ni leer registros, para nunca interferir con la sesion del usuario.

Uso:
  python hook_antigravity.py turnos pre
  python hook_antigravity.py turnos post
  python hook_antigravity.py guarda
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guarda  # noqa: E402
import turnos  # noqa: E402

HERRAMIENTAS = {
    "read_file": "Read",
    "view_file": "Read",
    "write_file": "Write",
    "write_to_file": "Write",
    "edit_file": "Edit",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "Edit",
    "run_command": "Bash",
}
CLAVES_RUTA = ("Path", "TargetFile", "AbsolutePath", "file_path", "path")
CLAVES_COMANDO = ("CommandLine", "command")


def _agente_foreman():
    rol = os.environ.get("FOREMAN_ROL", "").strip()
    if not rol:
        return None
    return rol if rol.startswith("foreman:") else f"foreman:{rol}"


def _primera_clave(d, claves):
    for k in claves:
        if k in d and d[k] is not None:
            return d[k]
    return None


def traducir_entrada(ev, agente, evento_defecto="PreToolUse"):
    tc = ev.get("toolCall") or {}
    nombre_agy = tc.get("name") or ""
    args = tc.get("args") or {}
    entrada = dict(args)
    ruta = _primera_clave(args, CLAVES_RUTA)
    if ruta is not None:
        entrada["file_path"] = ruta
    comando = _primera_clave(args, CLAVES_COMANDO)
    if comando is not None:
        entrada["command"] = comando
    conv_id = ev.get("conversationId") or "default"
    workspaces = ev.get("workspacePaths") or []
    cwd = ev.get("cwd") or (workspaces[0] if workspaces else os.getcwd())
    return {
        "session_id": os.environ.get("FOREMAN_SESION") or conv_id,
        "agent_id": os.environ.get("FOREMAN_AGENTE") or conv_id,
        "agent_type": agente,
        "hook_event_name": ev.get("hookEventName") or evento_defecto,
        "tool_name": HERRAMIENTAS.get(nombre_agy, nombre_agy),
        "tool_use_id": tc.get("id") or f"step-{ev.get('stepIdx', 0)}",
        "tool_input": entrada,
        "cwd": cwd,
        "transcript_path": ev.get("transcriptPath") or "",
    }


def _encargo_agy(ev):
    ruta = ev.get("transcriptPath")
    if ruta:
        try:
            with open(ruta, encoding="utf-8") as fh:
                for linea in fh:
                    linea = linea.strip()
                    if not linea:
                        continue
                    obj = json.loads(linea)
                    if obj.get("type") == "USER_INPUT" and isinstance(obj.get("content"), str):
                        return obj["content"]
        except (OSError, ValueError, AttributeError):
            pass
    ultimo = ev.get("lastUserInput")
    return ultimo if isinstance(ultimo, str) and ultimo else None


def traducir_salida_pre(salida):
    if not salida:
        return {"decision": "allow"}
    hso = salida.get("hookSpecificOutput") or {}
    if hso.get("permissionDecision") == "deny":
        return {"decision": "deny", "reason": hso.get("permissionDecisionReason", "")}
    return {"decision": "allow"}


def ejecutar(argv, ev):
    if argv not in (["turnos", "pre"], ["turnos", "post"], ["guarda"]):
        raise ValueError(__doc__)
    es_post = argv == ["turnos", "post"]
    agente = _agente_foreman()
    if not agente:
        return {} if es_post else {"decision": "allow"}
    d = traducir_entrada(ev, agente, "PostToolUse" if es_post else "PreToolUse")
    if argv == ["turnos", "pre"]:
        return traducir_salida_pre(turnos.pre(d))
    if es_post:
        turnos.post(d)
        return {}
    texto = _encargo_agy(ev)
    if not texto:
        d["transcript_path"] = ""
        return traducir_salida_pre(guarda.revisar(d))
    with tempfile.TemporaryDirectory() as tmp:
        sesion = Path(tmp) / "sesion.jsonl"
        sub = sesion.with_suffix("") / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        linea = {"type": "user", "message": {"role": "user", "content": texto}}
        (sub / f"agent-{d['agent_id']}.jsonl").write_text(json.dumps(linea) + "\n", encoding="utf-8")
        d["transcript_path"] = str(sesion)
        return traducir_salida_pre(guarda.revisar(d))


def main(argv):
    if argv not in (["turnos", "pre"], ["turnos", "post"], ["guarda"]):
        sys.exit(__doc__)
    ev = json.load(sys.stdin.buffer)
    print(json.dumps(ejecutar(argv, ev)))


if __name__ == "__main__":
    main(sys.argv[1:])
