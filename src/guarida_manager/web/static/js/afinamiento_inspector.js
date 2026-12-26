/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI del inspector lateral de detalle y guia de roles de un modelo (Fase 2). */
(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      state,
      CAM_CATEGORIAS_USO,
      api,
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
      renderCalibrationHistoryHtml,
      renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml,
      setRightActivityVisible,
      showToast,
      syncRightActivityState,
      _tierRolGlobal,
    } = ctx;
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;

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

      const isEmbedding = window.GuarIdAAfinamientoReglas.esModeloEmbedding(m);
      let _mkWinBadge = () => "";
      const veredicto = window.GuarIdAAfinamientoReglas.calcularVeredictoModelo(m);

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
            <div class="model-detail-item-head"><strong>Guía de Roles (¿Para qué usar este modelo?)</strong></div>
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
          await modelosApi.archiveModel(mid, mot);
          showToast(`Modelo '${mid}' descartado y archivado.`, "ok");
          closeModelDetailInspector();
          bus.emit("catalog:reload");
          bus.emit("status:refresh");
        } catch (err) {
          showToast(err.message || "No se pudo descartar el modelo", "err");
          btn.disabled = false;
        }
      });
      if (m.categoria !== "embedding") {
        modelosApi.getSpecialtiesProfile(m.id)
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

    return { openModelDetailInspector };
  }

  global.GuarIdAAfinamientoInspector = { crear };
})(window);
