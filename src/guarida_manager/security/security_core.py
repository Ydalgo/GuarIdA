# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Security Core: Broker Zero Trust, Defensa MCP, DLP de salida y Kill-Switch (ADR-047/049/051/055)."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from guarida_manager.security.sanitizer import SanitizadorPrivacidad

_RE_SECRETOS_SALIDA = re.compile(
    r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer\s+[A-Za-z0-9\._\-]{16,})",
    re.IGNORECASE,
)


@dataclass
class TokenEfimeroAgente:
    token: str
    agent_id: str
    scopes: frozenset[str]
    expira_en: float
    revocado: bool = False


class BrokerZeroTrust:
    """Emite y valida tokens efimeros por agente/MCP con revocacion inmediata (ADR-047)."""

    def __init__(self, clave_maestra: Optional[bytes] = None) -> None:
        self._clave = clave_maestra or secrets.token_bytes(32)
        self._tokens: dict[str, TokenEfimeroAgente] = {}
        self._agentes_revocados: set[str] = set()
        self._auditoria: list[dict[str, Any]] = []

    def emitir_token(
        self,
        agent_id: str,
        scopes: set[str] | list[str] | tuple[str, ...],
        *,
        ttl_s: float = 300.0,
    ) -> TokenEfimeroAgente:
        ag = str(agent_id).strip()
        if not ag:
            raise ValueError("agent_id obligatorio.")
        scopes_norm = frozenset(str(s).strip() for s in scopes if str(s).strip())
        if "*" in scopes_norm:
            raise ValueError("El scope comodin '*' no esta permitido en BrokerZeroTrust; declare permisos explicitos.")
        self._agentes_revocados.discard(ag)
        nonce = secrets.token_hex(12)
        firma = hmac.new(self._clave, f"{ag}:{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        tok_str = f"gzt_{ag}_{nonce}_{firma}"
        reg = TokenEfimeroAgente(
            token=tok_str,
            agent_id=ag,
            scopes=scopes_norm,
            expira_en=time.time() + max(1.0, float(ttl_s)),
        )
        self._tokens[tok_str] = reg
        return reg

    def revocar_agente(self, agent_id: str) -> int:
        ag = str(agent_id).strip()
        self._agentes_revocados.add(ag)
        revocados = 0
        for reg in self._tokens.values():
            if reg.agent_id == ag and not reg.revocado:
                reg.revocado = True
                revocados += 1
        return revocados

    def revocar_todos(self) -> int:
        total = 0
        for reg in self._tokens.values():
            if not reg.revocado:
                reg.revocado = True
                total += 1
            self._agentes_revocados.add(reg.agent_id)
        return total

    def verificar_llamada(
        self,
        token: str,
        scope_requerido: str,
        *,
        ahora: Optional[float] = None,
    ) -> tuple[bool, str]:
        ts = float(ahora) if ahora is not None else time.time()
        reg = self._tokens.get(token)
        if reg is None:
            self._auditoria.append({"evento": "token_desconocido", "scope": scope_requerido})
            return False, "Token efimero desconocido."
        if reg.revocado or reg.agent_id in self._agentes_revocados:
            self._auditoria.append({"evento": "token_revocado", "agent_id": reg.agent_id})
            return False, f"Acceso revocado para agente '{reg.agent_id}'."
        if ts > reg.expira_en:
            return False, f"Token expirado para agente '{reg.agent_id}'."
        if scope_requerido not in reg.scopes:
            self._auditoria.append(
                {"evento": "scope_denegado", "agent_id": reg.agent_id, "scope": scope_requerido}
            )
            return False, f"Agente '{reg.agent_id}' carece del permiso '{scope_requerido}'."
        return True, "OK"


class ControladorEncadenamientoMCP:
    """Impide delegacion de permisos no poseidos y corta bucles MCP (ADR-049)."""

    def __init__(self, max_hop_depth: int = 3) -> None:
        self.max_hop_depth = max(1, int(max_hop_depth))

    def validar_delegacion(
        self,
        *,
        scopes_emisor: set[str] | frozenset[str],
        scopes_receptor: set[str] | frozenset[str],
        permiso_solicitado: str,
        hop_depth: int,
    ) -> tuple[bool, frozenset[str], str]:
        if int(hop_depth) > self.max_hop_depth:
            return (
                False,
                frozenset(),
                f"Profundidad de encadenamiento MCP excedida ({hop_depth} > {self.max_hop_depth}).",
            )
        interseccion = frozenset(scopes_emisor) & frozenset(scopes_receptor)
        if permiso_solicitado not in interseccion:
            return (
                False,
                interseccion,
                f"Delegacion denegada: '{permiso_solicitado}' fuera de la interseccion de permisos.",
            )
        return True, interseccion, "OK"


@dataclass(frozen=True)
class ResultadoDLP:
    permitido: bool
    motivo: str
    hallazgos: list[str] = field(default_factory=list)


class InspectorDLPSalida:
    """Inspecciona salidas de red buscando secretos, PII y dominios fuera de allowlist (ADR-051)."""

    def __init__(
        self,
        dominios_permitidos: Optional[set[str] | list[str]] = None,
        *,
        permitir_cualquier_dominio: bool = False,
    ) -> None:
        self.dominios_permitidos = {
            d.strip().lower() for d in (dominios_permitidos or ()) if d.strip()
        }
        self.permitir_cualquier_dominio = bool(permitir_cualquier_dominio)
        self._sanitizador = SanitizadorPrivacidad(modo="rgpd_estricto")

    def inspeccionar_salida(
        self,
        url: str,
        cuerpo: str = "",
        *,
        bunker_cerrado: bool = True,
    ) -> ResultadoDLP:
        if bunker_cerrado:
            return ResultadoDLP(
                permitido=False,
                motivo="Salida bloqueada: Modo Bunker cerrado.",
                hallazgos=["bunker_cerrado"],
            )

        host = (urlparse(url).hostname or "").lower()
        if not self.permitir_cualquier_dominio:
            if not self.dominios_permitidos:
                return ResultadoDLP(
                    permitido=False,
                    motivo="Salida bloqueada: egress allowlist vacia (politica fail-closed).",
                    hallazgos=["egress_sin_allowlist"],
                )
            if host not in self.dominios_permitidos:
                return ResultadoDLP(
                    permitido=False,
                    motivo=f"Dominio '{host}' fuera de la egress allowlist.",
                    hallazgos=[f"egress_bloqueado:{host}"],
                )

        superficie = f"{url}\n{cuerpo}"
        hallazgos: list[str] = []
        if _RE_SECRETOS_SALIDA.search(superficie):
            hallazgos.append("secreto_o_token_detectado")

        res_pii = self._sanitizador.sanitizar_texto(superficie, origen="dlp_egress")
        if res_pii.texto_sanitizado != superficie:
            hallazgos.append("pii_detectada")

        if hallazgos:
            return ResultadoDLP(
                permitido=False,
                motivo="Exfiltracion potencial bloqueada por DLP.",
                hallazgos=hallazgos,
            )
        return ResultadoDLP(permitido=True, motivo="OK", hallazgos=[])


class GestorKillSwitch:
    """Parada de emergencia determinista: revoca tokens, cancela Worker y guarda paquete forense (ADR-055)."""

    def __init__(
        self,
        *,
        broker: Optional[BrokerZeroTrust] = None,
        worker_store: Optional[Any] = None,
        forensic_dir: Optional[Path] = None,
    ) -> None:
        self.broker = broker
        self.worker_store = worker_store
        self.forensic_dir = Path(forensic_dir) if forensic_dir is not None else None
        self.bunker_forzado_cerrado = False

    def activar(self, motivo: str = "Incidente de seguridad") -> dict[str, Any]:
        tokens_rev = self.broker.revocar_todos() if self.broker is not None else 0
        tareas_canceladas = 0
        if self.worker_store is not None:
            for estado_activo in ("queued", "running"):
                while True:
                    pendientes = self.worker_store.listar_tareas(status=estado_activo, limit=500)
                    if not pendientes:
                        break
                    for t in pendientes:
                        self.worker_store.cancelar_tarea(t["task_id"])
                        tareas_canceladas += 1

        self.bunker_forzado_cerrado = True
        evidencia = {
            "timestamp": time.time(),
            "motivo": motivo,
            "tokens_revocados": tokens_rev,
            "tareas_worker_canceladas": tareas_canceladas,
            "bunker_cerrado": True,
        }
        ruta_forense: Optional[str] = None
        if self.forensic_dir is not None:
            self.forensic_dir.mkdir(parents=True, exist_ok=True)
            destino = self.forensic_dir / f"killswitch_{int(time.time())}.json"
            destino.write_text(json.dumps(evidencia, indent=2, ensure_ascii=False), encoding="utf-8")
            ruta_forense = str(destino)
        evidencia["ruta_forense"] = ruta_forense
        return evidencia
