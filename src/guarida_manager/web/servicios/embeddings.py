# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Calculo y ranking de modelos de embeddings ganadores (extraido de `web/server.py`)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import threading
import uuid
from typing import Any, Optional

from guarida_manager import menu_actions
from guarida_manager.comun.constantes import PREF_EMB_GANADORES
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
    """Calcula y persiste los embeddings ganadores exclusivamente desde evaluacion_v2.db (`v2_embeddings`)."""
    from guarida_manager import DIRECTORIO_RAIZ_GUARIDA
    from guarida_manager.evaluacion_v2.persistencia_v2 import AlmacenEvaluacionV2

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

    ruta_v2 = Path(DIRECTORIO_RAIZ_GUARIDA) / "evaluacion_v2.db"
    filas_v2: list[dict[str, Any]] = []
    if ruta_v2.is_file():
        try:
            almacen = AlmacenEvaluacionV2(ruta_v2)
            filas_v2 = almacen.obtener_ultimos_embeddings()
        except Exception as _exc_ign:
            logger.debug("No se pudo leer v2_embeddings para ganadores: %s", _exc_ign)

    locales_map = {m["id"]: m for m in modelos_locales}
    vistos: dict[str, dict[str, Any]] = {}
    for f in filas_v2:
        mid = str(f.get("modelo_id") or "")
        if not mid or (locales and mid not in locales):
            continue
        if hash_hardware and f.get("hash_hardware") and str(f.get("hash_hardware")) != str(hash_hardware):
            # Si existen resultados de este HW concreto, priorizarlos; en multi-HW no mezclar silenciosamente
            continue
        mod_def = CatalogoModelos.obtener_modelo(mid)
        tam_mb = float((locales_map.get(mid) or {}).get("tamano_mb") or 0.0)
        tam_gb = round(tam_mb / 1024.0, 2) if tam_mb > 0 else float(mod_def.tamano_gb if mod_def else 0.5)
        emb_s = float(f.get("frag_por_s") or 0.0)
        lat_p95 = float(f.get("latencia_p95_ms") or 0.0)
        vel_score = 100.0 * (emb_s / (emb_s + 15.0)) if emb_s > 0 else 0.0
        lat_score = (100.0 * (250.0 / (lat_p95 + 250.0))) if lat_p95 > 0 else vel_score
        tam_score = max(30.0, min(100.0, 100.0 - (tam_gb * 20.0)))
        agilidad_pct = round((0.50 * vel_score) + (0.25 * lat_score) + (0.25 * tam_score), 1)
        score_puro = float(f.get("score_calidad_puro") or 0.0)
        robustez_v2 = round(
            0.5 * float(f.get("hard_negatives_pct") or 0.0)
            + 0.5 * float(f.get("negacion_pct") or 0.0),
            1,
        )
        entry = {
            "modelo_id": mid,
            "nombre": mod_def.nombre_legible if mod_def else mid,
            "score_general": score_puro,
            "precision_pct": score_puro,
            "idioma_pct": float(f.get("idioma_pct") or 0.0),
            "codigo_pct": float(f.get("codigo_pct") or 0.0),
            "top1_pct": float(f.get("top1_pct") or 0.0),
            "recall3_pct": float(f.get("recall3_pct") or 0.0),
            "recall5_pct": float(f.get("recall5_pct") or 0.0),
            "mrr_pct": float(f.get("mrr_pct") or 0.0),
            "ndcg5_pct": float(f.get("ndcg5_pct") or 0.0),
            "robustez_pct": robustez_v2,
            "margen_coseno": float(f.get("margen_hard_negative") or 0.0),
            "emb_por_s": emb_s,
            "latencia_p95_ms": round(lat_p95, 1),
            "tamano_gb": tam_gb,
            "agilidad_pct": agilidad_pct,
            "version_bateria": str(f.get("version_bateria") or "v2_estricta"),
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
        cache.guardar_preferencia(PREF_EMB_GANADORES, res)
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
    cache.guardar_preferencia(PREF_EMB_GANADORES, res)
    return res


def ejecutar_calibracion_embedding(ctrl: Any, modelo_id: str, nivel: str = "quick") -> dict[str, Any]:
    """Evalúa un motor de embeddings (Recall@1/3/5, MRR, nDCG@5, robustez y velocidad) y actualiza ganadores."""
    target_id = str(modelo_id or "").strip()
    if not target_id:
        raise ValueError("Se requiere 'modelo_id' del embedding.")
    nivel_norm = str(nivel or "quick").strip().lower()

    mod_def = CatalogoModelos.obtener_modelo(target_id)
    nombre_mod = mod_def.nombre_legible if mod_def else target_id
    ctrl._consola(f"Iniciando tests RAG de embedding para '{target_id}'...", "TESTS")
    ctrl._actualizar_progreso_calibracion(
        modelo_id=target_id,
        nombre=nombre_mod,
        estado="probando",
        paso=1,
        total_pasos=3,
        paso_texto="Arrancando llama-server --embedding...",
        reiniciar_si_inactivo=True,
    )

    try:
        if ctrl.modelo_activo_id != target_id or not ctrl.cliente.esta_disponible():
            ctrl.iniciar_motor(target_id)

        from guarida_manager.tuning.bateria import BateriaEstresLlama

        loc_cfg = ctrl.obtener_config_idioma_normativa()
        ctrl._actualizar_progreso_calibracion(
            target_id, nombre_mod, "probando", 2, 3, "Vectorizando corpus (Idioma + Código AST)..."
        )
        bateria = BateriaEstresLlama(cliente=ctrl.cliente)
        tam_emb = float(mod_def.tamano_gb) if mod_def else 0.0
        res_emb = bateria.ejecutar_escenario_embedding_rag(
            idioma=loc_cfg["idioma"],
            nivel=nivel_norm,
            tamano_modelo_gb=tam_emb,
        )
        ctrl._actualizar_progreso_calibracion(
            target_id, nombre_mod, "probando", 3, 3, "Calculando Top-1, Recall@3, MRR y ganador..."
        )
    except Exception as exc:
        msg_err = ctrl._traducir_error_modelo(exc)
        ctrl._actualizar_progreso_calibracion(
            target_id, nombre_mod, "error", 0, 3, msg_err, error=msg_err
        )
        raise

    precision_pct = float(res_emb["precision_pct"])
    score_general = float(res_emb["score_general"])
    emb_por_s = float(res_emb["emb_por_s"])
    desglose = {
        "tipo": "embedding",
        "top1_pct": res_emb["top1_pct"],
        "recall1_pct": res_emb.get("recall1_pct", res_emb["top1_pct"]),
        "recall3_pct": res_emb["recall3_pct"],
        "recall5_pct": res_emb.get("recall5_pct", res_emb["recall3_pct"]),
        "mrr_pct": res_emb["mrr_pct"],
        "ndcg5_pct": res_emb.get("ndcg5_pct", res_emb["mrr_pct"]),
        "robustez_pct": res_emb.get("robustez_pct", res_emb["mrr_pct"]),
        "idioma_pct": res_emb["idioma_pct"],
        "codigo_pct": res_emb["codigo_pct"],
        "idioma_lat_ms": res_emb.get("idioma_lat_ms"),
        "idioma_frag_s": res_emb.get("idioma_frag_s"),
        "idioma_tok_s": res_emb.get("idioma_tok_s"),
        "codigo_lat_ms": res_emb.get("codigo_lat_ms"),
        "codigo_frag_s": res_emb.get("codigo_frag_s"),
        "codigo_tok_s": res_emb.get("codigo_tok_s"),
        "robustez_lat_ms": res_emb.get("robustez_lat_ms"),
        "robustez_frag_s": res_emb.get("robustez_frag_s"),
        "robustez_tok_s": res_emb.get("robustez_tok_s"),
        "tok_s_medio": res_emb.get("tok_s_medio"),
        "calidad_pct": res_emb.get("calidad_pct", precision_pct),
        "rendimiento_pct": res_emb.get("rendimiento_pct", 0.0),
        "eficiencia_pct": res_emb.get("eficiencia_pct", 85.0),
        "margen_coseno": res_emb["margen_coseno"],
        "emb_por_s": emb_por_s,
        "latencia_ms": res_emb["latencia_ms"],
        "latencia_p50_ms": res_emb.get("latencia_p50_ms", res_emb["latencia_ms"]),
        "latencia_p95_ms": res_emb.get("latencia_p95_ms", res_emb["latencia_ms"]),
        "dimensiones": res_emb["dimensiones"],
        "muestras": res_emb["muestras"],
        "docs_evaluados": res_emb.get("docs_evaluados", 0),
        "nivel_benchmark": res_emb.get("nivel_benchmark", nivel_norm),
        "version_benchmark": "2.0",
    }
    desglose_json = json.dumps(desglose, ensure_ascii=False)

    hw = ctrl._obtener_hw()
    necesita_afinado = False
    with ctrl.cache.sesion() as conn:
        cur = conn.execute(
            """
            UPDATE configuraciones_optimas
            SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
            WHERE modelo_id = ? AND hash_hardware = ?;
            """,
            (precision_pct, desglose_json, score_general, emb_por_s, emb_por_s, target_id, hw.hash_hardware),
        )
        necesita_afinado = cur.rowcount == 0

    if necesita_afinado:
        try:
            menu_actions.afinar_modelo_automatico(ctrl.cache, target_id, forzar=False)
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/embeddings.py: %s", _exc_ign)

    with ctrl.cache.sesion() as conn:
        if necesita_afinado:
            conn.execute(
                """
                UPDATE configuraciones_optimas
                SET precision_pct = ?, precision_desglose_json = ?, score_general = ?,
                    tok_s_medido = CASE WHEN ? > 0 THEN ? ELSE tok_s_medido END
                WHERE modelo_id = ? AND hash_hardware = ?;
                """,
                (precision_pct, desglose_json, score_general, emb_por_s, emb_por_s, target_id, hw.hash_hardware),
            )

        try:
            from datetime import datetime, timezone

            ahora_iso = datetime.now(timezone.utc).isoformat()
            ses_id = f"emb_{uuid.uuid4().hex[:8]}"
            cfg_id = f"{ses_id}_cfg"
            conn.execute(
                "INSERT OR IGNORE INTO modelos (id, repo_hf, filename, ruta_local, estado) VALUES (?, ?, ?, ?, ?);",
                (target_id, "local", f"{target_id}.gguf", "", "descargado"),
            )
            conn.execute(
                """
                INSERT INTO bench_sesiones (
                    id, modelo_id, sha256_modelo, hash_hardware, sha256_binario,
                    version_build, hash_perfil_barrido, hash_perfil_bateria,
                    objetivo, estado, inicio, fin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ses_id, target_id, "embedding_rag_web", hw.hash_hardware, "llama-server",
                    "b12823", "web_embedding", "web_embedding",
                    "embedding", "completada", ahora_iso, ahora_iso,
                ),
            )
            args_cfg = json.dumps({"embedding": True, "ctx_size": 2048, "batch_size": 512})
            conn.execute(
                """
                INSERT INTO bench_configs (
                    id, sesion_id, hash_config, args_json, etapa, estado,
                    ram_pico_mb, vram_pico_mb, score, precision_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (cfg_id, ses_id, uuid.uuid4().hex[:12], args_cfg, "fase4_embedding", "ok", 0.0, 0.0, score_general, precision_pct),
            )
            conn.execute(
                """
                INSERT INTO bench_ejecuciones (
                    config_id, escenario, rep, es_calentamiento,
                    prompt_n, predicted_n, pp_tok_s, tg_tok_s,
                    ttft_ms, latencia_total_ms, exito, calidad_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    cfg_id, "embedding", 1, 0,
                    int(res_emb["muestras"]), int(res_emb["dimensiones"]),
                    emb_por_s, emb_por_s,
                    float(res_emb["latencia_ms"]), float(res_emb["latencia_ms"]),
                    1, precision_pct,
                ),
            )
        except Exception as _exc_ign:
            logger.debug("Excepcion controlada en web/servicios/embeddings.py: %s", _exc_ign)

    ctrl._precision_desglose_cache[target_id] = desglose
    ctrl._catalogo_cache = None
    ctrl._registrar_metrica_global_modelo(
        target_id,
        precision={
            "precision_pct": precision_pct,
            "score_general": score_general,
            "tg_mediana": round(emb_por_s, 2),
            "desglose": desglose,
        },
    )
    ganadores = ctrl._actualizar_ganadores_embedding()

    ctrl._actualizar_progreso_calibracion(
        modelo_id=target_id,
        nombre=nombre_mod,
        estado="ok",
        paso=3,
        total_pasos=3,
        paso_texto="Completado",
        precision_pct=precision_pct,
        score_general=score_general,
        tg_mediana=emb_por_s,
    )
    ctrl._consola(
        f"Embedding '{target_id}' listo: Top-1 {res_emb['top1_pct']:.0f}% · "
        f"Recall@3 {res_emb['recall3_pct']:.0f}% · MRR {res_emb['mrr_pct']:.0f}% · "
        f"Score {score_general:.1f}/100 · {emb_por_s:.1f} frag/s",
        "TESTS",
    )
    return {
        "ok": True,
        "modelo_id": target_id,
        "precision_pct": precision_pct,
        "score_general": score_general,
        "desglose": desglose,
        "emb_por_s": emb_por_s,
        "ganadores": ganadores,
    }


def calibrar_embeddings_lote_ctrl(
    ctrl: Any,
    modelos_ids: Optional[list[str]] = None,
    en_segundo_plano: bool = True,
    auto: bool = False,
    nivel: str = "quick",
    perfil: str = "rapido",
) -> dict[str, Any]:
    """Ejecuta los tests RAG (o Auto 2-en-1: Barrido + Tests RAG) de los embeddings en disco."""
    if modelos_ids is not None:
        objetivo = [str(m) for m in modelos_ids if str(m).strip()]
    else:
        locales = menu_actions.obtener_modelos_locales(ctrl.cache)
        objetivo = [
            m["id"]
            for m in locales
            if ctrl._es_modelo_embedding(m["id"])
        ]

    objetivo = list(dict.fromkeys(objetivo))
    if not objetivo:
        return {"ok": True, "iniciado": False, "modelos": []}

    for idx, mid in enumerate(objetivo):
        mod_def = CatalogoModelos.obtener_modelo(mid)
        nombre_base = mod_def.nombre_legible if mod_def else mid
        ctrl._actualizar_progreso_calibracion(
            modelo_id=mid,
            nombre=f"Auto 2-en-1 · {nombre_base}" if auto else nombre_base,
            estado="en_cola",
            paso=0,
            total_pasos=6 if auto else 3,
            paso_texto="En cola para Auto 2-en-1 (Barrido -> Tests Embedding)..." if auto else "En cola...",
            reiniciar_si_inactivo=(idx == 0),
        )

    modo_desc = "Auto 2-en-1 (Barrido -> Tests RAG)" if auto else "tests RAG"
    ctrl._consola(
        f"Encolando {len(objetivo)} embedding(s) para {modo_desc} Fase 4: {', '.join(objetivo)}",
        "TESTS",
    )

    def _lote() -> list[dict[str, Any]]:
        resultados: list[dict[str, Any]] = []
        for mid in objetivo:
            try:
                if auto:
                    res_auto = ctrl.ejecutar_auto_completo_modelo(
                        modelo_id=mid,
                        perfil=perfil,
                        nivel=nivel,
                        en_segundo_plano=False,
                    )
                    emb_res = res_auto.get("embedding") if isinstance(res_auto, dict) else None
                    if isinstance(emb_res, dict):
                        emb_res = dict(emb_res)
                        emb_res["sweep"] = res_auto.get("sweep")
                        resultados.append(emb_res)
                    else:
                        resultados.append(res_auto)
                else:
                    resultados.append(ctrl.calibrar_embedding(modelo_id=mid, nivel=nivel))
            except Exception as exc:
                ctrl._consola(
                    f"Embedding '{mid}' omitido por error en test: {ctrl._traducir_error_modelo(exc)}",
                    "ERROR",
                )
        return resultados

    if en_segundo_plano:
        threading.Thread(target=_lote, daemon=True).start()
        return {"ok": True, "iniciado": True, "auto": auto, "modelos": objetivo}
    res_sync = _lote()
    return {
        "ok": True,
        "iniciado": False,
        "auto": auto,
        "modelos": objetivo,
        "resultados": res_sync,
        "ganadores": ctrl.obtener_ganadores_embedding(),
    }
