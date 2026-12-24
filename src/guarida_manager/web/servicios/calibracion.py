# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers de calibracion y evaluacion extraidos de `web/server.py`."""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from guarida_manager.comun.metricas import TEMPERATURAS_BARRIDO_DEFECTO
from guarida_manager.downloader.models import CatalogoModelos

logger = logging.getLogger("guarida.web.calibracion")


def resolver_plan_especialidades(
    capa: Optional[str] = "rapida",
    temperaturas: Optional[list[float]] = None,
) -> tuple[str, list[float]]:
    """Normaliza capa ('rapida'|'profunda') y lista de temperaturas de barrido."""
    capa_norm = "profunda" if str(capa or "rapida").strip().lower() == "profunda" else "rapida"
    if temperaturas:
        return capa_norm, [round(float(t), 2) for t in temperaturas]
    if capa_norm == "profunda":
        return capa_norm, list(TEMPERATURAS_BARRIDO_DEFECTO)
    return capa_norm, [0.1]


def obtener_config_hw_optima(cache: Any, modelo_id: str, hash_hardware: str) -> dict[str, Any]:
    """Lee la configuracion hardware ganadora para adjuntarla a metricas SQLite."""
    opt_row: Optional[dict[str, Any]] = None
    try:
        with cache.sesion() as conn:
            r = conn.execute(
                "SELECT n_gpu_layers, ctx_size, batch_size, kv_cache_tipo, tok_s_medido "
                "FROM configuraciones_optimas WHERE modelo_id = ? AND hash_hardware = ? LIMIT 1;",
                (modelo_id, hash_hardware),
            ).fetchone()
            if r:
                opt_row = dict(r)
    except Exception as exc:
        logger.debug(f"No se pudo leer config_hw optima para '{modelo_id}': {exc}")
    return {
        "hash_hardware": hash_hardware,
        "ngl": (opt_row or {}).get("n_gpu_layers"),
        "ctx_size": (opt_row or {}).get("ctx_size"),
        "batch_size": (opt_row or {}).get("batch_size"),
        "kv_cache_tipo": (opt_row or {}).get("kv_cache_tipo"),
        "tok_s_barrido": (opt_row or {}).get("tok_s_medido"),
    }


def construir_resumen_progreso_calibracion(
    crudos: list[dict[str, Any]],
    lote_inicio: Optional[float],
    lote_inicio_hora: Optional[str],
    lote_pausa_base_s: float,
    dur_ok: list[float],
    eventos_cal: list[Any],
    historial_cal: list[Any],
    ahora: float,
    estado_pausa: dict[str, Any],
    pausa_total_ahora: float,
    estimar_duracion_fn: Callable[[str, str, float], Optional[float]],
) -> tuple[bool, dict[str, Any]]:
    """Calcula el payload de progreso, porcentaje global y ETA de calibracion sin estado mutable."""
    trabajos = [
        {
            "modelo_id": t["modelo_id"],
            "nombre": t.get("nombre") or t["modelo_id"],
            "estado": t["estado"],
            "paso": t["paso"],
            "total_pasos": t["total_pasos"],
            "etapa_actual": t.get("etapa_actual"),
            "total_etapas": t.get("total_etapas"),
            "etapa_nombre": t.get("etapa_nombre"),
            "pct": t["pct"],
            "paso_texto": t["paso_texto"],
            "precision_pct": t.get("precision_pct"),
            "score_general": t.get("score_general"),
            "tg_mediana": t.get("tg_mediana"),
            "error": t.get("error"),
        }
        for t in crudos
    ]
    activa = any(t["estado"] in ("probando", "en_cola") for t in trabajos)
    actual_raw = next((t for t in crudos if t["estado"] == "probando"), None)
    if actual_raw is None:
        actual_raw = next((t for t in crudos if t["estado"] == "en_cola"), None)

    en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
    pendientes = sum(1 for t in trabajos if t["estado"] in ("probando", "en_cola"))
    completados = sum(1 for t in trabajos if t["estado"] == "ok")
    errores = sum(1 for t in trabajos if t["estado"] == "error")
    total_modelos = len(trabajos)

    pasos_totales = 0.0
    pasos_hechos = 0.0
    for t, t_raw in zip(trabajos, crudos):
        tot_et = int(t.get("total_etapas") or 0)
        if tot_et > 1:
            pasos_totales += float(tot_et)
            if t["estado"] in ("ok", "error"):
                pasos_hechos += float(tot_et)
            elif t["estado"] == "probando":
                et_act = max(1, int(t.get("etapa_actual") or 1))
                tot_sub = max(1, int(t["total_pasos"]))
                sub_base = max(0.0, float(t["paso"] - 1)) / tot_sub
                ini_t = t_raw.get("iniciado_ts")
                elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                frac_intra = (
                    min(0.85 / tot_sub, (elapsed_t / 600.0) * (1.0 / tot_sub))
                    if elapsed_t >= 1.0
                    else 0.0
                )
                pasos_hechos += min(float(tot_et) - 0.05, float(et_act - 1) + sub_base + frac_intra)
        else:
            tot_t = max(1, t["total_pasos"])
            pasos_totales += float(tot_t)
            if t["estado"] in ("ok", "error"):
                pasos_hechos += float(tot_t)
            elif t["estado"] == "probando":
                hechos_base = max(0, t["paso"] - 1)
                ini_t = t_raw.get("iniciado_ts")
                elapsed_t = max(0.0, ahora - float(ini_t)) if ini_t else 0.0
                dur_paso_est = (
                    (sum(dur_ok) / len(dur_ok) / tot_t)
                    if dur_ok
                    else (180.0 if "Auto" in t["nombre"] else 90.0)
                )
                frac_intra = min(0.85, elapsed_t / max(30.0, dur_paso_est)) if elapsed_t >= 1.0 else 0.0
                pasos_hechos += min(float(tot_t) - 0.05, hechos_base + frac_intra)
    pct_global = round(min(100.0, (pasos_hechos / pasos_totales) * 100.0), 1) if pasos_totales > 0 else 0.0

    def _estimacion_base_trabajo(trab: Optional[dict[str, Any]]) -> float:
        nom_t = str((trab or {}).get("nombre") or "").lower()
        mid_t = str((trab or {}).get("modelo_id") or "")
        tipo_p = (
            "auto_3_en_1"
            if "auto 3-en-1" in nom_t
            else ("barrido" if ("barrido" in nom_t or "sweep" in nom_t) else ("cam" if "cam" in nom_t else "precision"))
        )
        try:
            mod_def = CatalogoModelos.obtener_modelo(mid_t) if mid_t else None
            tam_gb = float(mod_def.tamano_gb) if mod_def else 0.0
            est_hist = estimar_duracion_fn(tipo_p, mid_t, tam_gb)
            if est_hist is not None and est_hist > 0:
                return float(est_hist)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/calibracion.py: %s", _exc_ign)
        if dur_ok:
            return sum(dur_ok) / len(dur_ok)
        if "auto 3-en-1" in nom_t:
            return 900.0
        if "barrido" in nom_t or "sweep" in nom_t:
            return 600.0
        return 120.0

    lote_pausa_s = round(max(0.0, pausa_total_ahora - lote_pausa_base_s), 1) if lote_inicio else 0.0
    dur_media_modelo = _estimacion_base_trabajo(actual_raw)
    eta_actual_s: Optional[float] = None
    if actual_raw and actual_raw["estado"] == "probando":
        ini = actual_raw.get("iniciado_ts")
        pausa_job_base = float(actual_raw.get("pausa_termica_base_s") or 0.0)
        pausa_job_s = max(0.0, pausa_total_ahora - pausa_job_base)
        tot_et = int(actual_raw.get("total_etapas") or 0)
        paso_act = max(1, int(actual_raw.get("paso") or 1))
        tot_p = max(1, int(actual_raw.get("total_pasos") or 4))
        elapsed_act = max(0.0, (ahora - float(ini)) - pausa_job_s) if ini else 0.0
        if tot_et > 1:
            pct_act = max(0.0, min(99.5, float(actual_raw.get("pct") or 0.0)))
            if pct_act >= 5.0 and elapsed_act >= 5.0:
                est_total_auto = elapsed_act / (pct_act / 100.0)
                eta_actual_s = round(max(15.0, est_total_auto - elapsed_act), 1)
            else:
                eta_actual_s = round(max(30.0, dur_media_modelo - elapsed_act), 1)
        elif paso_act > 1 and elapsed_act >= 1.0:
            sec_por_paso = elapsed_act / (paso_act - 1)
            eta_actual_s = round(max(5.0, (tot_p - (paso_act - 1)) * sec_por_paso), 1)
        elif elapsed_act >= dur_media_modelo * 0.85:
            eta_actual_s = round(max(30.0, elapsed_act * max(1, tot_p - 1)), 1)
        else:
            eta_actual_s = round(max(15.0, dur_media_modelo - elapsed_act), 1)
    elif actual_raw:
        eta_actual_s = round(dur_media_modelo, 1)

    if not activa:
        eta_total_s: Optional[float] = 0.0 if trabajos else None
    else:
        eta_total_s = round((eta_actual_s or dur_media_modelo) + (en_cola * dur_media_modelo), 1)

    actual_pub = next((t for t in trabajos if t["modelo_id"] == actual_raw["modelo_id"]), None) if actual_raw else None
    transcurrido_s = round(max(0.0, (ahora - float(lote_inicio)) - lote_pausa_s), 1) if lote_inicio else 0.0
    hora_fin_est = (
        time.strftime("%H:%M:%S", time.localtime(time.time() + float(eta_total_s)))
        if activa and eta_total_s is not None
        else None
    )

    payload = {
        "activa": activa,
        "trabajos": trabajos,
        "eventos": eventos_cal,
        "historial": historial_cal,
        "telemetria": None,
        "resumen": {
            "actual": actual_pub,
            "en_cola": en_cola,
            "pendientes": pendientes,
            "completados": completados,
            "errores": errores,
            "total_modelos": total_modelos,
            "pct_global": pct_global,
            "eta_actual_s": eta_actual_s,
            "eta_total_s": eta_total_s,
            "transcurrido_s": transcurrido_s,
            "pausa_termica_activa": bool(estado_pausa.get("activa")),
            "pausa_termica_s": lote_pausa_s,
            "pausa_termica_temp_c": estado_pausa.get("temperatura_c"),
            "inicio_hora": lote_inicio_hora,
            "hora_fin_est": hora_fin_est,
        },
    }
    return activa, payload
