"""cuota.py de la skill: lee la cuota de Gemini desde `agy -p /usage` y una marca manual manda sobre ella."""
import importlib.util
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

# Nombre propio: core/foreman tambien tiene un modulo "cuota" y la suite lo importa primero.
ARCHIVO = Path(__file__).resolve().parents[1] / "skill-actual" / "scripts" / "cuota.py"
if ARCHIVO.exists():
    _spec = importlib.util.spec_from_file_location("cuota_skill", ARCHIVO)
    cuota = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(cuota)
    FUTURO = (cuota.ahora() + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    USAGE = (f"Gemini Models\tWeekly Limit Remaining\t95%\t{FUTURO}\n"
             f"Gemini Models\tFive Hour Limit Remaining\t81%\t{FUTURO}\n"
             "Claude and GPT models\tWeekly Limit Remaining\t100%\t1970-01-01T00:00:00Z\n")


@unittest.skipUnless(ARCHIVO.exists(), "skill-actual/ es local y no se versiona")
class UsageAgy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = mock.patch.object(cuota, "DIR_CUOTAS", Path(self.tmp.name))
        self.dir.start()

    def tearDown(self):
        self.dir.stop()
        self.tmp.cleanup()

    def test_lee_lo_que_queda_de_gemini_e_ignora_otros_grupos(self):
        v = cuota.leer_usage_agy(USAGE)
        self.assertEqual((v["5h"]["queda"], v["semana"]["queda"]), (81.0, 95.0))
        self.assertIsNone(cuota.leer_usage_agy("texto sin tabla"))

    def test_usa_agy_y_lo_guarda_en_cache(self):
        with mock.patch.object(cuota, "_preguntar_agy", return_value=USAGE) as preguntar:
            self.assertEqual(cuota.cuota_antigravity()["5h"]["queda"], 81.0)
            cuota.cuota_antigravity()
        self.assertEqual(preguntar.call_count, 1)  # la segunda lectura sale de la cache

    def test_marca_manual_manda(self):
        cuota.marcar("antigravity", 5, False, None, False)
        with mock.patch.object(cuota, "_preguntar_agy", return_value=USAGE) as preguntar:
            self.assertEqual(cuota.cuota_antigravity()["5h"]["queda"], 5.0)
        preguntar.assert_not_called()

    def test_sin_agy_queda_sin_dato(self):
        with mock.patch.object(cuota, "_preguntar_agy", return_value=None):
            self.assertIsNone(cuota.cuota_antigravity()["5h"]["queda"])


if __name__ == "__main__":
    unittest.main()
