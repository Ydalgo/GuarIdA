# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Gestor de túnel HTTPS saliente (cloudflared) para acceso remoto sin router ni dominio."""

import hmac
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from guarida_manager.downloader.tools import GestorHerramientasBunker
from guarida_manager.logger import obtener_logger

_logger_tun = obtener_logger("web.tunnel")

_REGEX_TRYCLOUDFLARE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


class GestorTunelRemoto:
    """Administra el ciclo de vida de un túnel cloudflared Quick Tunnel (Apache-2.0)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proceso: Optional[subprocess.Popen[str]] = None
        self._url_publica: Optional[str] = None
        self._token_acceso: Optional[str] = None
        self._codigo_canje_unico: Optional[str] = None
        self._puerto_local: Optional[int] = None
        self._error_ultimo: Optional[str] = None
        self._iniciando: bool = False

    def esta_activo(self) -> bool:
        with self._lock:
            return self._proceso is not None and self._proceso.poll() is None

    def obtener_token_interno(self) -> Optional[str]:
        """Devuelve el token real del tunel solo para validacion interna de sesion."""
        with self._lock:
            activo = self._proceso is not None and self._proceso.poll() is None
            return self._token_acceso if activo else None

    def canjear_codigo_unico(self, codigo: str) -> Optional[str]:
        """Canjea el codigo de un solo uso por el token interno y lo invalida inmediatamente."""
        cand = str(codigo or "").strip()
        if not cand:
            return None
        with self._lock:
            activo = self._proceso is not None and self._proceso.poll() is None
            if not activo or not self._codigo_canje_unico or not self._token_acceso:
                return None
            if hmac.compare_digest(cand, self._codigo_canje_unico):
                self._codigo_canje_unico = None
                return self._token_acceso
        return None

    def estado(self, incluir_secreto: bool = False) -> dict[str, Any]:
        with self._lock:
            activo = self._proceso is not None and self._proceso.poll() is None
            url = self._url_publica if activo else None
            token = self._token_acceso if activo else None
            enmascarado = f"{token[:4]}****" if token else None
            code = self._codigo_canje_unico if activo else None
            res: dict[str, Any] = {
                "activo": activo,
                "url_publica": url,
                "token_acceso": enmascarado,
                "url_con_token": None,
                "codigo_canje_disponible": bool(code),
                "puerto_local": self._puerto_local if activo else None,
                "pid": self._proceso.pid if (activo and self._proceso) else None,
                "error": self._error_ultimo,
            }
            if incluir_secreto and url and code:
                res["enlace_un_uso"] = f"{url}/?code={code}"
                res["codigo_un_uso"] = code
            return res

    def iniciar(
        self,
        puerto_local: int,
        timeout_segundos: float = 25.0,
        callback_progreso: Optional[Callable[[str, float], None]] = None,
    ) -> dict[str, Any]:
        """Descarga cloudflared si falta e inicia un túnel HTTPS apuntando a 127.0.0.1:puerto_local."""
        with self._lock:
            if self._proceso is not None and self._proceso.poll() is None:
                return self.estado(incluir_secreto=True)
            if self._iniciando:
                raise RuntimeError("El túnel remoto ya está iniciándose.")
            self._iniciando = True
            self._error_ultimo = None

        try:
            ruta_bin = GestorHerramientasBunker.resolver_ruta_ejecutable("cloudflared")
            if not ruta_bin:
                ruta_bin = GestorHerramientasBunker.descargar_y_desplegar(
                    "cloudflared",
                    callback_progreso=callback_progreso,
                )

            cmd = [
                str(Path(ruta_bin)),
                "tunnel",
                "--no-autoupdate",
                "--url",
                f"http://127.0.0.1:{int(puerto_local)}",
            ]
            proceso = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )

            evento_url = threading.Event()
            url_encontrada: list[str] = []
            ultimas_lineas: list[str] = []

            def _leer_salida() -> None:
                if proceso.stdout is None:
                    return
                try:
                    for linea in proceso.stdout:
                        texto = linea.strip()
                        if texto:
                            ultimas_lineas.append(texto)
                            if len(ultimas_lineas) > 20:
                                ultimas_lineas.pop(0)
                        match = _REGEX_TRYCLOUDFLARE.search(linea)
                        if match and not url_encontrada:
                            url_encontrada.append(match.group(0))
                            evento_url.set()
                except Exception as _exc_ign:
                    _logger_tun.debug("Excepcion controlada en web/tunnel.py: %s", _exc_ign)
                finally:
                    evento_url.set()

            hilo_lector = threading.Thread(target=_leer_salida, daemon=True)
            hilo_lector.start()

            deadline = time.monotonic() + timeout_segundos
            while time.monotonic() < deadline:
                if url_encontrada:
                    break
                if proceso.poll() is not None:
                    break
                evento_url.wait(timeout=0.2)

            if not url_encontrada:
                try:
                    proceso.terminate()
                    proceso.wait(timeout=2)
                except Exception:
                    try:
                        proceso.kill()
                    except Exception as _exc_ign:
                        _logger_tun.debug("Excepcion controlada en web/tunnel.py: %s", _exc_ign)
                detalle = " | ".join(ultimas_lineas[-3:]) if ultimas_lineas else "sin salida"
                with self._lock:
                    self._error_ultimo = f"No se obtuvo URL de trycloudflare.com ({detalle})"
                raise RuntimeError(self._error_ultimo)

            token = secrets.token_urlsafe(12)
            codigo_unico = secrets.token_urlsafe(12)
            with self._lock:
                self._proceso = proceso
                self._url_publica = url_encontrada[0]
                self._token_acceso = token
                self._codigo_canje_unico = codigo_unico
                self._puerto_local = int(puerto_local)
                self._error_ultimo = None

            return self.estado(incluir_secreto=True)
        finally:
            with self._lock:
                self._iniciando = False

    def detener(self) -> dict[str, Any]:
        """Detiene el proceso de cloudflared si está en ejecución."""
        with self._lock:
            proc = self._proceso
            self._proceso = None
            self._url_publica = None
            self._token_acceso = None
            self._codigo_canje_unico = None
            self._puerto_local = None

        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception as _exc_ign:
                    _logger_tun.debug("Excepcion controlada en web/tunnel.py: %s", _exc_ign)
        return self.estado()
