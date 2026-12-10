# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Politica determinista de origen de red, proxy confiable y proteccion CSRF."""

import ipaddress
import urllib.parse
from typing import Any, Mapping, Optional


def es_ip_loopback(client_address: Optional[tuple[Any, ...]]) -> bool:
    """Comprueba la IP real del socket TCP mediante ipaddress (no la cabecera Host)."""
    ip_raw = str((client_address or ("",))[0] or "").strip()
    if not ip_raw:
        return False
    ip_sin_zona = ip_raw.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(ip_sin_zona)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        return addr.is_loopback
    except ValueError:
        return False


def es_proxy_local_confiable(client_address: Optional[tuple[Any, ...]], tunel_activo: bool) -> bool:
    """Solo confia en cabeceras reenviadas cuando llegan por loopback con tunel activo."""
    return bool(tunel_activo) and es_ip_loopback(client_address)


def es_peticion_externa(
    client_address: Optional[tuple[Any, ...]],
    headers: Mapping[str, str],
) -> bool:
    """Detecta si la peticion llega desde fuera de loopback real o atravesando proxy/tunel."""
    if not es_ip_loopback(client_address):
        return True
    if (
        headers.get("Cf-Connecting-Ip")
        or headers.get("X-Forwarded-For")
        or headers.get("X-Forwarded-Host")
    ):
        return True
    host = (headers.get("Host") or "").strip().lower()
    if not host:
        return False
    if any(ch in host for ch in ("/", "\\", "?", "#", "@", " ", "\t")):
        return True
    try:
        parsed = urllib.parse.urlparse(f"http://{host}")
        _ = parsed.port
    except ValueError:
        return True
    if parsed.username is not None or parsed.password is not None or parsed.path or parsed.query or parsed.fragment:
        return True
    hostname = (parsed.hostname or "").lower()
    return hostname not in ("127.0.0.1", "localhost", "::1")


def es_peticion_https(
    client_address: Optional[tuple[Any, ...]],
    headers: Mapping[str, str],
    tunel_activo: bool,
) -> bool:
    """Determina si la peticion circula por HTTPS (tunel activo o proxy local confiable)."""
    if tunel_activo:
        return True
    if es_proxy_local_confiable(client_address, tunel_activo):
        proto = (headers.get("X-Forwarded-Proto") or "").strip().lower()
        cf_vis = (headers.get("Cf-Visitor") or "").strip().lower()
        return proto == "https" or "https" in cf_vis
    return False


def validar_origen_csrf(
    headers: Mapping[str, str],
    proxy_local_confiable: bool = False,
    requerir_origen_en_cookie: bool = False,
) -> bool:
    """Bloquea peticiones mutadoras cross-site mediante Sec-Fetch-Site y Origin/Referer."""
    sec_fetch_site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        return False
    origin = (headers.get("Origin") or "").strip()
    if not origin:
        if requerir_origen_en_cookie:
            referer = (headers.get("Referer") or "").strip()
            if not referer:
                return False
            origin = referer
        else:
            return True
    if origin.lower() == "null":
        return False
    parsed_origin = urllib.parse.urlparse(origin)
    origin_netloc = parsed_origin.netloc.lower()
    if not origin_netloc:
        return False
    hosts_permitidos = set()
    host_hdr = (headers.get("Host") or "").strip().lower()
    if host_hdr:
        hosts_permitidos.add(host_hdr)
    if proxy_local_confiable:
        xfh = (headers.get("X-Forwarded-Host") or "").strip().lower()
        if xfh:
            hosts_permitidos.add(xfh)
    if origin_netloc in hosts_permitidos:
        return True
    if host_hdr and parsed_origin.hostname in ("127.0.0.1", "localhost", "::1"):
        try:
            host_parsed = urllib.parse.urlparse(f"http://{host_hdr}")
            if host_parsed.hostname in ("127.0.0.1", "localhost", "::1") and parsed_origin.port == host_parsed.port:
                return True
        except ValueError:
            return False
    return False
