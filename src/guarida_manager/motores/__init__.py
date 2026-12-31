# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Registro unificado de motores multimodales y planificador de barrido/tests."""

from guarida_manager.motores.barrido_multimotor import (
    ResultadoBarridoMotor,
    definir_bateria_tests_motor,
    generar_plan_barrido_hardware,
)
from guarida_manager.motores.clasificador_gguf import (
    ClasificacionModelo,
    clasificar_modelo_preventivo,
    inspeccionar_cabecera_gguf,
)
from guarida_manager.motores.descargador import (
    AssetReleaseMultimotor,
    descargar_y_desplegar_motor,
    seleccionar_asset_release,
)
from guarida_manager.motores.ejecutor_multimotor import (
    ejecutar_barrido_motor,
    ejecutar_test_multimodal_motor,
    inspeccionar_flags_binario_motor,
)
from guarida_manager.motores.registro import (
    CATALOGO_MOTORES,
    DefinicionMotor,
    listar_motores_con_estado,
    resolver_motor_para_modelo,
)
from guarida_manager.motores.taxonomia_hf import (
    TAXONOMIA_PIPELINE_TAGS,
    clasificar_pipeline_tags_modelo,
    construir_url_issue_github_test,
)

__all__ = [
    "AssetReleaseMultimotor",
    "CATALOGO_MOTORES",
    "TAXONOMIA_PIPELINE_TAGS",
    "clasificar_pipeline_tags_modelo",
    "construir_url_issue_github_test",
    "ClasificacionModelo",
    "DefinicionMotor",
    "ResultadoBarridoMotor",
    "clasificar_modelo_preventivo",
    "definir_bateria_tests_motor",
    "descargar_y_desplegar_motor",
    "ejecutar_barrido_motor",
    "ejecutar_test_multimodal_motor",
    "generar_plan_barrido_hardware",
    "inspeccionar_cabecera_gguf",
    "inspeccionar_flags_binario_motor",
    "listar_motores_con_estado",
    "resolver_motor_para_modelo",
    "seleccionar_asset_release",
]
