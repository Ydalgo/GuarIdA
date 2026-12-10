# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Evaluacion comparativa de tecnicas de inferencia y razonamiento (CAM Fase 2)."""

import json
import re
from collections import Counter
from typing import Any, Callable, Optional


def _extraer_entero(texto: str) -> Optional[int]:
    m_json = re.search(r"\{.*\}", texto, flags=re.DOTALL)
    if m_json:
        try:
            val = json.loads(m_json.group(0)).get("resultado")
            if isinstance(val, int) and not isinstance(val, bool):
                return val
        except Exception:
            pass
    nums = re.findall(r"-?\d+", texto)
    return int(nums[-1]) if nums else None


def evaluar_estrategias_razonamiento(
    invocar_fn: Callable[[str, str, dict[str, Any], int], str],
    prompt_sistema: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Compara Directo (Nivel 1) vs Reflection/Verification y Self-Consistency (Nivel 2) por coste vs mejora."""
    # Problema determinista: (24 * 6) - (19 * 3) + 11 = 144 - 57 + 11 = 98
    esperado = 98
    prompt_prob = (
        "Calcula paso a paso: un almacén tiene 24 cajas con 6 piezas cada una, "
        "retira 19 lotes de 3 piezas y recibe 11 piezas adicionales. "
        'Responde ÚNICAMENTE un JSON válido con la clave "resultado" (entero).'
    )

    # 1. Estrategia Directa (1 llamada)
    resp_dir = invocar_fn(prompt_sistema, prompt_prob, params, 100)
    val_dir = _extraer_entero(resp_dir)
    ok_dir = val_dir == esperado

    # 2. Estrategia Reflection / Verificacion (2 llamadas: respuesta + revision)
    prompt_ref = (
        f"Respuesta inicial propuesta para el problema ({prompt_prob}): '{resp_dir}'. "
        "Verifica las operaciones aritméticas paso a paso y corrige si hay error. "
        'Responde ÚNICAMENTE un JSON válido con la clave "resultado" (entero).'
    )
    resp_ref = invocar_fn(prompt_sistema, prompt_ref, params, 110)
    val_ref = _extraer_entero(resp_ref)
    ok_ref = val_ref == esperado

    # 3. Self-Consistency (3 muestras con voto mayoritario)
    votos: list[int] = []
    p_sc = {**params, "temperature": max(0.3, float(params.get("temperature", 0.4)))}
    for _ in range(3):
        r_i = invocar_fn(prompt_sistema, prompt_prob, p_sc, 100)
        v_i = _extraer_entero(r_i)
        if v_i is not None:
            votos.append(v_i)
    val_sc = Counter(votos).most_common(1)[0][0] if votos else None
    ok_sc = val_sc == esperado

    estrategias = [
        {"nombre": "directo", "exito": ok_dir, "llamadas": 1, "score_pct": 100.0 if ok_dir else 0.0},
        {"nombre": "reflection", "exito": ok_ref, "llamadas": 2, "score_pct": 100.0 if ok_ref else 0.0},
        {"nombre": "self_consistency", "exito": ok_sc, "llamadas": 3, "score_pct": 100.0 if ok_sc else 0.0},
    ]

    # Preferir la estrategia que acierta con menor coste en llamadas
    ganadora = max(estrategias, key=lambda e: (1 if e["exito"] else 0, -e["llamadas"]))
    sc_base = 100.0 if ok_dir else 0.0
    sc_aum = max(100.0 if ok_ref else 0.0, 100.0 if ok_sc else 0.0)
    mejora_aumentada_pct = round(sc_aum - sc_base, 1)

    return {
        "estrategias": estrategias,
        "estrategia_ganadora": ganadora["nombre"],
        "nivel_1_directo_ok": ok_dir,
        "nivel_2_aumentado_ok": bool(ok_ref or ok_sc),
        "mejora_aumentada_pct": mejora_aumentada_pct,
    }
