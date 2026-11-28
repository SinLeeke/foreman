import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CORE = AQUI.parent / "core"
sys.path.insert(0, str(CORE / "foreman"))
import esquemas  # noqa: E402
import traspaso  # noqa: E402

VALIDO = """# Traspaso paso-3

## Hecho
- Agregada guarda nula en parsear() de src/lector.py

## Pendiente

## Decisiones
- Se devuelve None en vez de lanzar: lo exige el llamador en api.py

## Descartado
- Validar en api.py: duplicaba la guarda en 3 llamadores

## Dudas

## Evidencia
- comando: python -m pytest tests/test_lector.py -q
- resultado: 4 passed
- diff: +6 -1
"""


def con(texto, viejo, nuevo):
    assert viejo in texto
    return texto.replace(viejo, nuevo)


class Valido(unittest.TestCase):
    def test_traspaso_completo(self):
        self.assertEqual(traspaso.validar(VALIDO), [])

    def test_la_plantilla_es_valida(self):
        texto = (CORE / "plantillas" / "traspaso.md").read_text(encoding="utf-8")
        self.assertEqual(traspaso.validar(texto), [])

    def test_lee_los_campos(self):
        dato, errores = traspaso.leer(VALIDO)
        self.assertEqual(errores, [])
        self.assertEqual(dato["pendiente"], [])
        self.assertEqual(dato["evidencia"]["diff"], "+6 -1")

    def test_las_lineas_vacias_no_cuentan(self):
        self.assertEqual(traspaso.validar(VALIDO.replace("\n", "\n\n\n")), [])


class SinEvidencia(unittest.TestCase):
    def test_sin_seccion(self):
        texto = VALIDO.split("## Evidencia")[0]
        self.assertIn("evidencia: falta", traspaso.validar(texto))

    def test_seccion_vacia(self):
        texto = VALIDO.split("- comando")[0]
        errores = traspaso.validar(texto)
        self.assertEqual(sorted(errores), ["evidencia.comando: falta", "evidencia.diff: falta",
                                           "evidencia.resultado: falta"])

    def test_resultado_vacio(self):
        self.assertIn("evidencia.resultado: vacio", traspaso.validar(con(VALIDO, "4 passed", "")))

    def test_diff_sin_formato(self):
        errores = traspaso.validar(con(VALIDO, "+6 -1", "pocas lineas"))
        self.assertTrue(errores and errores[0].startswith("evidencia.diff: formato invalido"), errores)

    def test_clave_desconocida(self):
        errores = traspaso.validar(con(VALIDO, "- diff: +6 -1", "- diff: +6 -1\n- log: todo el log"))
        self.assertEqual(errores, ["evidencia.log: campo no permitido"])


class Largo(unittest.TestCase):
    def test_26_lineas_se_rechaza_y_25_pasa(self):
        base = len([l for l in VALIDO.splitlines() if l.strip()])
        relleno = lambda n: con(VALIDO, "## Pendiente", "## Pendiente" + "".join(f"\n- tarea {i}" for i in range(n)))
        self.assertEqual(traspaso.validar(relleno(25 - base)), [])
        self.assertEqual(traspaso.validar(relleno(26 - base)), ["26 lineas no vacias; el tope es 25"])

    def test_elemento_de_mas_de_200_caracteres(self):
        errores = traspaso.validar(con(VALIDO, "- Agregada", "- " + "x" * 200 + " Agregada"))
        self.assertEqual(errores, ["hecho[1]: mas de 200 caracteres"])


class TextoLibre(unittest.TestCase):
    def test_parrafo_dentro_de_una_seccion(self):
        errores = traspaso.validar(con(VALIDO, "## Dudas\n", "## Dudas\nCreo que falta revisar el cache.\n"))
        self.assertEqual(len(errores), 1)
        self.assertIn("texto libre", errores[0])

    def test_bloque_de_codigo_pegado(self):
        texto = con(VALIDO, "## Hecho\n", "## Hecho\n```\nTraceback (most recent call last):\n```\n")
        self.assertEqual(len(traspaso.validar(texto)), 3)

    def test_texto_antes_de_las_secciones(self):
        self.assertIn("texto libre", traspaso.validar(con(VALIDO, "\n## Hecho", "Resumen: todo bien\n## Hecho"))[0])

    def test_subelemento_indentado(self):
        self.assertIn("texto libre", traspaso.validar(con(VALIDO, "src/lector.py\n", "src/lector.py\n  - detalle\n"))[0])

    def test_seccion_desconocida(self):
        errores = traspaso.validar(con(VALIDO, "## Dudas\n", "## Dudas\n## Notas\n- algo\n- otra\n"))
        self.assertEqual(errores, ["linea 15: seccion desconocida 'Notas'"])

    def test_seccion_repetida(self):
        self.assertIn("seccion repetida", traspaso.validar(con(VALIDO, "## Dudas", "## Hecho"))[0])

    def test_falta_una_seccion(self):
        self.assertEqual(traspaso.validar(con(VALIDO, "## Dudas\n", "")), ["dudas: falta"])


class Esquemas(unittest.TestCase):
    def test_tipo_equivocado(self):
        esq = esquemas.cargar("traspaso")
        dato, _ = traspaso.leer(VALIDO)
        dato["hecho"] = "un texto"
        self.assertEqual(esquemas.validar(dato, esq), ["hecho: se esperaba array"])


class Cli(unittest.TestCase):
    def correr(self, texto, codificacion="utf-8"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.md"
            p.write_text(texto, encoding=codificacion)
            return subprocess.run([sys.executable, str(CORE / "foreman" / "traspaso.py"), "validar", str(p)],
                                  capture_output=True, text=True)

    def test_codigos_de_salida(self):
        ok, malo = self.correr(VALIDO), self.correr(VALIDO.split("## Evidencia")[0])
        self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "ok"))
        self.assertEqual((malo.returncode, malo.stdout.strip()), (1, "evidencia: falta"))

    def test_archivo_con_bom_de_powershell(self):
        r = self.correr(VALIDO, "utf-8-sig")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"))


if __name__ == "__main__":
    unittest.main()
