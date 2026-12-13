# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Benchmark BCA-Worker (Etapa 5): ahorro de tokens/tiempo y fiabilidad de capacidades."""

from __future__ import annotations

from typing import Any

from guarida_manager.worker.queue_store import WorkerQueueStore


def evaluar_bca_worker(
    store: WorkerQueueStore,
    *,
    tokens_por_tarea_llm: int = 1200,
    ms_por_llamada_llm: float = 2500.0,
) -> dict[str, Any]:
    """Calcula el ahorro real de inteligencia y la fiabilidad historica por capacidad."""
    metricas = store.obtener_metricas()
    capacidades = store.listar_capacidades()

    total = int(metricas.get("total_tasks") or 0)
    por_modo = metricas.get("by_execution_mode") or {}
    cached = int(por_modo.get("cached") or 0)
    deterministic = int(por_modo.get("deterministic") or 0)
    slm = int(por_modo.get("slm") or 0)
    escalated = int(por_modo.get("escalated") or 0)

    resueltas_localmente = cached + deterministic + slm
    # El SLM consume ~20% de tokens frente a un modelo principal; cached y deterministic consumen 0
    ahorro_tokens = (cached + deterministic) * tokens_por_tarea_llm + int(
        slm * tokens_por_tarea_llm * 0.8
    )

    fiabilidad: dict[str, float] = {}
    tiempo_real_ms = 0.0
    for cap in capacidades:
        ok_cnt = int(cap.get("success_count") or 0)
        fail_cnt = int(cap.get("failure_count") or 0)
        tot_cap = ok_cnt + fail_cnt
        if tot_cap > 0:
            fiabilidad[cap["capability_id"]] = round(ok_cnt / tot_cap, 4)
            tiempo_real_ms += tot_cap * float(cap.get("avg_duration_ms") or 0.0)

    tiempo_llm_estimado_ms = resueltas_localmente * ms_por_llamada_llm
    ahorro_tiempo_ms = max(0.0, round(tiempo_llm_estimado_ms - tiempo_real_ms, 2))

    return {
        "total_tareas": total,
        "reparto": {
            "cached": cached,
            "deterministic": deterministic,
            "slm": slm,
            "escalated": escalated,
        },
        "tasa_ahorro_llm": round(resueltas_localmente / total, 4) if total > 0 else 0.0,
        "ahorro_tokens_estimado": ahorro_tokens,
        "ahorro_tiempo_ms": ahorro_tiempo_ms,
        "fiabilidad_capacidades": fiabilidad,
    }
