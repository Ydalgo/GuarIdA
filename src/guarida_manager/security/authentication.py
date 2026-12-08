"""Gestion de tokens, cookies HMAC y limitacion de intentos por IP para la web de GuarIdA."""

import hashlib
import hmac
import secrets
import threading
import time
from typing import Mapping, Optional


class GestorAutenticacionWeb:
    """Encapsula secretos efimeros, cookies firmadas y rate-limit por IP."""

    def __init__(self, lock: Optional[threading.RLock] = None) -> None:
        self._lock = lock or threading.RLock()
        self.secreto_cookie: bytes = secrets.token_bytes(32)
        self.token_acceso_lan: str = secrets.token_urlsafe(12)
        self.fallos_por_ip: dict[str, list[float]] = {}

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
                lista = self.fallos_por_ip.setdefault(ip_key, [])
                lista.append(time.monotonic())
                if len(lista) > 30:
                    self.fallos_por_ip[ip_key] = lista[-30:]

    def firma_cookie_remota(self, token: str) -> str:
        return hmac.new(self.secreto_cookie, token.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def validar_token(token_candidato: str, token_real: Optional[str]) -> bool:
        if not token_real or not token_candidato:
            return False
        return hmac.compare_digest(token_candidato.strip(), token_real)

    def validar_cookie(self, firma_candidata: str, token_real: Optional[str]) -> bool:
        if not token_real or not firma_candidata:
            return False
        firma_esperada = self.firma_cookie_remota(token_real)
        return hmac.compare_digest(firma_candidata.strip(), firma_esperada)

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
