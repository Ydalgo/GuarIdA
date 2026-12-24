# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers de calibracion y evaluacion extraidos de `web/server.py`."""

from __future__ import annotations

import logging
from typing import Any, Optional

from guarida_manager.comun.metricas import TEMPERATURAS_BARRIDO_DEFECTO

logger = logging.getLogger("guarida.web.calibracion")


def resolver_plan_especialidades(
    capa: Optional[str] = "rapida",
    temperaturas: Optional[list[float]] = None,
) -> tuple[str, list[float]]:
    """Normaliza capa ('rapida'|'profunda') y lista de temperaturas de barrido."""
    capa_norm = "profunda" if str(capa or "rapida").strip().lower() == "profunda" else "rapida"
    if temperaturas:
        return capa_norm, [round(float(t), 2) for t in temperaturas]
    if capa_norm == "profunda":
        return capa_norm, list(TEMPERATURAS_BARRIDO_DEFECTO)
    return capa_norm, [0.1]


def obtener_config_hw_optima(cache: Any, modelo_id: str, hash_hardware: str) -> dict[str, Any]:
    """Lee la configuracion hardware ganadora para adjuntarla a metricas SQLite."""
    opt_row: Optional[dict[str, Any]] = None
    try:
        with cache.sesion() as conn:
            r = conn.execute(
                "SELECT n_gpu_layers, ctx_size, batch_size, kv_cache_tipo, tok_s_medido "
                "FROM configuraciones_optimas WHERE modelo_id = ? AND hash_hardware = ? LIMIT 1;",
                (modelo_id, hash_hardware),
            ).fetchone()
            if r:
                opt_row = dict(r)
    except Exception as exc:
        logger.debug(f"No se pudo leer config_hw optima para '{modelo_id}': {exc}")
    return {
        "hash_hardware": hash_hardware,
        "ngl": (opt_row or {}).get("n_gpu_layers"),
        "ctx_size": (opt_row or {}).get("ctx_size"),
        "batch_size": (opt_row or {}).get("batch_size"),
        "kv_cache_tipo": (opt_row or {}).get("kv_cache_tipo"),
        "tok_s_barrido": (opt_row or {}).get("tok_s_medido"),
    }
