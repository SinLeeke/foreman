import os
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "core" / "foreman"))
import medir  # noqa: E402
import registro  # noqa: E402


def fila(prov, brazo, resuelta, tarea="t1", **tok):
    return {"tarea": tarea, "proveedor": prov, "brazo": brazo, "resuelta": resuelta,
            "regresion": False, **registro._vacio(prov) | {"proveedor": prov} | tok}


class Ponderado(unittest.TestCase):
    def test_claude_cobra_1h_mas_caro_que_5m(self):
        r = fila("claude", "A", True, entrada=100, cache_leida=1000, cache_escrita=400, cache_escrita_1h=100, salida=10)
        # 100 + 0,1*1000 + 1,25*300 (5 min) + 2*100 (1 h) + 5*10
        self.assertAlmostEqual(medir.ponderado(r), 100 + 100 + 375 + 200 + 50)

    def test_codex(self):
        r = fila("codex", "A", True, entrada=3000, cache_leida=19000, salida=500, razonamiento=200)
        self.assertAlmostEqual(medir.ponderado(r), 3000 + 950 + 2500)  # razonamiento ya va en salida


class Resumir(unittest.TestCase):
    def test_costo_por_resuelta_incluye_fallidas_y_compara_con_A(self):
        filas = [fila("codex", "A", True, entrada=1000), fila("codex", "A", False, entrada=1000),
                 fila("codex", "B", True, entrada=500), fila("codex", "B", True, entrada=500)]
        s = {x["brazo"]: x for x in medir.resumir(filas)}
        self.assertEqual(s["A"]["costo_por_resuelta"], 2000)
        self.assertEqual(s["B"]["costo_por_resuelta"], 500)
        self.assertAlmostEqual(s["B"]["vs_A"], 0.25)
        self.assertIsNone(s["A"]["vs_A"])

    def test_sin_resueltas_no_divide_por_cero(self):
        s = medir.resumir([fila("claude", "A", False, entrada=10)])[0]
        self.assertIsNone(s["costo_por_resuelta"])

    def test_sin_verificar_compara_por_mediana(self):
        filas = [fila("claude", "A", None, entrada=100), fila("claude", "B", None, entrada=80)]
        s = {x["brazo"]: x for x in medir.resumir(filas)}
        self.assertAlmostEqual(s["B"]["vs_A"], 0.8)

    def test_no_mezcla_proveedores_ni_tareas(self):
        filas = [fila("claude", "A", True, entrada=100), fila("codex", "B", True, entrada=10),
                 fila("codex", "A", True, tarea="t2", entrada=10)]
        self.assertTrue(all(x["vs_A"] is None for x in medir.resumir(filas)))


class CostoEnVentana(unittest.TestCase):
    def test_puntos_de_5h_por_resuelta_con_fallidas(self):
        filas = [fila("codex", "A", True, consumo_5h=3, consumo_semana=1),
                 fila("codex", "A", False, consumo_5h=2, consumo_semana=0),
                 fila("codex", "B", True, consumo_5h=1, consumo_semana=0),
                 fila("codex", "B", True, consumo_5h=1, consumo_semana=1)]
        s = {x["brazo"]: x for x in medir.resumir(filas)}
        self.assertEqual((s["A"]["unidad"], s["A"]["costo_por_resuelta"], s["A"]["consumo_5h_total"]),
                         ("puntos de 5 h", 5, 5))
        self.assertEqual(s["B"]["costo_por_resuelta"], 1)
        self.assertAlmostEqual(s["B"]["vs_A"], 0.2)

    def test_no_compara_unidades_distintas(self):
        filas = [fila("codex", "A", True, consumo_5h=3), fila("codex", "B", True, entrada=10)]
        s = {x["brazo"]: x for x in medir.resumir(filas)}
        self.assertEqual(s["B"]["unidad"], "tokens ponderados")
        self.assertIsNone(s["B"]["vs_A"])


class Calidad(unittest.TestCase):
    def test_separa_codigo_de_pruebas(self):
        for ruta in ("tests/test_more.py", "pkg/tests/x.py", "test_a.py", "src/a_test.py", "test/b.js"):
            self.assertTrue(medir.es_prueba(ruta), ruta)
        for ruta in ("more_itertools/more.py", "src/testing_utils.py", "docs/versions.rst"):
            self.assertFalse(medir.es_prueba(ruta), ruta)

    def test_poca_robustez_no_cuenta_como_calidad(self):
        filas = [fila("codex", "A", True, consumo_5h=1, robustez_ok=5, robustez_total=5),
                 fila("codex", "A", True, consumo_5h=1, robustez_ok=3, robustez_total=5),
                 fila("codex", "B", True, consumo_5h=2, robustez_ok=5, robustez_total=5)]
        s = {x["brazo"]: x for x in medir.resumir(filas)}
        self.assertEqual((s["A"]["resueltas"], s["A"]["con_calidad"], s["A"]["robustez"]), (2, 1, "8/10"))
        self.assertEqual((s["A"]["costo_por_resuelta"], s["A"]["costo_por_calidad"]), (1, 2))
        self.assertEqual(s["B"]["vs_A"], 1)  # mismo costo por tarea con calidad, aunque A parezca mas barato

    def test_robustez_cuenta_pruebas_pasadas(self):
        with tempfile.TemporaryDirectory() as d:
            tarea, wd = Path(d) / "tarea", Path(d) / "wd"
            (tarea / "extra").mkdir(parents=True)
            (wd / "tests").mkdir(parents=True)
            (wd / "tests" / "__init__.py").write_text("")
            (tarea / "extra" / "test_extra_x.py").write_text(
                "from unittest import TestCase\n\nclass T(TestCase):\n"
                "    def test_bien(self):\n        pass\n\n"
                "    def test_mal(self):\n        for i in range(3):\n"
                "            with self.subTest(i=i):\n                self.assertLess(i, 1)\n")
            self.assertEqual(medir._robustez(tarea, wd), (1, 2))
            self.assertEqual(medir._robustez(Path(d) / "sin-extra", wd), (None, None))


class Exportar(unittest.TestCase):
    def test_copia_la_base_sin_historial(self):
        with tempfile.TemporaryDirectory() as d:
            repo, wd = Path(d) / "repo", Path(d) / "wd"
            g = lambda *a, c=repo: subprocess.run(["git", "-C", str(c), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                                  check=True, capture_output=True, text=True).stdout.strip()
            repo.mkdir()
            g("init", "-q")
            (repo / "a.py").write_text("x = 1\n")
            g("add", "-A"), g("commit", "-qm", "base")
            base = g("rev-parse", "HEAD")
            (repo / "a.py").write_text("x = 2  # el arreglo\n")
            g("commit", "-qam", "arreglo")
            wd.mkdir()
            medir._exportar(repo, base, wd)
            self.assertEqual((wd / "a.py").read_text(), "x = 1\n")
            self.assertEqual(g("log", "--all", "--oneline", c=wd).count("\n"), 0)  # un solo commit
            self.assertNotIn("arreglo", g("log", "--all", "--format=%s", c=wd))


class SalidaDeCodex(unittest.TestCase):
    def test_encuentra_la_sesion_desde_el_jsonl_de_exec(self):
        salida = 'Reading additional input from stdin...\n{"type":"thread.started","thread_id":"hilo-prueba"}\n{"type":"turn.started"}\n'
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(AQUI / "fixtures")}):
            self.assertEqual(medir._registro("codex", salida)["turnos"], 2)

    def test_sin_hilo_es_error(self):
        with self.assertRaises(ValueError):
            medir._registro("codex", "algo salio mal\n")


if __name__ == "__main__":
    unittest.main()
