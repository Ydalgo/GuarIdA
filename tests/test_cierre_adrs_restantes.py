# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de cierre para ADR-039, ADR-040, ADR-058 y ADR-060."""

import tempfile
import unittest
from pathlib import Path

from guarida_manager.busqueda_web import investigar_multifuente_con_contraste
from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA
from guarida_manager.msda.engine import MotorMSDA
from guarida_manager.proyectos import comparar_versiones_documento


class TestCierreADRsRestantes(unittest.TestCase):
    def test_bonsai_y_abliterated_auditados_adr039_adr040(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            motor = MotorMSDA(ruta_db=Path(tmp) / "msda.db")
            cats = CatalogoDinamicoMSDA(motor)

            # ADR-039: por debajo del umbral no promociona
            fallo = cats.validar_y_promocionar_modelo_ternario_bonsai(
                "bonsai-27b-exp", "a" * 64, "apache-2.0", tok_s=3.1, precision_pct=85.0
            )
            self.assertFalse(fallo["promocionado"])

            # ADR-039: por encima del umbral promociona a catalogo activo
            ok = cats.validar_y_promocionar_modelo_ternario_bonsai(
                "bonsai-27b", "b" * 64, "apache-2.0", tok_s=6.4, precision_pct=84.5
            )
            self.assertTrue(ok["promocionado"])
            self.assertEqual(ok["datos"]["estado"], "recomendado")

            # ADR-040: Heretic excluido del nucleo
            with self.assertRaises(ValueError):
                cats.registrar_modelo_abliterated_auditado(
                    "qwen3-9b-abliterated", "c" * 64, "apache-2.0", 88.0, herramienta_local="heretic"
                )

            # ADR-040: GGUF auditado permitido
            reg_abl = cats.registrar_modelo_abliterated_auditado(
                "qwen3-9b-abliterated", "c" * 64, "apache-2.0", 88.0
            )
            self.assertEqual(reg_abl["datos"]["dominio"], "uncensored")

    def test_diff_versiones_documento_adr058(self) -> None:
        v1 = "# Introduccion\nTexto base\n# Metodologia\nPaso 1"
        v2 = "# Introduccion\nTexto base\n# Metodologia\nPaso 1 y Paso 2\n# Conclusiones\nResumen"
        diff = comparar_versiones_documento(v1, v2)
        self.assertTrue(diff["cambio_detectado"])
        self.assertEqual(diff["secciones_anadidas"], ["# Conclusiones"])
        self.assertEqual(diff["secciones_modificadas"], ["# Metodologia"])
        self.assertEqual(diff["delta_reindexacion"], ["# Conclusiones", "# Metodologia"])

    def test_investigacion_multifuente_contraste_adr060(self) -> None:
        cerrado = investigar_multifuente_con_contraste("normativa", [], bunker_abierto=False)
        self.assertFalse(cerrado["ok"])

        res = investigar_multifuente_con_contraste(
            "uso gpu local",
            [
                {"url": "https://docs.ejemplo.org/a", "fecha": "2026-12-01", "postura": "soporta"},
                {"url": "https://arxiv.org/abs/1234", "fecha": "2026-12-10", "postura": "discrepa"},
            ],
            bunker_abierto=True,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["cumple_minimo_fuentes"])
        self.assertTrue(res["incertidumbre"])
        self.assertEqual(len(res["citas"]), 2)


if __name__ == "__main__":
    unittest.main()
