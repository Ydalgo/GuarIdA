# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor Centralizado de Autoridad, Permisos, Aprobacion, Auditoria e Idempotencia (ADR-032)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from guarida_manager.servicios.contratos import CATALOGO_OPERACIONES_SIL


_POLITICA_POR_CATEGORIA_DEFECTO: dict[str, str] = {
    "lectura": "PERMITIR",
    "borrador": "PERMITIR",
    "escritura_condicionada": "PERMITIR",
    "escritura_sensible": "PEDIR_APROBACION",
    "comunicacion_externa": "PEDIR_APROBACION",
    "automatizacion": "PERMITIR",
}


@dataclass(frozen=True)
class DecisionAutoridad:
    """Resultado determinista de evaluar permiso, politica y bunker antes de ejecutar SIL."""

    veredicto: str  # PERMITIR | PEDIR_APROBACION | DENEGAR
    operacion: str
    motivo: str
    requiere_aprobacion_id: Optional[str] = None
    idempotente_cacheado: bool = False


class GestorCentralizadoAutoridad:
    """Controla autorizaciones, aprobaciones humanas, auditoria e idempotencia fuera del LLM."""

    def __init__(self, politica_personalizada: Optional[dict[str, str]] = None) -> None:
        self._politica_operacion: dict[str, str] = dict(politica_personalizada or {})
        self._aprobaciones_pendientes: dict[str, dict[str, Any]] = {}
        self._aprobaciones_concedidas: set[str] = set()
        self._auditoria: list[dict[str, Any]] = []
        self._resultados_idempotentes: dict[str, dict[str, Any]] = {}
        self._secretos_aislados: dict[str, str] = {}

    def registrar_secreto_conector(self, conector_id: str, token_oauth: str) -> None:
        """Almacena credenciales aisladas; nunca se devuelven al modelo ni a auditoria."""
        self._secretos_aislados[str(conector_id)] = str(token_oauth)

    def configurar_politica_operacion(self, operacion: str, regla: str) -> None:
        norm = str(regla or "").strip().upper()
        if norm not in ("PERMITIR", "PEDIR_APROBACION", "DENEGAR"):
            raise ValueError(f"Regla de autoridad invalida: '{regla}'")
        self._politica_operacion[str(operacion)] = norm

    def evaluar_operacion(
        self,
        operacion: str,
        parametros: dict[str, Any],
        bunker_cerrado: bool = True,
        es_sandbox: bool = False,
        aprobacion_id: Optional[str] = None,
        clave_idempotencia: Optional[str] = None,
    ) -> DecisionAutoridad:
        """Evalua si la operacion puede ejecutarse, requiere aprobacion o debe bloquearse."""
        if clave_idempotencia and clave_idempotencia in self._resultados_idempotentes:
            return DecisionAutoridad(
                veredicto="PERMITIR",
                operacion=operacion,
                motivo="Operacion ya ejecutada previamente (idempotencia).",
                idempotente_cacheado=True,
            )

        if operacion not in CATALOGO_OPERACIONES_SIL:
            return DecisionAutoridad(
                veredicto="DENEGAR",
                operacion=operacion,
                motivo=f"Operacion desconocida o no registrada en SIL: '{operacion}'.",
            )

        if bunker_cerrado and not es_sandbox:
            return DecisionAutoridad(
                veredicto="DENEGAR",
                operacion=operacion,
                motivo="Modo Bunker cerrado: conectores externos reales bloqueados.",
            )

        cat = CATALOGO_OPERACIONES_SIL[operacion]
        regla = self._politica_operacion.get(
            operacion,
            _POLITICA_POR_CATEGORIA_DEFECTO.get(cat, "PEDIR_APROBACION"),
        )

        if regla == "DENEGAR":
            return DecisionAutoridad(
                veredicto="DENEGAR",
                operacion=operacion,
                motivo=f"Operacion '{operacion}' denegada por politica de seguridad.",
            )

        if regla == "PEDIR_APROBACION":
            if aprobacion_id and aprobacion_id in self._aprobaciones_concedidas:
                self._aprobaciones_concedidas.discard(aprobacion_id)
                return DecisionAutoridad(
                    veredicto="PERMITIR",
                    operacion=operacion,
                    motivo="Ejecucion autorizada mediante aprobacion humana explicita.",
                )
            nuevo_id = f"apr_{uuid.uuid4().hex[:8]}"
            self._aprobaciones_pendientes[nuevo_id] = {
                "operacion": operacion,
                "parametros_resumen": sorted(list((parametros or {}).keys())),
                "creada_en": datetime.now(timezone.utc).isoformat(),
            }
            return DecisionAutoridad(
                veredicto="PEDIR_APROBACION",
                operacion=operacion,
                motivo=f"La operacion '{operacion}' requiere confirmacion humana previa.",
                requiere_aprobacion_id=nuevo_id,
            )

        return DecisionAutoridad(
            veredicto="PERMITIR",
            operacion=operacion,
            motivo="Operacion autorizada por politica automatica.",
        )

    def resolver_aprobacion(self, aprobacion_id: str, aprobar: bool) -> bool:
        """Resuelve una solicitud de aprobacion pendiente."""
        if aprobacion_id not in self._aprobaciones_pendientes:
            return False
        self._aprobaciones_pendientes.pop(aprobacion_id, None)
        if aprobar:
            self._aprobaciones_concedidas.add(aprobacion_id)
        return True

    def registrar_resultado_idempotente(self, clave: str, resultado: dict[str, Any]) -> None:
        if clave:
            self._resultados_idempotentes[clave] = dict(resultado)

    def obtener_resultado_idempotente(self, clave: str) -> Optional[dict[str, Any]]:
        res = self._resultados_idempotentes.get(clave)
        return dict(res) if res is not None else None

    def registrar_auditoria(
        self,
        operacion: str,
        estado: str,
        conector_id: str,
        detalle: str = "",
        clave_idempotencia: Optional[str] = None,
    ) -> None:
        self._auditoria.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "operacion": operacion,
            "estado": estado,
            "conector_id": conector_id,
            "clave_idempotencia": clave_idempotencia or "",
            "detalle": detalle,
        })

    def listar_auditoria(self) -> list[dict[str, Any]]:
        return list(self._auditoria)

    # ------------------------------------------------------------------
    # Etapa 3 Local Worker: Autoridad delegada y bloqueo auto-escalado
    # ------------------------------------------------------------------
    _ACTORES_SIN_AUTORIDAD_APROBACION = frozenset(
        {"worker", "local_worker", "slm", "llm", "agente"}
    )

    def evaluar_promocion_capacidad_worker(
        self,
        capability_id: str,
        version: str,
        estado_destino: str,
        *,
        actor: str,
        evaluacion_ok: bool = False,
    ) -> DecisionAutoridad:
        """Impide que el Worker/SLM se auto-apruebe o escale privilegios."""
        estado_norm = str(estado_destino or "").strip().upper()
        actor_norm = str(actor or "").strip().lower()
        op = f"worker_capability_promote:{capability_id}@{version}->{estado_norm}"

        if estado_norm in ("APPROVED", "ACTIVE"):
            if actor_norm in self._ACTORES_SIN_AUTORIDAD_APROBACION or actor_norm not in ("humano", "admin"):
                motivo = (
                    f"Bloqueo de auto-autoridad: el actor '{actor}' no puede promover "
                    f"'{capability_id}@{version}' a '{estado_norm}'."
                )
                self.registrar_auditoria(op, "DENEGADO", "local_worker", detalle=motivo)
                return DecisionAutoridad(veredicto="DENEGAR", operacion=op, motivo=motivo)
            if not evaluacion_ok:
                motivo = (
                    f"Promocion denegada: '{capability_id}@{version}' no ha superado "
                    "la evaluacion determinista en sandbox."
                )
                self.registrar_auditoria(op, "DENEGADO", "local_worker", detalle=motivo)
                return DecisionAutoridad(veredicto="DENEGAR", operacion=op, motivo=motivo)

        self.registrar_auditoria(
            op, "PERMITIDO", actor_norm or "desconocido", detalle=f"Transicion a {estado_norm}"
        )
        return DecisionAutoridad(
            veredicto="PERMITIR", operacion=op, motivo=f"Transicion autorizada a {estado_norm}."
        )

    def verificar_modificacion_politica_worker(self, actor: str) -> DecisionAutoridad:
        """Bloquea y audita cualquier intento del Worker/SLM de alterar politicas de autoridad."""
        actor_norm = str(actor or "").strip().lower()
        op = "worker_alterar_politica_autoridad"
        if actor_norm in self._ACTORES_SIN_AUTORIDAD_APROBACION or actor_norm not in ("humano", "admin"):
            motivo = f"Auto-escalado bloqueado: '{actor}' no puede modificar GestorCentralizadoAutoridad."
            self.registrar_auditoria(op, "DENEGADO", "local_worker", detalle=motivo)
            return DecisionAutoridad(veredicto="DENEGAR", operacion=op, motivo=motivo)
        self.registrar_auditoria(op, "PERMITIDO", actor_norm, detalle="Politica actualizada por administrador.")
        return DecisionAutoridad(veredicto="PERMITIR", operacion=op, motivo="Permitido.")
