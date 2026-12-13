# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import unittest
from pathlib import Path

from guarida_manager.cache import GestorCache
from guarida_manager.cli import construir_parser
from guarida_manager.inference_server import (
    RouterInferenciaDedicado,
    evaluar_admision_modo,
    guardar_perfil_servidor,
    obtener_perfil_servidor,
    seleccionar_mejor_por_ranking,
    validar_presupuesto_ram_dual,
    validar_presupuesto_ram_simple,
)
from guarida_manager.opencode_integrator import sincronizar_perfiles_opencode
from guarida_manager.web.routes import models as routes_models


class TestInferenceServerADR033(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "config.db"
        self.cache = GestorCache(ruta_base_datos=self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_gates_calidad_y_presupuesto_ram(self):
        # Modelo debil bloqueado para guarida-potente
        debil = {
            "modelo_id": "modelo-mini",
            "score_general": 45.0,
            "codigo_ast_pct": 30.0,
            "json_valido_pct": 50.0,
            "exito_tool_calling": False,
        }
        ev_potente = evaluar_admision_modo(
            debil, "guarida-potente", ram_total_gb=16.0, tamano_gb=1.0, ctx_size=4096
        )
        self.assertFalse(ev_potente.admitido)
        self.assertGreaterEqual(len(ev_potente.motivos_rechazo), 3)

        # Modelo fuerte pero que excede RAM fisica (Pesos + KV + Margen SO > RAM_total)
        fuerte = {
            "modelo_id": "modelo-70b",
            "score_general": 92.0,
            "codigo_ast_pct": 90.0,
            "json_valido_pct": 98.0,
            "exito_tool_calling": True,
        }
        ev_ram = evaluar_admision_modo(
            fuerte, "guarida-potente", ram_total_gb=16.0, tamano_gb=15.0, ctx_size=8192
        )
        self.assertFalse(ev_ram.admitido)
        self.assertTrue(any("presupuesto RAM" in m for m in ev_ram.motivos_rechazo))

        # Presupuesto dual hibrido
        ok_dual, _ = validar_presupuesto_ram_dual(0.6, 2048, "q8_0", 4.5, 4096, "q8_0", ram_total_gb=16.0)
        self.assertTrue(ok_dual)
        fail_dual, _ = validar_presupuesto_ram_dual(2.0, 4096, "f16", 12.0, 8192, "f16", ram_total_gb=16.0)
        self.assertFalse(fail_dual)

        ok_simple, desglose = validar_presupuesto_ram_simple(4.0, 4096, 16.0, "q8_0")
        self.assertTrue(ok_simple)
        self.assertLess(desglose["total_gb"], 16.0)

    def test_seleccion_automatica_ranking_y_persistencia(self):
        # Insertamos 2 modelos en metricas_globales_modelos
        with self.cache.sesion_config() as conn:
            conn.execute(
                """
                INSERT INTO metricas_globales_modelos
                (modelo_id, hash_hardware, nombre_legible, ram_total_gb, barrido_json, precision_json, cam_json, fecha_actualizacion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "mod-bueno",
                    "hw1",
                    "Bueno",
                    32.0,
                    json.dumps({"tok_s": 18.0, "ctx_size": 4096, "tamano_gb": 4.0}),
                    json.dumps({"score_general": 78.0, "json_valido_pct": 95.0, "codigo_ast_pct": 82.0, "factual_pct": 85.0}),
                    "{}",
                    "2026-12-13T10:00:00",
                ),
            )
            conn.execute(
                """
                INSERT INTO metricas_globales_modelos
                (modelo_id, hash_hardware, nombre_legible, ram_total_gb, barrido_json, precision_json, cam_json, fecha_actualizacion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "mod-top",
                    "hw1",
                    "Top",
                    32.0,
                    json.dumps({"tok_s": 16.0, "ctx_size": 4096, "tamano_gb": 4.5}),
                    json.dumps({"score_general": 88.0, "json_valido_pct": 100.0, "codigo_ast_pct": 92.0, "factual_pct": 90.0}),
                    "{}",
                    "2026-12-13T10:05:00",
                ),
            )

        ganador = seleccionar_mejor_por_ranking(
            self.cache, "guarida-potente", hash_hardware="hw1", ram_total_gb=32.0
        )
        self.assertIsNotNone(ganador)
        self.assertEqual(ganador["modelo_id"], "mod-top")

        guardar_perfil_servidor(self.cache, {"cierre_inactividad": False, "modos": {"guarida-potente": {"modelo_id": "mod-top"}}})
        leido = obtener_perfil_servidor(self.cache)
        self.assertEqual(leido["modos"]["guarida-potente"]["modelo_id"], "mod-top")

    def test_router_hibrido_ab_sin_reescritura_y_opencode_multialias(self):
        llamadas = []

        def _fake_backend(destino, mensajes, cfg):
            llamadas.append((destino, mensajes[-1]["content"]))
            if destino == "ligero" and "escalar" in mensajes[-1]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps({"escalar_a_potente": True, "subconsulta": "Analiza el AST"}),
                            }
                        }
                    ]
                }
            return {
                "choices": [{"message": {"role": "assistant", "content": f"RESP_{destino.upper()}_INTEGRA"}}]
            }

        perfil = {
            "cierre_inactividad": False,
            "modos": {
                "guarida-rapido": {"modelo_id": "qwen-0.5b", "hibrido_autorizado": True},
                "guarida-potente": {"modelo_id": "qwen-7b", "system_prompt": "Eres experto."},
            },
        }
        router = RouterInferenciaDedicado(perfil, _fake_backend)
        self.assertFalse(router.cierre_inactividad)

        # Consulta simple -> ligero
        r1 = router.completar({"model": "guarida-rapido", "messages": [{"role": "user", "content": "hola"}]})
        self.assertEqual(r1["_guarida_ruta"], "hibrido_ligero")

        # Consulta compleja Capa A (bloque de codigo) -> directo potente
        r2 = router.completar({"model": "guarida-rapido", "messages": [{"role": "user", "content": "```python\ndef f(): pass\n```"}]})
        self.assertEqual(r2["_guarida_ruta"], "hibrido_capa_a_potente")

        # Consulta mixta Capa B -> ligero escala y potente responde integro sin reescritura
        r3 = router.completar({"model": "guarida-rapido", "messages": [{"role": "user", "content": "por favor escalar esto"}]})
        self.assertEqual(r3["_guarida_ruta"], "hibrido_capa_b_potente_directo")
        self.assertEqual(r3["choices"][0]["message"]["content"], "RESP_POTENTE_INTEGRA")

        # OpenCode multi-alias
        oc_path = Path(self.tmp.name) / "opencode.json"
        res_oc = sincronizar_perfiles_opencode(
            oc_path,
            {
                "guarida-rapido": {"ctx_size": 4096},
                "guarida-chat": {"ctx_size": 8192},
                "guarida-potente": {"ctx_size": 16384},
            },
        )
        self.assertTrue(res_oc["ok"])
        oc_data = json.loads(oc_path.read_text(encoding="utf-8"))
        clave_prov = "providers" if "providers" in oc_data else "provider"
        modelos_oc = oc_data[clave_prov]["guarida"]["models"]
        self.assertIn("guarida-rapido", modelos_oc)
        self.assertIn("guarida-chat", modelos_oc)
        self.assertIn("guarida-potente", modelos_oc)

    def test_cli_serve_y_endpoints_http(self):
        parser = construir_parser()
        args = parser.parse_args(["serve", "--port", "8085", "--solo-modo", "guarida-potente", "--json"])
        self.assertEqual(args.subcomando, "serve")
        self.assertEqual(args.port, 8085)

        respuestas = []

        class _FakeCtrl:
            cache = self.cache

        class _FakeHandler:
            controlador = _FakeCtrl()

            @staticmethod
            def _enviar_json(status, payload):
                respuestas.append((int(status), payload))

        # POST rechazado por gate (score insuficiente)
        routes_models.manejar_post(
            _FakeHandler,
            "/api/inference-server/profile",
            {
                "ram_total_gb": 16.0,
                "modos": {
                    "guarida-potente": {
                        "modelo_id": "flojo",
                        "tamano_gb": 2.0,
                        "metricas": {"score_general": 30.0, "codigo_ast_pct": 20.0, "json_valido_pct": 10.0},
                    }
                },
            },
        )
        self.assertEqual(respuestas[-1][0], 400)

        # POST valido + sincronizacion OpenCode
        oc_path = str(Path(self.tmp.name) / "oc_web.json")
        routes_models.manejar_post(
            _FakeHandler,
            "/api/inference-server/profile",
            {
                "ram_total_gb": 32.0,
                "sincronizar_opencode": True,
                "ruta_opencode": oc_path,
                "modos": {
                    "guarida-potente": {
                        "modelo_id": "qwen-7b",
                        "tamano_gb": 4.5,
                        "ctx_size": 8192,
                        "metricas": {"score_general": 85.0, "codigo_ast_pct": 85.0, "json_valido_pct": 95.0, "exito_tool_calling": True},
                    }
                },
            },
        )
        self.assertEqual(respuestas[-1][0], 200)
        self.assertTrue(Path(oc_path).is_file())


if __name__ == "__main__":
    unittest.main()
