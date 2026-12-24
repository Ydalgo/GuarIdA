# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Calculo y ranking de modelos de embeddings ganadores (extraido de `web/server.py`)."""

from __future__ import annotations

import json
import logging
from typing import Any

from guarida_manager import menu_actions
from guarida_manager.downloader.models import CatalogoModelos

logger = logging.getLogger("guarida.web.embeddings")

METRICAS_EMBEDDING_GANADORES: list[tuple[str, str, str, bool]] = [
    ("top1", "Top-1", "top1_pct", False),
    ("recall3", "Recall@3", "recall3_pct", False),
    ("mrr", "MRR", "mrr_pct", False),
    ("idioma", "Idioma", "idioma_pct", False),
    ("recall5", "Recall@5", "recall5_pct", False),
    ("ndcg5", "nDCG@5", "ndcg5_pct", False),
    ("robustez", "Robustez", "robustez_pct", False),
    ("margen_coseno", "Margen coseno", "margen_coseno", True),
    ("codigo", "Código AST", "codigo_pct", False),
]


def calcular_ganadores_embedding(cache: Any, hash_hardware: str) -> dict[str, Any]:
    """Calcula y persiste los embeddings ganadores (global, idioma, codigo AST y por metrica)."""
    modelos_locales = menu_actions.obtener_modelos_locales(cache)
    locales = {
        m["id"]
        for m in modelos_locales
        if (
            CatalogoModelos.obtener_modelo(m["id"]) is not None
            and CatalogoModelos.obtener_modelo(m["id"]).categoria == "embedding"
        )
        or any(tok in m["id"].lower() for tok in ("embed", "bge-", "minilm"))
    }
    if not locales:
        locales = {
            mid
            for mid, mod in list(CatalogoModelos.MODELOS.items())
            if mod.categoria == "embedding"
        }

    with cache.sesion() as conn:
        filas = conn.execute(
            """
            SELECT modelo_id, tok_s_medido, precision_pct, score_general, precision_desglose_json
            FROM configuraciones_optimas
            WHERE hash_hardware = ? AND precision_desglose_json IS NOT NULL;
            """,
            (hash_hardware,),
        ).fetchall()

    locales_map = {m["id"]: m for m in modelos_locales}
    vistos: dict[str, dict[str, Any]] = {}
    for f in filas:
        mid = str(f["modelo_id"])
        if mid not in locales:
            continue
        try:
            desg = json.loads(f["precision_desglose_json"] or "{}")
        except Exception as _exc_ign:
            logger.debug("JSON invalido en precision_desglose_json para embedding '%s': %s", mid, _exc_ign)
            desg = {}
        if desg.get("tipo") != "embedding":
            continue
        mod_def = CatalogoModelos.obtener_modelo(mid)
        tam_mb = float((locales_map.get(mid) or {}).get("tamano_mb") or 0.0)
        tam_gb = round(tam_mb / 1024.0, 2) if tam_mb > 0 else float(mod_def.tamano_gb if mod_def else 0.5)
        emb_s = float(desg.get("emb_por_s") or f["tok_s_medido"] or 0.0)
        lat_p95 = float(desg.get("latencia_p95_ms") or desg.get("latencia_ms") or 0.0)
        vel_score = float(
            desg.get("rendimiento_pct") or (100.0 * (emb_s / (emb_s + 15.0)) if emb_s > 0 else 0.0)
        )
        lat_score = (100.0 * (250.0 / (lat_p95 + 250.0))) if lat_p95 > 0 else vel_score
        tam_score = float(desg.get("eficiencia_pct") or max(30.0, min(100.0, 100.0 - (tam_gb * 20.0))))
        agilidad_pct = round((0.50 * vel_score) + (0.25 * lat_score) + (0.25 * tam_score), 1)
        entry = {
            "modelo_id": mid,
            "nombre": mod_def.nombre_legible if mod_def else mid,
            "score_general": float(f["score_general"] or 0.0),
            "precision_pct": float(f["precision_pct"] or 0.0),
            "idioma_pct": float(desg.get("idioma_pct") or 0.0),
            "codigo_pct": float(desg.get("codigo_pct") or 0.0),
            "top1_pct": float(desg.get("top1_pct") or 0.0),
            "recall3_pct": float(desg.get("recall3_pct") or 0.0),
            "recall5_pct": float(desg.get("recall5_pct") or 0.0),
            "mrr_pct": float(desg.get("mrr_pct") or 0.0),
            "ndcg5_pct": float(desg.get("ndcg5_pct") or 0.0),
            "robustez_pct": float(desg.get("robustez_pct") or 0.0),
            "margen_coseno": float(desg.get("margen_coseno") or 0.0),
            "emb_por_s": emb_s,
            "latencia_p95_ms": round(lat_p95, 1),
            "tamano_gb": tam_gb,
            "agilidad_pct": agilidad_pct,
        }
        prev = vistos.get(mid)
        if prev is None or entry["score_general"] > prev["score_general"]:
            vistos[mid] = entry

    candidatos = list(vistos.values())
    if not candidatos:
        res: dict[str, Any] = {
            "global": None,
            "idioma": None,
            "codigo": None,
            "por_metrica": {},
            "conservar_ids": {},
            "total_evaluados": 0,
        }
        cache.guardar_preferencia("emb_ganadores", res)
        return res

    g_global = max(
        candidatos,
        key=lambda x: (x["precision_pct"], x["mrr_pct"], x["score_general"], x["agilidad_pct"]),
    )
    g_idioma = max(candidatos, key=lambda x: (x["idioma_pct"], x["score_general"], x["agilidad_pct"]))
    g_codigo = max(candidatos, key=lambda x: (x["codigo_pct"], x["score_general"], x["agilidad_pct"]))

    max_margen = max((max(0.0, float(c["margen_coseno"])) for c in candidatos), default=0.0)
    por_metrica: dict[str, Any] = {}
    conservar_map: dict[str, dict[str, Any]] = {}

    def _touch_conservar(cand: dict[str, Any]) -> dict[str, Any]:
        mid_c = cand["modelo_id"]
        if mid_c not in conservar_map:
            conservar_map[mid_c] = {
                "modelo_id": mid_c,
                "nombre": cand["nombre"],
                "agilidad_pct": cand["agilidad_pct"],
                "emb_por_s": cand["emb_por_s"],
                "calidad_wins": [],
                "rapido_wins": [],
            }
        return conservar_map[mid_c]

    for m_key, m_label, field, is_coseno in METRICAS_EMBEDDING_GANADORES:
        best_q = max(
            candidatos,
            key=lambda x: (float(x[field]), x["score_general"], x["agilidad_pct"]),
        )

        def _rapido_score(c: dict[str, Any]) -> float:
            raw_v = max(0.0, float(c[field]))
            q_norm = ((raw_v / max_margen) * 100.0) if (is_coseno and max_margen > 0) else min(100.0, raw_v)
            if q_norm <= 0 or c["agilidad_pct"] <= 0:
                return 0.0
            return round((q_norm ** 0.60) * (c["agilidad_pct"] ** 0.40), 1)

        best_fast = max(
            candidatos,
            key=lambda x: (_rapido_score(x), float(x[field]), x["agilidad_pct"]),
        )
        fast_score = _rapido_score(best_fast)
        _touch_conservar(best_q)["calidad_wins"].append(m_label)
        _touch_conservar(best_fast)["rapido_wins"].append(m_label)
        por_metrica[m_key] = {
            "label": m_label,
            "mejor_calidad": {
                "modelo_id": best_q["modelo_id"],
                "nombre": best_q["nombre"],
                "valor": best_q[field],
                "agilidad_pct": best_q["agilidad_pct"],
                "emb_por_s": best_q["emb_por_s"],
            },
            "rapido_bueno": {
                "modelo_id": best_fast["modelo_id"],
                "nombre": best_fast["nombre"],
                "valor": best_fast[field],
                "score_rapido_bueno": fast_score,
                "agilidad_pct": best_fast["agilidad_pct"],
                "emb_por_s": best_fast["emb_por_s"],
            },
        }

    res = {
        "global": g_global,
        "idioma": g_idioma,
        "codigo": g_codigo,
        "por_metrica": por_metrica,
        "conservar_ids": conservar_map,
        "total_evaluados": len(candidatos),
    }
    cache.guardar_preferencia("emb_ganadores", res)
    return res
