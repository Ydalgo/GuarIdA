# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.evaluacion.benchmarks.tools.bca_worker import evaluar_bca_worker
from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad
from guarida_manager.servicios.sandbox import ServiceIntegrationLayer
from guarida_manager.worker.adapters import (
    AGENTES_SOPORTADOS,
    DespachadorSILWorker,
    GestorContextoMultiAgente,
)
from guarida_manager.worker.orchestrator import OrquestadorWorker
from guarida_manager.worker.queue_store import WorkerQueueStore


class TestWorkerEtapa5EcosistemaYBCA(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "docs").mkdir(parents=True)
        (self.repo / "docs" / "README.md").write_text("# Docs\n", encoding="utf-8")
        self.db_path = Path(self.tmp.name) / "worker_e5.db"
        self.store = WorkerQueueStore(db_path=self.db_path)
        self.orq = OrquestadorWorker(store=self.store, repo_root=self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def test_aislamiento_estricto_multi_agente(self):
        self.assertEqual(
            set(AGENTES_SOPORTADOS),
            {"antigravity", "codex", "opencode", "claude_code", "deepseek_harness"},
        )
        gestor = GestorContextoMultiAgente(self.store)

        with self.assertRaises(ValueError):
            gestor.normalizar_agente("agente_desconocido")

        # Dos agentes simultaneos con el mismo idempotency_key y proyecto NO colisionan
        t_codex = gestor.enviar_tarea(
            requester_agent="codex",
            project_id="repo-a",
            task_type="select_tests",
            payload={"changed_files": ["src/x.py"]},
            idempotency_key="run-1",
        )
        t_opencode = gestor.enviar_tarea(
            requester_agent="opencode",
            project_id="repo-a",
            task_type="select_tests",
            payload={"changed_files": ["docs/README.md"]},
            idempotency_key="run-1",
        )
        self.assertNotEqual(t_codex["task_id"], t_opencode["task_id"])

        solo_codex = gestor.listar_tareas_aisladas(requester_agent="codex", project_id="repo-a")
        solo_opencode = gestor.listar_tareas_aisladas(requester_agent="opencode", project_id="repo-a")
        self.assertEqual(len(solo_codex), 1)
        self.assertEqual(len(solo_opencode), 1)
        self.assertEqual(solo_codex[0]["task_id"], t_codex["task_id"])

        k1 = gestor.clave_cache_aislada("codex", "repo-a", "select_tests", ["a.py"])
        k2 = gestor.clave_cache_aislada("opencode", "repo-a", "select_tests", ["a.py"])
        self.assertNotEqual(k1, k2)

    def test_despachador_sil_con_aprobacion_humana(self):
        autoridad = GestorCentralizadoAutoridad()
        sil = ServiceIntegrationLayer(autoridad=autoridad, bunker_cerrado=True, es_sandbox=True)
        desp = DespachadorSILWorker(sil=sil)

        # Lectura en sandbox -> permitida directamente
        r_read = desp.ejecutar_operacion_sil("calendar.list_events", {"fecha": "2026-12-13"})
        self.assertTrue(r_read["ok"])

        # Comunicacion externa -> requiere aprobacion humana
        r_mail = desp.ejecutar_operacion_sil(
            "mail.send",
            {"destinatario": "equipo@ejemplo.local", "asunto": "Resumen", "cuerpo": "Hola"},
        )
        self.assertTrue(r_mail["requiere_aprobacion"])
        aprob_id = r_mail["aprobacion_id"]
        self.assertIsNotNone(aprob_id)

        autoridad.resolver_aprobacion(aprob_id, aprobar=True)
        r_mail_ok = desp.ejecutar_operacion_sil(
            "mail.send",
            {"destinatario": "equipo@ejemplo.local", "asunto": "Resumen", "cuerpo": "Hola"},
            aprobacion_id=aprob_id,
        )
        self.assertTrue(r_mail_ok["ok"])

    def test_benchmark_bca_worker_mide_ahorro_y_fiabilidad(self):
        t1 = self.store.encolar_tarea(task_type="validate_documentation", payload={})
        self.orq.ejecutar_tarea(t1)
        t2 = self.store.encolar_tarea(task_type="validate_documentation", payload={})
        self.orq.ejecutar_tarea(t2)

        bca = evaluar_bca_worker(self.store)
        self.assertEqual(bca["total_tareas"], 2)
        self.assertEqual(bca["reparto"]["deterministic"], 1)
        self.assertEqual(bca["reparto"]["cached"], 1)
        self.assertEqual(bca["tasa_ahorro_llm"], 1.0)
        self.assertGreater(bca["ahorro_tokens_estimado"], 0)
        self.assertEqual(bca["fiabilidad_capacidades"].get("validate_documentation"), 1.0)


if __name__ == "__main__":
    unittest.main()
