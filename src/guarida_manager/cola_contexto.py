# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo M3 de ADR 0015: Just-in-Time Retrieval, Prefetch pasivo y cola de prioridades P0–P4."""

import itertools
import queue
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable, Iterator, Optional


class PrioridadTrabajo(IntEnum):
    P0_RESPUESTA_ACTIVA = 0
    P1_RECUPERACION_AGENTE = 1
    P2_ACTUALIZACION_INDICE = 2
    P3_PREFETCH_PREDICTIVO = 3
    P4_CONSOLIDACION_MEMORIA = 4


@dataclass(order=True)
class _TareaPrioritaria:
    prioridad: int
    secuencia: int
    nombre: str = field(compare=False)
    fn: Callable[[], Any] = field(compare=False)
    clave_dedup: Optional[str] = field(default=None, compare=False)


class ColaTrabajosPrioritarios:
    """Cola de trabajos asíncrona P0–P4: P2/P3/P4 nunca compiten mientras P0 está activo."""

    def __init__(self) -> None:
        self._cola: queue.PriorityQueue[_TareaPrioritaria] = queue.PriorityQueue()
        self._seq = itertools.count(1)
        self._lock = threading.Lock()
        self._cond_p0 = threading.Condition(self._lock)
        self._p0_activos = 0
        self._pendientes_dedup: set[str] = set()
        self._ejecutados = 0
        self._descartados_dedup = 0
        self._errores = 0
        self._detenido = False
        self._worker: Optional[threading.Thread] = None

    def _asegurar_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._detenido = False
            self._worker = threading.Thread(
                target=self._loop_worker,
                daemon=True,
                name="guarida-cola-p0-p4",
            )
            self._worker.start()

    def _loop_worker(self) -> None:
        while True:
            try:
                tarea = self._cola.get(timeout=0.1)
            except queue.Empty:
                if self._detenido:
                    return
                continue

            if tarea.prioridad < 0:
                self._cola.task_done()
                return

            if tarea.prioridad >= PrioridadTrabajo.P2_ACTUALIZACION_INDICE:
                with self._cond_p0:
                    if self._p0_activos > 0 and not self._detenido:
                        self._cola.put(tarea)
                        self._cola.task_done()
                        self._cond_p0.wait(timeout=0.1)
                        continue

            try:
                if not self._detenido:
                    tarea.fn()
                    with self._lock:
                        self._ejecutados += 1
            except Exception:
                with self._lock:
                    self._errores += 1
            finally:
                if tarea.clave_dedup:
                    with self._lock:
                        self._pendientes_dedup.discard(tarea.clave_dedup)
                self._cola.task_done()

    @contextmanager
    def seccion_p0(self) -> Iterator[None]:
        """Marca un turno de inferencia activa (P0) pausando trabajos P2–P4 en segundo plano."""
        with self._cond_p0:
            self._p0_activos += 1
        try:
            yield
        finally:
            with self._cond_p0:
                self._p0_activos = max(0, self._p0_activos - 1)
                if self._p0_activos == 0:
                    self._cond_p0.notify_all()

    def encolar(
        self,
        prioridad: int,
        nombre: str,
        fn: Callable[[], Any],
        clave_dedup: Optional[str] = None,
    ) -> bool:
        with self._lock:
            if clave_dedup and clave_dedup in self._pendientes_dedup:
                self._descartados_dedup += 1
                return False
            if clave_dedup:
                self._pendientes_dedup.add(clave_dedup)
            self._asegurar_worker()
            seq = next(self._seq)
            self._cola.put(
                _TareaPrioritaria(
                    prioridad=int(prioridad),
                    secuencia=seq,
                    nombre=nombre,
                    fn=fn,
                    clave_dedup=clave_dedup,
                )
            )
            if int(prioridad) < PrioridadTrabajo.P2_ACTUALIZACION_INDICE:
                self._cond_p0.notify_all()
            return True

    def drenar(self, timeout: float = 3.0) -> bool:
        limite = time.monotonic() + max(0.05, timeout)
        while time.monotonic() < limite:
            if self._cola.unfinished_tasks == 0:
                return True
            time.sleep(0.01)
        return self._cola.unfinished_tasks == 0

    def detener(self, timeout: float = 2.0) -> None:
        with self._cond_p0:
            self._detenido = True
            self._cond_p0.notify_all()
        worker = self._worker
        if worker and worker.is_alive():
            self._cola.put(
                _TareaPrioritaria(
                    prioridad=-1,
                    secuencia=next(self._seq),
                    nombre="stop",
                    fn=lambda: None,
                )
            )
            worker.join(timeout=timeout)

    def estadisticas(self) -> dict[str, Any]:
        with self._lock:
            return {
                "pendientes": self._cola.unfinished_tasks,
                "p0_activos": self._p0_activos,
                "ejecutados": self._ejecutados,
                "descartados_dedup": self._descartados_dedup,
                "errores": self._errores,
            }


class CachePrefetchJustInTime:
    """Caché LRU en memoria fuera del prompt activo para recuperación Just-in-Time (M3)."""

    def __init__(self, max_entradas: int = 32, ttl_segundos: float = 300.0) -> None:
        self.max_entradas = max(1, int(max_entradas))
        self.ttl_segundos = max(0.01, float(ttl_segundos))
        self._lock = threading.Lock()
        self._datos: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    @staticmethod
    def _norm_clave(clave_objetivo: str) -> str:
        return clave_objetivo.strip().replace("\\", "/").lower()

    def guardar(
        self,
        proyecto_id: str,
        clave_objetivo: str,
        contexto: str,
        fuentes: list[dict[str, Any]],
        dependencias_grafo: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        clave = (proyecto_id, self._norm_clave(clave_objetivo))
        with self._lock:
            self._datos[clave] = {
                "contexto": contexto,
                "fuentes": list(fuentes),
                "dependencias_grafo": list(dependencias_grafo or []),
                "ts": time.monotonic(),
            }
            self._datos.move_to_end(clave)
            while len(self._datos) > self.max_entradas:
                self._datos.popitem(last=False)

    def obtener(self, proyecto_id: str, clave_objetivo: str) -> Optional[dict[str, Any]]:
        clave = (proyecto_id, self._norm_clave(clave_objetivo))
        ahora = time.monotonic()
        with self._lock:
            entrada = self._datos.get(clave)
            if entrada is None:
                self._misses += 1
                return None
            if (ahora - float(entrada["ts"])) > self.ttl_segundos:
                self._datos.pop(clave, None)
                self._misses += 1
                return None
            self._datos.move_to_end(clave)
            self._hits += 1
            return {
                "contexto": entrada["contexto"],
                "fuentes": list(entrada["fuentes"]),
                "dependencias_grafo": list(entrada["dependencias_grafo"]),
            }

    def invalidar(self, proyecto_id: str, clave_objetivo: Optional[str] = None) -> int:
        if clave_objetivo is None:
            return self.invalidar_proyecto(proyecto_id)
        clave = (proyecto_id, self._norm_clave(clave_objetivo))
        with self._lock:
            return 1 if self._datos.pop(clave, None) is not None else 0

    def invalidar_proyecto(self, proyecto_id: str) -> int:
        with self._lock:
            claves = [k for k in self._datos if k[0] == proyecto_id]
            for k in claves:
                self._datos.pop(k, None)
            return len(claves)

    def estadisticas(self) -> dict[str, Any]:
        with self._lock:
            return {
                "entradas": len(self._datos),
                "hits": self._hits,
                "misses": self._misses,
            }
