# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Paquete ligero para el Modo Servidor de Inferencia Dedicado (ADR-033)."""

from guarida_manager.inference_server.gates import (
    MODOS_SERVIDOR,
    ResultadoGateModo,
    UMBRALES_GATE_MODO,
    calcular_memoria_total_perfil,
    evaluar_admision_modo,
    guardar_perfil_servidor,
    obtener_perfil_servidor,
    seleccionar_mejor_por_ranking,
    validar_presupuesto_ram_dual,
    validar_presupuesto_ram_simple,
)
from guarida_manager.inference_server.router import (
    RouterInferenciaDedicado,
    es_peticion_compleja_capa_a,
    extraer_escalado_modelo_ligero,
)

__all__ = [
    "MODOS_SERVIDOR",
    "ResultadoGateModo",
    "RouterInferenciaDedicado",
    "UMBRALES_GATE_MODO",
    "calcular_memoria_total_perfil",
    "es_peticion_compleja_capa_a",
    "evaluar_admision_modo",
    "extraer_escalado_modelo_ligero",
    "guardar_perfil_servidor",
    "obtener_perfil_servidor",
    "seleccionar_mejor_por_ranking",
    "validar_presupuesto_ram_dual",
    "validar_presupuesto_ram_simple",
]
