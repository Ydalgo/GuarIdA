# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de sesiones, chat/streaming, memoria, privacidad y apoyo clinico."""

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/sessions":
        pid = (qs.get("proyecto_id") or [None])[0]
        handler._enviar_json(HTTPStatus.OK, {"sesiones": ctrl.listar_sesiones(proyecto_id=pid)})
        return True
    if ruta == "/api/sessions/messages":
        sid = (qs.get("sesion_id") or [""])[0]
        handler._enviar_json(HTTPStatus.OK, {"mensajes": ctrl.obtener_mensajes_sesion(sid)})
        return True
    if ruta == "/api/memory":
        pid = (qs.get("proyecto_id") or [None])[0]
        sid = (qs.get("sesion_id") or [None])[0]
        inc = (qs.get("incluir_superseded") or [""])[0].lower() in ("1", "true", "si")
        handler._enviar_json(
            HTTPStatus.OK,
            {"hechos": ctrl.obtener_memoria(proyecto_id=pid, sesion_id=sid, incluir_superseded=inc)},
        )
        return True
    if ruta == "/api/clinica/pacientes":
        handler._enviar_json(HTTPStatus.OK, {"pacientes": ctrl.listar_pacientes_clinicos()})
        return True
    if ruta == "/api/clinica/historial":
        pid = (qs.get("paciente_id") or [""])[0]
        handler._enviar_json(
            HTTPStatus.OK,
            {"paciente_id": pid, "sesiones": ctrl.obtener_historial_clinico(pid)},
        )
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/sessions":
        res = ctrl.crear_sesion(
            modelo_id=body.get("modelo_id"),
            proyecto_id=body.get("proyecto_id"),
            titulo=str(body.get("titulo") or ""),
        )
        handler._enviar_json(HTTPStatus.CREATED, {"sesion": res})
        return True
    if ruta == "/api/memory":
        res = ctrl.registrar_memoria(
            sujeto=str(body.get("sujeto") or ""),
            predicado=str(body.get("predicado") or ""),
            objeto=str(body.get("objeto") or ""),
            proyecto_id=body.get("proyecto_id"),
            sesion_id=body.get("sesion_id"),
        )
        handler._enviar_json(HTTPStatus.CREATED, {"hecho": res})
        return True
    if ruta == "/api/privacy":
        res = ctrl.configurar_privacidad(str(body.get("modo") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/clinica/analizar":
        res = ctrl.analizar_patron_clinico(str(body.get("texto") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/clinica/modo":
        res = ctrl.configurar_modo_clinico(bool(body.get("activo", True)))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/clinica/sesiones":
        res = ctrl.registrar_sesion_clinica(
            paciente_id=str(body.get("paciente_id") or ""),
            texto_sesion=str(body.get("texto_sesion") or ""),
            peticion_profesional=body.get("peticion_profesional"),
            alias_clinico=body.get("alias_clinico"),
            usar_modelo=bool(body.get("usar_modelo", False)),
            observacion_multimodal=body.get("observacion_multimodal"),
        )
        handler._enviar_json(HTTPStatus.CREATED, {"informe": res})
        return True
    if ruta == "/api/chat":
        res = ctrl.procesar_turno_chat(
            mensaje=str(body.get("mensaje") or ""),
            sesion_id=body.get("sesion_id"),
            proyecto_id=body.get("proyecto_id"),
            modelo_id=body.get("modelo_id"),
            motor_emb_id=body.get("motor_emb_id"),
            archivos_seleccionados=body.get("archivos_seleccionados"),
            modo_rag=body.get("modo_rag"),
            autorizar_internet=bool(body.get("autorizar_internet", False)),
            permitir_fuentes_no_verificadas=bool(body.get("permitir_fuentes_no_verificadas", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/chat/stream":
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "close")
        handler.end_headers()
        try:
            for ev in ctrl.procesar_turno_chat_stream(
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
        return True
    return False


def manejar_delete(handler: Any, ruta: str, qs: dict[str, list[str]], body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/sessions":
        sid = str(body.get("sesion_id") or (qs.get("sesion_id") or [""])[0])
        handler._enviar_json(HTTPStatus.OK, {"eliminado": ctrl.eliminar_sesion(sid)})
        return True
    return False
