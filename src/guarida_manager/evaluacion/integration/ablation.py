# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Pruebas de ablacion para medir el aporte real de cada componente del pipeline RAG (ADR-031)."""

from __future__ import annotations

from typing import Any, Callable, Optional

from guarida_manager.evaluacion.datasets.ground_truth import (
    CasoGroundTruth,
    cargar_banco_ground_truth,
    evaluar_respuesta_ground_truth,
)
from guarida_manager.evaluacion.integration.embedding_matrix import calcular_score_etapas_rag


# Callback: (variante_id, caso) -> {"respuesta": str, "archivos": list[str], "recuperacion_pct": float, "relevancia_pct": float}
EjecutarVarianteFn = Callable[[str, CasoGroundTruth], dict[str, Any]]

VARIANTES_ABLACION_DEFECTO: tuple[str, ...] = (
    "rag_completo",
    "sin_reranking",
    "sin_prompt_especializado",
    "sin_verificacion",
    "sin_rag",
)


def ejecutar_prueba_ablacion(
    ejecutar_variante_fn: EjecutarVarianteFn,
    variantes: tuple[str, ...] = VARIANTES_ABLACION_DEFECTO,
    casos: Optional[list[CasoGroundTruth]] = None,
    split: str = "TEST",
    modalidad: str = "STANDARD",
) -> dict[str, Any]:
    """Mide cuanto empeora el sistema al desactivar cada componente respecto a 'rag_completo'."""
    casos_eval = list(
        casos if casos is not None else cargar_banco_ground_truth(split=split, modalidad=modalidad)
    )
    resultados: list[dict[str, Any]] = []
    score_base: Optional[float] = None

    for var_id in variantes:
        rec_list: list[float] = []
        rel_list: list[float] = []
        ex_list: list[float] = []
        fid_list: list[float] = []
        raz_list: list[float] = []
        inc_list: list[float] = []
        errores = 0

        for caso in casos_eval:
            out = ejecutar_variante_fn(var_id, caso) or {}
            archivos = [str(a) for a in (out.get("archivos") or [])]
            ev = evaluar_respuesta_ground_truth(
                caso=caso,
                respuesta_modelo=str(out.get("respuesta") or ""),
                fuentes_usadas=archivos if var_id != "sin_rag" else [],
            )
            rec_list.append(float(out.get("recuperacion_pct", 0.0 if var_id == "sin_rag" else 100.0)))
            rel_list.append(float(out.get("relevancia_pct", 0.0 if var_id == "sin_rag" else 100.0)))
            ex_list.append(float(ev["exactitud_pct"]))
            fid_list.append(float(ev["fidelidad_fuentes_pct"]))
            raz_list.append(float(ev["razonamiento_pct"]))
            inc_list.append(float(ev["incertidumbre_pct"]))
            errores += len(ev["errores_criticos_detectados"])

        n = max(1, len(casos_eval))
        metricas = {
            "recuperacion_pct": round(sum(rec_list) / n, 1),
            "relevancia_ctx_pct": round(sum(rel_list) / n, 1),
            "exactitud_pct": round(sum(ex_list) / n, 1),
            "fidelidad_fuentes_pct": round(sum(fid_list) / n, 1),
            "razonamiento_pct": round(sum(raz_list) / n, 1),
            "incertidumbre_pct": round(sum(inc_list) / n, 1),
        }
        score, apto = calcular_score_etapas_rag(metricas, errores)
        if score_base is None:
            score_base = score
        delta = round(score - (score_base or 0.0), 1)
        resultados.append({
            "configuracion": var_id,
            "score": score,
            "delta_vs_base": delta,
            "apto_produccion": apto,
            "errores_criticos_total": errores,
        })

    return {
        "base": resultados[0] if resultados else None,
        "ablacion": resultados,
        "total_casos": len(casos_eval),
    }
