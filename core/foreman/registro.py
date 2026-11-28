"""Normaliza el uso de tokens de una corrida de Claude Code o de Codex a un registro comun.

Convenciones del registro:
- entrada = tokens de entrada NO cacheados (Codex los incluye en input_tokens; aqui se restan).
- razonamiento es parte de salida en ambos proveedores; se informa aparte, no se suma.
- cache_escrita es el total; cache_escrita_1h es la parte con TTL de 1 h (solo Claude).

Uso:
  python registro.py claude <salida de claude -p --output-format json>
  python registro.py codex  <sesion .jsonl | id del hilo>
"""
import json
import os
import sys
from pathlib import Path

CAMPOS = ("entrada", "cache_leida", "cache_escrita", "cache_escrita_1h", "salida", "razonamiento")


def _vacio(proveedor):
    return {"proveedor": proveedor, "sesion": None, "modelos": [], "esfuerzo": None, "turnos": 0,
            **dict.fromkeys(CAMPOS, 0), "duracion_ms": None,
            "ventana_5h_inicio": None, "ventana_5h_fin": None, "semanal_fin": None, "error": False}


def de_claude(d: dict) -> dict:
    """Lee el JSON final de `claude -p --output-format json`. modelUsage incluye a los subagentes."""
    r = _vacio("claude")
    r.update(sesion=d.get("session_id"), turnos=d.get("num_turns") or 0,
             duracion_ms=d.get("duration_ms"), error=bool(d.get("is_error")))
    por_modelo = d.get("modelUsage") or {}
    r["modelos"] = sorted(por_modelo)
    for m in por_modelo.values():
        r["entrada"] += m.get("inputTokens", 0)
        r["cache_leida"] += m.get("cacheReadInputTokens", 0)
        r["cache_escrita"] += m.get("cacheCreationInputTokens", 0)
        r["cache_escrita_1h"] += m.get("cacheCreationEphemeral1hInputTokens", 0)
        r["salida"] += m.get("outputTokens", 0)
        r["razonamiento"] += m.get("thinkingTokens", 0)
    return r


def de_antigravity(d: dict) -> dict:
    """Lee el JSON final de `agy -p --output-format json` (usage con input/output/thinking/cache_read)."""
    r = _vacio("antigravity")
    u = d.get("usage") or {}
    dur = d.get("duration_seconds")
    r.update(sesion=d.get("conversation_id"), turnos=d.get("num_turns") or 0,
             duracion_ms=round(dur * 1000) if dur is not None else None, error=d.get("status") not in (None, "SUCCESS"),
             entrada=u.get("input_tokens", 0), cache_leida=u.get("cache_read_tokens", 0),
             salida=u.get("output_tokens", 0), razonamiento=u.get("thinking_tokens", 0))
    return r


def de_codex(ruta) -> dict:
    """Lee un archivo de sesion de Codex (~/.codex/sessions/.../rollout-*.jsonl).

    Suma token_usage_record (uno por solicitud al modelo): el ultimo token_count se queda corto
    en sesiones con compactacion.
    """
    r = _vacio("codex")
    u = dict.fromkeys(("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                       "output_tokens", "reasoning_output_tokens"), 0)
    modelos, esfuerzos, ventanas = set(), [], []
    iniciadas = completadas = 0
    duracion = 0
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            o = json.loads(linea)
            t, p = o.get("type"), o.get("payload") or {}
            if t == "session_meta":
                r["sesion"] = p.get("id")
            elif t == "turn_context":
                modelos.add(p.get("model"))
                esfuerzos.append(p.get("effort"))
            elif t == "token_usage_record":
                r["turnos"] += 1
                for k in u:
                    u[k] += (p.get("usage") or {}).get(k, 0)
            elif p.get("type") == "token_count":
                lim = p.get("rate_limits") or {}
                # Hay token_count de otros limites ("premium") con primary nulo: no son la ventana de Codex.
                if lim.get("limit_id") == "codex" and lim.get("primary"):
                    ventanas.append((lim["primary"].get("used_percent"),
                                     (lim.get("secondary") or {}).get("used_percent")))
            elif p.get("type") == "task_started":
                iniciadas += 1
            elif p.get("type") == "task_complete":
                completadas += 1
                duracion += p.get("duration_ms") or 0
    r.update(entrada=u["input_tokens"] - u["cached_input_tokens"], cache_leida=u["cached_input_tokens"],
             cache_escrita=u["cache_write_input_tokens"], salida=u["output_tokens"],
             razonamiento=u["reasoning_output_tokens"], modelos=sorted(m for m in modelos if m),
             esfuerzo=esfuerzos[-1] if esfuerzos else None, duracion_ms=duracion,
             error=iniciadas != completadas)
    if ventanas:
        # shortcut: el primer token_count llega tras la primera solicitud, asi que fin - inicio subestima
        # la ventana consumida; usar /status antes y despues cuando exista cuota.py.
        r.update(ventana_5h_inicio=ventanas[0][0], ventana_5h_fin=ventanas[-1][0], semanal_fin=ventanas[-1][1])
    return r


def buscar_sesion_codex(hilo: str) -> Path:
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    hallados = sorted(base.rglob(f"rollout-*{hilo}.jsonl"))
    if not hallados:
        raise FileNotFoundError(f"no hay sesion de Codex para el hilo {hilo} en {base}")
    return hallados[-1]


def main(argv):
    if len(argv) != 2 or argv[0] not in ("claude", "codex"):
        sys.exit(__doc__)
    proveedor, arg = argv
    if proveedor == "claude":
        r = de_claude(json.loads(Path(arg).read_text(encoding="utf-8-sig")))
    else:
        r = de_codex(arg if Path(arg).is_file() else buscar_sesion_codex(arg))
    print(json.dumps(r))


if __name__ == "__main__":
    main(sys.argv[1:])
