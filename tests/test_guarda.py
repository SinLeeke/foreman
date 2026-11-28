import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI.parent / "core" / "foreman" / "guarda.py"
sys.path.insert(0, str(SCRIPT.parent))
import guarda  # noqa: E402

ENCARGO = "Paso 3.\nARCHIVOS: src/a.py, `src/b.py`\nCAMBIO: guarda nula\nVERIFICAR: python -m pytest -q"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.transcript = self.raiz / "registros" / "sesion.jsonl"

    def encargo(self, contenido, agente="a1"):
        sub = self.transcript.with_suffix("") / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        linea = {"type": "user", "message": {"role": "user", "content": contenido}}
        (sub / f"agent-{agente}.jsonl").write_text(json.dumps(linea) + "\n{\"type\": \"assistant\"}\n", encoding="utf-8")

    def evento(self, ruta, herramienta="Edit", agente="foreman:builder"):
        return {"session_id": "s", "agent_id": "a1", "agent_type": agente, "cwd": str(self.raiz / "proyecto"),
                "transcript_path": str(self.transcript), "hook_event_name": "PreToolUse",
                "tool_name": herramienta, "tool_input": {"file_path": ruta}}

    def permitido(self, ruta, **kw):
        return guarda.revisar(self.evento(ruta, **kw)) is None


class Asignados(Base):
    def setUp(self):
        super().setUp()
        self.encargo(ENCARGO)

    def test_permite_los_asignados_relativos_o_absolutos(self):
        self.assertTrue(self.permitido("src/a.py"))
        self.assertTrue(self.permitido(str(self.raiz / "proyecto" / "src" / "b.py"), herramienta="Write"))
        self.assertTrue(self.permitido(str(self.raiz / "proyecto" / "SRC" / "A.py")) or sys.platform != "win32")

    def test_bloquea_un_archivo_no_asignado_y_dice_cuales_si(self):
        r = guarda.revisar(self.evento("src/c.py"))
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"], "deny")
        motivo = r["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("Permitidos: src/a.py, src/b.py", motivo)
        self.assertLess(len(motivo), 160)  # ~30 tokens

    def test_no_se_escapa_con_rutas_relativas(self):
        self.assertFalse(self.permitido("src/../src/c.py"))
        self.assertTrue(self.permitido("src/../src/a.py"))

    def test_el_traspaso_siempre_se_puede_escribir(self):
        self.assertTrue(self.permitido(".foreman/traspasos/paso-3.md", herramienta="Write"))

    def test_notebook(self):
        ev = self.evento("x")
        ev["tool_input"] = {"notebook_path": "src/c.ipynb"}
        self.assertIsNotNone(guarda.revisar(ev))


class SinAsignacion(Base):
    def test_sin_linea_archivos_deniega(self):
        self.encargo("Arregla lo que veas.")
        self.assertIn("no trae la línea ARCHIVOS", guarda.revisar(self.evento("src/a.py"))
                      ["hookSpecificOutput"]["permissionDecisionReason"])

    def test_sin_registro_deniega(self):
        self.assertFalse(self.permitido("src/a.py"))

    def test_contenido_en_bloques(self):
        self.encargo([{"type": "text", "text": ENCARGO}])
        self.assertTrue(self.permitido("src/a.py"))


class Alcance(Base):
    def test_no_toca_al_jefe_ni_a_agentes_ajenos(self):
        for agente in (None, "builder", "orquestar:builder"):
            self.assertTrue(self.permitido("cualquier/cosa.py", agente=agente))


class Cli(Base):
    def test_hook_por_stdin(self):
        self.encargo(ENCARGO)
        correr = lambda ruta: subprocess.run([sys.executable, str(SCRIPT)], capture_output=True,
                                             input=json.dumps(self.evento(ruta)).encode()).stdout.decode()
        self.assertEqual(correr("src/a.py"), "")
        self.assertEqual(json.loads(correr("src/c.py"))["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()


class BotDeOla(Base):
    """Un `claude -p` lanzado por ola.py: sin agent_id ni agent_type, con FOREMAN_ROL en el entorno."""

    def setUp(self):
        super().setUp()
        self.transcript.parent.mkdir(parents=True, exist_ok=True)
        lineas = [{"type": "summary"}, {"type": "user", "message": {"role": "user", "content": ENCARGO}}]
        self.transcript.write_text("\n".join(json.dumps(x) for x in lineas) + "\n", encoding="utf-8")

    def evento_bot(self, ruta):
        e = self.evento(ruta)
        del e["agent_id"], e["agent_type"]
        return e

    def test_con_foreman_rol_lee_el_encargo_de_la_sesion(self):
        from unittest import mock
        with mock.patch.dict("os.environ", {"FOREMAN_ROL": "builder"}):
            self.assertIsNone(guarda.revisar(self.evento_bot("src/a.py")))
            self.assertIn("Fuera de tus archivos", json.dumps(guarda.revisar(self.evento_bot("src/c.py")), ensure_ascii=False))

    def test_sin_foreman_rol_no_toca_la_sesion_normal(self):
        from unittest import mock
        with mock.patch.dict("os.environ", {"FOREMAN_ROL": ""}):
            self.assertIsNone(guarda.revisar(self.evento_bot("src/c.py")))
