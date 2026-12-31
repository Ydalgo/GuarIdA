# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas unitarias de taxonomia Hugging Face (pipeline_tag) y avisos de tests faltantes."""

import unittest

from guarida_manager.motores.taxonomia_hf import (
    clasificar_pipeline_tags_modelo,
    construir_url_issue_github_test,
)


class TestTaxonomiaHF(unittest.TestCase):
    def test_generativo_tiene_tests_activos(self) -> None:
        res = clasificar_pipeline_tags_modelo("ollama-dolphincoder-q4_k_m")
        tags = [t["pipeline_tag"] for t in res["pipeline_tags"]]
        self.assertIn("text-generation", tags)
        self.assertFalse(res["tiene_tests_faltantes"])
        self.assertEqual(res["modo_interaccion_principal"], "chat_texto")

    def test_vl_es_multitag_y_avisa_runner_pendiente(self) -> None:
        res = clasificar_pipeline_tags_modelo("qwen3-vl-Q4_K_M", filename="qwen3-vl-Q4_K_M.gguf")
        tags = [t["pipeline_tag"] for t in res["pipeline_tags"]]
        self.assertIn("image-text-to-text", tags)
        self.assertIn("text-generation", tags)
        self.assertIn("chat_multimodal_imagen", res["modos_interaccion_chat"])
        self.assertIn("chat_texto", res["modos_interaccion_chat"])
        self.assertTrue(res["tiene_tests_faltantes"])

    def test_tag_hf_explicito_sin_tests_genera_url_github(self) -> None:
        res = clasificar_pipeline_tags_modelo(
            "demo-depth-model",
            pipeline_tag_hf="depth-estimation",
        )
        self.assertTrue(res["tiene_tests_faltantes"])
        aviso = res["avisos_sin_tests"][0]
        self.assertEqual(aviso["pipeline_tag"], "depth-estimation")
        self.assertIn("github.com/Ydalgo/GuarIdA/issues/new", aviso["url_github"])

    def test_url_issue_contiene_tag_y_modelo(self) -> None:
        url = construir_url_issue_github_test("text-to-video", "mi-modelo")
        self.assertIn("text-to-video", url)
        self.assertIn("mi-modelo", url)


if __name__ == "__main__":
    unittest.main()
