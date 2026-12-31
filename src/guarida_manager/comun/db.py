# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers compartidos de conexion y migracion segura para SQLite WAL."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator
from urllib.parse import quote


def _abrir_sqlite_ro_uri(ruta: Path, timeout_s: float = 0.5, immutable: bool = False) -> sqlite3.Connection:
    """Abre una BD SQLite en modo solo lectura via URI (con opcion immutable=1 para sandbox/WAL)."""
    ruta_posix = ruta.resolve().as_posix()
    params = "mode=ro&immutable=1" if immutable else "mode=ro"
    uri = f"file:{quote(ruta_posix, safe='/:')}?{params}"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout_s)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def conectar_sqlite_lectura_segura(
    ruta_db: str | Path,
    timeout_s: float = 0.5,
) -> Generator[sqlite3.Connection, None, None]:
    """Abre SQLite en solo lectura con fallback `?mode=ro&immutable=1` si WAL no puede abrir `-shm`."""
    ruta = Path(ruta_db)
    conn: sqlite3.Connection | None = None
    try:
        conn = _abrir_sqlite_ro_uri(ruta, timeout_s=timeout_s, immutable=False)
        # Fuerza una lectura minima para detectar si WAL falla por falta de permisos sobre -shm
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1;").fetchall()
    except sqlite3.OperationalError:
        if conn is not None:
            conn.close()
        conn = _abrir_sqlite_ro_uri(ruta, timeout_s=timeout_s, immutable=True)
    except Exception:
        if conn is not None:
            conn.close()
        raise
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def conexion_sqlite_wal(
    ruta_db: str | Path,
    timeout_s: float = 15.0,
    solo_lectura_fallback: bool = False,
) -> Generator[sqlite3.Connection, None, None]:
    """Abre una conexion SQLite con `WAL`, `Row`, `commit` automatico y cierre seguro.

    Si `solo_lectura_fallback=True` y el entorno es de solo lectura o sandbox (WAL no
    puede crear `-shm`), cae a una conexion `?mode=ro&immutable=1` sin abortar lecturas.
    """
    ruta = Path(ruta_db)
    en_solo_lectura = False
    conn: sqlite3.Connection | None = None
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(ruta), timeout=timeout_s)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
    except (sqlite3.OperationalError, OSError):
        if conn is not None:
            conn.close()
            conn = None
        if not solo_lectura_fallback or not ruta.exists():
            raise
        conn = _abrir_sqlite_ro_uri(ruta, timeout_s=min(timeout_s, 0.5), immutable=True)
        en_solo_lectura = True
    except Exception:
        if conn is not None:
            conn.close()
        raise
    try:
        yield conn
        if not en_solo_lectura:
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
