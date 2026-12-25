# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Repositorio SQL reutilizable para consultas repetidas sobre modelos y benchmarks (Fase U4 / IDEA-102)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger("guarida.comun.repositorio_sql")


def listar_estados_modelos(cache: Any) -> dict[str, dict[str, Any]]:
    """Devuelve un mapa `modelo_id -> fila` de la tabla `modelos`."""
    with cache.sesion() as conn:
        filas = conn.execute(
            "SELECT id, repo_hf, filename, estado, motivo_descarte FROM modelos;"
        ).fetchall()
    return {str(r["id"]): dict(r) for r in filas}


def leer_config_hw_optima(
    cache: Any, modelo_id: str, hash_hardware: str
) -> Optional[dict[str, Any]]:
    """Lee la fila optima de `configuraciones_optimas` para un par `(modelo_id, hash_hardware)`."""
    try:
        with cache.sesion() as conn:
            r = conn.execute(
                "SELECT n_gpu_layers, ctx_size, batch_size, kv_cache_tipo, tok_s_medido "
                "FROM configuraciones_optimas WHERE modelo_id = ? AND hash_hardware = ? LIMIT 1;",
                (modelo_id, hash_hardware),
            ).fetchone()
            return dict(r) if r else None
    except Exception as exc:
        logger.debug("No se pudo leer config_hw optima para '%s': %s", modelo_id, exc)
        return None


def actualizar_precision_config_optima(
    cache: Any,
    modelo_id: str,
    hash_hardware: str,
    precision_pct: float,
    desglose_json: str,
    score_general: float,
    velocidad: float,
) -> int:
    """Actualiza metricas de precision, score y velocidad medida en `configuraciones_optimas`."""
    with cache.sesion() as conn:
        cur = conn.execute(
            """
            UPDATE configuraciones_optimas
            SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
            WHERE modelo_id = ? AND hash_hardware = ?;
            """,
            (
                precision_pct,
                desglose_json,
                score_general,
                velocidad,
                velocidad,
                modelo_id,
                hash_hardware,
            ),
        )
        return int(cur.rowcount or 0)


def registrar_sesion_bench_web(
    cache: Any,
    modelo_id: str,
    hash_hardware: str,
    objetivo: str,
    hash_perfil: str,
    args_cfg: dict[str, Any],
    etapa: str,
    score_general: float,
    precision_pct: float,
    ejecuciones: list[dict[str, Any]],
    prefijo_id: str = "cal",
    sha_modelo: str = "calibracion_web",
) -> str:
    """Registra una sesion completa en `bench_sesiones`, `bench_configs` y `bench_ejecuciones`."""
    ahora_iso = datetime.now(timezone.utc).isoformat()
    ses_id = f"{prefijo_id}_{uuid.uuid4().hex[:8]}"
    cfg_id = f"{ses_id}_cfg"
    try:
        with cache.sesion() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                (modelo_id, "local", f"{modelo_id}.gguf", "", "descargado"),
            )
            conn.execute(
                """
                INSERT INTO bench_sesiones (
                    id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                    version_build, hash_perfil_barrido, hash_perfil_bateria,
                    objetivo, estado, inicio, fin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ses_id, modelo_id, sha_modelo, hash_hardware, "llama-server",
                    "b12823", hash_perfil, hash_perfil,
                    objetivo, "completada", ahora_iso, ahora_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO bench_configs (
                    id, sesion_id, hash_config, args_json, etapa, estado,
                    ram_pico_mb, vram_pico_mb, score, precision_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    cfg_id, ses_id, uuid.uuid4().hex[:12],
                    json.dumps(args_cfg, ensure_ascii=False),
                    etapa, "ok", 0.0, 0.0, score_general, precision_pct,
                ),
            )
            for ej in ejecuciones:
                conn.execute(
                    """
                    INSERT INTO bench_ejecuciones (
                        config_id, escenario, rep, es_calentamiento,
                        prompt_n, predicted_n, pp_tok_s, tg_tok_s,
                        ttft_ms, latencia_total_ms, exito, calidad_pct,
                        temperatura_c, pausa_termica_s
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        cfg_id,
                        str(ej.get("escenario") or objetivo),
                        int(ej.get("rep") or 1),
                        int(ej.get("es_calentamiento") or 0),
                        int(ej.get("prompt_n") or 0),
                        int(ej.get("predicted_n") or 0),
                        float(ej.get("pp_tok_s") or 0.0),
                        float(ej.get("tg_tok_s") or 0.0),
                        float(ej.get("ttft_ms") or 0.0),
                        float(ej.get("latencia_total_ms") or 0.0),
                        int(ej.get("exito", 1)),
                        float(ej.get("calidad_pct") if ej.get("calidad_pct") is not None else precision_pct),
                        ej.get("temperatura_c"),
                        float(ej.get("pausa_termica_s") or 0.0),
                    ),
                )
    except Exception as exc:
        logger.debug("No se pudo registrar sesion bench '%s' para '%s': %s", ses_id, modelo_id, exc)
    return ses_id
