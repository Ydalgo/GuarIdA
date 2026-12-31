# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP simplificadas para el Asistente Facil (/api/easy/*)."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Callable

from guarida_manager.inference_server.easy_setup import (
    _estado_progreso_inicial,
    _resolver_base_url_ctrl,
    detener_worker_inferencia,
    ejecutar_auto_configuracion_facil,
    lanzar_worker_inferencia,
    obtener_estado_facil,
    seleccionar_modelo_automatico,
)
from guarida_manager.inference_server.gates import obtener_perfil_servidor
from guarida_manager.inference_server.redaccion import GestorContinuidadLibro
from guarida_manager.opencode_integrator import (
    resolver_ruta_config_global_opencode,
    sincronizar_perfiles_opencode,
)

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]


def _get_easy_progress(handler: Any, _qs: dict[str, list[str]]) -> None:
    progreso = dict(getattr(handler.controlador, "_progreso_facil", None) or _estado_progreso_inicial())
    handler._enviar_json(HTTPStatus.OK, progreso)


def _post_auto_setup(handler: Any, body: dict[str, Any]) -> None:
    objetivo = str(body.get("objetivo") or "codigo").strip().lower()
    if objetivo not in ("codigo", "redaccion"):
        objetivo = "codigo"
    res = ejecutar_auto_configuracion_facil(
        handler.controlador,
        objetivo=objetivo,
        sincronizar_opencode=bool(body.get("sincronizar_opencode", True)),
        en_segundo_plano=bool(body.get("async", True)),
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_os_tuning(handler: Any, *, revertir: bool) -> None:
    from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

    res = aplicar_optimizacion_sistema_admin(revertir=revertir)
    handler._enviar_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)


def _post_book_index(handler: Any, body: dict[str, Any]) -> None:
    gestor = GestorContinuidadLibro(handler.controlador.cache, libro_id=str(body.get("libro_id") or "default"))
    res = gestor.indexar_capitulo(
        capitulo=int(body.get("capitulo") or 1),
        titulo=str(body.get("titulo") or ""),
        texto=str(body.get("texto") or ""),
        resumen=body.get("resumen"),
        hechos_clave=body.get("hechos_clave") if isinstance(body.get("hechos_clave"), list) else None,
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_book_context(handler: Any, body: dict[str, Any]) -> None:
    gestor = GestorContinuidadLibro(handler.controlador.cache, libro_id=str(body.get("libro_id") or "default"))
    res = gestor.construir_contexto_redaccion(
        instruccion=str(body.get("instruccion") or ""),
        modo=str(body.get("modo") or "redaccion"),
        modelo_id=str(body.get("modelo_id") or ""),
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_connect_opencode(handler: Any, body: dict[str, Any]) -> None:
    ctrl = handler.controlador
    perfil = obtener_perfil_servidor(ctrl.cache)
    modos = perfil.get("modos") if isinstance(perfil.get("modos"), dict) else {}
    if not modos:
        mid, nombre_leg, tam = seleccionar_modelo_automatico(ctrl)
        if not mid:
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Ejecuta primero la configuración automática."},
            )
            return
        modos = {
            "guarida-potente": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
            "guarida-chat": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
            "guarida-rapido": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
        }
    ruta_oc_raw = body.get("ruta_opencode")
    if ruta_oc_raw:
        from pathlib import Path as _Path

        ruta_oc_s = str(ruta_oc_raw).strip()
        if ".." in ruta_oc_s.replace("\\", "/").split("/"):
            handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Ruta opencode invalida (path traversal)."})
            return
        ruta_oc_path = _Path(ruta_oc_s).resolve()
        partes_low = {p.lower() for p in ruta_oc_path.parts}
        if ruta_oc_path.suffix.lower() != ".json" or partes_low.intersection({"windows", "system32", ".ssh", "etc"}):
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Solo se permite escribir archivos de configuracion .json fuera de rutas de sistema."},
            )
            return
        ruta_oc_dest: Any = ruta_oc_path
    else:
        ruta_oc_dest = resolver_ruta_config_global_opencode()
    res = sincronizar_perfiles_opencode(
        ruta_oc_dest,
        modos,
        base_url=_resolver_base_url_ctrl(ctrl),
    )
    handler._enviar_json(HTTPStatus.OK, res)


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/easy/status": lambda h, _q: h._enviar_json(HTTPStatus.OK, obtener_estado_facil(h.controlador)),
    "/api/easy/progress": _get_easy_progress,
}

_POST_ROUTES: dict[str, PostHandler] = {
    "/api/easy/auto-setup": _post_auto_setup,
    "/api/easy/os-tuning/apply": lambda h, _b: _post_os_tuning(h, revertir=False),
    "/api/easy/os-tuning/revert": lambda h, _b: _post_os_tuning(h, revertir=True),
    "/api/easy/book/index": _post_book_index,
    "/api/easy/book/context": _post_book_context,
    "/api/easy/connect-opencode": _post_connect_opencode,
    "/api/easy/launch-worker": lambda h, _b: h._enviar_json(HTTPStatus.OK, lanzar_worker_inferencia(h.controlador)),
    "/api/easy/stop-worker": lambda h, _b: h._enviar_json(HTTPStatus.OK, detener_worker_inferencia(h.controlador)),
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
