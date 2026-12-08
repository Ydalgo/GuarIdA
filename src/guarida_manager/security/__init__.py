"""Nucleo de seguridad desacoplado de GuarIdA (privacidad, origen, CSRF y autenticacion web)."""

from guarida_manager.security.authentication import GestorAutenticacionWeb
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
    "RegistroAuditoriaPrivacidad",
    "ResultadoSanitizacion",
    "SanitizadorPrivacidad",
    "es_ip_loopback",
    "es_peticion_externa",
    "es_peticion_https",
    "es_proxy_local_confiable",
    "validar_origen_csrf",
]
