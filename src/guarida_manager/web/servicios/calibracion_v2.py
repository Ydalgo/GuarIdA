# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Servicio web para Evaluacion v2 ('v2_estricta'): estado, resultados y ejecucion real en Fase 2."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.downloader.models import CatalogoModelos
from guarida_manager.evaluacion_v2.cam_v2 import (
    ESTADO_CAM_HOLDOUT_NO_SUPERADO,
    ejecutar_cam_v2,
)
from guarida_manager.evaluacion_v2.contrato import VERSION_BATERIA_V2
from guarida_manager.evaluacion_v2.creativas import GENERADORES_CREATIVAS_V2
from guarida_manager.evaluacion_v2.embeddings_v2 import evaluar_embeddings_v2
from guarida_manager.evaluacion_v2.migracion_v2 import (
    detectar_binario_llama_instalado,
    ejecutar_migracion_segura_v1_a_v2,
    inspeccionar_binario_llama_real,
)
from guarida_manager.evaluacion_v2.motor_escalera import EjecutorEscaleraV2, generar_run_id_v2
from guarida_manager.evaluacion_v2.multimodales import GENERADORES_MULTIMODALES_V2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2
from guarida_manager.evaluacion_v2.regimenes_temperatura import (
    MIN_P_ESTABILIZADOR,
    calcular_temperatura_rescate,
    resolver_temperatura_y_min_p_especialidad,
)
from guarida_manager.evaluacion_v2.tecnicas import GENERADORES_TECNICAS_V2
from guarida_manager.telemetry import MonitorTelemetriaHardware
from guarida_manager.tuning.adaptador_dinamico import (
    evaluar_necesidad_rebarrido_tras_update,
)
from guarida_manager.web.servicios.calibracion import (
    _cancelacion_solicitada,
    _limpiar_cancelacion,
    adquirir_lock_calibracion,
    detectar_tipo_no_llama,
    encolar_trabajo_calibracion,
    obtener_config_hw_optima,
    tiene_lock_calibracion_actual,
)

logger = logging.getLogger("guarida.web.calibracion_v2")

_CACHE_INSPECCION_BIN: dict[str, Any] = {"clave": None, "info": None}


def _directorio_datos_activo(directorio_datos: Path | str | None = None, ctrl: Any = None) -> Path:
    if directorio_datos is not None:
        return Path(directorio_datos)
    if ctrl is not None:
        cache_obj = getattr(ctrl, "cache", None)
        ruta_db_cache = getattr(cache_obj, "ruta_db", None) or getattr(cache_obj, "db_path", None)
        if ruta_db_cache:
            try:
                p_cache = Path(ruta_db_cache)
                if p_cache.parent and str(p_cache.parent) not in ("", "."):
                    return p_cache.parent
            except (TypeError, ValueError):
                pass
    return Path(DIRECTORIO_RAIZ_GUARIDA)


def _obtener_almacen_v2(directorio_datos: Path | str | None = None, ctrl: Any = None) -> AlmacenEvaluacionV2:
    datos_dir = _directorio_datos_activo(directorio_datos, ctrl=ctrl)
    return AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")


def _inspeccionar_binario_cacheado(ruta_binario: Path | None) -> dict[str, Any] | None:
    if ruta_binario is None or not ruta_binario.is_file():
        return None
    try:
        st = ruta_binario.stat()
        clave = f"{ruta_binario}:{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return None
    if _CACHE_INSPECCION_BIN["clave"] == clave and _CACHE_INSPECCION_BIN["info"] is not None:
        return _CACHE_INSPECCION_BIN["info"]
    info = inspeccionar_binario_llama_real(ruta_binario)
    if info is not None:
        _CACHE_INSPECCION_BIN["clave"] = clave
        _CACHE_INSPECCION_BIN["info"] = info
    return info


def _hash_hw_ctrl(ctrl: Any) -> str:
    try:
        hw = ctrl._obtener_hw()
        if hw and getattr(hw, "hash_hardware", None):
            return str(hw.hash_hardware)
    except (AttributeError, OSError, RuntimeError, ValueError) as exc:
        logger.debug("No se pudo obtener hash_hardware desde controlador: %s", exc)
    return "hw_local"


def _huella_rapida_modelo(ctrl: Any, modelo_id: str) -> str:
    """Devuelve huella estable del fichero del modelo sin bloquear varios segundos en GGUF grandes."""
    try:
        with ctrl.cache.sesion() as conn:
            row = conn.execute(
                "SELECT ruta_local FROM modelos WHERE id = ? LIMIT 1", (modelo_id,)
            ).fetchone()
            ruta_str = str(row["ruta_local"]) if row and row["ruta_local"] else ""
    except (AttributeError, OSError, RuntimeError, ValueError):
        ruta_str = ""
    ruta = Path(ruta_str) if ruta_str else None
    if ruta and ruta.is_file():
        try:
            tam = ruta.stat().st_size
            h = hashlib.sha256()
            h.update(str(tam).encode("ascii"))
            with ruta.open("rb") as fh:
                h.update(fh.read(1024 * 1024))
                if tam > 2 * 1024 * 1024:
                    fh.seek(tam - 1024 * 1024)
                    h.update(fh.read(1024 * 1024))
            return f"gguf_fast:{h.hexdigest()[:32]}"
        except OSError as exc:
            logger.debug("No se pudo calcular huella rapida para %s: %s", modelo_id, exc)
    return f"id:{modelo_id}"


def _version_motor_actual(
    almacen: AlmacenEvaluacionV2,
    hash_hw: str,
    datos_dir: Path,
    ruta_binario_llama: Path | str | None = None,
) -> str:
    bin_path = (
        Path(ruta_binario_llama)
        if ruta_binario_llama is not None
        else detectar_binario_llama_instalado(datos_dir.parent)
    )
    info = _inspeccionar_binario_cacheado(bin_path)
    if info and info.get("version_motor"):
        return str(info["version_motor"])
    perfil = almacen.obtener_ultimo_perfil_global_motor(hash_hw) or almacen.obtener_ultimo_perfil_global_motor()
    if perfil and perfil.get("version_motor"):
        return str(perfil["version_motor"])
    return "llama-server-local"


def _log_consola(ctrl: Any, msg: str, categoria: str = "V2") -> None:
    if hasattr(ctrl, "_consola"):
        try:
            ctrl._consola(msg, categoria)
        except Exception as exc_log:
            logger.debug("No se pudo escribir en consola web: %s", exc_log)


def _limpiar_think(texto: str) -> str:
    return re.sub(r"<think>.*?</think>", "", str(texto or ""), flags=re.DOTALL | re.IGNORECASE).strip()


def _extraer_texto_respuesta(resp: Any) -> str:
    if isinstance(resp, str):
        return _limpiar_think(resp)
    if not isinstance(resp, dict):
        return _limpiar_think(str(resp or ""))
    choices = resp.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] or {}
        if isinstance(first, dict):
            msg = first.get("message")
            if isinstance(msg, dict) and msg.get("content") is not None:
                return _limpiar_think(str(msg.get("content")))
            if first.get("text") is not None:
                return _limpiar_think(str(first.get("text")))
    for clave in ("contenido", "content", "texto", "response"):
        if resp.get(clave) is not None:
            return _limpiar_think(str(resp[clave]))
    return ""


def _llamar_chat_sin_thinking(
    ctrl: Any,
    msgs_str: list[dict[str, str]],
    temperatura: float,
    max_tokens: int,
    min_p: float | None = None,
    *,
    aplicar_min_p_auto: bool = True,
) -> Any:
    """Invoca chat desactivando modo thinking y aplicando min_p controlado sin confundir variables."""
    kwargs_base: dict[str, Any] = {
        "mensajes": msgs_str,
        "temperatura": float(temperatura),
        "max_tokens": int(max_tokens),
        "timeout": 120.0,
    }
    if min_p is not None:
        min_p_ef: float | None = float(min_p)
    elif aplicar_min_p_auto and float(temperatura) >= 0.35:
        min_p_ef = MIN_P_ESTABILIZADOR
    else:
        min_p_ef = None
    fn_chat = (
        ctrl._completar_chat_con_recuperacion_vulkan
        if hasattr(ctrl, "_completar_chat_con_recuperacion_vulkan")
        else ctrl.cliente.completar_chat
    )
    if min_p_ef is not None:
        try:
            return fn_chat(**kwargs_base, enable_thinking=False, min_p=float(min_p_ef))
        except TypeError as exc_mp:
            logger.debug("Fallback sin min_p en firma de chat: %s", exc_mp)
    try:
        return fn_chat(**kwargs_base, enable_thinking=False)
    except TypeError:
        return fn_chat(**kwargs_base)


def _invocar_chat_v2(
    ctrl: Any,
    mensajes: list[dict[str, Any]],
    max_tokens: int,
    temperatura: float,
    _activos: dict[str, Any],
    *,
    min_p: float | None = None,
    aplicar_min_p_auto: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    msgs_str = [
        {"role": str(m.get("role") or "user"), "content": str(m.get("content") or "")}
        for m in mensajes
    ]
    resp = _llamar_chat_sin_thinking(
        ctrl,
        msgs_str,
        float(temperatura),
        int(max_tokens),
        min_p=min_p,
        aplicar_min_p_auto=aplicar_min_p_auto,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    contenido = _extraer_texto_respuesta(resp)
    tok_s = 0.0
    ttft_real_ms: float | None = None
    if isinstance(resp, dict) and hasattr(ctrl.cliente, "extraer_timings"):
        try:
            tim = ctrl.cliente.extraer_timings(resp) or {}
            tok_s = float(tim.get("predicted_per_second") or tim.get("tok_s") or 0.0)
            prompt_ms = float(tim.get("prompt_ms") or 0.0)
            if prompt_ms > 0:
                ttft_real_ms = prompt_ms
        except (AttributeError, TypeError, ValueError) as exc:
            logger.debug("No se pudieron extraer timings en v2: %s", exc)
    vram_mb = round(max(0.0, MonitorTelemetriaHardware.obtener_vram_usada_real_gb()) * 1024.0, 1)
    ram_mb = round(max(0.0, MonitorTelemetriaHardware.obtener_ram_inferencia_mb()), 1)
    return {
        "contenido": contenido,
        "tok_s": tok_s,
        "ttft_ms": ttft_real_ms if ttft_real_ms is not None else 0.0,
        "ttft_real_ms": ttft_real_ms,
        "ttft_es_real": ttft_real_ms is not None,
        "latencia_total_ms": round(dt_ms, 1),
        "vram_pico_mb": vram_mb,
        "ram_pico_mb": ram_mb,
    }


def _metadatos_especialidad(esp_id: str) -> tuple[str, str, str]:
    if esp_id in GENERADORES_TECNICAS_V2:
        return ("texto", "text-generation", "oraculo_tecnico_v2")
    if esp_id in GENERADORES_CREATIVAS_V2:
        return ("creativa", "text-generation", "oraculo_estructural_v2")
    mapa_mm = {
        "vision_vl": ("vision_vl", "image-text-to-text", "oraculo_multimodal_v2"),
        "ocr": ("ocr", "image-to-text", "oraculo_multimodal_v2"),
        "asr": ("asr", "automatic-speech-recognition", "oraculo_multimodal_v2"),
        "audio_texto": ("audio_texto", "audio-text-to-text", "oraculo_multimodal_v2"),
        "transcripcion_video": ("transcripcion_video", "automatic-speech-recognition", "oraculo_multimodal_v2"),
        "tts": ("tts", "text-to-speech", "oraculo_multimodal_v2"),
        "sonido": ("sonido", "audio-classification", "oraculo_multimodal_v2"),
        "musica_audio": ("musica_audio", "text-to-audio", "oraculo_multimodal_v2"),
        "difusion": ("difusion", "text-to-image", "oraculo_multimodal_v2"),
    }
    return mapa_mm.get(esp_id, ("texto", "text-generation", "oraculo_v2"))


def obtener_estado_v2_ctrl(
    ctrl: Any,
    *,
    directorio_datos: Path | str | None = None,
    ruta_binario_llama: Path | str | None = None,
) -> dict[str, Any]:
    """Devuelve estado de migracion v2, conteos limpios y chequeo de cambios tras update de llama-server."""
    datos_dir = _directorio_datos_activo(directorio_datos, ctrl=ctrl)
    hash_hw = _hash_hw_ctrl(ctrl)
    migracion = ejecutar_migracion_segura_v1_a_v2(
        datos_dir,
        ruta_binario_llama=ruta_binario_llama,
        hash_hardware=hash_hw,
    )
    almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
    conteos = almacen.obtener_resumen_conteos()
    perfil = almacen.obtener_ultimo_perfil_global_motor(hash_hw) or almacen.obtener_ultimo_perfil_global_motor()

    bin_path = (
        Path(ruta_binario_llama)
        if ruta_binario_llama is not None
        else detectar_binario_llama_instalado(datos_dir.parent)
    )
    info_bin = _inspeccionar_binario_cacheado(bin_path)
    check_update: dict[str, Any]
    if info_bin is not None:
        check_update = evaluar_necesidad_rebarrido_tras_update(
            perfil,
            sha256_nuevo=info_bin["sha256_binario"],
            version_nueva=info_bin["version_motor"],
            help_server_nuevo=info_bin["help_texto"],
        )
        check_update["binario_detectado"] = True
        check_update["version_actual"] = info_bin["version_motor"]
        check_update["total_flags_help"] = len(info_bin["flags_soportados"])
    else:
        check_update = {
            "binario_detectado": False,
            "requiere_rebarrido_global": False,
            "requiere_rebarrido_modelos": False,
            "flags_anadidos": [],
            "flags_eliminados": [],
            "motivo": "No se detectó binario llama-server instalado en binarios/.",
        }

    perfil_resumen = None
    if perfil:
        try:
            n_flags = len(json.loads(perfil.get("flags_soportados_json") or "[]"))
        except (TypeError, ValueError):
            n_flags = 0
        perfil_resumen = {
            "motor_id": perfil.get("motor_id"),
            "version_motor": perfil.get("version_motor"),
            "backend_ganador": perfil.get("backend_ganador"),
            "threads_optimos": perfil.get("threads_optimos"),
            "total_flags_soportados": n_flags,
            "timestamp_utc": perfil.get("timestamp_utc"),
        }

    return {
        "ok": True,
        "version_bateria": VERSION_BATERIA_V2,
        "ruta_db_v2": str(almacen.ruta_db),
        "migracion": migracion,
        "conteos": conteos,
        "perfil_global_motor": perfil_resumen,
        "check_actualizacion_llama": check_update,
        "catalogo_v2": {
            "tecnicas": sorted(GENERADORES_TECNICAS_V2.keys()),
            "creativas": sorted(GENERADORES_CREATIVAS_V2.keys()),
            "multimodales": sorted(GENERADORES_MULTIMODALES_V2.keys()),
        },
    }


def seleccionar_fecha_mas_reciente_iso(*fechas: Any) -> str | None:
    """Devuelve la fecha ISO-8601 más reciente entre varias marcas (HW, CAM, especialidades, embeddings)."""
    mejor_dt: datetime | None = None
    mejor_raw: str | None = None
    for raw in fechas:
        txt = str(raw or "").strip()
        if not txt:
            continue
        try:
            norm = txt[:-1] + "+00:00" if txt.endswith("Z") else txt
            dt = datetime.fromisoformat(norm)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            else:
                dt = dt.astimezone(UTC)
        except ValueError:
            if mejor_raw is None:
                mejor_raw = txt
            continue
        if mejor_dt is None or dt > mejor_dt:
            mejor_dt = dt
            mejor_raw = txt
    return mejor_raw


def obtener_resultados_v2_ctrl(
    ctrl: Any,
    *,
    modelo_id: str | None = None,
    modo_ejecucion: str | None = None,
    directorio_datos: Path | str | None = None,
) -> dict[str, Any]:
    """Devuelve resultados v2 deduplicados, evidencia separada (cribado vs certificacion) y resumen por modelo."""
    almacen = _obtener_almacen_v2(directorio_datos, ctrl=ctrl)
    mid_norm = str(modelo_id or "").strip() or None
    modo_norm = str(modo_ejecucion or "").strip() or None
    esps = almacen.obtener_ultimas_especialidades(mid_norm, modo_ejecucion=modo_norm, solo_validos=True)
    cams = almacen.obtener_ultimos_cam(mid_norm, solo_validos=False)
    embs = almacen.obtener_ultimos_embeddings(mid_norm)
    multimodales = almacen.obtener_ultimos_multimodales(modelo_id=mid_norm)

    por_modelo: dict[str, dict[str, Any]] = {}
    for row in esps:
        mid = str(row["modelo_id"])
        entry = por_modelo.setdefault(
            mid,
            {
                "modelo_id": mid,
                "version_bateria": VERSION_BATERIA_V2,
                "especialidades": {},
                "especialidades_scores": {},
                "especialidades_tok_s": {},
                "cam": None,
                "embedding": None,
            },
        )
        esp_k = str(row["especialidad"])
        cobertura_lvl = int(row.get("cobertura_niveles") or 0)
        if cobertura_lvl <= 0:
            try:
                desg_tmp = json.loads(row.get("desglose_niveles_json") or "{}")
                if isinstance(desg_tmp, dict):
                    cobertura_lvl = sum(
                        1 for v in desg_tmp.values()
                        if isinstance(v, dict) and v.get("estado") != "omitido_por_techo"
                    )
            except (TypeError, ValueError):
                cobertura_lvl = 0
        ttft_val = float(row.get("ttft_p95_ms") or 0.0)
        esp_item: dict[str, Any] = {
            "score_fiable": float(row["score_fiable"]),
            "score_bruto": float(row["score_bruto"]),
            "nivel_techo": int(row["nivel_techo"]),
            "estabilidad_pass_k": float(row["estabilidad_pass_k"]),
            "consistencia_variantes_pct": float(row["estabilidad_pass_k"]),
            "tasa_fallos_criticos": float(row["tasa_fallos_criticos"]),
            "casos_ejecutados": int(row.get("casos_ejecutados") or 0),
            "casos_ok": int(row.get("casos_ok") or 0),
            "cobertura_niveles": cobertura_lvl,
            "tok_s_mediana": float(row["tok_s_mediana"]),
            "ttft_p95_ms": ttft_val,
            "ttft_es_real": bool(row.get("ttft_es_real", 1 if ttft_val > 0 else 0)),
            "latencia_total_p95_ms": float(row.get("latencia_total_p95_ms") or 0.0),
            "vram_pico_mb": float(row["vram_pico_mb"]),
            "ram_pico_mb": float(row.get("ram_pico_mb") or 0.0),
            "contexto_efectivo_tokens": (
                int(row["contexto_efectivo_tokens"])
                if row.get("contexto_efectivo_tokens") is not None
                else None
            ),
            "run_id": str(row.get("run_id") or ""),
            "estado_evaluacion": str(row.get("estado_evaluacion") or ("certificado_completo" if str(row["modo_ejecucion"]) == "certificacion_completa" else "cribado_completo")),
            "modo_ejecucion": str(row["modo_ejecucion"]),
            "temperatura": float(row["temperatura"]),
            "timestamp_utc": str(row["timestamp_utc"]),
        }
        if mid_norm is not None:
            try:
                desg_niv = json.loads(row.get("desglose_niveles_json") or "{}")
                if isinstance(desg_niv, dict):
                    esp_item["desglose_niveles"] = desg_niv
            except (TypeError, ValueError):
                esp_item["desglose_niveles"] = {}
        entry["especialidades"][esp_k] = esp_item
        entry["especialidades_scores"][esp_k] = float(row["score_fiable"])
        entry["especialidades_tok_s"][esp_k] = float(row["tok_s_mediana"])

    for row in cams:
        mid = str(row["modelo_id"])
        entry = por_modelo.setdefault(
            mid,
            {
                "modelo_id": mid,
                "version_bateria": VERSION_BATERIA_V2,
                "especialidades": {},
                "especialidades_scores": {},
                "especialidades_tok_s": {},
                "cam": None,
                "embedding": None,
            },
        )
        curva_cam: dict[str, Any] = {}
        try:
            parsed_curva = json.loads(row.get("curva_temperatura_json") or "{}")
            if isinstance(parsed_curva, dict):
                curva_cam = parsed_curva
        except (TypeError, ValueError):
            curva_cam = {}
        es_cam_valido = bool(int(row.get("es_valido_ranking", 1)))
        estado_cam = str(row.get("estado_cam") or ("validado" if es_cam_valido else ESTADO_CAM_HOLDOUT_NO_SUPERADO))
        entry["cam"] = {
            "temperatura_precision": float(row["temperatura_precision"]),
            "temperatura_equilibrada": float(row["temperatura_equilibrada"]),
            "temperatura_creativa": float(row["temperatura_creativa"]),
            "umbral_degradacion_temp": row["umbral_degradacion_temp"],
            "holdout_score_fiable": float(row["holdout_score_fiable"]),
            "holdout_pass_k": float(row["holdout_pass_k"]),
            "es_valido_ranking": es_cam_valido,
            "estado_cam": estado_cam,
            "diferencia_demostrada": bool(int(row.get("diferencia_demostrada", 1))),
            "min_p_tecnica": row.get("min_p_tecnica"),
            "min_p_creativa": row.get("min_p_creativa"),
            "run_id": str(row.get("run_id") or ""),
            "curva_temperatura": curva_cam,
            "timestamp_utc": str(row["timestamp_utc"]),
        }

    for row in embs:
        mid = str(row["modelo_id"])
        entry = por_modelo.setdefault(
            mid,
            {
                "modelo_id": mid,
                "version_bateria": VERSION_BATERIA_V2,
                "especialidades": {},
                "especialidades_scores": {},
                "especialidades_tok_s": {},
                "cam": None,
                "embedding": None,
            },
        )
        entry["embedding"] = {
            "score_calidad_puro": float(row["score_calidad_puro"]),
            "top1_pct": float(row["top1_pct"]),
            "recall3_pct": float(row["recall3_pct"]),
            "recall5_pct": float(row["recall5_pct"]),
            "mrr_pct": float(row["mrr_pct"]),
            "ndcg5_pct": float(row["ndcg5_pct"]),
            "idioma_pct": float(row["idioma_pct"]),
            "codigo_pct": float(row["codigo_pct"]),
            "hard_negatives_pct": float(row["hard_negatives_pct"]),
            "negacion_pct": float(row["negacion_pct"]),
            "contexto_largo_pct": float(row["contexto_largo_pct"]),
            "margen_hard_negative": float(row["margen_hard_negative"]),
            "dimensiones": int(row["dimensiones"]),
            "latencia_p50_ms": float(row["latencia_p50_ms"]),
            "latencia_p95_ms": float(row["latencia_p95_ms"]),
            "frag_por_s": float(row["frag_por_s"]),
            "timestamp_utc": str(row["timestamp_utc"]),
        }

    for row in multimodales:
        mid = str(row["modelo_id"])
        entry = por_modelo.setdefault(
            mid,
            {
                "modelo_id": mid,
                "version_bateria": VERSION_BATERIA_V2,
                "especialidades": {},
                "especialidades_scores": {},
                "especialidades_tok_s": {},
                "cam": None,
                "embedding": None,
                "multimodal": {},
            },
        )
        entry.setdefault("multimodal", {})
        try:
            met_mm = json.loads(row.get("metricas_json") or "{}")
        except (TypeError, ValueError):
            met_mm = {}
        entry["multimodal"][str(row["modalidad"])] = {
            "modalidad": str(row["modalidad"]),
            "pipeline_tag_hf": str(row["pipeline_tag_hf"]),
            "nivel_techo": int(row["nivel_techo"]),
            "score_fiable": float(row["score_fiable"]),
            "estabilidad_pass_k": float(row["estabilidad_pass_k"]),
            "metricas": met_mm,
            "timestamp_utc": str(row["timestamp_utc"]),
        }

    for entry in por_modelo.values():
        scores_map = entry["especialidades_scores"]
        esps_vals = list(entry["especialidades"].values())
        vals = list(scores_map.values())
        tec_vals = [scores_map[k] for k in GENERADORES_TECNICAS_V2 if k in scores_map]
        cre_vals = [scores_map[k] for k in GENERADORES_CREATIVAS_V2 if k in scores_map]
        techos = [v["nivel_techo"] for v in esps_vals]
        consists = [float(v.get("estabilidad_pass_k") or 0.0) for v in esps_vals]
        coberturas = [int(v.get("cobertura_niveles") or 0) for v in esps_vals]
        ttfts = sorted(
            float(v["ttft_p95_ms"])
            for v in esps_vals
            if float(v.get("ttft_p95_ms") or 0.0) > 0.0
        )
        lats_tot = sorted(
            float(v["latencia_total_p95_ms"])
            for v in esps_vals
            if float(v.get("latencia_total_p95_ms") or 0.0) > 0.0
        )
        ram_vals = [float(v.get("ram_pico_mb") or 0.0) for v in esps_vals if float(v.get("ram_pico_mb") or 0.0) > 0.0]
        vram_vals = [float(v.get("vram_pico_mb") or 0.0) for v in esps_vals if float(v.get("vram_pico_mb") or 0.0) > 0.0]
        ctx_ef_vals = [
            int(v["contexto_efectivo_tokens"])
            for v in esps_vals
            if v.get("contexto_efectivo_tokens") is not None and int(v["contexto_efectivo_tokens"]) > 0
        ]
        cert_n = sum(1 for v in esps_vals if str(v.get("modo_ejecucion") or "") == "certificacion_completa")
        crib_n = sum(1 for v in esps_vals if str(v.get("modo_ejecucion") or "") != "certificacion_completa")
        if cert_n > 0 and crib_n == 0:
            modo_ev = "certificacion_completa"
        elif cert_n > 0 and crib_n > 0:
            modo_ev = "mixto"
        elif crib_n > 0:
            modo_ev = "escalera_adaptativa"
        else:
            modo_ev = None

        score_tec = round(sum(tec_vals) / len(tec_vals), 2) if tec_vals else None
        score_cre = round(sum(cre_vals) / len(cre_vals), 2) if cre_vals else None
        if score_tec is not None and score_cre is not None:
            # Ponderacion explicita 75% Capacidad Tecnica + 25% Creativa/Humana (evita media plana 1/26)
            score_glob = round((0.75 * score_tec) + (0.25 * score_cre), 2)
        elif score_tec is not None:
            score_glob = score_tec
        elif score_cre is not None:
            score_glob = score_cre
        else:
            score_glob = None

        entry["total_especialidades_v2"] = len(vals)
        entry["total_tecnicas_v2"] = len(tec_vals)
        entry["total_creativas_v2"] = len(cre_vals)
        entry["score_global_v2"] = score_glob
        entry["score_tecnicas_v2"] = score_tec
        entry["score_creativas_v2"] = score_cre
        entry["formula_score_v2"] = "0.75×Téc + 0.25×Creat" if (score_tec is not None and score_cre is not None) else "Media grupo evaluado"
        entry["nivel_techo_medio"] = round(sum(techos) / len(techos), 2) if techos else None
        entry["consistencia_media_pct"] = round(sum(consists) / len(consists), 1) if consists else None
        entry["cobertura_media_pct"] = round((sum(coberturas) / (len(coberturas) * 10.0)) * 100.0, 1) if coberturas else None
        entry["modo_evidencia"] = modo_ev
        entry["certificadas_count"] = cert_n
        entry["cribadas_count"] = crib_n
        entry["ttft_p95_ms"] = round(ttfts[len(ttfts) // 2], 1) if ttfts else None
        entry["latencia_total_p95_ms"] = round(lats_tot[len(lats_tot) // 2], 1) if lats_tot else None
        entry["ram_pico_mb"] = round(max(ram_vals), 1) if ram_vals else None
        entry["vram_pico_mb"] = round(max(vram_vals), 1) if vram_vals else None
        entry["contexto_efectivo_tokens"] = max(ctx_ef_vals) if ctx_ef_vals else None
        fechas_v2: list[Any] = [v.get("timestamp_utc") for v in esps_vals]
        if isinstance(entry.get("cam"), dict):
            fechas_v2.append(entry["cam"].get("timestamp_utc"))
        if isinstance(entry.get("embedding"), dict):
            fechas_v2.append(entry["embedding"].get("timestamp_utc"))
        for v_mm in (entry.get("multimodal") or {}).values():
            if isinstance(v_mm, dict):
                fechas_v2.append(v_mm.get("timestamp_utc"))
        entry["ultima_fecha_utc"] = seleccionar_fecha_mas_reciente_iso(*fechas_v2)

    ranking_cert = sorted(
        [
            {"modelo_id": m["modelo_id"], "score_global_v2": m["score_global_v2"], "score_tecnicas_v2": m["score_tecnicas_v2"], "certificadas_count": m["certificadas_count"]}
            for m in por_modelo.values()
            if m.get("modo_evidencia") == "certificacion_completa" and m.get("score_global_v2") is not None
        ],
        key=lambda x: float(x["score_global_v2"]),
        reverse=True,
    )
    ranking_crib = sorted(
        [
            {"modelo_id": m["modelo_id"], "score_global_v2": m["score_global_v2"], "score_tecnicas_v2": m["score_tecnicas_v2"], "total_especialidades_v2": m["total_especialidades_v2"]}
            for m in por_modelo.values()
            if m.get("modo_evidencia") in ("escalera_adaptativa", "mixto") and m.get("score_global_v2") is not None
        ],
        key=lambda x: float(x["score_global_v2"]),
        reverse=True,
    )

    return {
        "ok": True,
        "version_bateria": VERSION_BATERIA_V2,
        "especialidades": esps,
        "cam": cams,
        "embeddings": embs,
        "multimodales": multimodales,
        "por_modelo": por_modelo,
        "rankings_separados": {
            "certificacion": ranking_cert,
            "cribado": ranking_crib,
        },
    }


def _resolver_seleccion_especialidades_v2(
    especialidades: list[str] | None,
    grupo: str,
) -> dict[str, Any]:
    todos = {
        **GENERADORES_TECNICAS_V2,
        **GENERADORES_CREATIVAS_V2,
        **GENERADORES_MULTIMODALES_V2,
    }
    if especialidades:
        sel = {k: todos[k] for k in especialidades if k in todos}
        if not sel:
            raise ValueError(f"Ninguna especialidad v2 válida en: {especialidades}")
        return sel
    g = str(grupo or "tecnicas").strip().lower()
    if g in ("creativas", "creativo", "creative", "10"):
        return dict(GENERADORES_CREATIVAS_V2)
    if g in ("todas", "all", "26", "auto"):
        return {**GENERADORES_TECNICAS_V2, **GENERADORES_CREATIVAS_V2}
    if g in ("multimodales", "multimodal"):
        return dict(GENERADORES_MULTIMODALES_V2)
    return dict(GENERADORES_TECNICAS_V2)


def _lanzar_trabajo_v2(ctrl: Any, target_id: str, nombre_mod: str, total_pasos: int, fn: Any, en_segundo_plano: bool) -> dict[str, Any]:
    if not en_segundo_plano:
        if not tiene_lock_calibracion_actual(ctrl):
            _limpiar_cancelacion(ctrl)
        return fn()
    ctrl._actualizar_progreso_calibracion(
        modelo_id=target_id,
        nombre=nombre_mod,
        estado="en_cola",
        paso=0,
        total_pasos=total_pasos,
        paso_texto=f"En cola: {nombre_mod}...",
        reiniciar_si_inactivo=True,
    )
    _log_consola(ctrl, f"[{target_id}] Encolado en cola FIFO: {nombre_mod}", "V2")
    encolar_trabajo_calibracion(ctrl, target_id, fn, nombre_trabajo=nombre_mod)
    return {"ok": True, "asincrono": True, "modelo_id": target_id, "version_bateria": VERSION_BATERIA_V2}


def ejecutar_especialidades_v2_ctrl(
    ctrl: Any,
    modelo_id: str | None = None,
    *,
    especialidades: list[str] | None = None,
    grupo: str = "tecnicas",
    modo_ejecucion: str = "escalera_adaptativa",
    temperatura: float | None = None,
    en_segundo_plano: bool = True,
    directorio_datos: Path | str | None = None,
    cam_contexto: dict[str, Any] | None = None,
    run_id: str = "",
    semillas_rotatorias: bool = True,
) -> dict[str, Any]:
    """Ejecuta especialidades L1->L10 bajo v2_estricta con 3 regimenes de temperatura validados y rescate adaptativo."""
    target_id = str(modelo_id or getattr(ctrl, "modelo_activo_id", "") or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' para ejecutar Evaluación v2.")
    seleccion = _resolver_seleccion_especialidades_v2(especialidades, grupo)
    solo_mm = all(k in GENERADORES_MULTIMODALES_V2 for k in seleccion)
    tipo_no_llama = detectar_tipo_no_llama(target_id)
    if tipo_no_llama and not solo_mm:
        raise ValueError(
            f"El modelo '{target_id}' es de tipo {tipo_no_llama} y no debe evaluarse con suites de texto llama-server."
        )

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    etiqueta = f"v2 ({len(seleccion)} esp.)" if len(seleccion) > 1 else f"v2 · {next(iter(seleccion.keys()))}"
    nombre_mod = f"{etiqueta} · {mod_def.nombre_legible if mod_def else target_id}"
    datos_dir = _directorio_datos_activo(directorio_datos, ctrl=ctrl)
    run_id_lote = str(run_id or "").strip() or generar_run_id_v2("esp")

    def _run() -> dict[str, Any]:
        with adquirir_lock_calibracion(ctrl):
            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            total = len(seleccion)
            cam_activo = cam_contexto
            if cam_activo is None:
                try:
                    cams = almacen.obtener_ultimos_cam(target_id, solo_validos=True)
                    cam_activo = cams[0] if cams else None
                except Exception as exc_cam:
                    logger.debug("No se pudo leer CAM v2 previo para '%s': %s", target_id, exc_cam)
                    cam_activo = None
            elif (
                not bool(cam_activo.get("es_valido_ranking", True))
                or str(cam_activo.get("estado_cam") or "") == ESTADO_CAM_HOLDOUT_NO_SUPERADO
            ):
                _log_consola(
                    ctrl,
                    f"[{target_id}] CAM v2 no superó validación ciega (hold-out); aplicando temperaturas base seguras (0.0 / 0.2 / 0.7).",
                    "V2",
                )
                cam_activo = None
            t_desc = f"T={float(temperatura):.1f}" if temperatura is not None else "3 regímenes CAM"
            _log_consola(
                ctrl,
                f"[{target_id}] Iniciando {etiqueta} (modo={modo_ejecucion}, {t_desc})...",
                "V2",
            )
            ctrl._actualizar_progreso_calibracion(
                modelo_id=target_id,
                nombre=nombre_mod,
                estado="probando",
                paso=0,
                total_pasos=total,
                paso_texto=f"Arrancando motor para {etiqueta} ({modo_ejecucion})...",
            )
            try:
                if getattr(ctrl, "modelo_activo_id", None) != target_id or not ctrl.cliente.esta_disponible():
                    ctrl.iniciar_motor(target_id)
                hash_hw = _hash_hw_ctrl(ctrl)
                sha_mod = _huella_rapida_modelo(ctrl, target_id)
                ver_motor = _version_motor_actual(almacen, hash_hw, datos_dir)
                cfg_hw = obtener_config_hw_optima(ctrl.cache, target_id, hash_hw) if hasattr(ctrl, "cache") else {}
                ejecutor = EjecutorEscaleraV2()
                resultados: dict[str, dict[str, Any]] = {}
                errores: list[dict[str, str]] = []
                cam_holdout = float((cam_activo or {}).get("holdout_score_fiable") or 0.0)

                for idx, (esp_id, gen_fn) in enumerate(seleccion.items(), start=1):
                    if _cancelacion_solicitada(ctrl):
                        ctrl._actualizar_progreso_calibracion(
                            target_id, nombre_mod, "error", idx - 1, total, "Cancelado por el usuario", error="Cancelado por el usuario"
                        )
                        return {"ok": False, "cancelado": True, "modelo_id": target_id, "resultados": resultados}

                    MonitorTelemetriaHardware.comprobar_y_aplicar_proteccion_termica(
                        callback_aviso=lambda msg: ctrl._consola(msg, "SISTEMA") if hasattr(ctrl, "_consola") else None
                    )
                    t_esp, min_p_esp, reg_esp = resolver_temperatura_y_min_p_especialidad(
                        esp_id,
                        cam=cam_activo,
                        temperatura_explicita=temperatura,
                    )
                    prefijo_esp = f"v2 ({idx}/{total}) · {esp_id} [{reg_esp[:4].upper()} T={t_esp:.1f}]"
                    _log_consola(ctrl, f"[{target_id}] {prefijo_esp} iniciando escalera L1–L10...", "V2")
                    ctrl._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=idx,
                        total_pasos=total,
                        paso_texto=f"{prefijo_esp} · L1/10...",
                    )
                    modalidad, ptag, clase_v = _metadatos_especialidad(esp_id)

                    def _on_nivel_v2(
                        nivel_act: int,
                        _max_n: int,
                        detalle_lvl: str,
                        _idx: int = idx,
                        _pref: str = prefijo_esp,
                    ) -> None:
                        ctrl._actualizar_progreso_calibracion(
                            modelo_id=target_id,
                            nombre=nombre_mod,
                            estado="probando",
                            paso=_idx,
                            total_pasos=total,
                            paso_texto=f"{_pref} · {detalle_lvl}",
                        )
                        if "→" in detalle_lvl:
                            _log_consola(ctrl, f"[{target_id}] {_pref} · {detalle_lvl}", "V2")

                    try:
                        res = ejecutor.ejecutar_especialidad(
                            modelo_id=target_id,
                            sha256_modelo=sha_mod,
                            version_motor=ver_motor,
                            hash_hardware=hash_hw,
                            especialidad=esp_id,
                            modalidad=modalidad,
                            pipeline_tag_hf=ptag,
                            clase_verificador=clase_v,
                            generador_caso=gen_fn,
                            invocar_motor=lambda msgs, mt, tp, act, _mp=min_p_esp: _invocar_chat_v2(
                                ctrl, msgs, mt, tp, act, min_p=_mp
                            ),
                            temperatura=float(t_esp),
                            modo_ejecucion=modo_ejecucion,
                            config_hw=cfg_hw,
                            cancel_fn=lambda: _cancelacion_solicitada(ctrl),
                            progreso_cb=_on_nivel_v2,
                            run_id=run_id_lote,
                            semillas_rotatorias=semillas_rotatorias,
                        )
                        # Rescate adaptativo -1 escalón si el score cae de forma anómala con T > 0
                        if (
                            temperatura is None
                            and res.score_fiable < 35.0
                            and t_esp > 0.0
                            and not _cancelacion_solicitada(ctrl)
                        ):
                            t_resc = calcular_temperatura_rescate(t_esp, reg_esp)
                            if t_resc is not None:
                                mp_resc = MIN_P_ESTABILIZADOR if t_resc >= 0.35 else None
                                pref_resc = f"v2 ({idx}/{total}) · {esp_id} [RESCATE T={t_resc:.1f}]"
                                _log_consola(
                                    ctrl,
                                    f"[{target_id}] Rescate adaptativo en '{esp_id}': {res.score_fiable:.1f}% "
                                    f"en T={t_esp:.1f} -> reintentando en T={t_resc:.1f}...",
                                    "V2",
                                )
                                res_alt = ejecutor.ejecutar_especialidad(
                                    modelo_id=target_id,
                                    sha256_modelo=sha_mod,
                                    version_motor=ver_motor,
                                    hash_hardware=hash_hw,
                                    especialidad=esp_id,
                                    modalidad=modalidad,
                                    pipeline_tag_hf=ptag,
                                    clase_verificador=clase_v,
                                    generador_caso=gen_fn,
                                    invocar_motor=lambda msgs, mt, tp, act, _mp=mp_resc: _invocar_chat_v2(
                                        ctrl, msgs, mt, tp, act, min_p=_mp
                                    ),
                                    temperatura=float(t_resc),
                                    modo_ejecucion=modo_ejecucion,
                                    config_hw=cfg_hw,
                                    cancel_fn=lambda: _cancelacion_solicitada(ctrl),
                                    progreso_cb=lambda n_r, m_r, d_r, _i=idx, _p=pref_resc: _on_nivel_v2(
                                        n_r, m_r, d_r, _idx=_i, _pref=_p
                                    ),
                                    run_id=run_id_lote,
                                    semillas_rotatorias=semillas_rotatorias,
                                )
                                if res_alt.score_fiable > res.score_fiable:
                                    res = res_alt
                        almacen.guardar_especialidad(res)
                        resultados[esp_id] = res.to_dict()
                        vel_res = f", {res.tok_s_mediana:.1f} tok/s" if res.tok_s_mediana > 0 else ""
                        _log_consola(
                            ctrl,
                            f"[{target_id}] ({idx}/{total}) {esp_id} OK → fiable={res.score_fiable:.1f}% "
                            f"(techo L{res.nivel_techo}, T={res.temperatura:.1f}{vel_res})",
                            "V2",
                        )
                    except Exception as exc_esp:
                        logger.warning("Error ejecutando especialidad v2 '%s' en '%s': %s", esp_id, target_id, exc_esp)
                        _log_consola(ctrl, f"[{target_id}] Error en especialidad v2 '{esp_id}': {exc_esp}", "ERROR")
                        errores.append({"especialidad": esp_id, "error": str(exc_esp)})
                        if not _cancelacion_solicitada(ctrl) and not ctrl.cliente.esta_disponible():
                            try:
                                _log_consola(
                                    ctrl,
                                    f"[{target_id}] Motor no disponible tras fallo en '{esp_id}'; reintentando arranque...",
                                    "V2",
                                )
                                ctrl.iniciar_motor(target_id)
                            except Exception as exc_re:
                                logger.warning("No se pudo recuperar motor para '%s': %s", target_id, exc_re)
                                _log_consola(ctrl, f"[{target_id}] No se pudo recuperar el motor: {exc_re}", "ERROR")
                                break

                media = (
                    round(sum(r["score_fiable"] for r in resultados.values()) / len(resultados), 1)
                    if resultados
                    else 0.0
                )
                _log_consola(
                    ctrl,
                    f"[{target_id}] {etiqueta} completado: media fiable {media:.1f}% ({len(resultados)}/{total}, errores={len(errores)}).",
                    "V2" if resultados else "ERROR",
                )
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok" if resultados else "error",
                    paso=total,
                    total_pasos=total,
                    paso_texto=f"v2 completado: media fiable {media:.1f}% ({len(resultados)}/{total})",
                    precision_pct=media if resultados else None,
                    error=errores[0]["error"] if (not resultados and errores) else None,
                )
                if hasattr(ctrl, "_catalogo_cache"):
                    ctrl._catalogo_cache = None
                return {
                    "ok": bool(resultados),
                    "version_bateria": VERSION_BATERIA_V2,
                    "modelo_id": target_id,
                    "modo_ejecucion": modo_ejecucion,
                    "score_fiable_medio": media,
                    "resultados": resultados,
                    "errores": errores,
                }
            except Exception as exc:
                logger.exception("Error fatal en especialidades v2 para '%s': %s", target_id, exc)
                msg = ctrl._traducir_error_modelo(exc) if hasattr(ctrl, "_traducir_error_modelo") else str(exc)
                _log_consola(ctrl, f"[{target_id}] Error en {etiqueta}: {msg}", "ERROR")
                ctrl._actualizar_progreso_calibracion(target_id, nombre_mod, "error", 0, total, msg, error=msg)
                return {"ok": False, "modelo_id": target_id, "error": msg}

    return _lanzar_trabajo_v2(ctrl, target_id, nombre_mod, len(seleccion), _run, en_segundo_plano)


def ejecutar_cam_v2_ctrl(
    ctrl: Any,
    modelo_id: str | None = None,
    *,
    en_segundo_plano: bool = True,
    directorio_datos: Path | str | None = None,
    run_id: str = "",
    semillas_rotatorias: bool = True,
) -> dict[str, Any]:
    """Ejecuta CAM v2 (curva multi-seed sin sesgo min_p + sonda creativa + hold-out estricto)."""
    target_id = str(modelo_id or getattr(ctrl, "modelo_activo_id", "") or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' para ejecutar CAM v2.")
    tipo_no_llama = detectar_tipo_no_llama(target_id)
    if tipo_no_llama:
        raise ValueError(f"El modelo '{target_id}' ({tipo_no_llama}) no admite CAM de texto llama-server.")

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = f"CAM v2 · {mod_def.nombre_legible if mod_def else target_id}"
    datos_dir = _directorio_datos_activo(directorio_datos, ctrl=ctrl)
    run_id_cam = str(run_id or "").strip() or generar_run_id_v2("cam")

    def _run() -> dict[str, Any]:
        with adquirir_lock_calibracion(ctrl):
            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            _log_consola(ctrl, f"[{target_id}] Iniciando CAM v2...", "V2")
            ctrl._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 1, 3, "Arrancando motor para CAM v2..."
            )
            try:
                if getattr(ctrl, "modelo_activo_id", None) != target_id or not ctrl.cliente.esta_disponible():
                    ctrl.iniciar_motor(target_id)
                hash_hw = _hash_hw_ctrl(ctrl)
                sha_mod = _huella_rapida_modelo(ctrl, target_id)
                ver_motor = _version_motor_actual(almacen, hash_hw, datos_dir)
                ctrl._actualizar_progreso_calibracion(
                    target_id,
                    nombre_mod,
                    "probando",
                    2,
                    3,
                    "Búsqueda direccional de temperaturas (3 regímenes + poda multi-fidelidad + hold-out)...",
                )

                def _on_prog_cam(msg_cam: str, paso_c: int, tot_c: int) -> None:
                    ctrl._actualizar_progreso_calibracion(
                        target_id,
                        nombre_mod,
                        "probando",
                        paso_c,
                        tot_c,
                        msg_cam,
                    )
                    _log_consola(ctrl, f"[{target_id}] {msg_cam}", "V2")

                res = ejecutar_cam_v2(
                    modelo_id=target_id,
                    sha256_modelo=sha_mod,
                    version_motor=ver_motor,
                    hash_hardware=hash_hw,
                    invocar=lambda msgs, t, mt: _invocar_chat_v2(
                        ctrl, msgs, mt, t, {}, min_p=None, aplicar_min_p_auto=False
                    )["contenido"],
                    invocar_creativa=lambda msgs, t, mt: _invocar_chat_v2(
                        ctrl, msgs, mt, t, {}, min_p=MIN_P_ESTABILIZADOR, aplicar_min_p_auto=False
                    )["contenido"],
                    min_p_tecnica=None,
                    min_p_creativa=MIN_P_ESTABILIZADOR,
                    semillas_rotatorias=semillas_rotatorias,
                    run_id=run_id_cam,
                    progreso_cb=_on_prog_cam,
                    cancel_fn=lambda: _cancelacion_solicitada(ctrl),
                )
                if _cancelacion_solicitada(ctrl):
                    return {"ok": False, "cancelado": True, "modelo_id": target_id}
                almacen.guardar_cam(res)
                meta_b = (res.curva_temperatura or {}).get("_meta_busqueda") or {}
                ahorro_t = meta_b.get("ahorro_tecnica_pct")
                ahorro_txt = f" · ahorro={ahorro_t}%" if ahorro_t is not None else ""
                _log_consola(
                    ctrl,
                    f"[{target_id}] CAM v2 OK · T_prec={res.temperatura_precision:.1f} · "
                    f"T_eq={res.temperatura_equilibrada:.1f} · T_creat={res.temperatura_creativa:.1f} · "
                    f"Hold-out={res.holdout_score_fiable:.1f}%{ahorro_txt}",
                    "V2",
                )
                ctrl._actualizar_progreso_calibracion(
                    target_id,
                    nombre_mod,
                    "ok",
                    3,
                    3,
                    f"CAM v2 OK · T_prec={res.temperatura_precision:.1f} · T_eq={res.temperatura_equilibrada:.1f} · "
                    f"T_creat={res.temperatura_creativa:.1f} · Hold-out={res.holdout_score_fiable:.1f}%",
                    precision_pct=float(res.holdout_score_fiable),
                )
                if hasattr(ctrl, "_catalogo_cache"):
                    ctrl._catalogo_cache = None
                return {"ok": True, "version_bateria": VERSION_BATERIA_V2, "cam": res.to_dict()}
            except Exception as exc:
                logger.exception("Error ejecutando CAM v2 para '%s': %s", target_id, exc)
                msg = ctrl._traducir_error_modelo(exc) if hasattr(ctrl, "_traducir_error_modelo") else str(exc)
                _log_consola(ctrl, f"[{target_id}] Error en CAM v2: {msg}", "ERROR")
                ctrl._actualizar_progreso_calibracion(target_id, nombre_mod, "error", 0, 3, msg, error=msg)
                return {"ok": False, "modelo_id": target_id, "error": msg}

    return _lanzar_trabajo_v2(ctrl, target_id, nombre_mod, 3, _run, en_segundo_plano)


def ejecutar_embedding_v2_ctrl(
    ctrl: Any,
    modelo_id: str | None = None,
    *,
    en_segundo_plano: bool = True,
    directorio_datos: Path | str | None = None,
) -> dict[str, Any]:
    """Ejecuta Embeddings v2 (Hard Negatives + negacion + codigo + contexto largo) y persiste en evaluacion_v2.db."""
    target_id = str(modelo_id or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' del modelo de embeddings.")
    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = f"Embeddings v2 · {mod_def.nombre_legible if mod_def else target_id}"
    datos_dir = _directorio_datos_activo(directorio_datos, ctrl=ctrl)

    def _run() -> dict[str, Any]:
        with adquirir_lock_calibracion(ctrl):
            if _cancelacion_solicitada(ctrl):
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            almacen = AlmacenEvaluacionV2(datos_dir / "evaluacion_v2.db")
            _log_consola(ctrl, f"[{target_id}] Iniciando Embeddings v2...", "V2")
            ctrl._actualizar_progreso_calibracion(
                target_id, nombre_mod, "probando", 1, 3, "Arrancando llama-server --embedding para v2..."
            )
            try:
                if getattr(ctrl, "modelo_activo_id", None) != target_id or not ctrl.cliente.esta_disponible():
                    ctrl.iniciar_motor(target_id)
                hash_hw = _hash_hw_ctrl(ctrl)
                sha_mod = _huella_rapida_modelo(ctrl, target_id)
                ver_motor = _version_motor_actual(almacen, hash_hw, datos_dir)
                ctrl._actualizar_progreso_calibracion(
                    target_id, nombre_mod, "probando", 2, 3, "Evaluando Hard Negatives, negación, código AST y contexto largo..."
                )
                res = evaluar_embeddings_v2(
                    modelo_id=target_id,
                    sha256_modelo=sha_mod,
                    version_motor=ver_motor,
                    hash_hardware=hash_hw,
                    vectorizar=lambda txt: ctrl.cliente.calcular_embedding(txt),
                )
                almacen.guardar_embedding(res)
                _log_consola(
                    ctrl,
                    f"[{target_id}] Embeddings v2 OK · Calidad={res.score_calidad_puro:.1f}% · HN={res.hard_negatives_pct:.1f}%",
                    "V2",
                )
                ctrl._actualizar_progreso_calibracion(
                    target_id,
                    nombre_mod,
                    "ok",
                    3,
                    3,
                    f"Embeddings v2 OK · Calidad={res.score_calidad_puro:.1f}% · HN={res.hard_negatives_pct:.1f}%",
                    precision_pct=float(res.score_calidad_puro),
                )
                if hasattr(ctrl, "_catalogo_cache"):
                    ctrl._catalogo_cache = None
                return {"ok": True, "version_bateria": VERSION_BATERIA_V2, "embedding": res.to_dict()}
            except Exception as exc:
                logger.exception("Error ejecutando Embeddings v2 para '%s': %s", target_id, exc)
                msg = ctrl._traducir_error_modelo(exc) if hasattr(ctrl, "_traducir_error_modelo") else str(exc)
                _log_consola(ctrl, f"[{target_id}] Error en Embeddings v2: {msg}", "ERROR")
                ctrl._actualizar_progreso_calibracion(target_id, nombre_mod, "error", 0, 3, msg, error=msg)
                return {"ok": False, "modelo_id": target_id, "error": msg}

    return _lanzar_trabajo_v2(ctrl, target_id, nombre_mod, 3, _run, en_segundo_plano)


def ejecutar_auto_v2_ctrl(
    ctrl: Any,
    modelo_id: str,
    *,
    modo_ejecucion: str = "escalera_adaptativa",
    incluir_barrido_hw: bool = True,
    perfil_barrido: str = "estandar",
    objetivo_scoring: str = "equilibrado",
    en_segundo_plano: bool = True,
    directorio_datos: Path | str | None = None,
) -> dict[str, Any]:
    """Flujo Auto v2 limpio: Embeddings v2 para embeddings; HW (perfil elegido) + CAM v2 + 16 Tecnicas + 10 Creativas."""
    target_id = str(modelo_id or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' para Auto v2.")
    perfil_hw_norm = str(perfil_barrido or "estandar").strip().lower()
    if perfil_hw_norm not in ("rapido", "estandar", "exhaustivo"):
        perfil_hw_norm = "estandar"
    objetivo_hw_norm = str(objetivo_scoring or "equilibrado").strip().lower()
    run_id_auto = generar_run_id_v2("auto")
    mod_def = CatalogoModelos.obtener_modelo(target_id)
    es_emb = (mod_def is not None and mod_def.categoria == "embedding") or any(
        tok in target_id.lower() for tok in ("embed", "bge-", "minilm")
    )
    if es_emb:
        return ejecutar_embedding_v2_ctrl(
            ctrl, target_id, en_segundo_plano=en_segundo_plano, directorio_datos=directorio_datos
        )
    tipo_no_llama = detectar_tipo_no_llama(target_id)
    if tipo_no_llama:
        raise ValueError(f"El modelo '{target_id}' ({tipo_no_llama}) requiere motor especializado, no Auto v2 de texto.")

    nombre_mod = f"Auto v2 · {mod_def.nombre_legible if mod_def else target_id}"
    total_etapas = 4 if (incluir_barrido_hw and hasattr(ctrl, "ejecutar_barrido_real_modelo")) else 3

    def _fijar_auto_ctx(etapa_idx: int, etapa_nombre: str, *, tolerar_error: bool = False) -> None:
        lock_cal = getattr(ctrl, "_lock_calibracion", None)
        auto_map = getattr(ctrl, "_auto_contexto", None)
        if not isinstance(auto_map, dict):
            return
        payload_ctx = {
            "nombre": nombre_mod,
            "etapa_actual": int(etapa_idx),
            "total_etapas": int(total_etapas),
            "etapa_nombre": etapa_nombre,
            "tolerar_error_subetapa": bool(tolerar_error),
        }
        if lock_cal is not None:
            with lock_cal:
                auto_map[target_id] = payload_ctx
        else:
            auto_map[target_id] = payload_ctx

    def _limpiar_auto_ctx() -> None:
        lock_cal = getattr(ctrl, "_lock_calibracion", None)
        auto_map = getattr(ctrl, "_auto_contexto", None)
        if not isinstance(auto_map, dict):
            return
        if lock_cal is not None:
            with lock_cal:
                auto_map.pop(target_id, None)
        else:
            auto_map.pop(target_id, None)

    def _run() -> dict[str, Any]:
        with adquirir_lock_calibracion(ctrl):
            if _cancelacion_solicitada(ctrl):
                _limpiar_auto_ctx()
                return {"ok": False, "cancelado": True, "modelo_id": target_id}
            resumen: dict[str, Any] = {
                "ok": True,
                "version_bateria": VERSION_BATERIA_V2,
                "modelo_id": target_id,
                "timestamp_utc": datetime.now(UTC).isoformat(),
            }
            _log_consola(ctrl, f"[{target_id}] Iniciando Auto v2 completo (modo={modo_ejecucion})...", "V2")
            etapa_num = 0
            try:
                if incluir_barrido_hw and hasattr(ctrl, "ejecutar_barrido_real_modelo"):
                    etapa_num += 1
                    _fijar_auto_ctx(
                        etapa_num,
                        f"Fase {etapa_num}/{total_etapas} · Barrido HW",
                        tolerar_error=True,
                    )
                    ctrl._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="probando",
                        paso=1,
                        total_pasos=6,
                        paso_texto=f"Fase {etapa_num}/{total_etapas} · Barrido Hardware...",
                    )
                    try:
                        try:
                            resumen["barrido_hw"] = ctrl.ejecutar_barrido_real_modelo(
                                modelo_id=target_id,
                                perfil=perfil_hw_norm,
                                objetivo_scoring=objetivo_hw_norm,
                                en_segundo_plano=False,
                            )
                        except TypeError:
                            resumen["barrido_hw"] = ctrl.ejecutar_barrido_real_modelo(
                                modelo_id=target_id,
                                perfil=perfil_hw_norm,
                                en_segundo_plano=False,
                            )
                    except Exception as exc_hw:
                        logger.warning("Barrido HW falló para '%s'; continuando Auto v2: %s", target_id, exc_hw)
                        _log_consola(
                            ctrl,
                            f"[{target_id}] Barrido HW falló ({exc_hw}); continuando Auto v2 con configuración segura.",
                            "ERROR",
                        )
                        resumen["barrido_hw"] = {"ok": False, "error": str(exc_hw)}
                    if _cancelacion_solicitada(ctrl):
                        _limpiar_auto_ctx()
                        return {"ok": False, "cancelado": True, **resumen}

                etapa_num += 1
                _fijar_auto_ctx(etapa_num, f"Fase {etapa_num}/{total_etapas} · CAM v2")
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=3,
                    paso_texto=f"Fase {etapa_num}/{total_etapas} · Iniciando CAM v2 (3 regímenes)...",
                )
                cam_res = ejecutar_cam_v2_ctrl(
                    ctrl,
                    target_id,
                    en_segundo_plano=False,
                    directorio_datos=directorio_datos,
                    run_id=run_id_auto,
                )
                resumen["cam"] = cam_res
                if not cam_res.get("ok") or _cancelacion_solicitada(ctrl):
                    _limpiar_auto_ctx()
                    err_cam = str(cam_res.get("error") or "Error en CAM v2")
                    _log_consola(
                        ctrl,
                        f"[{target_id}] Auto v2 detenido tras CAM v2 (error={err_cam}).",
                        "ERROR",
                    )
                    ctrl._actualizar_progreso_calibracion(
                        modelo_id=target_id,
                        nombre=nombre_mod,
                        estado="error",
                        paso=etapa_num,
                        total_pasos=total_etapas,
                        paso_texto=f"Error en CAM v2: {err_cam}",
                        error=err_cam,
                    )
                    return {"ok": False, **resumen}

                cam_dict = cam_res.get("cam") if isinstance(cam_res.get("cam"), dict) else None

                etapa_num += 1
                _fijar_auto_ctx(etapa_num, f"Fase {etapa_num}/{total_etapas} · 16 Técnicas v2")
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=len(GENERADORES_TECNICAS_V2),
                    paso_texto=f"Fase {etapa_num}/{total_etapas} · Evaluando 16 especialidades técnicas...",
                )
                resumen["tecnicas"] = ejecutar_especialidades_v2_ctrl(
                    ctrl,
                    target_id,
                    grupo="tecnicas",
                    modo_ejecucion=modo_ejecucion,
                    temperatura=None,
                    en_segundo_plano=False,
                    directorio_datos=directorio_datos,
                    cam_contexto=cam_dict,
                    run_id=run_id_auto,
                )
                if _cancelacion_solicitada(ctrl):
                    _limpiar_auto_ctx()
                    return {"ok": False, "cancelado": True, **resumen}

                etapa_num += 1
                _fijar_auto_ctx(etapa_num, f"Fase {etapa_num}/{total_etapas} · 10 Creativas v2")
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="probando",
                    paso=1,
                    total_pasos=len(GENERADORES_CREATIVAS_V2),
                    paso_texto=f"Fase {etapa_num}/{total_etapas} · Evaluando 10 especialidades creativas...",
                )
                resumen["creativas"] = ejecutar_especialidades_v2_ctrl(
                    ctrl,
                    target_id,
                    grupo="creativas",
                    modo_ejecucion=modo_ejecucion,
                    temperatura=None,
                    en_segundo_plano=False,
                    directorio_datos=directorio_datos,
                    cam_contexto=cam_dict,
                    run_id=run_id_auto,
                )
                resumen["ok"] = bool(resumen["tecnicas"].get("ok") or resumen["creativas"].get("ok"))
                if hasattr(ctrl, "_catalogo_cache"):
                    ctrl._catalogo_cache = None
                _limpiar_auto_ctx()
                media_tec = resumen["tecnicas"].get("score_fiable_medio")
                ctrl._actualizar_progreso_calibracion(
                    modelo_id=target_id,
                    nombre=nombre_mod,
                    estado="ok" if resumen["ok"] else "error",
                    paso=total_etapas,
                    total_pasos=total_etapas,
                    paso_texto=(
                        f"Auto v2 completado · Técnicas {media_tec:.1f}%"
                        if (resumen["ok"] and isinstance(media_tec, (int, float)))
                        else ("Auto v2 completado" if resumen["ok"] else "Auto v2 finalizado con errores")
                    ),
                    precision_pct=float(media_tec) if isinstance(media_tec, (int, float)) else None,
                    error=None if resumen["ok"] else str(resumen["tecnicas"].get("error") or "Error en Auto v2"),
                )
                _log_consola(
                    ctrl,
                    f"[{target_id}] Auto v2 finalizado (ok={resumen['ok']}).",
                    "V2" if resumen["ok"] else "ERROR",
                )
                return resumen
            except Exception as exc_auto:
                _limpiar_auto_ctx()
                logger.exception("Error inesperado en Auto v2 para '%s': %s", target_id, exc_auto)
                msg = (
                    ctrl._traducir_error_modelo(exc_auto)
                    if hasattr(ctrl, "_traducir_error_modelo")
                    else str(exc_auto)
                )
                _log_consola(ctrl, f"[{target_id}] Error en Auto v2: {msg}", "ERROR")
                ctrl._actualizar_progreso_calibracion(target_id, nombre_mod, "error", 0, total_etapas, msg, error=msg)
                return {"ok": False, "error": msg, **resumen}

    if en_segundo_plano:
        _fijar_auto_ctx(
            1,
            f"Fase 1/{total_etapas} · {'Barrido HW' if total_etapas == 4 else 'CAM v2'}",
            tolerar_error=(total_etapas == 4),
        )
    return _lanzar_trabajo_v2(ctrl, target_id, nombre_mod, total_etapas, _run, en_segundo_plano)
