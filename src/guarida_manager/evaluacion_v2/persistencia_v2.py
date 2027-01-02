# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Base de datos SQLite limpia y aislada para Evaluacion v2 ('datos/evaluacion_v2.db').

Regla de oro: ningun dato dudoso de v1 entra aqui. Todo registro lleva trazabilidad
de version_bateria='v2_estricta', version_motor, hash_hardware, seeds y validacion estricta.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
from guarida_manager.evaluacion_v2.cam_v2 import ResumenCAMv2
from guarida_manager.evaluacion_v2.contrato import (
    VERSION_BATERIA_V2,
    ResultadoEspecialidadV2,
)
from guarida_manager.evaluacion_v2.embeddings_v2 import ResultadoEmbeddingV2

RUTA_DB_EVALUACION_V2_DEFECTO = DIRECTORIO_RAIZ_GUARIDA / "evaluacion_v2.db"


class AlmacenEvaluacionV2:
    """Almacenamiento SQLite limpio, deduplicado y estricto para v2_estricta."""

    def __init__(self, ruta_db: Path | str | None = None) -> None:
        self.ruta_db = Path(ruta_db) if ruta_db is not None else RUTA_DB_EVALUACION_V2_DEFECTO
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        self._inicializar_esquema()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.ruta_db), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _inicializar_esquema(self) -> None:
        with closing(self._conectar()) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS v2_especialidades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    modelo_id TEXT NOT NULL,
                    sha256_modelo TEXT NOT NULL,
                    version_motor TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    especialidad TEXT NOT NULL,
                    modalidad TEXT NOT NULL,
                    pipeline_tag_hf TEXT NOT NULL,
                    clase_verificador TEXT NOT NULL,
                    modo_ejecucion TEXT NOT NULL,
                    temperatura REAL NOT NULL,
                    nivel_techo INTEGER NOT NULL,
                    score_bruto REAL NOT NULL,
                    estabilidad_pass_k REAL NOT NULL,
                    score_fiable REAL NOT NULL,
                    tasa_fallos_criticos REAL NOT NULL,
                    casos_ejecutados INTEGER NOT NULL,
                    casos_ok INTEGER NOT NULL,
                    seeds_json TEXT NOT NULL,
                    desglose_niveles_json TEXT NOT NULL,
                    tok_s_mediana REAL NOT NULL,
                    ttft_p95_ms REAL NOT NULL,
                    vram_pico_mb REAL NOT NULL,
                    config_hw_json TEXT NOT NULL,
                    version_bateria TEXT NOT NULL,
                    es_valido_ranking INTEGER NOT NULL,
                    timestamp_utc TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_v2_esp_modelo ON v2_especialidades(modelo_id, especialidad, id DESC);

                CREATE TABLE IF NOT EXISTS v2_cam (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    modelo_id TEXT NOT NULL,
                    sha256_modelo TEXT NOT NULL,
                    version_motor TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    temperatura_precision REAL NOT NULL,
                    temperatura_equilibrada REAL NOT NULL,
                    temperatura_creativa REAL NOT NULL,
                    umbral_degradacion_temp REAL,
                    holdout_score_fiable REAL NOT NULL,
                    holdout_pass_k REAL NOT NULL,
                    curva_temperatura_json TEXT NOT NULL,
                    seeds_calibracion_json TEXT NOT NULL,
                    seeds_holdout_json TEXT NOT NULL,
                    version_bateria TEXT NOT NULL,
                    es_valido_ranking INTEGER NOT NULL,
                    timestamp_utc TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_v2_cam_modelo ON v2_cam(modelo_id, id DESC);

                CREATE TABLE IF NOT EXISTS v2_embeddings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    modelo_id TEXT NOT NULL,
                    sha256_modelo TEXT NOT NULL,
                    version_motor TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    top1_pct REAL NOT NULL,
                    recall3_pct REAL NOT NULL,
                    recall5_pct REAL NOT NULL,
                    mrr_pct REAL NOT NULL,
                    ndcg5_pct REAL NOT NULL,
                    idioma_pct REAL NOT NULL,
                    codigo_pct REAL NOT NULL,
                    hard_negatives_pct REAL NOT NULL,
                    negacion_pct REAL NOT NULL,
                    contexto_largo_pct REAL NOT NULL,
                    margen_hard_negative REAL NOT NULL,
                    score_calidad_puro REAL NOT NULL,
                    dimensiones INTEGER NOT NULL,
                    latencia_p50_ms REAL NOT NULL,
                    latencia_p95_ms REAL NOT NULL,
                    frag_por_s REAL NOT NULL,
                    seeds_json TEXT NOT NULL,
                    version_bateria TEXT NOT NULL,
                    es_valido_ranking INTEGER NOT NULL,
                    timestamp_utc TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_v2_emb_modelo ON v2_embeddings(modelo_id, id DESC);

                CREATE TABLE IF NOT EXISTS v2_perfil_global_motor (
                    sha256_binario TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    motor_id TEXT NOT NULL,
                    version_motor TEXT NOT NULL,
                    backend_ganador TEXT NOT NULL,
                    threads_optimos INTEGER NOT NULL,
                    flags_soportados_json TEXT NOT NULL,
                    flags_descartados_json TEXT NOT NULL,
                    mediciones_backends_json TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    PRIMARY KEY (sha256_binario, hash_hardware, motor_id)
                );

                CREATE TABLE IF NOT EXISTS v2_multimodal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    modelo_id TEXT NOT NULL,
                    sha256_modelo TEXT NOT NULL,
                    version_motor TEXT NOT NULL,
                    hash_hardware TEXT NOT NULL,
                    modalidad TEXT NOT NULL,
                    pipeline_tag_hf TEXT NOT NULL,
                    nivel_techo INTEGER NOT NULL,
                    score_fiable REAL NOT NULL,
                    estabilidad_pass_k REAL NOT NULL,
                    metricas_json TEXT NOT NULL,
                    seeds_json TEXT NOT NULL,
                    version_bateria TEXT NOT NULL,
                    es_valido_ranking INTEGER NOT NULL,
                    timestamp_utc TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_v2_mm_mod ON v2_multimodal(modalidad, modelo_id, id DESC);
                """
            )
            self._migrar_columnas_v2(conn)
            conn.commit()

    @staticmethod
    def _migrar_columnas_v2(conn: sqlite3.Connection) -> None:
        """Migracion idempotente de columnas trazables (run_id, estado, RAM, TTFT, CAM, perfil_completo)."""
        migraciones = {
            "v2_especialidades": [
                ("run_id", "TEXT NOT NULL DEFAULT ''"),
                ("estado_evaluacion", "TEXT NOT NULL DEFAULT 'cribado_completo'"),
                ("cobertura_niveles", "INTEGER NOT NULL DEFAULT 0"),
                ("ram_pico_mb", "REAL NOT NULL DEFAULT 0.0"),
                ("latencia_total_p95_ms", "REAL NOT NULL DEFAULT 0.0"),
                ("ttft_es_real", "INTEGER NOT NULL DEFAULT 0"),
                ("contexto_efectivo_tokens", "INTEGER"),
            ],
            "v2_cam": [
                ("run_id", "TEXT NOT NULL DEFAULT ''"),
                ("estado_cam", "TEXT NOT NULL DEFAULT 'validado'"),
                ("min_p_tecnica", "REAL"),
                ("min_p_creativa", "REAL DEFAULT 0.05"),
                ("diferencia_demostrada", "INTEGER NOT NULL DEFAULT 1"),
            ],
            "v2_perfil_global_motor": [
                ("perfil_completo", "INTEGER NOT NULL DEFAULT 1"),
            ],
        }
        for tabla, cols_nuevas in migraciones.items():
            existentes = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
            for col_nom, ddl in cols_nuevas:
                if col_nom not in existentes:
                    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {col_nom} {ddl}")

    @staticmethod
    def _validar_integridad(
        version_bateria: str,
        version_motor: str,
        hash_hardware: str,
        seeds: list[int],
        *,
        exigir_min_seeds: bool = True,
    ) -> None:
        if version_bateria != VERSION_BATERIA_V2:
            raise ValueError(f"Solo se admiten registros '{VERSION_BATERIA_V2}' en evaluacion_v2.db.")
        if not str(version_motor or "").strip():
            raise ValueError("Falta 'version_motor' verificada: dato rechazado en evaluacion_v2.db.")
        if not str(hash_hardware or "").strip():
            raise ValueError("Falta 'hash_hardware': dato rechazado en evaluacion_v2.db.")
        if exigir_min_seeds and len(seeds or []) < 2:
            raise ValueError("Se exigen al menos 2 seeds para guardar resultados fiables en v2.")

    def guardar_especialidad(self, res: ResultadoEspecialidadV2) -> int:
        self._validar_integridad(
            res.version_bateria,
            res.version_motor,
            res.hash_hardware,
            res.seeds_usadas,
            exigir_min_seeds=bool(res.es_valido_ranking),
        )
        with closing(self._conectar()) as conn:
            cur = conn.execute(
                """
                INSERT INTO v2_especialidades (
                    modelo_id, sha256_modelo, version_motor, hash_hardware,
                    especialidad, modalidad, pipeline_tag_hf, clase_verificador, modo_ejecucion,
                    temperatura, nivel_techo, score_bruto, estabilidad_pass_k, score_fiable,
                    tasa_fallos_criticos, casos_ejecutados, casos_ok, seeds_json,
                    desglose_niveles_json, tok_s_mediana, ttft_p95_ms, vram_pico_mb,
                    ram_pico_mb, latencia_total_p95_ms, ttft_es_real, run_id,
                    estado_evaluacion, cobertura_niveles, contexto_efectivo_tokens,
                    config_hw_json, version_bateria, es_valido_ranking, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    res.modelo_id, res.sha256_modelo, res.version_motor, res.hash_hardware,
                    res.especialidad, res.modalidad, res.pipeline_tag_hf, res.clase_verificador, res.modo_ejecucion,
                    res.temperatura, res.nivel_techo, res.score_bruto, res.estabilidad_pass_k, res.score_fiable,
                    res.tasa_fallos_criticos, res.casos_ejecutados, res.casos_ok, json.dumps(res.seeds_usadas),
                    json.dumps(res.desglose_niveles), res.tok_s_mediana, res.ttft_p95_ms, res.vram_pico_mb,
                    res.ram_pico_mb, res.latencia_total_p95_ms, 1 if res.ttft_es_real else 0, res.run_id,
                    res.estado_evaluacion, int(res.cobertura_niveles), res.contexto_efectivo_tokens,
                    json.dumps(res.config_hw), res.version_bateria, 1 if res.es_valido_ranking else 0, res.timestamp_utc,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def guardar_cam(self, res: ResumenCAMv2) -> int:
        self._validar_integridad(res.version_bateria, res.version_motor, res.hash_hardware, res.seeds_calibracion)
        with closing(self._conectar()) as conn:
            cur = conn.execute(
                """
                INSERT INTO v2_cam (
                    modelo_id, sha256_modelo, version_motor, hash_hardware,
                    temperatura_precision, temperatura_equilibrada, temperatura_creativa,
                    umbral_degradacion_temp, holdout_score_fiable, holdout_pass_k,
                    curva_temperatura_json, seeds_calibracion_json, seeds_holdout_json,
                    run_id, estado_cam, min_p_tecnica, min_p_creativa, diferencia_demostrada,
                    version_bateria, es_valido_ranking, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    res.modelo_id, res.sha256_modelo, res.version_motor, res.hash_hardware,
                    res.temperatura_precision, res.temperatura_equilibrada, res.temperatura_creativa,
                    res.umbral_degradacion_temp, res.holdout_score_fiable, res.holdout_pass_k,
                    json.dumps(res.curva_temperatura), json.dumps(res.seeds_calibracion),
                    json.dumps(res.seeds_holdout), res.run_id, res.estado_cam,
                    res.min_p_tecnica, res.min_p_creativa, 1 if res.diferencia_demostrada else 0,
                    res.version_bateria, 1 if res.es_valido_ranking else 0, res.timestamp_utc,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def guardar_embedding(self, res: ResultadoEmbeddingV2) -> int:
        self._validar_integridad(res.version_bateria, res.version_motor, res.hash_hardware, res.seeds_usadas)
        with closing(self._conectar()) as conn:
            cur = conn.execute(
                """
                INSERT INTO v2_embeddings (
                    modelo_id, sha256_modelo, version_motor, hash_hardware,
                    top1_pct, recall3_pct, recall5_pct, mrr_pct, ndcg5_pct,
                    idioma_pct, codigo_pct, hard_negatives_pct, negacion_pct, contexto_largo_pct,
                    margen_hard_negative, score_calidad_puro, dimensiones,
                    latencia_p50_ms, latencia_p95_ms, frag_por_s, seeds_json,
                    version_bateria, es_valido_ranking, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    res.modelo_id, res.sha256_modelo, res.version_motor, res.hash_hardware,
                    res.top1_pct, res.recall3_pct, res.recall5_pct, res.mrr_pct, res.ndcg5_pct,
                    res.idioma_pct, res.codigo_pct, res.hard_negatives_pct, res.negacion_pct, res.contexto_largo_pct,
                    res.margen_hard_negative, res.score_calidad_puro, res.dimensiones,
                    res.latencia_p50_ms, res.latencia_p95_ms, res.frag_por_s, json.dumps(res.seeds_usadas),
                    res.version_bateria, 1 if res.es_valido_ranking else 0, res.timestamp_utc,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def guardar_perfil_global_motor(
        self,
        *,
        sha256_binario: str,
        hash_hardware: str,
        motor_id: str,
        version_motor: str,
        backend_ganador: str,
        threads_optimos: int,
        flags_soportados: list[str],
        flags_descartados: list[str],
        mediciones_backends: list[dict[str, Any]],
        timestamp_utc: str,
        perfil_completo: bool = True,
    ) -> None:
        """Guarda parametros globales del binario+hardware (distinguiendo perfil completo vs parcial)."""
        with closing(self._conectar()) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO v2_perfil_global_motor (
                    sha256_binario, hash_hardware, motor_id, version_motor,
                    backend_ganador, threads_optimos, flags_soportados_json,
                    flags_descartados_json, mediciones_backends_json, perfil_completo, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sha256_binario, hash_hardware, motor_id, version_motor,
                    backend_ganador, int(threads_optimos), json.dumps(flags_soportados),
                    json.dumps(flags_descartados), json.dumps(mediciones_backends),
                    1 if perfil_completo else 0, timestamp_utc,
                ),
            )
            conn.commit()

    def obtener_perfil_global_motor(
        self, sha256_binario: str, hash_hardware: str, motor_id: str = "llama-server"
    ) -> dict[str, Any] | None:
        with closing(self._conectar()) as conn:
            row = conn.execute(
                "SELECT * FROM v2_perfil_global_motor WHERE sha256_binario = ? AND hash_hardware = ? AND motor_id = ?",
                (sha256_binario, hash_hardware, motor_id),
            ).fetchone()
            return dict(row) if row else None

    def obtener_ultimas_especialidades(
        self,
        modelo_id: str | None = None,
        *,
        modo_ejecucion: str | None = None,
        solo_validos: bool = True,
    ) -> list[dict[str, Any]]:
        """Devuelve la ultima ejecucion deduplicada por (modelo_id, especialidad), filtrable por modo."""
        filtros: list[str] = []
        params: list[Any] = []
        if solo_validos:
            filtros.append("es_valido_ranking = 1")
        if modelo_id:
            filtros.append("modelo_id = ?")
            params.append(modelo_id)
        if modo_ejecucion:
            filtros.append("modo_ejecucion = ?")
            params.append(modo_ejecucion)
        where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
        sql = f"""
            SELECT e.* FROM v2_especialidades e
            INNER JOIN (
                SELECT modelo_id, especialidad, MAX(id) AS max_id
                FROM v2_especialidades
                {where}
                GROUP BY modelo_id, especialidad
            ) u ON e.id = u.max_id
            ORDER BY e.score_fiable DESC, e.tok_s_mediana DESC
        """
        with closing(self._conectar()) as conn:
            return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    def obtener_ultimos_cam(
        self,
        modelo_id: str | None = None,
        *,
        solo_validos: bool = True,
    ) -> list[dict[str, Any]]:
        """Devuelve la ultima calibracion CAM v2 por modelo (filtrable por validez hold-out)."""
        filtros: list[str] = []
        params: list[Any] = []
        if solo_validos:
            filtros.append("es_valido_ranking = 1")
        if modelo_id:
            filtros.append("modelo_id = ?")
            params.append(modelo_id)
        where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
        sql = f"""
            SELECT c.* FROM v2_cam c
            INNER JOIN (
                SELECT modelo_id, MAX(id) AS max_id
                FROM v2_cam
                {where}
                GROUP BY modelo_id
            ) u ON c.id = u.max_id
            ORDER BY c.holdout_score_fiable DESC
        """
        with closing(self._conectar()) as conn:
            return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    def obtener_ultimos_embeddings(self, modelo_id: str | None = None) -> list[dict[str, Any]]:
        """Devuelve la ultima evaluacion Embeddings v2 valida por modelo."""
        where = "WHERE es_valido_ranking = 1" + (" AND modelo_id = ?" if modelo_id else "")
        params: tuple[Any, ...] = (modelo_id,) if modelo_id else ()
        sql = f"""
            SELECT e.* FROM v2_embeddings e
            INNER JOIN (
                SELECT modelo_id, MAX(id) AS max_id
                FROM v2_embeddings
                {where}
                GROUP BY modelo_id
            ) u ON e.id = u.max_id
            ORDER BY e.score_calidad_puro DESC, e.frag_por_s DESC
        """
        with closing(self._conectar()) as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def guardar_multimodal(
        self,
        *,
        modelo_id: str,
        sha256_modelo: str,
        version_motor: str,
        hash_hardware: str,
        modalidad: str,
        pipeline_tag_hf: str,
        nivel_techo: int,
        score_fiable: float,
        estabilidad_pass_k: float,
        metricas: dict[str, Any],
        seeds_usadas: list[int],
        version_bateria: str = VERSION_BATERIA_V2,
        es_valido_ranking: bool = True,
        timestamp_utc: str = "",
    ) -> int:
        """Persiste una evaluacion multimodal v2 verificada en la tabla v2_multimodal."""
        self._validar_integridad(version_bateria, version_motor, hash_hardware, seeds_usadas)
        with closing(self._conectar()) as conn:
            cur = conn.execute(
                """
                INSERT INTO v2_multimodal (
                    modelo_id, sha256_modelo, version_motor, hash_hardware,
                    modalidad, pipeline_tag_hf, nivel_techo, score_fiable,
                    estabilidad_pass_k, metricas_json, seeds_json,
                    version_bateria, es_valido_ranking, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    modelo_id,
                    sha256_modelo,
                    version_motor,
                    hash_hardware,
                    modalidad,
                    pipeline_tag_hf,
                    int(nivel_techo),
                    float(score_fiable),
                    float(estabilidad_pass_k),
                    json.dumps(metricas, ensure_ascii=False),
                    json.dumps(seeds_usadas),
                    version_bateria,
                    1 if es_valido_ranking else 0,
                    timestamp_utc,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def obtener_ultimos_multimodales(
        self, modalidad: str | None = None, modelo_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Devuelve la ultima evaluacion multimodal v2 valida por (modelo_id, modalidad)."""
        filtros = ["es_valido_ranking = 1"]
        params: list[Any] = []
        if modalidad:
            filtros.append("modalidad = ?")
            params.append(modalidad)
        if modelo_id:
            filtros.append("modelo_id = ?")
            params.append(modelo_id)
        where = "WHERE " + " AND ".join(filtros)
        sql = f"""
            SELECT m.* FROM v2_multimodal m
            INNER JOIN (
                SELECT modelo_id, modalidad, MAX(id) AS max_id
                FROM v2_multimodal
                {where}
                GROUP BY modelo_id, modalidad
            ) u ON m.id = u.max_id
            ORDER BY m.score_fiable DESC, m.id DESC
        """
        with closing(self._conectar()) as conn:
            return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    def obtener_ultimo_perfil_global_motor(
        self, hash_hardware: str | None = None, motor_id: str = "llama-server"
    ) -> dict[str, Any] | None:
        """Devuelve el ultimo perfil global de binario registrado (para detectar cambios tras update)."""
        with closing(self._conectar()) as conn:
            if hash_hardware:
                row = conn.execute(
                    """
                    SELECT * FROM v2_perfil_global_motor
                    WHERE hash_hardware = ? AND motor_id = ?
                    ORDER BY timestamp_utc DESC LIMIT 1
                    """,
                    (hash_hardware, motor_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM v2_perfil_global_motor
                    WHERE motor_id = ?
                    ORDER BY timestamp_utc DESC LIMIT 1
                    """,
                    (motor_id,),
                ).fetchone()
            return dict(row) if row else None

    def obtener_resumen_conteos(self) -> dict[str, int]:
        """Conteo rapido de registros validos en evaluacion_v2.db."""
        with closing(self._conectar()) as conn:
            esp = conn.execute("SELECT COUNT(*) FROM v2_especialidades WHERE es_valido_ranking = 1").fetchone()[0]
            esp_mod = conn.execute("SELECT COUNT(DISTINCT modelo_id) FROM v2_especialidades WHERE es_valido_ranking = 1").fetchone()[0]
            cam = conn.execute("SELECT COUNT(DISTINCT modelo_id) FROM v2_cam WHERE es_valido_ranking = 1").fetchone()[0]
            emb = conn.execute("SELECT COUNT(DISTINCT modelo_id) FROM v2_embeddings WHERE es_valido_ranking = 1").fetchone()[0]
            mm = conn.execute("SELECT COUNT(DISTINCT modelo_id) FROM v2_multimodal WHERE es_valido_ranking = 1").fetchone()[0]
            perf = conn.execute("SELECT COUNT(*) FROM v2_perfil_global_motor").fetchone()[0]
        return {
            "especialidades_registros": int(esp),
            "modelos_con_especialidades": int(esp_mod),
            "modelos_con_cam": int(cam),
            "modelos_con_embeddings": int(emb),
            "modelos_multimodales": int(mm),
            "perfiles_globales_motor": int(perf),
        }
