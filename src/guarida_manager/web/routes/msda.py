# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP del Motor MSDA (/api/msda/*) para catalogos, plantillas, DAG y UI dinamica."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Callable

from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA
from guarida_manager.msda.templates import PlantillaError

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]


def _get_msda_health(handler: Any, _qs: dict[str, list[str]]) -> None:
    motor = handler.controlador.motor_msda
    salud = motor.estado_salud()
    salud["etags"] = {
        "catalogo": motor.sincronizador.etag_dominio("catalogo"),
        "plantilla": motor.sincronizador.etag_dominio("plantilla"),
        "modelo": motor.sincronizador.etag_dominio("modelo"),
    }
    handler._enviar_json(HTTPStatus.OK, salud)


def _get_msda_catalogos(handler: Any, qs: dict[str, list[str]]) -> None:
    categoria = str((qs.get("categoria") or [""])[0]).strip()
    if not categoria:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El parametro 'categoria' es obligatorio."})
        return
    handler._enviar_json(
        HTTPStatus.OK,
        {"categoria": categoria, "items": handler.controlador.motor_msda.listar_catalogo(categoria)},
    )


def _get_msda_plantilla(handler: Any, pid: str) -> None:
    tpl = handler.controlador.motor_msda.obtener_plantilla(pid)
    if tpl is None:
        handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Plantilla no encontrada: {pid}"})
        return
    handler._enviar_json(
        HTTPStatus.OK,
        {
            "plantilla_id": tpl.plantilla_id,
            "categoria": tpl.categoria,
            "version": tpl.version,
            "contenido": tpl.contenido,
            "variables_requeridas": list(tpl.variables_requeridas),
            "valores_defecto": tpl.valores_defecto,
            "tipos_variables": tpl.tipos_variables,
            "sha256": tpl.sha256,
        },
    )


def _get_msda_dependencias(handler: Any, nodo_id: str, qs: dict[str, list[str]]) -> None:
    ram_raw = (qs.get("ram_gb") or [None])[0]
    ram_gb = float(ram_raw) if ram_raw is not None and str(ram_raw).strip() else None
    ev = handler.controlador.motor_msda.evaluar_dependencias(nodo_id, ram_disponible_gb=ram_gb)
    handler._enviar_json(
        HTTPStatus.OK,
        {
            "nodo_id": ev.nodo_id,
            "estado": ev.estado,
            "motivos": ev.motivos,
            "orden_resolucion": ev.orden_resolucion,
            "faltantes": ev.faltantes,
            "opcionales_faltantes": ev.opcionales_faltantes,
        },
    )


def _post_msda_render(handler: Any, body: dict[str, Any]) -> None:
    pid = str(body.get("plantilla_id") or "").strip()
    contexto = body.get("contexto") if isinstance(body.get("contexto"), dict) else {}
    if not pid:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'plantilla_id' es obligatorio."})
        return
    try:
        renderizado = handler.controlador.motor_msda.renderizar_plantilla(pid, contexto)
        handler._enviar_json(HTTPStatus.OK, {"plantilla_id": pid, "texto": renderizado})
    except KeyError as exc:
        handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
    except PlantillaError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def _post_msda_evento(handler: Any, body: dict[str, Any]) -> None:
    tipo = str(body.get("tipo_evento") or "").strip()
    if not tipo:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'tipo_evento' es obligatorio."})
        return
    ent_tipo = str(body.get("entidad_tipo") or "sistema").strip()
    ent_id = str(body.get("entidad_id") or "global").strip()
    payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
    res = handler.controlador.motor_msda.emitir_evento(tipo, ent_tipo, ent_id, payload=payload)
    handler._enviar_json(HTTPStatus.OK, res)


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/msda/health": _get_msda_health,
    "/api/msda/ui/fases": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, {"fases": CatalogoDinamicoMSDA(h.controlador.motor_msda).listar_fases_ui()}
    ),
    "/api/msda/catalogos": _get_msda_catalogos,
}

_POST_ROUTES: dict[str, PostHandler] = {
    "/api/msda/plantillas/render": _post_msda_render,
    "/api/msda/eventos": _post_msda_evento,
}


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    if not ruta.startswith("/api/msda"):
        return False
    fn = _GET_ROUTES.get(ruta)
    if fn is not None:
        fn(handler, qs)
        return True
    if ruta.startswith("/api/msda/plantillas/"):
        _get_msda_plantilla(handler, ruta.split("/api/msda/plantillas/", 1)[1].strip("/"))
        return True
    if ruta.startswith("/api/msda/dependencias/"):
        _get_msda_dependencias(handler, ruta.split("/api/msda/dependencias/", 1)[1].strip("/"), qs)
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    fn = _POST_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, body)
    return True
