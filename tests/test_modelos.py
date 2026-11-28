"""Catalogo de modelos por CLI y eleccion manual del usuario en el enrutador."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "foreman"))
import enrutar  # noqa: E402
import modelos  # noqa: E402

CACHE = json.dumps({"models": [
    {"slug": "gpt-6.2-sol", "display_name": "GPT-6.2-Sol", "visibility": "list",
     "supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "high"}]},
    {"slug": "codex-auto-review", "visibility": "hide", "supported_reasoning_levels": []},
]})
AGY = "Fetching available models...\ngemini-4-neon-high\tGemini 4 Neon (High)\nclaude-sonnet-5-5-medium\tClaude Sonnet 5.5 (Medium)\n"
CAT = {"claude": modelos.CLAUDE, "codex": modelos.leer_cache_codex(CACHE), "antigravity": modelos.leer_agy_models(AGY)}
TODOS = {"claude", "codex", "antigravity"}


def est(cinco=80, semana=80):
    v = {"5h": {"queda": cinco}, "semana": {"queda": semana}, "queda": min(cinco, semana)}
    return {p: v for p in TODOS}


class Catalogo(unittest.TestCase):
    def test_lee_solo_los_visibles_de_codex(self):
        self.assertEqual([(m["id"], m["esfuerzos"]) for m in CAT["codex"]], [("gpt-6.2-sol", ["low", "medium", "high"])])

    def test_lee_agy_y_salta_el_aviso(self):
        self.assertEqual([m["id"] for m in CAT["antigravity"]], ["gemini-4-neon-high", "claude-sonnet-5-5-medium"])

    def test_validar(self):
        self.assertIsNone(modelos.validar("codex", "gpt-6.2-sol", "high", CAT))
        self.assertIn("no acepta esfuerzo", modelos.validar("codex", "gpt-6.2-sol", "max", CAT))
        self.assertIn("no ofrece", modelos.validar("antigravity", "gemini-9", None, CAT))
        self.assertIn("dentro del id", modelos.validar("antigravity", "gemini-4-neon-high", "low", CAT))


class EleccionDelUsuario(unittest.TestCase):
    def test_respeta_la_eleccion(self):
        r = enrutar.forzar("arquitecto", "antigravity:claude-sonnet-5-5-medium", est(), TODOS, TODOS, CAT)
        self.assertEqual((r["proveedor"], r["modelo"], r["elegido_por"]), ("antigravity", "claude-sonnet-5-5-medium", "usuario"))
        self.assertNotIn("aviso", r)

    def test_con_poca_cuota_la_usa_y_avisa(self):
        r = enrutar.forzar("builder", "codex:gpt-6.2-sol:high", est(cinco=5), TODOS, TODOS, CAT)
        self.assertEqual(r["proveedor"], "codex")
        self.assertIn("5 h", r["aviso"])

    def test_modelo_inexistente_no_elige_otro(self):
        r = enrutar.forzar("scout", "codex:gpt-9", est(), TODOS, TODOS, CAT)
        self.assertIsNone(r["proveedor"])
        self.assertIn("no ofrece", r["aviso"])

    def test_proveedor_no_habilitado_o_formato_malo(self):
        self.assertIn("no habilitado", enrutar.forzar("scout", "codex:gpt-6.2-sol", est(), {"claude"}, TODOS, CAT)["aviso"])
        self.assertIn("proveedor:modelo", enrutar.forzar("scout", "gpt-6.2-sol", est(), TODOS, TODOS, CAT)["aviso"])


if __name__ == "__main__":
    unittest.main()
