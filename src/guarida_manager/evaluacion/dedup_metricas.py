# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Deduplicacion de metricas_especialidades.db por ultima ejecucion valida (F9)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Optional


def obtener_ultimas_metricas_deduplicadas(
    db_path: Path | str,
    *,
    modelo_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Devuelve solo la ultima ejecucion valida por (modelo_id, especialidad, temperatura)."""
    p = Path(db_path)
    if not p.exists():
        return []
    where = "WHERE modelo_id = ?" if modelo_id else ""
    params: tuple[Any, ...] = (modelo_id,) if modelo_id else ()
    query = f"""
        SELECT m.*
        FROM metricas_especialidades m
        INNER JOIN (
            SELECT modelo_id, especialidad, COALESCE(temperatura, -1.0) AS temp_k, MAX(id) AS max_id
            FROM metricas_especialidades
            {where}
            GROUP BY modelo_id, especialidad, COALESCE(temperatura, -1.0)
        ) u ON m.id = u.max_id
        ORDER BY m.modelo_id, m.especialidad, m.temperatura
    """
    with closing(sqlite3.connect(str(p))) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]
