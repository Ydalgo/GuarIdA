# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Optimizador inteligente por descartes progresivos (Successive Halving) para CAM."""

from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")


def successive_halving(
    candidatos: list[T],
    evaluar_fn: Callable[[T, int], float],
    presupuesto_rondas: tuple[int, ...] = (1, 2),
) -> tuple[Optional[T], list[dict[str, Any]]]:
    """Descarta la mitad inferior en cada ronda para evitar explorar combinaciones deficientes."""
    if not candidatos:
        return None, []

    activos = list(candidatos)
    historial: list[dict[str, Any]] = []

    for ronda_idx, semillas in enumerate(presupuesto_rondas):
        puntuados: list[tuple[float, int, T]] = []
        for idx, cand in enumerate(activos):
            score = float(evaluar_fn(cand, semillas))
            puntuados.append((score, -idx, cand))
            historial.append({"ronda": ronda_idx + 1, "semillas": semillas, "candidato": cand, "score": round(score, 2)})
        puntuados.sort(key=lambda x: (x[0], x[1]), reverse=True)
        if len(puntuados) <= 1 or ronda_idx == len(presupuesto_rondas) - 1:
            return puntuados[0][2], historial
        conservar = max(1, len(puntuados) // 2)
        activos = [item[2] for item in puntuados[:conservar]]

    return activos[0], historial
