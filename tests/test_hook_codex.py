import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "core" / "foreman" / "hook_codex.py"
sys.path.insert(0, str(SCRIPT.parent))
import hook_codex  # noqa: E402
import turnos  # noqa: E402


class HookCodex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.transcript = self.raiz / "rollout.jsonl"
        self.encargo({"type": "user_message", "message": "Encargo del jefe.\nARCHIVOS: src/a.py"})
        parche = mock.patch.object(turnos, "ESTADO", self.raiz / "turnos")
        parche.start()
        self.addCleanup(parche.stop)

    def encargo(self, payload):
        lineas = [{"type": "session_meta", "payload": {}}, {"type": "event_msg", "payload": payload}]
        self.transcript.write_text("\n".join(map(json.dumps, lineas)) + "\n", encoding="utf-8")

    def evento(self, herramienta="Bash", comando="Get-Location", id_uso="call_1"):
        return {"session_id": "019a7d20-264d-7082-91c6-7174b54f25d3", "turn_id": "turn_1",
                "transcript_path": str(self.transcript), "cwd": str(self.raiz), "model": "gpt-6-luna",
                "permission_mode": "dontAsk", "hook_event_name": "PreToolUse", "tool_name": herramienta,
                "tool_use_id": id_uso, "tool_input": {"command": comando}}

    def parche(self, hunks):
        return self.evento("apply_patch", f"*** Begin Patch\n{hunks}\n*** End Patch")

    def motivo(self, salida):
        datos = salida["hookSpecificOutput"]
        self.assertEqual(datos["hookEventName"], "PreToolUse")
        self.assertEqual(datos["permissionDecision"], "deny")
        return datos["permissionDecisionReason"]

    def test_permite_archivo_asignado(self):
        evento = self.parche("*** Add File: src/a.py\n+contenido")
        self.assertIsNone(hook_codex.adaptar(evento, "builder"))

    def test_permite_archivo_asignado_en_transcript_paginado(self):
        self.encargo({"type": "item_completed", "item": {"type": "UserMessage", "content": [
            {"type": "text", "text": "Encargo del jefe.\nARCHIVOS: src/a.py"}]}})
        evento = self.parche("*** Add File: src/a.py\n+contenido") | {"agent_id": "agente"}
        self.assertIsNone(hook_codex.adaptar(evento, "builder"))

    def test_bloquea_archivo_no_asignado_en_parche_multiple(self):
        evento = self.parche("*** Add File: src/a.py\n+contenido\n*** Delete File: src/b.py")
        self.assertIn("Fuera de tus archivos. Permitidos: src/a.py",
                      self.motivo(hook_codex.adaptar(evento, "builder")))

    def test_bloquea_destino_no_asignado_al_mover(self):
        evento = self.parche("*** Update File: src/a.py\n*** Move to: src/b.py\n@@\n-a\n+b")
        self.assertIn("Fuera de tus archivos", self.motivo(hook_codex.adaptar(evento, "builder")))

    def test_cuenta_por_llamada_avisa_y_bloquea_pasado_el_tope(self):
        opciones = {"CLAUDE_PLUGIN_OPTION_LIMITE_BUILDER": "1", "CLAUDE_PLUGIN_OPTION_EXTENSION": "0"}
        with mock.patch.dict(os.environ, opciones):
            pre = self.evento()
            self.assertIsNone(hook_codex.adaptar(pre, "builder"))
            post = pre | {"hook_event_name": "PostToolUse", "tool_response": "ok"}
            aviso = hook_codex.adaptar(post, "builder")["hookSpecificOutput"]
            self.assertEqual(aviso["hookEventName"], "PostToolUse")
            self.assertIn("Límite de turnos alcanzado", aviso["additionalContext"])
            self.assertIn("Sin turnos (1+0)", self.motivo(hook_codex.adaptar(self.evento(id_uso="call_2"), "builder")))
            traspaso = self.parche("*** Add File: .foreman/traspasos/paso.md\n+Listo.")
            self.assertIsNone(hook_codex.adaptar(traspaso, "builder"))

    def test_sin_rol_sale_sin_leer_stdin(self):
        env = {k: v for k, v in os.environ.items() if k != "FOREMAN_ROL"}
        ejecucion = subprocess.run([sys.executable, str(SCRIPT)], env=env, input=b"no es JSON", capture_output=True)
        self.assertEqual((ejecucion.returncode, ejecucion.stdout, ejecucion.stderr), (0, b"", b""))
