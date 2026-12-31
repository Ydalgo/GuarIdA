# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guarida_manager.coordinador_cpu import CoordinadorCPU
from guarida_manager.engine.llm_asm_client import BackendLlmAsm


class TestCoordinadorCPU(unittest.TestCase):
    """Verifica el coordinador ultraligero en CPU y el fallback de BackendLlmAsm (ADR-017)."""

    def test_selecciona_sub1b_y_construye_config_cpu_aislada(self):
        coord = CoordinadorCPU()
        catalogo = [
            {"id": "qwen2.5-coder-7b-q4", "en_disco": True, "categoria": "codigo", "tamano_gb": 4.7},
            {"id": "qwen2.5-0.5b-chat-q4", "en_disco": True, "categoria": "general", "tamano_gb": 0.45},
            {"id": "bge-m3-q4", "en_disco": True, "categoria": "embedding", "tamano_gb": 0.42},
        ]
        elegido = coord.seleccionar_modelo_ligero(catalogo)
        self.assertIsNotNone(elegido)
        self.assertEqual(elegido["id"], "qwen2.5-0.5b-chat-q4")

        with tempfile.TemporaryDirectory() as td:
            m_path = Path(td) / "coord.gguf"
            m_path.write_bytes(b"GGUF" + b"\x00" * 1024)
            with patch("guarida_manager.engine.server.obtener_ayuda_binario", return_value="--poll N\n--mlock\n"):
                cfg = coord.construir_config_cpu(
                    modelo_path=m_path,
                    modelo_id="qwen2.5-0.5b-chat-q4",
                    nucleos_fisicos=4,
                    hilos_logicos=8,
                    ram_libre_gb=12.0,
                    puerto_gpu_ocupado=8083,
                )
            import os

            self.assertEqual(cfg.n_gpu_layers, 0)
            self.assertNotEqual(cfg.port, 8083)
            self.assertEqual(cfg.threads, 4)
            self.assertEqual(cfg.poll, 50)
            self.assertEqual(cfg.mlock, os.name != "nt")

    def test_clasificacion_e_inter_modelo(self):
        coord = CoordinadorCPU()
        d_chat, msg_chat = coord.enrutar_y_construir_mensaje("Hola, ¿cómo estás hoy?")
        self.assertEqual(d_chat.destino, "coordinador_cpu")
        self.assertFalse(d_chat.requiere_gpu)
        self.assertEqual(msg_chat.tipo_accion, "PLAN_TRABAJO")

        d_cod, msg_cod = coord.enrutar_y_construir_mensaje("Corrige este bug en la función Python")
        self.assertEqual(d_cod.destino, "especialista_coder")
        self.assertTrue(d_cod.requiere_gpu)
        self.assertEqual(msg_cod.tipo_accion, "SOLICITUD_CODIGO")

        d_rag, msg_rag = coord.enrutar_y_construir_mensaje("Busca en el archivo config.py", tiene_proyecto=True)
        self.assertEqual(d_rag.destino, "especialista_rag")
        self.assertTrue(d_rag.requiere_gpu)
        self.assertEqual(msg_rag.tipo_accion, "CONSULTA_NODOS")

        d_vis, msg_vis = coord.enrutar_y_construir_mensaje("Analiza esta captura de pantalla", tiene_imagen=True)
        self.assertEqual(d_vis.destino, "especialista_vision")
        self.assertTrue(d_vis.requiere_gpu)
        self.assertEqual(msg_vis.tipo_accion, "ANALISIS_VISUAL")

    def test_backend_llm_asm_hace_fallback_transparente_si_no_es_viable(self):
        asm = BackendLlmAsm(binario_path=Path("no_existe_llm_asm"))
        self.assertFalse(asm.es_viable())
        with self.assertRaises(RuntimeError):
            asm.completar_texto("hola")

        coord = CoordinadorCPU(backend_asm=asm)
        est = coord.estado([{"id": "qwen2.5-0.5b-chat-q4", "en_disco": True, "categoria": "general", "tamano_gb": 0.45}])
        self.assertTrue(est["disponible"])
        self.assertEqual(est["backend"], "llama-server CPU (fallback)")
        self.assertEqual(est["n_gpu_layers"], 0)
        self.assertEqual(est["vram_especialista_libre_pct"], 100)


if __name__ == "__main__":
    unittest.main()
