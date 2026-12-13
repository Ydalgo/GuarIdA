# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor de eventos y cola proactiva para Local Worker (Etapa 4)."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Callable, Optional

from guarida_manager.worker.queue_store import WorkerQueueStore

EVENTOS_WORKER_SOPORTADOS = (
    "FILE_CREATED",
    "FILE_MODIFIED",
    "GIT_COMMIT",
    "TEST_FAILED",
    "AGENT_IDLE",
)


class GestorEventosProactivos:
    """Registra eventos en worker_events y encola tareas proactivas de baja prioridad."""

    def __init__(self, store: WorkerQueueStore) -> None:
        self.store = store

    def registrar_y_procesar(
        self,
        event_type: str,
        *,
        project_id: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        ev_type = str(event_type or "").strip().upper()
        if ev_type not in EVENTOS_WORKER_SOPORTADOS:
            raise ValueError(f"Tipo de evento no soportado: '{event_type}'")

        datos = dict(payload or {})
        event_id = f"wev_{uuid.uuid4().hex[:12]}"
        ahora = time.time()

        with self.store._sesion() as conn:
            conn.execute(
                """
                INSERT INTO worker_events (event_id, event_type, project_id, payload_json, processed, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (event_id, ev_type, project_id, json.dumps(datos, ensure_ascii=False), ahora),
            )

        tareas_encoladas: list[dict[str, Any]] = []
        if ev_type in ("FILE_CREATED", "FILE_MODIFIED"):
            archivos = [str(a) for a in (datos.get("changed_files") or [])]
            if archivos:
                t_sel = self.store.encolar_tarea(
                    task_type="select_tests",
                    payload={"changed_files": archivos},
                    queue_type="proactive",
                    priority=20,
                    requester_agent="proactive_watcher",
                    project_id=project_id,
                )
                tareas_encoladas.append(t_sel)
            if any(a.lower().endswith(".md") for a in archivos):
                t_doc = self.store.encolar_tarea(
                    task_type="validate_documentation",
                    payload={},
                    queue_type="proactive",
                    priority=15,
                    requester_agent="proactive_watcher",
                    project_id=project_id,
                )
                tareas_encoladas.append(t_doc)
        elif ev_type == "GIT_COMMIT":
            t_git = self.store.encolar_tarea(
                task_type="check_git_changes",
                payload={},
                queue_type="proactive",
                priority=20,
                requester_agent="proactive_watcher",
                project_id=project_id,
            )
            tareas_encoladas.append(t_git)
        elif ev_type == "TEST_FAILED":
            t_ctx = self.store.encolar_tarea(
                task_type="project_context",
                payload={"trigger": "TEST_FAILED", **datos},
                queue_type="proactive",
                priority=30,
                requester_agent="proactive_watcher",
                project_id=project_id,
            )
            tareas_encoladas.append(t_ctx)

        return {
            "event_id": event_id,
            "event_type": ev_type,
            "proactive_tasks": tareas_encoladas,
        }

    def crear_callback_vigilante(
        self, project_id: Optional[str] = None
    ) -> Callable[[list[str]], dict[str, Any]]:
        """Devuelve un callback compatible con VigilanteArchivosProyecto."""

        def _on_cambio(rutas: list[str]) -> dict[str, Any]:
            return self.registrar_y_procesar(
                "FILE_MODIFIED",
                project_id=project_id,
                payload={"changed_files": list(rutas)},
            )

        return _on_cambio

    def detectar_automatizaciones_repetitivas(self, min_repeticiones: int = 3) -> list[dict[str, Any]]:
        """Detecta tareas repetidas frecuentemente para sugerir automatizaciones proactivas."""
        with self.store._sesion() as conn:
            filas = conn.execute(
                """
                SELECT task_type, COUNT(*) AS total
                FROM worker_tasks
                GROUP BY task_type
                HAVING COUNT(*) >= ?
                ORDER BY total DESC
                """,
                (int(min_repeticiones),),
            ).fetchall()
        return [
            {
                "task_type": f["task_type"],
                "repeticiones": int(f["total"]),
                "sugerencia": f"Automatizar '{f['task_type']}' en cola proactiva / MSDA.",
            }
            for f in filas
        ]
