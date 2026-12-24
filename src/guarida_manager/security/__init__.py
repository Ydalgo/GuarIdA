# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Nucleo de seguridad desacoplado de GuarIdA (privacidad, origen, CSRF, auth y autorizacion)."""

from guarida_manager.security.authentication import GestorAutenticacionWeb
from guarida_manager.security.authorization import (
    ROL_ADMIN,
    ROL_LECTURA,
    ROL_OPERADOR,
    ROLES_VALIDOS,
    autorizar_ruta,
    rol_requerido_para_ruta,
)
from guarida_manager.security.origin_policy import (
    es_ip_loopback,
    es_peticion_externa,
    es_peticion_https,
    es_proxy_local_confiable,
    validar_origen_csrf,
)
from guarida_manager.security.guardia_ejecucion import (
    DecisionEjecucion,
    GuardiaEjecucionSegura,
)
from guarida_manager.security.prefiltro_inyeccion import (
    MODOS_SEGURIDAD,
    POLITICAS_SEGURIDAD,
    PoliticaModoSeguridad,
    PrefiltroInyeccion,
    ResultadoPrefiltro,
    obtener_politica_seguridad,
)
from guarida_manager.security.sanitizer import (
    MODOS_PRIVACIDAD,
    RegistroAuditoriaPrivacidad,
    ResultadoSanitizacion,
    SanitizadorPrivacidad,
)

__all__ = [
    "DecisionEjecucion",
    "GestorAutenticacionWeb",
    "GuardiaEjecucionSegura",
    "MODOS_PRIVACIDAD",
    "MODOS_SEGURIDAD",
    "POLITICAS_SEGURIDAD",
    "PoliticaModoSeguridad",
    "PrefiltroInyeccion",
    "ROL_ADMIN",
    "ROL_LECTURA",
    "ROL_OPERADOR",
    "ROLES_VALIDOS",
    "RegistroAuditoriaPrivacidad",
    "ResultadoPrefiltro",
    "ResultadoSanitizacion",
    "SanitizadorPrivacidad",
    "autorizar_ruta",
    "es_ip_loopback",
    "es_peticion_externa",
    "es_peticion_https",
    "es_proxy_local_confiable",
    "obtener_politica_seguridad",
    "rol_requerido_para_ruta",
    "validar_origen_csrf",
]
