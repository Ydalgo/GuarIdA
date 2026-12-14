# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo M4 de ADR 0015: Reranking determinista ligero y routing por recursos.

Proporciona reordenación determinista de candidatos AST/documentales sin llamadas
extra al LLM y una política de enrutamiento de recursos/perfil según la
complejidad de la consulta y la memoria disponible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑ]{2,}")
_STOPWORDS = frozenset(
    {
        "el",
        "la",
        "los",
        "las",
        "de",
        "del",
        "en",
        "y",
        "o",
        "para",
        "por",
        "con",
        "que",
        "una",
        "uno",
        "un",
        "como",
        "sobre",
        "the",
        "and",
        "for",
        "with",
        "from",
        "this",
        "that",
    }
)
_COMPLEJAS_RE = re.compile(
    r"\b(arquitectura|refactor|migrar|diseño|comparar|analiza|auditoria|integrar|rendimiento|benchmark)\b",
    re.IGNORECASE,
)


def _tokenizar(texto: str) -> list[str]:
    """Extrae tokens normalizados en minúsculas filtrando stopwords cortas."""
    return [
        t
        for t in (m.group(0).lower() for m in _TOKEN_RE.finditer(texto or ""))
        if t not in _STOPWORDS
    ]


class RerankerDeterminista:
    """Reordena candidatos AST/chunk combinando relevancia base, solapamiento léxico y ruta/símbolo."""

    def puntuar_candidato(
        self,
        tokens_consulta: list[str],
        relevancia_base: float,
        texto: str,
        ruta: str = "",
        simbolo: str = "",
        presupuesto_tokens: int | None = None,
    ) -> float:
        """Calcula una puntuación determinista en [0, ~2.0] para ordenar candidatos."""
        if not tokens_consulta:
            return round(float(relevancia_base), 4)

        texto_lower = (texto or "").lower()
        ruta_lower = (ruta or "").lower()
        simbolo_lower = (simbolo or "").lower()

        unicos = set(tokens_consulta)
        coincidencias_texto = sum(1 for t in unicos if t in texto_lower)
        coincidencias_meta = sum(
            1 for t in unicos if t in ruta_lower or t in simbolo_lower
        )

        ratio_texto = coincidencias_texto / len(unicos)
        ratio_meta = coincidencias_meta / len(unicos)

        penalizacion_tamano = 0.0
        if presupuesto_tokens is not None and presupuesto_tokens > 0:
            tokens_est = max(1, len(texto or "") // 4)
            if tokens_est > presupuesto_tokens:
                penalizacion_tamano = min(0.25, (tokens_est - presupuesto_tokens) / max(1, presupuesto_tokens) * 0.15)

        score = float(relevancia_base) + 0.45 * ratio_texto + 0.35 * ratio_meta - penalizacion_tamano
        return round(max(0.0, score), 4)

    def reordenar(
        self,
        consulta: str,
        candidatos: list[dict[str, Any]],
        presupuesto_tokens: int | None = None,
        top_k: int | None = None,
    ) -> list[dict[str, Any]]:
        """Reordena una lista de dicts candidatos deduplicando por ubicación/símbolo."""
        tokens = _tokenizar(consulta)
        vistos: set[tuple[str, str, int]] = set()
        evaluados: list[dict[str, Any]] = []

        for item in candidatos:
            ruta = str(item.get("ruta_archivo") or item.get("archivo") or "")
            simbolo = str(item.get("simbolo") or item.get("nombre") or "")
            linea = int(item.get("linea_inicio") or 0)
            clave = (ruta, simbolo, linea)
            if clave in vistos and (ruta or simbolo):
                continue
            vistos.add(clave)

            texto = str(item.get("contenido") or item.get("texto") or item.get("resumen") or "")
            rel = float(item.get("relevancia") or item.get("score") or 0.0)
            score_rerank = self.puntuar_candidato(
                tokens_consulta=tokens,
                relevancia_base=rel,
                texto=texto,
                ruta=ruta,
                simbolo=simbolo,
                presupuesto_tokens=presupuesto_tokens,
            )
            copia = dict(item)
            copia["score_rerank"] = score_rerank
            evaluados.append(copia)

        evaluados.sort(key=lambda d: (d["score_rerank"], float(d.get("relevancia") or 0.0)), reverse=True)
        if top_k is not None and top_k >= 0:
            return evaluados[:top_k]
        return evaluados

    def reordenar_pares(
        self,
        consulta: str,
        candidatos_ast: list[tuple[Any, float]],
        candidatos_chunks: list[tuple[Any, float]],
        presupuesto_tokens: int | None = None,
        top_k: int | None = None,
    ) -> tuple[list[tuple[Any, float]], list[tuple[Any, float]]]:
        """Reordena tuplas (NodoAST/ChunkDocumento, relevancia) manteniendo el formato original."""
        tokens = _tokenizar(consulta)
        combinados: list[tuple[str, Any, float]] = []

        for nodo, rel in candidatos_ast:
            texto = getattr(nodo, "contenido", "") or getattr(nodo, "firma", "") or ""
            ruta = getattr(nodo, "ruta_archivo", "")
            simbolo = getattr(nodo, "nombre", "")
            score = self.puntuar_candidato(tokens, rel, texto, ruta, simbolo, presupuesto_tokens)
            combinados.append(("ast", nodo, score))

        for chunk, rel in candidatos_chunks:
            texto = getattr(chunk, "contenido", "") or ""
            ruta = getattr(chunk, "ruta_archivo", "")
            simbolo = getattr(chunk, "seccion", "") or ""
            score = self.puntuar_candidato(tokens, rel, texto, ruta, simbolo, presupuesto_tokens)
            combinados.append(("chunk", chunk, score))

        combinados.sort(key=lambda x: x[2], reverse=True)
        if top_k is not None and top_k >= 0:
            combinados = combinados[:top_k]

        ast_out: list[tuple[Any, float]] = []
        chunks_out: list[tuple[Any, float]] = []
        for tipo, obj, score in combinados:
            if tipo == "ast":
                ast_out.append((obj, min(1.0, round(score, 4))))
            else:
                chunks_out.append((obj, min(1.0, round(score, 4))))
        return ast_out, chunks_out


@dataclass(frozen=True)
class DecisionEnrutamiento:
    """Parámetros de ejecución recomendados para una consulta según recursos."""

    perfil: str
    n_gpu_layers: int
    ctx_size: int
    max_tokens: int
    top_k_sugerido: int
    razon: str


class EnrutadorModelosRecursos:
    """Selecciona perfil de ejecución (rápido/equilibrado/profundo) sin coste de red."""

    def decidir(
        self,
        consulta: str,
        modo: str = "codigo",
        memoria_libre_mb: float | None = None,
        historial_turnos: int = 0,
        gpu_disponible: bool = True,
    ) -> DecisionEnrutamiento:
        """Determina el perfil de contexto y generación más eficiente para la petición."""
        n_gpu = 99 if gpu_disponible else 0
        texto = (consulta or "").strip()
        palabras = len(texto.split())
        es_compleja = bool(_COMPLEJAS_RE.search(texto)) or palabras >= 35 or historial_turnos >= 6

        if memoria_libre_mb is not None and memoria_libre_mb < 2048:
            return DecisionEnrutamiento(
                perfil="rapido",
                n_gpu_layers=n_gpu,
                ctx_size=2048,
                max_tokens=384,
                top_k_sugerido=2,
                razon=f"Memoria libre acotada ({memoria_libre_mb:.0f} MB < 2048 MB)",
            )

        if es_compleja or modo == "arquitectura":
            return DecisionEnrutamiento(
                perfil="profundo",
                n_gpu_layers=n_gpu,
                ctx_size=4096,
                max_tokens=768,
                top_k_sugerido=5,
                razon="Consulta compleja o modo arquitectura",
            )

        if palabras <= 10 and not es_compleja:
            return DecisionEnrutamiento(
                perfil="rapido",
                n_gpu_layers=n_gpu,
                ctx_size=2048,
                max_tokens=384,
                top_k_sugerido=3,
                razon="Consulta breve de consulta directa",
            )

        return DecisionEnrutamiento(
            perfil="equilibrado",
            n_gpu_layers=n_gpu,
            ctx_size=4096,
            max_tokens=512,
            top_k_sugerido=4,
            razon="Consulta estándar",
        )


class RerankerSemanticoLocal:
    """Reranker semantico opcional (p. ej. Qwen3-Reranker-0.6B) con respaldo determinista (ADR-044)."""

    def __init__(
        self,
        *,
        modelo_id: str = "qwen3-reranker-0.6b",
        score_fn: Any = None,
        habilitado: bool = True,
    ) -> None:
        self.modelo_id = modelo_id
        self._score_fn = score_fn
        self.habilitado = habilitado

    def rerank(
        self,
        consulta: str,
        candidatos: list[dict[str, Any]],
        *,
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        if not candidatos:
            return []
        if not self.habilitado or self._score_fn is None:
            det = RerankerDeterminista()
            tokens = _tokenizar(consulta)
            res_det: list[tuple[float, dict[str, Any]]] = []
            for c in candidatos:
                txt = str(c.get("texto") or c.get("contenido") or "")
                sc = det.puntuar_candidato(tokens, float(c.get("score") or 0.5), txt)
                copia = dict(c)
                copia["score_reranker"] = sc
                res_det.append((sc, copia))
            res_det.sort(key=lambda x: x[0], reverse=True)
            return [item for _, item in res_det[:top_n]]

        puntuados: list[tuple[float, dict[str, Any]]] = []
        for c in candidatos:
            texto = str(c.get("texto") or c.get("contenido") or "")
            sc = float(self._score_fn(consulta, texto))
            copia = dict(c)
            copia["score_reranker"] = round(sc, 6)
            puntuados.append((sc, copia))
        puntuados.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in puntuados[:top_n]]


def evaluar_ab_embeddings(
    resultados_por_modelo: dict[str, list[list[str]]],
    ground_truth_ids: list[set[str]],
    *,
    k: int = 5,
) -> dict[str, dict[str, float]]:
    """Calcula Recall@K y MRR para comparar modelos de embeddings en A/B (ADR-044)."""
    reporte: dict[str, dict[str, float]] = {}
    n = max(1, len(ground_truth_ids))
    for modelo_id, listas in resultados_por_modelo.items():
        hits = 0
        mrr_sum = 0.0
        for pred, rel in zip(listas, ground_truth_ids):
            top = pred[:k]
            if any(doc_id in rel for doc_id in top):
                hits += 1
            for rango, doc_id in enumerate(top, start=1):
                if doc_id in rel:
                    mrr_sum += 1.0 / rango
                    break
        reporte[modelo_id] = {
            f"recall_at_{k}": round(hits / n, 4),
            "mrr": round(mrr_sum / n, 4),
        }
    return reporte
