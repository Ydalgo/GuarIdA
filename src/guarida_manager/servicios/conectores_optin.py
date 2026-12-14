# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Conectores opt-in de datos SQL solo lectura, DevOps y protocolos (ADR-065)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


_PALABRAS_ESCRITURA_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


def validar_consulta_sql_solo_lectura(sql: str) -> tuple[bool, str]:
    """Valida que una consulta SQL sea estrictamente de solo lectura (SELECT/WITH)."""
    texto = (sql or "").strip()
    if not texto:
        return False, "Consulta SQL vacia."
    sin_punto_final = texto.rstrip(";").strip()
    if ";" in sin_punto_final:
        return False, "No se permiten multiples sentencias SQL."
    if _PALABRAS_ESCRITURA_SQL.search(sin_punto_final):
        return False, "Operacion de escritura o DDL bloqueada en modo solo lectura."
    upper = sin_punto_final.upper()
    if not (upper.startswith("SELECT ") or upper.startswith("WITH ")):
        return False, "Solo se permiten consultas SELECT o CTE WITH ... SELECT."
    return True, "ok"


def ejecutar_sql_solo_lectura_sqlite(
    ruta_db: str | Path,
    sql: str,
    max_filas: int = 100,
) -> dict[str, Any]:
    """Ejecuta una consulta SELECT en SQLite abriendo la base en modo solo lectura."""
    ok, motivo = validar_consulta_sql_solo_lectura(sql)
    if not ok:
        return {"ok": False, "error": motivo, "columnas": [], "filas": [], "truncado": False}

    db_path = Path(ruta_db).resolve()
    if not db_path.is_file():
        return {"ok": False, "error": f"Base de datos no encontrada: {db_path}", "columnas": [], "filas": [], "truncado": False}

    limite = max(1, min(int(max_filas), 1000))
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.execute(sql.strip().rstrip(";"))
        columnas = [desc[0] for desc in (cur.description or [])]
        filas_raw = cur.fetchmany(limite + 1)
        truncado = len(filas_raw) > limite
        filas = [list(r) for r in filas_raw[:limite]]
        return {
            "ok": True,
            "columnas": columnas,
            "filas": filas,
            "truncado": truncado,
        }
    finally:
        conn.close()


def validar_peticion_protocolo_optin(
    protocolo: str,
    destino: str,
    bunker_abierto: bool,
    allowlist: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Aplica politica fail-closed y allowlist para conectores REST/GraphQL/MQTT (ADR-065)."""
    proto = (protocolo or "").strip().lower()
    if proto not in {"rest", "graphql", "mqtt"}:
        return {"permitida": False, "motivo": f"Protocolo no soportado: {proto}"}
    if not bunker_abierto:
        return {"permitida": False, "motivo": "Modo Bunker cerrado: salida de red bloqueada."}

    target = (destino or "").strip()
    if not target:
        return {"permitida": False, "motivo": "Destino vacio."}

    if proto in {"rest", "graphql"}:
        parsed = urlparse(target)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in {"http", "https"} or not host:
            return {"permitida": False, "motivo": "URL invalida para conector REST/GraphQL."}
        if allowlist and host not in {h.lower() for h in allowlist}:
            return {"permitida": False, "motivo": f"Host '{host}' fuera de allowlist."}
    elif proto == "mqtt" and allowlist:
        if not any(target.startswith(pref) for pref in allowlist):
            return {"permitida": False, "motivo": f"Topic MQTT '{target}' fuera de allowlist."}

    return {"permitida": True, "protocolo": proto, "destino": target}
