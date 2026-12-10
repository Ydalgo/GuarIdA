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
from guarida_manager.security.sanitizer import (
    MODOS_PRIVACIDAD,
    RegistroAuditoriaPrivacidad,
    ResultadoSanitizacion,
    SanitizadorPrivacidad,
)

__all__ = [
    "GestorAutenticacionWeb",
    "MODOS_PRIVACIDAD",
    "ROL_ADMIN",
    "ROL_LECTURA",
    "ROL_OPERADOR",
    "ROLES_VALIDOS",
    "RegistroAuditoriaPrivacidad",
    "ResultadoSanitizacion",
    "SanitizadorPrivacidad",
    "autorizar_ruta",
    "es_ip_loopback",
    "es_peticion_externa",
    "es_peticion_https",
    "es_proxy_local_confiable",
    "rol_requerido_para_ruta",
    "validar_origen_csrf",
]
