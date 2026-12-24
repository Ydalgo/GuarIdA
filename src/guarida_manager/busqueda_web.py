# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Consulta opcional a internet con control de fuentes verificadas y aviso de riesgos (anti-fakenews)."""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import html
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Optional

DOMINIOS_WEB_CONFIABLES: tuple[str, ...] = (
    # Enciclopedias y datos abiertos
    "wikipedia.org",
    "wikidata.org",
    # Organismos oficiales, normativa, ciencia y clima
    "boe.es",
    "europa.eu",
    "who.int",
    "nih.gov",
    "aemet.es",
    "ine.es",
    "open-meteo.com",
    "unesco.org",
    "un.org",
    # Documentacion tecnica oficial y repositorios academicos
    "python.org",
    "github.com",
    "mozilla.org",
    "arxiv.org",
    "huggingface.co",
    # Competiciones oficiales
    "laliga.com",
    "rfef.es",
    "uefa.com",
    "fifa.com",
    "acb.com",
)

RIESGOS_BUSQUEDA_NO_VERIFICADA: list[str] = [
    "Posible desinformación, rumores o noticias falsas (fake news) sin contraste oficial.",
    "Riesgo de sesgo comercial, errores de transcripción o datos manipulados.",
    "Posible inyección de instrucciones maliciosas (prompt injection) ocultas en páginas externas.",
]

_RE_TAGS = re.compile(r"<[^>]+>")
_RE_NOISE_BLOCKS = re.compile(
    r"<(?:script|style|noscript|svg|nav|header|footer|aside)[^>]*>.*?</(?:script|style|noscript|svg|nav|header|footer|aside)>",
    re.IGNORECASE | re.DOTALL,
)
_RE_PROMPT_INJECTION = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|ignora\s+las\s+instrucciones|system\s*:|<\s*/?\s*system\s*>)",
    re.IGNORECASE,
)
_RE_TABLE = re.compile(r"<table[^>]*>(.*?)</table>", re.IGNORECASE | re.DOTALL)
_RE_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
_RE_CELL = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.IGNORECASE | re.DOTALL)
_RE_TEXT_BLOCK = re.compile(r"<(?:p|h1|h2|h3|li)[^>]*>(.*?)</(?:p|h1|h2|h3|li)>", re.IGNORECASE | re.DOTALL)
_RE_ANCHOR_TAG = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_RE_HREF_ATTR = re.compile(r'href\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_RE_CLASS_ATTR = re.compile(r'class\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_RE_DDG_SNIPPET = re.compile(
    r'class\s*=\s*["\'][^"\']*result[-_]+snippet[^"\']*["\'][^>]*>(.*?)</(?:a|div|span|td)>',
    re.IGNORECASE | re.DOTALL,
)
_RE_URL_TEXTO = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)


def clasificar_confianza_fuente(url: str) -> dict[str, Any]:
    """Determina si una URL pertenece a un dominio verificado/oficial."""
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower().strip(".")
    except Exception:
        host = ""
    confiable = any(host == d or host.endswith("." + d) for d in DOMINIOS_WEB_CONFIABLES) if host else False
    return {
        "dominio": host or "desconocido",
        "confiable": confiable,
        "nivel": "verificada" if confiable else "no_verificada",
    }


def _sanitizar_texto_externo(texto: str) -> str:
    return _RE_PROMPT_INJECTION.sub("[contenido filtrado]", texto or "")


def _limpiar_html(texto: str) -> str:
    sin_ruido = _RE_NOISE_BLOCKS.sub(" ", texto or "")
    sin_tags = _RE_TAGS.sub(" ", sin_ruido)
    desescapado = html.unescape(sin_tags)
    limpio = re.sub(r"\s+", " ", desescapado).strip()
    return _sanitizar_texto_externo(limpio)


def _limpiar_celda(texto: str) -> str:
    sin_tags = _RE_TAGS.sub(" ", texto or "")
    limpio = re.sub(r"\s+", " ", html.unescape(sin_tags)).strip()
    return _sanitizar_texto_externo(limpio)


def _desenvolver_url_ddg(href: str) -> str:
    raw = html.unescape((href or "").strip())
    if "uddg=" in raw:
        try:
            parsed = urllib.parse.urlparse(raw)
            qs = urllib.parse.parse_qs(parsed.query)
            if qs.get("uddg"):
                return urllib.parse.unquote(qs["uddg"][0])
        except Exception as _exc_ign:
            _log_exc.debug("Excepcion controlada en busqueda_web.py: %s", _exc_ign)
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


def extraer_contenido_estructurado_html(
    html_raw: str,
    consulta: str = "",
    max_chars: int = 2200,
) -> str:
    """Extrae tablas HTML compactas y bloques textuales relevantes, descartando menus/scripts."""
    sin_ruido = _RE_NOISE_BLOCKS.sub(" ", html_raw or "")
    terminos_q = {
        t for t in re.findall(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑ]{3,}", (consulta or "").lower())
        if t not in {"para", "como", "cual", "sobre", "tiene", "mira", "busca", "internet"}
    }

    partes: list[str] = []
    tablas_encontradas: list[tuple[int, str]] = []
    for t_html in _RE_TABLE.findall(sin_ruido):
        filas_txt: list[str] = []
        for tr_html in _RE_TR.findall(t_html)[:25]:
            celdas = [_limpiar_celda(c) for c in _RE_CELL.findall(tr_html)]
            celdas = [c for c in celdas if c]
            if len(celdas) >= 2:
                filas_txt.append(" | ".join(celdas[:10]))
        if len(filas_txt) >= 3:
            bloque_tabla = "\n".join(filas_txt)
            low_t = bloque_tabla.lower()
            score = sum(2 for term in terminos_q if term in low_t) + min(10, len(filas_txt))
            tablas_encontradas.append((score, bloque_tabla))

    if tablas_encontradas:
        tablas_encontradas.sort(key=lambda x: x[0], reverse=True)
        partes.append("[Tabla extraída]:\n" + tablas_encontradas[0][1])

    usado = sum(len(p) for p in partes)
    if usado < max_chars * 0.75:
        bloques_txt: list[tuple[float, int, str]] = []
        for idx, b_raw in enumerate(_RE_TEXT_BLOCK.findall(sin_ruido)[:140]):
            txt = _limpiar_celda(b_raw)
            if len(txt) < 35 or len(txt) > 500:
                continue
            low_b = txt.lower()
            if any(ruido in low_b for ruido in ("cookies", "política de privacidad", "suscríbete", "iniciar sesión")):
                continue
            solape = sum(1.0 for term in terminos_q if term in low_b)
            score = solape * 2.0 + (0.3 if re.search(r"\d", txt) else 0.0)
            if score > 0 or not partes:
                bloques_txt.append((score, idx, txt))
        bloques_txt.sort(key=lambda x: (-x[0], x[1]))
        seleccion = [t for _, _, t in sorted(bloques_txt[:8], key=lambda x: x[1])]
        if seleccion:
            partes.append("\n".join(seleccion))

    resultado = "\n\n".join(partes).strip()
    if len(resultado) > max_chars:
        resultado = resultado[:max_chars].rsplit("\n", 1)[0] + "\n..."
    return resultado


def _leer_pagina_web(
    url: str,
    consulta: str = "",
    timeout_s: float = 5.0,
    max_chars: int = 2200,
    fetcher: Optional[Callable[[str, float], str]] = None,
) -> str:
    """Descarga una URL y extrae tablas y contenido estructurado relevante."""
    try:
        if fetcher is not None:
            raw = fetcher(url, timeout_s)
        else:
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
                raw = resp.read(650_000).decode("utf-8", errors="replace")
        return extraer_contenido_estructurado_html(raw, consulta=consulta, max_chars=max_chars)
    except Exception:
        return ""


def extraer_urls_en_texto(texto: str) -> list[str]:
    return [m.group(0).rstrip(".,;:") for m in _RE_URL_TEXTO.finditer(texto or "")]


def buscar_en_internet(
    consulta: str,
    max_resultados: int = 6,
    timeout_s: float = 8.0,
    permitir_fuentes_no_verificadas: bool = False,
    fetcher: Optional[Callable[[str, float], str]] = None,
) -> dict[str, Any]:
    """Consulta internet priorizando fuentes verificadas; requiere confirmacion para fuentes no verificadas."""
    q = (consulta or "").strip()
    if not q:
        raise ValueError("Se requiere una consulta para buscar en internet.")
    if fetcher is None and os.environ.get("GUARIDA_MODO_OFFLINE", "").strip() == "1":
        raise ValueError("No se puede consultar a internet mientras el Modo Búnker esté activo.")

    urls_explicitas = extraer_urls_en_texto(q)
    consulta_sin_url = _RE_URL_TEXTO.sub("", q).strip() or q

    resultados: list[dict[str, Any]] = []
    fuentes: list[dict[str, Any]] = []
    bloques: list[str] = []
    dominios_no_verificados: list[str] = []

    # 1. URL explicita: comprobar confianza antes de leerla
    for u in urls_explicitas[:2]:
        conf = clasificar_confianza_fuente(u)
        if not conf["confiable"] and not permitir_fuentes_no_verificadas:
            if conf["dominio"] not in dominios_no_verificados:
                dominios_no_verificados.append(conf["dominio"])
            continue
        extracto_url = _leer_pagina_web(u, consulta=consulta_sin_url, max_chars=2400, fetcher=fetcher)
        if extracto_url:
            etiqueta = "Fuente verificada" if conf["confiable"] else "ADVERTENCIA: Fuente externa NO verificada"
            resultados.append({"titulo": u, "url": u, "resumen": extracto_url[:240], "confiable": conf["confiable"]})
            fuentes.append({"tipo": "web_internet", "archivo": u, "titulo": u, "confiable": conf["confiable"], "relevancia": 1.0})
            bloques.append(f"[{etiqueta} - Contenido directo de {u}]:\n{extracto_url}")

    if urls_explicitas and dominios_no_verificados and not bloques and not permitir_fuentes_no_verificadas:
        return {
            "consulta": q,
            "total": 0,
            "resultados": [],
            "fuentes": [],
            "contexto": "",
            "requiere_confirmacion_insegura": True,
            "dominios_no_verificados": dominios_no_verificados,
            "riesgos": list(RIESGOS_BUSQUEDA_NO_VERIFICADA),
        }

    if bloques and "[Tabla extraída]:" in bloques[0]:
        return {
            "consulta": q,
            "total": len(resultados),
            "resultados": resultados,
            "fuentes": fuentes,
            "contexto": "\n\n".join(bloques),
            "requiere_confirmacion_insegura": False,
            "dominios_no_verificados": dominios_no_verificados,
            "riesgos": [],
        }

    q_busqueda = consulta_sin_url
    if urls_explicitas and len(consulta_sin_url.split()) <= 2:
        parsed_u = urllib.parse.urlparse(urls_explicitas[0])
        slug = parsed_u.path.replace("/", " ").replace("-", " ").replace(".shtml", "").replace(".html", "").strip()
        q_busqueda = f"{consulta_sin_url} {slug}".strip()

    q_enc = urllib.parse.quote_plus(q_busqueda)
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

    if not pares and not bloques and ultimo_error is not None:
        raise RuntimeError(f"No se pudo completar la búsqueda web: {ultimo_error}")

    chars_extraidos = 0
    tiene_tabla = False
    for idx, (titulo, url_limpia, resumen) in enumerate(pares):
        conf = clasificar_confianza_fuente(url_limpia)
        if not conf["confiable"]:
            if conf["dominio"] not in dominios_no_verificados:
                dominios_no_verificados.append(conf["dominio"])
            if not permitir_fuentes_no_verificadas:
                continue

        extracto = ""
        if fetcher is None and idx < 6 and (not tiene_tabla and chars_extraidos < 2600):
            extracto = _leer_pagina_web(url_limpia, consulta=q_busqueda, max_chars=2200)
            if "[Tabla extraída]:" in extracto:
                tiene_tabla = True
            chars_extraidos += len(extracto)

        etiqueta = "Fuente verificada" if conf["confiable"] else "ADVERTENCIA: Fuente externa NO verificada"
        resultados.append({
            "titulo": titulo,
            "url": url_limpia,
            "resumen": resumen,
            "confiable": conf["confiable"],
        })
        fuentes.append({
            "tipo": "web_internet",
            "archivo": url_limpia,
            "titulo": titulo,
            "confiable": conf["confiable"],
            "relevancia": round(max(0.5, 1.0 - idx * 0.1), 2),
        })
        bloque = (
            f"[Resultado Web {len(resultados)} ({etiqueta}): {titulo}]\n"
            f"URL: {url_limpia}\nResumen: {resumen or 'Sin extracto'}"
        )
        if extracto:
            bloque += f"\nDatos extraídos:\n{extracto}"
        bloques.append(bloque)

    # Si en modo seguro solo hubo paginas verificadas sin datos reales (ej. JS-only) y hay otras fuentes externas,
    # pedir confirmacion en lugar de dejar que el modelo alucine una tabla con solo meta-descripciones.
    datos_suficientes = tiene_tabla or chars_extraidos >= 160 or (fetcher is not None and bool(bloques))
    requiere_confirmacion_insegura = (
        not permitir_fuentes_no_verificadas
        and bool(dominios_no_verificados)
        and (not bloques or not datos_suficientes)
    )

    return {
        "consulta": q,
        "total": len(resultados),
        "resultados": resultados,
        "fuentes": fuentes,
        "contexto": "\n\n".join(bloques),
        "requiere_confirmacion_insegura": requiere_confirmacion_insegura,
        "dominios_no_verificados": dominios_no_verificados,
        "riesgos": list(RIESGOS_BUSQUEDA_NO_VERIFICADA) if requiere_confirmacion_insegura else [],
    }


def investigar_multifuente_con_contraste(
    consulta: str,
    fuentes_recuperadas: list[dict[str, Any]],
    bunker_abierto: bool,
) -> dict[str, Any]:
    """Contrasta >= 2 fuentes independientes y genera citas verificables [URL | fecha] (ADR-060)."""
    if not bunker_abierto:
        return {
            "ok": False,
            "motivo": "Modo Bunker cerrado: investigacion web bloqueada.",
            "citas": [],
            "contradicciones": [],
            "incertidumbre": True,
        }

    fuentes_validas = [f for f in (fuentes_recuperadas or []) if str(f.get("url") or "").strip()]
    dominios = {
        urllib.parse.urlparse(str(f["url"])).netloc.lower()
        for f in fuentes_validas
        if urllib.parse.urlparse(str(f["url"])).netloc
    }
    posturas: set[str] = set()
    citas: list[str] = []
    for f in fuentes_validas:
        url = str(f["url"]).strip()
        fecha = str(f.get("fecha") or "sin-fecha").strip()
        citas.append(f"[{url} | {fecha}]")
        postura = str(f.get("postura") or "").strip().lower()
        if postura:
            posturas.add(postura)

    contradicciones: list[str] = []
    if len(posturas) > 1:
        contradicciones.append(f"Discrepancia detectada entre fuentes: {sorted(posturas)}")
    if len(dominios) < 2:
        contradicciones.append("Menos de 2 dominios independientes consultados; evidencia parcial.")

    return {
        "ok": True,
        "consulta": (consulta or "").strip(),
        "total_fuentes": len(fuentes_validas),
        "dominios_independientes": len(dominios),
        "cumple_minimo_fuentes": len(dominios) >= 2,
        "incertidumbre": bool(contradicciones),
        "contradicciones": contradicciones,
        "citas": citas,
    }
