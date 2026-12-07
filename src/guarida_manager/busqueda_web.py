"""Consulta opcional a internet para informacion actualizada (requiere bunker abierto y autorizacion)."""

from __future__ import annotations

import html
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

_RE_TAGS = re.compile(r"<[^>]+>")
_RE_SCRIPT_STYLE = re.compile(r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>", re.IGNORECASE | re.DOTALL)
_RE_ANCHOR_TAG = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_RE_HREF_ATTR = re.compile(r'href\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_RE_CLASS_ATTR = re.compile(r'class\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_RE_DDG_SNIPPET = re.compile(
    r'class\s*=\s*["\'][^"\']*result[-_]+snippet[^"\']*["\'][^>]*>(.*?)</(?:a|div|span|td)>',
    re.IGNORECASE | re.DOTALL,
)


def _limpiar_html(texto: str) -> str:
    sin_scripts = _RE_SCRIPT_STYLE.sub(" ", texto or "")
    sin_tags = _RE_TAGS.sub(" ", sin_scripts)
    desescapado = html.unescape(sin_tags)
    return re.sub(r"\s+", " ", desescapado).strip()


def _desenvolver_url_ddg(href: str) -> str:
    raw = html.unescape((href or "").strip())
    if "uddg=" in raw:
        try:
            parsed = urllib.parse.urlparse(raw)
            qs = urllib.parse.parse_qs(parsed.query)
            if qs.get("uddg"):
                return urllib.parse.unquote(qs["uddg"][0])
        except Exception:
            pass
    if raw.startswith("//"):
        return "https:" + raw
    return raw


def _extraer_resultados_ddg(html_resp: str, limite: int) -> list[tuple[str, str, str]]:
    """Extrae `(titulo, url, resumen)` tanto de DuckDuckGo Lite como de DuckDuckGo HTML."""
    enlaces: list[tuple[str, str]] = []
    for attrs, tit_raw in _RE_ANCHOR_TAG.findall(html_resp or ""):
        m_cls = _RE_CLASS_ATTR.search(attrs)
        if not m_cls:
            continue
        cls_val = m_cls.group(1).lower()
        if "result-link" not in cls_val and "result__a" not in cls_val:
            continue
        m_href = _RE_HREF_ATTR.search(attrs)
        if not m_href:
            continue
        titulo = _limpiar_html(tit_raw)
        url_limpia = _desenvolver_url_ddg(m_href.group(1))
        if titulo and url_limpia and url_limpia.startswith("http"):
            enlaces.append((titulo, url_limpia))

    snippets = _RE_DDG_SNIPPET.findall(html_resp or "")
    salida: list[tuple[str, str, str]] = []
    for idx, (titulo, url_limpia) in enumerate(enlaces[:limite]):
        resumen = _limpiar_html(snippets[idx]) if idx < len(snippets) else ""
        salida.append((titulo, url_limpia, resumen))
    return salida


def _leer_extracto_pagina(url: str, timeout_s: float = 3.5, max_chars: int = 750) -> str:
    """Lee un extracto limpio de texto de la pagina principal para enriquecer el snippet."""
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GuarIdA/1.0",
                "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            ct = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" not in ct and "text/plain" not in ct:
                return ""
            raw = resp.read(120_000).decode("utf-8", errors="replace")
        texto = _limpiar_html(raw)
        if len(texto) > max_chars:
            texto = texto[:max_chars].rsplit(" ", 1)[0] + "..."
        return texto
    except Exception:
        return ""


def buscar_en_internet(
    consulta: str,
    max_resultados: int = 4,
    timeout_s: float = 8.0,
    fetcher: Optional[Callable[[str, float], str]] = None,
) -> dict[str, Any]:
    """Consulta DuckDuckGo (Lite y HTML) y devuelve resultados limpios y estructurados."""
    q = (consulta or "").strip()
    if not q:
        raise ValueError("Se requiere una consulta para buscar en internet.")
    if fetcher is None and os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
        raise ValueError("No se puede consultar a internet mientras el Modo Búnker esté activo.")

    q_enc = urllib.parse.quote_plus(q)
    urls_motores = [
        f"https://lite.duckduckgo.com/lite/?q={q_enc}",
        f"https://html.duckduckgo.com/html/?q={q_enc}",
    ]

    def _fetch_default(target_url: str, to: float) -> str:
        req = urllib.request.Request(
            target_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GuarIdA/1.0",
                "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=to) as resp:
            return resp.read().decode("utf-8", errors="replace")

    lector = fetcher or _fetch_default
    limite = max(1, min(int(max_resultados), 8))
    pares: list[tuple[str, str, str]] = []
    ultimo_error: Optional[Exception] = None

    for url_motor in urls_motores:
        try:
            html_resp = lector(url_motor, timeout_s)
            pares = _extraer_resultados_ddg(html_resp, limite=limite)
            if pares:
                break
        except Exception as exc:
            ultimo_error = exc
            if fetcher is not None:
                break

    if not pares and ultimo_error is not None:
        raise RuntimeError(f"No se pudo completar la búsqueda web: {ultimo_error}")

    resultados: list[dict[str, str]] = []
    fuentes: list[dict[str, Any]] = []
    bloques: list[str] = []

    for idx, (titulo, url_limpia, resumen) in enumerate(pares):
        extracto = ""
        if fetcher is None and idx == 0:
            extracto = _leer_extracto_pagina(url_limpia)
        resultados.append({
            "titulo": titulo,
            "url": url_limpia,
            "resumen": resumen,
        })
        fuentes.append({
            "tipo": "web_internet",
            "archivo": url_limpia,
            "titulo": titulo,
            "relevancia": round(max(0.5, 1.0 - idx * 0.1), 2),
        })
        bloque = f"[Resultado Web {len(resultados)}: {titulo}]\nURL: {url_limpia}\nResumen: {resumen or 'Sin extracto'}"
        if extracto:
            bloque += f"\nExtracto: {extracto}"
        bloques.append(bloque)

    return {
        "consulta": q,
        "total": len(resultados),
        "resultados": resultados,
        "fuentes": fuentes,
        "contexto": "\n\n".join(bloques),
    }
