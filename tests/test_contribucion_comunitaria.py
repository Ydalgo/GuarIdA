# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import ConfiguracionOptimaRegistro, GestorCache, ModeloRegistro
from guarida_manager.contribucion_comunitaria import (
    construir_paquete_contribucion,
    enviar_contribucion_comunitaria,
)
from guarida_manager.hardware import InformacionHardware
from guarida_manager.web.server import ControladorWebGuarida


class TestContribucionComunitaria(unittest.TestCase):
    def _hw_demo(self) -> InformacionHardware:
        return InformacionHardware(
            modelo_cpu="AMD Ryzen 7 7840HS",
            nucleos_fisicos=8,
            nucleos_logicos=16,
            ram_total_bytes=int(31.6 * 1024**3),
            ram_total_gb=31.6,
            gpus=(),
            tiene_aceleracion_gpu=True,
            nombre_gpu_principal="Radeon 780M",
            tipo_gpu_principal="VULKAN_IGPU",
            gtt_disponible_gb=15.8,
            memoria_extrema_forzable_gb=15.8,
            hash_hardware="hw_comunidad_01",
        )

    def test_paquete_excluye_pii_y_rutas_locales(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            cache.guardar_modelo(
                ModeloRegistro(
                    id="qwen2.5-3b-chat-q4",
                    repo_hf="Qwen/Qwen2.5-3B-Instruct-GGUF",
                    filename="qwen2.5-3b-instruct-q4_k_m.gguf",
                    ruta_local="C:\\Users\\secreto_usuario\\modelos\\qwen.gguf",
                    estado="en_disco",
                )
            )
            cache.guardar_configuracion_optima(
                ConfiguracionOptimaRegistro(
                    modelo_id="qwen2.5-3b-chat-q4",
                    hash_hardware="hw_comunidad_01",
                    n_gpu_layers=36,
                    ctx_size=8192,
                    batch_size=512,
                    kv_cache_tipo="q8_0",
                    tok_s_medido=28.4,
                    gtt_pico_mb=2450.0,
                    fecha_afinamiento="2026-12-06T23:00:00+00:00",
                    precision_pct=94.0,
                    es_recomendada=True,
                )
            )

            paquete = construir_paquete_contribucion(gestor_cache=cache, hw=self._hw_demo())
            raw = json.dumps(paquete, ensure_ascii=False)
            self.assertNotIn("secreto_usuario", raw)
            self.assertNotIn("C:\\", raw)
            self.assertEqual(paquete["hardware"]["hash_hardware"], "hw_comunidad_01")
            self.assertEqual(paquete["modelos_instalados_ids"], ["qwen2.5-3b-chat-q4"])
            self.assertEqual(paquete["configuraciones_optimas"][0]["tok_s_medido"], 28.4)
            self.assertTrue(paquete["garantia_privacidad"]["sin_datos_personales"])

    def test_requiere_consentimiento_explicito_y_envia_https(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cache = GestorCache(
                ruta_base_datos=tmp_dir / "config.db",
                ruta_db_proyectos=tmp_dir / "proyectos.db",
                ruta_db_sesiones=tmp_dir / "sesiones.db",
            )
            with self.assertRaises(ValueError):
                enviar_contribucion_comunitaria(gestor_cache=cache, consentimiento_explicito=False, hw=self._hw_demo())

            enviados = []
            res = enviar_contribucion_comunitaria(
                gestor_cache=cache,
                consentimiento_explicito=True,
                hw=self._hw_demo(),
                url_colector="https://comunidad.ejemplo.org/ingest",
                directorio_export=tmp_dir / "contrib",
                sender_http=lambda u, p: (enviados.append((u, p)), 201)[1],
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["enviado_http"])
            self.assertEqual(res["codigo_http"], 201)
            self.assertTrue(Path(res["archivo_exportado"]).exists())
            self.assertIn("github.com/ydalgo/GuarIdA/issues/new", res["url_github_issue"])

            ctrl = ControladorWebGuarida(gestor_cache=cache)
            prev = ctrl.previsualizar_contribucion_comunitaria()
            self.assertIn("codigo fuente", prev["mensaje_transparencia"])
            self.assertIn("paquete", prev)


if __name__ == "__main__":
    unittest.main()
