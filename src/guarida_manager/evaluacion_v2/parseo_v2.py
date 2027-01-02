# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Utilidades comunes de parseo JSON y formato graduado para Evaluacion v2."""

from __future__ import annotations

import json
import re
from typing import Any

PENALIZACION_FENCE_MARKDOWN = 15.0

_RE_THINK = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_RE_FENCE_JSON = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", flags=re.DOTALL | re.IGNORECASE)


def limpiar_think_v2(texto: Any) -> str:
    """Elimina bloques <think>...</think> y recorta espacios exteriores."""
    return _RE_THINK.sub("", str(texto or "")).strip()


def extraer_json_v2(
    resp: Any,
    *,
    tipo_esperado: type | tuple[type, ...] = dict,
) -> tuple[Any | None, bool, float]:
    """Extrae JSON separando pureza de formato de correccion semantica.

    Devuelve `(objeto, es_puro, penalizacion_formato)`:
    - JSON puro sin markdown: `(obj, True, 0.0)`.
    - Unico bloque markdown ```json ... ``` sin prosa extra: `(obj, False, 15.0)`.
    - Prosa mezclada, JSON invalido o tipo distinto al esperado: `(None, False, 0.0)`.
    """
    limpio = limpiar_think_v2(resp)
    if not limpio:
        return None, False, 0.0

    es_puro = True
    candidato = limpio
    if "```" in limpio:
        m = _RE_FENCE_JSON.match(limpio)
        if not m:
            return None, False, 0.0
        candidato = m.group(1).strip()
        es_puro = False

    if not candidato:
        return None, False, 0.0
    if not ((candidato.startswith("{") and candidato.endswith("}")) or (candidato.startswith("[") and candidato.endswith("]"))):
        return None, False, 0.0

    try:
        obj = json.loads(candidato)
    except json.JSONDecodeError:
        return None, False, 0.0

    if not isinstance(obj, tipo_esperado):
        return None, False, 0.0

    return obj, es_puro, (0.0 if es_puro else PENALIZACION_FENCE_MARKDOWN)


def aplicar_penalizacion_formato(score_base: float, penalizacion: float) -> float:
    """Aplica la penalizacion graduada de formato (sin bajar de 0)."""
    return max(0.0, round(float(score_base) - float(penalizacion), 1))
