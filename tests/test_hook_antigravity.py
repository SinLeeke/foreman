import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI.parent / "core" / "foreman" / "hook_antigravity.py"
sys.path.insert(0, str(SCRIPT.parent))
import hook_antigravity  # noqa: E402
import turnos  # noqa: E402

ENCARGO = "Paso 1.\nARCHIVOS: src/permitido.py, `src/otro.py`\nCAMBIO: ajustar"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        p = mock.patch.object(turnos, "ESTADO", self.raiz / "estado")
        p.start()
        self.addCleanup(p.stop)

    def evento_agy(self, nombre_tool="edit_file", args=None, hook_event="PreToolUse",
                   conv_id="conv-1", tool_id="toolu_01", last_user_input=ENCARGO,
                   transcript_path=""):
        return {
            "conversationId": conv_id,
            "workspacePaths": [str(self.raiz / "proyecto")],
            "transcriptPath": transcript_path,
            "artifactDirectoryPath": str(self.raiz / "artifacts"),
            "modelName": "gemini-4-hydrogen-low",
            "lastUserInput": last_user_input,
            "hookEventName": hook_event,
            "cwd": str(self.raiz / "proyecto"),
            "stepIdx": 1,
            "toolCall": {
                "id": tool_id,
                "name": nombre_tool,
                "args": args if args is not None else {"Path": "src/permitido.py"},
            },
        }


class SinForemanRol(Base):
    def test_permite_todo_sin_tocar_estado(self):
        env_sin_rol = {k: v for k, v in os.environ.items() if k != "FOREMAN_ROL"}
        with mock.patch.dict(os.environ, env_sin_rol, clear=True):
            ev = self.evento_agy("write_file", {"Path": "src/prohibido.py"}, last_user_input="")
            self.assertEqual(hook_antigravity.ejecutar(["guarda"], ev), {"decision": "allow"})
            self.assertEqual(hook_antigravity.ejecutar(["turnos", "pre"], ev), {"decision": "allow"})
            self.assertEqual(
                hook_antigravity.ejecutar(["turnos", "post"], self.evento_agy(hook_event="PostToolUse")),
                {},
            )
            self.assertFalse((self.raiz / "estado").exists())


class GuardaAntigravity(Base):
    def test_permite_archivo_asignado(self):
        with mock.patch.dict(os.environ, {"FOREMAN_ROL": "builder"}):
            ev = self.evento_agy("edit_file", {"Path": "src/permitido.py"})
            self.assertEqual(hook_antigravity.ejecutar(["guarda"], ev), {"decision": "allow"})

    def test_bloquea_archivo_no_asignado(self):
        with mock.patch.dict(os.environ, {"FOREMAN_ROL": "builder"}):
            ev = self.evento_agy("write_file", {"Path": "src/no_asignado.py"})
            r = hook_antigravity.ejecutar(["guarda"], ev)
            self.assertEqual(r["decision"], "deny")
            self.assertIn("Permitidos: src/permitido.py, src/otro.py", r["reason"])

    def test_lee_encargo_desde_transcript_antigravity(self):
        transcript = self.raiz / "transcript.jsonl"
        lineas = [
            json.dumps({"step_index": 0, "type": "USER_INPUT", "content": ENCARGO}),
            json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "content": "ok"}),
        ]
        transcript.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"FOREMAN_ROL": "builder"}):
            # Aunque lastUserInput haya cambiado en un turno posterior, prevalece el encargo inicial.
            ev_ok = self.evento_agy("replace_file_content", {"TargetFile": "src/otro.py"},
                                    last_user_input="sigue", transcript_path=str(transcript))
            ev_bad = self.evento_agy("replace_file_content", {"TargetFile": "src/ajeno.py"},
                                     last_user_input="sigue", transcript_path=str(transcript))
            self.assertEqual(hook_antigravity.ejecutar(["guarda"], ev_ok), {"decision": "allow"})
            self.assertEqual(hook_antigravity.ejecutar(["guarda"], ev_bad)["decision"], "deny")

    def test_siempre_permite_traspaso(self):
        with mock.patch.dict(os.environ, {"FOREMAN_ROL": "builder"}):
            ev = self.evento_agy("write_file", {"Path": ".foreman/traspasos/paso-1.md"}, last_user_input="")
            self.assertEqual(hook_antigravity.ejecutar(["guarda"], ev), {"decision": "allow"})


class TurnosAntigravity(Base):
    def test_bloquea_al_pasarse_del_tope_de_turnos(self):
        env = {
            "FOREMAN_ROL": "builder",
            "CLAUDE_PLUGIN_OPTION_LIMITE_BUILDER": "2",
            "CLAUDE_PLUGIN_OPTION_EXTENSION": "0",
        }
        with mock.patch.dict(os.environ, env):
            for i in range(2):
                ev_pre = self.evento_agy("run_command", {"CommandLine": "echo ok"}, tool_id=f"t{i}")
                self.assertEqual(hook_antigravity.ejecutar(["turnos", "pre"], ev_pre), {"decision": "allow"})
                ev_post = self.evento_agy("run_command", {"CommandLine": "echo ok"},
                                          hook_event="PostToolUse", tool_id=f"t{i}")
                self.assertEqual(hook_antigravity.ejecutar(["turnos", "post"], ev_post), {})
            bloqueado = hook_antigravity.ejecutar(
                ["turnos", "pre"],
                self.evento_agy("run_command", {"CommandLine": "echo extra"}, tool_id="t2"),
            )
            self.assertEqual(bloqueado["decision"], "deny")
            self.assertIn("Sin turnos", bloqueado["reason"])
            # Incluso sin turnos, deja escribir el traspaso.
            traspaso = hook_antigravity.ejecutar(
                ["turnos", "pre"],
                self.evento_agy("write_file", {"Path": ".foreman/traspasos/paso-1.md"}, tool_id="t3"),
            )
            self.assertEqual(traspaso, {"decision": "allow"})


class CliAntigravity(Base):
    def test_invocacion_por_stdin(self):
        env = {**os.environ, "FOREMAN_ROL": "builder", "TEMP": str(self.raiz), "TMP": str(self.raiz)}
        ev_ok = self.evento_agy("edit_file", {"Path": "src/permitido.py"})
        ev_bad = self.evento_agy("edit_file", {"Path": "src/bloqueado.py"})
        correr = lambda ev: json.loads(
            subprocess.run(
                [sys.executable, str(SCRIPT), "guarda"],
                input=json.dumps(ev).encode(),
                capture_output=True,
                env=env,
                check=True,
            ).stdout.decode()
        )
        self.assertEqual(correr(ev_ok), {"decision": "allow"})
        self.assertEqual(correr(ev_bad)["decision"], "deny")


if __name__ == "__main__":
    unittest.main()
