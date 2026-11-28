"""panel.py sin herdr: corre el comando aqui, guarda el log y devuelve su codigo de salida."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "skill-actual" / "scripts"
sys.path.insert(0, str(SCRIPTS))
if (SCRIPTS / "panel.py").exists():
    import panel  # noqa: E402


@unittest.skipUnless((SCRIPTS / "panel.py").exists(), "skill-actual/ es local y no se versiona")
class SinHerdr(unittest.TestCase):
    def test_corre_aqui_y_devuelve_el_codigo(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HERDR_ENV": ""}):
            antes = os.getcwd()
            os.chdir(tmp)
            try:
                codigo = panel.main(["--nombre", "t1", "--", sys.executable, "-c",
                                     "import sys; print('hola \"con\" comillas'); sys.exit(5)"])
            finally:
                os.chdir(antes)
            self.assertEqual(codigo, 5)
            logs = Path(tmp) / ".orquestar" / "logs"
            self.assertIn('hola "con" comillas', (logs / "t1.log").read_text(encoding="utf-8"))
            self.assertEqual((logs / "t1.codigo").read_text(encoding="utf-8"), "5")

    def test_sin_comando_muestra_ayuda(self):
        self.assertEqual(panel.main(["--nombre", "x"]), 2)


if __name__ == "__main__":
    unittest.main()
