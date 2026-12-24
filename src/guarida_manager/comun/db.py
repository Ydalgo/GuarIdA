# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers compartidos de conexion y migracion segura para SQLite WAL."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator


@contextmanager
def conexion_sqlite_wal(
    ruta_db: str | Path,
    timeout_s: float = 15.0,
) -> Generator[sqlite3.Connection, None, None]:
    """Abre una conexion SQLite con `WAL`, `Row`, `commit` automatico y cierre seguro."""
    ruta = Path(ruta_db)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(ruta), timeout=timeout_s)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        yield conn
        conn.commit()
    finally:
        conn.close()


def asegurar_columnas(
    conn: sqlite3.Connection,
    tabla: str,
    definiciones: dict[str, str],
) -> list[str]:
    """Anade columnas faltantes con `ALTER TABLE` de forma idempotente."""
    existentes = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({tabla});").fetchall()}
    anadidas: list[str] = []
    for col, tipo_sql in definiciones.items():
        if col not in existentes:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} {tipo_sql};")
            anadidas.append(col)
    return anadidas
