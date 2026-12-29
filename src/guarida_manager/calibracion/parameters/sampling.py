# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Definicion de perfiles de comportamiento, rangos de temperatura y filtrado por capacidades de backend."""

from dataclasses import asdict, dataclass
from typing import Any, Optional

PERFILES_COMPORTAMIENTO_BASE: dict[str, dict[str, Any]] = {
    "precision": {
        "nombre": "Precisión máxima",
        "para_que": "Datos exactos, JSON estricto, extracción de hechos y respuestas deterministas sin inventar.",
        "rango_temp": (0.0, 0.3),
        "temp_defecto": 0.15,
        "top_p": 0.85,
        "min_p": 0.08,
        "repeat_penalty": 1.05,
    },
    "equilibrado": {
        "nombre": "Equilibrado",
        "para_que": "Chat diario, asistencia general y consultas mixtas con buen balance entre exactitud y fluidez.",
        "rango_temp": (0.3, 0.6),
        "temp_defecto": 0.45,
        "top_p": 0.90,
        "min_p": 0.05,
        "repeat_penalty": 1.08,
    },
    "creatividad": {
        "nombre": "Creatividad controlada",
        "para_que": "Lluvia de ideas útil, propuestas prácticas y variantes manteniendo coherencia técnica.",
        "rango_temp": (0.6, 0.9),
        "temp_defecto": 0.75,
        "top_p": 0.95,
        "min_p": 0.03,
        "repeat_penalty": 1.10,
    },
    "exploracion": {
        "nombre": "Exploración máxima",
        "para_que": "Exploración abierta y brainstorming divergente (vigilar coherencia en respuestas largas).",
        "rango_temp": (0.9, 1.2),
        "temp_defecto": 1.00,
        "top_p": 0.98,
        "min_p": 0.02,
        "repeat_penalty": 1.12,
    },
    "matematicas": {
        "nombre": "Matemáticas y Lógica",
        "para_que": "Cálculos numéricos, fórmulas, lógica formal y razonamiento paso a paso.",
        "rango_temp": (0.0, 0.3),
        "temp_defecto": 0.10,
        "top_p": 0.80,
        "min_p": 0.08,
        "repeat_penalty": 1.05,
    },
    "codigo_refactor": {
        "nombre": "Código y Refactorización",
        "para_que": "Generación de código, depuración, refactorización y validación de sintaxis.",
        "rango_temp": (0.1, 0.4),
        "temp_defecto": 0.20,
        "top_p": 0.85,
        "min_p": 0.06,
        "repeat_penalty": 1.06,
    },
    "analisis": {
        "nombre": "Análisis y Síntesis",
        "para_que": "Análisis de documentos (RAG), resúmenes técnicos, comparativas y síntesis.",
        "rango_temp": (0.3, 0.6),
        "temp_defecto": 0.40,
        "top_p": 0.90,
        "min_p": 0.05,
        "repeat_penalty": 1.08,
    },
    "redaccion": {
        "nombre": "Redacción y Estilo",
        "para_que": "Redacción fluida, correos, documentación narrativa y adaptación de tono/estilo.",
        "rango_temp": (0.6, 0.9),
        "temp_defecto": 0.80,
        "top_p": 0.95,
        "min_p": 0.03,
        "repeat_penalty": 1.10,
    },
}

from guarida_manager.comun.metricas import TEMPERATURAS_CAM_DEFECTO

ESCALA_TEMPERATURA_RAPIDA: tuple[float, ...] = TEMPERATURAS_CAM_DEFECTO
ESCALA_TEMPERATURA_COMPLETA: tuple[float, ...] = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)

CANDIDATOS_SAMPLING: tuple[dict[str, Any], ...] = (
    {"nombre": "estandar", "top_p": 0.90, "min_p": 0.05, "repeat_penalty": 1.05},
    {"nombre": "focalizado", "top_p": 0.80, "min_p": 0.08, "repeat_penalty": 1.08},
    {"nombre": "diverso", "top_p": 0.95, "min_p": 0.02, "repeat_penalty": 1.12},
)


@dataclass
class CapacidadesMuestreoBackend:
    """Parametros admitidos y limites tecnicos detectados del backend de inferencia."""

    backend: str = "llama-server"
    soporta_temperature: bool = True
    soporta_top_p: bool = True
    soporta_top_k: bool = True
    soporta_min_p: bool = True
    soporta_repeat_penalty: bool = True
    soporta_presence_penalty: bool = False
    soporta_frequency_penalty: bool = False
    temp_max_tecnica: float = 1.5

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


def filtrar_parametros_soportados(
    params: dict[str, Any],
    caps: CapacidadesMuestreoBackend,
) -> dict[str, Any]:
    """Filtra y acota parametros de generacion segun las capacidades reales del backend."""
    limpios: dict[str, Any] = {}
    if caps.soporta_temperature and "temperature" in params:
        t_val = float(params["temperature"])
        limpios["temperature"] = round(max(0.0, min(caps.temp_max_tecnica, t_val)), 2)
    if caps.soporta_top_p and "top_p" in params:
        limpios["top_p"] = round(max(0.05, min(1.0, float(params["top_p"]))), 2)
    if caps.soporta_top_k and "top_k" in params:
        limpios["top_k"] = max(1, int(params["top_k"]))
    if caps.soporta_min_p and "min_p" in params:
        limpios["min_p"] = round(max(0.0, min(0.5, float(params["min_p"]))), 3)
    if caps.soporta_repeat_penalty and "repeat_penalty" in params:
        limpios["repeat_penalty"] = round(max(1.0, min(1.5, float(params["repeat_penalty"]))), 2)
    if caps.soporta_presence_penalty and "presence_penalty" in params:
        limpios["presence_penalty"] = round(max(-2.0, min(2.0, float(params["presence_penalty"]))), 2)
    if caps.soporta_frequency_penalty and "frequency_penalty" in params:
        limpios["frequency_penalty"] = round(max(-2.0, min(2.0, float(params["frequency_penalty"]))), 2)
    return limpios
