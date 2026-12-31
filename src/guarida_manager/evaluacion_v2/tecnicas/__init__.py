# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Especialidades tecnicas estrictas L1->L10 para Evaluacion v2 ('v2_estricta')."""

from typing import Callable

from guarida_manager.evaluacion_v2.contrato import CasoV2
from guarida_manager.evaluacion_v2.tecnicas.codigo_y_abstencion import (
    generar_caso_abstencion,
    generar_caso_codigo_parches,
)
from guarida_manager.evaluacion_v2.tecnicas.conocimiento import (
    generar_caso_internet,
    generar_caso_mucho_contexto,
    generar_caso_rag_citas,
    generar_caso_resumenes,
)
from guarida_manager.evaluacion_v2.tecnicas.ejecucion import (
    generar_caso_extraccion,
    generar_caso_memoria_multiturno,
    generar_caso_orquestador,
    generar_caso_tool_calling,
    generar_caso_triage,
)
from guarida_manager.evaluacion_v2.tecnicas.gobernanza_y_dominio import (
    generar_caso_multilingue,
    generar_caso_obediencia,
    generar_caso_redaccion_tecnica,
    generar_caso_seguridad,
    generar_caso_validador,
)

GeneradorTecnicaV2 = Callable[[int, int], CasoV2]

GENERADORES_TECNICAS_V2: dict[str, GeneradorTecnicaV2] = {
    "internet": generar_caso_internet,
    "resumenes": generar_caso_resumenes,
    "mucho_contexto": generar_caso_mucho_contexto,
    "rag_citas": generar_caso_rag_citas,
    "codigo_parches": generar_caso_codigo_parches,
    "abstencion_incertidumbre": generar_caso_abstencion,
    "memoria_multiturno": generar_caso_memoria_multiturno,
    "extraccion_estructurada": generar_caso_extraccion,
    "tool_calling_json": generar_caso_tool_calling,
    "orquestador": generar_caso_orquestador,
    "rapido_triage": generar_caso_triage,
    "validador_decisiones": generar_caso_validador,
    "seguridad_revisor": generar_caso_seguridad,
    "obediencia_prompt": generar_caso_obediencia,
    "multilingue": generar_caso_multilingue,
    "redaccion_tecnica": generar_caso_redaccion_tecnica,
}

__all__ = [
    "GENERADORES_TECNICAS_V2",
    "generar_caso_abstencion",
    "generar_caso_codigo_parches",
    "generar_caso_extraccion",
    "generar_caso_internet",
    "generar_caso_memoria_multiturno",
    "generar_caso_mucho_contexto",
    "generar_caso_multilingue",
    "generar_caso_obediencia",
    "generar_caso_orquestador",
    "generar_caso_rag_citas",
    "generar_caso_redaccion_tecnica",
    "generar_caso_resumenes",
    "generar_caso_seguridad",
    "generar_caso_tool_calling",
    "generar_caso_triage",
    "generar_caso_validador",
]
