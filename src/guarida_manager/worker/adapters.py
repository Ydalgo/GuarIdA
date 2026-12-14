# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Adaptadores multi-agente con aislamiento estricto y puente SIL (Etapa 5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from guarida_manager.security.security_core import ControladorEncadenamientoMCP
from guarida_manager.servicios.sandbox import ServiceIntegrationLayer
from guarida_manager.worker.execution_cache import ExecutionCache
from guarida_manager.worker.queue_store import WorkerQueueStore

AGENTES_SOPORTADOS = (
    "antigravity",
    "codex",
    "opencode",
    "claude_code",
    "deepseek_harness",
)


class GestorContextoMultiAgente:
    """Aisla tareas y cache por (requester_agent, project_id) entre clientes externos."""

    def __init__(self, store: WorkerQueueStore) -> None:
        self.store = store

    @staticmethod
    def normalizar_agente(requester_agent: str) -> str:
        norm = str(requester_agent or "").strip().lower().replace("-", "_").replace(" ", "_")
        if norm not in AGENTES_SOPORTADOS:
            raise ValueError(
                f"Agente no soportado '{requester_agent}'. Soportados: {AGENTES_SOPORTADOS}"
            )
        return norm

    @staticmethod
    def namespace_contexto(requester_agent: str, project_id: str) -> str:
        ag = GestorContextoMultiAgente.normalizar_agente(requester_agent)
        pid = str(project_id or "default").strip() or "default"
        return f"{ag}:{pid}"

    def clave_cache_aislada(
        self,
        requester_agent: str,
        project_id: str,
        capability_id: str,
        entradas: Any,
    ) -> str:
        ns = self.namespace_contexto(requester_agent, project_id)
        return ExecutionCache.calcular_clave(
            capability_id,
            entradas,
            configuracion={"namespace": ns},
        )

    def enviar_tarea(
        self,
        *,
        requester_agent: str,
        project_id: str,
        task_type: str,
        payload: Optional[dict[str, Any]] = None,
        queue_type: str = "reactive",
        priority: int = 50,
        idempotency_key: Optional[str] = None,
    ) -> dict[str, Any]:
        ag = self.normalizar_agente(requester_agent)
        pid = str(project_id or "default").strip() or "default"
        idem = f"{ag}:{pid}:{idempotency_key}" if idempotency_key else None
        datos = {**(payload or {}), "_namespace": f"{ag}:{pid}"}
        return self.store.encolar_tarea(
            task_type=task_type,
            payload=datos,
            queue_type=queue_type,
            priority=priority,
            requester_agent=ag,
            project_id=pid,
            idempotency_key=idem,
        )

    def listar_tareas_aisladas(
        self,
        *,
        requester_agent: str,
        project_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        ag = self.normalizar_agente(requester_agent)
        pid = str(project_id or "default").strip() or "default"
        todas = self.store.listar_tareas(limit=max(100, int(limit) * 3))
        return [
            t
            for t in todas
            if t.get("requester_agent") == ag and (t.get("project_id") or "default") == pid
        ][:limit]


class DespachadorSILWorker:
    """Puente entre Local Worker y ServiceIntegrationLayer (agenda, correo, tareas) bajo aprobacion."""

    def __init__(self, sil: Optional[ServiceIntegrationLayer] = None) -> None:
        self.sil = sil or ServiceIntegrationLayer(bunker_cerrado=True, es_sandbox=True)

    def ejecutar_operacion_sil(
        self,
        operacion: str,
        parametros: dict[str, Any],
        *,
        aprobacion_id: Optional[str] = None,
        clave_idempotencia: Optional[str] = None,
    ) -> dict[str, Any]:
        res = self.sil.ejecutar(
            operacion=operacion,
            parametros=parametros,
            aprobacion_id=aprobacion_id,
            clave_idempotencia=clave_idempotencia,
        )
        return {
            "ok": bool(res.get("ok") or res.get("exito") or res.get("estado") == "OK"),
            "estado": res.get("estado"),
            "requiere_aprobacion": res.get("estado") == "PENDIENTE_APROBACION",
            "aprobacion_id": res.get("aprobacion_id"),
            "resultado": res,
        }


@dataclass(frozen=True)
class TarjetaAgente:
    """Agent Card declarativa para negociacion por capacidades y federacion A2A/MCP (ADR-062)."""

    agent_id: str
    capacidades: tuple[str, ...]
    scopes: frozenset[str]
    latencia_media_ms: float = 100.0
    fiabilidad: float = 1.0


def negociar_subtarea(
    capacidad_requerida: str,
    tarjetas: list[TarjetaAgente],
    *,
    scopes_emisor: set[str] | frozenset[str],
    permiso_solicitado: str,
    hop_depth: int = 1,
    control_mcp: Optional[ControladorEncadenamientoMCP] = None,
) -> Optional[dict[str, Any]]:
    """Selecciona el mejor agente par respetando interseccion de permisos y hop_depth (ADR-062)."""
    ctrl = control_mcp or ControladorEncadenamientoMCP()
    candidatos: list[TarjetaAgente] = []
    for t in tarjetas:
        if capacidad_requerida not in t.capacidades:
            continue
        ok, _, _ = ctrl.validar_delegacion(
            scopes_emisor=scopes_emisor,
            scopes_receptor=t.scopes,
            permiso_solicitado=permiso_solicitado,
            hop_depth=hop_depth,
        )
        if ok:
            candidatos.append(t)
    if not candidatos:
        return None
    candidatos.sort(key=lambda x: (-x.fiabilidad, x.latencia_media_ms))
    elegido = candidatos[0]
    return {
        "agent_id": elegido.agent_id,
        "capacidad": capacidad_requerida,
        "fiabilidad": elegido.fiabilidad,
        "latencia_media_ms": elegido.latencia_media_ms,
    }
