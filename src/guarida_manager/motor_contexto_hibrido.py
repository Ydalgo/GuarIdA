# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Motor hibrido integral de sintetizacion, indexacion, recuperacion y envio de contexto (IDEA-078).

Adapta automaticamente la estrategia de contexto al perfil de hardware del equipo
(`ultra_light`, `light`, `standard`, `pro`), evitando desbordamientos de RAM/KV-cache
y maximizando la senal informativa por token.
"""

from __future__ import annotations

import logging as _logging_exc

_log_exc = _logging_exc.getLogger(__name__)

import hashlib
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Callable, Optional

from guarida_manager.arnes_modelo import _RE_ANCLA_LEGAL, _RE_FRASE_SPLIT

_RE_FECHA_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_RE_IMPORTE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:EUR|USD|\$|€|%)\b", re.IGNORECASE)
_RE_ACRONIMO = re.compile(r"\b[A-Z]{2,6}(?:-[A-Z0-9]{1,4})?\b")
_RE_TOKEN_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True)
class PerfilHardwareRAG:
    """Parametros de indexacion, recuperacion y poda segun recursos reales."""

    nombre: str                  # "ultra_light" | "light" | "standard" | "pro"
    max_frases_poda: int
    ctx_objetivo: int
    top_k_candidatos: int
    usar_resumen_jerarquico: bool
    modo_embedding: str          # "estatico" | "bajo_demanda" | "residente"
    ram_indice_max_mb: int

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


PERFILES_RAG: dict[str, PerfilHardwareRAG] = {
    "ultra_light": PerfilHardwareRAG(
        nombre="ultra_light",
        max_frases_poda=3,
        ctx_objetivo=2048,
        top_k_candidatos=4,
        usar_resumen_jerarquico=True,
        modo_embedding="estatico",
        ram_indice_max_mb=128,
    ),
    "light": PerfilHardwareRAG(
        nombre="light",
        max_frases_poda=4,
        ctx_objetivo=4096,
        top_k_candidatos=6,
        usar_resumen_jerarquico=True,
        modo_embedding="bajo_demanda",
        ram_indice_max_mb=384,
    ),
    "standard": PerfilHardwareRAG(
        nombre="standard",
        max_frases_poda=5,
        ctx_objetivo=8192,
        top_k_candidatos=8,
        usar_resumen_jerarquico=True,
        modo_embedding="residente",
        ram_indice_max_mb=1024,
    ),
    "pro": PerfilHardwareRAG(
        nombre="pro",
        max_frases_poda=7,
        ctx_objetivo=16384,
        top_k_candidatos=12,
        usar_resumen_jerarquico=True,
        modo_embedding="residente",
        ram_indice_max_mb=2048,
    ),
}


def determinar_perfil_hardware_rag(hw_info: Any) -> PerfilHardwareRAG:
    """Selecciona el perfil RAG optimo segun RAM total, GPU dedicada y GTT disponible."""
    ram_gb = float(getattr(hw_info, "ram_total_gb", 8.0) or 8.0)
    gtt_gb = float(getattr(hw_info, "gtt_disponible_gb", 0.0) or 0.0)
    tipo_gpu = str(getattr(hw_info, "tipo_gpu_principal", "") or "").lower()
    tiene_dgpu = any(k in tipo_gpu for k in ("nvidia", "cuda", "dedicada", "radeon_rx"))

    if (tiene_dgpu and gtt_gb >= 8.0) or ram_gb >= 32.0:
        return PERFILES_RAG["pro"]
    if ram_gb >= 16.0 or gtt_gb >= 6.0:
        return PERFILES_RAG["standard"]
    if ram_gb >= 8.0:
        return PERFILES_RAG["light"]
    return PERFILES_RAG["ultra_light"]


def extraer_anclas_documento(texto: str, max_anclas: int = 16) -> list[str]:
    """Extrae deterministamente articulos, fechas, importes y acronimos del documento."""
    if not texto:
        return []
    muestra = texto[:16000]
    anclas: list[str] = []
    for regex in (_RE_ANCLA_LEGAL, _RE_FECHA_ISO, _RE_IMPORTE, _RE_ACRONIMO):
        for m in regex.finditer(muestra):
            val = m.group(0).strip()
            if val and val not in anclas:
                anclas.append(val)
                if len(anclas) >= max_anclas:
                    return anclas
    return anclas


def generar_resumen_extractivo_documento(
    texto: str,
    ruta: str = "",
    max_frases: int = 5,
) -> str:
    """Genera un resumen extractivo determinista (tipo TextRank/TF) sin usar LLM."""
    cuerpo = (texto or "").strip()
    if not cuerpo:
        return ""
    frases = [f.strip() for f in _RE_FRASE_SPLIT.split(cuerpo) if len(f.strip()) >= 25]
    if not frases:
        return cuerpo[:400]
    if len(frases) <= max_frases:
        res = " ".join(frases)
        return f"[Resumen documento: {ruta}]\n{res}" if ruta else res

    freq = Counter(_RE_TOKEN_WORD.findall(cuerpo.lower()))
    puntuadas: list[tuple[float, int, str]] = []
    for idx, frase in enumerate(frases[:120]):
        palabras = [w for w in _RE_TOKEN_WORD.findall(frase.lower()) if len(w) >= 3]
        if not palabras:
            continue
        score = sum(freq[w] for w in palabras) / math.sqrt(len(palabras) + 1)
        if idx < 3:
            score *= 1.25  # Priorizar cabecera/introduccion
        if _RE_ANCLA_LEGAL.search(frase) or _RE_IMPORTE.search(frase):
            score *= 1.15
        puntuadas.append((score, idx, frase))

    top = sorted(puntuadas, key=lambda x: x[0], reverse=True)[:max_frases]
    ordenadas = [frase for _, _, frase in sorted(top, key=lambda x: x[1])]
    resumen = " [...] ".join(ordenadas)
    return f"[Resumen documento: {ruta}]\n{resumen}" if ruta else resumen


def construir_texto_indice_contextual(
    ruta: str,
    seccion: str,
    texto: str,
    anclas: Optional[list[str]] = None,
) -> str:
    """Antepone metadatos estructurales solo al texto indexado (Contextual Retrieval sin coste en prompt)."""
    anclas_txt = ", ".join((anclas or [])[:6])
    cabecera = f"[Doc: {ruta} | Seccion: {seccion or 'general'}"
    if anclas_txt:
        cabecera += f" | Anclas: {anclas_txt}"
    cabecera += "]"
    return f"{cabecera}\n{texto}"


def segmentar_parent_child(
    texto: str,
    ruta: str,
    padre_chars: int = 1600,
    hijo_chars: int = 480,
) -> list[dict[str, Any]]:
    """Divide un texto en bloques padre vinculados a micro-fragmentos hijos para punteria exacta."""
    cuerpo = (texto or "").strip()
    if not cuerpo:
        return []
    padres: list[dict[str, Any]] = []
    step_p = max(400, padre_chars - 160)
    idx_p = 0
    for ini_p in range(0, len(cuerpo), step_p):
        bloque_p = cuerpo[ini_p : ini_p + padre_chars].strip()
        if not bloque_p:
            continue
        padre_id = f"{ruta}::P{idx_p}"
        hijos: list[dict[str, Any]] = []
        step_h = max(160, hijo_chars - 80)
        idx_h = 0
        for ini_h in range(0, len(bloque_p), step_h):
            frag_h = bloque_p[ini_h : ini_h + hijo_chars].strip()
            if frag_h:
                hijos.append({
                    "id": f"{padre_id}::H{idx_h}",
                    "padre_id": padre_id,
                    "texto": frag_h,
                })
                idx_h += 1
        padres.append({
            "padre_id": padre_id,
            "ruta": ruta,
            "texto": bloque_p,
            "hijos": hijos,
        })
        idx_p += 1
        if ini_p + padre_chars >= len(cuerpo):
            break
    return padres


class CacheTokenizadoSHA256:
    """Cache determinista de conteo de tokens por SHA-256 con calibracion chars/token."""

    def __init__(self, chars_por_token: float = 3.8) -> None:
        self._cache: dict[str, int] = {}
        self.chars_por_token = max(2.0, float(chars_por_token))

    def contar(
        self,
        texto: str,
        tokenizador: Optional[Callable[[str], int]] = None,
    ) -> int:
        if not texto:
            return 0
        clave = hashlib.sha256(texto.encode("utf-8", errors="replace")).hexdigest()
        if clave in self._cache:
            return self._cache[clave]
        if tokenizador is not None:
            try:
                n = int(tokenizador(texto))
                if n > 0:
                    self._cache[clave] = n
                    self.chars_por_token = round(
                        (self.chars_por_token * 0.8) + ((len(texto) / n) * 0.2),
                        2,
                    )
                    return n
            except Exception as _exc_ign:
                _log_exc.debug("Excepcion controlada en motor_contexto_hibrido.py: %s", _exc_ign)
        est = max(1, int(math.ceil(len(texto) / self.chars_por_token)))
        self._cache[clave] = est
        return est


def ordenar_lost_in_the_middle(bloques: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reordena bloques por relevancia poniendo los mejores al inicio y al final del contexto."""
    if len(bloques) <= 2:
        return list(bloques)
    ordenados = sorted(
        bloques,
        key=lambda b: float(b.get("relevancia") or 0.0),
        reverse=True,
    )
    inicio: list[dict[str, Any]] = []
    final: list[dict[str, Any]] = []
    for idx, item in enumerate(ordenados):
        if idx % 2 == 0:
            inicio.append(item)
        else:
            final.append(item)
    return inicio + list(reversed(final))


def calcular_prevision_capacidad_hardware(
    hw_info: Any,
    documentos_seleccionados: list[dict[str, Any]],
    ctx_size: Optional[int] = None,
) -> dict[str, Any]:
    """Calcula cuantos documentos caben en contexto directo segun hardware y seleccion actual."""
    perfil = determinar_perfil_hardware_rag(hw_info)
    ctx_eff = int(ctx_size or perfil.ctx_objetivo)
    presupuesto_rag = max(512, int(ctx_eff * 0.50))

    n_docs = len(documentos_seleccionados or [])
    tokens_docs = sum(int(d.get("n_tokens_est") or 0) for d in (documentos_seleccionados or []))
    # Con poda D1 (~320 tok por documento representado) estimamos cuantos caben en directo
    tokens_por_doc_podado = max(220, perfil.max_frases_poda * 75)
    docs_directos_max = max(1, presupuesto_rag // tokens_por_doc_podado)

    modo = "fragmentos_directos" if n_docs <= docs_directos_max else "resumen_map_reduce"
    return {
        "perfil": perfil.nombre,
        "perfil_detalle": perfil.a_dict(),
        "ctx_efectivo": ctx_eff,
        "presupuesto_rag_tokens": presupuesto_rag,
        "documentos_seleccionados": n_docs,
        "tokens_seleccion_brutos": tokens_docs,
        "documentos_directos_max": docs_directos_max,
        "modo_contexto_recomendado": modo,
        "resumen": (
            f"Perfil {perfil.nombre} (ctx={ctx_eff}): caben hasta {docs_directos_max} docs en directo "
            f"({n_docs} seleccionados -> {modo})"
        ),
    }
