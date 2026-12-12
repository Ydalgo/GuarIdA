# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP del subsistema GuarIdA Local Worker (/api/worker/*)."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    if not ruta.startswith("/api/worker"):
        return False
    svc = handler.controlador.worker_service

    if ruta == "/api/worker/health":
        handler._enviar_json(HTTPStatus.OK, svc.get_health())
        return True
    if ruta == "/api/worker/metrics":
        handler._enviar_json(HTTPStatus.OK, svc.get_metrics())
        return True
    if ruta == "/api/worker/capabilities":
        handler._enviar_json(HTTPStatus.OK, {"capabilities": svc.list_capabilities()})
        return True
    if ruta == "/api/worker/context":
        pid = (qs.get("project_id") or qs.get("proyecto_id") or [None])[0]
        handler._enviar_json(HTTPStatus.OK, svc.get_project_context(project_id=pid))
        return True
    if ruta == "/api/worker/tasks":
        status = (qs.get("status") or [None])[0]
        queue_type = (qs.get("queue_type") or [None])[0]
        limit = int((qs.get("limit") or ["50"])[0] or 50)
        handler._enviar_json(
            HTTPStatus.OK,
            {"tasks": svc.list_tasks(status=status, queue_type=queue_type, limit=limit)},
        )
        return True
    if ruta.startswith("/api/worker/tasks/"):
        partes = [p for p in ruta.split("/") if p]
        if len(partes) == 4:
            task_id = partes[3]
            tarea = svc.get_task_status(task_id)
            if tarea is None:
                handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Tarea no encontrada: {task_id}"})
            else:
                handler._enviar_json(HTTPStatus.OK, tarea)
            return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    if not ruta.startswith("/api/worker"):
        return False
    svc = handler.controlador.worker_service

    if ruta == "/api/worker/tasks":
        task_type = str(body.get("task_type") or "").strip()
        if not task_type:
            handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'task_type' es obligatorio."})
            return True
        tarea = svc.submit_task(
            task_type=task_type,
            payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
            queue_type=str(body.get("queue_type") or "reactive"),
            priority=int(body.get("priority") or 50),
            requester_agent=str(body.get("requester_agent") or "http_api"),
            project_id=body.get("project_id"),
            idempotency_key=body.get("idempotency_key"),
            execute_now=bool(body.get("execute_now", False)),
        )
        handler._enviar_json(HTTPStatus.OK, tarea)
        return True

    if ruta.startswith("/api/worker/tasks/") and ruta.endswith("/cancel"):
        partes = [p for p in ruta.split("/") if p]
        if len(partes) == 5 and partes[4] == "cancel":
            task_id = partes[3]
            tarea = svc.cancel_task(task_id)
            if tarea is None:
                handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Tarea no encontrada: {task_id}"})
            else:
                handler._enviar_json(HTTPStatus.OK, tarea)
            return True
    return False
