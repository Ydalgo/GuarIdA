# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Politica determinista de autorizacion por roles y scopes lectura/escritura (deny-by-default)."""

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

RUTAS_OPERADOR_POST = frozenset({
    "/api/chat",
    "/api/chat/stream",
    "/api/sessions",
    "/api/memory",
    "/api/feedback",
    "/api/asistente_fases",
    "/api/web/search",
    "/api/projects",
    "/api/projects/from-files",
    "/api/projects/files/add",
    "/api/projects/index",
    "/api/rags/save",
    "/api/rags/load",
    "/api/models/tune",
    "/api/models/sweep",
    "/api/models/calibrate-cam",
    "/api/models/auto-calibrate",
    "/api/models/calibrate-precision",
    "/api/embeddings/calibrate",
    "/api/models/archive",
    "/api/models/download",
    "/api/models/import-local",
    "/api/downloads/cancel",
    "/api/models/download-compliant-embeddings",
    "/api/models/download-selected",
    "/api/evaluation/b2-matrix",
    "/api/evaluation/b3-bca",
    "/api/evaluation/b4-projects",
    "/api/evaluation/b3-services",
    "/api/settings/fine-tuning",
    "/api/settings/locale",
    "/api/phases/complete",
    "/api/hardware/redetect",
    "/api/fs/pick",
    "/api/clinica/analizar",
    "/api/clinica/modo",
    "/api/clinica/sesiones",
    "/api/rag/especialidades/aprovisionar",
    "/api/rag/especialidades/documento/estado",
    "/api/rag/especialidades/documento/propio",
    "/api/opencode/sync",
    "/api/coordinador/route",
    "/api/os/permissions/request",
    "/api/analytics/demo-ast",
    "/api/analytics/export-github-metrics",
    "/api/worker/tasks",
})


def rol_requerido_para_ruta(metodo: str, ruta: str) -> str:
    """Devuelve el rol minimo requerido; toda ruta POST no listada exige ROL_ADMIN (deny-by-default)."""
    m = (metodo or "GET").strip().upper()
    if m in ("GET", "HEAD", "OPTIONS"):
        return ROL_LECTURA
    if m == "POST" and ruta in RUTAS_OPERADOR_POST:
        return ROL_OPERADOR
    if (
        m == "POST"
        and ruta.startswith("/api/worker/tasks/")
        and ruta.endswith("/cancel")
        and len(ruta.split("/")) == 6
    ):
        return ROL_OPERADOR
    return ROL_ADMIN


def autorizar_ruta(metodo: str, ruta: str, rol_sesion: str) -> bool:
    """Comprueba si el rol de la sesion alcanza el nivel minimo requerido para la ruta."""
    nivel_sesion = _JERARQUIA_ROLES.get(str(rol_sesion or "").strip(), 0)
    nivel_req = _JERARQUIA_ROLES.get(rol_requerido_para_ruta(metodo, ruta), 99)
    return nivel_sesion >= nivel_req
