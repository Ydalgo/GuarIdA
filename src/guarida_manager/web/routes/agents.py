# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de agentes, coordinador CPU y sincronizacion OpenCode."""

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/opencode/status":
        pid = (qs.get("proyecto_id") or [None])[0]
        handler._enviar_json(HTTPStatus.OK, ctrl.estado_opencode(proyecto_id=pid))
        return True
    if ruta == "/api/coordinador/status":
        handler._enviar_json(HTTPStatus.OK, ctrl.estado_coordinador_cpu())
        return True
    if ruta == "/api/agents/status":
        handler._enviar_json(HTTPStatus.OK, ctrl.estado_orquestador_agentes())
        return True
    if ruta == "/api/agents/traces":
        trace_id = (qs.get("trace_id") or [None])[0]
        limite = int((qs.get("limite") or ["20"])[0] or 20)
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_trazas_agentes(trace_id=trace_id, limite=limite))
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/opencode/sync":
        res = ctrl.sincronizar_opencode(
            destino=str(body.get("destino") or "global"),
            proyecto_id=body.get("proyecto_id"),
            modelo_id=body.get("modelo_id"),
            version_esquema=body.get("version_esquema"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/coordinador/route":
        res = ctrl.enrutar_con_coordinador_cpu(
            consulta=str(body.get("consulta") or ""),
            proyecto_id=body.get("proyecto_id"),
            tiene_imagen=bool(body.get("tiene_imagen")),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/agents/run":
        if handler._es_peticion_externa() and body.get("cambios") is not None:
            handler._enviar_json(
                HTTPStatus.FORBIDDEN,
                {"error": "Por seguridad, no se permite inyectar cambios de código vía API desde red externa/LAN."},
            )
            return True
        res = ctrl.ejecutar_orquestador_agentes(
            tarea=str(body.get("tarea") or ""),
            proyecto_id=body.get("proyecto_id"),
            cambios_propuestos=body.get("cambios"),
            comando_test=body.get("comando_test"),
            max_iteraciones=int(body.get("max_iteraciones") or 2),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    return False
