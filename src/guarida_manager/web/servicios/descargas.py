# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers puros de estado y progreso para la cola de descargas de `web/server.py`."""

from __future__ import annotations

from typing import Any


def calcular_porcentaje_progreso(actual: float, total: float) -> float:
    """Calcula porcentaje acotado en [0, 100] de forma segura ante division por cero."""
    if total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (float(actual) / float(total)) * 100.0)), 1)


def resumir_cola_descargas(trabajos: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Genera un resumen compacto de estados de la cola de descargas."""
    vals = list(trabajos.values())
    activos = sum(1 for t in vals if t.get("estado") in ("en_cola", "descargando"))
    completados = sum(1 for t in vals if t.get("estado") == "ok")
    errores = sum(1 for t in vals if t.get("estado") == "error")
    cancelados = sum(1 for t in vals if t.get("estado") == "cancelado")
    return {
        "activa": activos > 0,
        "activos": activos,
        "completados": completados,
        "errores": errores,
        "cancelados": cancelados,
        "total": len(vals),
    }
