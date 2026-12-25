# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de construccion de resumenes de catalogo, especialidades y 3 pilares."""

from __future__ import annotations

import logging
from typing import Any, Optional

from guarida_manager import menu_actions
from guarida_manager.comun.constantes import PREF_PREFIJO_CAM_FICHA, PREF_PREFIJO_ESP_RESUMEN
from guarida_manager.comparator import ComparadorModelosHardware
from guarida_manager.downloader.models import CatalogoModelos

from guarida_manager.comun.metricas import calcular_pilares_globales
from guarida_manager.comun.serializacion import cargar_json_seguro

logger = logging.getLogger("guarida.web.catalogo")

ESTADOS_DESCARTADOS = frozenset({"descartado", "archivado", "archivado_sin_archivo"})


def es_registro_descartado(reg_m: Optional[dict[str, Any]], en_disco: bool) -> bool:
    """Indica si un modelo sin archivo local esta marcado como descartado/archivado."""
    if en_disco or not isinstance(reg_m, dict):
        return False
    estado = str(reg_m.get("estado") or "").strip().lower()
    motivo = str(reg_m.get("motivo_descarte") or "").strip()
    return estado in ESTADOS_DESCARTADOS or bool(motivo)


def parsear_desglose_y_args(opt: Optional[dict[str, Any]]) -> tuple[Optional[dict[str, Any]], Optional[Any]]:
    """Extrae de forma segura `precision_desglose_json` y `extra_args_json`."""
    if not isinstance(opt, dict):
        return None, None
    desglose = cargar_json_seguro(opt.get("precision_desglose_json"), defecto=None)
    if desglose is not None and not isinstance(desglose, dict):
        desglose = None
    extra_args = cargar_json_seguro(opt.get("extra_args_json"), defecto=None)
    return desglose, extra_args


def construir_resumen_especialidades(
    perfil: dict[str, Any],
    modelo_id: str,
    capa: Optional[str] = None,
) -> dict[str, Any]:
    """Compacta el perfil radar SQLite en los mapas que consumen las tarjetas UI."""
    radar = perfil.get("radar") or {}
    res: dict[str, Any] = {
        "modelo_id": modelo_id,
        "score_global": perfil.get("score_global", 0.0),
        "especialidades_evaluadas": perfil.get("especialidades_evaluadas", 0),
        "especialidades_totales": perfil.get("especialidades_totales", 16),
        "mejores_especialidades": perfil.get("mejores_especialidades") or [],
        "especialidades_scores": {
            k: float(v["score"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("score") is not None
        },
        "especialidades_latencias": {
            k: float(v["latencia_s"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("latencia_s") is not None
        },
        "especialidades_tok_s": {
            k: float(v["tokens_por_seg"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("tokens_por_seg") is not None
        },
        "especialidades_temps": {
            k: float(v["temperatura"])
            for k, v in radar.items()
            if isinstance(v, dict) and v.get("temperatura") is not None
        },
    }
    if capa is not None:
        res["capa"] = capa
    return res


def obtener_resumen_especialidades_modelo(
    cache: Any,
    modelo_id: str,
    almacen: Any = None,
) -> tuple[Optional[dict[str, Any]], Any]:
    """Lee el resumen de 16 especialidades desde cache o SQLite, devolviendo `(resumen, almacen)`."""
    claves_req = (
        "especialidades_scores",
        "especialidades_latencias",
        "especialidades_tok_s",
        "especialidades_temps",
    )
    res = cache.obtener_preferencia(f"{PREF_PREFIJO_ESP_RESUMEN}{modelo_id}", None)
    if (
        isinstance(res, dict)
        and res.get("especialidades_evaluadas")
        and all(isinstance(res.get(k), dict) for k in claves_req)
    ):
        return res, almacen
    try:
        from guarida_manager.evaluacion.especialidades import AlmacenMetricasEspecialidades

        if almacen is None:
            almacen = AlmacenMetricasEspecialidades()
        perfil = almacen.obtener_perfil_modelo(modelo_id)
        if perfil.get("especialidades_evaluadas", 0) > 0:
            resumen = construir_resumen_especialidades(perfil, modelo_id)
            cache.guardar_preferencia(f"{PREF_PREFIJO_ESP_RESUMEN}{modelo_id}", resumen)
            return resumen, almacen
    except Exception as exc:
        logger.debug(f"No se pudo leer resumen de especialidades para '{modelo_id}': {exc}")
    return None, almacen


def calcular_score_y_pilares_modelo(
    modelo_id: str,
    categoria: str,
    opt: Optional[dict[str, Any]],
    desglose_opt: Optional[dict[str, Any]],
    esp_res: Optional[dict[str, Any]],
) -> tuple[Optional[float], Optional[float], Optional[dict[str, Optional[float]]]]:
    """Devuelve `(score_general_efectivo, score_general_base, pilares_globales)` de forma segura."""
    score_base = opt.get("score_general") if isinstance(opt, dict) else None
    score_eff = score_base
    if not isinstance(opt, dict) or categoria == "embedding":
        return score_eff, score_base, None
    try:
        pilares = calcular_pilares_globales(
            desglose_precision=desglose_opt,
            especialidades_scores=(esp_res or {}).get("especialidades_scores"),
            tok_s_medido=opt.get("tok_s_medido"),
        )
        n_pil = sum(
            1
            for k in ("fiabilidad_obediencia", "estructura_decision", "viabilidad_operativa")
            if pilares.get(k) is not None
        )
        if n_pil >= 2 and pilares.get("score_3pilares") is not None:
            score_eff = pilares["score_3pilares"]
        return score_eff, score_base, pilares
    except Exception as exc:
        logger.debug(f"No se pudieron calcular pilares globales para '{modelo_id}': {exc}")
        return score_eff, score_base, None


def listar_catalogo_modelos_ctrl(ctrl: Any) -> list[dict[str, Any]]:
    """Lista todos los modelos del catálogo con evaluación hardware, cumplimiento legal y afinamiento."""
    if ctrl._catalogo_cache is not None:
        return ctrl._catalogo_cache
    from guarida_manager.tuning.scoring import EvaluadorScoring
    hw = ctrl._obtener_hw()
    loc_cfg = ctrl.obtener_config_idioma_normativa()
    region_str = loc_cfg["region_normativa"]
    locales = {m["id"]: m for m in menu_actions.obtener_modelos_locales(ctrl.cache)}
    ctrl._hidratar_modelos_locales_en_catalogo(locales)
    with ctrl.cache.sesion() as conn:
        filas_reg = conn.execute(
            "SELECT id, repo_hf, filename, estado, motivo_descarte FROM modelos;"
        ).fetchall()
    estados_reg = {r["id"]: dict(r) for r in filas_reg}
    descartados_remotos = {
        mid: reg
        for mid, reg in estados_reg.items()
        if es_registro_descartado(reg, mid in locales)
    }
    if descartados_remotos:
        ctrl._hidratar_modelos_locales_en_catalogo(descartados_remotos)
    catalogo = []
    for mod in list(CatalogoModelos.MODELOS.values()):
        ev = ComparadorModelosHardware.evaluar_modelo_completo(
            mod.id, mod.tamano_gb, hw, ctrl.cache
        )
        viable_hw, motivo_inviable = ComparadorModelosHardware.evaluar_viabilidad_hardware(
            mod.tamano_gb, hw
        )
        opt = ctrl.cache.obtener_configuracion_optima(mod.id, hw.hash_hardware)
        loc = locales.get(mod.id)
        reg_m = estados_reg.get(mod.id) or {}
        es_descartado = es_registro_descartado(reg_m, loc is not None)
        cump = ctrl._evaluar_cumplimiento_modelo(mod, region_str)
        desglose_opt, extra_args_opt = parsear_desglose_y_args(opt)
        perfil_cap = (
            EvaluadorScoring.construir_perfil_capacidades(
                desglose_opt,
                score_general=opt.get("score_general"),
                tok_s=opt.get("tok_s_medido"),
                ttft_ms=(desglose_opt or {}).get("ttft_p50_ms"),
            )
            if opt
            else None
        )
        with ctrl._lock_calibracion:
            hist_mod = [
                dict(h)
                for h in reversed(ctrl._calibracion_historial)
                if h.get("modelo_id") == mod.id
            ][:10]
        esp_res = ctrl._obtener_resumen_especialidades_modelo(mod.id)
        score_gen_opt, score_gen_base, pilares_globales = calcular_score_y_pilares_modelo(
            modelo_id=mod.id,
            categoria=mod.categoria,
            opt=opt,
            desglose_opt=desglose_opt,
            esp_res=esp_res,
        )
        catalogo.append(
            {
                "id": mod.id,
                "nombre_legible": mod.nombre_legible,
                "categoria": mod.categoria,
                "cuantizacion": mod.cuantizacion,
                "formato": getattr(mod, "formato", "gguf"),
                "tamano_gb": mod.tamano_gb,
                "idiomas_destacados": mod.idiomas_destacados,
                "es_sin_censura": bool(mod.es_sin_censura),
                "cumplimiento": cump,
                "descripcion": mod.descripcion,
                "en_disco": loc is not None,
                "descartado": es_descartado,
                "motivo_descarte": str(reg_m.get("motivo_descarte") or ""),
                "ruta_local": loc.get("ruta_local", "") if loc else "",
                "tamano_mb": loc.get("tamano_mb") if loc else None,
                "tok_s_estimado": ev.tok_s_estimado,
                "es_medido_real": ev.es_medido_real,
                "clasificacion_chat": ev.clasificacion_chat,
                "clasificacion_coding": ev.clasificacion_coding,
                "estrategia_vram": ev.estrategia_vram,
                "vram_requerida_4k_gb": ev.vram_requerida_4k_gb,
                "viable_hardware": bool(viable_hw),
                "motivo_inviable": motivo_inviable,
                "perfil_capacidades": perfil_cap,
                "cam_ficha": ctrl.cache.obtener_preferencia(
                    f"{PREF_PREFIJO_CAM_FICHA}{mod.id}_{hw.hash_hardware}", None
                ),
                "especialidades_resumen": esp_res,
                "pilares_globales": pilares_globales,
                "afinamiento_historial": hist_mod,
                "afinamiento": (
                    {
                        "n_gpu_layers": opt.get("n_gpu_layers", 0),
                        "ctx_size": opt.get("ctx_size", 4096),
                        "batch_size": opt.get("batch_size", 512),
                        "ubatch_size": opt.get("ubatch_size"),
                        "kv_cache_tipo": opt.get("kv_cache_tipo", "f16"),
                        "flash_attn": opt.get("flash_attn"),
                        "extra_args": extra_args_opt,
                        "tok_s_medido": opt.get("tok_s_medido", 0.0),
                        "gtt_pico_mb": opt.get("gtt_pico_mb"),
                        "threads": opt.get("threads"),
                        "fecha_afinamiento": opt.get("fecha_afinamiento"),
                        "nota": opt.get("motivo_descarte_o_nota"),
                        "precision_pct": opt.get("precision_pct"),
                        "score_general": score_gen_opt,
                        "score_general_base": score_gen_base,
                        "precision_desglose": desglose_opt,
                    }
                    if opt
                    else None
                ),
            }
        )
    ctrl._catalogo_cache = catalogo
    return catalogo
