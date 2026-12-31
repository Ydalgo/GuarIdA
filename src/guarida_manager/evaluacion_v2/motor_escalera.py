# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Ejecutor adaptativo en escalera L1->L10 con soporte pass^k y corte temprano honesto."""

from __future__ import annotations

import statistics
import time
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import (
    CasoV2,
    ResultadoCasoV2,
    ResultadoEspecialidadV2,
    calcular_metricas_escalera_v2,
)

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
        seeds_base: Optional[list[int]] = None,
        config_hw: Optional[dict[str, Any]] = None,
        cancel_fn: Optional[Callable[[], bool]] = None,
    ) -> ResultadoEspecialidadV2:
        es_cert = str(modo_ejecucion).strip().lower() == "certificacion_completa"
        modo_norm = "certificacion_completa" if es_cert else "escalera_adaptativa"
        seeds = list(seeds_base) if seeds_base else ([101, 202, 303] if es_cert else [101, 202])

        resultados_por_nivel: dict[int, list[ResultadoCasoV2]] = {}
        tok_s_vals: list[float] = []
        ttft_vals: list[float] = []
        vram_max = 0.0
        fallos_seguidos = 0

        for nivel in range(1, 11):
            if cancel_fn and cancel_fn():
                break
            runs_nivel: list[ResultadoCasoV2] = []
            for s in seeds:
                if cancel_fn and cancel_fn():
                    break
                caso = generador_caso(nivel, int(s) + (nivel * 1009))
                t0 = time.perf_counter()
                salida_raw = invocar_motor(caso.mensajes, caso.max_tokens, float(temperatura), caso.activos)
                dt_s = max(1e-4, time.perf_counter() - t0)

                if isinstance(salida_raw, dict):
                    contenido = salida_raw.get("contenido", salida_raw.get("texto", ""))
                    tok_s = float(salida_raw.get("tok_s") or 0.0)
                    ttft_ms = float(salida_raw.get("ttft_ms") or (dt_s * 1000.0))
                    vram_mb = float(salida_raw.get("vram_pico_mb") or 0.0)
                    ram_mb = float(salida_raw.get("ram_pico_mb") or 0.0)
                else:
                    contenido = salida_raw
                    tok_s = 0.0
                    ttft_ms = dt_s * 1000.0
                    vram_mb = 0.0
                    ram_mb = 0.0

                res_caso = caso.verificador(contenido)
                res_caso.latencia_s = round(dt_s, 4)
                res_caso.tok_s = round(tok_s, 2)
                res_caso.ttft_ms = round(ttft_ms, 1)
                res_caso.vram_pico_mb = round(vram_mb, 1)
                res_caso.ram_pico_mb = round(ram_mb, 1)
                runs_nivel.append(res_caso)

                if tok_s > 0:
                    tok_s_vals.append(tok_s)
                if ttft_ms > 0:
                    ttft_vals.append(ttft_ms)
                vram_max = max(vram_max, vram_mb)

            if not runs_nivel:
                break
            resultados_por_nivel[nivel] = runs_nivel
            media_lvl = sum(r.score_bruto for r in runs_nivel) / len(runs_nivel)
            if media_lvl < self.umbral_corte_nivel:
                fallos_seguidos += 1
            else:
                fallos_seguidos = 0

            if not es_cert and fallos_seguidos >= self.fallos_consecutivos_corte:
                break

        agregado = calcular_metricas_escalera_v2(
            resultados_por_nivel,
            umbral_aprobado_nivel=self.umbral_aprobado_nivel,
        )
        tok_med = round(statistics.median(tok_s_vals), 2) if tok_s_vals else 0.0
        ttft_ord = sorted(ttft_vals)
        ttft_p95 = round(ttft_ord[min(len(ttft_ord) - 1, int(len(ttft_ord) * 0.95))], 1) if ttft_ord else 0.0

        valido = bool(
            str(version_motor or "").strip()
            and str(hash_hardware or "").strip()
            and len(seeds) >= 2
            and agregado["casos_ejecutados"] >= len(seeds)
        )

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
            seeds_usadas=seeds,
            desglose_niveles=agregado["desglose_niveles"],
            tok_s_mediana=tok_med,
            ttft_p95_ms=ttft_p95,
            vram_pico_mb=round(vram_max, 1),
            config_hw=dict(config_hw or {}),
            es_valido_ranking=valido,
        )
