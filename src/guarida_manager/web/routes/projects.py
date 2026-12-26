# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de proyectos, archivos AST, RAG guardado y especialidades."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Callable

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]
DeleteHandler = Callable[[Any, dict[str, list[str]], dict[str, Any]], None]


def _get_rag_capacity(handler: Any, qs: dict[str, list[str]]) -> None:
    pid = (qs.get("proyecto_id") or [None])[0]
    sel_raw = (qs.get("archivos") or [""])[0]
    sel = [s for s in sel_raw.split(",") if s] if sel_raw else None
    handler._enviar_json(
        HTTPStatus.OK,
        handler.controlador.obtener_prevision_capacidad_proyecto(proyecto_id=pid, archivos_seleccionados=sel),
    )


def _get_project_files(handler: Any, qs: dict[str, list[str]]) -> None:
    pid = (qs.get("proyecto_id") or [""])[0]
    if not pid:
        raise ValueError("Se requiere 'proyecto_id'.")
    semilla = (qs.get("semilla") or [None])[0]
    handler._enviar_json(HTTPStatus.OK, handler.controlador.obtener_archivos_y_grafo_proyecto(pid, semilla=semilla))


def _get_especialidad_docs(handler: Any, qs: dict[str, list[str]]) -> None:
    esp = (qs.get("especialidad") or ["psicologia_psiquiatria"])[0]
    handler._enviar_json(
        HTTPStatus.OK,
        {"especialidad": esp, "documentos": handler.controlador.listar_documentos_rag_especialidad(esp)},
    )


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/projects": lambda h, _q: h._enviar_json(HTTPStatus.OK, {"proyectos": h.controlador.listar_proyectos()}),
    "/api/rags/saved": lambda h, _q: h._enviar_json(HTTPStatus.OK, {"rags": h.controlador.listar_rags_guardados()}),
    "/api/rag/capacity": _get_rag_capacity,
    "/api/projects/files": _get_project_files,
    "/api/rag/especialidades": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, {"especialidades": h.controlador.listar_especialidades_rag()}
    ),
    "/api/rag/especialidades/documentos": _get_especialidad_docs,
}

_POST_ROUTES: dict[str, PostHandler] = {
    "/api/projects": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        h.controlador.crear_proyecto(
            nombre=str(b.get("nombre") or ""),
            ruta_directorio=str(b.get("ruta_directorio") or ""),
            descripcion=str(b.get("descripcion") or ""),
        ),
    ),
    "/api/projects/from-files": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        h.controlador.crear_proyecto_desde_archivos(
            nombre=str(b.get("nombre") or ""),
            archivos=list(b.get("archivos") or []),
            descripcion=str(b.get("descripcion") or ""),
        ),
    ),
    "/api/projects/files/add": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.agregar_archivos_proyecto(
            proyecto_id=str(b.get("proyecto_id") or ""),
            archivos=list(b.get("archivos") or []),
        ),
    ),
    "/api/rags/save": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.guardar_rag_proyecto(
            proyecto_id=str(b.get("proyecto_id") or ""),
            nombre_archivo=b.get("nombre"),
        ),
    ),
    "/api/rags/load": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.cargar_rag_guardado(
            ruta_o_archivo=str(b.get("archivo") or b.get("ruta") or ""),
            nuevo_nombre=b.get("nombre"),
        ),
    ),
    "/api/projects/index": lambda h, b: h._enviar_json(
        HTTPStatus.OK, {"resumen": h.controlador.indexar_proyecto(str(b.get("proyecto_id") or ""))}
    ),
    "/api/rag/especialidades/aprovisionar": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.aprovisionar_rag_especialidad(
            especialidad=str(b.get("especialidad") or ""),
            pais=str(b.get("pais") or "ALL"),
        ),
    ),
    "/api/rag/especialidades/documento/estado": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.cambiar_estado_documento_rag_especialidad(
            doc_id=str(b.get("doc_id") or ""),
            estado=str(b.get("estado") or ""),
        ),
    ),
    "/api/rag/especialidades/documento/propio": lambda h, b: h._enviar_json(
        HTTPStatus.CREATED,
        h.controlador.incorporar_documento_propio_rag_especialidad(
            especialidad=str(b.get("especialidad") or ""),
            titulo=str(b.get("titulo") or ""),
            contenido=str(b.get("contenido") or ""),
            pais=str(b.get("pais") or "ALL"),
        ),
    ),
}

_DELETE_ROUTES: dict[str, DeleteHandler] = {
    "/api/projects": lambda h, q, b: h._enviar_json(
        HTTPStatus.OK, {"eliminado": h.controlador.eliminar_proyecto(str(b.get("proyecto_id") or (q.get("proyecto_id") or [""])[0]))}
    ),
    "/api/projects/files": lambda h, q, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.eliminar_archivo_proyecto(
            str(b.get("proyecto_id") or (q.get("proyecto_id") or [""])[0]),
            str(b.get("ruta_relativa") or (q.get("ruta_relativa") or [""])[0]),
        ),
    ),
    "/api/rag/especialidades/documento": lambda h, q, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.borrar_documento_rag_especialidad(str(b.get("doc_id") or (q.get("doc_id") or [""])[0])),
    ),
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
    fn = _DELETE_ROUTES.get(ruta)
    if fn is None:
        return False
    fn(handler, qs, body)
    return True
