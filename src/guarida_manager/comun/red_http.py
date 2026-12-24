# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Helpers HTTP JSON seguros (`urllib`) con validacion opcional de hosts HTTPS."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Iterable, Optional


def validar_url_https_permitida(
    url: str,
    hosts_permitidos: Optional[Iterable[str]] = None,
) -> str:
    """Valida esquema HTTPS y, si se indica, que el host pertenezca a la lista blanca."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Solo se permiten URLs HTTPS: '{url}'")
    if hosts_permitidos is not None:
        permitidos = {h.strip().lower() for h in hosts_permitidos}
        if parsed.netloc.lower() not in permitidos:
            raise ValueError(f"Host no permitido: '{parsed.netloc}'")
    return url


def obtener_json_http(
    url: str,
    timeout_s: float = 10.0,
    headers: Optional[dict[str, str]] = None,
    hosts_permitidos: Optional[Iterable[str]] = None,
) -> Any:
    """Realiza un GET HTTP/HTTPS y parsea la respuesta JSON."""
    if hosts_permitidos is not None:
        validar_url_https_permitida(url, hosts_permitidos)
    cabeceras = {"User-Agent": "GuarIdA/1.0", "Accept": "application/json"}
    if headers:
        cabeceras.update(headers)
    req = urllib.request.Request(url, headers=cabeceras, method="GET")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def enviar_json_http(
    url: str,
    payload: Any,
    timeout_s: float = 10.0,
    headers: Optional[dict[str, str]] = None,
    hosts_permitidos: Optional[Iterable[str]] = None,
) -> Any:
    """Realiza un POST JSON HTTP/HTTPS y parsea la respuesta JSON."""
    if hosts_permitidos is not None:
        validar_url_https_permitida(url, hosts_permitidos)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    cabeceras = {
        "User-Agent": "GuarIdA/1.0",
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
    }
    if headers:
        cabeceras.update(headers)
    req = urllib.request.Request(url, data=data, headers=cabeceras, method="POST")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}
