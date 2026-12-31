# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Almacenamiento SQLite persistente para colas, capacidades, cache y eventos del Local Worker."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator, Optional

ESTADOS_TAREA_VALIDOS = ("queued", "running", "completed", "failed", "escalated", "cancelled")
MODOS_EJECUCION_VALIDOS = ("cached", "deterministic", "slm", "escalated")
TIPOS_COLA_VALIDOS = ("reactive", "proactive")


def _ruta_db_worker_por_defecto() -> Path:
    raiz = Path(__file__).resolve().parents[3]
    return raiz / "datos" / "worker.db"


class WorkerQueueStore:
    """Gestiona persistencia SQLite en datos/worker.db con idempotencia, cancelacion y reanudacion."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else _ruta_db_worker_por_defecto()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._inicializar_esquema()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
        except sqlite3.OperationalError:
            pass
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextlib.contextmanager
    def _sesion(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._conectar()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _inicializar_esquema(self) -> None:
        with self._sesion() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS worker_tasks (
                    task_id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    queue_type TEXT NOT NULL DEFAULT 'reactive',
                    priority INTEGER NOT NULL DEFAULT 50,
                    requester_agent TEXT NOT NULL DEFAULT 'unknown',
                    project_id TEXT,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    execution_mode TEXT,
                    capability_id TEXT,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    expires_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_worker_tasks_status_queue
                    ON worker_tasks (status, queue_type, priority DESC, created_at ASC);

                CREATE TABLE IF NOT EXISTS worker_capabilities (
                    capability_id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    state TEXT NOT NULL,
                    risk_domain TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    entrypoint TEXT NOT NULL,
                    policy_scope TEXT NOT NULL DEFAULT 'project_local_worker',
                    success_count INTEGER NOT NULL DEFAULT 0,
                    failure_count INTEGER NOT NULL DEFAULT 0,
                    avg_duration_ms REAL NOT NULL DEFAULT 0.0,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS worker_execution_cache (
                    cache_key TEXT PRIMARY KEY,
                    capability_id TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL,
                    ttl_seconds INTEGER NOT NULL DEFAULT 3600
                );

                CREATE TABLE IF NOT EXISTS worker_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    project_id TEXT,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    processed INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                """
            )

    @staticmethod
    def _fila_a_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for campo_json, destino in (("payload_json", "payload"), ("result_json", "result")):
            raw = d.get(campo_json)
            if raw is None:
                d[destino] = None
            else:
                try:
                    d[destino] = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    d[destino] = raw
        return d

    def encolar_tarea(
        self,
        *,
        task_type: str,
        payload: Optional[dict[str, Any]] = None,
        queue_type: str = "reactive",
        priority: int = 50,
        requester_agent: str = "cli",
        project_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        request_id: Optional[str] = None,
        ttl_seconds: Optional[int] = None,
    ) -> dict[str, Any]:
        """Inserta una tarea en worker_tasks o devuelve la existente si coincide idempotency_key."""
        qt = str(queue_type or "reactive").strip().lower()
        if qt not in TIPOS_COLA_VALIDOS:
            raise ValueError(f"queue_type invalido: {queue_type!r}. Debe ser {TIPOS_COLA_VALIDOS}.")
        tt = str(task_type or "").strip()
        if not tt:
            raise ValueError("task_type es obligatorio.")

        idem = str(idempotency_key).strip() if idempotency_key else None
        ahora = time.time()
        expires_at = (ahora + int(ttl_seconds)) if ttl_seconds and ttl_seconds > 0 else None

        with self._sesion() as conn:
            if idem:
                existente = conn.execute(
                    "SELECT * FROM worker_tasks WHERE idempotency_key = ?",
                    (idem,),
                ).fetchone()
                if existente is not None:
                    res = self._fila_a_dict(existente)
                    res["idempotent_hit"] = True
                    return res

            task_id = f"wt_{uuid.uuid4().hex[:12]}"
            req_id = str(request_id or f"req_{uuid.uuid4().hex[:10]}")
            payload_str = json.dumps(payload or {}, ensure_ascii=False, sort_keys=True)
            conn.execute(
                """
                INSERT INTO worker_tasks (
                    task_id, request_id, idempotency_key, queue_type, priority,
                    requester_agent, project_id, task_type, status,
                    payload_json, created_at, updated_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)
                """,
                (
                    task_id,
                    req_id,
                    idem,
                    qt,
                    int(priority),
                    str(requester_agent or "unknown").strip(),
                    str(project_id).strip() if project_id else None,
                    tt,
                    payload_str,
                    ahora,
                    ahora,
                    expires_at,
                ),
            )
            fila = conn.execute(
                "SELECT * FROM worker_tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            res = self._fila_a_dict(fila)
            res["idempotent_hit"] = False
            return res

    def obtener_tarea(self, task_id: str) -> Optional[dict[str, Any]]:
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT * FROM worker_tasks WHERE task_id = ?",
                (str(task_id or "").strip(),),
            ).fetchone()
            return self._fila_a_dict(fila) if fila is not None else None

    def listar_tareas(
        self,
        *,
        status: Optional[str] = None,
        queue_type: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clausulas: list[str] = []
        params: list[Any] = []
        if status:
            clausulas.append("status = ?")
            params.append(status)
        if queue_type:
            clausulas.append("queue_type = ?")
            params.append(queue_type)
        where_sql = f"WHERE {' AND '.join(clausulas)}" if clausulas else ""
        params.append(max(1, min(int(limit), 500)))
        with self._sesion() as conn:
            filas = conn.execute(
                f"""
                SELECT * FROM worker_tasks
                {where_sql}
                ORDER BY
                    CASE WHEN queue_type = 'reactive' THEN 0 ELSE 1 END ASC,
                    priority DESC,
                    created_at ASC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [self._fila_a_dict(f) for f in filas]

    def reclamar_siguiente_tarea(self) -> Optional[dict[str, Any]]:
        """Reclama atomicamente la siguiente tarea queued usando transaccion BEGIN IMMEDIATE."""
        ahora = time.time()
        with self._sesion() as conn:
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            try:
                fila = conn.execute(
                    """
                    SELECT * FROM worker_tasks
                    WHERE status = 'queued'
                      AND (expires_at IS NULL OR expires_at > ?)
                    ORDER BY
                        CASE WHEN queue_type = 'reactive' THEN 0 ELSE 1 END ASC,
                        priority DESC,
                        created_at ASC
                    LIMIT 1
                    """,
                    (ahora,),
                ).fetchone()
                if fila is None:
                    conn.execute("COMMIT")
                    return None
                task_id = fila["task_id"]
                cur = conn.execute(
                    "UPDATE worker_tasks SET status = 'running', updated_at = ? WHERE task_id = ? AND status = 'queued'",
                    (ahora, task_id),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return None
                actualizada = conn.execute(
                    "SELECT * FROM worker_tasks WHERE task_id = ?",
                    (task_id,),
                ).fetchone()
                conn.execute("COMMIT")
                return self._fila_a_dict(actualizada) if actualizada is not None else None
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error as _exc_rb:
                    _ = _exc_rb
                raise

    def completar_tarea(
        self,
        task_id: str,
        *,
        status: str,
        execution_mode: str,
        result: dict[str, Any],
        capability_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        if status not in ESTADOS_TAREA_VALIDOS:
            raise ValueError(f"Estado de tarea invalido: {status!r}")
        if execution_mode not in MODOS_EJECUCION_VALIDOS:
            raise ValueError(f"Modo de ejecucion invalido: {execution_mode!r}")
        ahora = time.time()
        result_str = json.dumps(result, ensure_ascii=False)
        with self._sesion() as conn:
            conn.execute(
                """
                UPDATE worker_tasks
                SET status = ?, execution_mode = ?, capability_id = COALESCE(?, capability_id),
                    result_json = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (status, execution_mode, capability_id, result_str, ahora, str(task_id)),
            )
            fila = conn.execute(
                "SELECT * FROM worker_tasks WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
            return self._fila_a_dict(fila) if fila is not None else None

    def cancelar_tarea(self, task_id: str) -> Optional[dict[str, Any]]:
        ahora = time.time()
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT * FROM worker_tasks WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
            if fila is None:
                return None
            if fila["status"] in ("queued", "running"):
                conn.execute(
                    """
                    UPDATE worker_tasks
                    SET status = 'cancelled', updated_at = ?,
                        result_json = COALESCE(result_json, ?)
                    WHERE task_id = ?
                    """,
                    (
                        ahora,
                        json.dumps({"cancelled": True, "reason": "Cancelada por usuario/agente"}, ensure_ascii=False),
                        str(task_id),
                    ),
                )
            actualizada = conn.execute(
                "SELECT * FROM worker_tasks WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
            return self._fila_a_dict(actualizada) if actualizada is not None else None

    def recuperar_tareas_interrumpidas(self) -> int:
        """Devuelve a estado 'queued' las tareas que quedaron 'running' tras un reinicio abrupto."""
        ahora = time.time()
        with self._sesion() as conn:
            cur = conn.execute(
                "UPDATE worker_tasks SET status = 'queued', updated_at = ? WHERE status = 'running'",
                (ahora,),
            )
            return int(cur.rowcount or 0)

    def registrar_capacidad_base(
        self,
        *,
        capability_id: str,
        version: str,
        state: str,
        risk_domain: str,
        sha256: str,
        entrypoint: str,
        policy_scope: str = "project_local_worker",
    ) -> None:
        ahora = time.time()
        with self._sesion() as conn:
            conn.execute(
                """
                INSERT INTO worker_capabilities (
                    capability_id, version, state, risk_domain, sha256,
                    entrypoint, policy_scope, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(capability_id) DO UPDATE SET
                    version = excluded.version,
                    risk_domain = excluded.risk_domain,
                    sha256 = excluded.sha256,
                    entrypoint = excluded.entrypoint,
                    policy_scope = excluded.policy_scope,
                    updated_at = excluded.updated_at
                """,
                (capability_id, version, state, risk_domain, sha256, entrypoint, policy_scope, ahora),
            )

    def actualizar_metrica_capacidad(
        self,
        capability_id: str,
        *,
        exito: bool,
        duracion_ms: float,
    ) -> None:
        ahora = time.time()
        with self._sesion() as conn:
            fila = conn.execute(
                "SELECT success_count, failure_count, avg_duration_ms FROM worker_capabilities WHERE capability_id = ?",
                (capability_id,),
            ).fetchone()
            if fila is None:
                return
            s_cnt = int(fila["success_count"] or 0) + (1 if exito else 0)
            f_cnt = int(fila["failure_count"] or 0) + (0 if exito else 1)
            total_prev = int(fila["success_count"] or 0) + int(fila["failure_count"] or 0)
            avg_prev = float(fila["avg_duration_ms"] or 0.0)
            nuevo_avg = ((avg_prev * total_prev) + float(duracion_ms)) / max(1, total_prev + 1)
            conn.execute(
                """
                UPDATE worker_capabilities
                SET success_count = ?, failure_count = ?, avg_duration_ms = ?, updated_at = ?
                WHERE capability_id = ?
                """,
                (s_cnt, f_cnt, round(nuevo_avg, 2), ahora, capability_id),
            )

    def listar_capacidades(self) -> list[dict[str, Any]]:
        with self._sesion() as conn:
            filas = conn.execute(
                "SELECT * FROM worker_capabilities ORDER BY risk_domain ASC, capability_id ASC"
            ).fetchall()
            return [dict(f) for f in filas]

    def obtener_metricas(self) -> dict[str, Any]:
        with self._sesion() as conn:
            por_estado = {
                r["status"]: int(r["cnt"])
                for r in conn.execute("SELECT status, COUNT(*) AS cnt FROM worker_tasks GROUP BY status").fetchall()
            }
            por_modo = {
                (r["execution_mode"] or "pending"): int(r["cnt"])
                for r in conn.execute(
                    "SELECT execution_mode, COUNT(*) AS cnt FROM worker_tasks GROUP BY execution_mode"
                ).fetchall()
            }
            por_cola = {
                r["queue_type"]: int(r["cnt"])
                for r in conn.execute(
                    "SELECT queue_type, COUNT(*) AS cnt FROM worker_tasks GROUP BY queue_type"
                ).fetchall()
            }
            caps_activas = int(
                conn.execute("SELECT COUNT(*) AS cnt FROM worker_capabilities WHERE state = 'ACTIVE'").fetchone()["cnt"]
            )
            total_tareas = sum(por_estado.values())
            deterministas = por_modo.get("deterministic", 0) + por_modo.get("cached", 0)
            tasa_ahorro_llm = round((deterministas / total_tareas) * 100.0, 2) if total_tareas > 0 else 0.0
            return {
                "total_tasks": total_tareas,
                "by_status": por_estado,
                "by_execution_mode": por_modo,
                "by_queue_type": por_cola,
                "active_capabilities": caps_activas,
                "deterministic_or_cached_pct": tasa_ahorro_llm,
                "estimated_llm_calls_saved": deterministas,
            }
