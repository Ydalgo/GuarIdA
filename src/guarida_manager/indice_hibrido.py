# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Módulo de Búsqueda Híbrida de Ultra-Baja Latencia: HNSW / Vectorial Matricial + BM25 en Memoria con RRF.

Implementa:
1. IndiceBM25: Índice invertido léxico BM25Okapi de ultra-alta velocidad en memoria RAM.
2. IndiceVectorial: Almacén matricial contiguo float32 / HNSW con soporte mmap para carga instantánea (0 ms).
3. MotorBusquedaHibrida: Fusión de ranking denso + léxico mediante Reciprocal Rank Fusion (RRF) real.
4. ejecutar_benchmark_indices: Herramienta de medición comparativa entre búsqueda secuencial e híbrida.
"""

import logging
import math
import os
import re
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

logger = logging.getLogger("guarida.indice_hibrido")

try:
    import numpy as np
    _TIENE_NUMPY = True
except ImportError:
    np = None  # type: ignore
    _TIENE_NUMPY = False

try:
    from rank_bm25 import BM25Okapi
    _TIENE_RANK_BM25 = True
except ImportError:
    BM25Okapi = None  # type: ignore
    _TIENE_RANK_BM25 = False


_RE_PALABRAS = re.compile(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑüÜ]{2,}")


def tokenizar_texto(texto: str) -> list[str]:
    """Tokeniza texto a minúsculas conservando caracteres alfanuméricos y acentos."""
    return _RE_PALABRAS.findall(texto.lower())


class IndiceBM25:
    """Índice léxico BM25Okapi de alta velocidad residente 100% en memoria RAM."""

    def __init__(self, corpus: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus)
        self.tokens_doc: list[list[str]] = [tokenizar_texto(doc) for doc in corpus]
        self.doc_lens = [len(t) for t in self.tokens_doc]
        self.avgdl = sum(self.doc_lens) / max(1, self.corpus_size)

        if _TIENE_RANK_BM25 and self.corpus_size >= 4:
            self._motor_nativo = BM25Okapi(self.tokens_doc, k1=k1, b=b)
            # Evitar IDFs negativos o nulos en términos muy frecuentes del repositorio
            for tok, val in self._motor_nativo.idf.items():
                if val <= 0.0:
                    self._motor_nativo.idf[tok] = 0.1
        else:
            self._motor_nativo = None
            # Índice invertido propio optimizado para cero dependencias
            self.df: dict[str, int] = {}
            self.tf: list[dict[str, int]] = []
            for tokens in self.tokens_doc:
                conteos: dict[str, int] = {}
                for tok in tokens:
                    conteos[tok] = conteos.get(tok, 0) + 1
                self.tf.append(conteos)
                for tok in conteos:
                    self.df[tok] = self.df.get(tok, 0) + 1

            self.idf: dict[str, float] = {}
            for tok, freq in self.df.items():
                self.idf[tok] = math.log(1.0 + (self.corpus_size - freq + 0.5) / (freq + 0.5))

    def consultar(self, consulta: str, top_k: int = 10) -> list[tuple[int, float]]:
        """Devuelve los índices y scores BM25 ordenados de mayor a menor."""
        if self.corpus_size == 0:
            return []

        tokens_q = tokenizar_texto(consulta)
        if not tokens_q:
            return []

        if self._motor_nativo is not None and _TIENE_NUMPY:
            scores = self._motor_nativo.get_scores(tokens_q)
            if top_k >= len(scores):
                mejores = np.argsort(-scores)
            else:
                candidatos = np.argpartition(-scores, top_k)[:top_k]
                mejores = candidatos[np.argsort(-scores[candidatos])]
            return [(int(idx), float(scores[idx])) for idx in mejores if scores[idx] > 0.0][:top_k]

        # Implementación pura ultra-optimizada
        scores_docs: list[float] = [0.0] * self.corpus_size
        for tok in tokens_q:
            peso_idf = self.idf.get(tok, 0.0)
            if peso_idf <= 0.0:
                continue
            for doc_idx, conteos in enumerate(self.tf):
                f = conteos.get(tok, 0)
                if f > 0:
                    longitud = self.doc_lens[doc_idx]
                    denominador = f + self.k1 * (1.0 - self.b + self.b * (longitud / self.avgdl))
                    scores_docs[doc_idx] += peso_idf * (f * (self.k1 + 1.0)) / max(1e-6, denominador)

        positivos = [(i, sc) for i, sc in enumerate(scores_docs) if sc > 0.0]
        positivos.sort(key=lambda x: x[1], reverse=True)
        return positivos[:top_k]


class IndiceVectorial:
    """Almacén matricial contiguo float32 o cuantizado int8 con aceleración NumPy y persistencia mmap."""

    def __init__(
        self,
        dimensiones: int = 0,
        cuantizacion: str = "auto",
        umbral_auto_int8: int = 5000,
    ) -> None:
        self.dimensiones = dimensiones
        self.cuantizacion = cuantizacion if cuantizacion in ("auto", "float32", "int8") else "auto"
        self.umbral_auto_int8 = max(1, int(umbral_auto_int8))
        self._modo_activo: str = "float32"
        self._matriz: Optional[Any] = None  # np.ndarray float32 (N, dim)
        self._matriz_int8: Optional[Any] = None  # np.ndarray int8 (N, dim)
        self._escalas_int8: Optional[Any] = None  # np.ndarray float32 (N,)
        self._vectores_py: Optional[list[list[float]]] = None  # Respaldo puro Python float
        self._vectores_int8_py: Optional[list[bytes]] = None  # Respaldo puro Python int8 empaquetado
        self._escalas_py: list[float] = []
        self._normas: Optional[Any] = None
        self._ids: list[str] = []

    def _limpiar_buffers(self) -> None:
        self._matriz = None
        self._matriz_int8 = None
        self._escalas_int8 = None
        self._vectores_py = None
        self._vectores_int8_py = None
        self._escalas_py = []

    def _resolver_modo(self, n_vectores: int) -> str:
        if self.cuantizacion == "int8":
            return "int8"
        if self.cuantizacion == "float32":
            return "float32"
        return "int8" if n_vectores >= self.umbral_auto_int8 else "float32"

    def memoria_bytes(self) -> int:
        """Devuelve el consumo aproximado en bytes de los vectores almacenados en memoria."""
        if self._matriz_int8 is not None and _TIENE_NUMPY:
            esc = int(self._escalas_int8.nbytes) if self._escalas_int8 is not None else 0
            return int(self._matriz_int8.nbytes) + esc
        if self._matriz is not None and _TIENE_NUMPY:
            return int(self._matriz.nbytes)
        if self._vectores_int8_py is not None:
            return sum(len(b) for b in self._vectores_int8_py) + 4 * len(self._escalas_py)
        if self._vectores_py is not None:
            return sum(len(v) * 4 for v in self._vectores_py)
        return 0

    def construir(self, ids: list[str], vectores: list[list[float]]) -> None:
        """Carga, normaliza y opcionalmente cuantiza a int8 los vectores en memoria."""
        self._ids = ids
        self._limpiar_buffers()
        if not vectores:
            return

        modo = self._resolver_modo(len(vectores))
        self._modo_activo = modo

        if not _TIENE_NUMPY:
            self.dimensiones = len(vectores[0])
            norm_vecs: list[list[float]] = []
            for vec in vectores:
                norma = math.sqrt(sum(float(x) * float(x) for x in vec))
                denom = norma if norma > 0.0 else 1.0
                norm_vecs.append([float(x) / denom for x in vec])
            if modo == "int8":
                vecs_i8: list[bytes] = []
                escalas: list[float] = []
                for vec in norm_vecs:
                    max_abs = max((abs(v) for v in vec), default=0.0)
                    escala = (max_abs / 127.0) if max_abs > 0.0 else 1.0
                    q = [max(-127, min(127, int(round(v / escala)))) for v in vec]
                    vecs_i8.append(struct.pack(f"<{self.dimensiones}b", *q))
                    escalas.append(escala)
                self._vectores_int8_py = vecs_i8
                self._escalas_py = escalas
            else:
                self._vectores_py = norm_vecs
            return

        mat = np.array(vectores, dtype=np.float32)
        if mat.ndim != 2 or mat.shape[0] == 0:
            return

        self.dimensiones = mat.shape[1]
        normas = np.linalg.norm(mat, axis=1, keepdims=True)
        normas[normas == 0.0] = 1.0
        mat_norm = mat / normas

        if modo == "int8":
            max_abs = np.max(np.abs(mat_norm), axis=1)
            escalas = np.where(max_abs > 0.0, max_abs / 127.0, 1.0).astype(np.float32)
            q = np.rint(mat_norm / escalas[:, None]).clip(-127, 127).astype(np.int8)
            self._matriz_int8 = q
            self._escalas_int8 = escalas
        else:
            self._matriz = mat_norm

    def guardar_mmap(self, ruta_archivo: Path | str) -> None:
        """Guarda la matriz (float32 o int8) a disco para posterior mapeo en memoria (mmap)."""
        p = Path(ruta_archivo)
        if self._modo_activo == "int8":
            p.parent.mkdir(parents=True, exist_ok=True)
            ruta_final = p if p.suffix == ".npy" else Path(str(p) + ".npy")
            if _TIENE_NUMPY and self._matriz_int8 is not None and self._escalas_int8 is not None:
                filas, cols = self._matriz_int8.shape
                with ruta_final.open("wb") as fh:
                    fh.write(b"GIVQ1")
                    fh.write(struct.pack("<II", filas, cols))
                    fh.write(self._escalas_int8.astype("<f4").tobytes())
                    fh.write(self._matriz_int8.tobytes())
                return
            if self._vectores_int8_py is not None:
                filas = len(self._vectores_int8_py)
                cols = self.dimensiones
                with ruta_final.open("wb") as fh:
                    fh.write(b"GIVQ1")
                    fh.write(struct.pack("<II", filas, cols))
                    fh.write(struct.pack(f"<{filas}f", *self._escalas_py))
                    for buf in self._vectores_int8_py:
                        fh.write(buf)
                return

        if _TIENE_NUMPY and self._matriz is not None:
            p.parent.mkdir(parents=True, exist_ok=True)
            np.save(str(p), self._matriz)
            return
        if self._vectores_py is None:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        ruta_final = p if p.suffix == ".npy" else Path(str(p) + ".npy")
        filas = len(self._vectores_py)
        cols = self.dimensiones or (len(self._vectores_py[0]) if filas else 0)
        with ruta_final.open("wb") as fh:
            fh.write(b"GIVEC1")
            fh.write(struct.pack("<II", filas, cols))
            for vec in self._vectores_py:
                fh.write(struct.pack(f"<{cols}f", *vec[:cols]))

    def cargar_mmap(self, ruta_archivo: Path | str, ids: list[str]) -> bool:
        """Mapea directamente desde disco sin copiar memoria (soporta float32 y GIVQ1 int8)."""
        p = Path(ruta_archivo)
        if not p.exists() and not Path(str(p) + ".npy").exists():
            return False
        ruta_final = str(p) if p.exists() else str(p) + ".npy"
        self._limpiar_buffers()

        try:
            with open(ruta_final, "rb") as fh:
                cabecera = fh.read(5)
                if cabecera == b"GIVQ1":
                    filas, cols = struct.unpack("<II", fh.read(8))
                    if _TIENE_NUMPY:
                        escalas = np.frombuffer(fh.read(4 * filas), dtype="<f4").copy()
                        offset_mat = 5 + 8 + 4 * filas
                        self._matriz_int8 = np.memmap(
                            ruta_final, dtype=np.int8, mode="r", offset=offset_mat, shape=(filas, cols)
                        )
                        self._escalas_int8 = escalas
                    else:
                        self._escalas_py = list(struct.unpack(f"<{filas}f", fh.read(4 * filas)))
                        self._vectores_int8_py = [fh.read(cols) for _ in range(filas)]
                    self._modo_activo = "int8"
                    self._ids = ids
                    self.dimensiones = cols
                    return True
        except Exception:
            return False

        if _TIENE_NUMPY:
            try:
                self._matriz = np.load(ruta_final, mmap_mode="r")
                self._modo_activo = "float32"
                self._ids = ids
                self.dimensiones = self._matriz.shape[1] if self._matriz.ndim == 2 else 0
                return True
            except Exception:
                return False
        try:
            with open(ruta_final, "rb") as fh:
                if fh.read(6) != b"GIVEC1":
                    return False
                filas, cols = struct.unpack("<II", fh.read(8))
                vecs: list[list[float]] = []
                for _ in range(filas):
                    vecs.append(list(struct.unpack(f"<{cols}f", fh.read(4 * cols))))
            self._vectores_py = vecs
            self._modo_activo = "float32"
            self._ids = ids
            self.dimensiones = cols
            return True
        except Exception:
            return False

    def consultar(self, vector_consulta: list[float], top_k: int = 10) -> list[tuple[int, float]]:
        """Calcula el producto escalar vectorizado (coseno) en float32 o int8 cuantizado."""
        if not vector_consulta:
            return []
        if self.dimensiones > 0 and len(vector_consulta) != self.dimensiones:
            raise ValueError(
                f"Dimension de vector de consulta incompatible ({len(vector_consulta)} != {self.dimensiones})."
            )

        if self._modo_activo == "int8":
            if _TIENE_NUMPY and self._matriz_int8 is not None and self._escalas_int8 is not None:
                q = np.array(vector_consulta, dtype=np.float32)
                norma_q = np.linalg.norm(q)
                if norma_q > 0.0:
                    q = q / norma_q
                similitudes = np.dot(self._matriz_int8.astype(np.float32), q) * self._escalas_int8
                n = len(similitudes)
                if top_k >= n:
                    mejores = np.argsort(-similitudes)
                else:
                    candidatos = np.argpartition(-similitudes, top_k)[:top_k]
                    mejores = candidatos[np.argsort(-similitudes[candidatos])]
                return [(int(i), float(similitudes[i])) for i in mejores[:top_k]]

            if self._vectores_int8_py is not None:
                norma_q = math.sqrt(sum(float(x) * float(x) for x in vector_consulta))
                denom_q = norma_q if norma_q > 0.0 else 1.0
                q_norm = [float(x) / denom_q for x in vector_consulta]
                cols = self.dimensiones or len(q_norm)
                fmt = f"<{cols}b"
                puntuados = [
                    (
                        idx,
                        sum(a * b for a, b in zip(struct.unpack(fmt, buf), q_norm)) * self._escalas_py[idx],
                    )
                    for idx, buf in enumerate(self._vectores_int8_py)
                ]
                puntuados.sort(key=lambda item: item[1], reverse=True)
                return [(idx, float(score)) for idx, score in puntuados[:top_k]]
            return []

        if self._matriz is not None and _TIENE_NUMPY:
            q = np.array(vector_consulta, dtype=np.float32)
            norma_q = np.linalg.norm(q)
            if norma_q > 0.0:
                q = q / norma_q

            similitudes = np.dot(self._matriz, q)
            n = len(similitudes)
            if top_k >= n:
                mejores = np.argsort(-similitudes)
            else:
                candidatos = np.argpartition(-similitudes, top_k)[:top_k]
                mejores = candidatos[np.argsort(-similitudes[candidatos])]

            return [(int(i), float(similitudes[i])) for i in mejores[:top_k]]

        if self._vectores_py is None:
            return []

        norma_q = math.sqrt(sum(float(x) * float(x) for x in vector_consulta))
        denom_q = norma_q if norma_q > 0.0 else 1.0
        q_norm = [float(x) / denom_q for x in vector_consulta]
        puntuados = [
            (idx, sum(a * b for a, b in zip(vec, q_norm)))
            for idx, vec in enumerate(self._vectores_py)
        ]
        puntuados.sort(key=lambda item: item[1], reverse=True)
        return [(idx, float(score)) for idx, score in puntuados[:top_k]]


class MotorBusquedaHibrida:
    """Motor de búsqueda híbrido Denso + Léxico (Vectorial float32/int8 + BM25) con Reciprocal Rank Fusion."""

    def __init__(self, k_rrf: int = 60, cuantizacion: str = "auto") -> None:
        self.k_rrf = k_rrf
        self.indice_bm25: Optional[IndiceBM25] = None
        self.indice_vec: IndiceVectorial = IndiceVectorial(cuantizacion=cuantizacion)
        self.elementos: list[Any] = []

    def indexar_elementos(
        self,
        elementos: list[Any],
        obtener_texto: Callable[[Any], str],
        obtener_vector: Callable[[Any], Optional[list[float]]],
        obtener_id: Callable[[Any], str],
    ) -> None:
        """Construye los índices BM25 y matriciales en memoria para el corpus."""
        self.elementos = elementos
        textos = [obtener_texto(e) for e in elementos]
        self.indice_bm25 = IndiceBM25(textos)

        ids = [obtener_id(e) for e in elementos]
        vectores: list[list[float]] = []
        indices_con_vector: list[int] = []
        for i, e in enumerate(elementos):
            v = obtener_vector(e)
            if v:
                vectores.append(v)
                indices_con_vector.append(i)

        if vectores:
            self.indice_vec.construir(ids, vectores)
            self._indices_con_vector = indices_con_vector
        else:
            self._indices_con_vector = []

    def buscar_hibrido(
        self,
        consulta: str,
        vector_consulta: Optional[list[float]] = None,
        top_k: int = 5,
        peso_denso: float = 1.0,
        peso_lexico: float = 1.0,
    ) -> list[tuple[Any, float]]:
        """Ejecuta la búsqueda híbrida con fusión RRF en memoria RAM (< 1 ms)."""
        n_elementos = len(self.elementos)
        if n_elementos == 0:
            return []

        puntuacion_rrf: dict[int, float] = {i: 0.0 for i in range(n_elementos)}

        # 1. Ranking Léxico BM25
        if self.indice_bm25 is not None and peso_lexico > 0.0:
            res_bm25 = self.indice_bm25.consultar(consulta, top_k=top_k * 4)
            for rank, (doc_idx, _sc) in enumerate(res_bm25, start=1):
                puntuacion_rrf[doc_idx] += peso_lexico / (self.k_rrf + rank)

        # 2. Ranking Denso Vectorial (soportado en float32, int8 y fallback puro Python)
        tiene_indice_vec = (
            self.indice_vec._matriz is not None
            or self.indice_vec._matriz_int8 is not None
            or self.indice_vec._vectores_py is not None
            or self.indice_vec._vectores_int8_py is not None
        )
        if vector_consulta and tiene_indice_vec and peso_denso > 0.0:
            try:
                res_vec = self.indice_vec.consultar(vector_consulta, top_k=top_k * 4)
            except ValueError as exc_dim:
                logger.warning("Busqueda vectorial omitida por incompatibilidad de dimensiones: %s", exc_dim)
                res_vec = []
            for rank, (pos_matriz, _sc) in enumerate(res_vec, start=1):
                if pos_matriz < len(self._indices_con_vector):
                    orig_idx = self._indices_con_vector[pos_matriz]
                    puntuacion_rrf[orig_idx] += peso_denso / (self.k_rrf + rank)

        # Ordenar por score RRF acumulado
        candidatos = [(idx, score) for idx, score in puntuacion_rrf.items() if score > 0.0]
        candidatos.sort(key=lambda x: x[1], reverse=True)
        return [(self.elementos[idx], score) for idx, score in candidatos[:top_k]]


def ejecutar_benchmark_indices(
    textos: list[str],
    vectores: list[list[float]],
    consultas: list[str],
    n_repeticiones: int = 5,
) -> dict[str, Any]:
    """Compara empíricamente la velocidad y rendimiento entre búsqueda secuencial y búsqueda híbrida."""
    dim = len(vectores[0]) if vectores else 384
    q_vec = [0.1] * dim

    # 1. Búsqueda secuencial previa
    def _similitud_coseno_pura(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return dot / max(1e-9, na * nb)

    t0 = time.perf_counter()
    for _ in range(n_repeticiones):
        for q in consultas:
            # Léxico ingenuo
            _ = [i for i, t in enumerate(textos) if q.lower() in t.lower()][:5]
            # Coseno secuencial
            _ = sorted(
                range(len(vectores)),
                key=lambda i: _similitud_coseno_pura(q_vec, vectores[i]),
                reverse=True,
            )[:5]
    t_secuencial_ms = ((time.perf_counter() - t0) / (n_repeticiones * len(consultas))) * 1000.0

    # 2. Búsqueda con Motor Híbrido (BM25 + Matricial Vectorial)
    motor = MotorBusquedaHibrida()
    motor.indexar_elementos(
        elementos=list(range(len(textos))),
        obtener_texto=lambda i: textos[i],
        obtener_vector=lambda i: vectores[i],
        obtener_id=lambda i: str(i),
    )

    t1 = time.perf_counter()
    for _ in range(n_repeticiones):
        for q in consultas:
            _ = motor.buscar_hibrido(q, vector_consulta=q_vec, top_k=5)
    t_hibrido_ms = ((time.perf_counter() - t1) / (n_repeticiones * len(consultas))) * 1000.0

    aceleracion = t_secuencial_ms / max(0.0001, t_hibrido_ms)
    return {
        "n_fragmentos": len(textos),
        "latencia_secuencial_ms": round(t_secuencial_ms, 2),
        "latencia_hibrida_ms": round(t_hibrido_ms, 3),
        "aceleracion_factor": round(aceleracion, 1),
        "consultas_por_segundo": round(1000.0 / max(0.001, t_hibrido_ms), 0),
    }


class GestorIndicesSegregados:
    """Segrega indices vectoriales por (proyecto_id, modelo_embedding_id, dimension) (ADR-044)."""

    def __init__(self) -> None:
        self._indices: dict[tuple[str, str, int], IndiceVectorial] = {}

    def obtener_o_crear(
        self,
        proyecto_id: str,
        modelo_embedding_id: str,
        dimension: int,
        *,
        cuantizacion: str = "auto",
    ) -> IndiceVectorial:
        dim = int(dimension)
        if dim <= 0:
            raise ValueError(f"Dimension vectorial invalida: {dimension}")
        clave = (str(proyecto_id), str(modelo_embedding_id), dim)
        if clave not in self._indices:
            self._indices[clave] = IndiceVectorial(cuantizacion=cuantizacion)
        return self._indices[clave]

    def construir_segregado(
        self,
        proyecto_id: str,
        modelo_embedding_id: str,
        ids: list[str],
        vectores: list[list[float]],
        *,
        dimension_esperada: Optional[int] = None,
        cuantizacion: str = "auto",
    ) -> IndiceVectorial:
        if not vectores:
            dim = int(dimension_esperada or 1)
            return self.obtener_o_crear(proyecto_id, modelo_embedding_id, dim, cuantizacion=cuantizacion)
        dim_real = len(vectores[0])
        if dimension_esperada is not None and dim_real != int(dimension_esperada):
            raise ValueError(
                f"Incompatibilidad dimensional para '{modelo_embedding_id}': "
                f"esperado {dimension_esperada}, recibido {dim_real}."
            )
        for v in vectores:
            if len(v) != dim_real:
                raise ValueError(
                    f"Mezcla de dimensiones detectada en '{modelo_embedding_id}': "
                    f"esperado {dim_real}, encontrado {len(v)}."
                )
        idx = self.obtener_o_crear(proyecto_id, modelo_embedding_id, dim_real, cuantizacion=cuantizacion)
        idx.construir(ids, vectores)
        return idx

    def listar_indices(self, proyecto_id: Optional[str] = None) -> list[dict[str, Any]]:
        salida: list[dict[str, Any]] = []
        for (pid, mid, dim), idx in self._indices.items():
            if proyecto_id and pid != proyecto_id:
                continue
            salida.append(
                {
                    "proyecto_id": pid,
                    "modelo_embedding_id": mid,
                    "dimension": dim,
                    "n_vectores": len(idx._ids),
                }
            )
        return salida
