"""ola.py: validacion del plan, comando por CLI, uso de Antigravity y resumen de la medicion."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "foreman"))
import ola  # noqa: E402
import registro  # noqa: E402


def paso(pid, archivos=("a.py",), rol="builder"):
    return {"id": pid, "rol": rol, "archivos": list(archivos), "encargo": "haz algo"}


class Plan(unittest.TestCase):
    def test_plan_valido(self):
        self.assertEqual(ola.validar({"pasos": [paso("uno", ["a.py"]), paso("dos", ["b.py"])]}, "paralelo"), [])

    def test_en_paralelo_un_archivo_tiene_un_solo_dueno(self):
        e = ola.validar({"pasos": [paso("uno", ["a.py"]), paso("dos", ["a.py"])]}, "paralelo")
        self.assertTrue(any("un solo dueno" in x for x in e))
        self.assertEqual(ola.validar({"pasos": [paso("uno", ["a.py"]), paso("dos", ["a.py"])]}, "serie"), [])

    def test_errores_basicos(self):
        e = ola.validar({"pasos": [paso("uno"), paso("uno"), {"id": "mal id", "rol": "jefe"}, paso("sin", [])]}, "paralelo")
        texto = " | ".join(e)
        for esperado in ("id repetido", "id invalido", "rol debe ser", "falta encargo", "necesita archivos"):
            self.assertIn(esperado, texto)
        self.assertEqual(ola.validar({"pasos": []}, "serie"), ["el plan no trae pasos"])


class Comando(unittest.TestCase):
    def test_encargo_lleva_archivos_para_la_guarda(self):
        self.assertIn("ARCHIVOS: a.py, b.py", ola.encargo(paso("uno", ["a.py", "b.py"])))
        self.assertIn("VERIFICAR: npm test", ola.encargo(paso("uno") | {"verificar": "npm test"}))

    def test_un_comando_por_cli(self):
        c, stdin = ola.comando({"proveedor": "codex", "modelo": "gpt-6.1-terra", "esfuerzo": "medium"}, Path("w"), "x")
        self.assertEqual((c[:2], c[-1], stdin), (["codex", "exec"], "-", "x"))
        self.assertIn("model_reasoning_effort=medium", c)
        c, stdin = ola.comando({"proveedor": "antigravity", "modelo": "gemini-4-neon-medium"}, Path("w"), "x")
        self.assertEqual((c[0], c[c.index("--model") + 1], stdin), ("agy", "gemini-4-neon-medium", None))
        c, _ = ola.comando({"proveedor": "claude", "modelo": "sonnet", "esfuerzo": "high"}, Path("w"), "x", "npm test")
        self.assertEqual((c[0], c[c.index("--effort") + 1], c[-1]), ("claude", "high", "x"))
        self.assertIn("Bash(npm test)", c)
        self.assertNotIn("Bash", c)  # nunca toda la terminal, solo el comando de verificacion


class Medicion(unittest.TestCase):
    def test_uso_de_antigravity(self):
        r = registro.de_antigravity({"conversation_id": "c1", "status": "SUCCESS", "duration_seconds": 3.5, "num_turns": 2,
                                     "usage": {"input_tokens": 100, "output_tokens": 20, "thinking_tokens": 5, "cache_read_tokens": 50}})
        self.assertEqual((r["entrada"], r["salida"], r["razonamiento"], r["cache_leida"], r["duracion_ms"], r["error"]),
                         (100, 20, 5, 50, 3500, False))

    def test_resumen_suma_tokens_y_mide_aceleracion(self):
        filas = [{"codigo": 0, "duracion_s": 30, "salida": 10, "entrada": 5},
                 {"codigo": 0, "duracion_s": 50, "salida": 7, "entrada": 1}]
        v = lambda c, s: {"5h": {"queda": c}, "semana": {"queda": s}}
        r = ola.resumir(filas, 50, {"codex": v(80, 60)}, {"codex": v(77, 60)})
        self.assertEqual((r["suma_duraciones_s"], r["aceleracion"], r["tokens"]["salida"], r["resueltos_sin_error"]), (80, 1.6, 17, 2))
        self.assertEqual(r["cuota_gastada"]["codex"], {"5h": 3, "semana": 0})


if __name__ == "__main__":
    unittest.main()
