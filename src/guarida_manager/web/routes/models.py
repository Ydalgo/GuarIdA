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
    if ruta == "/api/models/search":
        q = (qs.get("q") or [""])[0]
        repo = (qs.get("repo") or ["todos"])[0]
        cuant = (qs.get("cuant") or [""])[0]
        tarea = (qs.get("tarea") or ["todos"])[0]
        tam_raw = (qs.get("tamano_max") or [""])[0]
        tam_max = float(tam_raw) if tam_raw and float(tam_raw) > 0 else None
        solo_comp = (qs.get("solo_compatibles") or ["1"])[0] not in ("0", "false", "no")
        res = ctrl.buscar_modelos_remotos(
            query=q,
            repositorio=repo,
            cuantizacion=cuant,
            tamano_max_gb=tam_max,
            tarea=tarea,
            solo_compatibles=solo_comp,
        )
        handler._enviar_json(HTTPStatus.OK, res)
        return True
    if ruta == "/api/models":
        modelos = ctrl.listar_catalogo_modelos()
        solo_viables = (qs.get("solo_viables") or ["0"])[0] in ("1", "true", "si")
        if solo_viables:
            modelos = [m for m in modelos if m.get("viable_hardware", True) or m.get("en_disco")]
        handler._enviar_json(
            HTTPStatus.OK,
            {
                "modelos": modelos,
                "emb_ganadores": ctrl.obtener_ganadores_embedding(),
            },
        )
        return True
    if ruta == "/api/inference-server/profile":
        from guarida_manager.inference_server import (
            MODOS_SERVIDOR,
            obtener_perfil_servidor,
            seleccionar_mejor_por_ranking,
        )

        perfil = obtener_perfil_servidor(ctrl.cache)
        sugeridos = {
            m: seleccionar_mejor_por_ranking(ctrl.cache, m) for m in MODOS_SERVIDOR
        }
        handler._enviar_json(HTTPStatus.OK, {"perfil": perfil, "sugeridos_ranking": sugeridos})
        return True
    if ruta == "/api/models/filter":
        from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA

        cat = CatalogoDinamicoMSDA(ctrl.motor_msda)
        ram_raw = (qs.get("ram_max_gb") or [None])[0]
        modelos = cat.filtrar_modelos(
            dominio=(qs.get("dominio") or [None])[0],
            ram_max_gb=float(ram_raw) if ram_raw is not None and str(ram_raw).strip() else None,
            solo_tools=(qs.get("solo_tools") or ["0"])[0] in ("1", "true", "si"),
            solo_vision=(qs.get("solo_vision") or ["0"])[0] in ("1", "true", "si"),
            solo_ens=(qs.get("solo_ens") or ["0"])[0] in ("1", "true", "si"),
            solo_eu_ai_act=(qs.get("solo_eu_ai_act") or ["0"])[0] in ("1", "true", "si"),
            incluir_descatalogados=(qs.get("incluir_descatalogados") or ["0"])[0] in ("1", "true", "si"),
        )
        handler._enviar_json(HTTPStatus.OK, {"modelos": modelos, "total": len(modelos)})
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
    if ruta == "/api/models/evaluate-specialties":
        res = ctrl.evaluar_especialidades_modelo(
            modelo_id=body.get("modelo_id"),
            capa=str(body.get("capa") or "rapida"),
            en_segundo_plano=bool(body.get("async", False)),
            temperaturas=body.get("temperaturas"),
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
    if ruta == "/api/catalog/sync":
        iniciado = ctrl.iniciar_sincronizacion_catalogo_asincrona()
        handler._enviar_json(HTTPStatus.OK, {"ok": True, "iniciado": iniciado})
        return True
    if ruta == "/api/models/catalog/add":
        mod = ctrl.registrar_modelo_remoto(body)
        handler._enviar_json(HTTPStatus.OK, {"ok": True, "modelo": mod})
        return True
    if ruta == "/api/models/move-storage":
        try:
            res = ctrl.mover_carpeta_modelos(
                alcance=str(body.get("alcance") or "todos"),
                destino_dir=str(body.get("destino_dir") or ""),
                mover_archivos=bool(body.get("mover_archivos", True)),
            )
            handler._enviar_json(HTTPStatus.OK, res)
        except ValueError as exc:
            handler._enviar_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        return True
    if ruta == "/api/models/import-local":
        mod = ctrl.importar_modelo_gguf_local(
            ruta_origen=str(body.get("ruta") or ""),
            nombre_legible=str(body.get("nombre_legible") or ""),
            categoria=str(body.get("categoria") or "chat"),
            copiar=bool(body.get("copiar", True)),
        )
        handler._enviar_json(HTTPStatus.OK, {"ok": True, "modelo": mod})
        return True
    if ruta == "/api/inference-server/profile":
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
        ram_total = body.get("ram_total_gb")
        rechazos: dict[str, list[str]] = {}
        for modo_nombre, cfg in modos_in.items():
            if modo_nombre not in MODOS_SERVIDOR or not isinstance(cfg, dict):
                continue
            metricas = cfg.get("metricas") if isinstance(cfg.get("metricas"), dict) else {}
            if metricas or cfg.get("tamano_gb") is not None:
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

        if rechazos:
            handler._enviar_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Perfil rechazado por gates de calidad o RAM.", "rechazos": rechazos},
            )
            return True

        perfil = {
            "cierre_inactividad": False,
            "sin_spa": True,
            "sin_embeddings_salvo_rag": not bool(body.get("with_rag", False)),
            "modos": modos_in,
        }
        guardar_perfil_servidor(ctrl.cache, perfil)
        opencode_res = None
        if bool(body.get("sincronizar_opencode", False)):
            ruta_oc = (
                body.get("ruta_opencode") or resolver_ruta_config_global_opencode()
            )
            opencode_res = sincronizar_perfiles_opencode(
                ruta_oc,
                modos_in,
                base_url=str(body.get("base_url") or "http://127.0.0.1:8083/v1"),
            )
        handler._enviar_json(HTTPStatus.OK, {"ok": True, "perfil": perfil, "opencode": opencode_res})
        return True
    if ruta == "/api/models/deprecate":
        from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA

        mid = str(body.get("modelo_id") or "").strip()
        if not mid:
            handler._enviar_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'modelo_id' es obligatorio."})
            return True
        cat = CatalogoDinamicoMSDA(ctrl.motor_msda)
        res = cat.descatalogar_modelo(mid, motivo=str(body.get("motivo") or ""))
        if res is None:
            handler._enviar_json(HTTPStatus.NOT_FOUND, {"error": f"Modelo no encontrado: {mid}"})
        else:
            handler._enviar_json(HTTPStatus.OK, {"ok": True, "modelo": res})
        return True
    return False
