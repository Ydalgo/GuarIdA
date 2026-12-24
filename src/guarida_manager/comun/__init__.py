# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Librerias puras y reutilizables compartidas entre Web, CLI, MCP, tuning y evaluacion."""

from guarida_manager.comun.archivos import (
    asegurar_dir,
    calcular_sha256,
    escribir_json_atomico,
    escribir_texto_atomico,
    leer_json_archivo,
)
from guarida_manager.comun.db import asegurar_columnas, conexion_sqlite_wal
from guarida_manager.comun.invocacion_llm import invocar_modelo_texto
from guarida_manager.comun.metricas import (
    calcular_pilares_globales,
    calcular_viabilidad_operativa,
    promedio_disponible,
    resolver_nivel_evaluacion,
)
from guarida_manager.comun.procesos import ejecutar_comando_seguro
from guarida_manager.comun.red_http import (
    enviar_json_http,
    obtener_json_http,
    validar_url_https_permitida,
)
from guarida_manager.comun.serializacion import (
    a_float_o_none,
    a_int_o_none,
    ahora_utc_iso,
    cargar_json_seguro,
    extraer_json_llm,
    volcar_json,
)

__all__ = [
    "a_float_o_none",
    "a_int_o_none",
    "ahora_utc_iso",
    "asegurar_columnas",
    "asegurar_dir",
    "calcular_pilares_globales",
    "calcular_sha256",
    "calcular_viabilidad_operativa",
    "cargar_json_seguro",
    "conexion_sqlite_wal",
    "ejecutar_comando_seguro",
    "enviar_json_http",
    "escribir_json_atomico",
    "escribir_texto_atomico",
    "extraer_json_llm",
    "invocar_modelo_texto",
    "leer_json_archivo",
    "obtener_json_http",
    "promedio_disponible",
    "resolver_nivel_evaluacion",
    "validar_url_https_permitida",
    "volcar_json",
]
