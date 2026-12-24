# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers seguros de parseo JSON y conversion numerica."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional


def ahora_utc_iso() -> str:
    """Devuelve timestamp UTC actual en formato ISO-8601."""
    return datetime.now(timezone.utc).isoformat()


def volcar_json(datos: Any, indent: Optional[int] = None) -> str:
    """Serializa un objeto Python a JSON UTF-8 sin escapar tildes ni enes."""
    return json.dumps(datos, indent=indent, ensure_ascii=False)


def a_float_o_none(valor: Any) -> Optional[float]:
    """Convierte un valor a float o devuelve None si es vacio/invalido."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def a_int_o_none(valor: Any) -> Optional[int]:
    """Convierte un valor a int o devuelve None si es vacio/invalido."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def cargar_json_seguro(raw: Any, defecto: Any = None) -> Any:
    """Parsea una cadena JSON sin lanzar excepciones; si ya es dict/list la devuelve."""
    if raw is None:
        return defecto
    if isinstance(raw, (dict, list)):
        return raw
    txt = str(raw).strip()
    if not txt:
        return defecto
    try:
        return json.loads(txt)
    except (TypeError, ValueError):
        return defecto


def extraer_json_llm(texto: str) -> Optional[Any]:
    """Extrae el primer objeto o lista JSON valido de la respuesta de un LLM."""
    limpio = (texto or "").strip()
    if not limpio:
        return None
    if limpio.startswith("```"):
        limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
        limpio = re.sub(r"\s*```$", "", limpio)
    try:
        return json.loads(limpio)
    except Exception as _exc_ign:
        _log_exc.debug("Excepcion controlada en comun/serializacion.py: %s", _exc_ign)
    m = re.search(r"(\{.*\}|\[.*\])", limpio, flags=re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None
