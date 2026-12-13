# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP del Motor MSDA (/api/msda/*) para catalogos, plantillas, DAG y UI dinamica."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA
from guarida_manager.msda.templates import PlantillaError


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    if not ruta.startswith("/api/msda"):
        return False
    motor = handler.controlador.motor_msda
    cat = CatalogoDinamicoMSDA(motor)

    if ruta == "/api/msda/health":
        salud = motor.estado_salud()
        salud["etags"] = {
            "catalogo": motor.sincronizador.etag_dominio("catalogo"),
            "plantilla": motor.sincronizador.etag_dominio("plantilla"),
            "modelo": motor.sincronizador.etag_dominio("modelo"),
        }
        handler._enviar_json(HTTPStatus.OK, salud)
        return True

    if ruta == "/api/msda/ui/fases":
        handler._enviar_json(HTTPStatus.OK, {"fases": cat.listar_fases_ui()})
        return True

    if ruta == "/api/msda/catalogos":
        categoria = str((qs.get("categoria") or [""])[0]).strip()
        if not categoria:
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST, {"error": "El parametro 'categoria' es obligatorio."}
            )
            return True
        handler._enviar_json(
            HTTPStatus.OK,
            {"categoria": categoria, "items": motor.listar_catalogo(categoria)},
        )
        return True

    if ruta.startswith("/api/msda/plantillas/"):
        pid = ruta.split("/api/msda/plantillas/", 1)[1].strip("/")
        tpl = motor.obtener_plantilla(pid)
        if tpl is None:
            handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Plantilla no encontrada: {pid}"})
        else:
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
        return True

    if ruta.startswith("/api/msda/dependencias/"):
        nodo_id = ruta.split("/api/msda/dependencias/", 1)[1].strip("/")
        ram_raw = (qs.get("ram_gb") or [None])[0]
        ram_gb = float(ram_raw) if ram_raw is not None and str(ram_raw).strip() else None
        ev = motor.evaluar_dependencias(nodo_id, ram_disponible_gb=ram_gb)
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
        return True

    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    if not ruta.startswith("/api/msda"):
        return False
    motor = handler.controlador.motor_msda

    if ruta == "/api/msda/plantillas/render":
        pid = str(body.get("plantilla_id") or "").strip()
        contexto = body.get("contexto") if isinstance(body.get("contexto"), dict) else {}
        if not pid:
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST, {"error": "El campo 'plantilla_id' es obligatorio."}
            )
            return True
        try:
            renderizado = motor.renderizar_plantilla(pid, contexto)
            handler._enviar_json(HTTPStatus.OK, {"plantilla_id": pid, "texto": renderizado})
        except KeyError as exc:
            handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except PlantillaError as exc:
            handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return True

    if ruta == "/api/msda/eventos":
        tipo = str(body.get("tipo_evento") or "").strip()
        ent_tipo = str(body.get("entidad_tipo") or "sistema").strip()
        ent_id = str(body.get("entidad_id") or "global").strip()
        payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
        if not tipo:
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST, {"error": "El campo 'tipo_evento' es obligatorio."}
            )
            return True
        res = motor.emitir_evento(tipo, ent_tipo, ent_id, payload=payload)
        handler._enviar_json(HTTPStatus.OK, res)
        return True

    return False
