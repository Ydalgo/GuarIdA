# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import json
import tempfile
import time
import unittest
from pathlib import Path

from guarida_manager.worker.orchestrator import OrquestadorWorker
from guarida_manager.worker.queue_store import WorkerQueueStore
from guarida_manager.worker.slm_profiles import GestorSLMWorker, PERFILES_SLM_WORKER


class TestWorkerEtapa2SLM(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "worker_e2.db"
        self.store = WorkerQueueStore(db_path=self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_perfiles_slm_clasificador_y_descarga_inactividad(self):
        self.assertEqual(
            set(PERFILES_SLM_WORKER.keys()),
            {"clasificador", "extractor", "resumidor", "tool_caller"},
        )

        def _fake_infer(perfil, entrada, ctx):
            return json.dumps(
                {
                    "categoria": "DOCS" if "docs" in entrada.lower() else "CODE",
                    "confianza": 0.91,
                    "motivo": "palabras clave claras",
                }
            )

        gestor = GestorSLMWorker(infer_fn=_fake_infer, ram_minima_gb=1.0, ttl_inactividad_s=5.0)
        res = gestor.ejecutar_perfil("clasificador", "Actualizar docs/README.md", ram_disponible_gb=8.0)
        self.assertTrue(res["ok"])
        self.assertFalse(res["escalated"])
        self.assertEqual(res["datos"]["categoria"], "DOCS")
        self.assertIsNotNone(gestor.modelo_cargado)

        # Inactividad descarga el modelo residente
        self.assertFalse(gestor.descargar_si_inactivo(ahora_ts=time.time() + 1.0))
        self.assertTrue(gestor.descargar_si_inactivo(ahora_ts=time.time() + 60.0))
        self.assertIsNone(gestor.modelo_cargado)

    def test_escalado_por_baja_confianza_ram_o_json_invalido(self):
        # Baja confianza -> escalado estructurado
        gestor_baja = GestorSLMWorker(
            infer_fn=lambda p, e, c: json.dumps({"categoria": "AMBIGUO", "confianza": 0.35}),
            ram_minima_gb=1.0,
        )
        r_baja = gestor_baja.ejecutar_perfil("clasificador", "texto ambiguo", ram_disponible_gb=8.0)
        self.assertFalse(r_baja["ok"])
        self.assertTrue(r_baja["escalated"])
        self.assertEqual(r_baja["paquete_contexto"]["perfil_intentado"], "clasificador")

        # RAM insuficiente -> escalado antes de cargar modelo
        r_ram = gestor_baja.ejecutar_perfil("clasificador", "algo", ram_disponible_gb=0.3)
        self.assertTrue(r_ram["escalated"])
        self.assertIn("RAM insuficiente", r_ram["reason"])

        # JSON invalido -> escalado
        gestor_roto = GestorSLMWorker(infer_fn=lambda p, e, c: "no es json", ram_minima_gb=1.0)
        r_roto = gestor_roto.ejecutar_perfil("extractor", "texto", ram_disponible_gb=8.0)
        self.assertTrue(r_roto["escalated"])

    def test_orquestador_worker_ejecuta_slm_y_escala(self):
        def _infer_router(perfil, entrada, ctx):
            if "ambiguo" in entrada:
                return json.dumps({"categoria": "OTRO", "confianza": 0.25})
            return json.dumps({"resumen": "Resumen conciso", "puntos_clave": ["p1"], "confianza": 0.88})

        gestor = GestorSLMWorker(infer_fn=_infer_router, ram_minima_gb=1.0)
        orq = OrquestadorWorker(store=self.store, repo_root=Path(self.tmp.name), gestor_slm=gestor)

        t_ok = self.store.encolar_tarea(
            task_type="slm_resumir",
            payload={"text": "Documento tecnico largo", "ram_disponible_gb": 8.0},
        )
        res_ok = orq.ejecutar_tarea(t_ok)
        self.assertEqual(res_ok["status"], "completed")
        self.assertEqual(res_ok["execution_mode"], "slm")

        t_esc = self.store.encolar_tarea(
            task_type="slm_clasificar",
            payload={"text": "caso ambiguo", "ram_disponible_gb": 8.0},
        )
        res_esc = orq.ejecutar_tarea(t_esc)
        self.assertEqual(res_esc["status"], "escalated")
        self.assertEqual(res_esc["execution_mode"], "escalated")


if __name__ == "__main__":
    unittest.main()
