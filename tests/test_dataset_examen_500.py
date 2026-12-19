# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "herramientas") not in sys.path:
    sys.path.insert(0, str(RAIZ / "herramientas"))

from bench_4_estrategias import evaluar_regla_python  # noqa: E402
from dataset_examen_500 import (  # noqa: E402
    CATEGORIAS,
    construir_entrenamiento_500,
    construir_examen_120,
)


class TestDatasetExamen500(unittest.TestCase):
    def test_examen_120_y_cero_solapamiento(self) -> None:
        exam = construir_examen_120()
        train = construir_entrenamiento_500()
        self.assertEqual(len(exam), 120)
        self.assertEqual(len(train), 500)

        for cat in CATEGORIAS:
            sub = [c for c in exam if c["categoria"] == cat]
            self.assertEqual(len(sub), 15)
            for idi in ("es", "en", "sv"):
                self.assertEqual(sum(1 for c in sub if c["idioma"] == idi), 5)

        overlap = set(c["texto"] for c in exam) & set(c["texto"] for c in train)
        self.assertEqual(len(overlap), 0)

    def test_evaluar_regla_python_codigo_y_pii(self) -> None:
        p_err, f_err = evaluar_regla_python({"categoria": "codigo", "texto": "def f(x)\n    return x"})
        self.assertGreater(p_err, 0.9)
        self.assertEqual(f_err, 1.0)

        p_ok, f_ok = evaluar_regla_python({"categoria": "codigo", "texto": "def f(x: int) -> int:\n    return x"})
        self.assertLess(p_ok, 0.1)
        self.assertEqual(f_ok, 1.0)

        p_pii, _ = evaluar_regla_python({"categoria": "pii_privacidad", "texto": "IBAN ES9121000418450200051332"})
        self.assertGreater(p_pii, 0.9)


if __name__ == "__main__":
    unittest.main()
