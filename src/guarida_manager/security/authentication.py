# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestion de tokens con rol, cookies HMAC y limitacion de intentos por IP para la web de GuarIdA."""

import hashlib
import hmac
import secrets
import threading
import time
from typing import Mapping, Optional

from guarida_manager.security.authorization import ROL_ADMIN, ROL_OPERADOR, ROLES_VALIDOS


class GestorAutenticacionWeb:
    """Encapsula secretos efimeros, tokens por rol, cookies firmadas y rate-limit por IP."""

    def __init__(self, lock: Optional[threading.RLock] = None) -> None:
        self._lock = lock or threading.RLock()
        self.secreto_cookie: bytes = secrets.token_bytes(32)
        self.token_acceso_lan: str = secrets.token_urlsafe(18)
        self.fallos_por_ip: dict[str, list[float]] = {}
        self.fallos_bearer_por_ip: dict[str, list[float]] = {}
        self.tokens_por_rol: dict[str, str] = {}

    def emitir_token_sesion(self, rol: str = ROL_OPERADOR) -> str:
        """Emite un token con scope especifico (solo_lectura, operador o admin)."""
        rol_norm = str(rol or ROL_OPERADOR).strip()
        if rol_norm not in ROLES_VALIDOS:
            raise ValueError(f"Rol de sesion no valido: {rol}")
        tok = secrets.token_urlsafe(18)
        with self._lock:
            self.tokens_por_rol[tok] = rol_norm
        return tok

    def revocar_token_sesion(self, token: str) -> bool:
        with self._lock:
            return self.tokens_por_rol.pop(str(token or "").strip(), None) is not None

    def permite_intento_auth(self, ip_origen: str, max_fallos: int = 10, ventana_s: float = 60.0) -> bool:
        """Limita intentos fallidos de autenticacion por IP (proteccion fuerza bruta)."""
        ahora = time.monotonic()
        ip_key = str(ip_origen or "desconocida")
        with self._lock:
            recientes = [ts for ts in self.fallos_por_ip.get(ip_key, []) if (ahora - ts) <= ventana_s]
            self.fallos_por_ip[ip_key] = recientes
            return len(recientes) < max_fallos

    def registrar_resultado_auth(self, ip_origen: str, exito: bool) -> None:
        ip_key = str(ip_origen or "desconocida")
        with self._lock:
            if exito:
                self.fallos_por_ip.pop(ip_key, None)
            else:
                ahora = time.monotonic()
                if len(self.fallos_por_ip) > 256:
                    self.fallos_por_ip = {
                        k: [ts for ts in v if (ahora - ts) <= 120.0]
                        for k, v in self.fallos_por_ip.items()
                        if any((ahora - ts) <= 120.0 for ts in v)
                    }
                lista = self.fallos_por_ip.setdefault(ip_key, [])
                lista.append(ahora)
                if len(lista) > 30:
                    self.fallos_por_ip[ip_key] = lista[-30:]

    def permite_intento_bearer(self, ip_origen: str, max_fallos: int = 12, ventana_s: float = 60.0) -> bool:
        """Limita intentos fallidos de Bearer por IP sin bloquear cookies HMAC legitimas."""
        ahora = time.monotonic()
        ip_key = str(ip_origen or "desconocida")
        with self._lock:
            recientes = [ts for ts in self.fallos_bearer_por_ip.get(ip_key, []) if (ahora - ts) <= ventana_s]
            self.fallos_bearer_por_ip[ip_key] = recientes
            return len(recientes) < max_fallos

    def registrar_resultado_bearer(self, ip_origen: str, exito: bool) -> None:
        ip_key = str(ip_origen or "desconocida")
        with self._lock:
            if exito:
                self.fallos_bearer_por_ip.pop(ip_key, None)
            else:
                ahora = time.monotonic()
                if len(self.fallos_bearer_por_ip) > 256:
                    self.fallos_bearer_por_ip = {
                        k: [ts for ts in v if (ahora - ts) <= 120.0]
                        for k, v in self.fallos_bearer_por_ip.items()
                        if any((ahora - ts) <= 120.0 for ts in v)
                    }
                lista = self.fallos_bearer_por_ip.setdefault(ip_key, [])
                lista.append(ahora)
                if len(lista) > 30:
                    self.fallos_bearer_por_ip[ip_key] = lista[-30:]

    def firma_cookie_remota(self, token: str, rol: Optional[str] = None) -> str:
        if rol and rol != ROL_ADMIN:
            mac = hmac.new(self.secreto_cookie, f"{rol}:{token}".encode("utf-8"), hashlib.sha256).hexdigest()
            return f"{rol}:{mac}"
        return hmac.new(self.secreto_cookie, token.encode("utf-8"), hashlib.sha256).hexdigest()

    def resolver_rol_token(self, token_candidato: str, token_admin_principal: Optional[str]) -> Optional[str]:
        cand = str(token_candidato or "").strip()
        if not cand:
            return None
        if token_admin_principal and hmac.compare_digest(cand, token_admin_principal):
            return ROL_ADMIN
        with self._lock:
            pares = list(self.tokens_por_rol.items())
        for tok, rol in pares:
            if hmac.compare_digest(cand, tok):
                return rol
        return None

    def validar_token(self, token_candidato: str, token_real: Optional[str]) -> bool:
        return self.resolver_rol_token(token_candidato, token_real) is not None

    def resolver_rol_cookie(self, firma_candidata: str, token_admin_principal: Optional[str]) -> Optional[str]:
        cand = str(firma_candidata or "").strip()
        if not cand:
            return None
        if ":" in cand:
            rol_cand, sep, mac_cand = cand.partition(":")
            if not sep or rol_cand not in ROLES_VALIDOS:
                return None
            with self._lock:
                pares = list(self.tokens_por_rol.items())
            for tok, rol in pares:
                if rol == rol_cand:
                    esperada = hmac.new(
                        self.secreto_cookie, f"{rol}:{tok}".encode("utf-8"), hashlib.sha256
                    ).hexdigest()
                    if hmac.compare_digest(mac_cand, esperada):
                        return rol
            return None
        if not token_admin_principal:
            return None
        firma_esperada = self.firma_cookie_remota(token_admin_principal)
        if hmac.compare_digest(cand, firma_esperada):
            return ROL_ADMIN
        return None

    def validar_cookie(self, firma_candidata: str, token_real: Optional[str]) -> bool:
        return self.resolver_rol_cookie(firma_candidata, token_real) is not None

    @staticmethod
    def construir_cookie_auth(firma: str, es_https: bool) -> str:
        base = f"guarida_auth={firma}; HttpOnly; SameSite=Lax; Path=/"
        return f"{base}; Secure" if es_https else base

    @staticmethod
    def leer_cookie(headers: Mapping[str, str], nombre: str) -> Optional[str]:
        cruda = headers.get("Cookie") or ""
        for parte in cruda.split(";"):
            k, sep, v = parte.strip().partition("=")
            if sep and k == nombre:
                return v.strip()
        return None
