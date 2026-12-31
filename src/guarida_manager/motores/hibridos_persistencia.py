# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Persistencia SQLite de stacks hibridos posicionales HYB2/HYB3 con deltas reales (F7)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS hibridos_embeddings_hist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_hyb TEXT NOT NULL,
            orden_modelos_json TEXT NOT NULL,
            metodo TEXT NOT NULL,
            recall3_pct REAL,
            mrr_pct REAL,
            delta_recall3 REAL,
            delta_mrr REAL,
            coste_ram_mb REAL,
            coste_latencia_ms REAL,
            mejor_individual_id TEXT,
            timestamp_utc TEXT NOT NULL
        )
        """
    )


def formatear_codigo_hibrido(ids_ordenados: list[str], metodo: str = "rrf") -> str:
    """Preserva el orden posicional (HYB2[A>B] != HYB2[B>A])."""
    limpios = [str(x).strip() for x in ids_ordenados if str(x).strip()]
    if len(limpios) < 2:
        raise ValueError("Un stack hibrido requiere al menos 2 modelos.")
    return f"HYB{len(limpios)}[{'>'.join(limpios)}] ({metodo})"


def registrar_evaluacion_hibrido(
    db_path: Path | str,
    ids_ordenados: list[str],
    *,
    metodo: str = "rrf",
    recall3_pct: float,
    mrr_pct: float,
    base_recall3_pct: float,
    base_mrr_pct: float,
    coste_ram_mb: float = 0.0,
    coste_latencia_ms: float = 0.0,
    mejor_individual_id: str = "",
) -> dict[str, Any]:
    """Guarda una evaluacion HYB2/HYB3 y calcula deltas frente al mejor individual."""
    codigo = formatear_codigo_hibrido(ids_ordenados, metodo=metodo)
    d_r3 = round(float(recall3_pct) - float(base_recall3_pct), 2)
    d_mrr = round(float(mrr_pct) - float(base_mrr_pct), 2)
    ts = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(str(db_path))) as conn:
        _ensure_schema(conn)
        cur = conn.execute(
            """
            INSERT INTO hibridos_embeddings_hist (
                codigo_hyb, orden_modelos_json, metodo,
                recall3_pct, mrr_pct, delta_recall3, delta_mrr,
                coste_ram_mb, coste_latencia_ms, mejor_individual_id, timestamp_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                codigo,
                json.dumps(list(ids_ordenados)),
                str(metodo),
                float(recall3_pct),
                float(mrr_pct),
                d_r3,
                d_mrr,
                float(coste_ram_mb),
                float(coste_latencia_ms),
                str(mejor_individual_id),
                ts,
            ),
        )
        conn.commit()
        row_id = cur.lastrowid
    return {
        "id": row_id,
        "codigo_hyb": codigo,
        "delta_recall3": d_r3,
        "delta_mrr": d_mrr,
        "coste_ram_mb": float(coste_ram_mb),
        "coste_latencia_ms": float(coste_latencia_ms),
        "timestamp_utc": ts,
    }


def listar_hibridos_registrados(
    db_path: Path | str,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Devuelve las evaluaciones mas recientes de stacks hibridos."""
    p = Path(db_path)
    if not p.exists():
        return []
    with closing(sqlite3.connect(str(p))) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_schema(conn)
        rows = conn.execute(
            "SELECT * FROM hibridos_embeddings_hist ORDER BY id DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
    return [dict(r) for r in rows]
