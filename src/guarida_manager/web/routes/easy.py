# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP simplificadas para el Asistente Facil (/api/easy/*)."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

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


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    if not ruta.startswith("/api/easy"):
        return False
    ctrl = handler.controlador
    if ruta == "/api/easy/status":
        handler._enviar_json(HTTPStatus.OK, obtener_estado_facil(ctrl))
        return True
    if ruta == "/api/easy/progress":
        progreso = dict(getattr(ctrl, "_progreso_facil", None) or _estado_progreso_inicial())
        handler._enviar_json(HTTPStatus.OK, progreso)
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    if not ruta.startswith("/api/easy"):
        return False
    ctrl = handler.controlador
    if ruta == "/api/easy/auto-setup":
        objetivo = str(body.get("objetivo") or "codigo").strip().lower()
        if objetivo not in ("codigo", "redaccion"):
            objetivo = "codigo"
        res = ejecutar_auto_configuracion_facil(
            ctrl,
            objetivo=objetivo,
            sincronizar_opencode=bool(body.get("sincronizar_opencode", True)),
            en_segundo_plano=bool(body.get("async", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/easy/os-tuning/apply":
        from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

        res = aplicar_optimizacion_sistema_admin(revertir=False)
        handler._enviar_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if ruta == "/api/easy/os-tuning/revert":
        from guarida_manager.os_optimizer import aplicar_optimizacion_sistema_admin

        res = aplicar_optimizacion_sistema_admin(revertir=True)
        handler._enviar_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if ruta == "/api/easy/book/index":
        gestor = GestorContinuidadLibro(ctrl.cache, libro_id=str(body.get("libro_id") or "default"))
        res = gestor.indexar_capitulo(
            capitulo=int(body.get("capitulo") or 1),
            titulo=str(body.get("titulo") or ""),
            texto=str(body.get("texto") or ""),
            resumen=body.get("resumen"),
            hechos_clave=body.get("hechos_clave") if isinstance(body.get("hechos_clave"), list) else None,
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/easy/book/context":
        gestor = GestorContinuidadLibro(ctrl.cache, libro_id=str(body.get("libro_id") or "default"))
        res = gestor.construir_contexto_redaccion(
            instruccion=str(body.get("instruccion") or ""),
            modo=str(body.get("modo") or "redaccion"),
            modelo_id=str(body.get("modelo_id") or ""),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/easy/connect-opencode":
        perfil = obtener_perfil_servidor(ctrl.cache)
        modos = perfil.get("modos") if isinstance(perfil.get("modos"), dict) else {}
        if not modos:
            mid, nombre_leg, tam = seleccionar_modelo_automatico(ctrl)
            if not mid:
                handler._enviar_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "Ejecuta primero la configuración automática."},
                )
                return True
            modos = {
                "guarida-potente": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
                "guarida-chat": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
                "guarida-rapido": {"modelo_id": mid, "nombre_legible": nombre_leg, "tamano_gb": tam, "ctx_size": 4096},
            }
        res = sincronizar_perfiles_opencode(
            body.get("ruta_opencode") or resolver_ruta_config_global_opencode(),
            modos,
            base_url=_resolver_base_url_ctrl(ctrl),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/easy/launch-worker":
        res = lanzar_worker_inferencia(ctrl)
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/easy/stop-worker":
        res = detener_worker_inferencia(ctrl)
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    return False
