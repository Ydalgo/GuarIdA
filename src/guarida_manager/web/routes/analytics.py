# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de analitica, metricas globales, informes y reportes de usuario."""

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/feedback":
        handler._enviar_json(HTTPStatus.OK, {"reportes": ctrl.listar_reportes_usuario()})
        return True
    if ruta == "/api/analytics/overview":
        mid = (qs.get("modelo_id") or [None])[0]
        sid = (qs.get("sesion_id") or [None])[0]
        handler._enviar_json(
            HTTPStatus.OK,
            ctrl.obtener_analitica_laboratorio(modelo_id=mid, sesion_id=sid),
        )
        return True
    if ruta == "/api/analytics/report":
        sid = (qs.get("sesion_id") or [None])[0]
        html_doc = ctrl.generar_html_informe_sesion(sesion_id=sid)
        handler._enviar_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html_doc.encode("utf-8"))
        return True
    if ruta == "/api/analytics/global-metrics":
        handler._enviar_json(
            HTTPStatus.OK,
            {"metricas": ctrl.cache.listar_metricas_globales()},
        )
        return True
    if ruta == "/api/analytics/ai-milestone":
        avanzar = (qs.get("avanzar") or ["1"])[0] != "0"
        handler._enviar_json(
            HTTPStatus.OK,
            ctrl.obtener_hito_ia_secuencial(avanzar=avanzar),
        )
        return True
    if ruta == "/api/analytics/calibration-times":
        hw = ctrl._obtener_hw()
        handler._enviar_json(
            HTTPStatus.OK,
            {"tiempos": ctrl.cache.resumen_tiempos_calibracion(hw.hash_hardware)},
        )
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/feedback":
        res = ctrl.crear_reporte_usuario(
            tipo=str(body.get("tipo") or "fallo"),
            titulo=str(body.get("titulo") or ""),
            descripcion=str(body.get("descripcion") or ""),
            pasos_reproducir=str(body.get("pasos_reproducir") or ""),
            capturas=body.get("capturas"),
            incluir_contexto_tecnico=bool(body.get("incluir_contexto_tecnico", True)),
        )
        handler._enviar_json(HTTPStatus.CREATED, {"reporte": res})
        return True
    if ruta == "/api/analytics/demo-ast":
        res = ctrl.ejecutar_demo_ast(proyecto_id=body.get("proyecto_id"))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/analytics/export-github-metrics":
        res = ctrl.exportar_metricas_publicas_github()
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/analytics/ai-milestone/next":
        res = ctrl.obtener_hito_ia_secuencial(avanzar=True)
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    return False
