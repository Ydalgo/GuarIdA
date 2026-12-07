"""Consulta opcional a internet para informacion actualizada (requiere bunker abierto y autorizacion)."""

from __future__ import annotations

import html
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

_RE_TAGS = re.compile(r"<[^>]+>")
_RE_DDG_LINK = re.compile(
    r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_RE_DDG_SNIPPET = re.compile(
    r'class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</(?:a|div|span)>',
    re.IGNORECASE | re.DOTALL,
)


def _limpiar_html(texto: str) -> str:
    sin_tags = _RE_TAGS.sub(" ", texto or "")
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


def buscar_en_internet(
    consulta: str,
    max_resultados: int = 4,
    timeout_s: float = 8.0,
    fetcher: Optional[Callable[[str, float], str]] = None,
) -> dict[str, Any]:
    """Consulta DuckDuckGo HTML y devuelve resultados limpios y estructurados."""
    q = (consulta or "").strip()
    if not q:
        raise ValueError("Se requiere una consulta para buscar en internet.")
    if fetcher is None and os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
        raise ValueError("No se puede consultar a internet mientras el Modo Búnker esté activo.")

    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(q)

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

    html_resp = (fetcher or _fetch_default)(url, timeout_s)
    enlaces = _RE_DDG_LINK.findall(html_resp)
    snippets = _RE_DDG_SNIPPET.findall(html_resp)

    resultados: list[dict[str, str]] = []
    fuentes: list[dict[str, Any]] = []
    bloques: list[str] = []
    limite = max(1, min(int(max_resultados), 8))

    for idx, (href, tit_raw) in enumerate(enlaces[:limite]):
        titulo = _limpiar_html(tit_raw)
        url_limpia = _desenvolver_url_ddg(href)
        resumen = _limpiar_html(snippets[idx]) if idx < len(snippets) else ""
        if not titulo or not url_limpia:
            continue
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
        bloques.append(
            f"[Resultado Web {len(resultados)}: {titulo}]\nURL: {url_limpia}\nResumen: {resumen or 'Sin extracto'}"
        )

    return {
        "consulta": q,
        "total": len(resultados),
        "resultados": resultados,
        "fuentes": fuentes,
        "contexto": "\n\n".join(bloques),
    }
