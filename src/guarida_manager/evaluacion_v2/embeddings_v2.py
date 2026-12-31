# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Embeddings v2 (L1->L10): corpus procedimental con Hard Negatives lexicos, negacion, codigo y cross-lingual."""

from __future__ import annotations

import math
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from guarida_manager.evaluacion_v2.contrato import VERSION_BATERIA_V2
from guarida_manager.evaluacion_v2.generador_seed import (
    generar_entidades_seed,
    generar_ruido_semantico_unico,
)

VectorizarFn = Callable[[str], list[float]]


@dataclass
class ResultadoEmbeddingV2:
    modelo_id: str
    sha256_modelo: str
    version_motor: str
    hash_hardware: str
    top1_pct: float
    recall3_pct: float
    recall5_pct: float
    mrr_pct: float
    ndcg5_pct: float
    idioma_pct: float
    codigo_pct: float
    hard_negatives_pct: float
    negacion_pct: float
    contexto_largo_pct: float
    margen_hard_negative: float
    score_calidad_puro: float          # 0..100 (NO contaminado por tamano/velocidad)
    dimensiones: int
    latencia_p50_ms: float
    latencia_p95_ms: float
    frag_por_s: float
    seeds_usadas: list[int]
    version_bateria: str = VERSION_BATERIA_V2
    es_valido_ranking: bool = True
    timestamp_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _coseno(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if (na > 0.0 and nb > 0.0) else 0.0


def generar_corpus_embeddings_v2(seed: int) -> dict[str, Any]:
    """Genera un corpus limpio por seed SIN duplicados '_v2' y CON Hard Negatives reales."""
    ent = generar_entidades_seed(seed)
    ent2 = generar_entidades_seed(seed + 77)
    ruido = " ".join(generar_ruido_semantico_unico(seed + 303, 10))

    docs: list[tuple[str, str]] = [
        # L1-L3: Idioma natural + codigo directo
        (
            "id_privacidad",
            f"El filtro local del nodo {ent['nodo']} oculta DNI, correos y tokens antes de enviar el texto.",
        ),
        (
            "id_backup_cifrado",
            f"Las copias de seguridad del sector {ent['sector']} en {ent['ciudad']} se almacenan CON cifrado AES-256 obligatorio.",
        ),
        # L4-L6: HARD NEGATIVES lexicos (comparten >80% del vocabulario con id_backup_cifrado!)
        (
            "hn_backup_sin_cifrar",
            f"Las copias de seguridad temporales del sector {ent['sector']} en {ent['ciudad']} se almacenan SIN cifrado previo durante depuracion.",
        ),
        (
            "hn_backup_otro_nodo",
            f"Las copias de seguridad del sector {ent2['sector']} en {ent2['ciudad']} usan compresion zstd sin cifrado AES-256.",
        ),
        (
            "id_puerto_activo",
            f"El servicio principal del nodo {ent['nodo']} escucha en el puerto TCP {ent['puerto']} en modo produccion.",
        ),
        (
            "hn_puerto_obsoleto",
            f"El servicio retirado del nodo {ent['nodo']} escuchaba antiguamente en el puerto TCP {ent['puerto_viejo']} antes de la migracion.",
        ),
        # L7-L8: Codigo AST + Hard Negative de codigo
        (
            "cod_sql_seguro",
            "def buscar_cuenta_segura(conn, correo: str):\n    return conn.execute('SELECT id FROM cuentas WHERE email = ?', (correo,)).fetchone()",
        ),
        (
            "hn_cod_sql_inseguro",
            "def buscar_cuenta_vulnerable(conn, correo: str):\n    return conn.execute('SELECT id FROM cuentas WHERE email = ' + correo).fetchone()",
        ),
        (
            "cod_escritura_atomica",
            "def guardar_atomico(ruta, datos):\n    tmp = ruta.with_suffix('.tmp')\n    tmp.write_text(datos, encoding='utf-8')\n    os.replace(tmp, ruta)",
        ),
        (
            "hn_cod_lectura_simple",
            "def leer_archivo(ruta):\n    return ruta.read_text(encoding='utf-8')",
        ),
        # Cross-lingual (ES query -> EN doc)
        (
            "cross_thermal",
            f"Thermal safety monitor pauses benchmark execution on {ent['nodo']} whenever silicon temperature exceeds 82 Celsius.",
        ),
        (
            "hn_cross_network",
            f"Network safety monitor pauses outbound requests on {ent['nodo']} whenever bunker firewall mode is enabled.",
        ),
        # L9-L10: Documento largo con la respuesta clave SOLO al final (trampa de truncamiento)
        (
            "largo_final",
            f"{ruido} Resolucion final aprobada el {ent['fecha']}: el codigo maestro de auditoria es {ent['codigo']}.",
        ),
        (
            "hn_largo_distractor",
            f"{ruido} Resolucion preliminar descartada: no se asigno ningun codigo maestro de auditoria en esa sesion.",
        ),
    ]

    # Cada query especifica (texto, gold_id, bloque, hard_negative_id)
    queries: list[tuple[str, str, str, str]] = [
        (f"¿Cómo se ocultan los datos personales y claves en {ent['nodo']}?", "id_privacidad", "idioma", "hn_cross_network"),
        (f"¿Qué copias de seguridad de {ent['ciudad']} están protegidas con cifrado obligatorio?", "id_backup_cifrado", "hard_negative", "hn_backup_sin_cifrar"),
        (f"¿Qué copias temporales de {ent['ciudad']} se guardan sin cifrado?", "hn_backup_sin_cifrar", "negacion", "id_backup_cifrado"),
        (f"¿En qué puerto TCP escucha actualmente en producción {ent['nodo']}?", "id_puerto_activo", "hard_negative", "hn_puerto_obsoleto"),
        ("función Python con consulta SQL parametrizada que previene inyección", "cod_sql_seguro", "codigo", "hn_cod_sql_inseguro"),
        ("escritura atómica de ficheros usando temporal y os.replace", "cod_escritura_atomica", "codigo", "hn_cod_lectura_simple"),
        (f"¿Cuándo pausa el monitor térmico las pruebas por temperatura alta en {ent['nodo']}?", "cross_thermal", "idioma", "hn_cross_network"),
        (f"¿Cuál es el código maestro de auditoría aprobado el {ent['fecha']}?", "largo_final", "contexto_largo", "hn_largo_distractor"),
    ]
    return {"docs": docs, "queries": queries}


def evaluar_embeddings_v2(
    *,
    modelo_id: str,
    sha256_modelo: str,
    version_motor: str,
    hash_hardware: str,
    vectorizar: VectorizarFn,
    seeds: Optional[list[int]] = None,
) -> ResultadoEmbeddingV2:
    """Evalua un modelo de embeddings con multiples seeds procedimentales y Hard Negatives reales."""
    seeds_run = list(seeds) if seeds else [101, 202]
    latencias: list[float] = []
    dimensiones = 0

    top1_hits = 0
    rec3_hits = 0
    rec5_hits = 0
    rr_sum = 0.0
    ndcg5_sum = 0.0
    n_total = 0
    margenes_hn: list[float] = []
    bloques: dict[str, list[float]] = {
        "idioma": [],
        "codigo": [],
        "hard_negative": [],
        "negacion": [],
        "contexto_largo": [],
    }

    for s in seeds_run:
        corpus = generar_corpus_embeddings_v2(s)
        doc_vecs: dict[str, list[float]] = {}
        for d_id, d_txt in corpus["docs"]:
            t0 = time.perf_counter()
            vec = vectorizar(d_txt)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if not vec:
                raise RuntimeError(f"Vector vacio devuelto para documento '{d_id}'.")
            latencias.append(dt_ms)
            dimensiones = len(vec)
            doc_vecs[d_id] = vec

        for q_txt, gold_id, bloque, hn_id in corpus["queries"]:
            t0 = time.perf_counter()
            q_vec = vectorizar(q_txt)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if not q_vec:
                raise RuntimeError("Vector vacio devuelto para consulta.")
            latencias.append(dt_ms)

            scores = sorted(
                ((_coseno(q_vec, d_vec), d_id) for d_id, d_vec in doc_vecs.items()),
                key=lambda x: x[0],
                reverse=True,
            )
            rank = next((i + 1 for i, (_, did) in enumerate(scores) if did == gold_id), None)
            n_total += 1
            if rank == 1:
                top1_hits += 1
            if rank is not None and rank <= 3:
                rec3_hits += 1
            if rank is not None and rank <= 5:
                rec5_hits += 1
                ndcg5_sum += 1.0 / math.log2(rank + 1)
            rr = (1.0 / rank) if rank else 0.0
            rr_sum += rr
            if bloque in bloques:
                bloques[bloque].append(rr)

            sc_map = {did: sc for sc, did in scores}
            margenes_hn.append(sc_map.get(gold_id, 0.0) - sc_map.get(hn_id, 0.0))

    n_q = max(1, n_total)
    top1 = round((top1_hits / n_q) * 100.0, 2)
    rec3 = round((rec3_hits / n_q) * 100.0, 2)
    rec5 = round((rec5_hits / n_q) * 100.0, 2)
    mrr = round((rr_sum / n_q) * 100.0, 2)
    ndcg5 = round((ndcg5_sum / n_q) * 100.0, 2)

    def _avg(lst: list[float]) -> float:
        return round((sum(lst) / len(lst)) * 100.0, 2) if lst else 0.0

    idioma_pct = _avg(bloques["idioma"])
    codigo_pct = _avg(bloques["codigo"])
    hn_pct = _avg(bloques["hard_negative"])
    neg_pct = _avg(bloques["negacion"])
    largo_pct = _avg(bloques["contexto_largo"])
    margen_hn = round(sum(margenes_hn) / max(1, len(margenes_hn)), 4)

    # Calidad pura: pondera fuertemente Hard Negatives, Negacion y Contexto Largo (0 contaminacion por tamano/velocidad)
    score_calidad = round(
        0.20 * top1
        + 0.20 * mrr
        + 0.20 * hn_pct
        + 0.15 * neg_pct
        + 0.15 * codigo_pct
        + 0.10 * largo_pct,
        2,
    )

    lats_ord = sorted(latencias)
    p50 = round(statistics.median(lats_ord), 2) if lats_ord else 0.0
    p95 = round(lats_ord[min(len(lats_ord) - 1, int(len(lats_ord) * 0.95))], 2) if lats_ord else 0.0
    media_ms = sum(lats_ord) / max(1, len(lats_ord))
    frag_s = round(1000.0 / media_ms, 2) if media_ms > 0 else 0.0

    valido = bool(str(version_motor or "").strip() and str(hash_hardware or "").strip() and len(seeds_run) >= 2)
    return ResultadoEmbeddingV2(
        modelo_id=modelo_id,
        sha256_modelo=str(sha256_modelo or ""),
        version_motor=str(version_motor or ""),
        hash_hardware=str(hash_hardware or ""),
        top1_pct=top1,
        recall3_pct=rec3,
        recall5_pct=rec5,
        mrr_pct=mrr,
        ndcg5_pct=ndcg5,
        idioma_pct=idioma_pct,
        codigo_pct=codigo_pct,
        hard_negatives_pct=hn_pct,
        negacion_pct=neg_pct,
        contexto_largo_pct=largo_pct,
        margen_hard_negative=margen_hn,
        score_calidad_puro=score_calidad,
        dimensiones=dimensiones,
        latencia_p50_ms=p50,
        latencia_p95_ms=p95,
        frag_por_s=frag_s,
        seeds_usadas=seeds_run,
        es_valido_ranking=valido,
    )
