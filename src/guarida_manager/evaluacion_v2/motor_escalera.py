# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Ejecutor adaptativo en escalera L1->L10 con soporte pass^k y corte temprano honesto."""

from __future__ import annotations

import logging
import random
import statistics
import time
import uuid
from collections.abc import Callable
from typing import Any

from guarida_manager.evaluacion_v2.contrato import (
    ESTADO_EVAL_CERTIFICADO,
    ESTADO_EVAL_CRIBADO,
    ESTADO_EVAL_PARCIAL_CANCELADO,
    ESTADO_EVAL_PARCIAL_ERROR,
    CasoV2,
    ResultadoCasoV2,
    ResultadoEspecialidadV2,
    calcular_metricas_escalera_v2,
)

logger = logging.getLogger("guarida.evaluacion_v2.escalera")


def generar_run_id_v2(prefijo: str = "v2") -> str:
    """Genera un identificador trazable unico por ejecucion de evaluacion v2."""
    return f"{prefijo}_{uuid.uuid4().hex[:12]}"


def generar_semillas_rotatorias(k: int, *, fijas: bool = False) -> list[int]:
    """Devuelve semillas fijas (regresion) o rotatorias sin colision (evaluacion real)."""
    n = max(2, int(k))
    if fijas:
        base = [101, 202, 303, 404, 505]
        return base[:n]
    rng = random.SystemRandom()
    return sorted(rng.sample(range(1000, 99000), n))


def _clasificar_error_inferencia_caso(exc: Exception) -> str | None:
    """Distingue límites propios del caso/modelo (contexto o timeout) de caídas fatales del servidor."""
    low = str(exc or "").lower()
    if any(
        tok in low
        for tok in (
            "exceed_context_size",
            "context size",
            "exceeds the available context",
            "prompt is too long",
            "n_ctx",
        )
    ):
        return "contexto_excedido"
    if isinstance(exc, TimeoutError) or any(
        tok in low for tok in ("tiempo de espera agotado", "timed out", "timeout")
    ):
        return "timeout_inferencia"
    return None


# Callback de invocacion real del motor: (mensajes, max_tokens, temperatura, activos) -> dict|str
InvocarMotorV2Fn = Callable[[list[dict[str, Any]], int, float, dict[str, Any]], Any]
GenerarCasoNivelFn = Callable[[int, int], CasoV2]  # (nivel 1..10, seed) -> CasoV2


class EjecutorEscaleraV2:
    """Ejecuta pruebas L1->L10 con k semillas, corte temprano honesto y trazabilidad completa."""

    def __init__(
        self,
        *,
        umbral_corte_nivel: float = 30.0,
        fallos_consecutivos_corte: int = 2,
        umbral_aprobado_nivel: float = 80.0,
    ) -> None:
        self.umbral_corte_nivel = float(umbral_corte_nivel)
        self.fallos_consecutivos_corte = max(1, int(fallos_consecutivos_corte))
        self.umbral_aprobado_nivel = float(umbral_aprobado_nivel)

    def ejecutar_especialidad(
        self,
        *,
        modelo_id: str,
        sha256_modelo: str,
        version_motor: str,
        hash_hardware: str,
        especialidad: str,
        modalidad: str,
        pipeline_tag_hf: str,
        clase_verificador: str,
        generador_caso: GenerarCasoNivelFn,
        invocar_motor: InvocarMotorV2Fn,
        temperatura: float = 0.0,
        modo_ejecucion: str = "escalera_adaptativa",
        seeds_base: list[int] | None = None,
        config_hw: dict[str, Any] | None = None,
        cancel_fn: Callable[[], bool] | None = None,
        progreso_cb: Callable[[int, int, str], None] | None = None,
        run_id: str = "",
        semillas_rotatorias: bool = False,
    ) -> ResultadoEspecialidadV2:
        es_cert = str(modo_ejecucion).strip().lower() == "certificacion_completa"
        modo_norm = "certificacion_completa" if es_cert else "escalera_adaptativa"
        k_obj = 3 if es_cert else 2
        if seeds_base:
            seeds = [int(s) for s in seeds_base]
        else:
            seeds = generar_semillas_rotatorias(k_obj, fijas=not semillas_rotatorias)
        run_id_ef = str(run_id or "").strip() or generar_run_id_v2("esp")

        resultados_por_nivel: dict[int, list[ResultadoCasoV2]] = {}
        seeds_ejecutadas: list[int] = []
        tok_s_vals: list[float] = []
        ttft_reales_vals: list[float] = []
        lat_total_vals: list[float] = []
        vram_max = 0.0
        ram_max = 0.0
        fallos_seguidos = 0
        cancelado = False
        corte_temprano_aplicado = False
        contexto_efectivo_max: int | None = None
        mide_ctx_efectivo = especialidad in ("mucho_contexto", "continuidad_desborde_ctx")

        for nivel in range(1, 11):
            if cancel_fn and cancel_fn():
                cancelado = True
                break
            if progreso_cb is not None:
                progreso_cb(nivel, 10, f"L{nivel}/10 (k={len(seeds)}) evaluando...")
            runs_nivel: list[ResultadoCasoV2] = []
            tokens_nivel_est: list[int] = []
            for s in seeds:
                if cancel_fn and cancel_fn():
                    cancelado = True
                    break
                caso = generador_caso(nivel, int(s) + (nivel * 1009))
                if mide_ctx_efectivo:
                    chars_prompt = sum(len(str(m.get("content") or "")) for m in caso.mensajes)
                    tokens_nivel_est.append(max(1, chars_prompt // 4))
                t0 = time.perf_counter()
                try:
                    salida_raw = invocar_motor(caso.mensajes, caso.max_tokens, float(temperatura), caso.activos)
                except Exception as exc_inf:
                    tipo_err = _clasificar_error_inferencia_caso(exc_inf)
                    if tipo_err is None:
                        raise
                    dt_s = max(1e-4, time.perf_counter() - t0)
                    logger.warning(
                        "Fallo controlado (%s) en %s L%d seed=%s para %s: %s",
                        tipo_err,
                        especialidad,
                        nivel,
                        s,
                        modelo_id,
                        exc_inf,
                    )
                    res_caso = ResultadoCasoV2(
                        ok=False,
                        score_bruto=0.0,
                        fallos_criticos=[tipo_err],
                        latencia_s=round(dt_s, 4),
                        ttft_ms=0.0,
                        traza={"error": str(exc_inf)[:240]},
                    )
                    runs_nivel.append(res_caso)
                    lat_total_vals.append(dt_s * 1000.0)
                    if int(s) not in seeds_ejecutadas:
                        seeds_ejecutadas.append(int(s))
                    continue
                dt_s = max(1e-4, time.perf_counter() - t0)
                dt_ms = dt_s * 1000.0
                lat_total_vals.append(dt_ms)

                if isinstance(salida_raw, dict):
                    contenido = salida_raw.get("contenido", salida_raw.get("texto", ""))
                    tok_s = float(salida_raw.get("tok_s") or 0.0)
                    ttft_real_flag = bool(salida_raw.get("ttft_es_real", False))
                    ttft_raw = salida_raw.get("ttft_real_ms")
                    if ttft_raw is not None and float(ttft_raw) > 0:
                        ttft_ms = float(ttft_raw)
                        ttft_real_flag = True
                    elif ttft_real_flag and float(salida_raw.get("ttft_ms") or 0.0) > 0:
                        ttft_ms = float(salida_raw["ttft_ms"])
                    else:
                        ttft_ms = 0.0
                        ttft_real_flag = False
                    vram_mb = float(salida_raw.get("vram_pico_mb") or 0.0)
                    ram_mb = float(salida_raw.get("ram_pico_mb") or 0.0)
                else:
                    contenido = salida_raw
                    tok_s = 0.0
                    ttft_ms = 0.0
                    ttft_real_flag = False
                    vram_mb = 0.0
                    ram_mb = 0.0

                try:
                    res_caso = caso.verificador(contenido)
                except Exception as exc_ver:
                    logger.warning(
                        "Error en verificador de %s L%d para %s: %s",
                        especialidad,
                        nivel,
                        modelo_id,
                        exc_ver,
                    )
                    res_caso = ResultadoCasoV2(
                        ok=False,
                        score_bruto=0.0,
                        error_formato=True,
                        traza={"error_verificador": str(exc_ver)[:240]},
                    )
                res_caso.latencia_s = round(dt_s, 4)
                res_caso.tok_s = round(tok_s, 2)
                res_caso.ttft_ms = round(ttft_ms, 1)
                res_caso.vram_pico_mb = round(vram_mb, 1)
                res_caso.ram_pico_mb = round(ram_mb, 1)
                if (not res_caso.ok) or res_caso.error_formato or res_caso.fallos_criticos:
                    if not isinstance(res_caso.traza, dict):
                        res_caso.traza = {}
                    res_caso.traza.setdefault("respuesta_muestra", str(contenido or "").strip()[:160])
                runs_nivel.append(res_caso)
                if int(s) not in seeds_ejecutadas:
                    seeds_ejecutadas.append(int(s))

                if tok_s > 0:
                    tok_s_vals.append(tok_s)
                if ttft_real_flag and ttft_ms > 0:
                    ttft_reales_vals.append(ttft_ms)
                vram_max = max(vram_max, vram_mb)
                ram_max = max(ram_max, ram_mb)

            if cancelado or len(runs_nivel) < len(seeds):
                cancelado = True
                break
            resultados_por_nivel[nivel] = runs_nivel
            media_lvl = sum(r.score_bruto for r in runs_nivel) / len(runs_nivel)
            ok_lvl = sum(1 for r in runs_nivel if r.ok)
            pass_lvl = (
                min(r.score_bruto for r in runs_nivel) >= self.umbral_aprobado_nivel
                and all(not r.fallos_criticos for r in runs_nivel)
            )
            if mide_ctx_efectivo and pass_lvl and tokens_nivel_est:
                est_lvl = max(tokens_nivel_est)
                contexto_efectivo_max = max(contexto_efectivo_max or 0, est_lvl)

            tok_lvl = [r.tok_s for r in runs_nivel if r.tok_s > 0]
            vel_txt = f", {statistics.median(tok_lvl):.1f} tok/s" if tok_lvl else ""
            if media_lvl < self.umbral_corte_nivel:
                fallos_seguidos += 1
            else:
                fallos_seguidos = 0

            corte_temprano = (not es_cert) and (fallos_seguidos >= self.fallos_consecutivos_corte)
            if corte_temprano:
                corte_temprano_aplicado = True
            if progreso_cb is not None:
                suf_corte = f" · corte temprano ({fallos_seguidos} fallos seguidos)" if corte_temprano else ""
                progreso_cb(
                    nivel,
                    10,
                    f"L{nivel}/10 → {media_lvl:.0f}% ({ok_lvl}/{len(runs_nivel)} OK{vel_txt}){suf_corte}",
                )

            if corte_temprano:
                break

        agregado = calcular_metricas_escalera_v2(
            resultados_por_nivel,
            umbral_aprobado_nivel=self.umbral_aprobado_nivel,
        )
        tok_med = round(statistics.median(tok_s_vals), 2) if tok_s_vals else 0.0
        ttft_es_real = bool(ttft_reales_vals)
        ttft_ord = sorted(ttft_reales_vals)
        ttft_p95 = round(ttft_ord[min(len(ttft_ord) - 1, int(len(ttft_ord) * 0.95))], 1) if ttft_ord else 0.0
        lat_ord = sorted(lat_total_vals)
        lat_p95 = round(lat_ord[min(len(lat_ord) - 1, int(len(lat_ord) * 0.95))], 1) if lat_ord else 0.0

        cobertura = int(agregado["cobertura_niveles"])
        metadatos_ok = bool(
            str(version_motor or "").strip()
            and str(hash_hardware or "").strip()
            and len(seeds_ejecutadas) >= 2
        )
        if cancelado:
            estado_eval = ESTADO_EVAL_PARCIAL_CANCELADO
            valido = False
        elif es_cert:
            cert_completa = cobertura == 10 and agregado["casos_ejecutados"] == (10 * len(seeds)) and len(seeds) >= 3
            estado_eval = ESTADO_EVAL_CERTIFICADO if cert_completa else ESTADO_EVAL_PARCIAL_ERROR
            valido = metadatos_ok and cert_completa
        else:
            cribado_ok = (cobertura == 10) or (corte_temprano_aplicado and cobertura >= 2)
            estado_eval = ESTADO_EVAL_CRIBADO if cribado_ok else ESTADO_EVAL_PARCIAL_ERROR
            valido = metadatos_ok and cribado_ok

        return ResultadoEspecialidadV2(
            modelo_id=modelo_id,
            sha256_modelo=str(sha256_modelo or ""),
            version_motor=str(version_motor or ""),
            hash_hardware=str(hash_hardware or ""),
            especialidad=especialidad,
            modalidad=modalidad,
            pipeline_tag_hf=pipeline_tag_hf,
            clase_verificador=clase_verificador,
            modo_ejecucion=modo_norm,
            temperatura=float(temperatura),
            nivel_techo=agregado["nivel_techo"],
            score_bruto=agregado["score_bruto"],
            estabilidad_pass_k=agregado["estabilidad_pass_k"],
            score_fiable=agregado["score_fiable"],
            tasa_fallos_criticos=agregado["tasa_fallos_criticos"],
            casos_ejecutados=agregado["casos_ejecutados"],
            casos_ok=agregado["casos_ok"],
            seeds_usadas=list(seeds_ejecutadas),
            desglose_niveles=agregado["desglose_niveles"],
            tok_s_mediana=tok_med,
            ttft_p95_ms=ttft_p95,
            vram_pico_mb=round(vram_max, 1),
            ram_pico_mb=round(ram_max, 1),
            latencia_total_p95_ms=lat_p95,
            ttft_es_real=ttft_es_real,
            run_id=run_id_ef,
            estado_evaluacion=estado_eval,
            cobertura_niveles=cobertura,
            contexto_efectivo_tokens=contexto_efectivo_max,
            config_hw=dict(config_hw or {}),
            es_valido_ranking=valido,
        )
