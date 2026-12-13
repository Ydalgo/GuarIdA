# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Paquete MSDA: Motor de Sincronizacion, Dependencias y Automatizacion."""

from guarida_manager.msda.catalogos import CatalogoDinamicoMSDA
from guarida_manager.msda.dependencies import (
    AristaDependencia,
    CicloDependenciasError,
    DependenciasMSDA,
    EvaluacionDependencia,
    NodoDependencia,
)
from guarida_manager.msda.engine import MotorMSDA, RUTA_DB_MSDA_PREDETERMINADA
from guarida_manager.msda.integration import PuenteIntegracionMSDA
from guarida_manager.msda.seed import (
    aplicar_seeds_base,
    aplicar_seeds_bloque_8_y_reglas,
    aplicar_seeds_bloques_1_a_4,
    aplicar_seeds_bloques_5_a_7,
)
from guarida_manager.msda.sync import AutomatizadorMSDA, EventoMSDA, ReglaAutomatizacion, SincronizadorMSDA
from guarida_manager.msda.templates import (
    MotorPlantillasMSDA,
    PlantillaError,
    PlantillaMSDA,
    calcular_sha256_texto,
)

__all__ = [
    "AristaDependencia",
    "AutomatizadorMSDA",
    "CatalogoDinamicoMSDA",
    "CicloDependenciasError",
    "DependenciasMSDA",
    "EvaluacionDependencia",
    "EventoMSDA",
    "MotorMSDA",
    "MotorPlantillasMSDA",
    "NodoDependencia",
    "PlantillaError",
    "PlantillaMSDA",
    "PuenteIntegracionMSDA",
    "ReglaAutomatizacion",
    "RUTA_DB_MSDA_PREDETERMINADA",
    "SincronizadorMSDA",
    "aplicar_seeds_base",
    "aplicar_seeds_bloque_8_y_reglas",
    "aplicar_seeds_bloques_1_a_4",
    "aplicar_seeds_bloques_5_a_7",
    "calcular_sha256_texto",
]
