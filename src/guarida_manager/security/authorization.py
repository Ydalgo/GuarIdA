"""Politica determinista de autorizacion por roles y scopes lectura/escritura."""

from __future__ import annotations

ROL_LECTURA = "solo_lectura"
ROL_OPERADOR = "operador"
ROL_ADMIN = "admin"

ROLES_VALIDOS = (ROL_LECTURA, ROL_OPERADOR, ROL_ADMIN)

_JERARQUIA_ROLES = {
    ROL_LECTURA: 1,
    ROL_OPERADOR: 2,
    ROL_ADMIN: 3,
}

RUTAS_ADMIN_POST = frozenset({
    "/api/bunker/mode",
    "/api/paths",
    "/api/tunnel/start",
    "/api/tunnel/stop",
    "/api/tools/download",
    "/api/updates/apply",
    "/api/agents/run",
    "/api/gtm/configure",
    "/api/gtm/exec",
    "/api/os/permissions/approve",
    "/api/server/start",
    "/api/server/stop",
    "/api/web/close",
    "/api/community/share",
    "/api/privacy",
})


def rol_requerido_para_ruta(metodo: str, ruta: str) -> str:
    """Devuelve el rol minimo requerido para operar sobre un metodo y ruta HTTP."""
    m = (metodo or "GET").strip().upper()
    if m in ("GET", "HEAD", "OPTIONS"):
        return ROL_LECTURA
    if m == "DELETE":
        return ROL_ADMIN
    if m == "POST":
        if ruta in RUTAS_ADMIN_POST:
            return ROL_ADMIN
        return ROL_OPERADOR
    return ROL_ADMIN


def autorizar_ruta(metodo: str, ruta: str, rol_sesion: str) -> bool:
    """Comprueba si el rol de la sesion alcanza el nivel minimo requerido para la ruta."""
    nivel_sesion = _JERARQUIA_ROLES.get(str(rol_sesion or "").strip(), 0)
    nivel_req = _JERARQUIA_ROLES.get(rol_requerido_para_ruta(metodo, ruta), 99)
    return nivel_sesion >= nivel_req
