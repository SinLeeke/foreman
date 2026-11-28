import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI.parent / "core" / "foreman" / "turnos.py"
sys.path.insert(0, str(SCRIPT.parent))
import turnos  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(turnos, "ESTADO", Path(self.tmp.name))
        p.start()
        self.addCleanup(p.stop)
        self.env = mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_LIMITE_BUILDER": "5",
                                                "CLAUDE_PLUGIN_OPTION_EXTENSION": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def evento(self, nombre, herramienta="Bash", agente="foreman:builder", id_uso="t", **entrada):
        return {"session_id": "s1", "agent_id": "a1", "agent_type": agente, "hook_event_name": nombre,
                "tool_name": herramienta, "tool_use_id": id_uso, "tool_input": entrada or {"command": "ls"}}

    def turno(self, evento_post="PostToolUse", **kw):
        """Un turno completo: PreToolUse y, si no se deniega, PostToolUse."""
        kw["id_uso"] = uuid.uuid4().hex
        bloqueo = turnos.pre(self.evento("PreToolUse", **kw))
        if bloqueo:
            return "bloqueado", bloqueo
        aviso = turnos.post(self.evento(evento_post, **kw))
        return ("aviso", aviso) if aviso else ("ok", None)


class PruebaDeLaEspecificacion(Base):
    def test_limite_5_da_3_avisos_y_bloquea_el_sexto(self):
        resultados = [self.turno() for _ in range(6)]
        self.assertEqual([r[0] for r in resultados], ["ok", "ok", "aviso", "aviso", "aviso", "bloqueado"])
        textos = [r[1]["hookSpecificOutput"]["additionalContext"] for r in resultados if r[0] == "aviso"]
        self.assertEqual(textos[:2], ["Quedan 2 turnos: cierra con verificación y traspaso.",
                                      "Quedan 1 turnos: cierra con verificación y traspaso."])
        self.assertTrue(all(len(t) < 90 for t in textos), textos)  # ~15 tokens por aviso
        self.assertEqual(resultados[5][1]["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_8_llamadas_en_paralelo_ejecutan_5(self):
        # Caso real: el modelo pidio 8 Grep en un solo mensaje; todos los pre llegan antes que los post.
        ids = [f"t{i}" for i in range(8)]
        bloqueos = [turnos.pre(self.evento("PreToolUse", id_uso=i)) for i in ids]
        avisos = [turnos.post(self.evento("PostToolUse", id_uso=i)) for i, b in zip(ids, bloqueos) if not b]
        self.assertEqual([b is None for b in bloqueos], [True] * 5 + [False] * 3)
        self.assertEqual(sum(1 for a in avisos if a), 3)


class Extension(Base):
    def test_extension_del_50_por_ciento(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_EXTENSION": "0.5"}):
            resultados = [self.turno()[0] for _ in range(9)]
        # 5 + ceil(2.5) = 8 turnos; el noveno se bloquea
        self.assertEqual(resultados, ["ok", "ok", "aviso", "aviso", "aviso", "ok", "ok", "ok", "bloqueado"])

    def test_aviso_del_limite_anuncia_la_extension(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_EXTENSION": "0.5"}):
            avisos = [r[1] for r in (self.turno() for _ in range(5)) if r[1]]
        self.assertIn("Extensión única de 3", avisos[-1]["hookSpecificOutput"]["additionalContext"])

    def test_limites_por_defecto_y_valores_invalidos(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_LIMITE_SCOUT": "abc"}, clear=True):
            self.assertEqual(turnos.limites("scout"), (15, 8))
            self.assertEqual(turnos.limites("builder"), (30, 15))


class Bloqueo(Base):
    def setUp(self):
        super().setUp()
        for _ in range(5):
            self.turno()

    def permitido(self, **kw):
        return turnos.pre(self.evento("PreToolUse", **kw)) is None

    def test_deja_escribir_y_validar_el_traspaso(self):
        self.assertTrue(self.permitido(herramienta="Write", file_path=r"C:\repo\.foreman\traspasos\paso-3.md"))
        self.assertTrue(self.permitido(herramienta="Edit", file_path="/repo/.foreman/traspasos/paso-3.md"))
        self.assertTrue(self.permitido(herramienta="Read", file_path=".foreman/traspasos/paso-3.md"))
        self.assertTrue(self.permitido(command='python "C:/foreman/core/foreman/traspaso.py" validar .foreman/traspasos/p.md'))

    def test_bloquea_todo_lo_demas(self):
        self.assertFalse(self.permitido(herramienta="Write", file_path="src/app.py"))
        self.assertFalse(self.permitido(herramienta="Write", file_path=".foreman/traspasos/../../src/app.md"))
        self.assertFalse(self.permitido(herramienta="Grep", pattern="x"))
        self.assertFalse(self.permitido(command="python core/foreman/traspaso.py validar p.md && rm -rf src"))
        self.assertFalse(self.permitido(command="python traspaso.py validar $(rm x)"))


class Alcance(Base):
    def test_no_cuenta_al_jefe_ni_a_agentes_ajenos(self):
        for agente in (None, "builder", "orquestar:builder", "foreman:otro"):
            for _ in range(10):
                self.assertEqual(self.turno(agente=agente)[0], "ok", agente)

    def test_cada_subagente_tiene_su_contador(self):
        for _ in range(5):
            self.turno()
        otro = self.evento("PreToolUse")
        otro["agent_id"] = "a2"
        self.assertIsNone(turnos.pre(otro))

    def test_las_fallas_cuentan_y_avisan(self):
        resultados = [self.turno(evento_post="PostToolUseFailure")[0] for _ in range(6)]
        self.assertEqual(resultados, ["ok", "ok", "aviso", "aviso", "aviso", "bloqueado"])

    def test_post_sin_reserva_no_avisa(self):
        self.assertIsNone(turnos.post(self.evento("PostToolUse", id_uso="nunca-pedido")))


class Cli(Base):
    def test_hook_por_stdin(self):
        env = {**os.environ, "TEMP": self.tmp.name, "TMP": self.tmp.name}
        sesion = f"cli-{uuid.uuid4().hex}"
        hook = lambda modo, ev: subprocess.run([sys.executable, str(SCRIPT), modo], input=json.dumps(ev).encode(),
                                               capture_output=True, env=env).stdout.decode()
        salidas = []
        for i in range(6):
            ev = self.evento("PreToolUse", id_uso=f"c{i}") | {"session_id": sesion}
            bloqueo = hook("pre", ev)
            salidas.append(bloqueo or hook("post", ev | {"hook_event_name": "PostToolUse"}))
        self.assertEqual(salidas[:2], ["", ""])
        self.assertEqual(json.loads(salidas[2])["hookSpecificOutput"]["additionalContext"],
                         "Quedan 2 turnos: cierra con verificación y traspaso.")
        self.assertEqual(json.loads(salidas[5])["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
