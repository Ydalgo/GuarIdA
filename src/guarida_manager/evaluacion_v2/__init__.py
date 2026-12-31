# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Evaluacion v2 ('v2_estricta'): nucleo limpio, L1->L10, pass^k, CAM v2, Embeddings v2 y base multimodal."""

from guarida_manager.evaluacion_v2.contrato import (
    MODALIDADES_SOPORTADAS_V2,
    PESOS_L1_L10,
    VERSION_BATERIA_V2,
    CasoV2,
    ResultadoCasoV2,
    ResultadoEspecialidadV2,
    calcular_metricas_escalera_v2,
)
from guarida_manager.evaluacion_v2.meta_auditoria import (
    ATACANTES_TONTOS,
    auditar_bateria_contra_atacantes,
)
from guarida_manager.evaluacion_v2.motor_escalera import EjecutorEscaleraV2
from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2

__all__ = [
    "ATACANTES_TONTOS",
    "AlmacenEvaluacionV2",
    "CasoV2",
    "EjecutorEscaleraV2",
    "MODALIDADES_SOPORTADAS_V2",
    "PESOS_L1_L10",
    "ResultadoCasoV2",
    "ResultadoEspecialidadV2",
    "VERSION_BATERIA_V2",
    "auditar_bateria_contra_atacantes",
    "calcular_metricas_escalera_v2",
]
