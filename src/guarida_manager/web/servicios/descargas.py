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


def construir_resumen_progreso_descargas(
    crudos: list[dict[str, Any]],
    lote_inicio: float | None,
    ahora_mono: float,
) -> dict[str, Any]:
    """Calcula el payload de progreso, porcentaje global y ETA de descargas sin estado mutable."""
    trabajos = [
        {
            "modelo_id": t["modelo_id"],
            "nombre": t.get("nombre") or t["modelo_id"],
            "tipo": t.get("tipo") or "modelo",
            "estado": t["estado"],
            "pct": t["pct"],
            "mensaje": t["mensaje"],
            "descargado_mb": round(float(t.get("descargado_mb") or 0.0), 1),
            "tamano_total_mb": round(float(t.get("tamano_total_mb") or 0.0), 1),
            "velocidad_mb_s": round(float(t.get("velocidad_mb_s") or 0.0), 2),
            "eta_segundos": t.get("eta_segundos"),
        }
        for t in crudos
    ]
    resumen_cola = resumir_cola_descargas({str(t["modelo_id"]): t for t in trabajos})
    activas = bool(resumen_cola["activa"])
    actual = next((t for t in trabajos if t["estado"] == "descargando"), None)
    if actual is None:
        actual = next((t for t in trabajos if t["estado"] == "en_cola"), None)

    en_cola = sum(1 for t in trabajos if t["estado"] == "en_cola")
    pendientes = int(resumen_cola["activos"])
    completadas = int(resumen_cola["completados"])
    errores = int(resumen_cola["errores"])
    descargado_total_mb = round(sum(t["descargado_mb"] for t in trabajos), 1)
    total_mb = round(sum(t["tamano_total_mb"] for t in trabajos), 1)

    if total_mb > 0:
        pct_global = calcular_porcentaje_progreso(descargado_total_mb, total_mb)
    elif trabajos:
        pct_global = round(sum(t["pct"] for t in trabajos) / len(trabajos), 1)
    else:
        pct_global = 0.0

    vel_ref = float(actual["velocidad_mb_s"]) if actual else 0.0
    if vel_ref <= 0.01 and lote_inicio is not None and descargado_total_mb > 0:
        elapsed_lote = max(0.0, ahora_mono - float(lote_inicio))
        if elapsed_lote >= 0.3:
            vel_ref = round(descargado_total_mb / elapsed_lote, 2)

    eta_actual_s = actual["eta_segundos"] if actual else None
    if not activas:
        eta_total_s: float | None = 0.0 if trabajos else None
    elif total_mb > descargado_total_mb and vel_ref > 0.01:
        eta_total_s = round((total_mb - descargado_total_mb) / vel_ref, 1)
    else:
        eta_total_s = None

    return {
        "activas": activas,
        "trabajos": trabajos,
        "resumen": {
            "actual": actual,
            "en_cola": en_cola,
            "pendientes": pendientes,
            "completadas": completadas,
            "errores": errores,
            "total_trabajos": len(trabajos),
            "descargado_mb": descargado_total_mb,
            "total_mb": total_mb,
            "pct_global": pct_global,
            "velocidad_mb_s": round(vel_ref, 2),
            "eta_actual_s": eta_actual_s,
            "eta_total_s": eta_total_s,
        },
    }
