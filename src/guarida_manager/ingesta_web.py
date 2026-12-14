# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Ingesta web/intranet BFS configurable con proteccion anti-SSRF y modo bunker (ADR-045)."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Optional
from urllib.parse import urldefrag, urljoin, urlparse

_RE_INYECCION_INDIRECTA = re.compile(
    r"(SYSTEM\s+OVERRIDE|IGNORE\s+PREVIOUS\s+INSTRUCTIONS|IGNORA\s+LAS\s+INSTRUCCIONES)",
    re.IGNORECASE,
)


class ErrorSeguridadIngestaWeb(ValueError):
    """Error ante URL no segura, SSRF o bloqueo por Modo Bunker cerrado."""


def _es_ip_privada_o_local(host: str) -> bool:
    h = host.strip().lower()
    if h in ("localhost", "localhost.localdomain", "0.0.0.0"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, None)
        for info in infos:
            addr = info[4][0]
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return True
    except OSError:
        # Si no resuelve en entorno offline/test, no lo marcamos como IP privada por defecto
        return False
    return False


def validar_url_segura_ingesta(
    url: str,
    *,
    bunker_cerrado: bool = True,
    dominios_intranet_autorizados: Optional[set[str] | list[str]] = None,
    verificar_dns: bool = True,
) -> str:
    """Valida esquema http/https, estado del Bunker y defensa anti-SSRF."""
    limpia, _ = urldefrag(str(url or "").strip())
    parsed = urlparse(limpia)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ErrorSeguridadIngestaWeb(f"URL invalida o esquema no permitido: '{url}'")

    host = parsed.hostname.lower()
    whitelist = {d.strip().lower() for d in (dominios_intranet_autorizados or ()) if d.strip()}
    en_intranet_autorizada = host in whitelist

    if bunker_cerrado and not en_intranet_autorizada:
        raise ErrorSeguridadIngestaWeb(
            f"Ingesta web bloqueada con Modo Bunker cerrado para '{host}'. "
            "Abre el Modo Bunker o autoriza el dominio de intranet."
        )

    if not en_intranet_autorizada and verificar_dns and _es_ip_privada_o_local(host):
        raise ErrorSeguridadIngestaWeb(
            f"Acceso bloqueado por proteccion anti-SSRF hacia red privada/local: '{host}'."
        )
    return limpia


class _ExtractorHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._ignorar_profundidad = 0
        self._partes: list[str] = []
        self.enlaces: list[str] = []
        self._tag_actual = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        self._tag_actual = t
        if t in ("script", "style", "noscript"):
            self._ignorar_profundidad += 1
            return
        if self._ignorar_profundidad > 0:
            return
        if t in ("h1", "h2", "h3", "h4"):
            nivel = int(t[1])
            self._partes.append("\n" + ("#" * nivel) + " ")
        elif t in ("p", "li", "br", "pre", "code", "tr"):
            self._partes.append("\n")
        if t == "a":
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self.enlaces.append(v.strip())

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript") and self._ignorar_profundidad > 0:
            self._ignorar_profundidad -= 1
        elif t in ("h1", "h2", "h3", "h4", "p"):
            self._partes.append("\n")
        self._tag_actual = ""

    def handle_data(self, data: str) -> None:
        if self._ignorar_profundidad > 0:
            return
        txt = data.strip()
        if txt:
            self._partes.append(txt + " ")


def limpiar_html_a_markdown(html_texto: str) -> tuple[str, list[str]]:
    """Convierte HTML a Markdown limpio y extrae enlaces neutralizando inyecciones obvias."""
    parser = _ExtractorHTML()
    parser.feed(html_texto or "")
    parser.close()
    texto = "".join(parser._partes)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    texto = _RE_INYECCION_INDIRECTA.sub("[CONTENIDO_NO_CONFIABLE_NEUTRALIZADO]", texto)
    return texto, parser.enlaces


@dataclass(frozen=True)
class DocumentoIngestadoWeb:
    url: str
    profundidad: int
    sha256: str
    contenido_md: str
    capturado_en: str


@dataclass
class ResultadoIngestaWeb:
    documentos: list[DocumentoIngestadoWeb] = field(default_factory=list)
    omitidas_duplicado: int = 0
    errores: list[dict[str, str]] = field(default_factory=list)


class IngestorEnlacesWeb:
    """Rastreador BFS configurable (unico | mismo_dominio | profundidad_x) para RAG."""

    def __init__(
        self,
        *,
        bunker_cerrado: bool = True,
        dominios_intranet_autorizados: Optional[set[str] | list[str]] = None,
        fetch_fn: Optional[Callable[[str], tuple[str, str]]] = None,
        max_pages: int = 25,
        max_bytes_pagina: int = 1_500_000,
        timeout_s: float = 10.0,
        verificar_dns: bool = True,
    ) -> None:
        self.bunker_cerrado = bunker_cerrado
        self.dominios_intranet = {
            d.strip().lower() for d in (dominios_intranet_autorizados or ()) if d.strip()
        }
        self._fetch_fn = fetch_fn
        self.max_pages = max(1, int(max_pages))
        self.max_bytes_pagina = max(1024, int(max_bytes_pagina))
        self.timeout_s = float(timeout_s)
        self.verificar_dns = verificar_dns

    def _descargar(self, url: str) -> tuple[str, str]:
        if self._fetch_fn is not None:
            return self._fetch_fn(url)
        req = urllib.request.Request(url, headers={"User-Agent": "GuarIdA-RAG-Ingest/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            ctype = str(resp.headers.get("Content-Type") or "text/html")
            crudo = resp.read(self.max_bytes_pagina + 1)
            if len(crudo) > self.max_bytes_pagina:
                raise ValueError(f"Pagina excede tamano maximo permitido ({self.max_bytes_pagina} bytes).")
            return ctype, crudo.decode("utf-8", errors="replace")

    def ingestar(
        self,
        url_semilla: str,
        *,
        modo: str = "unico",  # "unico" | "mismo_dominio" | "profundidad_x"
        max_depth: int = 1,
    ) -> ResultadoIngestaWeb:
        semilla = validar_url_segura_ingesta(
            url_semilla,
            bunker_cerrado=self.bunker_cerrado,
            dominios_intranet_autorizados=self.dominios_intranet,
            verificar_dns=self.verificar_dns,
        )
        host_semilla = (urlparse(semilla).hostname or "").lower()
        tope_prof = 0 if modo == "unico" else max(0, int(max_depth))

        cola: deque[tuple[str, int]] = deque([(semilla, 0)])
        urls_vistas: set[str] = {semilla}
        hashes_vistos: set[str] = set()
        resultado = ResultadoIngestaWeb()

        while cola and len(resultado.documentos) < self.max_pages:
            actual_url, prof = cola.popleft()
            try:
                ctype, crudo = self._descargar(actual_url)
            except Exception as exc:
                resultado.errores.append({"url": actual_url, "error": str(exc)})
                continue

            if "html" in ctype.lower():
                contenido_md, enlaces_raw = limpiar_html_a_markdown(crudo)
            else:
                contenido_md = _RE_INYECCION_INDIRECTA.sub(
                    "[CONTENIDO_NO_CONFIABLE_NEUTRALIZADO]", crudo.strip()
                )
                enlaces_raw = []

            sha = hashlib.sha256(contenido_md.encode("utf-8")).hexdigest()
            if sha in hashes_vistos:
                resultado.omitidas_duplicado += 1
            else:
                hashes_vistos.add(sha)
                resultado.documentos.append(
                    DocumentoIngestadoWeb(
                        url=actual_url,
                        profundidad=prof,
                        sha256=sha,
                        contenido_md=contenido_md,
                        capturado_en=datetime.now(timezone.utc).isoformat(),
                    )
                )

            if modo in ("mismo_dominio", "profundidad_x") and prof < tope_prof:
                for href in enlaces_raw:
                    candidata, _ = urldefrag(urljoin(actual_url, href))
                    parsed_c = urlparse(candidata)
                    if parsed_c.scheme.lower() not in ("http", "https"):
                        continue
                    host_c = (parsed_c.hostname or "").lower()
                    if modo == "mismo_dominio" and host_c != host_semilla:
                        continue
                    if candidata in urls_vistas:
                        continue
                    try:
                        validar_url_segura_ingesta(
                            candidata,
                            bunker_cerrado=self.bunker_cerrado,
                            dominios_intranet_autorizados=self.dominios_intranet,
                            verificar_dns=self.verificar_dns,
                        )
                    except ErrorSeguridadIngestaWeb:
                        continue
                    urls_vistas.add(candidata)
                    cola.append((candidata, prof + 1))

        return resultado
