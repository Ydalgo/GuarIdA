# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

from typing import Any, Optional

from guarida_manager.tuning.bateria import calcular_estadisticas_serie


ESCENARIOS_PRECISION = (
    "calidad_json",
    "edicion_codigo",
    "razonamiento_clinico",
    "precision_factual",
    "instrucciones_razonamiento",
    "uso_herramientas",
    "arbol_nodos_comparativa",
)


class EvaluadorScoring:
    """Evalúa, puntúa y selecciona la configuración óptima según restricciones y objetivo."""

    PESOS_OBJETIVOS = {
        "chat": {"peso_tg": 0.55, "peso_ttft": 0.30, "peso_pp": 0.15, "penalizacion_mem": 0.05},
        "batch": {"peso_tg": 0.35, "peso_ttft": 0.05, "peso_pp": 0.60, "penalizacion_mem": 0.02},
        "agente_contexto_largo": {"peso_tg": 0.40, "peso_ttft": 0.20, "peso_pp": 0.25, "bonus_ctx": 0.15},
        "coder_ast": {"peso_tg": 0.50, "peso_ttft": 0.35, "peso_pp": 0.15, "penalizacion_mem": 0.10, "bonus_ast": 0.20},
        "embedding": {"peso_emb_s": 0.65, "peso_latencia": 0.35, "penalizacion_mem": 0.15},
        "precision": {"peso_tg": 0.30, "peso_ttft": 0.15, "peso_pp": 0.15, "penalizacion_mem": 0.05, "bonus_precision": 0.35},
        "equilibrado": {"peso_tg": 0.45, "peso_ttft": 0.25, "peso_pp": 0.25, "penalizacion_mem": 0.05},
    }

    @staticmethod
    def _calcular_desglose_precision(no_calentamiento: list[dict[str, Any]]) -> tuple[Optional[float], dict[str, Any]]:
        """Calcula la precisión real agregando únicamente escenarios de calidad/precisión."""
        ejecs_prec = [
            e for e in no_calentamiento
            if e.get("escenario") in ESCENARIOS_PRECISION
        ]
        if not ejecs_prec:
            return None, {
                "json_pct": None,
                "codigo_pct": None,
                "factual_pct": None,
                "ast_pct": None,
                "muestras": 0,
            }

        def _media_esc(nombre: str) -> Optional[float]:
            vals = [float(e.get("calidad_pct", 0.0)) for e in ejecs_prec if e.get("escenario") == nombre]
            return round(sum(vals) / len(vals), 2) if vals else None

        def _telemetria_esc(nombre: str) -> Optional[dict[str, Any]]:
            subset = [e for e in ejecs_prec if e.get("escenario") == nombre]
            if not subset:
                return None
            cals = [float(e.get("calidad_pct", 0.0)) for e in subset]
            tgs = [float(e.get("tg_tok_s") or 0.0) for e in subset if float(e.get("tg_tok_s") or 0.0) > 0]
            pps = [float(e.get("pp_tok_s") or 0.0) for e in subset if float(e.get("pp_tok_s") or 0.0) > 0]
            ttfts = [float(e.get("ttft_ms") or 0.0) for e in subset if float(e.get("ttft_ms") or 0.0) > 0]
            lats_s = [
                float(e.get("latencia_total_ms") or 0.0) / 1000.0
                for e in subset
                if float(e.get("latencia_total_ms") or 0.0) > 0
            ]
            p_ns = [int(e.get("prompt_n") or 0) for e in subset]
            g_ns = [int(e.get("predicted_n") or 0) for e in subset]
            thinks = [float(e["ratio_think"]) for e in subset if e.get("ratio_think") is not None]
            errores = sum(1 for e in subset if e.get("exito", 0) == 0 or e.get("puerta_calidad_ok") is False)
            tg_st = calcular_estadisticas_serie(tgs)
            pp_st = calcular_estadisticas_serie(pps)
            ttft_st = calcular_estadisticas_serie(ttfts)
            lat_st = calcular_estadisticas_serie(lats_s)
            return {
                "score_pct": round(sum(cals) / len(cals), 2),
                "muestras": len(subset),
                "errores": errores,
                "tok_s_p50": round(float(tg_st["mediana"]), 2) if tgs else None,
                "tok_s_p95": round(float(tg_st["p95"]), 2) if tgs else None,
                "pp_tok_s_p50": round(float(pp_st["mediana"]), 2) if pps else None,
                "ttft_ms_p50": round(float(ttft_st["mediana"]), 1) if ttfts else None,
                "ttft_ms_p95": round(float(ttft_st["p95"]), 1) if ttfts else None,
                "latencia_s_p50": round(float(lat_st["mediana"]), 2) if lats_s else None,
                "latencia_s_p95": round(float(lat_st["p95"]), 2) if lats_s else None,
                "prompt_tokens_medio": round(sum(p_ns) / len(p_ns)) if p_ns else 0,
                "completion_tokens_medio": round(sum(g_ns) / len(g_ns)) if g_ns else 0,
                "tokens_totales": sum(p_ns) + sum(g_ns),
                "ratio_think_medio": round(sum(thinks) / len(thinks), 4) if thinks else 0.0,
            }

        vals_tot = [float(e.get("calidad_pct", 0.0)) for e in ejecs_prec]
        precision_pct = round(sum(vals_tot) / len(vals_tot), 2) if vals_tot else 0.0
        mapa_categorias = {
            "json": "calidad_json",
            "codigo": "edicion_codigo",
            "clinico": "razonamiento_clinico",
            "factual": "precision_factual",
            "instrucciones": "instrucciones_razonamiento",
            "herramientas": "uso_herramientas",
            "ast": "arbol_nodos_comparativa",
        }
        por_categoria = {
            clave: stats
            for clave, esc_nom in mapa_categorias.items()
            if (stats := _telemetria_esc(esc_nom)) is not None
        }
        desglose = {
            "json_pct": _media_esc("calidad_json"),
            "codigo_pct": _media_esc("edicion_codigo"),
            "clinico_pct": _media_esc("razonamiento_clinico"),
            "factual_pct": _media_esc("precision_factual"),
            "instrucciones_pct": _media_esc("instrucciones_razonamiento"),
            "herramientas_pct": _media_esc("uso_herramientas"),
            "ast_pct": _media_esc("arbol_nodos_comparativa"),
            "muestras": len(ejecs_prec),
            "por_categoria": por_categoria,
        }
        return precision_pct, desglose

    @staticmethod
    def calcular_dimensiones_generativas(
        precision_pct: float,
        tg_mediana: float,
        ttft_ms: float,
        tamano_gb: float = 0.0,
        ttft_p95_ms: Optional[float] = None,
    ) -> dict[str, Any]:
        """Separa Calidad, Rendimiento (curva suave sin topes fijos) y Eficiencia con umbral minimo de calidad."""
        calidad_pct = round(max(0.0, min(100.0, float(precision_pct))), 1)
        tg_val = max(0.0, float(tg_mediana or 0.0))
        ttft_ref = float(ttft_p95_ms if ttft_p95_ms is not None and ttft_p95_ms > 0 else ttft_ms or 1000.0)
        ttft_ref = max(1.0, ttft_ref)

        # Curva saturante suave: evita que 30 tok/s y 60 tok/s empaten en 100 puntos
        vel_score = (100.0 * (tg_val / (tg_val + 15.0))) if tg_val > 0 else 0.0
        lat_score = 100.0 * (400.0 / (400.0 + ttft_ref))
        rendimiento_pct = round((0.70 * vel_score) + (0.30 * lat_score), 1)

        eficiencia_pct = (
            round(max(25.0, min(100.0, 100.0 - (float(tamano_gb) * 3.5))), 1)
            if tamano_gb and tamano_gb > 0
            else 80.0
        )

        umbral_calidad_ok = calidad_pct >= 50.0
        if not umbral_calidad_ok:
            score_general = calidad_pct
        else:
            score_general = round(
                (0.65 * calidad_pct) + (0.25 * rendimiento_pct) + (0.10 * eficiencia_pct),
                1,
            )

        return {
            "calidad_pct": calidad_pct,
            "rendimiento_pct": rendimiento_pct,
            "eficiencia_pct": eficiencia_pct,
            "umbral_calidad_ok": umbral_calidad_ok,
            "score_general": score_general,
        }

    @staticmethod
    def construir_perfil_capacidades(
        desglose: Optional[dict[str, Any]],
        score_general: Optional[float] = None,
        tok_s: Optional[float] = None,
        ttft_ms: Optional[float] = None,
    ) -> dict[str, Any]:
        """Construye un perfil de capacidades por dimension (0-100) para seleccion operativa."""
        d = dict(desglose or {})

        def _val(k: str, fallback: Optional[float] = None) -> Optional[float]:
            v = d.get(k)
            if v is not None:
                return round(float(v), 1)
            return round(float(fallback), 1) if fallback is not None else None

        json_v = _val("json_pct")
        inst_v = _val("instrucciones_pct", json_v)
        cod_v = _val("codigo_pct", _val("ast_pct"))
        clin_v = _val("clinico_pct")
        fact_v = _val("factual_pct")
        tools_v = _val("herramientas_pct")
        raz_v = inst_v if inst_v is not None else (clin_v if clin_v is not None else fact_v)

        return {
            "score_referencia": round(float(score_general), 1) if score_general is not None else None,
            "comprension": inst_v,
            "razonamiento": raz_v,
            "programacion": cod_v,
            "clinico": clin_v,
            "fiabilidad": fact_v,
            "estructurado": json_v,
            "herramientas": tools_v,
            "calidad": _val("calidad_pct"),
            "rendimiento": _val("rendimiento_pct"),
            "eficiencia": _val("eficiencia_pct"),
            "tok_s": round(float(tok_s), 1) if tok_s is not None else None,
            "ttft_ms": round(float(ttft_ms), 1) if ttft_ms is not None else None,
        }

    @classmethod
    def seleccionar_modelo_por_tarea(
        cls,
        candidatos: list[dict[str, Any]],
        tarea: str = "general",
        umbral_calidad_min: float = 50.0,
    ) -> Optional[dict[str, Any]]:
        """Selecciona el mejor modelo local para una tarea exigiendo umbral minimo de calidad."""
        if not candidatos:
            return None
        t_norm = str(tarea or "general").strip().lower()

        def _puntuacion_tarea(m: dict[str, Any]) -> tuple[int, float, float]:
            af = m.get("afinamiento") or {}
            desg = af.get("precision_desglose") or m.get("precision_desglose") or {}
            perfil = m.get("perfil_capacidades") or cls.construir_perfil_capacidades(
                desg,
                score_general=af.get("score_general"),
                tok_s=af.get("tok_s_medido"),
                ttft_ms=desg.get("ttft_p50_ms"),
            )
            calidad = perfil.get("calidad")
            if calidad is None:
                calidad = af.get("precision_pct")
            pasa_umbral = 1 if (calidad is None or float(calidad) >= umbral_calidad_min) else 0

            def _g(k: str) -> float:
                v = perfil.get(k)
                return float(v) if v is not None else 0.0

            if t_norm in ("codigo", "coder", "programacion"):
                score_t = (0.60 * _g("programacion")) + (0.25 * _g("herramientas")) + (0.15 * _g("comprension"))
            elif t_norm in ("agente", "agentes", "tools"):
                score_t = (0.45 * _g("herramientas")) + (0.35 * _g("fiabilidad")) + (0.20 * _g("comprension"))
            elif t_norm in ("analisis", "razonamiento"):
                score_t = (0.50 * _g("razonamiento")) + (0.35 * _g("fiabilidad")) + (0.15 * _g("comprension"))
            elif t_norm in ("clasificacion", "estructurado", "json"):
                score_t = (0.55 * _g("estructurado")) + (0.45 * _g("comprension"))
            elif t_norm in ("clinico", "salud"):
                score_t = (0.60 * _g("clinico")) + (0.40 * _g("fiabilidad"))
            else:
                score_t = float(perfil.get("score_referencia") or af.get("score_general") or 0.0)

            ref = float(perfil.get("score_referencia") or af.get("score_general") or 0.0)
            return (pasa_umbral, round(score_t, 2), round(ref, 2))

        ordenados = sorted(candidatos, key=_puntuacion_tarea, reverse=True)
        return ordenados[0]

    @classmethod
    def extraer_metricas_resumen(cls, ejecuciones: list[dict[str, Any]]) -> dict[str, Any]:
        """Agrupa y calcula estadísticas agregadas para PP, TG, TTFT, latencia, tokens y precisión."""
        validas = [e for e in ejecuciones if not e.get("es_calentamiento") and e.get("exito", 0) == 1]
        no_calentamiento = [e for e in ejecuciones if not e.get("es_calentamiento")]
        fallos_calidad = [
            e for e in no_calentamiento
            if (
                e.get("escenario") in ("calidad_json", "edicion_codigo", "razonamiento_clinico", "precision_factual")
                or "puerta_calidad_ok" in e
            )
            and (e.get("puerta_calidad_ok") is False or e.get("exito", 0) == 0)
        ]
        puerta_calidad_ok = len(fallos_calidad) == 0
        precision_esc, precision_desglose = cls._calcular_desglose_precision(no_calentamiento)

        think_ratios = [
            float(e["ratio_think"])
            for e in no_calentamiento
            if e.get("ratio_think") is not None
        ]
        ratio_think_medio = round(sum(think_ratios) / len(think_ratios), 4) if think_ratios else 0.0

        cache_ratios = [
            float(e["cache_hit_ratio"])
            for e in validas
            if e.get("escenario") == "agente_multiturno" and e.get("cache_hit_ratio") is not None
        ]
        cache_hit_ratio = round(sum(cache_ratios) / len(cache_ratios), 4) if cache_ratios else None

        tiempos_acierto = [
            float(e["tiempo_hasta_acierto_ms"])
            for e in validas
            if e.get("tiempo_hasta_acierto_ms") is not None
        ]
        tiempo_hasta_acierto_ms = (
            calcular_estadisticas_serie(tiempos_acierto)["mediana"]
            if tiempos_acierto
            else None
        )

        if not validas:
            prec_fallback = precision_esc if precision_esc is not None else 0.0
            return {
                "tg_stats": calcular_estadisticas_serie([]),
                "pp_stats": calcular_estadisticas_serie([]),
                "ttft_stats": calcular_estadisticas_serie([]),
                "latencia_stats": calcular_estadisticas_serie([]),
                "tokens_prompt_medio": 0,
                "tokens_generados_medio": 0,
                "tokens_totales": 0,
                "exito_ratio": 0.0,
                "calidad_media": 0.0,
                "precision_pct": prec_fallback,
                "precision_desglose": precision_desglose,
                "puerta_calidad_ok": puerta_calidad_ok,
                "ratio_think_medio": ratio_think_medio,
                "cache_hit_ratio": cache_hit_ratio,
                "tiempo_hasta_acierto_ms": tiempo_hasta_acierto_ms,
            }

        tg_vals = [e["tg_tok_s"] for e in validas if e.get("tg_tok_s", 0) > 0]
        pp_vals = [e["pp_tok_s"] for e in validas if e.get("pp_tok_s", 0) > 0]
        ttft_vals = [e["ttft_ms"] for e in validas if e.get("ttft_ms", 0) > 0]
        latencia_vals = [e["latencia_total_ms"] for e in validas if e.get("latencia_total_ms", 0) > 0]
        calidades = [e.get("calidad_pct", 100.0) for e in validas]

        prompts_n = [int(e.get("prompt_n") or 0) for e in validas]
        preds_n = [int(e.get("predicted_n") or 0) for e in validas]
        tokens_prompt_medio = round(sum(prompts_n) / len(prompts_n)) if prompts_n else 0
        tokens_generados_medio = round(sum(preds_n) / len(preds_n)) if preds_n else 0
        tokens_totales = sum(prompts_n) + sum(preds_n)

        exito_ratio = len(validas) / len(no_calentamiento) if no_calentamiento else 0.0
        calidad_media = sum(calidades) / len(calidades) if calidades else 100.0
        precision_pct = precision_esc if precision_esc is not None else round(calidad_media, 2)

        comparativa_arbol = next(
            (e.get("comparativa") for e in validas if e.get("escenario") == "arbol_nodos_comparativa"),
            None,
        )
        emb_ejecuciones = [e for e in validas if e.get("escenario") == "embedding"]
        emb_stats = None
        if emb_ejecuciones:
            emb_stats = {
                "embeddings_por_s": emb_ejecuciones[0].get("embeddings_por_s", 0.0),
                "dimensiones_vector": emb_ejecuciones[0].get("dimensiones_vector", 0),
                "latencia_media_ms": emb_ejecuciones[0].get("ttft_ms", 0.0),
            }

        return {
            "tg_stats": calcular_estadisticas_serie(tg_vals),
            "pp_stats": calcular_estadisticas_serie(pp_vals),
            "ttft_stats": calcular_estadisticas_serie(ttft_vals),
            "latencia_stats": calcular_estadisticas_serie(latencia_vals),
            "tokens_prompt_medio": tokens_prompt_medio,
            "tokens_generados_medio": tokens_generados_medio,
            "tokens_totales": tokens_totales,
            "exito_ratio": round(exito_ratio, 2),
            "calidad_media": round(calidad_media, 2),
            "precision_pct": round(precision_pct, 2),
            "precision_desglose": precision_desglose,
            "comparativa_arbol": comparativa_arbol,
            "embedding_stats": emb_stats,
            "puerta_calidad_ok": puerta_calidad_ok,
            "ratio_think_medio": ratio_think_medio,
            "cache_hit_ratio": cache_hit_ratio,
            "tiempo_hasta_acierto_ms": tiempo_hasta_acierto_ms,
        }

    @classmethod
    def desglosar_score(
        cls,
        ejecuciones: list[dict[str, Any]],
        memoria_mb: float,
        ctx_size: int,
        objetivo: str = "equilibrado",
    ) -> dict[str, Any]:
        """Devuelve la contribución transparente de cada dimensión al score final."""
        metricas = cls.extraer_metricas_resumen(ejecuciones)
        if not metricas.get("puerta_calidad_ok", True):
            return {
                "objetivo": objetivo,
                "tg_aporte": 0.0,
                "pp_aporte": 0.0,
                "ttft_aporte": 0.0,
                "precision_pct": metricas.get("precision_pct", 0.0),
                "factor_memoria": 0.0,
                "factor_ctx": 1.0,
                "factor_calidad": 0.0,
                "factor_ast": 1.0,
                "factor_think": 1.0,
                "bonus_precision_factor": 1.0,
                "score_final": 0.0,
                "puerta_calidad_ok": False,
            }

        tg = metricas["tg_stats"]["mediana"]
        pp = metricas["pp_stats"]["mediana"]
        ttft = metricas["ttft_stats"]["mediana"]
        emb_stats = metricas.get("embedding_stats")

        if emb_stats and (objetivo.lower() == "embedding" or (tg <= 0.0 and pp <= 0.0)):
            emb_s = float(emb_stats.get("embeddings_por_s", 0.0))
            lat_ms = float(emb_stats.get("latencia_media_ms", 0.0))
            if emb_s <= 0.0:
                score_emb = 0.0
            else:
                comp_emb = emb_s * 1.2
                comp_lat = (1000.0 / max(5.0, lat_ms)) * 8.0 if lat_ms > 0 else 0.0
                factor_mem_emb = 1.0 - min(0.4, (memoria_mb / 8192.0) * 0.15)
                score_emb = round(max(0.01, (comp_emb * 0.65 + comp_lat * 0.35) * factor_mem_emb), 2)
            return {
                "objetivo": "embedding",
                "tg_aporte": round(emb_s, 2),
                "pp_aporte": 0.0,
                "ttft_aporte": round((1000.0 / max(5.0, lat_ms)) * 8.0 * 0.35, 2) if lat_ms > 0 else 0.0,
                "precision_pct": metricas.get("precision_pct", 100.0),
                "factor_memoria": round(1.0 - min(0.4, (memoria_mb / 8192.0) * 0.15), 4),
                "factor_ctx": 1.0,
                "factor_calidad": 1.0,
                "factor_ast": 1.0,
                "factor_think": 1.0,
                "bonus_precision_factor": 1.0,
                "score_final": score_emb,
                "puerta_calidad_ok": True,
            }

        if tg <= 0.0 and pp <= 0.0:
            return {
                "objetivo": objetivo,
                "tg_aporte": 0.0,
                "pp_aporte": 0.0,
                "ttft_aporte": 0.0,
                "precision_pct": metricas.get("precision_pct", 0.0),
                "factor_memoria": 1.0,
                "factor_ctx": 1.0,
                "factor_calidad": 0.0,
                "factor_ast": 1.0,
                "factor_think": 1.0,
                "bonus_precision_factor": 1.0,
                "score_final": 0.0,
                "puerta_calidad_ok": True,
            }

        pesos = cls.PESOS_OBJETIVOS.get(objetivo.lower(), cls.PESOS_OBJETIVOS["equilibrado"])
        componente_tg = tg
        componente_pp = pp * 0.1
        componente_ttft = (1000.0 / max(50.0, ttft)) * 20.0 if ttft > 0 else 0.0

        tg_aporte = componente_tg * pesos.get("peso_tg", 0.45)
        pp_aporte = componente_pp * pesos.get("peso_pp", 0.25)
        ttft_aporte = componente_ttft * pesos.get("peso_ttft", 0.25)

        factor_memoria = 1.0 - min(0.3, (memoria_mb / 32768.0) * pesos.get("penalizacion_mem", 0.05))
        if "bonus_ctx" in pesos:
            factor_ctx = ctx_size / 4096.0
        elif ctx_size >= 4096:
            factor_ctx = min(1.06, 1.0 + 0.03 * (min(ctx_size, 8192) / 4096.0))
        else:
            factor_ctx = 1.0

        precision_efectiva = float(metricas.get("precision_pct", metricas.get("calidad_media", 100.0)))
        factor_calidad = max(0.35, precision_efectiva / 100.0) * max(0.5, metricas.get("exito_ratio", 1.0))
        bonus_precision_factor = 1.0
        if "bonus_precision" in pesos:
            bonus_precision_factor = max(
                0.7,
                1.0 + ((precision_efectiva - 80.0) / 100.0) * pesos["bonus_precision"],
            )

        ratio_think = float(metricas.get("ratio_think_medio", 0.0))
        factor_think = max(0.5, 1.0 - (ratio_think - 0.50)) if ratio_think > 0.50 else 1.0

        factor_ast = 1.0
        comp_ast = metricas.get("comparativa_arbol")
        if comp_ast and "bonus_ast" in pesos:
            ahorro = float(comp_ast.get("ahorro_tokens_pct", 0.0)) / 100.0
            factor_ast = 1.0 + (ahorro * pesos["bonus_ast"])

        score_base = (
            (tg_aporte + pp_aporte + ttft_aporte)
            * factor_memoria
            * factor_ctx
            * factor_calidad
            * bonus_precision_factor
            * factor_ast
            * factor_think
        )

        return {
            "objetivo": objetivo,
            "tg_aporte": round(tg_aporte, 2),
            "pp_aporte": round(pp_aporte, 2),
            "ttft_aporte": round(ttft_aporte, 2),
            "precision_pct": round(precision_efectiva, 2),
            "factor_memoria": round(factor_memoria, 4),
            "factor_ctx": round(factor_ctx, 4),
            "factor_calidad": round(factor_calidad, 4),
            "factor_ast": round(factor_ast, 4),
            "factor_think": round(factor_think, 4),
            "bonus_precision_factor": round(bonus_precision_factor, 4),
            "score_final": round(max(0.01, score_base), 2),
            "puerta_calidad_ok": True,
        }

    @classmethod
    def calcular_score(
        cls,
        ejecuciones: list[dict[str, Any]],
        memoria_mb: float,
        ctx_size: int,
        objetivo: str = "equilibrado",
    ) -> float:
        """Calcula el score numérico normalizado según los pesos del objetivo."""
        desglose = cls.desglosar_score(ejecuciones, memoria_mb, ctx_size, objetivo=objetivo)
        return float(desglose["score_final"])

    @classmethod
    def comparar_significancia(
        cls,
        res_a: dict[str, Any],
        res_b: dict[str, Any],
    ) -> int:
        """Determina si la config A es significativamente mejor (1), peor (-1) o equivalente (0) a B usando IC 95%."""
        stats_a = cls.extraer_metricas_resumen(res_a.get("ejecuciones", []))["tg_stats"]
        stats_b = cls.extraer_metricas_resumen(res_b.get("ejecuciones", []))["tg_stats"]

        # Solapamiento de intervalos de confianza
        inf_a, sup_a = stats_a["ic_inf"], stats_a["ic_sup"]
        inf_b, sup_b = stats_b["ic_inf"], stats_b["ic_sup"]

        if inf_a > sup_b:
            return 1
        if inf_b > sup_a:
            return -1

        # En caso de solapamiento (empate estadístico en velocidad), desempata por menor memoria
        mem_a = res_a.get("metricas_memoria", {}).get("ram_pico_mb", 0) + res_a.get("metricas_memoria", {}).get("vram_pico_mb", 0)
        mem_b = res_b.get("metricas_memoria", {}).get("ram_pico_mb", 0) + res_b.get("metricas_memoria", {}).get("vram_pico_mb", 0)
        if mem_a < mem_b:
            return 1
        if mem_b < mem_a:
            return -1
        return 0

    @classmethod
    def calcular_frente_pareto(cls, lista_resultados: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Calcula el frente de Pareto multiobjetivo (maximizar velocidad TG, minimizar memoria)."""
        frente: list[dict[str, Any]] = []
        for candidato in lista_resultados:
            if candidato.get("estado") != "ok":
                continue
            dominado = False
            for otro in lista_resultados:
                if otro.get("estado") != "ok" or otro is candidato:
                    continue
                # Si 'otro' es estrictamente mejor o igual en velocidad y menor en memoria
                tg_cand = candidato.get("metricas", {}).get("tg_mediana", 0)
                tg_otro = otro.get("metricas", {}).get("tg_mediana", 0)
                mem_cand = candidato.get("mem_total_mb", 999999)
                mem_otro = otro.get("mem_total_mb", 999999)

                if (tg_otro >= tg_cand and mem_otro <= mem_cand) and (tg_otro > tg_cand or mem_otro < mem_cand):
                    dominado = True
                    break
            if not dominado:
                frente.append(candidato)
        return frente

    @classmethod
    def calcular_frente_pareto_generico(
        cls,
        items: list[dict[str, Any]],
        clave_x: str,
        clave_y: str,
        minimizar_x: bool = True,
        maximizar_y: bool = True,
    ) -> list[dict[str, Any]]:
        """Calcula un frente de Pareto genérico sobre dos métricas numéricas de cualquier lista de dicts."""
        frente: list[dict[str, Any]] = []
        validos = [it for it in items if it.get("estado", "ok") == "ok"]
        for cand in validos:
            x_c = float(cand.get(clave_x) or 0.0)
            y_c = float(cand.get(clave_y) or 0.0)
            dominado = False
            for otro in validos:
                if otro is cand:
                    continue
                x_o = float(otro.get(clave_x) or 0.0)
                y_o = float(otro.get(clave_y) or 0.0)
                mejor_o_igual_x = (x_o <= x_c) if minimizar_x else (x_o >= x_c)
                mejor_o_igual_y = (y_o >= y_c) if maximizar_y else (y_o <= y_c)
                estricto_x = (x_o < x_c) if minimizar_x else (x_o > x_c)
                estricto_y = (y_o > y_c) if maximizar_y else (y_o < y_c)
                if mejor_o_igual_x and mejor_o_igual_y and (estricto_x or estricto_y):
                    dominado = True
                    break
            if not dominado:
                frente.append(cand)
        return frente
