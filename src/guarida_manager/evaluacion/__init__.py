# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Subsistema de Evaluacion Integral de GuarIdA (ADR-031 / IDEA-092)."""

from guarida_manager.evaluacion.benchmarks.coding.project_runner import (
    CATEGORIAS_NORMA_SOPORTADAS,
    PROYECTOS_FUNCIONALES_B4,
    ProyectoFuncionalB4,
    evaluar_proyectos_funcionales_b4,
)
from guarida_manager.evaluacion.benchmarks.tools.bca import (
    COMPETENCIAS_BCA,
    ESCENARIOS_BCA,
    cargar_escenarios_bca,
    evaluar_benchmark_agentico,
)
from guarida_manager.evaluacion.benchmarks.tools.bca_servicios import (
    COMPETENCIAS_BCA_S,
    ESCENARIOS_BCA_S,
    evaluar_benchmark_servicios_bca_s,
)
from guarida_manager.evaluacion.core.orchestrator import EvaluadorIntegralGuarIdA
from guarida_manager.evaluacion.datasets.ground_truth import (
    CasoGroundTruth,
    cargar_banco_ground_truth,
    evaluar_respuesta_ground_truth,
)
from guarida_manager.evaluacion.especialidades import (
    AlmacenMetricasEspecialidades,
    CasoEspecialidad,
    DefinicionEspecialidad,
    ESPECIALIDADES_MODELO,
    EvaluadorEspecialidades,
    ResultadoEspecialidad,
    obtener_bateria_casos,
)
from guarida_manager.evaluacion.integration.ablation import ejecutar_prueba_ablacion
from guarida_manager.evaluacion.integration.embedding_matrix import evaluar_matriz_combinaciones

__all__ = [
    "AlmacenMetricasEspecialidades",
    "CATEGORIAS_NORMA_SOPORTADAS",
    "COMPETENCIAS_BCA",
    "COMPETENCIAS_BCA_S",
    "CasoEspecialidad",
    "CasoGroundTruth",
    "DefinicionEspecialidad",
    "ESCENARIOS_BCA",
    "ESCENARIOS_BCA_S",
    "ESPECIALIDADES_MODELO",
    "EvaluadorEspecialidades",
    "EvaluadorIntegralGuarIdA",
    "PROYECTOS_FUNCIONALES_B4",
    "ProyectoFuncionalB4",
    "ResultadoEspecialidad",
    "cargar_banco_ground_truth",
    "cargar_escenarios_bca",
    "ejecutar_prueba_ablacion",
    "evaluar_benchmark_agentico",
    "evaluar_benchmark_servicios_bca_s",
    "evaluar_matriz_combinaciones",
    "evaluar_proyectos_funcionales_b4",
    "evaluar_respuesta_ground_truth",
    "obtener_bateria_casos",
]
