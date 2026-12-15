# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from guarida_manager.cache import GestorCache
from guarida_manager.inference_server import obtener_perfil_servidor
from guarida_manager.inference_server.easy_setup import (
    ejecutar_worker_cli_desde_perfil,
    resolver_modelo_para_worker,
)
from guarida_manager.web.server import ControladorWebGuarida, crear_servidor_web


def _hw_prueba() -> SimpleNamespace:
    return SimpleNamespace(
        sistema_operativo="Windows",
        arquitectura="AMD64",
        procesador="AMD Ryzen 7",
        nucleos_fisicos=8,
        nucleos_logicos=16,
        ram_total_gb=16.0,
        ram_libre_gb=11.0,
        gpus=["AMD Radeon"],
        nombre_gpu_principal="AMD Radeon",
        tipo_gpu_principal="GPU Dedicada",
        gtt_disponible_gb=8.0,
        tiene_aceleracion_gpu=True,
    )


class TestEasySetupWebYWorker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        self.db_path = self.raiz / "config.db"
        self.cache = GestorCache(ruta_base_datos=self.db_path)
        self.mock_srv = MagicMock()
        self.mock_srv.esta_activo.return_value = False
        self.mock_srv.host = "127.0.0.1"
        self.mock_srv.port = 8083
        self.mock_srv.config = None
        self.ctrl = ControladorWebGuarida(
            gestor_cache=self.cache,
            gestor_server=self.mock_srv,
        )
        self.ctrl._hw_cache = _hw_prueba()
        self.server = crear_servidor_web(host="127.0.0.1", port=0, controlador=self.ctrl)
        self.port = int(self.server.server_address[1])
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)
        self.tmp.cleanup()

    def _get_raw(self, path: str) -> tuple[int, bytes]:
        with self._opener.open(f"{self.base_url}{path}", timeout=5.0) as resp:
            return int(resp.status), resp.read()

    def _get_json(self, path: str) -> tuple[int, dict]:
        code, raw = self._get_raw(path)
        return code, json.loads(raw.decode("utf-8"))

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self._opener.open(req, timeout=10.0) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))

    def test_estaticos_facil_y_estado_inicial(self):
        code_html, raw_html = self._get_raw("/facil")
        self.assertEqual(code_html, 200)
        self.assertIn(b"GuarIdA F\xc3\xa1cil", raw_html)

        code_js, _ = self._get_raw("/facil.js")
        code_css, _ = self._get_raw("/facil.css")
        self.assertEqual(code_js, 200)
        self.assertEqual(code_css, 200)

        code_st, st = self._get_json("/api/easy/status")
        self.assertEqual(code_st, 200)
        self.assertEqual(st["estado_general"], "pendiente")
        self.assertGreaterEqual(len(st["consejos"]), 1)
        self.assertIn("memoria", st["resumen_pc"]["descripcion_simple"].lower())

    def test_auto_setup_guarda_perfil_conecta_opencode_y_lanza_worker(self):
        modelo_gguf = self.raiz / "qwen-demo.gguf"
        modelo_gguf.write_bytes(b"GGUF" + b"\x00" * 64)
        oc_path = self.raiz / "opencode.json"

        modelos_loc = [
            {
                "id": "qwen2.5-3b-chat-q4",
                "nombre_legible": "Qwen 2.5 3B",
                "categoria": "chat",
                "tamano_gb": 2.1,
                "ruta_local": str(modelo_gguf),
            }
        ]
        auto_fake = {
            "ok": True,
            "sweep": {"ctx_size": 8192, "kv_cache_type": "q8_0", "tok_s_medido": 28.5},
            "precision": {"precision_pct": 92.0, "tok_s": 28.5},
            "cam": {"temperatura": 0.25},
        }

        with (
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.obtener_modelos_locales",
                return_value=modelos_loc,
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.afinar_modelo_automatico",
                return_value={"ctx_size": 8192},
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.GestorHerramientasBunker.resolver_ruta_ejecutable",
                return_value=Path("C:/fake/llama-server.exe"),
            ),
            patch.object(self.ctrl, "ejecutar_auto_completo_modelo", return_value=auto_fake),
        ):
            code_auto, res_auto = self._post_json(
                "/api/easy/auto-setup",
                {"sincronizar_opencode": False, "async": False},
            )
            self.assertEqual(code_auto, 200)
            self.assertTrue(res_auto["ok"])
            self.assertEqual(res_auto["modelo_id"], "qwen2.5-3b-chat-q4")

            code_prog, prog = self._get_json("/api/easy/progress")
            self.assertEqual(code_prog, 200)
            self.assertEqual(prog["estado"], "ok")
            self.assertEqual(prog["porcentaje"], 100)

        # Verificar persistencia en config.db
        perfil = obtener_perfil_servidor(self.cache)
        self.assertFalse(perfil["cierre_inactividad"])
        self.assertEqual(perfil["modos"]["guarida-potente"]["modelo_id"], "qwen2.5-3b-chat-q4")
        self.assertEqual(resolver_modelo_para_worker(self.cache), "qwen2.5-3b-chat-q4")

        # Conectar OpenCode
        code_oc, res_oc = self._post_json(
            "/api/easy/connect-opencode",
            {"ruta_opencode": str(oc_path)},
        )
        self.assertEqual(code_oc, 200)
        self.assertTrue(res_oc["ok"])
        self.assertTrue(oc_path.is_file())
        oc_data = json.loads(oc_path.read_text(encoding="utf-8"))
        self.assertIn("guarida", oc_data.get("provider", oc_data.get("providers", {})))

        # Lanzar y detener worker desde el perfil guardado
        with patch.object(self.ctrl, "iniciar_motor", return_value={"activo": True}) as mock_iniciar:
            code_launch, res_launch = self._post_json("/api/easy/launch-worker", {})
            self.assertEqual(code_launch, 200)
            self.assertTrue(res_launch["ok"])
            self.assertEqual(res_launch["modelo_id"], "qwen2.5-3b-chat-q4")
            mock_iniciar.assert_called_once_with(modelo_id="qwen2.5-3b-chat-q4")
            self.assertFalse(self.ctrl.obtener_cierre_inactividad_activo())

        with patch.object(self.ctrl, "detener_motor", return_value={"activo": False}) as mock_detener:
            code_stop, res_stop = self._post_json("/api/easy/stop-worker", {})
            self.assertEqual(code_stop, 200)
            self.assertFalse(res_stop["activo"])
            mock_detener.assert_called_once()

    def test_modo_redaccion_temperatura_cam_y_continuidad_libro(self):
        from guarida_manager.downloader.models import CatalogoModelos
        from guarida_manager.msda.catalogos import DOMINIOS_MODELO_VALIDOS

        self.assertIn("redaccion", DOMINIOS_MODELO_VALIDOS)
        nemo = CatalogoModelos.obtener_modelo("mistral-nemo-12b-instruct-q4")
        self.assertIsNotNone(nemo)
        self.assertEqual(nemo.categoria, "redaccion")
        self.assertTrue(nemo.es_escritor)

        # Registrar metricas CAM simuladas para verificar que autotune aplica temperatura de escritor
        with self.cache.sesion_config() as conn:
            conn.execute(
                """
                INSERT INTO metricas_globales_modelos
                (modelo_id, hash_hardware, nombre_legible, ram_total_gb, barrido_json, precision_json, cam_json, fecha_actualizacion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "mistral-nemo-12b-instruct-q4",
                    "hw-test",
                    "Mistral Nemo 12B",
                    16.0,
                    json.dumps({"tok_s": 14.0, "ctx_size": 8192, "tamano_gb": 7.45}),
                    json.dumps({"score_general": 82.0}),
                    json.dumps(
                        {
                            "perfiles_descubiertos": {
                                "redaccion": {"temperature": 0.76, "top_p": 0.92, "repeat_penalty": 1.1},
                                "precision": {"temperature": 0.18},
                            }
                        }
                    ),
                    "2026-12-15T15:00:00",
                ),
            )

        modelo_gguf = self.raiz / "nemo.gguf"
        modelo_gguf.write_bytes(b"GGUF" + b"\x00" * 64)
        modelos_loc = [
            {
                "id": "mistral-nemo-12b-instruct-q4",
                "nombre_legible": "Mistral Nemo 12B",
                "categoria": "redaccion",
                "tamano_gb": 7.45,
                "ruta_local": str(modelo_gguf),
            }
        ]
        with (
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.obtener_modelos_locales",
                return_value=modelos_loc,
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.afinar_modelo_automatico",
                return_value={"ctx_size": 8192},
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.GestorHerramientasBunker.resolver_ruta_ejecutable",
                return_value=Path("C:/fake/llama-server.exe"),
            ),
            patch.object(self.ctrl, "ejecutar_auto_completo_modelo", return_value={"ok": True}),
        ):
            code, res = self._post_json(
                "/api/easy/auto-setup",
                {"objetivo": "redaccion", "sincronizar_opencode": False, "async": False},
            )
            self.assertEqual(code, 200)
            self.assertEqual(res["modelo_id"], "mistral-nemo-12b-instruct-q4")

        perfil = obtener_perfil_servidor(self.cache)
        self.assertEqual(perfil["objetivo"], "redaccion")
        self.assertTrue(perfil["modo_continuidad_libros"])
        self.assertEqual(perfil["modos"]["guarida-potente"]["temperature"], 0.76)
        self.assertEqual(perfil["modos"]["guarida-rapido"]["temperature"], 0.18)
        self.assertIn("voz humana", perfil["modos"]["guarida-potente"]["system_prompt"])

        # Probar continuidad de libro largo en 2 capas (fragmentos + resumen acumulado)
        code_i1, _ = self._post_json(
            "/api/easy/book/index",
            {
                "libro_id": "novela-300",
                "capitulo": 1,
                "titulo": "La estación",
                "texto": "Mateo guardó la llave de bronce en el bolsillo izquierdo de su abrigo gris antes de subir al tren nocturno.",
                "resumen": "Mateo sube al tren nocturno con una llave de bronce.",
                "hechos_clave": ["Mateo tiene una llave de bronce"],
            },
        )
        self.assertEqual(code_i1, 200)

        code_i2, _ = self._post_json(
            "/api/easy/book/index",
            {
                "libro_id": "novela-300",
                "capitulo": 12,
                "titulo": "El archivo",
                "texto": "Frente a la puerta metálica del sótano, Mateo recordó el equipaje perdido en la tormenta.",
                "resumen": "Mateo llega al archivo del sótano.",
                "hechos_clave": ["Está frente a la puerta del sótano"],
            },
        )
        self.assertEqual(code_i2, 200)

        code_ctx, ctx = self._post_json(
            "/api/easy/book/context",
            {
                "libro_id": "novela-300",
                "instruccion": "¿Dónde guardó Mateo la llave de bronce?",
                "modo": "referencia",
                "modelo_id": "mistral-nemo-12b-instruct-q4",
            },
        )
        self.assertEqual(code_ctx, 200)
        self.assertEqual(ctx["temperature"], 0.18)
        self.assertEqual(ctx["capitulos_en_hilo"], 2)
        self.assertGreaterEqual(ctx["referencias_usadas"], 1)
        self.assertIn("bolsillo izquierdo", ctx["messages"][1]["content"])

    def test_worker_cli_lee_configuracion_guardada(self):
        modelo_gguf = self.raiz / "modelo.gguf"
        modelo_gguf.write_bytes(b"GGUF" + b"\x00" * 64)
        self.cache.guardar_preferencia(
            "perfil_servidor",
            json.dumps({"modos": {"guarida-potente": {"modelo_id": "qwen2.5-3b-chat-q4"}}}),
        )

        mock_gestor = MagicMock()
        mock_gestor.esta_activo.side_effect = [False]

        with (
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.obtener_modelos_locales",
                return_value=[{"id": "qwen2.5-3b-chat-q4", "ruta_local": str(modelo_gguf)}],
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.menu_actions.afinar_modelo_automatico",
                return_value={},
            ),
            patch(
                "guarida_manager.inference_server.easy_setup.GestorHerramientasBunker.resolver_ruta_ejecutable",
                return_value=Path("C:/fake/llama-server.exe"),
            ),
            patch("guarida_manager.engine.GestorLlamaServer", return_value=mock_gestor),
            patch(
                "guarida_manager.engine.LlamaServerConfig.desde_afinamiento",
                return_value=MagicMock(host="127.0.0.1", port=8083),
            ) as mock_cfg,
        ):
            rc = ejecutar_worker_cli_desde_perfil(self.cache, host="127.0.0.1", port=8083)
            self.assertEqual(rc, 0)
            mock_cfg.assert_called_once()
            mock_gestor.iniciar_servidor.assert_called_once()
            mock_gestor.detener_servidor.assert_called_once()


if __name__ == "__main__":
    unittest.main()
