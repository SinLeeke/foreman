import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core" / "foreman"))
import enrutar  # noqa: E402

TODOS = {"claude", "codex", "antigravity"}


def prov(cinco, semana):
    v = lambda q: {"queda": q, "reinicio": None}
    conocidos = [q for q in (cinco, semana) if q is not None]
    return {"5h": v(cinco), "semana": v(semana), "queda": min(conocidos) if conocidos else None}


def cuotas(claude=(80, 80), codex=(80, 80), antigravity=(80, 80)):
    return {"claude": prov(*claude), "codex": prov(*codex), "antigravity": prov(*antigravity)}


def elegir(rol, dificultad="media", est=None, habilitados=TODOS, confirmada=False):
    return enrutar.elegir(rol, dificultad, est or cuotas(), habilitados, TODOS, confirmada)


class Dificultad(unittest.TestCase):
    def test_cada_nivel_usa_sus_modelos(self):
        self.assertEqual(elegir("builder", "baja")["modelo"], "gpt-6-luna")
        self.assertEqual(elegir("builder", "media")["modelo"], "gpt-6.1-terra")
        self.assertEqual(elegir("builder", "alta", confirmada=True)["modelo"], "opus")
        self.assertEqual(elegir("arquitecto")["modelo"], "opus")

    def test_scout_siempre_es_baja(self):
        r = elegir("scout", "alta")
        self.assertEqual((r["dificultad"], r["modelo"]), ("baja", "gpt-6-luna"))

    def test_alta_exige_confirmacion(self):
        r = elegir("builder", "alta")
        self.assertIsNone(r["proveedor"])
        self.assertIn("--confirmada", r["aviso"])

    def test_alta_nunca_usa_modelos_de_media(self):
        r = elegir("builder", "alta", cuotas(claude=(5, 80), codex=(5, 80)), confirmada=True)
        self.assertIsNone(r["proveedor"])  # Sonnet o Terra no reemplazan a Opus o Sol


class Cuota(unittest.TestCase):
    def test_gana_el_que_tiene_mas_cuota(self):
        r = elegir("builder", "media", cuotas(claude=(90, 20), codex=(60, 70), antigravity=(50, 50)))
        self.assertEqual((r["proveedor"], r["modelo"], r["esfuerzo"]), ("codex", "gpt-6.1-terra", "medium"))

    def test_excluye_bajo_el_umbral_de_5h(self):
        r = elegir("builder", "media", cuotas(claude=(14, 99), codex=(16, 16), antigravity=(15, 15)))
        self.assertEqual(r["proveedor"], "codex")  # 16 gana a 15; claude excluido con 14 en 5 h
        self.assertIn("claude (sonnet): queda 14% en 5 h (< 15%)", r["descartados"])

    def test_excluye_bajo_el_umbral_semanal(self):
        # Tu caso real del 27-11: Claude con 99 % en 5 h pero 3 % en la semana.
        r = elegir("builder", "media", cuotas(claude=(99, 3), codex=(100, 84)), habilitados={"claude", "codex"})
        self.assertEqual(r["proveedor"], "codex")
        self.assertIn("claude (sonnet): queda 3% en la semana (< 10%)", r["descartados"])

    def test_sin_dato_no_excluye_pero_va_al_final(self):
        r = elegir("builder", "media", cuotas(claude=(None, None), codex=(20, 20), antigravity=(None, 40)))
        self.assertEqual(r["proveedor"], "antigravity")  # 40 > 20; claude sin dato queda al final
        r = elegir("builder", "media", cuotas(claude=(None, None), codex=(5, 5), antigravity=(5, 5)))
        self.assertEqual((r["proveedor"], r["queda"]), ("claude", None))

    def test_empate_respeta_el_orden_de_la_tabla(self):
        self.assertEqual(elegir("builder", "baja")["proveedor"], "codex")

    def test_nadie_con_cuota(self):
        r = elegir("builder", "media", cuotas(claude=(1, 1), codex=(1, 1), antigravity=(1, 1)))
        self.assertIsNone(r["proveedor"])
        self.assertEqual(len(r["descartados"]), 3)


class Habilitados(unittest.TestCase):
    def test_antigravity_deshabilitado_no_se_elige_aunque_tenga_cuota(self):
        r = elegir("builder", "baja", cuotas(codex=(20, 20), antigravity=(100, 100)), habilitados={"claude", "codex"})
        self.assertEqual(r["proveedor"], "codex")
        self.assertIn("antigravity (gemini-4-hydrogen-low): no habilitado", r["descartados"])

    def test_haiku_solo_si_luna_e_hydrogen_quedan_descartados(self):
        r = elegir("scout", est=cuotas(claude=(80, 80), codex=(5, 50)), habilitados={"claude", "codex"})
        self.assertEqual((r["proveedor"], r["modelo"]), ("claude", "haiku"))
        self.assertEqual(len(r["descartados"]), 2)

    def test_cli_no_instalada(self):
        r = enrutar.elegir("builder", "media", cuotas(claude=(10, 10)), TODOS, {"claude", "antigravity"})
        self.assertEqual(r["proveedor"], "antigravity")
        self.assertIn("codex (gpt-6.1-terra): CLI no instalada", r["descartados"])


if __name__ == "__main__":
    unittest.main()
