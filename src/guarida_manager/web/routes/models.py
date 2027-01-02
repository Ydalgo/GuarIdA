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
    from guarida_manager.motores.taxonomia_hf import clasificar_pipeline_tags_modelo
    from guarida_manager.web.servicios.calibracion_v2 import obtener_resultados_v2_ctrl

    ctrl = handler.controlador
    modelos = ctrl.listar_catalogo_modelos()
    if _es_verdadero(qs, "solo_viables"):
        modelos = [m for m in modelos if m.get("viable_hardware", True) or m.get("en_disco")]
    try:
        por_modelo_v2 = obtener_resultados_v2_ctrl(ctrl).get("por_modelo") or {}
    except (OSError, RuntimeError, ValueError):
        por_modelo_v2 = {}
    enriquecidos: list[dict[str, Any]] = []
    for m in modelos:
        item = dict(m)
        mid = str(item.get("id") or "")
        item["evaluacion_v2"] = por_modelo_v2.get(mid)
        try:
            item["taxonomia_hf"] = clasificar_pipeline_tags_modelo(
                mid,
                ruta_local=item.get("ruta_local") if item.get("en_disco") else None,
                categoria_catalogo=item.get("categoria"),
                filename=item.get("filename"),
                repo_hf=item.get("repo_hf") or item.get("repo_origen"),
                pipeline_tag_hf=item.get("pipeline_tag"),
                tags_hf=item.get("tags") if isinstance(item.get("tags"), list) else None,
                tamano_gb=item.get("tamano_gb"),
            )
        except Exception:
            item["taxonomia_hf"] = None
        enriquecidos.append(item)
    handler._enviar_json(
        HTTPStatus.OK,
        {"modelos": enriquecidos, "emb_ganadores": ctrl.obtener_ganadores_embedding()},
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


def _get_motores_estado(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.motores import listar_motores_con_estado

    handler._enviar_json(HTTPStatus.OK, {"ok": True, "motores": listar_motores_con_estado()})


def _post_motores_descargar(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.motores import CATALOGO_MOTORES, descargar_y_desplegar_motor

    ctrl = handler.controlador
    motor_id = str(body.get("motor_id") or "").strip()
    if not motor_id:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Falta 'motor_id'."})
        return
    def_mot = CATALOGO_MOTORES.get(motor_id)
    nombre_mot = def_mot.nombre if def_mot else motor_id
    job_id = f"motor:{motor_id}"
    autorizado = bool(body.get("autorizado_bunker"))
    ultimo_pct = [-15.0]

    def _cb_motor(msg: str, pct: float) -> None:
        p = round(float(pct or 0.0), 1)
        desc_mb, tot_mb = ctrl._extraer_mb_progreso(msg)
        ctrl._registrar_trabajo_descarga(
            job_id=job_id,
            nombre=nombre_mot,
            tipo="herramienta",
            estado="descargando",
            pct=p,
            mensaje=str(msg or ""),
            tamano_total_mb=tot_mb,
            descargado_mb=desc_mb,
        )
        if p - ultimo_pct[0] >= 15.0 or p >= 100.0:
            ultimo_pct[0] = p
            ctrl._consola(f"Motor [{motor_id}] {p:.0f}% · {msg}", "DESCARGA")

    with ctrl.autorizar_accion_bunker(
        f"descargar motor '{motor_id}'", autorizado_explicito=autorizado
    ):
        ctrl._consola(f"Iniciando descarga de motor especializado '{motor_id}'...", "DESCARGA")
        ctrl._registrar_trabajo_descarga(
            job_id=job_id,
            nombre=nombre_mot,
            tipo="herramienta",
            estado="descargando",
            pct=0.0,
            mensaje="Consultando release oficial en GitHub...",
            reiniciar_si_inactivo=True,
        )
        try:
            asset = descargar_y_desplegar_motor(
                motor_id,
                forzar_cpu=bool(body.get("forzar_cpu", False)),
                callback_progreso=_cb_motor,
            )
            ctrl._registrar_trabajo_descarga(
                job_id=job_id,
                nombre=nombre_mot,
                tipo="herramienta",
                estado="ok",
                pct=100.0,
                mensaje=f"Instalado ({asset.tag_name})",
            )
            ctrl._consola(
                f"Motor especializado '{motor_id}' instalado ({asset.tag_name} -> {asset.directorio_destino}).",
                "DESCARGA",
            )
            handler._enviar_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "motor_id": asset.motor_id,
                    "tag_name": asset.tag_name,
                    "nombre_archivo": asset.nombre_archivo,
                    "directorio_destino": str(asset.directorio_destino),
                    "sha256_esperado": asset.sha256_esperado,
                    "es_vulkan": asset.es_vulkan,
                },
            )
        except Exception as exc:
            ctrl._registrar_trabajo_descarga(
                job_id=job_id,
                nombre=nombre_mot,
                tipo="herramienta",
                estado="error",
                pct=0.0,
                mensaje=str(exc),
            )
            ctrl._consola(f"[DESCARGA] Error descargando motor '{motor_id}': {exc}", "ERROR")
            status_err = HTTPStatus.BAD_REQUEST if isinstance(exc, ValueError) else HTTPStatus.BAD_GATEWAY
            handler._enviar_json(status_err, {"ok": False, "error": str(exc)})


def _post_motores_plan_barrido(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.hardware import obtener_informacion_hardware
    from guarida_manager.motores import (
        definir_bateria_tests_motor,
        generar_plan_barrido_hardware,
        resolver_motor_para_modelo,
    )

    modelo_id = str(body.get("modelo_id") or "").strip()
    motor_id = str(body.get("motor_id") or "").strip()
    if not motor_id and modelo_id:
        motor_id = resolver_motor_para_modelo(modelo_id).id
    if not motor_id:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Falta 'motor_id' o 'modelo_id'."})
        return
    hw = obtener_informacion_hardware()
    plan = generar_plan_barrido_hardware(
        motor_id,
        nucleos_cpu=int(getattr(hw, "nucleos_logicos", None) or getattr(hw, "nucleos_fisicos", 4) or 4),
        ram_total_gb=float(getattr(hw, "ram_total_gb", 16.0) or 16.0),
        vram_gb=float(getattr(hw, "gtt_disponible_gb", 0.0) or 0.0),
        tamano_gb=float(body.get("tamano_gb") or 0.0),
        tiene_gpu=bool(getattr(hw, "tiene_aceleracion_gpu", False)),
    )
    handler._enviar_json(
        HTTPStatus.OK,
        {
            "ok": True,
            "motor_id": motor_id,
            "plan_barrido": plan,
            "bateria_tests": definir_bateria_tests_motor(motor_id),
        },
    )


def _resolver_ruta_modelo_local(ctrl: Any, modelo_id: str) -> str:
    from guarida_manager import menu_actions

    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    reg = locales.get(modelo_id)
    if not reg or not reg.get("ruta_local"):
        raise FileNotFoundError(f"Modelo '{modelo_id}' no encontrado en disco local.")
    return str(reg["ruta_local"])


def _post_motores_ejecutar_barrido(handler: Any, body: dict[str, Any]) -> None:
    from dataclasses import asdict
    from guarida_manager.motores import ejecutar_barrido_motor, resolver_motor_para_modelo

    modelo_id = str(body.get("modelo_id") or "").strip()
    motor_id = str(body.get("motor_id") or "").strip()
    if not motor_id and modelo_id:
        motor_id = resolver_motor_para_modelo(modelo_id).id
    if not motor_id or not modelo_id:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Se requieren 'motor_id' y 'modelo_id'."})
        return
    try:
        ruta_local = _resolver_ruta_modelo_local(handler.controlador, modelo_id)
        res = ejecutar_barrido_motor(
            motor_id,
            modelo_id,
            ruta_local,
            hw=handler.controlador._obtener_hw(),
        )
        status = HTTPStatus.OK if res.exito else HTTPStatus.BAD_REQUEST
        handler._enviar_json(status, {"ok": res.exito, **asdict(res)})
    except (FileNotFoundError, ValueError) as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _post_motores_ejecutar_test(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.motores import ejecutar_test_multimodal_motor, resolver_motor_para_modelo

    modelo_id = str(body.get("modelo_id") or "").strip()
    motor_id = str(body.get("motor_id") or "").strip()
    if not motor_id and modelo_id:
        motor_id = resolver_motor_para_modelo(modelo_id).id
    if not motor_id or not modelo_id:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Se requieren 'motor_id' y 'modelo_id'."})
        return
    raw_seeds = body.get("seeds")
    seeds = tuple(int(s) for s in raw_seeds) if isinstance(raw_seeds, list) and len(raw_seeds) >= 2 else (101, 202)
    try:
        ruta_local = _resolver_ruta_modelo_local(handler.controlador, modelo_id)
        res = ejecutar_test_multimodal_motor(
            motor_id,
            modelo_id,
            ruta_local,
            seeds=seeds,
            config_hw=body.get("config_hw") if isinstance(body.get("config_hw"), dict) else None,
            hw=handler.controlador._obtener_hw(),
        )
        handler.controlador._catalogo_cache = None
        handler._enviar_json(HTTPStatus.OK, res)
    except (FileNotFoundError, ValueError) as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _get_v2_status(handler: Any, _qs: dict[str, list[str]]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import obtener_estado_v2_ctrl

    handler._enviar_json(HTTPStatus.OK, obtener_estado_v2_ctrl(handler.controlador))


def _get_v2_results(handler: Any, qs: dict[str, list[str]]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import obtener_resultados_v2_ctrl

    modelo_id = (qs.get("modelo_id") or [""])[0].strip() or None
    modo_ejecucion = (qs.get("modo_ejecucion") or [""])[0].strip() or None
    handler._enviar_json(
        HTTPStatus.OK,
        obtener_resultados_v2_ctrl(handler.controlador, modelo_id=modelo_id, modo_ejecucion=modo_ejecucion),
    )


def _post_v2_run_specialties(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import ejecutar_especialidades_v2_ctrl

    try:
        res = ejecutar_especialidades_v2_ctrl(
            handler.controlador,
            modelo_id=body.get("modelo_id"),
            especialidades=body.get("especialidades") if isinstance(body.get("especialidades"), list) else None,
            grupo=str(body.get("grupo") or "tecnicas"),
            modo_ejecucion=str(body.get("modo_ejecucion") or "escalera_adaptativa"),
            temperatura=(float(body["temperatura"]) if body.get("temperatura") is not None else None),
            en_segundo_plano=bool(body.get("async", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _post_v2_run_cam(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import ejecutar_cam_v2_ctrl

    try:
        res = ejecutar_cam_v2_ctrl(
            handler.controlador,
            modelo_id=body.get("modelo_id"),
            en_segundo_plano=bool(body.get("async", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _post_v2_run_embedding(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import ejecutar_embedding_v2_ctrl

    try:
        res = ejecutar_embedding_v2_ctrl(
            handler.controlador,
            modelo_id=body.get("modelo_id"),
            en_segundo_plano=bool(body.get("async", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def _post_v2_run_auto(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.web.servicios.calibracion_v2 import ejecutar_auto_v2_ctrl

    try:
        res = ejecutar_auto_v2_ctrl(
            handler.controlador,
            modelo_id=str(body.get("modelo_id") or ""),
            modo_ejecucion=str(body.get("modo_ejecucion") or "escalera_adaptativa"),
            incluir_barrido_hw=bool(body.get("incluir_barrido_hw", True)),
            perfil_barrido=str(body.get("perfil_barrido") or body.get("perfil") or "estandar"),
            objetivo_scoring=str(body.get("objetivo_scoring") or "equilibrado"),
            en_segundo_plano=bool(body.get("async", True)),
        )
        handler._enviar_json(HTTPStatus.OK, res)
    except ValueError as exc:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


_GET_ROUTES: dict[str, GetHandler] = {
    "/api/v2/status": _get_v2_status,
    "/api/v2/results": _get_v2_results,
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
    "/api/motores": _get_motores_estado,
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
    """Redirige la calibracion de embeddings directamente a v2_estricta (evaluacion_v2.db)."""
    from guarida_manager.web.servicios.calibracion_v2 import ejecutar_embedding_v2_ctrl

    ctrl = handler.controlador
    raw_mods = body.get("modelos")
    if bool(body.get("todos")) and not isinstance(raw_mods, list):
        locales = [
            m["id"]
            for m in ctrl.listar_catalogo_modelos()
            if m.get("en_disco") and m.get("categoria") == "embedding"
        ]
    elif isinstance(raw_mods, list):
        locales = [str(m) for m in raw_mods if str(m).strip()]
    else:
        mid = str(body.get("modelo_id") or "").strip()
        locales = [mid] if mid else []

    if not locales:
        handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No hay modelos de embeddings seleccionados."})
        return

    resultados = []
    for mid in locales:
        resultados.append(
            ejecutar_embedding_v2_ctrl(
                ctrl,
                modelo_id=mid,
                en_segundo_plano=bool(body.get("async", True)),
            )
        )
    handler._enviar_json(HTTPStatus.OK, {"ok": True, "version_bateria": "v2_estricta", "trabajos": resultados})


def _post_download_selected(handler: Any, body: dict[str, Any]) -> None:
    raw_ids = body.get("modelos")
    ids_list = [str(x) for x in raw_ids] if isinstance(raw_ids, list) else None
    res = handler.controlador.descargar_modelos_seleccionados(
        modelos_ids=ids_list,
        en_segundo_plano=bool(body.get("async")),
        autorizado_bunker=bool(body.get("autorizado_bunker", False)),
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
            rechazos[modo_nombre] = [
                "Faltan metricas verificadas o tamano_gb para evaluar admision de forma segura (fail-closed)."
            ]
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
        ruta_oc_raw = body.get("ruta_opencode")
        if ruta_oc_raw:
            from pathlib import Path as _Path

            ruta_oc_s = str(ruta_oc_raw).strip()
            if ".." in ruta_oc_s.replace("\\", "/").split("/"):
                handler._enviar_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "Ruta opencode invalida (path traversal)."},
                )
                return
            ruta_oc_path = _Path(ruta_oc_s).resolve()
            partes_low = {p.lower() for p in ruta_oc_path.parts}
            if ruta_oc_path.suffix.lower() != ".json" or partes_low.intersection({"windows", "system32", ".ssh", "etc"}):
                handler._enviar_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "Solo se permite escribir archivos .json fuera de rutas de sistema."},
                )
                return
            ruta_oc: Any = ruta_oc_path
        else:
            ruta_oc = resolver_ruta_config_global_opencode()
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


def _post_catalog_refresh(handler: Any, body: dict[str, Any]) -> None:
    from guarida_manager.downloader.catalog_pipeline import PipelineActualizacionCatalogo

    with handler.controlador.autorizar_accion_bunker(
        "refrescar catálogo de modelos en red",
        autorizado_explicito=bool(body.get("autorizado_bunker", False)),
    ):
        res = PipelineActualizacionCatalogo(handler.controlador).ejecutar(
            consultas=body.get("consultas") if isinstance(body.get("consultas"), list) else None,
            auto_anadir=bool(body.get("auto_anadir", False)),
            limite_por_consulta=int(body.get("limite_por_consulta") or 8),
        )
    handler._enviar_json(HTTPStatus.OK, res)


_POST_ROUTES: dict[str, PostHandler] = {
    "/api/models/tune": lambda h, b: h._enviar_json(
        HTTPStatus.OK, {"afinados": h.controlador.afinar_modelos(modelo_id=b.get("modelo_id"))}
    ),
    "/api/models/sweep": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.ejecutar_barrido_real_modelo(
            modelo_id=str(b.get("modelo_id") or ""),
            perfil=str(b.get("perfil") or b.get("perfil_barrido") or "estandar"),
            objetivo_scoring=(str(b.get("objetivo_scoring") or "").strip() or None),
            en_segundo_plano=bool(b.get("async", False)),
        ),
    ),
    "/api/models/calibrate-cam": _post_v2_run_cam,
    "/api/models/evaluate-specialties": _post_v2_run_specialties,
    "/api/calibration/cancel": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        h.controlador.cancelar_calibracion(modelo_id=b.get("modelo_id")),
    ),
    "/api/models/auto-calibrate": _post_v2_run_auto,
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
    "/api/motores/descargar": _post_motores_descargar,
    "/api/motores/plan-barrido": _post_motores_plan_barrido,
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
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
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
        h.controlador.descargar_embeddings_conformes(
            en_segundo_plano=bool(b.get("async")),
            autorizado_bunker=bool(b.get("autorizado_bunker", False)),
        ),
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
    "/api/catalog/sync": lambda h, b: h._enviar_json(
        HTTPStatus.OK,
        {
            "ok": True,
            "iniciado": h.controlador.iniciar_sincronizacion_catalogo_asincrona(
                autorizado_bunker=bool(b.get("autorizado_bunker", False))
            ),
        },
    ),
    "/api/models/catalog/add": lambda h, b: h._enviar_json(
        HTTPStatus.OK, {"ok": True, "modelo": h.controlador.registrar_modelo_remoto(b)}
    ),
    "/api/models/catalog/refresh": _post_catalog_refresh,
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
    "/api/v2/run-specialties": _post_v2_run_specialties,
    "/api/v2/run-cam": _post_v2_run_cam,
    "/api/v2/run-embedding": _post_v2_run_embedding,
    "/api/v2/run-auto": _post_v2_run_auto,
    "/api/motores/ejecutar-barrido": _post_motores_ejecutar_barrido,
    "/api/motores/ejecutar-test": _post_motores_ejecutar_test,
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
