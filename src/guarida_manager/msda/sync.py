# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Sincronizacion reactiva y motor de reglas de automatizacion para MSDA."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass(frozen=True)
class EventoMSDA:
    """Evento versionado emitido cuando cambia un catalogo, plantilla o estado."""

    evento_id: str
    tipo_evento: str
    entidad_tipo: str
    entidad_id: str
    version: int
    payload: dict[str, Any] = field(default_factory=dict)
    creado_en: str = ""


@dataclass(frozen=True)
class ReglaAutomatizacion:
    """Regla declarativa almacenada en SQLite para disparar acciones deterministicas."""

    regla_id: str
    evento_patron: str  # Ej: "catalogo.*", "bunker.abierto", "*"
    accion: str         # Ej: "sincronizar_opencode", "recalcular_cam", "worker:validate_documentation"
    parametros: dict[str, Any] = field(default_factory=dict)
    prioridad: int = 10
    habilitada: bool = True


class SincronizadorMSDA:
    """Bus pub/sub ligero y control de versiones/etag por dominio."""

    def __init__(self) -> None:
        self._suscriptores: dict[str, list[Callable[[EventoMSDA], None]]] = {}
        self._etags: dict[str, int] = {}

    def suscribir(self, patron_evento: str, callback: Callable[[EventoMSDA], None]) -> None:
        self._suscriptores.setdefault(patron_evento, []).append(callback)

    def etag_dominio(self, entidad_tipo: str) -> int:
        return self._etags.get(entidad_tipo, 0)

    def propagar(self, evento: EventoMSDA) -> int:
        """Incrementa el etag del dominio y notifica a los suscriptores coincidentes."""
        self._etags[evento.entidad_tipo] = self._etags.get(evento.entidad_tipo, 0) + 1
        notificados = 0
        for patron, callbacks in list(self._suscriptores.items()):
            if patron == "*" or fnmatch.fnmatch(evento.tipo_evento, patron):
                for cb in callbacks:
                    cb(evento)
                    notificados += 1
        return notificados


class AutomatizadorMSDA:
    """Evalua reglas declarativas ante eventos y despacha acciones deterministicas o al Worker."""

    def __init__(self, queue_store: Optional[Any] = None) -> None:
        self._reglas: dict[str, ReglaAutomatizacion] = {}
        self._manejadores: dict[str, Callable[[EventoMSDA, ReglaAutomatizacion], Any]] = {}
        self._queue_store = queue_store

    def vincular_queue_store(self, queue_store: Any) -> None:
        self._queue_store = queue_store

    def registrar_regla(self, regla: ReglaAutomatizacion) -> None:
        self._reglas[regla.regla_id] = regla

    def registrar_manejador(
        self, accion: str, handler: Callable[[EventoMSDA, ReglaAutomatizacion], Any]
    ) -> None:
        self._manejadores[accion] = handler

    def evaluar_evento(self, evento: EventoMSDA) -> list[dict[str, Any]]:
        """Evalua reglas activas ordenadas por prioridad y ejecuta las coincidentes."""
        coincidentes = [
            r
            for r in self._reglas.values()
            if r.habilitada and fnmatch.fnmatch(evento.tipo_evento, r.evento_patron)
        ]
        coincidentes.sort(key=lambda r: r.prioridad)

        resultados: list[dict[str, Any]] = []
        for regla in coincidentes:
            if regla.accion.startswith("worker:") and self._queue_store is not None:
                task_type = regla.accion.split(":", 1)[1].strip()
                idem = f"msda:{regla.regla_id}:{evento.entidad_id}:{evento.version}"
                tarea = self._queue_store.encolar_tarea(
                    task_type=task_type,
                    payload={"evento": evento.tipo_evento, "entidad_id": evento.entidad_id, **regla.parametros},
                    queue_type="proactive",
                    priority=regla.prioridad,
                    requester_agent="msda",
                    idempotency_key=idem,
                )
                resultados.append({"regla_id": regla.regla_id, "accion": regla.accion, "tarea": tarea})
            elif regla.accion in self._manejadores:
                salida = self._manejadores[regla.accion](evento, regla)
                resultados.append({"regla_id": regla.regla_id, "accion": regla.accion, "resultado": salida})
        return resultados
