# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Hub modular MCP bajo demanda con control de permisos por nivel (ADR-064)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


NIVELES_AUTORIDAD_MCP = ("solo_lectura", "workspace", "confirmacion_humana")


@dataclass
class ConectorMCP:
    """Descriptor de un servidor o habilidad MCP conectable al Hub modular."""

    conector_id: str
    nombre: str
    nivel_autoridad: str = "solo_lectura"
    habilitado: bool = False
    verificado: bool = False
    herramientas: tuple[str, ...] = field(default_factory=tuple)


class HubModularMCP:
    """Carga bajo demanda y enruta conectores MCP verificados en politica fail-closed."""

    def __init__(self) -> None:
        self._conectores: dict[str, ConectorMCP] = {}

    def registrar_conector(self, conector: ConectorMCP) -> None:
        if conector.nivel_autoridad not in NIVELES_AUTORIDAD_MCP:
            raise ValueError(f"Nivel de autoridad MCP invalido: {conector.nivel_autoridad}")
        self._conectores[conector.conector_id] = conector

    def habilitar_para_sesion(self, conector_id: str) -> dict[str, Any]:
        conector = self._conectores.get(conector_id)
        if conector is None:
            return {"ok": False, "motivo": f"Conector MCP '{conector_id}' no registrado."}
        if not conector.verificado:
            return {"ok": False, "motivo": f"Conector MCP '{conector_id}' no verificado (fail-closed)."}
        conector.habilitado = True
        return {"ok": True, "conector_id": conector_id, "nivel_autoridad": conector.nivel_autoridad}

    def listar_activos(self) -> list[dict[str, Any]]:
        return [
            {
                "conector_id": c.conector_id,
                "nombre": c.nombre,
                "nivel_autoridad": c.nivel_autoridad,
                "herramientas": list(c.herramientas),
            }
            for c in self._conectores.values()
            if c.habilitado and c.verificado
        ]

    def enrutar_llamada(
        self,
        conector_id: str,
        herramienta: str,
        aprobacion_humana: bool = False,
    ) -> dict[str, Any]:
        conector = self._conectores.get(conector_id)
        if conector is None:
            return {"permitida": False, "motivo": f"Conector '{conector_id}' desconocido."}
        if not conector.verificado:
            return {"permitida": False, "motivo": f"Conector '{conector_id}' sin verificacion."}
        if not conector.habilitado:
            return {"permitida": False, "motivo": f"Conector '{conector_id}' no habilitado en la sesion."}
        if herramienta not in conector.herramientas:
            return {"permitida": False, "motivo": f"Herramienta '{herramienta}' no declarada en '{conector_id}'."}
        if conector.nivel_autoridad == "confirmacion_humana" and not aprobacion_humana:
            return {
                "permitida": False,
                "motivo": f"La herramienta '{herramienta}' exige confirmacion humana explicita.",
            }
        return {
            "permitida": True,
            "conector_id": conector_id,
            "herramienta": herramienta,
            "nivel_autoridad": conector.nivel_autoridad,
        }
