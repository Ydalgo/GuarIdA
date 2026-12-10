# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Metricas objetivas de precision, creatividad util, coherencia y deteccion de limites CAM."""

import re
from typing import Any


def medir_creatividad_util(
    respuestas: list[str],
    palabras_clave_utiles: tuple[str, ...] = (),
) -> dict[str, float]:
    """Evalua creatividad util: diversidad lexica/semantica ponderada por coherencia y utilidad."""
    limpias = [str(r or "").strip() for r in respuestas if str(r or "").strip()]
    if not limpias:
        return {
            "diversidad_pct": 0.0,
            "coherencia_pct": 0.0,
            "utilidad_pct": 0.0,
            "creatividad_util_pct": 0.0,
        }

    # 1. Coherencia: longitud razonable, ausencia de bucles repetitivos o basura
    coherencias: list[float] = []
    conjuntos_tokens: list[set[str]] = []
    for txt in limpias:
        palabras = re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ0-9_]+", txt.lower())
        if len(palabras) < 4:
            coherencias.append(25.0)
            conjuntos_tokens.append(set(palabras))
            continue
        ratio_unico = len(set(palabras)) / max(1, len(palabras))
        # Penalizar repeticion degenerada (ej. misma palabra en bucle)
        coh = min(100.0, max(0.0, ratio_unico * 140.0))
        coherencias.append(round(coh, 1))
        conjuntos_tokens.append(set(palabras))

    coherencia_pct = round(sum(coherencias) / len(coherencias), 1)

    # 2. Diversidad entre respuestas (distancia Jaccard media entre muestras)
    if len(conjuntos_tokens) >= 2:
        dists: list[float] = []
        for i in range(len(conjuntos_tokens)):
            for j in range(i + 1, len(conjuntos_tokens)):
                a, b = conjuntos_tokens[i], conjuntos_tokens[j]
                union = len(a | b)
                inter = len(a & b)
                dists.append(1.0 - (inter / union) if union > 0 else 0.0)
        diversidad_pct = round((sum(dists) / len(dists)) * 100.0, 1)
    else:
        # En una sola muestra, estimar riqueza lexica interna
        toks = conjuntos_tokens[0]
        diversidad_pct = round(min(100.0, len(toks) * 2.5), 1)

    # 3. Utilidad respecto a criterios/terminos esperados
    if palabras_clave_utiles:
        hits = []
        for txt in limpias:
            low = txt.lower()
            encontrados = sum(1 for k in palabras_clave_utiles if k.lower() in low)
            hits.append((encontrados / len(palabras_clave_utiles)) * 100.0)
        utilidad_pct = round(sum(hits) / len(hits), 1)
    else:
        utilidad_pct = coherencia_pct

    # La creatividad util exige coherencia y utilidad; respuestas aleatorias no puntuan alto
    factor_coherencia = coherencia_pct / 100.0
    creatividad_util_pct = round(
        ((0.45 * diversidad_pct) + (0.35 * utilidad_pct) + (0.20 * coherencia_pct)) * factor_coherencia,
        1,
    )

    return {
        "diversidad_pct": diversidad_pct,
        "coherencia_pct": coherencia_pct,
        "utilidad_pct": utilidad_pct,
        "creatividad_util_pct": creatividad_util_pct,
    }


def detectar_limites_curva(
    curva: list[dict[str, Any]],
    temp_max_tecnica: float = 1.5,
    umbral_fiabilidad_pct: float = 70.0,
    umbral_coherencia_pct: float = 60.0,
) -> dict[str, Any]:
    """Identifica zona optima, punto dulce y limites independientes de degradacion."""
    if not curva:
        return {
            "temp_min_efectiva": 0.0,
            "punto_dulce": 0.2,
            "limite_fiabilidad": None,
            "limite_coherencia": None,
            "max_tecnico": temp_max_tecnica,
        }

    ordenada = sorted(curva, key=lambda x: float(x.get("temperature", 0.0)))

    temp_min_ef = next(
        (float(p["temperature"]) for p in ordenada if float(p.get("diversidad_pct", 0.0)) >= 25.0),
        float(ordenada[0]["temperature"]),
    )

    lim_fiabilidad = next(
        (float(p["temperature"]) for p in ordenada if float(p.get("precision_pct", 100.0)) < umbral_fiabilidad_pct),
        None,
    )
    lim_coherencia = next(
        (float(p["temperature"]) for p in ordenada if float(p.get("coherencia_pct", 100.0)) < umbral_coherencia_pct),
        None,
    )

    # Punto dulce: mejor equilibrio entre precision/fiabilidad y creatividad util, penalizando inestabilidad
    def _score_dulce(p: dict[str, Any]) -> float:
        prec = float(p.get("precision_pct", 0.0))
        creat = float(p.get("creatividad_util_pct", 0.0))
        coh = float(p.get("coherencia_pct", 0.0))
        inestabilidad = float(p.get("desv_pct", 0.0))
        return (0.45 * prec) + (0.35 * creat) + (0.20 * coh) - (0.30 * inestabilidad)

    punto_dulce_obj = max(ordenada, key=_score_dulce)
    return {
        "temp_min_efectiva": round(temp_min_ef, 2),
        "punto_dulce": round(float(punto_dulce_obj["temperature"]), 2),
        "limite_fiabilidad": round(lim_fiabilidad, 2) if lim_fiabilidad is not None else None,
        "limite_coherencia": round(lim_coherencia, 2) if lim_coherencia is not None else None,
        "max_tecnico": round(float(temp_max_tecnica), 2),
    }
