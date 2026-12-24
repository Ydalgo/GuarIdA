# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio de construccion de resumenes de catalogo, especialidades y 3 pilares."""

from __future__ import annotations

import logging
from typing import Any, Optional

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
    res = cache.obtener_preferencia(f"especialidades_resumen_{modelo_id}", None)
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
            cache.guardar_preferencia(f"especialidades_resumen_{modelo_id}", resumen)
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
