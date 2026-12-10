# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de proyectos, archivos AST, RAG guardado y especialidades."""

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/projects":
        handler._enviar_json(HTTPStatus.OK, {"proyectos": ctrl.listar_proyectos()})
        return True
    if ruta == "/api/rags/saved":
        handler._enviar_json(HTTPStatus.OK, {"rags": ctrl.listar_rags_guardados()})
        return True
    if ruta == "/api/rag/capacity":
        pid = (qs.get("proyecto_id") or [None])[0]
        sel_raw = (qs.get("archivos") or [""])[0]
        sel = [s for s in sel_raw.split(",") if s] if sel_raw else None
        handler._enviar_json(
            HTTPStatus.OK,
            ctrl.obtener_prevision_capacidad_proyecto(proyecto_id=pid, archivos_seleccionados=sel),
        )
        return True
    if ruta == "/api/projects/files":
        pid = (qs.get("proyecto_id") or [""])[0]
        if not pid:
            raise ValueError("Se requiere 'proyecto_id'.")
        semilla = (qs.get("semilla") or [None])[0]
        handler._enviar_json(
            HTTPStatus.OK,
            ctrl.obtener_archivos_y_grafo_proyecto(pid, semilla=semilla),
        )
        return True
    if ruta == "/api/rag/especialidades":
        handler._enviar_json(HTTPStatus.OK, {"especialidades": ctrl.listar_especialidades_rag()})
        return True
    if ruta == "/api/rag/especialidades/documentos":
        esp = (qs.get("especialidad") or ["psicologia_psiquiatria"])[0]
        handler._enviar_json(
            HTTPStatus.OK,
            {"especialidad": esp, "documentos": ctrl.listar_documentos_rag_especialidad(esp)},
        )
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/projects":
        res = ctrl.crear_proyecto(
            nombre=str(body.get("nombre") or ""),
            ruta_directorio=str(body.get("ruta_directorio") or ""),
            descripcion=str(body.get("descripcion") or ""),
        )
        handler._enviar_json(HTTPStatus.CREATED, res)
        return True
    if ruta == "/api/projects/from-files":
        res = ctrl.crear_proyecto_desde_archivos(
            nombre=str(body.get("nombre") or ""),
            archivos=list(body.get("archivos") or []),
            descripcion=str(body.get("descripcion") or ""),
        )
        handler._enviar_json(HTTPStatus.CREATED, res)
        return True
    if ruta == "/api/projects/files/add":
        res = ctrl.agregar_archivos_proyecto(
            proyecto_id=str(body.get("proyecto_id") or ""),
            archivos=list(body.get("archivos") or []),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/rags/save":
        res = ctrl.guardar_rag_proyecto(
            proyecto_id=str(body.get("proyecto_id") or ""),
            nombre_archivo=body.get("nombre"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/rags/load":
        res = ctrl.cargar_rag_guardado(
            ruta_o_archivo=str(body.get("archivo") or body.get("ruta") or ""),
            nuevo_nombre=body.get("nombre"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/projects/index":
        res = ctrl.indexar_proyecto(str(body.get("proyecto_id") or ""))
        handler._enviar_json(HTTPStatus.OK, {"resumen": res})
        return True
    if ruta == "/api/rag/especialidades/aprovisionar":
        res = ctrl.aprovisionar_rag_especialidad(
            especialidad=str(body.get("especialidad") or ""),
            pais=str(body.get("pais") or "ALL"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/rag/especialidades/documento/estado":
        res = ctrl.cambiar_estado_documento_rag_especialidad(
            doc_id=str(body.get("doc_id") or ""),
            estado=str(body.get("estado") or ""),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/rag/especialidades/documento/propio":
        res = ctrl.incorporar_documento_propio_rag_especialidad(
            especialidad=str(body.get("especialidad") or ""),
            titulo=str(body.get("titulo") or ""),
            contenido=str(body.get("contenido") or ""),
            pais=str(body.get("pais") or "ALL"),
        )
        handler._enviar_json(HTTPStatus.CREATED, res)
        return True
    return False


def manejar_delete(handler: Any, ruta: str, qs: dict[str, list[str]], body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/projects":
        pid = str(body.get("proyecto_id") or (qs.get("proyecto_id") or [""])[0])
        handler._enviar_json(HTTPStatus.OK, {"eliminado": ctrl.eliminar_proyecto(pid)})
        return True
    if ruta == "/api/projects/files":
        pid = str(body.get("proyecto_id") or (qs.get("proyecto_id") or [""])[0])
        rel = str(body.get("ruta_relativa") or (qs.get("ruta_relativa") or [""])[0])
        handler._enviar_json(HTTPStatus.OK, ctrl.eliminar_archivo_proyecto(pid, rel))
        return True
    if ruta == "/api/rag/especialidades/documento":
        did = str(body.get("doc_id") or (qs.get("doc_id") or [""])[0])
        handler._enviar_json(HTTPStatus.OK, ctrl.borrar_documento_rag_especialidad(did))
        return True
    return False
