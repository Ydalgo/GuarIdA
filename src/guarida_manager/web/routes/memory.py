# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de sesiones, chat/streaming, memoria, privacidad y apoyo clinico."""

from __future__ import annotations

import json
import logging as _logging_exc
from http import HTTPStatus
from typing import Any, Callable

_log_exc = _logging_exc.getLogger(__name__)

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]


def _get_memory(handler: Any, qs: dict[str, list[str]]) -> None:
    pid = (qs.get("proyecto_id") or [None])[0]
    sid = (qs.get("sesion_id") or [None])[0]
    inc = (qs.get("incluir_superseded") or [""])[0].lower() in ("1", "true", "si")
    handler._enviar_json(
        HTTPStatus.OK,
        {"hechos": handler.controlador.obtener_memoria(proyecto_id=pid, sesion_id=sid, incluir_superseded=inc)},
    )


def _get_clinica_historial(handler: Any, qs: dict[str, list[str]]) -> None:
    pid = (qs.get("paciente_id") or [""])[0]
    handler._enviar_json(
        HTTPStatus.OK,
        {"paciente_id": pid, "sesiones": handler.controlador.obtener_historial_clinico(pid)},
    )


def _post_chat_stream(handler: Any, body: dict[str, Any]) -> None:
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Connection", "close")
    handler.end_headers()
    try:
        for ev in handler.controlador.procesar_turno_chat_stream(
            mensaje=str(body.get("mensaje") or ""),
            sesion_id=body.get("sesion_id"),
            proyecto_id=body.get("proyecto_id"),
            modelo_id=body.get("modelo_id"),
            motor_emb_id=body.get("motor_emb_id"),
            archivos_seleccionados=body.get("archivos_seleccionados"),
            modo_rag=body.get("modo_rag"),
            autorizar_internet=bool(body.get("autorizar_internet", False)),
            permitir_fuentes_no_verificadas=bool(body.get("permitir_fuentes_no_verificadas", False)),
        ):
            linea = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
            handler.wfile.write(linea)
            handler.wfile.flush()
    except Exception as exc_st:
        err_ev = f"data: {json.dumps({'tipo': 'error', 'error': str(exc_st)}, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(err_ev)
            handler.wfile.flush()
        except Exception as _exc_ign:
            _log_exc.debug("Excepcion controlada en web/routes/memory.py: %s", _exc_ign)


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/sessions": lambda h, q: h._enviar_json(
        HTTPStatus.OK, {"sesiones": h.controlador.listar_sesiones(proyecto_id=(q.get("proyecto_id") or [None])[0])}
    ),
    "/api/sessions/messages": lambda h, q: h._enviar_json(
        HTTPStatus.OK, {"mensajes": h.controlador.obtener_mensajes_sesion((q.get("sesion_id") or [""])[0])}
    ),
    "/api/memory": _get_memory,
    "/api/clinica/pacientes": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, {"pacientes": h.controlador.listar_pacientes_clinicos()}
    ),
    "/api/clinica/historial": _get_clinica_historial,
}

_POST_ROUTES: dict[str, PostHandler] = {
    "/api/sessions": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        {
            "sesion": h.controlador.crear_sesion(
                modelo_id=b.get("modelo_id"),
                proyecto_id=b.get("proyecto_id"),
                titulo=str(b.get("titulo") or ""),
            )
        },
    ),
    "/api/memory": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        {
            "hecho": h.controlador.registrar_memoria(
                sujeto=str(b.get("sujeto") or ""),
                predicado=str(b.get("predicado") or ""),
                objeto=str(b.get("objeto") or ""),
                proyecto_id=b.get("proyecto_id"),
                sesion_id=b.get("sesion_id"),
            )
        },
    ),
    "/api/privacy": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.configurar_privacidad(str(b.get("modo") or ""))
    ),
    "/api/clinica/analizar": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.analizar_patron_clinico(str(b.get("texto") or ""))
    ),
    "/api/clinica/modo": lambda h, b: h._enviar_json(
        HTTPStatus.OK, h.controlador.configurar_modo_clinico(bool(b.get("activo", True)))
    ),
    "/api/clinica/sesiones": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        {
            "informe": h.controlador.registrar_sesion_clinica(
                paciente_id=str(b.get("paciente_id") or ""),
                texto_sesion=str(b.get("texto_sesion") or ""),
                peticion_profesional=b.get("peticion_profesional"),
                alias_clinico=b.get("alias_clinico"),
                usar_modelo=bool(b.get("usar_modelo", False)),
                observacion_multimodal=b.get("observacion_multimodal"),
            )
        },
    ),
    "/api/chat": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.procesar_turno_chat(
            mensaje=str(b.get("mensaje") or ""),
            sesion_id=b.get("sesion_id"),
            proyecto_id=b.get("proyecto_id"),
            modelo_id=b.get("modelo_id"),
            motor_emb_id=b.get("motor_emb_id"),
            archivos_seleccionados=b.get("archivos_seleccionados"),
            modo_rag=b.get("modo_rag"),
            autorizar_internet=bool(b.get("autorizar_internet", False)),
            permitir_fuentes_no_verificadas=bool(b.get("permitir_fuentes_no_verificadas", False)),
        ),
    ),
    "/api/chat/stream": _post_chat_stream,
}


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    fn = _GET_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, qs)
    return True


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    fn = _POST_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, body)
    return True


def manejar_delete(handler: Any, ruta: str, qs: dict[str, list[str]], body: dict[str, Any]) -> bool:
    if ruta != "/api/sessions":
        return False
    sid = str(body.get("sesion_id") or (qs.get("sesion_id") or [""])[0])
    handler._enviar_json(HTTPStatus.OK, {"eliminado": handler.controlador.eliminar_sesion(sid)})
    return True
