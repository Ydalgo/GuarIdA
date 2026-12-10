# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Rutas HTTP de autenticacion y tunel remoto."""

from http import HTTPStatus
from typing import Any


def manejar_login_post(handler: Any, dreno_fn: Any) -> None:
    """Procesa POST /api/auth/login con rate-limit previo a la lectura del cuerpo."""
    ctrl = handler.controlador
    ip_cli = str((handler.client_address or ("",))[0] or "")
    if not ctrl.permite_intento_auth(ip_cli):
        dreno_fn()
        handler._enviar_json(
            HTTPStatus.TOO_MANY_REQUESTS,
            {"error": "Demasiados intentos fallidos. Espera 60 segundos."},
        )
        return
    body = handler._leer_json_body(max_bytes=64_000)
    token = str(body.get("token") or "")
    rol = ctrl.resolver_rol_token(token)
    if not rol:
        ctrl.registrar_resultado_auth(ip_cli, False)
        handler._enviar_json(HTTPStatus.UNAUTHORIZED, {"error": "Código de acceso incorrecto."})
        return
    ctrl.registrar_resultado_auth(ip_cli, True)
    firma = ctrl.firma_cookie_remota(token.strip(), rol=rol)
    handler._enviar_json(
        HTTPStatus.OK,
        {"autenticado": True, "rol": rol},
        cabeceras_extra=[("Set-Cookie", handler._construir_cookie_auth(firma))],
    )


def manejar_get(handler: Any, ruta: str, qs: dict[str, list[str]]) -> bool:
    if ruta == "/api/tunnel/status":
        handler._enviar_json(HTTPStatus.OK, handler.controlador.estado_tunel_remoto())
        return True
    return False


def manejar_post(handler: Any, ruta: str, body: dict[str, Any]) -> bool:
    ctrl = handler.controlador
    if ruta == "/api/tunnel/start":
        handler._enviar_json(HTTPStatus.OK, ctrl.iniciar_tunel_remoto())
        return True
    if ruta == "/api/tunnel/stop":
        handler._enviar_json(HTTPStatus.OK, ctrl.detener_tunel_remoto())
        return True
    return False
