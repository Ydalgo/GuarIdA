# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Cache determinista de ejecucion (Etapa 4) sobre worker_execution_cache en worker.db."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional

from guarida_manager.worker.queue_store import WorkerQueueStore


def calcular_hashes_archivos(raiz: Path, rutas_relativas: Optional[list[str]] = None) -> dict[str, str]:
    """Calcula SHA-256 de archivos relevantes para detectar si una validacion puede reutilizarse."""
    hashes: dict[str, str] = {}
    if rutas_relativas:
        candidatos = [raiz / r for r in rutas_relativas]
    else:
        docs_dir = raiz / "docs"
        candidatos = sorted(docs_dir.rglob("*.md")) if docs_dir.is_dir() else []

    for p in candidatos:
        if p.is_file():
            try:
                rel = p.relative_to(raiz).as_posix()
            except ValueError:
                rel = p.name
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


class ExecutionCache:
    """Cache K = H(entradas + configuracion + version_validador) en worker_execution_cache."""

    def __init__(self, store: WorkerQueueStore) -> None:
        self.store = store

    @staticmethod
    def calcular_clave(
        capability_id: str,
        entradas: Any,
        *,
        configuracion: Optional[dict[str, Any]] = None,
        version_validador: str = "1.0.0",
        file_hashes: Optional[dict[str, str]] = None,
    ) -> str:
        cuerpo = {
            "capability_id": capability_id,
            "entradas": entradas,
            "configuracion": configuracion or {},
            "version_validador": version_validador,
            "file_hashes": file_hashes or {},
        }
        canonico = json.dumps(cuerpo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    def consultar(self, cache_key: str) -> Optional[dict[str, Any]]:
        ahora = time.time()
        with self.store._sesion() as conn:
            fila = conn.execute(
                "SELECT * FROM worker_execution_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if fila is None:
            return None
        creado = float(fila["created_at"])
        ttl = int(fila["ttl_seconds"])
        if ttl > 0 and (ahora - creado) > ttl:
            self.invalidar(cache_key=cache_key)
            return None
        return {
            "cache_key": fila["cache_key"],
            "capability_id": fila["capability_id"],
            "result": json.loads(fila["result_json"]),
            "evidence": json.loads(fila["evidence_json"] or "{}"),
            "created_at": creado,
        }

    def guardar(
        self,
        cache_key: str,
        capability_id: str,
        result: dict[str, Any],
        *,
        evidence: Optional[dict[str, Any]] = None,
        ttl_seconds: int = 3600,
    ) -> None:
        ahora = time.time()
        with self.store._sesion() as conn:
            conn.execute(
                """
                INSERT INTO worker_execution_cache
                    (cache_key, capability_id, result_json, evidence_json, created_at, ttl_seconds)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    capability_id = excluded.capability_id,
                    result_json = excluded.result_json,
                    evidence_json = excluded.evidence_json,
                    created_at = excluded.created_at,
                    ttl_seconds = excluded.ttl_seconds
                """,
                (
                    cache_key,
                    capability_id,
                    json.dumps(result, ensure_ascii=False),
                    json.dumps(evidence or {}, ensure_ascii=False),
                    ahora,
                    int(ttl_seconds),
                ),
            )

    def invalidar(
        self,
        *,
        capability_id: Optional[str] = None,
        cache_key: Optional[str] = None,
    ) -> int:
        with self.store._sesion() as conn:
            if cache_key:
                cur = conn.execute(
                    "DELETE FROM worker_execution_cache WHERE cache_key = ?", (cache_key,)
                )
                return cur.rowcount
            if capability_id:
                cur = conn.execute(
                    "DELETE FROM worker_execution_cache WHERE capability_id = ?", (capability_id,)
                )
                return cur.rowcount
            cur = conn.execute("DELETE FROM worker_execution_cache")
            return cur.rowcount
