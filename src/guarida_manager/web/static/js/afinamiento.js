/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de Afinamiento (Fase 2): tarjetas generativas, embeddings y guia lateral. */
(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      state,
      CAM_CATEGORIAS_USO,
      ESP_TILES,
      api,
      buildEvalSummaryText,
      classifyGenerativeSpeed,
      classifyMetric5Tier,
      classifyPrecisionPct,
      classifyScoreGeneral,
      classifySecurityPct,
      classifyTtftMs,
      closeModelDetailInspector,
      compararDescarteModelo,
      computeMetricWinners,
      esc,
      formatTuningDateTime,
      getMetricWinnerState,
      loadCatalog,
      refreshStatus,
      renderCalibrationHistoryHtml,
      renderMetricTileHtml,
      renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml,
      setRightActivityVisible,
      showToast,
      startCalibrationPolling,
      syncRightActivityState,
      _tierRolGlobal,
    } = ctx;

  function openModelDetailInspector(modelId) {
    const m = (state.models || []).find((x) => x.id === modelId);
    const box = $("right-model-detail");
    if (!m || !box) return;

    state.selectedDetailModelId = m.id;
    document.querySelectorAll(".phase4-card[data-model-detail]").forEach((el) => {
      el.classList.toggle("phase4-card-selected", el.getAttribute("data-model-detail") === m.id);
    });

    const af = m.afinamiento || {};
    const desg = af.precision_desglose || {};
    const cam = m.cam_ficha || null;
    const scoreGen = af.score_general != null ? Number(af.score_general) : null;
    const prec = af.precision_pct != null ? Number(af.precision_pct) : null;
    const tokS = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
    const segPct = cam?.seguridad_fiabilidad?.seguridad_score_pct != null
      ? Number(cam.seguridad_fiabilidad.seguridad_score_pct)
      : null;

    const scoreTier = classifyScoreGeneral(scoreGen);
    const precTier = classifyPrecisionPct(prec);
    const speedTier = tokS != null ? classifyGenerativeSpeed(tokS) : null;
    const secTier = classifySecurityPct(segPct);
    const ttftTier = classifyTtftMs(ttftMs);

    const isEmbedding = m.categoria === "embedding" || desg.tipo === "embedding";
    let _mkWinBadge = () => "";
    let veredicto = isEmbedding
      ? "Ejecuta «Auto (2 en 1)» para obtener el barrido hardware óptimo y todas las métricas reales de recuperación RAG."
      : "Ejecuta «Auto (4 en 1)» para obtener todas las métricas reales de calidad, velocidad, CAM y 16 Especialidades.";
    if (isEmbedding) {
      if (desg.tipo === "embedding" && scoreGen != null) {
        if (scoreGen >= 80) {
          veredicto = "★ Motor RAG sobresaliente: excelente equilibrio entre precisión semántica (Top-1/Recall@3), código AST y velocidad de indexación.";
        } else if (scoreGen >= 60) {
          veredicto = "✓ Motor RAG sólido: válido para búsquedas en documentos y código. Compara su Idioma y Código AST frente al ganador.";
        } else {
          veredicto = "⚠ Rendimiento RAG moderado/bajo en las pruebas. Úsalo solo si priorizas mínimo consumo de RAM/disco.";
        }
      }
    } else if (scoreGen != null && tokS != null) {
      if (scoreGen < 50 && tokS >= 30) {
        veredicto = "⚡ Muy rápido pero con capacidad limitada: ideal para micro-tareas, clasificación o borradores rápidos; evita usarlo para código complejo o decisiones críticas.";
      } else if (scoreGen >= 75 && tokS >= 10) {
        veredicto = "★ Muy equilibrado: combina buena fiabilidad y escritura fluida. Recomendable para chat diario, documentos y programación.";
      } else if (scoreGen >= 65 && tokS < 10) {
        veredicto = "🧠 Alta calidad pero lento al escribir: úsalo cuando priorices respuestas precisas sobre la inmediatez.";
      } else if (scoreGen >= 55) {
        veredicto = "✓ Apto para uso general moderado. Revisa las barras de Código AST, JSON y Seguridad antes de asignarle tareas críticas.";
      } else {
        veredicto = "⚠ Rendimiento global bajo en pruebas. Recomendable solo para pruebas o tareas muy sencillas.";
      }
    }

    const items = [];
    const _mkTierCls = (val, type) => classifyMetric5Tier(val, type)?.cls || "";
    const _mkTierLbl = (val, type) => {
      const t = classifyMetric5Tier(val, type);
      return t ? `Valoración ${t.label}: ${t.explain}` : "";
    };

    if (isEmbedding) {
      const embsDisk = (state.models || []).filter((x) => x.en_disco && x.categoria === "embedding");
      const embWinners = computeMetricWinners(embsDisk, {
        score: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.score_general : null),
        top1: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.top1_pct : null),
        idioma: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.idioma_pct : null),
        codigo: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.codigo_pct : null),
        emb_s: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.emb_por_s : null),
      });
      const _mkEmbWinBadge = (key, val) => {
        const w = getMetricWinnerState(embWinners, key, val);
        if (!w.isWinner) return "";
        return w.isTie
          ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
          : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
      };
      const hasEmb = desg.tipo === "embedding";
      const embS = hasEmb && desg.emb_por_s ? Number(desg.emb_por_s) : null;
      items.push({
        title: "Score General RAG",
        val: hasEmb && scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--",
        cls: _mkTierCls(hasEmb ? scoreGen : null, "pct"),
        badge: (scoreTier && hasEmb ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + _mkEmbWinBadge("score", hasEmb ? scoreGen : null),
        explain: `${_mkTierLbl(hasEmb ? scoreGen : null, "pct")} Nota global del motor de embeddings combinando precisión de recuperación (Top-1, Recall@3, MRR), calidad semántica y velocidad.`.trim(),
      });
      items.push({
        title: "Recuperación Exacta (Top-1 / Recall@3 / MRR)",
        val: hasEmb && desg.top1_pct != null ? `${desg.top1_pct}% / ${desg.recall3_pct ?? "--"}% / ${desg.mrr_pct ?? "--"}%` : "--",
        cls: _mkTierCls(hasEmb ? desg.top1_pct : null, "pct"),
        badge: _mkEmbWinBadge("top1", hasEmb ? desg.top1_pct : null),
        explain: `${_mkTierLbl(hasEmb ? desg.top1_pct : null, "pct")} Top-1 mide si el primer fragmento recuperado es el correcto; Recall@3 si aparece entre los 3 primeros; MRR la posición media del acierto.`.trim(),
      });
      items.push({
        title: "Especialidad: Idioma y Código AST",
        val: hasEmb ? `Idioma ${desg.idioma_pct ?? "--"}% · Código ${desg.codigo_pct ?? "--"}%` : "--",
        cls: _mkTierCls(hasEmb ? desg.idioma_pct : null, "pct"),
        badge: _mkEmbWinBadge("idioma", hasEmb ? desg.idioma_pct : null) + _mkEmbWinBadge("codigo", hasEmb ? desg.codigo_pct : null),
        explain: "Indica el rendimiento específico recuperando documentos en tu idioma frente a fragmentos de código fuente y símbolos AST.",
      });
      items.push({
        title: "Velocidad de Indexación y Latencia",
        val: embS != null ? `${embS.toFixed(1)} frag/s${desg.dimensiones ? ` (${desg.dimensiones}d)` : ""}` : "Sin medir",
        cls: _mkTierCls(embS, "emb_s"),
        badge: _mkEmbWinBadge("emb_s", embS),
        explain: `${_mkTierLbl(embS, "emb_s")} Fragmentos indexados por segundo al añadir carpetas o documentos.${desg.latencia_p95_ms ? ` Latencia P95: ${desg.latencia_p95_ms} ms.` : ""}`.trim(),
      });
      if (hasEmb && desg.ndcg5_pct != null) {
        items.push({
          title: "Calidad Avanzada (nDCG@5 / Recall@5 / Robustez)",
          val: `${desg.ndcg5_pct}% / ${desg.recall5_pct ?? "--"}% / ${desg.robustez_pct ?? "--"}%`,
          cls: _mkTierCls(desg.ndcg5_pct, "pct"),
          badge: "",
          explain: "nDCG@5 evalúa el orden de relevancia en los 5 primeros resultados; Robustez mide estabilidad ante consultas ambiguas o con ruido.",
        });
      }
    } else {
      const localesGen = (state.models || []).filter((x) => x.en_disco && x.categoria !== "embedding");
      const genWinners = computeMetricWinners(localesGen, {
        score: (x) => x.afinamiento?.score_general,
        prec: (x) => x.afinamiento?.precision_pct,
        tok_s: (x) => (x.afinamiento?.tok_s_medido && Number(x.afinamiento.tok_s_medido) > 0 ? Number(x.afinamiento.tok_s_medido) : null),
        seg: (x) => x.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct,
      });

      _mkWinBadge = (key, val) => {
        const w = getMetricWinnerState(genWinners, key, val);
        if (!w.isWinner) return "";
        return w.isTie
          ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
          : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
      };

      items.push({
        title: "Score General (Nota Global)",
        val: scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--",
        cls: _mkTierCls(scoreGen, "pct"),
        badge: (scoreTier ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + _mkWinBadge("score", scoreGen),
        explain: `${_mkTierLbl(scoreGen, "pct")} Qué es: media ponderada de calidad de respuestas, precisión técnica, eficiencia y rendimiento. Cómo afecta: es el indicador principal para elegir modelo; un modelo muy rápido con Score bajo cometerá más errores.`.trim(),
      });
      items.push({
        title: "Precisión y Desglose Técnico",
        val: prec != null ? `${prec.toFixed(1)}%` : "--",
        cls: _mkTierCls(prec, "pct"),
        badge: (precTier ? `<span class="param-chip ${precTier.cls}">${esc(precTier.label)}</span>` : "") + _mkWinBadge("prec", prec),
        explain: `${_mkTierLbl(prec, "pct")} Desglose: JSON (${desg.json_pct ?? "--"}%), Código AST (${desg.codigo_pct ?? desg.clinico_pct ?? "--"}%), Fidelidad a datos (${desg.factual_pct ?? "--"}%), Instrucciones (${desg.instrucciones_pct ?? "--"}%) y Herramientas (${desg.herramientas_pct ?? "--"}%). Si Código o Tools es bajo (p. ej. 0%), no lo elijas para programar ni para agentes.`.trim(),
      });
      items.push({
        title: "Velocidad Generativa (t/s)",
        val: tokS != null ? `${tokS.toFixed(1)} tok/s (~${(tokS * 0.75).toFixed(1)} pal/s)` : "Sin medir",
        cls: _mkTierCls(tokS, "tok_s"),
        badge: (speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : "") + _mkWinBadge("tok_s", tokS),
        explain: `${_mkTierLbl(tokS, "tok_s")} ${speedTier ? speedTier.desc : ""} Marca la comodidad de lectura, pero nunca debe sustituir al Score General.`.trim(),
      });
      items.push({
        title: "TTFT P95 (Espera inicial)",
        val: ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s (${ttftMs} ms)` : "--",
        cls: ttftMs != null ? (ttftMs <= 1500 ? "metric-tier-very-good" : ttftMs <= 3000 ? "metric-tier-good" : ttftMs <= 5000 ? "metric-tier-acceptable" : ttftMs <= 8000 ? "metric-tier-bad" : "metric-tier-unacceptable") : "",
        badge: ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}</span>` : "",
        explain: "Qué es: tiempo desde que envías tu mensaje hasta que aparece la primera palabra. Cómo afecta: si supera 4-5s notarás una pausa inicial al enviar contexto o documentos largos.",
      });
    }
    const cfgGanadora = {
      hardware: m.afinamiento
        ? {
            n_gpu_layers: af.n_gpu_layers,
            ctx_size: af.ctx_size,
            kv_cache_tipo: af.kv_cache_tipo,
            batch_size: af.batch_size,
            ubatch_size: af.ubatch_size,
            flash_attn: af.flash_attn,
            threads: af.threads,
            tok_s_medido: af.tok_s_medido,
          }
        : null,
      cam: cam
        ? {
            punto_dulce: cam.limites_detectados?.punto_dulce,
            mejor_sampling: cam.mejor_sampling,
            prompt_precision: cam.perfiles_descubiertos?.precision?.prompt_nombre,
            estrategia_ganadora: cam.estrategias_razonamiento?.estrategia_ganadora,
          }
        : null,
    };
    const winnerConfigHtml = renderWinnerConfigSummaryHtml(cfgGanadora);

    let tempCategoriesHtml = "";
    if (cam && cam.perfiles_descubiertos) {
      const perf = cam.perfiles_descubiertos || {};
      const lim = cam.limites_detectados || {};
      const curva = Array.isArray(cam.curva_temperatura) ? cam.curva_temperatura : [];
      const catRows = CAM_CATEGORIAS_USO.map((cat) => {
        const p = perf[cat.key];
        if (!p) return "";
        const tVal = p.temperature != null ? Number(p.temperature).toFixed(2) : "--";
        const paraQue = p.para_que || cat.para_que;
        const promptTxt = p.prompt_nombre ? `Prompt: ${p.prompt_nombre}` : "";
        const sampTxt = p.sampling ? `Sampling: ${p.sampling}` : "";
        const metaTxt = [promptTxt, sampTxt].filter(Boolean).join(" · ");
        return `
          <div class="temp-cat-row">
            <div class="temp-cat-row-head">
              <strong>${esc(p.nombre || cat.nombre)}</strong>
              <span class="badge badge-indigo">T = ${esc(tVal)}</span>
            </div>
            <div class="muted-text">${esc(paraQue)}</div>
            ${metaTxt ? `<div class="muted-text" style="font-size:10.5px;">${esc(metaTxt)}</div>` : ""}
          </div>
        `;
      })
        .filter(Boolean)
        .join("");

      const curvaHtml = curva.length
        ? `<details class="tuning-extra-details" style="margin-top:6px;">
             <summary>Curva de temperaturas analizadas (${curva.length} puntos)</summary>
             <div class="hist-run-events" style="margin-top:4px;">
               ${curva
                 .map(
                   (pt) =>
                     `<div>T=${Number(pt.temperature).toFixed(1)} → Precisión ${Number(pt.precision_pct ?? 0).toFixed(0)}% · Creat. útil ${Number(pt.creatividad_util_pct ?? 0).toFixed(0)}% · Coherencia ${Number(pt.coherencia_pct ?? 0).toFixed(0)}%</div>`
                 )
                 .join("")}
             </div>
           </details>`
        : "";

      tempCategoriesHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Mejores Temperaturas por Categoría de Uso</strong>
            <span><span class="badge badge-cyan">Punto dulce T=${lim.punto_dulce ?? "--"}</span></span>
          </div>
          <div class="model-detail-explain">
            Se analizan todas las temperaturas (${curva.length ? `${curva.length} puntos` : "escala completa"}) y se asigna la óptima según para qué uses el modelo.
            ${lim.limite_fiabilidad != null ? ` Fiabilidad &lt;70% desde T=${lim.limite_fiabilidad}.` : ""}
            ${lim.limite_coherencia != null ? ` Coherencia &lt;60% desde T=${lim.limite_coherencia}.` : ""}
          </div>
          <div class="temp-cat-list">${catRows}</div>
          ${curvaHtml}
        </div>
      `;
    }

    const histModelHtml = renderCalibrationHistoryHtml(m.afinamiento_historial || [], false);

    items.push({
      title: "Configuración Hardware (ngl · ctx · KV · batch)",
      val: `ngl=${af.n_gpu_layers ?? "--"} · ctx=${af.ctx_size ?? "--"} · KV=${esc(af.kv_cache_tipo || "--")}`,
      badge: "",
      explain: `Qué es: ngl son capas en GPU (0 = solo CPU), ctx la memoria máxima de conversación, KV el formato de caché, batch=${af.batch_size ?? "--"}${af.ubatch_size ? `, ubatch=${af.ubatch_size}` : ""}${af.flash_attn != null ? `, FlashAttention=${af.flash_attn ? "ON" : "OFF"}` : ""}${af.threads ? `, threads=${af.threads}` : ""}.`,
    });
    if (cam) {
      items.push({
        title: "Calibración CAM, Razonamiento y Seguridad",
        val: `Hold-out: ${cam.validacion_holdout?.holdout_score_pct ?? "--"}% · Contexto: ${cam.contexto_memoria?.contexto_score_pct ?? "--"}% · Seg.: ${segPct ?? "--"}%`,
        cls: _mkTierCls(segPct, "pct"),
        badge: (secTier ? `<span class="param-chip ${secTier.cls}">${esc(secTier.label)}</span>` : "") + _mkWinBadge("seg", segPct),
        explain: `${_mkTierLbl(segPct, "pct")} Sampling ganador: ${cam.mejor_sampling?.nombre || "--"} (top_p=${cam.mejor_sampling?.top_p ?? "--"}, min_p=${cam.mejor_sampling?.min_p ?? "--"}, repeat_penalty=${cam.mejor_sampling?.repeat_penalty ?? "--"}). Estrategia de razonamiento ganadora: ${cam.estrategias_razonamiento?.estrategia_ganadora || "--"}.`.trim(),
      });
    }

    const pil = m.pilares_globales || {};
    let pilaresHtml = "";
    let rolesGuideHtml = "";
    let descartePanelHtml = "";

    if (!isEmbedding) {
      const { misRoles, superadoEn, dominadoPor, motivoSugerido } = compararDescarteModelo(m, state.models);
      const fuertes = misRoles.filter((r) => r.score != null && r.score >= 80).map((r) => r.nombre);
      const debiles = misRoles.filter((r) => r.score != null && r.score < 60).map((r) => r.nombre);
      const pFiab = pil.fiabilidad_obediencia;
      const pEstr = pil.estructura_decision;
      const pViab = pil.viabilidad_operativa;
      if (pFiab != null || pEstr != null || pViab != null) {
        pilaresHtml = `
          <div class="model-detail-item">
            <div class="model-detail-item-head">
              <strong>3 Pilares Globales (Score General)</strong>
              <span class="badge badge-indigo">${pil.score_3pilares != null ? `${Number(pil.score_3pilares).toFixed(1)}/100` : "--"}</span>
            </div>
            <div class="model-detail-explain">
              <strong>Fiabilidad y obediencia:</strong> ${pFiab != null ? `${pFiab}%` : "--"} (no inventa, cita, obedece y se abstiene) ·
              <strong>Estructura y decisión:</strong> ${pEstr != null ? `${pEstr}%` : "--"} (JSON, orquestación, validación y tools) ·
              <strong>Viabilidad operativa:</strong> ${pViab != null ? `${pViab}%` : "--"} (velocidad y espera real).
            </div>
          </div>`;
      }
      rolesGuideHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Guía de Roles (¿Para qué usar este modelo?)</strong>
          </div>
          <div class="model-detail-explain" style="margin-bottom:6px;">
            ${fuertes.length ? `<strong>Destaca en:</strong> ${esc(fuertes.join(", "))}. ` : ""}
            ${debiles.length ? `<strong>Flojea en:</strong> ${esc(debiles.join(", "))}.` : (!fuertes.length ? "Evalúa las 16 Especialidades para obtener el diagnóstico por rol." : "")}
          </div>
          ${misRoles
            .map((r) => {
              const t = _tierRolGlobal(r.score);
              return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;">
                <div><strong>${esc(r.nombre)}</strong><div class="muted-text" style="font-size:10.5px;">${esc(r.metricas)}</div></div>
                <span class="badge ${t.cls}">${r.score != null ? `${r.score}% · ` : ""}${esc(t.txt)}</span>
              </div>`;
            })
            .join("")}
        </div>`;
      descartePanelHtml = `
        <div class="model-detail-item">
          <div class="model-detail-item-head">
            <strong>Comparativa y Descarte</strong>
            <span class="badge ${dominadoPor && superadoEn.length >= 4 ? "badge-amber" : "badge-muted"}">${dominadoPor && superadoEn.length >= 4 ? "Candidato a descarte" : "Conservar / Revisar"}</span>
          </div>
          <div class="model-detail-explain" style="margin-bottom:6px;">
            ${superadoEn.length ? `<strong>Superado en:</strong><br/>${superadoEn.map((s) => `• ${esc(s)}`).join("<br/>")}` : "Ningún otro modelo en disco lo supera claramente en los roles medidos."}
          </div>
          ${m.en_disco ? `<button id="btn-discard-model-from-detail" class="btn btn-outline btn-xs" type="button" style="color:var(--accent-rose);border-color:var(--accent-rose);" data-model="${esc(m.id)}" data-motivo="${esc(motivoSugerido)}">Descartar y archivar modelo</button>` : ""}
        </div>`;
    }

    box.innerHTML = `
      <div class="model-detail-head">
        <div>
          <strong>${esc(m.id)}</strong>
          <div class="muted-text">${Number(m.tamano_gb).toFixed(2)} GB · ${esc(m.categoria || "general")} · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
        </div>
        <button id="btn-close-model-detail" class="btn btn-ghost btn-xs" type="button" title="Cerrar detalle">&times;</button>
      </div>
      <div class="model-detail-verdict">${esc(veredicto)}</div>
      ${pilaresHtml}
      ${rolesGuideHtml}
      ${descartePanelHtml}
      ${winnerConfigHtml}
      ${tempCategoriesHtml}
      ${items
        .map(
          (it) => `
          <div class="model-detail-item ${esc(it.cls || "")}">
            <div class="model-detail-item-head">
              <strong>${esc(it.title)}</strong>
              <span>${it.badge} <strong>${esc(it.val)}</strong></span>
            </div>
            <div class="model-detail-explain">${esc(it.explain)}</div>
          </div>`
        )
        .join("")}
      ${m.categoria !== "embedding" ? `<div id="model-detail-specialties" class="model-detail-item"><div class="model-detail-item-head"><strong>16 Especialidades (Radar SQLite)</strong><span class="muted-text">${m.especialidades_resumen ? `${Number(m.especialidades_resumen.score_global).toFixed(1)}% (${m.especialidades_resumen.especialidades_evaluadas}/16)` : "Sin evaluar"}</span></div><div class="model-detail-explain" id="model-detail-specialties-body">${m.especialidades_resumen ? "Cargando desglose de las 16 especialidades..." : "Pulsa «16 Especialidades» en la tarjeta para evaluar este modelo."}</div></div>` : ""}
      ${histModelHtml}
      ${renderTuningExtraGuideHtml()}
    `;
    box.classList.remove("hidden");
    $("btn-close-model-detail")?.addEventListener("click", closeModelDetailInspector);
    $("btn-discard-model-from-detail")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      const mid = btn.getAttribute("data-model");
      const mot = btn.getAttribute("data-motivo") || "Descartado desde guía de modelo";
      if (!mid) return;
      btn.disabled = true;
      try {
        await api("/api/models/archive", {
          method: "POST",
          body: JSON.stringify({ modelo_id: mid, motivo: mot }),
        });
        showToast(`Modelo '${mid}' descartado y archivado.`, "ok");
        closeModelDetailInspector();
        await Promise.all([loadCatalog(), refreshStatus()]);
      } catch (err) {
        showToast(err.message || "No se pudo descartar el modelo", "err");
        btn.disabled = false;
      }
    });
    if (m.categoria !== "embedding") {
      api(`/api/metrics/specialties/profile?modelo_id=${encodeURIComponent(m.id)}`)
        .then((perfil) => {
          const cont = $("model-detail-specialties-body");
          if (!cont || state.selectedDetailModelId !== m.id) return;
          const radar = perfil?.radar || {};
          const entradas = Object.values(radar);
          if (!entradas.length) {
            cont.textContent = "Aún no hay resultados guardados para este modelo. Pulsa «16 Especialidades» para evaluarlo.";
            return;
          }
          const filas = entradas
            .sort((a, b) => Number(b.score || 0) - Number(a.score || 0))
            .map(
              (r) => `<div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;">
                <span><strong>${esc(r.especialidad)}</strong> <span class="muted-text">(${esc(r.bloque)})</span></span>
                <span><strong>${Number(r.score).toFixed(0)}%</strong> · fiab ${Number(r.fiabilidad).toFixed(0)}% · ${Number(r.latencia_s).toFixed(2)}s</span>
              </div>`
            )
            .join("");
          cont.innerHTML = `<div style="margin-bottom:4px;"><strong>Global: ${Number(perfil.score_global || 0).toFixed(1)}%</strong> (${perfil.especialidades_evaluadas}/${perfil.especialidades_totales})</div>${filas}`;
        })
        .catch(() => {});
    }
    setRightActivityVisible(true, true);
    syncRightActivityState();
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderPhase4TestsGrid() {
    const grid = $("phase4-models-grid");
    if (!grid) return;
    const locales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding");
    if (!locales.length) {
      grid.innerHTML = `<div class="card analytics-card"><p class="muted-text">No hay modelos generativos en disco. Vuelve a la Fase 1 para descargar uno.</p></div>`;
      return;
    }

    // ESP_TILES reutilizado desde /js/lib/roles_guia.js

    const winnerSelectors = {
      json: (x) => x.afinamiento?.precision_desglose?.json_pct,
      code: (x) => {
        const d = x.afinamiento?.precision_desglose || {};
        return x.categoria === "clinico" || (d.clinico_pct != null && d.codigo_pct == null) ? d.clinico_pct : d.codigo_pct;
      },
      factual: (x) => x.afinamiento?.precision_desglose?.factual_pct,
      prec: (x) => x.afinamiento?.precision_pct,
      score: (x) => x.afinamiento?.score_general,
      esp: (x) => x.especialidades_resumen?.score_global,
      tok_s: (x) => (x.afinamiento?.tok_s_medido && Number(x.afinamiento.tok_s_medido) > 0 ? Number(x.afinamiento.tok_s_medido) : null),
    };
    for (const [espId] of ESP_TILES) {
      winnerSelectors[`esp_${espId}`] = (x) => x.especialidades_resumen?.especialidades_scores?.[espId];
    }
    const genWinners = computeMetricWinners(locales, winnerSelectors);

    grid.innerHTML = locales
      .map((m) => {
        try {
        const af = m.afinamiento || {};
        const job = state.calibrationJobs[m.id];
        const testing = job && job.estado === "probando";
        const queued = job && job.estado === "en_cola";
        const errMsg = job && job.estado === "error" ? job.error : null;
        const prec = af.precision_pct;
        const scoreGen = af.score_general;
        const desg = af.precision_desglose || {};
        const hasLlama = Boolean(af.tok_s_medido && Number(af.tok_s_medido) > 0);
        const hasTests = prec != null;
        const hasCam = Boolean(m.cam_ficha);
        const allThreeDone = hasLlama && hasTests && hasCam;
        const nothingDone = !hasLlama && !hasTests && !hasCam;
        const cardStatusCls = allThreeDone
          ? "phase4-card-complete"
          : nothingDone
            ? "phase4-card-untouched"
            : "";
        const speedTier = hasLlama ? classifyGenerativeSpeed(af.tok_s_medido) : null;
        const scoreTier = classifyScoreGeneral(scoreGen);
        const precTier = classifyPrecisionPct(prec);
        const segPct = m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct;
        const secTier = classifySecurityPct(segPct);
        const ttftTier = classifyTtftMs(desg.ttft_p95_ms);
        const selectedCls = state.selectedDetailModelId === m.id ? "phase4-card-selected" : "";

        const heroScoreHtml = scoreGen != null && scoreTier
          ? `<div class="phase4-hero-score">
               <div class="phase4-hero-score-top">
                 <span class="phase4-hero-score-val">Score: ${Number(scoreGen).toFixed(1)}/100</span>
                 <span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>
               </div>
               <div class="phase4-score-track"><div class="phase4-score-fill" style="width:${Math.min(100, Math.max(3, Number(scoreGen)))}%;background:${scoreTier.color};"></div></div>
             </div>`
          : `<div class="phase4-hero-score"><div class="phase4-hero-score-top"><span class="muted-text">Score General: --/100</span><span class="badge badge-muted">Sin evaluar</span></div></div>`;

        const ttftMsVal = desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
        const ttftFmt = ttftMsVal != null
          ? (ttftMsVal >= 1000 ? `${(ttftMsVal / 1000).toFixed(1)} s` : `${Math.round(ttftMsVal)} ms`)
          : "";
        const tokSVal = hasLlama ? Number(af.tok_s_medido) : null;
        const velMediaPillTxt = tokSVal != null ? `Vel. Media ${tokSVal.toFixed(1)} tok/s` : "";
        const speedChipCls = speedTier ? speedTier.cls : "badge-muted";
        const paramPillsHtml = (secTier || ttftTier || tokSVal != null)
          ? `<div class="phase4-param-pills">
               ${secTier ? `<span class="param-chip ${secTier.cls}">Seguridad ${Number(segPct).toFixed(0)}%</span>` : ""}
               ${ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}${ttftFmt ? ` (${ttftFmt})` : ""}</span>` : ""}
               ${tokSVal != null ? `<span class="param-chip ${speedChipCls}">${esc(velMediaPillTxt)}</span>` : ""}
             </div>`
          : "";

        const precBadge = testing
          ? `<span class="badge badge-indigo">Probando ${job.paso}/${job.total_pasos}</span>`
          : queued
            ? `<span class="badge badge-cyan">En cola</span>`
            : errMsg
              ? `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>`
              : prec == null
                ? `<span class="badge badge-muted">Sin tests</span>`
                : "";
        const liveProgress = testing
          ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(8, job.pct || 0))}%"></div></div>
             <div class="muted-text">${esc(job.paso_texto || "Ejecutando tests...")}</div>`
          : errMsg
            ? `<div class="muted-text" style="color:#fda4af;">${esc(errMsg)}</div>`
            : "";
        const isClinico = m.categoria === "clinico" || (desg.clinico_pct != null && desg.codigo_pct == null);
        const codeLabel = isClinico ? "Razonamiento clínico" : "Código AST";
        const codeVal = isClinico ? desg.clinico_pct : desg.codigo_pct;

        const evalSummaryTxt = buildEvalSummaryText([
          { label: "Formato JSON", val: desg.json_pct, tier: classifyMetric5Tier(desg.json_pct, "pct"), win: getMetricWinnerState(genWinners, "json", desg.json_pct) },
          { label: codeLabel, val: codeVal, tier: classifyMetric5Tier(codeVal, "pct"), win: getMetricWinnerState(genWinners, "code", codeVal) },
          { label: "Fidelidad datos", val: desg.factual_pct, tier: classifyMetric5Tier(desg.factual_pct, "pct"), win: getMetricWinnerState(genWinners, "factual", desg.factual_pct) },
          { label: "Score General", val: scoreGen, tier: classifyMetric5Tier(scoreGen, "pct"), win: getMetricWinnerState(genWinners, "score", scoreGen) },
          { label: "Velocidad", val: tokSVal, tier: classifyMetric5Tier(tokSVal, "tok_s"), win: getMetricWinnerState(genWinners, "tok_s", tokSVal) },
        ]);

        const espRes = m.especialidades_resumen;
        const espScore = espRes && espRes.score_global != null ? Number(espRes.score_global) : null;
        const espScores = espRes?.especialidades_scores || {};
        const espTokS = espRes?.especialidades_tok_s || {};
        const espTemps = espRes?.especialidades_temps || {};
        const espTilesHtml = ESP_TILES.map(([espId, espLabel]) => {
          const val = espScores[espId] != null ? Number(espScores[espId]) : null;
          const tps = espTokS[espId] != null ? Number(espTokS[espId]) : null;
          const temp = espTemps[espId] != null ? Number(espTemps[espId]) : null;
          const partes = [];
          if (val != null) partes.push(`${Math.round(val)}%`);
          if (tps != null) partes.push(`${tps.toFixed(1)} t/s`);
          if (temp != null) partes.push(`T=${temp.toFixed(1)}`);
          return renderMetricTileHtml(espLabel, val, partes.length ? partes.join(" · ") : "--", "pct", genWinners, `esp_${espId}`);
        }).join("");
        const porCat = desg.por_categoria || {};
        const camPerf = m.cam_ficha?.perfiles_descubiertos || {};
        const _fmtCatVal = (val, catKey, dec = 1) => {
          if (val == null) return "--";
          const st = porCat[catKey];
          const partes = [`${dec === 0 ? Math.round(Number(val)) : Number(val).toFixed(dec)}%`];
          if (st?.tok_s_p50 != null) partes.push(`${Number(st.tok_s_p50).toFixed(1)} t/s`);
          const camKey = catKey === "codigo" ? "codigo_refactor" : "precision";
          const tVal = camPerf[camKey]?.temperature;
          if (tVal != null) partes.push(`T=${Number(tVal).toFixed(1)}`);
          return partes.join(" · ");
        };
        return `
          <div class="card phase4-card ${cardStatusCls} ${selectedCls}" data-model-detail="${esc(m.id)}">
            <div class="row-between" style="align-items:flex-start;">
              <div>
                <strong style="font-size:14.5px;">${esc(m.id)}</strong>
                <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(1)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
              </div>
              ${precBadge}
            </div>
            ${heroScoreHtml}
            ${paramPillsHtml}
            ${liveProgress}
            <div class="phase4-scores">
              ${renderMetricTileHtml("Precisión", prec, prec != null ? `${Number(prec).toFixed(1)}%` : "--", "pct", genWinners, "prec")}
              ${renderMetricTileHtml("Formato JSON", desg.json_pct, _fmtCatVal(desg.json_pct, "json", 0), "pct", genWinners, "json")}
              ${renderMetricTileHtml(codeLabel, codeVal, _fmtCatVal(codeVal, isClinico ? "clinico" : "codigo", 1), "pct", genWinners, "code")}
              ${renderMetricTileHtml("Fidelidad", desg.factual_pct, _fmtCatVal(desg.factual_pct, "factual", 0), "pct", genWinners, "factual")}
            </div>
            <div class="phase4-scores" style="margin-top:4px;">
              ${espTilesHtml}
            </div>
            <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:6px;">
              <button type="button" class="btn btn-primary btn-sm btn-phase4-auto" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Precisión -> 3) Calibrar CAM -> 4) 16 Especialidades">
                ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (4 en 1)"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
                ${prec != null ? "Repetir Tests" : "Tests Precisión"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-cam" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Calibración Adaptativa CAM: descubre temperatura, sampling, prompt P0-P4, límites y perfiles">
                Calibrar CAM
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-specialties" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Evalúa las 16 especialidades (orquestador, validador, obediencia AGENTS.md, RAG, internet, mucho contexto, resúmenes, triage rápido...) y guarda todo en SQLite">
                ${espRes ? "Repetir 16 Esp." : "16 Especialidades"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
                Barrido llama.cpp
              </button>
            </div>
            <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-open-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
          </div>
        `;
        } catch (errCard) {
          console.error("Error renderizando tarjeta de modelo:", m?.id, errCard);
          return `<div class="card phase4-card"><strong>${esc(m?.id || "modelo")}</strong><div class="muted-text" style="color:var(--accent-rose);">Error visual aislado: ${esc(errCard?.message || errCard)}</div></div>`;
        }
      })
      .join("");

    grid.querySelectorAll(".btn-phase4-open-detail").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".phase4-card[data-model-detail]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("button")) return;
        const mid = card.getAttribute("data-model-detail");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-auto").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando Auto 4-en-1 para '${mid}' (Barrido -> Tests -> CAM -> 16 Especialidades)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const modoEval = $("phase4-eval-profile")?.value || "auto";
          await api("/api/models/auto-calibrate", {
            method: "POST",
            body: JSON.stringify({
              modelo_id: mid,
              perfil: "rapido",
              nivel,
              modo_evaluacion: modoEval,
              modo_cam: "rapido",
              async: true,
            }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-cam").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando calibración adaptativa CAM para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          await api("/api/models/calibrate-cam", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, modo: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-specialties").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando test de 16 Especialidades para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const capa = nivel === "deep" ? "profunda" : "rapida";
          const temperaturas = (nivel === "standard" || nivel === "deep") ? [0.0, 0.1, 0.25, 0.4] : [0.1];
          await api("/api/models/evaluate-specialties", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, capa, temperaturas, async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-sweep").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando barrido real llama.cpp para '${mid}' (progreso en columna derecha)...`, "info");
        try {
          setRightActivityVisible(true, false);
          await api("/api/models/sweep", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, perfil: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-calibrate").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando tests de '${mid}'...`, "info");
        try {
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          const modoEval = $("phase4-eval-profile")?.value || "auto";
          await api("/api/models/calibrate-precision", {
            method: "POST",
            body: JSON.stringify({ modelos: [mid], async: true, nivel, modo_evaluacion: modoEval }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

  function renderPhase4EmbeddingsGrid() {
    const grid = $("phase4-embeddings-grid");
    const winBox = $("phase4-emb-winner");
    if (!grid) return;

    const embs = state.models.filter((m) => m.en_disco && m.categoria === "embedding");
    const winners = state.embWinners || {};
    const globalWinId = winners.global?.modelo_id || null;
    const langWinId = winners.idioma?.modelo_id || null;
    const codeWinId = winners.codigo?.modelo_id || null;

    if (winBox) {
      if (winners.global) {
        const g = winners.global;
        const l = winners.idioma;
        const c = winners.codigo;
        const porMetrica = winners.por_metrica || {};
        const conservarMap = winners.conservar_ids || {};
        const conservarList = Object.values(conservarMap);

        const matrixRowsHtml = Object.entries(porMetrica)
          .map(([, row]) => {
            const mq = row.mejor_calidad || {};
            const rf = row.rapido_bueno || {};
            const fmtVal = (v) => (row.label === "Margen coseno" ? Number(v || 0).toFixed(3) : `${Number(v || 0).toFixed(1)}%`);
            return `
              <tr>
                <td><strong>${esc(row.label)}</strong></td>
                <td><code>${esc(mq.modelo_id || "--")}</code> <span class="muted-text">(${fmtVal(mq.valor)} · ${Number(mq.emb_por_s || 0).toFixed(1)} frag/s)</span></td>
                <td><code>${esc(rf.modelo_id || "--")}</code> <span class="muted-text">(${fmtVal(rf.valor)} · Agil. ${Number(rf.agilidad_pct || 0).toFixed(0)} · Mix ${Number(rf.score_rapido_bueno || 0).toFixed(1)})</span></td>
              </tr>
            `;
          })
          .join("");

        const conservarSummaryHtml = conservarList.length
          ? `<div style="margin-top:8px;font-size:12px;">
               <strong>Conjunto X-Motor RAG recomendado a conservar (${conservarList.length}):</strong>
               ${conservarList
                 .map((item) => {
                   const tags = [];
                   if (item.calidad_wins?.length) tags.push(`★ Calidad: ${item.calidad_wins.join(", ")}`);
                   if (item.rapido_wins?.length) tags.push(`⚡ Rápido+Bueno: ${item.rapido_wins.join(", ")}`);
                   return `<span class="badge badge-emerald" style="margin:2px 4px 2px 0;" title="${esc(tags.join(" | "))}">${esc(item.modelo_id)}</span>`;
                 })
                 .join("")}
             </div>`
          : "";

        winBox.innerHTML =
          `<div><strong>★ Ganador global RAG:</strong> <code>${esc(g.modelo_id)}</code> (Precisión ${Number(g.precision_pct || 0).toFixed(1)}% · Score ${Number(g.score_general || 0).toFixed(1)}/100 · Agil. ${Number(g.agilidad_pct || 0).toFixed(0)})` +
          (l ? ` · <strong>Mejor Idioma:</strong> <code>${esc(l.modelo_id)}</code> (${Number(l.idioma_pct || 0).toFixed(0)}%)` : "") +
          (c ? ` · <strong>Mejor Código/AST:</strong> <code>${esc(c.modelo_id)}</code> (${Number(c.codigo_pct || 0).toFixed(0)}%)` : "") +
          `</div>` +
          conservarSummaryHtml +
          (matrixRowsHtml
            ? `<details style="margin-top:8px;">
                 <summary style="cursor:pointer;font-size:12px;font-weight:600;">Ver Matriz 9×2 (Mejor Calidad Pura vs. Mejor Rápido y Bueno por cada métrica)</summary>
                 <div class="table-wrap" style="margin-top:8px;">
                   <table class="catalog-table" style="font-size:11.5px;">
                     <thead><tr><th>Métrica</th><th>★ Mejor Calidad Pura</th><th>⚡ Mejor Rápido y Bueno (Calidad + Velocidad/Latencia/Tamaño)</th></tr></thead>
                     <tbody>${matrixRowsHtml}</tbody>
                   </table>
                 </div>
               </details>`
            : "");
        winBox.classList.remove("hidden");
      } else {
        winBox.classList.add("hidden");
        winBox.innerHTML = "";
      }
    }

    if (!embs.length) {
      grid.innerHTML = `<div class="muted-text">No hay motores de embeddings en disco. Descárgalos en la Fase 1 para probarlos.</div>`;
      return;
    }

    const embWinners = computeMetricWinners(embs, {
      top1: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.top1_pct : null),
      recall3: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.recall3_pct : null),
      mrr: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.mrr_pct : null),
      score: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.score_general : null),
      idioma: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.idioma_pct : null),
      codigo: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.codigo_pct : null),
      emb_s: (x) => (x.afinamiento?.precision_desglose?.tipo === "embedding" ? x.afinamiento.precision_desglose.emb_por_s : null),
    });

    grid.innerHTML = embs
      .map((m) => {
        const af = m.afinamiento || {};
        const desg = af.precision_desglose || {};
        const job = state.calibrationJobs[m.id];
        const testing = job && job.estado === "probando";
        const queued = job && job.estado === "en_cola";
        const errMsg = job && job.estado === "error" ? job.error : null;
        const hasScores = desg.tipo === "embedding";
        const scoreGen = af.score_general;
        const isGlobal = globalWinId && m.id === globalWinId;
        const isLang = langWinId && m.id === langWinId && !isGlobal;
        const isCode = codeWinId && m.id === codeWinId && !isGlobal;
        const winsLang = langWinId && m.id === langWinId;
        const winsCode = codeWinId && m.id === codeWinId;

        const consEntry = (winners.conservar_ids || {})[m.id] || null;
        const badgesList = [];
        if (isGlobal) badgesList.push(`<span class="badge badge-emerald">★ Ganador RAG</span>`);
        if (isLang) badgesList.push(`<span class="badge badge-cyan">Mejor Idioma</span>`);
        if (isCode) badgesList.push(`<span class="badge badge-indigo">Mejor Código</span>`);
        if (consEntry?.rapido_wins?.length) {
          badgesList.push(`<span class="badge badge-emerald" title="Rápido y bueno en: ${esc(consEntry.rapido_wins.join(", "))}">⚡ Rápido+Bueno (${consEntry.rapido_wins.length})</span>`);
        }
        if (consEntry?.calidad_wins?.length && !isGlobal) {
          badgesList.push(`<span class="badge badge-indigo" title="Mejor calidad pura en: ${esc(consEntry.calidad_wins.join(", "))}">★ Calidad (${consEntry.calidad_wins.length})</span>`);
        }

        const winnerReasons = [];
        if (isGlobal && hasScores) {
          winnerReasons.push(`★ Mejor media global (Precisión ${af.precision_pct != null ? `${Number(af.precision_pct).toFixed(1)}%` : "--"} · Score ${scoreGen != null ? `${Number(scoreGen).toFixed(1)}/100` : "--"})`);
        }
        if (consEntry?.calidad_wins?.length && hasScores) {
          winnerReasons.push(`★ Mejor Calidad en: ${consEntry.calidad_wins.join(", ")}`);
        }
        if (consEntry?.rapido_wins?.length && hasScores) {
          winnerReasons.push(`⚡ Mejor Rápido+Bueno en: ${consEntry.rapido_wins.join(", ")}`);
        }
        const winnerReasonHtml = winnerReasons.length
          ? `<div style="font-size:12px;color:var(--accent-2,#34d399);font-weight:600;">${esc(winnerReasons.join(" · "))}</div>`
          : "";

        const statusBadge = testing
          ? `<span class="badge badge-indigo">Probando ${job.paso}/${job.total_pasos}</span>`
          : queued
            ? `<span class="badge badge-cyan">En cola</span>`
            : errMsg
              ? `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>`
              : badgesList.length
                ? `<div style="display:flex;gap:4px;flex-wrap:wrap;justify-content:flex-end;">${badgesList.join("")}</div>`
                : hasScores
                  ? `<span class="badge badge-muted">Evaluado</span>`
                  : `<span class="badge badge-muted">Sin tests aún</span>`;

        const liveProgress = testing
          ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(8, job.pct || 0))}%"></div></div>
             <div class="muted-text">${esc(job.paso_texto || "Evaluando...")}</div>`
          : errMsg
            ? `<div class="muted-text" style="color:#fda4af;">${esc(errMsg)}</div>`
            : "";

        const cardStatusCls = hasScores ? "phase4-card-complete" : "phase4-card-untouched";

        const embSummaryTxt = hasScores
          ? buildEvalSummaryText([
              { label: "Top-1", val: desg.top1_pct, tier: classifyMetric5Tier(desg.top1_pct, "pct"), win: getMetricWinnerState(embWinners, "top1", desg.top1_pct) },
              { label: "Recall@3", val: desg.recall3_pct, tier: classifyMetric5Tier(desg.recall3_pct, "pct"), win: getMetricWinnerState(embWinners, "recall3", desg.recall3_pct) },
              { label: "MRR", val: desg.mrr_pct, tier: classifyMetric5Tier(desg.mrr_pct, "pct"), win: getMetricWinnerState(embWinners, "mrr", desg.mrr_pct) },
              { label: "Score General", val: scoreGen, tier: classifyMetric5Tier(scoreGen, "pct"), win: getMetricWinnerState(embWinners, "score", scoreGen) },
              { label: "Idioma", val: desg.idioma_pct, tier: classifyMetric5Tier(desg.idioma_pct, "pct"), win: getMetricWinnerState(embWinners, "idioma", desg.idioma_pct) },
              { label: "Código AST", val: desg.codigo_pct, tier: classifyMetric5Tier(desg.codigo_pct, "pct"), win: getMetricWinnerState(embWinners, "codigo", desg.codigo_pct) },
              { label: "Velocidad", val: desg.emb_por_s, tier: classifyMetric5Tier(desg.emb_por_s, "emb_s"), win: getMetricWinnerState(embWinners, "emb_s", desg.emb_por_s) },
            ])
          : "";

        const selectedCls = state.selectedDetailModelId === m.id ? "phase4-card-selected" : "";

        const _fmtEmbBlk = (pct, latMs, fragS, tokS) => {
          if (pct == null) return "--";
          const partes = [`${pct}%`];
          if (fragS != null) partes.push(`${Number(fragS).toFixed(1)} frag/s`);
          if (tokS != null) partes.push(`${Number(tokS).toFixed(0)} t/s`);
          else if (latMs != null) partes.push(`${Math.round(Number(latMs))} ms`);
          return partes.join(" · ");
        };
        const velMediaEmb = hasScores && desg.emb_por_s
          ? `${Number(desg.emb_por_s).toFixed(1)} frag/s${desg.tok_s_medio != null ? ` · ${Number(desg.tok_s_medio).toFixed(0)} t/s` : ""}`
          : "--";
        const dimTxt = hasScores && desg.dimensiones ? `${desg.dimensiones}d` : "--";
        const p95Txt = hasScores && desg.latencia_p95_ms ? `${Math.round(Number(desg.latencia_p95_ms))} ms` : "--";
        return `
          <div class="card phase4-card ${cardStatusCls} ${selectedCls}" data-model-detail="${esc(m.id)}">
            <div class="row-between" style="align-items:flex-start;">
              <div>
                <strong style="font-size:14.5px;">${esc(m.id)}</strong>
                <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(2)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
              </div>
              ${statusBadge}
            </div>
            ${winnerReasonHtml}
            ${liveProgress}
            <div class="phase4-scores">
              ${renderMetricTileHtml("Top-1", hasScores ? desg.top1_pct : null, hasScores && desg.top1_pct != null ? `${desg.top1_pct}%` : "--", "pct", embWinners, "top1")}
              ${renderMetricTileHtml("Recall@1", hasScores ? (desg.recall1_pct ?? desg.top1_pct) : null, hasScores && (desg.recall1_pct ?? desg.top1_pct) != null ? `${desg.recall1_pct ?? desg.top1_pct}%` : "--", "pct", embWinners, "top1")}
              ${renderMetricTileHtml("Recall@3", hasScores ? desg.recall3_pct : null, hasScores && desg.recall3_pct != null ? `${desg.recall3_pct}%` : "--", "pct", embWinners, "recall3")}
              ${renderMetricTileHtml("Recall@5", hasScores ? desg.recall5_pct : null, hasScores && desg.recall5_pct != null ? `${desg.recall5_pct}%` : "--", "pct", embWinners, "recall5")}
              ${renderMetricTileHtml("MRR", hasScores ? desg.mrr_pct : null, hasScores && desg.mrr_pct != null ? `${desg.mrr_pct}%` : "--", "pct", embWinners, "mrr")}
              ${renderMetricTileHtml("nDCG@5", hasScores ? desg.ndcg5_pct : null, hasScores && desg.ndcg5_pct != null ? `${desg.ndcg5_pct}%` : "--", "pct", embWinners, "ndcg5")}
              ${renderMetricTileHtml("Robustez", hasScores ? desg.robustez_pct : null, hasScores && desg.robustez_pct != null ? _fmtEmbBlk(desg.robustez_pct, desg.robustez_lat_ms, desg.robustez_frag_s, desg.robustez_tok_s) : "--", "pct", embWinners, "robustez")}
              ${renderMetricTileHtml("Score General", hasScores ? scoreGen : null, hasScores && scoreGen != null ? `${Number(scoreGen).toFixed(1)}/100` : "--", "pct", embWinners, "score")}
              ${renderMetricTileHtml("Idioma", hasScores ? desg.idioma_pct : null, hasScores && desg.idioma_pct != null ? _fmtEmbBlk(desg.idioma_pct, desg.idioma_lat_ms, desg.idioma_frag_s, desg.idioma_tok_s) : "--", "pct", embWinners, "idioma")}
              ${renderMetricTileHtml("Código AST", hasScores ? desg.codigo_pct : null, hasScores && desg.codigo_pct != null ? _fmtEmbBlk(desg.codigo_pct, desg.codigo_lat_ms, desg.codigo_frag_s, desg.codigo_tok_s) : "--", "pct", embWinners, "codigo")}
              ${renderMetricTileHtml("Vel. Media", hasScores ? desg.emb_por_s : null, velMediaEmb, "emb_s", embWinners, "emb_s")}
              ${renderMetricTileHtml("Dimensiones", null, dimTxt, "pct", null, "dim")}
              ${renderMetricTileHtml("Latencia P95", null, p95Txt, "pct", null, "p95")}
            </div>
            <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:6px;">
              <button type="button" class="btn btn-primary btn-sm btn-phase4-auto-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Embedding (RAG)">
                ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (2 en 1)"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
                ${hasScores ? "Repetir Tests de Embedding" : "Tests de Embedding"}
              </button>
              <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep-emb" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
                Barrido llama.cpp
              </button>
            </div>
            <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-detail-emb" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll(".btn-phase4-open-detail").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".phase4-card[data-model-detail]").forEach((card) => {
      card.addEventListener("click", (ev) => {
        if (ev.target.closest("button")) return;
        const mid = card.getAttribute("data-model-detail");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-detail-emb").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    grid.querySelectorAll(".btn-phase4-auto-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando Auto 2-en-1 para '${mid}' (Barrido -> Tests Embedding)...`, "info");
        try {
          setRightActivityVisible(true, false);
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          await api("/api/models/auto-calibrate", {
            method: "POST",
            body: JSON.stringify({
              modelo_id: mid,
              perfil: "rapido",
              nivel,
              async: true,
            }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-calibrate-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando tests RAG de '${mid}'...`, "info");
        try {
          const nivel = $("phase4-benchmark-level")?.value || "quick";
          await api("/api/embeddings/calibrate", {
            method: "POST",
            body: JSON.stringify({ modelos: [mid], async: true, nivel }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });

    grid.querySelectorAll(".btn-phase4-sweep-emb").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        btn.disabled = true;
        showToast(`Iniciando barrido llama-bench (-embd 1) de '${mid}'...`, "info");
        try {
          await api("/api/models/sweep", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, perfil: "rapido", async: true }),
          });
          startCalibrationPolling();
        } catch (err) {
          showToast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  }

  const DISCARD_COLS_DEFAULT = ["modelo", "calidad", "velocidad", "config", "recomendacion", "estado"];
  const DISCARD_COLS_META = {
    modelo: { label: "Modelo y Uso", filterType: "text", placeholder: "Filtrar nombre/tipo..." },
    calidad: { label: "Calidad y Desglose", filterType: "text", placeholder: "Score mín. o texto..." },
    velocidad: { label: "Velocidad y Latencia", filterType: "text", placeholder: "Filtrar tok/s o texto..." },
    config: { label: "Config. Ganadora y Tamaño", filterType: "text", placeholder: "Filtrar GB/ngl/ctx..." },
    recomendacion: {
      label: "Recomendación",
      filterType: "select",
      options: [
        { value: "", label: "Todas" },
        { value: "conservar", label: "Conservar" },
        { value: "descartar", label: "Candidato a descartar" },
        { value: "sin_evaluar", label: "Sin evaluar" },
        { value: "archivado", label: "Ya archivado" },
      ],
    },
    estado: {
      label: "Estado y Acción",
      filterType: "select",
      options: [
        { value: "", label: "Todos" },
        { value: "disco", label: "En disco" },
        { value: "archivado", label: "Archivado en SQLite" },
      ],
    },
  };


    return {
      openModelDetailInspector,
      renderPhase4TestsGrid,
      renderPhase4EmbeddingsGrid,
    };
  }

  global.GuarIdAAfinamiento = { crear };
})(window);
