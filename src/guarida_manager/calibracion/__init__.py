# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Subsistema de Calibracion Adaptativa de Modelos (CAM) — ADR-030."""

from guarida_manager.calibracion.core.calibrator import CalibradorAdaptativoCAM
from guarida_manager.calibracion.core.profile_manager import (
    GestorPerfilesCAM,
    clasificar_categoria_granular,
    clasificar_perfil_tarea,
    segmentar_consulta_hibrida,
    validar_vigencia_ficha,
)

__all__ = [
    "CalibradorAdaptativoCAM",
    "GestorPerfilesCAM",
    "clasificar_categoria_granular",
    "clasificar_perfil_tarea",
    "segmentar_consulta_hibrida",
    "validar_vigencia_ficha",
]
