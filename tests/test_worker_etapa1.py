# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de Etapa 1 (Nucleo Operativo) de GuarIdA Local Worker."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

from guarida_manager.cache import GestorCache
from guarida_manager.cli import main as cli_main
from guarida_manager.execution.sandbox import ResultadoSandbox
from guarida_manager.mcp.server import ServidorMCPGuarida
from guarida_manager.security.authorization import (
    ROL_ADMIN,
    ROL_LECTURA,
    ROL_OPERADOR,
    autorizar_ruta,
)
from guarida_manager.web.routes import worker as routes_worker
from guarida_manager.worker.capabilities.selector_pruebas import SelectorPruebas
from guarida_manager.worker.queue_store import WorkerQueueStore
from guarida_manager.worker.service import WorkerService


class _FakeHandler:
    def __init__(self, svc: WorkerService) -> None:
        self.controlador = type("_Ctrl", (), {"worker_service": svc})()
        self.status: HTTPStatus | None = None
        self.payload: dict | None = None

    def _enviar_json(self, status: HTTPStatus, data: dict) -> None:
        self.status = status
        self.payload = data


class TestWorkerEtapa1(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "worker.db"
        self.svc = WorkerService(db_path=self.db_path, repo_root=self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cola_persistencia_idempotencia_prioridad_y_reanudacion(self) -> None:
        t_pro = self.svc.submit_task(
            task_type="select_tests",
            payload={"changed_files": ["README.md"]},
            queue_type="proactive",
            priority=90,
        )
        t_rea = self.svc.submit_task(
            task_type="select_tests",
            payload={"changed_files": ["src/guarida_manager/web/server.py"]},
            queue_type="reactive",
            priority=10,
            idempotency_key="idem-001",
        )
        t_dup = self.svc.submit_task(
            task_type="select_tests",
            payload={"changed_files": ["src/guarida_manager/web/server.py"]},
            idempotency_key="idem-001",
        )
        self.assertEqual(t_rea["task_id"], t_dup["task_id"])
        self.assertTrue(t_dup["idempotent_hit"])

        # La cola reactiva siempre se reclama antes que la proactiva aunque tenga menor prioridad numerica
        reclamada = self.svc.store.reclamar_siguiente_tarea()
        self.assertIsNotNone(reclamada)
        self.assertEqual(reclamada["task_id"], t_rea["task_id"])
        self.assertEqual(reclamada["status"], "running")

        # Simular reinicio del servicio con una tarea interrumpida en estado 'running'
        svc_reiniciado = WorkerService(db_path=self.db_path, repo_root=self.root)
        self.assertEqual(svc_reiniciado.recovered_on_boot, 1)
        recuperada = svc_reiniciado.get_task_status(t_rea["task_id"])
        self.assertEqual(recuperada["status"], "queued")

        # Cancelar tarea proactiva
        cancelada = svc_reiniciado.cancel_task(t_pro["task_id"])
        self.assertEqual(cancelada["status"], "cancelled")

    def test_selector_pruebas_por_categorias(self) -> None:
        plan_sec = SelectorPruebas.seleccionar(["src/guarida_manager/security/authorization.py"])
        self.assertIn("SECURITY", plan_sec.categorias)
        self.assertIn("test_security_critical.py", plan_sec.patrones_unittest)

        plan_docs = SelectorPruebas.seleccionar(["docs/ROADMAP.md"])
        self.assertTrue(plan_docs.validar_docs)
        self.assertIn("DOCS", plan_docs.categorias)

        plan_worker = SelectorPruebas.seleccionar(["src/guarida_manager/worker/service.py"])
        self.assertIn("test_worker_etapa1.py", plan_worker.patrones_unittest)

    def test_ejecucion_determinista_docs_y_escalado_sin_llm(self) -> None:
        docs_dir = self.root / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        (docs_dir / "README.md").write_text("# Indice\n[Guia](guia.md)\n", encoding="utf-8")
        (docs_dir / "guia.md").write_text("# Guia\nContenido limpio.\n", encoding="utf-8")

        res_ok = self.svc.submit_task(task_type="validate_documentation", execute_now=True)
        self.assertEqual(res_ok["status"], "completed")
        self.assertEqual(res_ok["execution_mode"], "deterministic")
        self.assertTrue(res_ok["result"]["ok"])

        # Enlace roto debe fallar de forma determinista
        (docs_dir / "README.md").write_text("[Roto](no_existe.md)\n", encoding="utf-8")
        res_fail = self.svc.submit_task(task_type="validate_documentation", execute_now=True)
        self.assertEqual(res_fail["status"], "failed")
        self.assertEqual(len(res_fail["result"]["broken_links"]), 1)

        # Tarea no determinista en Etapa 1 escala limpiamente sin cargar LLM
        res_esc = self.svc.submit_task(task_type="refactor_semantico_complejo", execute_now=True)
        self.assertEqual(res_esc["status"], "escalated")
        self.assertEqual(res_esc["execution_mode"], "escalated")

    def test_run_selective_tests_usa_sandbox_sin_red(self) -> None:
        fake_res = ResultadoSandbox(
            exito=True,
            codigo_salida=0,
            stdout="Ran 4 tests in 0.1s\nOK",
            stderr="",
            duracion_s=0.1,
            backend_aislamiento="windows_job_object",
            aislamiento_os_completo=False,
        )
        with patch("guarida_manager.worker.orchestrator.SandboxEjecucion.ejecutar", return_value=fake_res) as mock_sbx:
            res = self.svc.submit_task(
                task_type="run_selective_tests",
                payload={"changed_files": ["src/guarida_manager/worker/service.py"], "run": True},
                execute_now=True,
            )
        self.assertEqual(res["status"], "completed")
        self.assertTrue(res["result"]["executed"])
        self.assertEqual(mock_sbx.call_count, 2)
        self.assertFalse(mock_sbx.call_args.kwargs["politica"].permitir_red)

    def test_rutas_http_y_rbac_worker(self) -> None:
        self.assertTrue(autorizar_ruta("GET", "/api/worker/health", ROL_LECTURA))
        self.assertFalse(autorizar_ruta("POST", "/api/worker/tasks", ROL_LECTURA))
        self.assertTrue(autorizar_ruta("POST", "/api/worker/tasks", ROL_OPERADOR))
        self.assertTrue(autorizar_ruta("POST", "/api/worker/tasks/wt_123/cancel", ROL_OPERADOR))
        self.assertFalse(autorizar_ruta("POST", "/api/worker/capabilities/c1/state", ROL_OPERADOR))
        self.assertTrue(autorizar_ruta("POST", "/api/worker/capabilities/c1/state", ROL_ADMIN))

        h = _FakeHandler(self.svc)
        self.assertTrue(
            routes_worker.manejar_post(
                h,
                "/api/worker/tasks",
                {"task_type": "select_tests", "payload": {"changed_files": ["docs/README.md"]}, "execute_now": True},
            )
        )
        self.assertEqual(h.status, HTTPStatus.OK)
        task_id = h.payload["task_id"]

        self.assertTrue(routes_worker.manejar_get(h, f"/api/worker/tasks/{task_id}", {}))
        self.assertEqual(h.status, HTTPStatus.OK)
        self.assertEqual(h.payload["status"], "completed")

        self.assertTrue(routes_worker.manejar_get(h, "/api/worker/metrics", {}))
        self.assertEqual(h.status, HTTPStatus.OK)
        self.assertGreaterEqual(h.payload["total_tasks"], 1)

    def test_mcp_y_cli_worker(self) -> None:
        cache = GestorCache(ruta_base_datos=self.root)
        mcp = ServidorMCPGuarida(gestor_cache=cache)
        lista = mcp.procesar_mensaje({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        nombres = [t["name"] for t in lista["result"]["tools"]]
        self.assertIn("guarida_worker_submit_task", nombres)
        self.assertIn("guarida_worker_get_diagnostics", nombres)

        resp_submit = mcp.procesar_mensaje(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "guarida_worker_submit_task",
                    "arguments": {
                        "task_type": "select_tests",
                        "payload": {"changed_files": ["src/guarida_manager/web/server.py"]},
                        "execute_now": True,
                    },
                },
            }
        )
        self.assertFalse(resp_submit["result"]["isError"])
        datos_tarea = json.loads(resp_submit["result"]["content"][0]["text"])
        self.assertEqual(datos_tarea["status"], "completed")

        buf = io.StringIO()
        with patch("guarida_manager.cli.GestorCache", return_value=cache):
            with redirect_stdout(buf):
                rc = cli_main(["worker", "status", "--json"])
        self.assertEqual(rc, 0)
        estado = json.loads(buf.getvalue())
        self.assertEqual(estado["status"], "ready")


if __name__ == "__main__":
    unittest.main()
