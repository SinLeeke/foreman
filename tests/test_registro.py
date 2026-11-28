import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
FIX = AQUI / "fixtures"
SESION = FIX / "sessions" / "2026" / "11" / "27" / "rollout-2026-11-27T10-00-00-hilo-prueba.jsonl"
sys.path.insert(0, str(AQUI.parent / "core" / "foreman"))
import registro  # noqa: E402


class Claude(unittest.TestCase):
    def test_salida_real_de_claude_p(self):
        r = registro.de_claude(json.loads((FIX / "claude_result.json").read_text(encoding="utf-8")))
        self.assertEqual(r["modelos"], ["claude-haiku-5-5"])
        self.assertEqual((r["entrada"], r["cache_leida"], r["cache_escrita"], r["cache_escrita_1h"],
                          r["salida"], r["razonamiento"], r["turnos"]),
                         (2, 15023, 21297, 21297, 4, 0, 1))
        self.assertFalse(r["error"])

    def test_suma_subagentes_de_otros_modelos(self):
        d = {"num_turns": 7, "is_error": True, "modelUsage": {
            "claude-sonnet-5-5": {"inputTokens": 10, "outputTokens": 100, "cacheReadInputTokens": 1000,
                                  "cacheCreationInputTokens": 50, "thinkingTokens": 40},
            "claude-haiku-5-5": {"inputTokens": 5, "outputTokens": 20, "cacheReadInputTokens": 300,
                                 "cacheCreationInputTokens": 30, "cacheCreationEphemeral1hInputTokens": 30}}}
        r = registro.de_claude(d)
        self.assertEqual(r["modelos"], ["claude-haiku-5-5", "claude-sonnet-5-5"])
        self.assertEqual((r["entrada"], r["cache_leida"], r["cache_escrita"], r["cache_escrita_1h"],
                          r["salida"], r["razonamiento"]), (15, 1300, 80, 30, 120, 40))
        self.assertTrue(r["error"])

    def test_salida_sin_uso_no_revienta(self):
        r = registro.de_claude({})
        self.assertEqual(r["entrada"], 0)
        self.assertEqual(r["modelos"], [])


class Codex(unittest.TestCase):
    def test_sesion(self):
        r = registro.de_codex(SESION)
        self.assertEqual(r["sesion"], "hilo-prueba")
        self.assertEqual(r["modelos"], ["gpt-6.1-terra"])
        self.assertEqual(r["esfuerzo"], "medium")
        self.assertEqual(r["turnos"], 2)
        # entrada sin cache = 22000 - 19000
        self.assertEqual((r["entrada"], r["cache_leida"], r["cache_escrita"], r["salida"], r["razonamiento"]),
                         (3000, 19000, 0, 500, 200))
        # el token_count "premium" con primary nulo se ignora
        self.assertEqual((r["ventana_5h_inicio"], r["ventana_5h_fin"], r["semanal_fin"]), (12.0, 14.0, 41.0))
        self.assertEqual(r["duracion_ms"], 2100)
        self.assertFalse(r["error"])

    def test_tarea_sin_terminar_es_error(self):
        lineas = [l for l in SESION.read_text(encoding="utf-8").splitlines() if "task_complete" not in l]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.jsonl"
            p.write_text("\n".join(lineas), encoding="utf-8")
            self.assertTrue(registro.de_codex(p)["error"])

    def test_buscar_sesion_por_hilo(self):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(FIX)}):
            self.assertEqual(registro.buscar_sesion_codex("hilo-prueba"), SESION)
            with self.assertRaises(FileNotFoundError):
                registro.buscar_sesion_codex("no-existe")


if __name__ == "__main__":
    unittest.main()
