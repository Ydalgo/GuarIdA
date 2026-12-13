# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Registro versionado de capacidades autonomas con maquina de estados y rollback (Etapa 3)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad

ESTADOS_CAPACIDAD = (
    "DISCOVERED",
    "PROPOSED",
    "SANDBOXED",
    "EVALUATED",
    "APPROVED",
    "ACTIVE",
    "DISABLED",
    "REVOKED",
)

TRANSICIONES_VALIDAS: dict[str, tuple[str, ...]] = {
    "DISCOVERED": ("PROPOSED", "SANDBOXED", "REVOKED"),
    "PROPOSED": ("SANDBOXED", "REVOKED"),
    "SANDBOXED": ("EVALUATED", "DISABLED", "REVOKED"),
    "EVALUATED": ("APPROVED", "DISABLED", "REVOKED"),
    "APPROVED": ("ACTIVE", "DISABLED", "REVOKED"),
    "ACTIVE": ("DISABLED", "REVOKED"),
    "DISABLED": ("EVALUATED", "ACTIVE", "REVOKED"),
    "REVOKED": (),
}


class TransicionCapacidadError(ValueError):
    """Error ante transicion invalida o denegada por autoridad."""


@dataclass
class CapacidadRegistrada:
    capability_id: str
    version: str
    state: str
    sha256: str
    ruta_codigo: str = ""
    evaluacion_ok: bool = False
    metadatos: dict[str, Any] = field(default_factory=dict)

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


class RegistroCapacidades:
    """Catalogo versionado con sha256, control de transiciones y reversion segura."""

    def __init__(self, autoridad: Optional[GestorCentralizadoAutoridad] = None) -> None:
        self.autoridad = autoridad or GestorCentralizadoAutoridad()
        self._versiones: dict[str, dict[str, CapacidadRegistrada]] = {}
        self._orden_versiones: dict[str, list[str]] = {}

    def registrar(
        self,
        capability_id: str,
        version: str,
        sha256: str,
        *,
        state: str = "SANDBOXED",
        ruta_codigo: str = "",
        metadatos: Optional[dict[str, Any]] = None,
    ) -> CapacidadRegistrada:
        if state not in ESTADOS_CAPACIDAD:
            raise ValueError(f"Estado de capacidad invalido: '{state}'")
        reg = CapacidadRegistrada(
            capability_id=capability_id,
            version=version,
            state=state,
            sha256=sha256,
            ruta_codigo=ruta_codigo,
            metadatos=dict(metadatos or {}),
        )
        mapa = self._versiones.setdefault(capability_id, {})
        mapa[version] = reg
        orden = self._orden_versiones.setdefault(capability_id, [])
        if version not in orden:
            orden.append(version)
        return reg

    def obtener(self, capability_id: str, version: str) -> Optional[CapacidadRegistrada]:
        return self._versiones.get(capability_id, {}).get(version)

    def obtener_activa(self, capability_id: str) -> Optional[CapacidadRegistrada]:
        orden = self._orden_versiones.get(capability_id, [])
        for ver in reversed(orden):
            cap = self._versiones[capability_id][ver]
            if cap.state == "ACTIVE":
                return cap
        return None

    def transicionar(
        self,
        capability_id: str,
        version: str,
        nuevo_estado: str,
        *,
        actor: str,
        evaluacion_ok: Optional[bool] = None,
    ) -> CapacidadRegistrada:
        cap = self.obtener(capability_id, version)
        if cap is None:
            raise KeyError(f"Capacidad '{capability_id}@{version}' no registrada.")
        if nuevo_estado not in ESTADOS_CAPACIDAD:
            raise TransicionCapacidadError(f"Estado destino invalido: '{nuevo_estado}'")
        if nuevo_estado not in TRANSICIONES_VALIDAS[cap.state]:
            raise TransicionCapacidadError(
                f"Transicion no permitida de '{cap.state}' a '{nuevo_estado}'."
            )

        if evaluacion_ok is not None:
            cap.evaluacion_ok = bool(evaluacion_ok)

        decision = self.autoridad.evaluar_promocion_capacidad_worker(
            capability_id,
            version,
            nuevo_estado,
            actor=actor,
            evaluacion_ok=cap.evaluacion_ok,
        )
        if decision.veredicto != "PERMITIR":
            raise PermissionError(decision.motivo)

        if nuevo_estado == "ACTIVE":
            for ver, otra in self._versiones.get(capability_id, {}).items():
                if ver != version and otra.state == "ACTIVE":
                    otra.state = "DISABLED"

        cap.state = nuevo_estado
        return cap

    def deshabilitar_y_revertir(
        self,
        capability_id: str,
        version_defectuosa: str,
        *,
        actor: str = "humano",
    ) -> Optional[CapacidadRegistrada]:
        """Deshabilita una version defectuosa y reactiva la version previa aprobada/deshabilitada."""
        defectuosa = self.obtener(capability_id, version_defectuosa)
        if defectuosa is None:
            return None
        defectuosa.state = "DISABLED"

        orden = self._orden_versiones.get(capability_id, [])
        for ver in reversed(orden):
            if ver == version_defectuosa:
                continue
            cand = self._versiones[capability_id][ver]
            if cand.evaluacion_ok and cand.state in ("APPROVED", "DISABLED"):
                return self.transicionar(
                    capability_id, ver, "ACTIVE", actor=actor, evaluacion_ok=True
                )
        return None
