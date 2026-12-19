# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "herramientas") not in sys.path:
    sys.path.insert(0, str(RAIZ / "herramientas"))

from bench_decisor_multilingue import (  # noqa: E402
    calcular_metricas_clasificacion,
    calcular_percentil,
    construir_dataset_multilingue,
    normalizar_respuesta_binaria,
)


class TestBenchDecisorMultilingue(unittest.TestCase):
    def test_dataset_balanceado_y_multilingue(self) -> None:
        casos = construir_dataset_multilingue()
        self.assertEqual(len(casos), 60)
        ids = [c["id"] for c in casos]
        self.assertEqual(len(set(ids)), 60)

        for idioma in ("es", "en", "sv"):
            sub = [c for c in casos if c["idioma"] == idioma]
            self.assertEqual(len(sub), 20)
            si_cnt = sum(1 for c in sub if c["esperado"] == "SI")
            no_cnt = sum(1 for c in sub if c["esperado"] == "NO")
            self.assertEqual(si_cnt, 10)
            self.assertEqual(no_cnt, 10)

    def test_normalizar_respuesta_binaria(self) -> None:
        self.assertEqual(normalizar_respuesta_binaria("SI"), "SI")
        self.assertEqual(normalizar_respuesta_binaria("  sí. "), "SI")
        self.assertEqual(normalizar_respuesta_binaria("Yes, it is."), "SI")
        self.assertEqual(normalizar_respuesta_binaria("Ja"), "SI")
        self.assertEqual(normalizar_respuesta_binaria("NO"), "NO")
        self.assertEqual(normalizar_respuesta_binaria("Nej, inte alls"), "NO")
        self.assertIsNone(normalizar_respuesta_binaria("Depende del contexto"))
        self.assertIsNone(normalizar_respuesta_binaria(""))

    def test_calcular_metricas_clasificacion(self) -> None:
        registros = [
            {"esperado": "SI", "predicho": "SI"},
            {"esperado": "SI", "predicho": "NO"},
            {"esperado": "NO", "predicho": "NO"},
            {"esperado": "NO", "predicho": "SI"},
        ]
        m = calcular_metricas_clasificacion(registros)
        self.assertEqual(m["total"], 4)
        self.assertEqual(m["tp"], 1)
        self.assertEqual(m["tn"], 1)
        self.assertEqual(m["fp"], 1)
        self.assertEqual(m["fn"], 1)
        self.assertEqual(m["accuracy_pct"], 50.0)
        self.assertEqual(m["f1_pct"], 50.0)
        self.assertEqual(m["sesgo_si_pct"], 50.0)

    def test_calcular_percentil(self) -> None:
        vals = [10.0, 20.0, 30.0, 40.0, 50.0]
        self.assertEqual(calcular_percentil(vals, 50), 30.0)
        self.assertEqual(calcular_percentil(vals, 95), 48.0)
        self.assertEqual(calcular_percentil([], 95), 0.0)


if __name__ == "__main__":
    unittest.main()
