# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias de los 2000 hitos IA y el pipeline de catalogo de 5 motores."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from guarida_manager.cache import GestorCache
from guarida_manager.downloader.catalog_pipeline import (
    CandidatoModelo,
    MotorAnalisisCompatibilidad,
    MotorAnalisisFicha,
    MotorDescartesCatalogo,
    PipelineActualizacionCatalogo,
)
from guarida_manager.hitos_ia_data import HITOS_IA_CATALOGO


class TestHitosIaYCatalogoPipeline(unittest.TestCase):
    def test_hitos_ia_tiene_2000_entradas_unicas(self) -> None:
        self.assertEqual(len(HITOS_IA_CATALOGO), 2000)
        ids = {row[0] for row in HITOS_IA_CATALOGO}
        self.assertEqual(len(ids), 2000)
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "test.db")
            self.assertEqual(cache.asegurar_hitos_ia(), 2000)
            hito = cache.obtener_siguiente_hito_ia(idioma="es", avanzar=True)
            self.assertEqual(hito["total"], 2000)
            self.assertTrue(hito["titulo"])

    def test_pipeline_5_motores_respeta_bunker_cerrado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "test.db")
            ctrl = SimpleNamespace(
                cache=cache,
                modo_bunker_cerrado=True,
                hardware=SimpleNamespace(ram_total_gb=32.0, vram_total_gb=16.0),
            )
            res = PipelineActualizacionCatalogo(ctrl).ejecutar()
            self.assertTrue(res["ok"])
            self.assertTrue(res["bunker_cerrado"])
            self.assertEqual(res["analizados"], 0)
            self.assertTrue(res["avisos"])

    def test_motor_compatibilidad_ficha_y_descartes(self) -> None:
        c_ok = CandidatoModelo(
            id="qwen4-16gb-q4",
            nombre_legible="Qwen 4 16GB Q4",
            repo_hf="Qwen/Qwen4-GGUF",
            filename="qwen4-16b-Q4_K_M.gguf",
            tamano_gb=9.8,
        )
        ev_ok = MotorAnalisisCompatibilidad().evaluar(c_ok, ram_total_gb=32.0, vram_gtt_gb=16.0)
        self.assertEqual(ev_ok.estado, "compatible")
        self.assertTrue(ev_ok.apto_auto_anadir)
        ficha = MotorAnalisisFicha().generar_ficha(c_ok, ev_ok)
        self.assertEqual(ficha["id"], "qwen4-16gb-q4")

        c_big = CandidatoModelo(
            id="modelo-gigante-120b",
            nombre_legible="Gigante 120B",
            repo_hf="org/gigante",
            filename="gigante.gguf",
            tamano_gb=90.0,
        )
        ev_big = MotorAnalisisCompatibilidad().evaluar(c_big, ram_total_gb=32.0, vram_gtt_gb=16.0)
        self.assertEqual(ev_big.estado, "incompatible")
        self.assertFalse(ev_big.apto_auto_anadir)

        with tempfile.TemporaryDirectory() as tmp:
            cache = GestorCache(Path(tmp) / "test.db")
            descartes = MotorDescartesCatalogo(cache)
            rec = descartes.descartar(c_big.id, "No cabe en RAM", origen="compatibilidad")
            self.assertEqual(rec["origen"], "compatibilidad")
            self.assertIn(c_big.id, descartes.listar())


if __name__ == "__main__":
    unittest.main()
