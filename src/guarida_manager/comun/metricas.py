# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Calculos puros y seguros de metricas, niveles y pilares globales de modelos."""

from __future__ import annotations

from typing import Any, Iterable, Optional

from guarida_manager.comun.serializacion import a_float_o_none

# Constantes canonicas de temperatura (unica fuente de verdad; facil ajuste futuro)
# - CAM (curva de temperatura y perfiles): 0 perdidas en los 27 modelos calibrados.
TEMPERATURAS_CAM_DEFECTO: tuple[float, ...] = (0.1, 0.2, 0.4, 0.7, 1.0)
# - 26 Especialidades (16 tecnicas + 10 creativas): escala unica conservadora (incluye 0.0 greedy).
TEMPERATURAS_ESPECIALIDADES_DEFECTO: tuple[float, ...] = (0.0, 0.1, 0.2, 0.4, 0.7, 1.0)

# Plan de temperaturas para el test especifico de las 10 especialidades creativas/humanas
TEMPERATURAS_CREATIVAS_QUICK: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO
TEMPERATURAS_CREATIVAS_STANDARD: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO
TEMPERATURAS_CREATIVAS_DEEP: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO

# Plan de temperaturas para Auto completo (16 tecnicas + 10 creativas/humanas = 26 a la vez)
TEMPERATURAS_AUTO_QUICK: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO
TEMPERATURAS_AUTO_STANDARD: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO
TEMPERATURAS_AUTO_DEEP: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO

# Alias de compatibilidad (por defecto apuntan a las constantes canonicas)
TEMPERATURAS_QUICK: tuple[float, ...] = TEMPERATURAS_AUTO_QUICK
TEMPERATURAS_STANDARD: tuple[float, ...] = TEMPERATURAS_AUTO_STANDARD
TEMPERATURAS_DEEP: tuple[float, ...] = TEMPERATURAS_AUTO_DEEP
TEMPERATURAS_BARRIDO_DEFECTO: tuple[float, ...] = TEMPERATURAS_ESPECIALIDADES_DEFECTO


def promedio_disponible(valores: Iterable[Any], decimales: int = 1) -> Optional[float]:
    """Promedia unicamente los valores numericos validos; ignora None e invalidos."""
    nums = [n for v in valores if (n := a_float_o_none(v)) is not None]
    if not nums:
        return None
    return round(sum(nums) / len(nums), decimales)


def resolver_nivel_evaluacion(nivel: Optional[str], modo: str = "auto") -> dict[str, Any]:
    """Unifica la configuracion de los niveles 'quick', 'standard' y 'deep'.

    `modo="auto"` (defecto): barrido completo para las 26 especialidades (16 + 10).
    `modo="creativas"`: barrido especifico para el test de las 10 pruebas creativas/humanas.
    """
    norm = str(nivel or "quick").strip().lower()
    es_creativas = str(modo or "auto").strip().lower() in ("creativas", "creativo", "creative")
    if norm in ("deep", "profundo", "profunda", "exhaustivo"):
        temps = TEMPERATURAS_CREATIVAS_DEEP if es_creativas else TEMPERATURAS_AUTO_DEEP
        return {
            "nivel": "deep",
            "reps": 5,
            "capa_especialidades": "deep",
            "temperaturas": list(temps),
        }
    if norm in ("standard", "estandar"):
        temps = TEMPERATURAS_CREATIVAS_STANDARD if es_creativas else TEMPERATURAS_AUTO_STANDARD
        return {
            "nivel": "standard",
            "reps": 2,
            "capa_especialidades": "standard",
            "temperaturas": list(temps),
        }
    temps = TEMPERATURAS_CREATIVAS_QUICK if es_creativas else TEMPERATURAS_AUTO_QUICK
    return {
        "nivel": "quick",
        "reps": 1,
        "capa_especialidades": "quick",
        "temperaturas": list(temps),
    }


def calcular_viabilidad_operativa(
    tok_s: Any,
    ttft_ms: Any = None,
) -> Optional[float]:
    """Calcula viabilidad operativa (0-100) combinando velocidad (tok/s) y espera inicial (TTFT)."""
    tok_val = a_float_o_none(tok_s)
    if tok_val is None or tok_val <= 0:
        return None
    vel_sc = 100.0 * (tok_val / (tok_val + 15.0))
    ttft_val = a_float_o_none(ttft_ms)
    if ttft_val is not None and ttft_val > 0:
        lat_sc = 100.0 * (400.0 / (400.0 + max(1.0, ttft_val)))
    else:
        lat_sc = vel_sc
    return round((0.70 * vel_sc) + (0.30 * lat_sc), 1)


def calcular_pilares_globales(
    desglose_precision: Optional[dict[str, Any]],
    especialidades_scores: Optional[dict[str, Any]],
    tok_s_medido: Any = None,
) -> dict[str, Optional[float]]:
    """Calcula los 3 pilares globales y el score ponderado sin depender de un solo rol."""
    d_opt = desglose_precision if isinstance(desglose_precision, dict) else {}
    esp = especialidades_scores if isinstance(especialidades_scores, dict) else {}

    p_fiab = promedio_disponible([
        d_opt.get("factual_pct"),
        esp.get("obediencia_prompt"),
        esp.get("abstencion_incertidumbre"),
        esp.get("rag_citas"),
    ])
    p_estr = promedio_disponible([
        d_opt.get("json_pct"),
        esp.get("orquestador"),
        esp.get("validador_decisiones"),
        esp.get("tool_calling_json"),
    ])
    ttft_ref = d_opt.get("ttft_p95_ms") or d_opt.get("ttft_p50_ms")
    p_viab = calcular_viabilidad_operativa(tok_s_medido, ttft_ref)

    pesos: list[tuple[float, float]] = []
    if p_fiab is not None:
        pesos.append((0.40, p_fiab))
    if p_estr is not None:
        pesos.append((0.35, p_estr))
    if p_viab is not None:
        pesos.append((0.25, p_viab))

    score_3p = (
        round(sum(w * v for w, v in pesos) / sum(w for w, _ in pesos), 1)
        if pesos
        else None
    )
    return {
        "fiabilidad_obediencia": p_fiab,
        "estructura_decision": p_estr,
        "viabilidad_operativa": p_viab,
        "score_3pilares": score_3p,
    }
