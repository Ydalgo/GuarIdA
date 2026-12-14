# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Percepcion visual determinista opcional sobre MCP/SIL (ADR-069)."""

from __future__ import annotations

from typing import Any


def enrutar_tarea_visual(tipo_tarea: str, ocr_instalado: bool = False) -> dict[str, Any]:
    """Enruta extraccion/OCR hacia motor rapido determinista y comprension hacia VLM."""
    tarea = (tipo_tarea or "").strip().lower()
    if tarea in {"ocr", "extraccion_texto", "deteccion_ui_rapida"} and ocr_instalado:
        return {
            "motor_elegido": "ocr_rapido_determinista",
            "tipo_tarea": tarea,
            "ahorra_vlm": True,
        }
    return {
        "motor_elegido": "vlm_mmproj",
        "tipo_tarea": tarea or "comprension_semantica",
        "ahorra_vlm": False,
    }


def construir_salida_visual_json(
    elementos: list[dict[str, Any]],
    motor: str = "ocr_rapido_determinista",
) -> dict[str, Any]:
    """Normaliza la salida estructurada JSON de deteccion/OCR visual (ADR-069)."""
    normalizados: list[dict[str, Any]] = []
    for item in elementos:
        bbox = item.get("bbox") or [0, 0, 0, 0]
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            bbox = [0, 0, 0, 0]
        normalizados.append({
            "texto": str(item.get("texto") or "").strip(),
            "bbox": [int(v) for v in bbox],
            "confianza": round(float(item.get("confianza") or 0.0), 4),
        })
    return {
        "schema": "guarida.vision.v1",
        "motor": motor,
        "total_elementos": len(normalizados),
        "elementos": normalizados,
    }
