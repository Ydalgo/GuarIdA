# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

import tempfile
import unittest
from pathlib import Path

from guarida_manager.worker.events import GestorEventosProactivos
from guarida_manager.worker.orchestrator import OrquestadorWorker
from guarida_manager.worker.queue_store import WorkerQueueStore


class TestWorkerEtapa4CacheYProactividad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "docs").mkdir(parents=True)
        (self.repo / "docs" / "README.md").write_text("# Docs\n", encoding="utf-8")
        self.db_path = Path(self.tmp.name) / "worker_e4.db"
        self.store = WorkerQueueStore(db_path=self.db_path)
        self.orq = OrquestadorWorker(store=self.store, repo_root=self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def test_execution_cache_hit_e_invalidacion_por_cambio_archivo(self):
        t1 = self.store.encolar_tarea(task_type="validate_documentation", payload={})
        r1 = self.orq.ejecutar_tarea(t1)
        self.assertEqual(r1["status"], "completed")
        self.assertEqual(r1["execution_mode"], "deterministic")

        # Segunda ejecucion sin cambios -> cache hit
        t2 = self.store.encolar_tarea(task_type="validate_documentation", payload={})
        r2 = self.orq.ejecutar_tarea(t2)
        self.assertEqual(r2["status"], "completed")
        self.assertEqual(r2["execution_mode"], "cached")
        self.assertTrue(r2["result"]["cache_hit"])

        # Modificar archivo -> invalida clave por hash y vuelve a ejecutar
        (self.repo / "docs" / "README.md").write_text("# Docs v2\n", encoding="utf-8")
        t3 = self.store.encolar_tarea(task_type="validate_documentation", payload={})
        r3 = self.orq.ejecutar_tarea(t3)
        self.assertEqual(r3["execution_mode"], "deterministic")

    def test_eventos_proactivos_y_prioridad_reactiva_sobre_proactiva(self):
        eventos = GestorEventosProactivos(self.store)
        cb = eventos.crear_callback_vigilante(project_id="proj-1")
        ev_res = cb(["docs/README.md"])
        self.assertEqual(ev_res["event_type"], "FILE_MODIFIED")
        self.assertEqual(len(ev_res["proactive_tasks"]), 2)

        # Encolamos una tarea reactiva despues de las proactivas
        t_react = self.store.encolar_tarea(
            task_type="check_git_changes",
            payload={},
            queue_type="reactive",
            priority=10,
        )
        reclamada = self.store.reclamar_siguiente_tarea()
        self.assertEqual(reclamada["task_id"], t_react["task_id"])
        self.assertEqual(reclamada["queue_type"], "reactive")

        # Deteccion de automatizaciones repetitivas
        for _ in range(3):
            self.store.encolar_tarea(task_type="select_tests", payload={"changed_files": ["src/a.py"]})
        rep = eventos.detectar_automatizaciones_repetitivas(min_repeticiones=3)
        self.assertTrue(any(r["task_type"] == "select_tests" for r in rep))


if __name__ == "__main__":
    unittest.main()
