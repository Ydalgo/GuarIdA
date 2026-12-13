# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Puente de integracion entre MotorMSDA, Local Worker y OpenCode."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from guarida_manager.msda.engine import MotorMSDA
from guarida_manager.msda.sync import EventoMSDA, ReglaAutomatizacion
from guarida_manager.opencode_integrator import (
    resolver_ruta_config_global_opencode,
    sincronizar_config_opencode,
)


class PuenteIntegracionMSDA:
    """Conecta eventos MSDA con WorkerQueueStore y opencode_integrator."""

    def __init__(
        self,
        motor: MotorMSDA,
        *,
        queue_store: Optional[Any] = None,
        ruta_opencode: Optional[Path] = None,
    ) -> None:
        self.motor = motor
        if queue_store is not None:
            self.motor.automatizador.vincular_queue_store(queue_store)
        self.ruta_opencode = Path(ruta_opencode) if ruta_opencode is not None else None
        self.motor.automatizador.registrar_manejador(
            "sincronizar_opencode", self._manejar_sincronizar_opencode
        )

    def _manejar_sincronizar_opencode(
        self, evento: EventoMSDA, regla: ReglaAutomatizacion
    ) -> dict[str, Any]:
        destino = self.ruta_opencode or resolver_ruta_config_global_opencode()
        payload = evento.payload or {}
        modelo_id = str(payload.get("modelo_id") or evento.entidad_id or "").strip()
        if not modelo_id:
            return {"sincronizado": False, "motivo": "modelo_id vacio"}
        return sincronizar_config_opencode(
            ruta_config=destino,
            modelo_id=modelo_id,
            nombre_modelo=payload.get("nombre_modelo"),
            base_url=str(payload.get("base_url") or "http://127.0.0.1:8083/v1"),
            ctx_size=payload.get("ctx_size"),
            hacer_backup=bool(payload.get("hacer_backup", True)),
            incluir_mcp=bool(payload.get("incluir_mcp", True)),
        )

    def notificar_bunker_abierto(self) -> dict[str, Any]:
        return self.motor.emitir_evento("bunker.abierto", "bunker", "estado", payload={"modo": "abierto"})

    def notificar_modelo_activado(
        self,
        modelo_id: str,
        *,
        nombre_modelo: Optional[str] = None,
        base_url: str = "http://127.0.0.1:8083/v1",
        ctx_size: Optional[int] = None,
    ) -> dict[str, Any]:
        return self.motor.emitir_evento(
            "modelo.activado",
            "modelo",
            modelo_id,
            payload={
                "modelo_id": modelo_id,
                "nombre_modelo": nombre_modelo,
                "base_url": base_url,
                "ctx_size": ctx_size,
            },
        )

    def notificar_documento_proyecto(self, project_id: str, ruta_doc: str) -> dict[str, Any]:
        return self.motor.emitir_evento(
            "proyecto.documento_agregado",
            "proyecto",
            project_id,
            payload={"project_id": project_id, "ruta_doc": ruta_doc},
        )
