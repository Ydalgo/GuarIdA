# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de catalogo de modelos, descargas, calibracion, evaluacion y motor."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Callable

GetHandler = Callable[[Any, dict[str, list[str]]], None]
PostHandler = Callable[[Any, dict[str, Any]], None]


def _es_verdadero(qs: dict[str, list[str]], clave: str) -> bool:
    return (qs.get(clave) or ["0"])[0] in ("1", "true", "si")


def _get_models_search(handler: Any, qs: dict[str, list[str]]) -> None:
    tam_raw = (qs.get("tamano_max") or [""])[0]
    tam_max = float(tam_raw) if tam_raw and float(tam_raw) > 0 else None
    solo_comp = (qs.get("solo_compatibles") or ["1"])[0] not in ("0", "false", "no")
    res = handler.controlador.buscar_modelos_remotos(
        query=(qs.get("q") or [""])[0],
        repositorio=(qs.get("repo") or ["todos"])[0],
        cuantizacion=(qs.get("cuant") or [""])[0],
        tamano_max_gb=tam_max,
        tarea=(qs.get("tarea") or ["todos"])[0],
        solo_compatibles=solo_comp,
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _get_models_list(handler: Any, qs: dict[str, list[str]]) -> None:
    ctrl = handler.controlador
    modelos = ctrl.listar_catalogo_modelos()
    if _es_verdadero(qs, "solo_viables"):
        modelos = [m for m in modelos if m.get("viable_hardware", True) or m.get("en_disco")]
    handler._enviar_json(
        HTTPStatus.OK,
        {"modelos": modelos, "emb_ganadores": ctrl.obtener_ganadores_embedding()},
    )


def _get_inference_profile(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.inference_server import (
        MODOS_SERVIDOR,
        obtener_perfil_servidor,
        seleccionar_mejor_por_ranking,
    )

    ctrl = handler.controlador
    perfil = obtener_perfil_servidor(ctrl.cache)
    sugeridos = {m: seleccionar_mejor_por_ranking(ctrl.cache, m) for m in MODOS_SERVIDOR}
    handler._enviar_json(HTTPStatus.OK, {"perfil": perfil, "sugeridos_ranking": sugeridos})


def _get_models_filter(handler: Any, qs: dict[str, list[str]]) -> None:
    from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA

    cat = CatalogoDinamicoMSDA(handler.controlador.motor_msda)
    ram_raw = (qs.get("ram_max_gb") or [None])[0]
    modelos = cat.filtrar_modelos(
        dominio=(qs.get("dominio") or [None])[0],
        ram_max_gb=float(ram_raw) if ram_raw is not None and str(ram_raw).strip() else None,
        solo_tools=_es_verdadero(qs, "solo_tools"),
        solo_vision=_es_verdadero(qs, "solo_vision"),
        solo_ens=_es_verdadero(qs, "solo_ens"),
        solo_eu_ai_act=_es_verdadero(qs, "solo_eu_ai_act"),
        incluir_descatalogados=_es_verdadero(qs, "incluir_descatalogados"),
    )
    handler._enviar_json(HTTPStatus.OK, {"modelos": modelos, "total": len(modelos)})


def _get_b2_matrix(handler: Any, qs: dict[str, list[str]]) -> None:
    ctrl = handler.controlador
    hw = ctrl._obtener_hw()
    clave_b2 = f"evaluacion_b2_{hw.hash_hardware}"
    guardado = ctrl.cache.obtener_preferencia(clave_b2, {}) or {}
    resultados = guardado.get("resultados", []) if isinstance(guardado, dict) else []
    modelo_id = (qs.get("modelo_id") or [""])[0].strip()
    if modelo_id:
        resultados = [r for r in resultados if str(r.get("generativo_id") or "") == modelo_id]
    handler._enviar_json(
        HTTPStatus.OK,
        {"ok": True, "resultados": resultados, "total": len(resultados)},
    )


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/settings/fine-tuning": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, h.controlador.obtener_ajuste_fino()
    ),
    "/api/downloads/progress": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, h.controlador.obtener_progreso_descargas()
    ),
    "/api/calibration/progress": lambda h, _q: h._enviar_json(
        HTTPStatus.OK, h.controlador.obtener_progreso_calibracion()
    ),
    "/api/models/recommendations": lambda h, q: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.obtener_recomendaciones_por_hardware(
            objetivo=(q.get("objetivo") or ["equilibrado"])[0]
        ),
    ),
    "/api/models/recommend-for-task": lambda h, q: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.seleccionar_mejor_modelo_tarea(tarea=(q.get("tarea") or ["general"])[0]),
    ),
    "/api/models/search": _get_models_search,
    "/api/models": _get_models_list,
    "/api/inference-server/profile": _get_inference_profile,
    "/api/models/filter": _get_models_filter,
    "/api/evaluation/b2-matrix": _get_b2_matrix,
}


def _post_calibrate_precision(handler: Any, body: dict[str, Any]) -> None:
    ctrl = handler.controlador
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


def _post_calibrate_embeddings(handler: Any, body: dict[str, Any]) -> None:
    ctrl = handler.controlador
    if bool(body.get("async")) or bool(body.get("todos")) or isinstance(body.get("modelos"), list):
        raw_mods = body.get("modelos")
        mods_list = [str(m) for m in raw_mods] if isinstance(raw_mods, list) else None
        res = ctrl.calibrar_embeddings_lote(
            modelos_ids=mods_list,
            en_segundo_plano=bool(body.get("async", True)),
            auto=bool(body.get("auto", False)),
            nivel=str(body.get("nivel") or "quick"),
            perfil=str(body.get("perfil") or "rapido"),
        )
    else:
        res = ctrl.calibrar_embedding(
            modelo_id=str(body.get("modelo_id") or ""),
            nivel=str(body.get("nivel") or "quick"),
        )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_download_selected(handler: Any, body: dict[str, Any]) -> None:
    raw_ids = body.get("modelos")
    ids_list = [str(x) for x in raw_ids] if isinstance(raw_ids, list) else None
    res = handler.controlador.descargar_modelos_seleccionados(
        modelos_ids=ids_list,
        en_segundo_plano=bool(body.get("async")),
    )
    handler._enviar_json(HTTPStatus.OK, res)


def _post_move_storage(handler: Any, body: dict[str, Any]) -> None:
    try:
        res = handler.controlador.mover_carpeta_modelos(
            alcance=str(body.get("alcance") or "todos"),
            destino_dir=str(body.get("destino_dir") or ""),
            mover_archivos=bool(body.get("mover_archivos", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _evaluar_rechazos_perfil(
    modos_in: dict[str, Any],
    ram_total: Any,
    modos_servidor: Any,
    evaluar_admision_modo: Callable[..., Any],
) -> dict[str, list[str]]:
    rechazos: dict[str, list[str]] = {}
    for modo_nombre, cfg in modos_in.items():
        if modo_nombre not in modos_servidor or not isinstance(cfg, dict):
            continue
        metricas = cfg.get("metricas") if isinstance(cfg.get("metricas"), dict) else {}
        if not metricas and cfg.get("tamano_gb") is None:
            continue
        clave_gate = (
            "guarida-rapido-hibrido"
            if modo_nombre == "guarida-rapido" and cfg.get("hibrido_autorizado")
            else modo_nombre
        )
        ev = evaluar_admision_modo(
            {"modelo_id": cfg.get("modelo_id", ""), **metricas},
            clave_gate,
            ram_total_gb=float(ram_total) if ram_total is not None else None,
            tamano_gb=float(cfg["tamano_gb"]) if cfg.get("tamano_gb") is not None else None,
            ctx_size=int(cfg.get("ctx_size") or 4096),
            kv_cache_type=str(cfg.get("kv_cache_type") or "f16"),
        )
        if not ev.admitido:
            rechazos[modo_nombre] = ev.motivos_rechazo
    return rechazos


def _post_inference_profile(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.inference_server import (
        MODOS_SERVIDOR,
        evaluar_admision_modo,
        guardar_perfil_servidor,
    )
    from guarida_manager.opencode_integrator import (
        resolver_ruta_config_global_opencode,
        sincronizar_perfiles_opencode,
    )

    modos_in = body.get("modos") if isinstance(body.get("modos"), dict) else {}
    rechazos = _evaluar_rechazos_perfil(
        modos_in, body.get("ram_total_gb"), MODOS_SERVIDOR, evaluar_admision_modo
    )
    if rechazos:
        handler._enviar_json(
            HTTPStatus.BAD_REQUEST,
            {"ok": False, "error": "Perfil rechazado por gates de calidad o RAM.", "rechazos": rechazos},
        )
        return

    perfil = {
        "cierre_inactividad": False,
        "sin_spa": True,
        "sin_embeddings_salvo_rag": not bool(body.get("with_rag", False)),
        "modos": modos_in,
    }
    guardar_perfil_servidor(handler.controlador.cache, perfil)
    opencode_res = None
    if bool(body.get("sincronizar_opencode", False)):
        ruta_oc = body.get("ruta_opencode") or resolver_ruta_config_global_opencode()
        opencode_res = sincronizar_perfiles_opencode(
            ruta_oc,
            modos_in,
            base_url=str(body.get("base_url") or "http://127.0.0.1:8083/v1"),
        )
    handler._enviar_json(HTTPStatus.OK, {"ok": True, "perfil": perfil, "opencode": opencode_res})


def _post_deprecate_model(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA

    mid = str(body.get("modelo_id") or "").strip()
    if not mid:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'modelo_id' es obligatorio."})
        return
    cat = CatalogoDinamicoMSDA(handler.controlador.motor_msda)
    res = cat.descatalogar_modelo(mid, motivo=str(body.get("motivo") or ""))
    if res is None:
        handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Modelo no encontrado: {mid}"})
    else:
        handler._enviar_json(HTTPStatus.OK, {"ok": True, "modelo": res})


_POST_ROUTES: dict[str, PostHandler] = {
    "/api/models/tune": lambda h, b: h._enviar_json(
        HTTPStatus.OK, {"afinados": h.controlador.afinar_modelos(modelo_id=b.get("modelo_id"))}
    ),
    "/api/models/sweep": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.ejecutar_barrido_real_modelo(
            modelo_id=str(b.get("modelo_id") or ""),
            perfil=str(b.get("perfil") or "rapido"),
            en_segundo_plano=bool(b.get("async", False)),
        ),
    ),
    "/api/models/calibrate-cam": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.calibrar_adaptativo_cam(
            modelo_id=b.get("modelo_id"),
            modo=str(b.get("modo") or "rapido"),
            en_segundo_plano=bool(b.get("async", False)),
        ),
    ),
    "/api/models/evaluate-specialties": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.evaluar_especialidades_modelo(
            modelo_id=b.get("modelo_id"),
            capa=str(b.get("capa") or "rapida"),
            en_segundo_plano=bool(b.get("async", False)),
            temperaturas=b.get("temperaturas"),
            modo=str(b.get("modo") or "auto"),
        ),
    ),
    "/api/calibration/cancel": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.cancelar_calibracion(modelo_id=b.get("modelo_id")),
    ),
    "/api/models/auto-calibrate": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.ejecutar_auto_completo_modelo(
            modelo_id=str(b.get("modelo_id") or ""),
            perfil=str(b.get("perfil") or "rapido"),
            nivel=str(b.get("nivel") or "quick"),
            modo_evaluacion=str(b.get("modo_evaluacion") or "auto"),
            modo_cam=str(b.get("modo_cam") or "rapido"),
            en_segundo_plano=bool(b.get("async", False)),
        ),
    ),
    "/api/evaluation/b2-matrix": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.evaluar_matriz_b2(
            embeddings_ids=b.get("embeddings_ids"),
            generativos_ids=b.get("generativos_ids"),
            split=str(b.get("split") or "TEST"),
            modalidad=str(b.get("modalidad") or "STANDARD"),
            categoria_norma=b.get("categoria_norma"),
        ),
    ),
    "/api/evaluation/b3-bca": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.evaluar_agentico_b3(
            modelo_id=b.get("modelo_id"),
            capa=str(b.get("capa") or "integracion"),
            modalidad=str(b.get("modalidad") or "STANDARD"),
        ),
    ),
    "/api/evaluation/b4-projects": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.evaluar_funcional_b4(
            modelo_id=b.get("modelo_id"),
            modalidad=str(b.get("modalidad") or "STANDARD"),
            categoria_norma=b.get("categoria_norma"),
        ),
    ),
    "/api/evaluation/b3-services": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.evaluar_servicios_bca_s(
            modelo_id=b.get("modelo_id"),
            modalidad=str(b.get("modalidad") or "STANDARD"),
        ),
    ),
    "/api/models/calibrate-precision": _post_calibrate_precision,
    "/api/embeddings/calibrate": _post_calibrate_embeddings,
    "/api/models/archive": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.archivar_modelo_descartado(
            modelo_id=str(b.get("modelo_id") or ""),
            motivo=str(b.get("motivo") or ""),
        ),
    ),
    "/api/settings/fine-tuning": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.guardar_ajuste_fino(
            temperatura=b.get("temperatura"),
            prompt_madre=b.get("prompt_madre"),
            objetivo_uso=b.get("objetivo_uso"),
            modelos_preseleccionados=b.get("modelos_preseleccionados"),
            restaurar_defecto=bool(b.get("restaurar_defecto")),
        ),
    ),
    "/api/models/download": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.descargar_modelo(
            str(b.get("modelo_id") or ""),
            en_segundo_plano=bool(b.get("async")),
        ),
    ),
    "/api/downloads/cancel": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.cancelar_descarga(
            str(b.get("modelo_id") or ""),
            limpiar=bool(b.get("limpiar", True)),
        ),
    ),
    "/api/models/download-compliant-embeddings": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.descargar_embeddings_conformes(en_segundo_plano=bool(b.get("async"))),
    ),
    "/api/models/download-selected": _post_download_selected,
    "/api/server/start": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        {
            "servidor": h.controlador.iniciar_motor(
                modelo_id=str(b.get("modelo_id") or ""),
                motor_emb_id=b.get("motor_emb_id"),
            )
        },
    ),
    "/api/server/stop": lambda h, _b: h._enviar_json(
        HTTPStatus.OK, {"servidor": h.controlador.detener_motor()}
    ),
    "/api/catalog/sync": lambda h, _b: h._enviar_json(
        HTTPStatus.OK,
        {"ok": True, "iniciado": h.controlador.iniciar_sincronizacion_catalogo_asincrona()},
    ),
    "/api/models/catalog/add": lambda h, b: h._enviar_json(
        HTTPStatus.OK, {"ok": True, "modelo": h.controlador.registrar_modelo_remoto(b)}
    ),
    "/api/models/catalog/refresh": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        __import__(
            "guarida_manager.downloader.catalog_pipeline",
            fromlist=["PipelineActualizacionCatalogo"],
        )
        .PipelineActualizacionCatalogo(h.controlador)
        .ejecutar(
            consultas=b.get("consultas") if isinstance(b.get("consultas"), list) else None,
            auto_anadir=bool(b.get("auto_anadir", False)),
            limite_por_consulta=int(b.get("limite_por_consulta") or 8),
        ),
    ),
    "/api/models/catalog/discard-candidate": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        {
            "ok": True,
            "descarte": __import__(
                "guarida_manager.downloader.catalog_pipeline",
                fromlist=["MotorDescartesCatalogo"],
            )
            .MotorDescartesCatalogo(h.controlador.cache)
            .descartar(
                modelo_id=str(b.get("modelo_id") or "").strip(),
                motivo=str(b.get("motivo") or "Descartado por el usuario").strip(),
                origen="usuario",
            ),
        },
    ),
    "/api/models/move-storage": _post_move_storage,
    "/api/models/import-local": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        {
            "ok": True,
            "modelo": h.controlador.importar_modelo_gguf_local(
                ruta_origen=str(b.get("ruta") or ""),
                nombre_legible=str(b.get("nombre_legible") or ""),
                categoria=str(b.get("categoria") or "chat"),
                copiar=bool(b.get("copiar", True)),
            ),
        },
    ),
    "/api/inference-server/profile": _post_inference_profile,
    "/api/models/deprecate": _post_deprecate_model,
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
