import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
CORE = AQUI.parent / "core" / "foreman"
sys.path.insert(0, str(CORE))
import barra  # noqa: E402
import cuota  # noqa: E402
import turnos  # noqa: E402

# Salida real de `agy -p /usage` (27-11-2026)
USAGE_AGY = ("Gemini Models\tWeekly Limit Remaining\t97%\t2026-12-04T03:52:47Z\n"
             "Claude and GPT models\tWeekly Limit Remaining\t100%\t1970-01-01T00:00:00Z\n"
             "Claude and GPT models\tFive Hour Limit Remaining\t100%\t1970-01-01T00:00:00Z\n")
ANTES = 1795700000  # un momento anterior a los reinicios de USAGE_AGY y del fixture


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for p in (mock.patch.object(cuota, "DIR", self.tmp / "cuotas"),
                  mock.patch.object(cuota, "CLAUDE_ORQUESTAR", self.tmp / "orquestar.json"),
                  mock.patch.object(turnos, "ESTADO", self.tmp / "turnos"),
                  mock.patch.object(cuota, "_preguntar_codex", lambda: None)):
            p.start()
            self.addCleanup(p.stop)


class Ventana(unittest.TestCase):
    def test_reinicio_pasado_es_100(self):
        self.assertEqual(cuota.ventana(3, 1000, ahora=2000), {"queda": 100.0, "reinicio": None})

    def test_reinicio_futuro_y_formatos(self):
        self.assertEqual(cuota.ventana(36, 3000, ahora=2000), {"queda": 36.0, "reinicio": 3000})
        self.assertEqual(cuota.ventana(36, 1795752000000, ahora=2000)["reinicio"], 1795752000)  # milisegundos
        self.assertEqual(cuota.ventana(97, "1970-01-01T00:00:00Z")["reinicio"], None)  # sin iniciar
        self.assertIsNone(cuota.ventana(None)["queda"])


class Claude(Base):
    def guardar(self, ruta, usado5, usado7, edad=0):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"actualizado": "2026-11-27T03:52:03+00:00", "rate_limits": {
            "five_hour": {"used_percentage": usado5, "resets_at": 4000000000},
            "seven_day": {"used_percentage": usado7, "resets_at": 4000000000}}}), encoding="utf-8")
        os.utime(ruta, (time.time() - edad,) * 2)

    def test_lee_la_barra_mas_reciente(self):
        self.guardar(cuota.CLAUDE_ORQUESTAR, 64, 97, edad=100)
        self.guardar(cuota.DIR / "claude.json", 70, 98)
        c = cuota.claude()
        self.assertEqual((c["5h"]["queda"], c["semana"]["queda"], c["queda"]), (30.0, 2.0, 2.0))

    def test_usa_la_de_orquestar_si_no_hay_otra(self):
        self.guardar(cuota.CLAUDE_ORQUESTAR, 64, 97)
        self.assertEqual(cuota.claude()["semana"]["queda"], 3.0)

    def test_sin_datos(self):
        self.assertIsNone(cuota.claude()["queda"])


class Codex(Base):
    def test_fixture(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(AQUI / "fixtures")}):
            c = cuota.codex()
        self.assertEqual((c["5h"]["queda"], c["semana"]["queda"]), (86.0, 59.0))

    def test_ignora_premium_y_clasifica_por_duracion(self):
        dia = self.tmp / "codex" / "sessions" / "2026" / "11" / "27"
        dia.mkdir(parents=True)
        ev = lambda rl: json.dumps({"timestamp": "2026-11-27T10:00:00Z", "type": "event_msg",
                                    "payload": {"type": "token_count", "rate_limits": rl}})
        (dia / "rollout-x.jsonl").write_text("\n".join([
            ev({"limit_id": "codex", "primary": {"used_percent": 6.0, "window_minutes": 10080},
                "secondary": {"used_percent": 20.0, "window_minutes": 300}}),
            ev({"limit_id": "premium", "primary": None, "secondary": None})]), encoding="utf-8")
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.tmp / "codex")}):
            c = cuota.codex()
        self.assertEqual((c["5h"]["queda"], c["semana"]["queda"]), (80.0, 94.0))

    def test_prefiere_el_dato_en_vivo_del_app_server(self):
        vivo = cuota._ventanas_codex({"primary": {"usedPercent": 0, "windowDurationMins": 300, "resetsAt": 4000000000},
                                      "secondary": {"usedPercent": 16, "windowDurationMins": 10080,
                                                    "resetsAt": 4000000000}}, "codex app-server", int(time.time()))
        sin_sesiones = {"CODEX_HOME": str(self.tmp / "sin-sesiones")}
        with mock.patch.object(cuota, "_preguntar_codex", lambda: vivo), mock.patch.dict(os.environ, sin_sesiones):
            c = cuota.codex()
            self.assertEqual((c["5h"]["queda"], c["semana"]["queda"], c["fuente"]), (100.0, 84.0, "codex app-server"))
        no_preguntar = lambda: self.fail("no debe volver a preguntar")
        with mock.patch.object(cuota, "_preguntar_codex", no_preguntar), mock.patch.dict(os.environ, sin_sesiones):
            self.assertEqual(cuota.codex()["fuente"], "codex app-server")  # guardado 10 min

    def test_una_sesion_local_mas_nueva_gana(self):
        viejo = cuota._ventanas_codex({"primary": {"usedPercent": 50, "windowDurationMins": 300}},
                                      "codex app-server", 1700000000)  # 2023: anterior al fixture
        with mock.patch.object(cuota, "_preguntar_codex", lambda: viejo), \
                mock.patch.dict(os.environ, {"CODEX_HOME": str(AQUI / "fixtures")}):
            self.assertEqual(cuota.codex()["fuente"], "sesion de Codex")  # el fixture tiene hora posterior

    def test_sin_app_server_usa_la_sesion(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(AQUI / "fixtures")}):
            self.assertEqual(cuota.codex()["fuente"], "sesion de Codex")

    def test_sin_sesiones(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.tmp / "nada")}):
            self.assertIsNone(cuota.codex()["queda"])


class Antigravity(Base):
    def test_lee_la_salida_real(self):
        a = cuota.leer_usage_agy(USAGE_AGY, ahora=ANTES)
        self.assertEqual(a["semana"], {"queda": 97.0, "reinicio": 1796356367})
        self.assertIsNone(a["5h"]["queda"])  # agy no informa ventana de 5 h para Gemini
        self.assertEqual(a["queda"], 97.0)
        self.assertEqual((a["otros"]["5h"]["queda"], a["otros"]["semana"]["queda"]), (100.0, 100.0))

    def test_salida_sin_tabla(self):
        self.assertIsNone(cuota.leer_usage_agy("I don't have access to run /usage"))

    def test_guarda_y_no_vuelve_a_preguntar_dentro_de_10_min(self):
        llamadas = []
        falso = lambda: llamadas.append(1) or cuota.leer_usage_agy(USAGE_AGY, ahora=ANTES)
        with mock.patch.object(cuota, "_preguntar_agy", falso):
            cuota.antigravity()
            cuota.antigravity()
            self.assertEqual(len(llamadas), 1)
            cuota.antigravity(refrescar=True)
            self.assertEqual(len(llamadas), 2)

    def test_la_barra_no_pregunta(self):
        with mock.patch.object(cuota, "_preguntar_agy", lambda: self.fail("no debe llamar a agy")):
            self.assertIsNone(cuota.antigravity(preguntar=False)["queda"])


class Barra(Base):
    ENTRADA = {"session_id": "s1", "model": {"display_name": "Opus 5.5"},
               "context_window": {"current_usage": {"input_tokens": 2000, "cache_creation_input_tokens": 1500,
                                                    "cache_read_input_tokens": 80500, "output_tokens": 900}},
               "rate_limits": {"five_hour": {"used_percentage": 67, "resets_at": 4000000000},
                               "seven_day": {"used_percentage": 97, "resets_at": 4000000000}}}

    def test_linea_y_guarda_la_cuota_de_claude(self):
        for i in range(3):
            turnos.pre({"session_id": "s1", "agent_id": "a1", "agent_type": "foreman:scout", "tool_use_id": f"t{i}"})
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(AQUI / "fixtures")}):
            texto = barra.linea(self.ENTRADA)
        self.assertEqual(texto, "Opus 5.5 | ctx 84k | claude 33/3 codex 86/59 agy ?/? | scout 3/15")
        self.assertEqual(cuota.claude()["semana"]["queda"], 3.0)

    def test_sin_datos_no_revienta(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.tmp / "nada")}):
            self.assertEqual(barra.linea({}), "claude ?/? codex ?/? agy ?/?")

    def test_turnos_viejos_no_se_muestran(self):
        turnos.pre({"session_id": "s1", "agent_id": "a1", "agent_type": "foreman:builder", "tool_use_id": "t"})
        self.assertEqual(barra.turnos_activos("s1", ahora=time.time() + 601), "")
        self.assertEqual(barra.turnos_activos("s1"), "builder 1/30")


class Cli(unittest.TestCase):
    def test_barra_por_stdin_sin_datos(self):
        r = subprocess.run([sys.executable, str(CORE / "barra.py")], input=b"{}", capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("claude", r.stdout.decode())

    def test_barra_con_bom_de_powershell(self):
        r = subprocess.run([sys.executable, str(CORE / "barra.py")], capture_output=True,
                           input=b'\xef\xbb\xbf{"model": {"display_name": "Opus 5.5"}}\r\n')
        self.assertTrue(r.stdout.decode().startswith("Opus 5.5 | "), r.stdout)


if __name__ == "__main__":
    unittest.main()
