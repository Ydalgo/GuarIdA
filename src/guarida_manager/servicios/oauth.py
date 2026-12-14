# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Asistente OAuth2 PKCE y auto-refresh de tokens para Google y Microsoft en SIL (ADR-032)."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

from guarida_manager.servicios.autoridad import GestorCentralizadoAutoridad


@dataclass(frozen=True)
class _ConfigOAuthProveedor:
    nombre: str
    auth_url: str
    token_url: str
    scopes_defecto: tuple[str, ...]
    conector_ids: tuple[str, ...]


_PROVEEDORES_OAUTH: dict[str, _ConfigOAuthProveedor] = {
    "google": _ConfigOAuthProveedor(
        nombre="Google Workspace (Gmail, Calendar, Drive, Docs)",
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        scopes_defecto=(
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/documents",
        ),
        conector_ids=("google_workspace", "google_drive_docs"),
    ),
    "microsoft": _ConfigOAuthProveedor(
        nombre="Microsoft 365 (Outlook, Calendar, OneDrive)",
        auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        scopes_defecto=(
            "offline_access",
            "User.Read",
            "Mail.ReadWrite",
            "Mail.Send",
            "Calendars.ReadWrite",
            "Files.ReadWrite",
        ),
        conector_ids=("microsoft_graph", "onedrive_graph"),
    ),
}


def _generar_pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class GestorOAuthSIL:
    """Gestiona flujos OAuth2 PKCE, almacenamiento aislado y refresh automatico de tokens."""

    def __init__(
        self,
        autoridad: Optional[GestorCentralizadoAutoridad] = None,
        timeout_s: float = 15.0,
    ) -> None:
        self.autoridad = autoridad or GestorCentralizadoAutoridad()
        self.timeout_s = float(timeout_s)
        self._estados_pendientes: dict[str, dict[str, Any]] = {}
        self._sesiones: dict[str, dict[str, Any]] = {}

    def iniciar_flujo(
        self,
        proveedor: str,
        client_id: str,
        redirect_uri: str,
        scopes: Optional[list[str]] = None,
        client_secret: Optional[str] = None,
    ) -> dict[str, Any]:
        prov = str(proveedor or "").strip().lower()
        if prov not in _PROVEEDORES_OAUTH:
            raise ValueError(f"Proveedor OAuth no soportado: '{proveedor}'.")
        cid = str(client_id or "").strip()
        ruri = str(redirect_uri or "").strip()
        if not cid or not ruri:
            raise ValueError("'client_id' y 'redirect_uri' son obligatorios.")

        cfg = _PROVEEDORES_OAUTH[prov]
        verifier, challenge = _generar_pkce()
        state = secrets.token_urlsafe(24)
        scopes_final = tuple(scopes) if scopes else cfg.scopes_defecto

        self._estados_pendientes[state] = {
            "proveedor": prov,
            "client_id": cid,
            "client_secret": client_secret or "",
            "redirect_uri": ruri,
            "code_verifier": verifier,
            "scopes": list(scopes_final),
            "expira_en": time.time() + 600.0,
        }

        params = {
            "client_id": cid,
            "redirect_uri": ruri,
            "response_type": "code",
            "scope": " ".join(scopes_final),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
        }
        return {
            "ok": True,
            "proveedor": prov,
            "state": state,
            "auth_url": f"{cfg.auth_url}?{urllib.parse.urlencode(params)}",
        }

    def _intercambiar_token(self, token_url: str, form: dict[str, str]) -> dict[str, Any]:
        body = urllib.parse.urlencode(form).encode("utf-8")
        req = urllib.request.Request(
            token_url,
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "GuarIdA-SIL/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")

    def _sincronizar_en_autoridad(self, prov: str, access_token: str) -> None:
        cfg = _PROVEEDORES_OAUTH[prov]
        for cid in cfg.conector_ids:
            self.autoridad.registrar_secreto_conector(cid, access_token)

    def completar_callback(self, state: str, code: str) -> dict[str, Any]:
        pend = self._estados_pendientes.pop(str(state or ""), None)
        if pend is None or time.time() > float(pend["expira_en"]):
            raise ValueError("Estado OAuth invalido o caducado.")
        if not str(code or "").strip():
            raise ValueError("Codigo de autorizacion OAuth vacio.")

        prov = pend["proveedor"]
        cfg = _PROVEEDORES_OAUTH[prov]
        form = {
            "grant_type": "authorization_code",
            "code": str(code).strip(),
            "redirect_uri": pend["redirect_uri"],
            "client_id": pend["client_id"],
            "code_verifier": pend["code_verifier"],
        }
        if pend["client_secret"]:
            form["client_secret"] = pend["client_secret"]

        tok = self._intercambiar_token(cfg.token_url, form)
        access_token = str(tok.get("access_token") or "")
        if not access_token:
            raise RuntimeError("El proveedor OAuth no devolvio access_token.")

        expires_in = int(tok.get("expires_in", 3600))
        self._sesiones[prov] = {
            "client_id": pend["client_id"],
            "client_secret": pend["client_secret"],
            "access_token": access_token,
            "refresh_token": str(tok.get("refresh_token") or ""),
            "expires_at": time.time() + max(60, expires_in),
            "scopes": pend["scopes"],
        }
        self._sincronizar_en_autoridad(prov, access_token)
        return {"ok": True, "proveedor": prov, "conectado": True, "expira_en_s": expires_in}

    def refrescar_token(self, proveedor: str) -> dict[str, Any]:
        prov = str(proveedor or "").strip().lower()
        ses = self._sesiones.get(prov)
        if not ses or not ses.get("refresh_token"):
            raise ValueError(f"No hay refresh_token disponible para '{prov}'.")

        cfg = _PROVEEDORES_OAUTH[prov]
        form = {
            "grant_type": "refresh_token",
            "refresh_token": ses["refresh_token"],
            "client_id": ses["client_id"],
        }
        if ses.get("client_secret"):
            form["client_secret"] = ses["client_secret"]

        tok = self._intercambiar_token(cfg.token_url, form)
        access_token = str(tok.get("access_token") or "")
        if not access_token:
            raise RuntimeError(f"No se pudo refrescar el token de '{prov}'.")

        expires_in = int(tok.get("expires_in", 3600))
        ses["access_token"] = access_token
        if tok.get("refresh_token"):
            ses["refresh_token"] = str(tok["refresh_token"])
        ses["expires_at"] = time.time() + max(60, expires_in)
        self._sincronizar_en_autoridad(prov, access_token)
        return {"ok": True, "proveedor": prov, "refrescado": True, "expira_en_s": expires_in}

    def obtener_token_valido(self, proveedor: str) -> str:
        prov = str(proveedor or "").strip().lower()
        ses = self._sesiones.get(prov)
        if not ses:
            raise ValueError(f"Proveedor '{prov}' no conectado.")
        if time.time() >= float(ses["expires_at"]) - 60.0:
            self.refrescar_token(prov)
        return str(self._sesiones[prov]["access_token"])

    def obtener_estado(self) -> dict[str, Any]:
        ahora = time.time()
        estado = {}
        for prov, cfg in _PROVEEDORES_OAUTH.items():
            ses = self._sesiones.get(prov)
            estado[prov] = {
                "nombre": cfg.nombre,
                "conectado": bool(ses and ses.get("access_token")),
                "expirado": bool(ses and ahora >= float(ses.get("expires_at", 0))),
                "tiene_refresh": bool(ses and ses.get("refresh_token")),
                "scopes": list(ses.get("scopes", [])) if ses else list(cfg.scopes_defecto),
            }
        return {"ok": True, "proveedores": estado}
