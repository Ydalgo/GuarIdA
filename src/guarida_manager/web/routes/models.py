# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de catalogo de modelos, descargas, calibracion, evaluacion y motor."""

from http import HTTPStatus
from typing import Any


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/settings/fine-tuning":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_ajuste_fino())
        return True
    if ruta == "/api/downloads/progress":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_progreso_descargas())
        return True
    if ruta == "/api/calibration/progress":
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_progreso_calibracion())
        return True
    if ruta == "/api/models/recommendations":
        obj = (qs.get("objetivo") or ["equilibrado"])[0]
        handler._enviar_json(HTTPStatus.OK, ctrl.obtener_recomendaciones_por_hardware(objetivo=obj))
        return True
    if ruta == "/api/models/recommend-for-task":
        tarea = (qs.get("tarea") or ["general"])[0]
        handler._enviar_json(HTTPStatus.OK, ctrl.seleccionar_mejor_modelo_tarea(tarea=tarea))
        return True
    if ruta == "/api/models":
        handler._enviar_json(
            HTTPStatus.OK,
            {
                "modelos": ctrl.listar_catalogo_modelos(),
                "emb_ganadores": ctrl.obtener_ganadores_embedding(),
            },
        )
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/models/tune":
        res = ctrl.afinar_modelos(modelo_id=body.get("modelo_id"))
        handler._enviar_json(HTTPStatus.OK, {"afinados": res})
        return True
    if ruta == "/api/models/sweep":
        res = ctrl.ejecutar_barrido_real_modelo(
            modelo_id=str(body.get("modelo_id") or ""),
            perfil=str(body.get("perfil") or "rapido"),
            en_segundo_plano=bool(body.get("async", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/calibrate-cam":
        res = ctrl.calibrar_adaptativo_cam(
            modelo_id=body.get("modelo_id"),
            modo=str(body.get("modo") or "rapido"),
            en_segundo_plano=bool(body.get("async", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/auto-calibrate":
        res = ctrl.ejecutar_auto_completo_modelo(
            modelo_id=str(body.get("modelo_id") or ""),
            perfil=str(body.get("perfil") or "rapido"),
            nivel=str(body.get("nivel") or "quick"),
            modo_evaluacion=str(body.get("modo_evaluacion") or "auto"),
            modo_cam=str(body.get("modo_cam") or "rapido"),
            en_segundo_plano=bool(body.get("async", False)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/evaluation/b2-matrix":
        res = ctrl.evaluar_matriz_b2(
            embeddings_ids=body.get("embeddings_ids"),
            generativos_ids=body.get("generativos_ids"),
            split=str(body.get("split") or "TEST"),
            modalidad=str(body.get("modalidad") or "STANDARD"),
            categoria_norma=body.get("categoria_norma"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/evaluation/b3-bca":
        res = ctrl.evaluar_agentico_b3(
            modelo_id=body.get("modelo_id"),
            capa=str(body.get("capa") or "integracion"),
            modalidad=str(body.get("modalidad") or "STANDARD"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/evaluation/b4-projects":
        res = ctrl.evaluar_funcional_b4(
            modelo_id=body.get("modelo_id"),
            modalidad=str(body.get("modalidad") or "STANDARD"),
            categoria_norma=body.get("categoria_norma"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/evaluation/b3-services":
        res = ctrl.evaluar_servicios_bca_s(
            modelo_id=body.get("modelo_id"),
            modalidad=str(body.get("modalidad") or "STANDARD"),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/calibrate-precision":
        if bool(body.get("async")) or bool(body.get("todos")) or isinstance(body.get("modelos"), list):
            raw_mods = body.get("modelos")
            mods_list = [str(m) for m in raw_mods] if isinstance(raw_mods, list) else None
            res = ctrl.calibrar_precision_lote(
                modelos_ids=mods_list,
                en_segundo_plano=bool(body.get("async", True)),
                nivel=str(body.get("nivel") or "quick"),
                modo_evaluacion=str(body.get("modo_evaluacion") or "auto"),
            )
        else:
            res = ctrl.calibrar_precision_modelo_activo(
                modelo_id=body.get("modelo_id"),
                nivel=str(body.get("nivel") or "quick"),
                modo_evaluacion=str(body.get("modo_evaluacion") or "auto"),
            )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/embeddings/calibrate":
        if bool(body.get("async")) or bool(body.get("todos")) or isinstance(body.get("modelos"), list):
            raw_mods = body.get("modelos")
            mods_list = [str(m) for m in raw_mods] if isinstance(raw_mods, list) else None
            res = ctrl.calibrar_embeddings_lote(
                modelos_ids=mods_list,
                en_segundo_plano=bool(body.get("async", True)),
            )
        else:
            res = ctrl.calibrar_embedding(modelo_id=str(body.get("modelo_id") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/archive":
        res = ctrl.archivar_modelo_descartado(
            modelo_id=str(body.get("modelo_id") or ""),
            motivo=str(body.get("motivo") or ""),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/settings/fine-tuning":
        res = ctrl.guardar_ajuste_fino(
            temperatura=body.get("temperatura"),
            prompt_madre=body.get("prompt_madre"),
            objetivo_uso=body.get("objetivo_uso"),
            modelos_preseleccionados=body.get("modelos_preseleccionados"),
            restaurar_defecto=bool(body.get("restaurar_defecto")),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/download":
        res = ctrl.descargar_modelo(
            str(body.get("modelo_id") or ""),
            en_segundo_plano=bool(body.get("async")),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/downloads/cancel":
        res = ctrl.cancelar_descarga(str(body.get("modelo_id") or ""))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/download-compliant-embeddings":
        res = ctrl.descargar_embeddings_conformes(en_segundo_plano=bool(body.get("async")))
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models/download-selected":
        raw_ids = body.get("modelos")
        ids_list = [str(x) for x in raw_ids] if isinstance(raw_ids, list) else None
        res = ctrl.descargar_modelos_seleccionados(
            modelos_ids=ids_list,
            en_segundo_plano=bool(body.get("async")),
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/server/start":
        srv = ctrl.iniciar_motor(
            modelo_id=str(body.get("modelo_id") or ""),
            motor_emb_id=body.get("motor_emb_id"),
        )
        handler._enviar_json(HTTPStatus.OK, {"servidor": srv})
        return True
    if ruta == "/api/server/stop":
        handler._enviar_json(HTTPStatus.OK, {"servidor": ctrl.detener_motor()})
        return True
    return False
