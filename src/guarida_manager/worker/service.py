# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Fachada unificada GuarIdA Local Worker consumida por Web, MCP y CLI."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Optional

from guarida_manager.execution.sandbox import SandboxEjecucion
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.worker.orchestrator import OrquestadorWorker
from guarida_manager.worker.queue_store import WorkerQueueStore


class WorkerService:
    """Servicio principal de Local Worker para encolar, procesar, consultar y auditar tareas."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        repo_root: Optional[Path] = None,
    ) -> None:
        self.store = WorkerQueueStore(db_path=db_path)
        self.recovered_on_boot = self.store.recuperar_tareas_interrumpidas()
        self.orchestrator = OrquestadorWorker(store=self.store, repo_root=repo_root)
        self._running_daemon = False

    def submit_task(
        self,
        *,
        task_type: str,
        payload: Optional[dict[str, Any]] = None,
        queue_type: str = "reactive",
        priority: int = 50,
        requester_agent: str = "cli",
        project_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        execute_now: bool = False,
    ) -> dict[str, Any]:
        tarea = self.store.encolar_tarea(
            task_type=task_type,
            payload=payload,
            queue_type=queue_type,
            priority=priority,
            requester_agent=requester_agent,
            project_id=project_id,
            idempotency_key=idempotency_key,
        )
        if execute_now and tarea.get("status") == "queued":
            reclamada = self.store.reclamar_siguiente_tarea()
            if reclamada is not None:
                return self.orchestrator.ejecutar_tarea(reclamada)
        return tarea

    def process_next_task(self) -> Optional[dict[str, Any]]:
        tarea = self.store.reclamar_siguiente_tarea()
        if tarea is None:
            return None
        return self.orchestrator.ejecutar_tarea(tarea)

    def run_until_idle(self, max_tasks: int = 50) -> list[dict[str, Any]]:
        procesadas: list[dict[str, Any]] = []
        for _ in range(max(1, int(max_tasks))):
            res = self.process_next_task()
            if res is None:
                break
            procesadas.append(res)
        return procesadas

    def start_loop(
        self,
        *,
        poll_interval_s: float = 0.5,
        stop_event: Optional[threading.Event] = None,
        max_idle_cycles: Optional[int] = None,
    ) -> int:
        self._running_daemon = True
        idle_cycles = 0
        procesadas = 0
        try:
            while True:
                if stop_event is not None and stop_event.is_set():
                    break
                res = self.process_next_task()
                if res is not None:
                    procesadas += 1
                    idle_cycles = 0
                    continue
                idle_cycles += 1
                if max_idle_cycles is not None and idle_cycles >= max_idle_cycles:
                    break
                time.sleep(max(0.05, float(poll_interval_s)))
        finally:
            self._running_daemon = False
        return procesadas

    def get_task_status(self, task_id: str) -> Optional[dict[str, Any]]:
        return self.store.obtener_tarea(task_id)

    def get_task_result(self, task_id: str) -> Optional[dict[str, Any]]:
        tarea = self.store.obtener_tarea(task_id)
        if tarea is None:
            return None
        return {
            "task_id": tarea["task_id"],
            "task_type": tarea["task_type"],
            "status": tarea["status"],
            "execution_mode": tarea.get("execution_mode"),
            "capability_id": tarea.get("capability_id"),
            "result": tarea.get("result"),
            "updated_at": tarea.get("updated_at"),
        }

    def cancel_task(self, task_id: str) -> Optional[dict[str, Any]]:
        return self.store.cancelar_tarea(task_id)

    def list_tasks(
        self,
        *,
        status: Optional[str] = None,
        queue_type: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self.store.listar_tareas(status=status, queue_type=queue_type, limit=limit)

    def list_capabilities(self) -> list[dict[str, Any]]:
        return self.store.listar_capacidades()

    def get_project_context(self, project_id: Optional[str] = None) -> dict[str, Any]:
        tarea = self.submit_task(
            task_type="project_context",
            payload={"project_id": project_id} if project_id else {},
            requester_agent="context_query",
            project_id=project_id,
            execute_now=True,
        )
        return dict(tarea.get("result") or {})

    def get_project_changes(self, project_id: Optional[str] = None) -> dict[str, Any]:
        tarea = self.submit_task(
            task_type="check_git_changes",
            payload={"project_id": project_id} if project_id else {},
            requester_agent="changes_query",
            project_id=project_id,
            execute_now=True,
        )
        return dict(tarea.get("result") or {})

    def get_metrics(self) -> dict[str, Any]:
        return self.store.obtener_metricas()

    def get_diagnostics(self) -> dict[str, Any]:
        backend_sbx, os_completo = SandboxEjecucion.detectar_backend_disponible()
        telemetria = MonitorTelemetriaHardware().muestrear()
        return {
            "ok": True,
            "db_path": str(self.store.db_path),
            "recovered_on_boot": self.recovered_on_boot,
            "daemon_running": self._running_daemon,
            "sandbox": {"backend": backend_sbx, "aislamiento_os_completo": os_completo},
            "hardware": telemetria,
            "metrics": self.get_metrics(),
            "capabilities_count": len(self.list_capabilities()),
        }

    def get_health(self) -> dict[str, Any]:
        metricas = self.get_metrics()
        return {
            "ok": True,
            "status": "ready",
            "daemon_running": self._running_daemon,
            "recovered_on_boot": self.recovered_on_boot,
            "queued_tasks": metricas["by_status"].get("queued", 0),
            "running_tasks": metricas["by_status"].get("running", 0),
            "active_capabilities": metricas["active_capabilities"],
            "slm_loaded": False,
        }
