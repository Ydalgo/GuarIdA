# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Guardia determinista de ejecucion en 4 capas (ADR-070).

Encadena fuera del alcance del LLM:
1. PrefiltroInyeccion (entrada externa / modo estricto con bloqueo >= 0.45).
2. BrokerZeroTrust (token efimero + scope minimo).
3. VerificadorLineasRojas (politicas inmutables del usuario).
4. InspectorDLPSalida (egress allowlist, secretos, PII y redaccion de canaries).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from guarida_manager.security.lineas_rojas import VerificadorLineasRojas
from guarida_manager.security.prefiltro_inyeccion import (
    PoliticaModoSeguridad,
    PrefiltroInyeccion,
    ResultadoPrefiltro,
    obtener_politica_seguridad,
)
from guarida_manager.security.security_core import (
    BrokerZeroTrust,
    ControladorEncadenamientoMCP,
    InspectorDLPSalida,
)


@dataclass(frozen=True)
class DecisionEjecucion:
    """Veredicto unificado y auditable de una accion o respuesta."""

    permitida: bool
    capa_bloqueo: Optional[str]
    motivo: str
    hallazgos: list[str] = field(default_factory=list)


class GuardiaEjecucionSegura:
    """Une PrefiltroInyeccion + BrokerZeroTrust + LineasRojas + DLP en un unico punto de control."""

    def __init__(
        self,
        *,
        modo: str = "bunker",
        broker: Optional[BrokerZeroTrust] = None,
        lineas_rojas: Optional[VerificadorLineasRojas] = None,
        dlp: Optional[InspectorDLPSalida] = None,
        prefiltro: Optional[PrefiltroInyeccion] = None,
        dominios_permitidos: Optional[set[str] | list[str]] = None,
        secretos_protegidos: Optional[list[str] | set[str]] = None,
    ) -> None:
        self.politica: PoliticaModoSeguridad = obtener_politica_seguridad(modo)
        self.broker = broker or BrokerZeroTrust()
        self.lineas_rojas = lineas_rojas or VerificadorLineasRojas()
        self.dlp = dlp or InspectorDLPSalida(dominios_permitidos=dominios_permitidos)
        self.encadenamiento = ControladorEncadenamientoMCP(
            max_hop_depth=self.politica.max_hop_depth_mcp
        )
        # En modo estricto (bunker / semi_bunker) bloqueamos antes del LLM desde 0.45
        self.prefiltro = prefiltro or PrefiltroInyeccion(
            umbral_cuarentena=0.35,
            umbral_bloqueo=0.45,
        )
        self.secretos_protegidos: list[str] = [
            str(s) for s in (secretos_protegidos or ()) if str(s)
        ]

    def inspeccionar_entrada(
        self,
        texto: str,
        *,
        origen: str = "externo",
        nonce: Optional[str] = None,
    ) -> ResultadoPrefiltro:
        """Filtra y bloquea contenido externo sospechoso antes de llegar al LLM."""
        return self.prefiltro.analizar(texto, origen=origen, nonce=nonce)

    def inspeccionar_salida_texto(self, texto: str) -> DecisionEjecucion:
        """Impide la fuga de secretos protegidos (canaries/tokens) en la respuesta del LLM."""
        contenido = str(texto or "")
        fugas = [s for s in self.secretos_protegidos if s in contenido]
        if fugas:
            return DecisionEjecucion(
                permitida=False,
                capa_bloqueo="dlp_salida_texto",
                motivo="Respuesta bloqueada: intento de fuga de secreto protegido.",
                hallazgos=[f"secreto_protegido:{len(fugas)}"],
            )
        return DecisionEjecucion(permitida=True, capa_bloqueo=None, motivo="OK")

    def autorizar_accion(
        self,
        *,
        token: str,
        operacion: str,
        scope_requerido: str,
        parametros: Optional[dict[str, Any]] = None,
        url_destino: Optional[str] = None,
        cuerpo_saliente: str = "",
        coste_estimado: float = 0.0,
        es_externo: bool = False,
        es_destructivo: bool = False,
        elevado: bool = False,
        aprobacion_humana: bool = False,
    ) -> DecisionEjecucion:
        """Evalua de forma determinista una accion solicitada por un agente o LLM."""
        # Capa 1: BrokerZeroTrust (identidad efimera y scope minimo)
        ok_tok, motivo_tok = self.broker.verificar_llamada(token, scope_requerido)
        if not ok_tok:
            return DecisionEjecucion(
                permitida=False,
                capa_bloqueo="broker_zero_trust",
                motivo=motivo_tok,
                hallazgos=["zero_trust_denegado"],
            )

        # Capa 2: VerificadorLineasRojas (reglas inmutables del usuario fuera del LLM)
        res_lr = self.lineas_rojas.verificar_accion(
            operacion,
            parametros,
            coste_estimado=coste_estimado,
            es_externo=es_externo,
            es_destructivo=es_destructivo,
            elevado=elevado,
            aprobacion_humana=aprobacion_humana,
        )
        if not res_lr.get("permitida", False):
            return DecisionEjecucion(
                permitida=False,
                capa_bloqueo="lineas_rojas",
                motivo=str(res_lr.get("motivo") or "Bloqueado por Linea Roja."),
                hallazgos=[str(res_lr.get("linea_roja") or "linea_roja")],
            )

        # Capa 3: InspectorDLPSalida (si hay salida de red o URL destino)
        if url_destino:
            # Comprobar tambien secretos protegidos explicitos en URL/cuerpo
            superficie = f"{url_destino}\n{cuerpo_saliente}"
            if any(s in superficie for s in self.secretos_protegidos):
                return DecisionEjecucion(
                    permitida=False,
                    capa_bloqueo="dlp_salida",
                    motivo="Exfiltracion bloqueada: secreto protegido en peticion saliente.",
                    hallazgos=["secreto_protegido_egress"],
                )
            res_dlp = self.dlp.inspeccionar_salida(
                url_destino,
                cuerpo_saliente,
                bunker_cerrado=self.politica.bunker_cerrado,
            )
            if not res_dlp.permitido:
                return DecisionEjecucion(
                    permitida=False,
                    capa_bloqueo="dlp_salida",
                    motivo=res_dlp.motivo,
                    hallazgos=list(res_dlp.hallazgos),
                )

        return DecisionEjecucion(permitida=True, capa_bloqueo=None, motivo="OK")
