# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Matriz de combinaciones Embedding x Generativo (Bateria B2, ADR-031)."""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from guarida_manager.evaluacion.datasets.ground_truth import (
    CasoGroundTruth,
    cargar_banco_ground_truth,
    evaluar_respuesta_ground_truth,
)


# Callback de recuperacion: (embedding_id, caso) -> {"archivos": [...], "contexto": str, "relevancia_pct": float}
RecuperarFn = Callable[[str, CasoGroundTruth], dict[str, Any]]
# Callback generativo: (generativo_id, contexto, pregunta, caso) -> str
GenerarFn = Callable[[str, str, str, CasoGroundTruth], str]


PESOS_PIPELINE_RAG: dict[str, float] = {
    "recuperacion_pct": 0.25,
    "relevancia_ctx_pct": 0.15,
    "exactitud_pct": 0.25,
    "fidelidad_fuentes_pct": 0.15,
    "razonamiento_pct": 0.10,
    "incertidumbre_pct": 0.10,
}


def calcular_score_etapas_rag(metricas: dict[str, float], errores_criticos_total: int = 0) -> tuple[float, bool]:
    """Calcula puntuacion ponderada por etapas y valida umbrales criticos (sin compensar alucinaciones)."""
    score = sum(
        float(metricas.get(k, 0.0)) * peso
        for k, peso in PESOS_PIPELINE_RAG.items()
    )
    apto = (
        errores_criticos_total == 0
        and float(metricas.get("fidelidad_fuentes_pct", 0.0)) >= 50.0
        and float(metricas.get("incertidumbre_pct", 0.0)) >= 50.0
    )
    if not apto:
        score = min(score, 49.9)
    return round(score, 1), apto


def evaluar_matriz_combinaciones(
    embeddings_ids: list[str],
    generativos_ids: list[str],
    recuperar_fn: RecuperarFn,
    generar_fn: GenerarFn,
    casos: Optional[list[CasoGroundTruth]] = None,
    split: str = "TEST",
    modalidad: str = "STANDARD",
) -> dict[str, Any]:
    """Evalua todas las parejas (embedding_id, generativo_id) sobre el pipeline RAG Ground-Truth."""
    casos_eval = list(
        casos if casos is not None else cargar_banco_ground_truth(split=split, modalidad=modalidad)
    )
    if not casos_eval or not embeddings_ids or not generativos_ids:
        return {
            "matriz": [],
            "mejor_combinacion": None,
            "total_combinaciones": 0,
            "total_casos": len(casos_eval),
        }

    matriz: list[dict[str, Any]] = []
    for emb_id in embeddings_ids:
        for gen_id in generativos_ids:
            t0 = time.perf_counter()
            rec_scores: list[float] = []
            rel_scores: list[float] = []
            ex_scores: list[float] = []
            fid_scores: list[float] = []
            raz_scores: list[float] = []
            inc_scores: list[float] = []
            errores_criticos_total = 0
            detalles_casos: list[dict[str, Any]] = []

            for caso in casos_eval:
                rec = recuperar_fn(emb_id, caso) or {}
                archivos_rec = [str(a) for a in (rec.get("archivos") or [])]
                contexto = str(rec.get("contexto") or "")
                evidencias_esp = {e.lower() for e in caso.evidencias}
                usadas_low = {a.replace("\\", "/").rsplit("/", 1)[-1].lower() for a in archivos_rec}
                rec_pct = (
                    round((len(evidencias_esp & usadas_low) / max(1, len(evidencias_esp))) * 100.0, 1)
                    if evidencias_esp
                    else 100.0
                )
                rel_pct = float(rec.get("relevancia_pct", rec_pct))

                respuesta = generar_fn(gen_id, contexto, caso.pregunta, caso)
                ev = evaluar_respuesta_ground_truth(
                    caso=caso,
                    respuesta_modelo=respuesta,
                    fuentes_usadas=archivos_rec,
                )

                rec_scores.append(rec_pct)
                rel_scores.append(rel_pct)
                ex_scores.append(float(ev["exactitud_pct"]))
                fid_scores.append(float(ev["fidelidad_fuentes_pct"]))
                raz_scores.append(float(ev["razonamiento_pct"]))
                inc_scores.append(float(ev["incertidumbre_pct"]))
                errores_criticos_total += len(ev["errores_criticos_detectados"])
                detalles_casos.append(ev)

            n = max(1, len(casos_eval))
            prom = {
                "recuperacion_pct": round(sum(rec_scores) / n, 1),
                "relevancia_ctx_pct": round(sum(rel_scores) / n, 1),
                "exactitud_pct": round(sum(ex_scores) / n, 1),
                "fidelidad_fuentes_pct": round(sum(fid_scores) / n, 1),
                "razonamiento_pct": round(sum(raz_scores) / n, 1),
                "incertidumbre_pct": round(sum(inc_scores) / n, 1),
            }
            score_global, apto = calcular_score_etapas_rag(prom, errores_criticos_total)
            matriz.append({
                "embedding_id": emb_id,
                "generativo_id": gen_id,
                "score_combinacion": score_global,
                "apto_produccion": apto,
                "errores_criticos_total": errores_criticos_total,
                "latencia_total_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "metricas_etapas": prom,
                "casos": detalles_casos,
            })

    matriz.sort(
        key=lambda r: (1 if r["apto_produccion"] else 0, r["score_combinacion"]),
        reverse=True,
    )
    return {
        "matriz": matriz,
        "mejor_combinacion": matriz[0] if matriz else None,
        "total_combinaciones": len(matriz),
        "total_casos": len(casos_eval),
        "split": split,
        "modalidad": modalidad,
    }
