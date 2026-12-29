/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI del inspector lateral de detalle y guia de roles de un modelo (Fase 2). */
(function (global) {
  "use strict";

  function crearBadgeGanador(winners, getMetricWinnerState, key, val) {
    const w = getMetricWinnerState(winners, key, val);
    if (!w.isWinner) return "";
    return w.isTie
      ? ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Empate (${w.count})</span>`
      : ` <span class="badge" style="background:rgba(245,158,11,0.2);color:#d97706;">&#9733; Ganadora</span>`;
  }

  function construirItemsEmbedding(ctx, m, af, desg, scoreGen, scoreTier, mkTierCls, mkTierLbl) {
    const { computeMetricWinners, esc, getMetricWinnerState, state } = ctx;
    const isEmb = (x) => x.afinamiento?.precision_desglose?.tipo === "embedding";
    const embWinners = computeMetricWinners((state.models || []).filter((x) => x.en_disco && x.categoria === "embedding"), {
      score: (x) => (isEmb(x) ? x.afinamiento.score_general : null),
      top1: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.top1_pct : null),
      idioma: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.idioma_pct : null),
      codigo: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.codigo_pct : null),
      emb_s: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.emb_por_s : null),
    });
    const mkWin = (k, v) => crearBadgeGanador(embWinners, getMetricWinnerState, k, v);
    const hasEmb = desg.tipo === "embedding", embS = hasEmb && desg.emb_por_s ? Number(desg.emb_por_s) : null;
    const items = [
      { title: "Score General RAG", val: hasEmb && scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--", cls: mkTierCls(hasEmb ? scoreGen : null, "pct"), badge: (scoreTier && hasEmb ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + mkWin("score", hasEmb ? scoreGen : null), explain: `${mkTierLbl(hasEmb ? scoreGen : null, "pct")} Nota global del motor de embeddings combinando precisión de recuperación y velocidad.`.trim() },
      { title: "Recuperación Exacta (Top-1 / Recall@3 / MRR)", val: hasEmb && desg.top1_pct != null ? `${desg.top1_pct}% / ${desg.recall3_pct ?? "--"}% / ${desg.mrr_pct ?? "--"}%` : "--", cls: mkTierCls(hasEmb ? desg.top1_pct : null, "pct"), badge: mkWin("top1", hasEmb ? desg.top1_pct : null), explain: `${mkTierLbl(hasEmb ? desg.top1_pct : null, "pct")} Top-1 mide acierto en posición 1; Recall@3 entre los 3 primeros; MRR posición media.`.trim() },
      { title: "Especialidad: Idioma y Código AST", val: hasEmb ? `Idioma ${desg.idioma_pct ?? "--"}% · Código ${desg.codigo_pct ?? "--"}%` : "--", cls: mkTierCls(hasEmb ? desg.idioma_pct : null, "pct"), badge: mkWin("idioma", hasEmb ? desg.idioma_pct : null) + mkWin("codigo", hasEmb ? desg.codigo_pct : null), explain: "Rendimiento específico recuperando documentos en tu idioma frente a fragmentos de código fuente y AST." },
      { title: "Velocidad de Indexación y Latencia", val: embS != null ? `${embS.toFixed(1)} frag/s${desg.dimensiones ? ` (${desg.dimensiones}d)` : ""}` : "Sin medir", cls: mkTierCls(embS, "emb_s"), badge: mkWin("emb_s", embS), explain: `${mkTierLbl(embS, "emb_s")} Fragmentos indexados por segundo.${desg.latencia_p95_ms ? ` Latencia P95: ${desg.latencia_p95_ms} ms.` : ""}`.trim() },
    ];
    if (hasEmb && desg.ndcg5_pct != null) {
      items.push({ title: "Calidad Avanzada (nDCG@5 / Recall@5 / Robustez)", val: `${desg.ndcg5_pct}% / ${desg.recall5_pct ?? "--"}% / ${desg.robustez_pct ?? "--"}%`, cls: mkTierCls(desg.ndcg5_pct, "pct"), badge: "", explain: "nDCG@5 evalúa el orden de relevancia en los 5 primeros resultados; Robustez mide estabilidad ante ruido." });
    }
    return { items, mkWinBadge: mkWin };
  }

  function construirItemsGenerativo(ctx, m, af, desg, scoreGen, prec, tokS, ttftMs, tiers, mkTierCls, mkTierLbl) {
    const { computeMetricWinners, esc, getMetricWinnerState, state } = ctx;
    const { scoreTier, precTier, speedTier, ttftTier } = tiers;
    const genWinners = computeMetricWinners((state.models || []).filter((x) => x.en_disco && x.categoria !== "embedding"), {
      score: (x) => x.afinamiento?.score_general,
      prec: (x) => x.afinamiento?.precision_pct,
      tok_s: (x) => (x.afinamiento?.tok_s_medido && Number(x.afinamiento.tok_s_medido) > 0 ? Number(x.afinamiento.tok_s_medido) : null),
      seg: (x) => x.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct,
    });
    const mkWin = (k, v) => crearBadgeGanador(genWinners, getMetricWinnerState, k, v);
    const items = [
      { title: "Score General (Nota Global)", val: scoreGen != null ? `${scoreGen.toFixed(1)}/100` : "--", cls: mkTierCls(scoreGen, "pct"), badge: (scoreTier ? `<span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>` : "") + mkWin("score", scoreGen), explain: `${mkTierLbl(scoreGen, "pct")} Media ponderada de calidad, precisión técnica, eficiencia y rendimiento.`.trim() },
      { title: "Precisión y Desglose Técnico", val: prec != null ? `${prec.toFixed(1)}%` : "--", cls: mkTierCls(prec, "pct"), badge: (precTier ? `<span class="param-chip ${precTier.cls}">${esc(precTier.label)}</span>` : "") + mkWin("prec", prec), explain: `${mkTierLbl(prec, "pct")} JSON (${desg.json_pct ?? "--"}%), Código AST (${desg.codigo_pct ?? desg.clinico_pct ?? "--"}%), Fidelidad (${desg.factual_pct ?? "--"}%), Instrucciones (${desg.instrucciones_pct ?? "--"}%) y Herramientas (${desg.herramientas_pct ?? "--"}%).`.trim() },
      { title: "Velocidad Generativa (t/s)", val: tokS != null ? `${tokS.toFixed(1)} tok/s (~${(tokS * 0.75).toFixed(1)} pal/s)` : "Sin medir", cls: mkTierCls(tokS, "tok_s"), badge: (speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : "") + mkWin("tok_s", tokS), explain: `${mkTierLbl(tokS, "tok_s")} ${speedTier ? speedTier.desc : ""}`.trim() },
      { title: "TTFT P95 (Espera inicial)", val: ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s (${ttftMs} ms)` : "--", cls: ttftMs != null ? (ttftMs <= 1500 ? "metric-tier-very-good" : ttftMs <= 3000 ? "metric-tier-good" : ttftMs <= 5000 ? "metric-tier-acceptable" : ttftMs <= 8000 ? "metric-tier-bad" : "metric-tier-unacceptable") : "", badge: ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}</span>` : "", explain: "Tiempo desde que envías tu mensaje hasta que aparece la primera palabra." },
    ];
    return { items, mkWinBadge: mkWin };
  }

  function construirBloqueTemperaturasCam(esc, cam, categorias) {
    if (!cam || !cam.perfiles_descubiertos) return "";
    const perf = cam.perfiles_descubiertos || {}, lim = cam.limites_detectados || {};
    const curva = Array.isArray(cam.curva_temperatura) ? cam.curva_temperatura : [];
    const catRows = categorias.map((cat) => {
      const p = perf[cat.key];
      if (!p) return "";
      const metaTxt = [p.prompt_nombre ? `Prompt: ${p.prompt_nombre}` : "", p.sampling ? `Sampling: ${p.sampling}` : ""].filter(Boolean).join(" · ");
      return `<div class="temp-cat-row"><div class="temp-cat-row-head"><strong>${esc(p.nombre || cat.nombre)}</strong><span class="badge badge-indigo">T = ${p.temperature != null ? Number(p.temperature).toFixed(2) : "--"}</span></div><div class="muted-text">${esc(p.para_que || cat.para_que)}</div>${metaTxt ? `<div class="muted-text" style="font-size:10.5px;">${esc(metaTxt)}</div>` : ""}</div>`;
    }).filter(Boolean).join("");
    const curvaHtml = curva.length
      ? `<details class="tuning-extra-details" style="margin-top:6px;"><summary>Curva de temperaturas analizadas (${curva.length} puntos)</summary><div class="hist-run-events" style="margin-top:4px;">${curva.map((pt) => `<div>T=${Number(pt.temperature).toFixed(1)} → Precisión ${Number(pt.precision_pct ?? 0).toFixed(0)}% · Creat. útil ${Number(pt.creatividad_util_pct ?? 0).toFixed(0)}% · Coherencia ${Number(pt.coherencia_pct ?? 0).toFixed(0)}%</div>`).join("")}</div></details>`
      : "";
    return `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Mejores Temperaturas por Categoría de Uso</strong><span><span class="badge badge-cyan">Temperatura óptima T=${lim.punto_dulce ?? "--"}</span></span></div><div class="model-detail-explain">Se analizan todas las temperaturas (${curva.length ? `${curva.length} puntos` : "escala completa"}).${lim.limite_fiabilidad != null ? ` Fiabilidad &lt;70% desde T=${lim.limite_fiabilidad}.` : ""}${lim.limite_coherencia != null ? ` Coherencia &lt;60% desde T=${lim.limite_coherencia}.` : ""}</div><div class="temp-cat-list">${catRows}</div>${curvaHtml}</div>`;
  }

  function construirBloquesRolesYDescarte(ctx, m) {
    const { _tierRolGlobal, compararDescarteModelo, esc, state } = ctx;
    const pil = m.pilares_globales || {};
    const { misRoles, superadoEn, dominadoPor, motivoSugerido } = compararDescarteModelo(m, state.models);
    const fuertes = misRoles.filter((r) => r.score != null && r.score >= 80).map((r) => r.nombre);
    const debiles = misRoles.filter((r) => r.score != null && r.score < 60).map((r) => r.nombre);
    const pilaresHtml = pil.fiabilidad_obediencia != null || pil.estructura_decision != null || pil.viabilidad_operativa != null
      ? `<div class="model-detail-item"><div class="model-detail-item-head"><strong>3 Pilares Globales (Score General)</strong><span class="badge badge-indigo">${pil.score_3pilares != null ? `${Number(pil.score_3pilares).toFixed(1)}/100` : "--"}</span></div><div class="model-detail-explain"><strong>Fiabilidad:</strong> ${pil.fiabilidad_obediencia ?? "--"}% · <strong>Estructura:</strong> ${pil.estructura_decision ?? "--"}% · <strong>Viabilidad:</strong> ${pil.viabilidad_operativa ?? "--"}%.</div></div>`
      : "";
    const rolesGuideHtml = `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Guía de Roles (¿Para qué usar este modelo?)</strong></div><div class="model-detail-explain" style="margin-bottom:6px;">${fuertes.length ? `<strong>Destaca en:</strong> ${esc(fuertes.join(", "))}. ` : ""}${debiles.length ? `<strong>Flojea en:</strong> ${esc(debiles.join(", "))}.` : (!fuertes.length ? "Evalúa las 16 Especialidades para obtener el diagnóstico por rol." : "")}</div>${misRoles.map((r) => {
      const t = _tierRolGlobal(r.score);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border-subtle);font-size:11.5px;"><div><strong>${esc(r.nombre)}</strong><div class="muted-text" style="font-size:10.5px;">${esc(r.metricas)}</div></div><span class="badge ${t.cls}">${r.score != null ? `${r.score}% · ` : ""}${esc(t.txt)}</span></div>`;
    }).join("")}</div>`;
    const descartePanelHtml = `<div class="model-detail-item"><div class="model-detail-item-head"><strong>Comparativa y Descarte</strong><span class="badge ${dominadoPor && superadoEn.length >= 4 ? "badge-amber" : "badge-muted"}">${dominadoPor && superadoEn.length >= 4 ? "Candidato a descarte" : "Conservar / Revisar"}</span></div><div class="model-detail-explain" style="margin-bottom:6px;">${superadoEn.length ? `<strong>Superado en:</strong><br/>${superadoEn.map((s) => `• ${esc(s)}`).join("<br/>")}` : "Ningún otro modelo en disco lo supera claramente en los roles medidos."}</div>${m.en_disco ? `<button id="btn-discard-model-from-detail" class="btn btn-outline btn-xs" type="button" style="color:var(--accent-rose);border-color:var(--accent-rose);" data-model="${esc(m.id)}" data-motivo="${esc(motivoSugerido)}">Descartar y archivar modelo</button>` : ""}</div>`;
    return { pilaresHtml, rolesGuideHtml, descartePanelHtml };
  }

  function renderGraficaBarrasEspecialidadesSvg(esc, entradas) {
    if (!entradas.length) return "";
    const barH = 16;
    const gap = 5;
    const labelW = 152;
    const valW = 46;
    const chartW = 180;
    const totalW = labelW + chartW + valW + 8;
    const totalH = entradas.length * (barH + gap) + 10;
    const rows = entradas
      .map((r, i) => {
        const y = i * (barH + gap) + 4;
        const s = Math.max(0, Math.min(100, Number(r.score || 0)));
        const w = Math.max(2, (s / 100) * chartW);
        const fill = s >= 80 ? "#10b981" : s >= 60 ? "#f59e0b" : "#f43f5e";
        const lbl = String(r.especialidad || "").replace(/_/g, " ").slice(0, 22);
        return `<g transform="translate(0,${y})">` +
          `<text x="${labelW - 6}" y="${barH - 4}" text-anchor="end" font-size="10.5" fill="currentColor">${esc(lbl)}</text>` +
          `<rect x="${labelW}" y="1" width="${chartW}" height="${barH - 2}" rx="3" fill="var(--border-subtle)" opacity="0.35"></rect>` +
          `<rect x="${labelW}" y="1" width="${w.toFixed(1)}" height="${barH - 2}" rx="3" fill="${fill}"></rect>` +
          `<text x="${labelW + chartW + 6}" y="${barH - 4}" font-size="10.5" font-weight="600" fill="currentColor">${s.toFixed(0)}%</text>` +
          `</g>`;
      })
      .join("");
    return `<div class="deep-svg-wrap"><svg viewBox="0 0 ${totalW} ${totalH}" width="100%" role="img" aria-label="Gráfica de barras de especialidades">${rows}</svg></div>`;
  }

  function renderTablaTemperaturasDeep(esc, historial) {
    if (!Array.isArray(historial) || !historial.length) return "";
    const latest = new Map();
    const tempsSet = new Set();
    const espsSet = new Set();
    for (const r of historial) {
      if (r.temperatura == null || !r.especialidad) continue;
      const t = Number(r.temperatura);
      const key = `${r.especialidad}__${r.capa || "profunda"}__${t}`;
      if (!latest.has(key)) latest.set(key, r);
      tempsSet.add(t);
      espsSet.add(`${r.especialidad}__${r.capa || "profunda"}`);
    }
    const temps = Array.from(tempsSet).sort((a, b) => a - b);
    if (temps.length < 2) return "";
    const wins = new Map(temps.map((t) => [t, 0]));
    const scoresByT = new Map(temps.map((t) => [t, []]));
    for (const ec of espsSet) {
      let best = -1;
      let bestTs = [];
      for (const t of temps) {
        const rec = latest.get(`${ec}__${t}`);
        if (!rec) continue;
        const s = Number(rec.score || 0);
        scoresByT.get(t).push(s);
        if (s > best) { best = s; bestTs = [t]; }
        else if (s === best) { bestTs.push(t); }
      }
      for (const wt of bestTs) wins.set(wt, (wins.get(wt) || 0) + 1);
    }
    const filas = temps
      .map((t) => {
        const arr = scoresByT.get(t) || [];
        if (!arr.length) return "";
        const avg = arr.reduce((a, b) => a + b, 0) / arr.length;
        const minV = Math.min(...arr);
        const maxV = Math.max(...arr);
        const w = wins.get(t) || 0;
        const estCls = w === 0 ? "badge-rose" : avg >= 85 ? "badge-emerald" : "badge-muted";
        const estTxt = w === 0 ? "0 victorias (candidata poda)" : `${w} vic.`;
        return `<tr><td><strong>T=${t.toFixed(2)}</strong></td><td>${arr.length}</td><td>${avg.toFixed(1)}%</td><td>${minV.toFixed(0)}–${maxV.toFixed(0)}%</td><td><span class="badge ${estCls}">${esc(estTxt)}</span></td></tr>`;
      })
      .filter(Boolean)
      .join("");
    if (!filas) return "";
    return `<div style="margin:8px 0;"><div style="font-size:11.5px;font-weight:700;margin-bottom:4px;">Comparativa de Temperaturas (histórico DEEP / Standard)</div><div class="table-wrap"><table class="catalog-table deep-temp-table" style="font-size:11px;"><thead><tr><th>Temp.</th><th>Tests</th><th>Media</th><th>Rango</th><th>Victorias</th></tr></thead><tbody>${filas}</tbody></table></div></div>`;
  }

  function cargarPerfilEspecialidades(ctx, modelosApi, modelId) {
    const { $, esc, state } = ctx;
    Promise.all([
      modelosApi.getSpecialtiesProfile(modelId),
      modelosApi.getSpecialtiesHistory ? modelosApi.getSpecialtiesHistory(modelId).catch(() => ({ historial: [] })) : Promise.resolve({ historial: [] }),
    ])
      .then(([perfil, histResp]) => {
        const cont = $("model-detail-specialties-body");
        if (!cont || state.selectedDetailModelId !== modelId) return;
        const entradas = Object.values(perfil?.radar || {}).sort((a, b) => Number(b.score || 0) - Number(a.score || 0));
        if (!entradas.length) {
          cont.textContent = "Aún no hay resultados guardados para este modelo. Pulsa «16 Especialidades» o «10 Creativas» para evaluarlo.";
          return;
        }
        const historial = histResp?.historial || [];
        const tablaTempsHtml = renderTablaTemperaturasDeep(esc, historial);
        const svgChartHtml = renderGraficaBarrasEspecialidadesSvg(esc, entradas);
        const filas = entradas
          .map((r) => `<tr><td><strong>${esc(r.especialidad)}</strong><div class="muted-text" style="font-size:10px;">${esc(r.bloque || "")} · ${esc(r.capa || "")}</div></td><td><strong>${Number(r.score || 0).toFixed(1)}%</strong></td><td>${Number(r.fiabilidad || 0).toFixed(0)}%</td><td>${r.tokens_por_seg != null ? `${Number(r.tokens_por_seg).toFixed(1)}` : "--"}</td><td>${r.temperatura != null ? `T=${Number(r.temperatura).toFixed(2)}` : "--"}</td><td>${Number(r.latencia_s || 0).toFixed(1)}s</td></tr>`)
          .join("");
        cont.innerHTML = `<div style="margin-bottom:6px;"><strong>Global: ${Number(perfil.score_global || 0).toFixed(1)}%</strong> (${perfil.especialidades_evaluadas}/${perfil.especialidades_totales})</div>${tablaTempsHtml}${svgChartHtml}<details class="tuning-extra-details" open style="margin-top:6px;"><summary>Tabla completa de las ${entradas.length} métricas</summary><div class="table-wrap" style="margin-top:6px;"><table class="catalog-table deep-temp-table" style="font-size:11px;"><thead><tr><th>Métrica</th><th>Score</th><th>Fiab.</th><th>t/s</th><th>Temp.</th><th>Lat.</th></tr></thead><tbody>${filas}</tbody></table></div></details>`;
      })
      .catch(() => {});
  }

  function openModelDetailInspector(ctx, modelosApi, bus, modelId) {
    const {
      $, CAM_CATEGORIAS_USO, classifyGenerativeSpeed, classifyMetric5Tier, classifyPrecisionPct,
      classifyScoreGeneral, classifySecurityPct, classifyTtftMs, closeModelDetailInspector,
      esc, formatTuningDateTime, renderCalibrationHistoryHtml, renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml, setRightActivityVisible, showToast, state, syncRightActivityState,
    } = ctx;
    const m = (state.models || []).find((x) => x.id === modelId);
    const box = $("right-model-detail");
    if (!m || !box) return;
    state.selectedDetailModelId = m.id;
    document.querySelectorAll(".phase4-card[data-model-detail]").forEach((el) => {
      el.classList.toggle("phase4-card-selected", el.getAttribute("data-model-detail") === m.id);
    });
    const af = m.afinamiento || {}, desg = af.precision_desglose || {}, cam = m.cam_ficha || null;
    const scoreGen = af.score_general != null ? Number(af.score_general) : null;
    const prec = af.precision_pct != null ? Number(af.precision_pct) : null;
    const tokS = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
    const segPct = cam?.seguridad_fiabilidad?.seguridad_score_pct != null ? Number(cam.seguridad_fiabilidad.seguridad_score_pct) : null;
    const tiers = {
      scoreTier: classifyScoreGeneral(scoreGen),
      precTier: classifyPrecisionPct(prec),
      speedTier: tokS != null ? classifyGenerativeSpeed(tokS) : null,
      secTier: classifySecurityPct(segPct),
      ttftTier: classifyTtftMs(ttftMs),
    };
    const isEmbedding = global.GuarIdAAfinamientoReglas.esModeloEmbedding(m);
    const veredicto = global.GuarIdAAfinamientoReglas.calcularVeredictoModelo(m);
    const mkTierCls = (val, type) => classifyMetric5Tier(val, type)?.cls || "";
    const mkTierLbl = (val, type) => { const t = classifyMetric5Tier(val, type); return t ? `Valoración ${t.label}: ${t.explain}` : ""; };
    const { items, mkWinBadge } = isEmbedding
      ? construirItemsEmbedding(ctx, m, af, desg, scoreGen, tiers.scoreTier, mkTierCls, mkTierLbl)
      : construirItemsGenerativo(ctx, m, af, desg, scoreGen, prec, tokS, ttftMs, tiers, mkTierCls, mkTierLbl);
    items.push({
      title: "Configuración Hardware (ngl · ctx · KV · batch)",
      val: `ngl=${af.n_gpu_layers ?? "--"} · ctx=${af.ctx_size ?? "--"} · KV=${esc(af.kv_cache_tipo || "--")}`,
      badge: "",
      explain: `ngl son capas en GPU, ctx la memoria máxima, KV el formato de caché, batch=${af.batch_size ?? "--"}${af.ubatch_size ? `, ubatch=${af.ubatch_size}` : ""}${af.flash_attn != null ? `, FlashAttention=${af.flash_attn ? "ON" : "OFF"}` : ""}${af.threads ? `, threads=${af.threads}` : ""}.`,
    });
    if (cam) {
      items.push({
        title: "Calibración CAM, Razonamiento y Seguridad",
        val: `Hold-out: ${cam.validacion_holdout?.holdout_score_pct ?? "--"}% · Contexto: ${cam.contexto_memoria?.contexto_score_pct ?? "--"}% · Seg.: ${segPct ?? "--"}%`,
        cls: mkTierCls(segPct, "pct"),
        badge: (tiers.secTier ? `<span class="param-chip ${tiers.secTier.cls}">${esc(tiers.secTier.label)}</span>` : "") + mkWinBadge("seg", segPct),
        explain: `${mkTierLbl(segPct, "pct")} Sampling: ${cam.mejor_sampling?.nombre || "--"}. Estrategia: ${cam.estrategias_razonamiento?.estrategia_ganadora || "--"}.`.trim(),
      });
    }
    const { pilaresHtml, rolesGuideHtml, descartePanelHtml } = isEmbedding
      ? { pilaresHtml: "", rolesGuideHtml: "", descartePanelHtml: "" }
      : construirBloquesRolesYDescarte(ctx, m);
    const winnerConfigHtml = renderWinnerConfigSummaryHtml({
      hardware: m.afinamiento ? { n_gpu_layers: af.n_gpu_layers, ctx_size: af.ctx_size, kv_cache_tipo: af.kv_cache_tipo, batch_size: af.batch_size, ubatch_size: af.ubatch_size, flash_attn: af.flash_attn, threads: af.threads, tok_s_medido: af.tok_s_medido } : null,
      cam: cam ? { punto_dulce: cam.limites_detectados?.punto_dulce, mejor_sampling: cam.mejor_sampling, prompt_precision: cam.perfiles_descubiertos?.precision?.prompt_nombre, estrategia_ganadora: cam.estrategias_razonamiento?.estrategia_ganadora } : null,
    });
    box.innerHTML = `<div class="model-detail-head"><div><strong>${esc(m.id)}</strong><div class="muted-text">${Number(m.tamano_gb).toFixed(2)} GB · ${esc(m.categoria || "general")} · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div></div><button id="btn-close-model-detail" class="btn btn-ghost btn-xs" type="button" title="Cerrar detalle">&times;</button></div><div class="model-detail-verdict">${esc(veredicto)}</div>${pilaresHtml}${rolesGuideHtml}${descartePanelHtml}${winnerConfigHtml}${construirBloqueTemperaturasCam(esc, cam, CAM_CATEGORIAS_USO)}${items.map((it) => `<div class="model-detail-item ${esc(it.cls || "")}"><div class="model-detail-item-head"><strong>${esc(it.title)}</strong><span>${it.badge} <strong>${esc(it.val)}</strong></span></div><div class="model-detail-explain">${esc(it.explain)}</div></div>`).join("")}${m.categoria !== "embedding" ? `<div id="model-detail-specialties" class="model-detail-item"><div class="model-detail-item-head"><strong>Especialidades (Radar SQLite: 16 téc. + 10 creat.)</strong><span class="muted-text">${m.especialidades_resumen ? `${Number(m.especialidades_resumen.score_global).toFixed(1)}% (${m.especialidades_resumen.especialidades_evaluadas}/${m.especialidades_resumen.especialidades_totales || 26})` : "Sin evaluar"}</span></div><div class="model-detail-explain" id="model-detail-specialties-body">${m.especialidades_resumen ? "Cargando desglose..." : "Pulsa «16 Especialidades» o «10 Creativas» en la tarjeta para evaluar este modelo."}</div></div>` : ""}${renderCalibrationHistoryHtml(m.afinamiento_historial || [], false)}${renderTuningExtraGuideHtml()}`;
    box.classList.remove("hidden");
    $("btn-close-model-detail")?.addEventListener("click", closeModelDetailInspector);
    $("btn-discard-model-from-detail")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget, mid = btn.getAttribute("data-model");
      if (!mid) return;
      btn.disabled = true;
      try {
        await modelosApi.archiveModel(mid, btn.getAttribute("data-motivo") || "Descartado desde guía de modelo");
        showToast(`Modelo '${mid}' descartado y archivado.`, "ok");
        closeModelDetailInspector();
        bus.emit("catalog:reload");
        bus.emit("status:refresh");
      } catch (err) {
        showToast(err.message || "No se pudo descartar el modelo", "err");
        btn.disabled = false;
      }
    });
    if (m.categoria !== "embedding") cargarPerfilEspecialidades(ctx, modelosApi, m.id);
    setRightActivityVisible(true, true);
    syncRightActivityState();
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function crear(ctx) {
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(ctx.api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;
    return {
      openModelDetailInspector: (modelId) => openModelDetailInspector(ctx, modelosApi, bus, modelId),
    };
  }

  global.GuarIdAAfinamientoInspector = { crear };
})(window);
