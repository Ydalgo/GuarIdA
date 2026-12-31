/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de Afinamiento (Fase 2): tarjetas generativas comprimibles, filtros, orden y acciones. */
(function (global) {
  "use strict";

  function construirWinnerSelectors(ESP_TILES) {
    const selectors = {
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
      selectors[`esp_${espId}`] = (x) => x.especialidades_resumen?.especialidades_scores?.[espId];
    }
    return selectors;
  }

  function extraerMetricaGen(m, key) {
    const af = m.afinamiento || {};
    const desg = af.precision_desglose || {};
    const esp = m.especialidades_resumen || {};
    switch (key) {
      case "score": return af.score_general != null ? Number(af.score_general) : null;
      case "prec": return af.precision_pct != null ? Number(af.precision_pct) : null;
      case "json": return desg.json_pct != null ? Number(desg.json_pct) : null;
      case "code": return (desg.codigo_pct ?? desg.clinico_pct) != null ? Number(desg.codigo_pct ?? desg.clinico_pct) : null;
      case "factual": return desg.factual_pct != null ? Number(desg.factual_pct) : null;
      case "tok_s": return af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
      case "seguridad": return m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct != null ? Number(m.cam_ficha.seguridad_fiabilidad.seguridad_score_pct) : null;
      case "ttft_ms": return desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
      case "tamano_gb": return m.tamano_gb != null ? Number(m.tamano_gb) : null;
      case "esp_global": return esp.score_global != null ? Number(esp.score_global) : null;
      case "fecha": return af.fecha_afinamiento ? new Date(af.fecha_afinamiento).getTime() : null;
      case "id": return String(m.id || "").toLowerCase();
      default: return null;
    }
  }

  function filtrarYOrdenarGenerativos(lista, state, ESP_TILES, creatTiles) {
    const f = state.genFilters || { estado: "all", metrica: "", op: "gte", val: null, sort: "score", dir: "desc" };
    const out = lista.filter((m) => {
      const af = m.afinamiento || {};
      const hasLlama = Boolean(af.tok_s_medido && Number(af.tok_s_medido) > 0);
      const hasPrec = af.precision_pct != null;
      const hasCam = Boolean(m.cam_ficha);
      const espScores = m.especialidades_resumen?.especialidades_scores || {};
      const has16 = ESP_TILES.some(([id]) => espScores[id] != null);
      const has10 = creatTiles.some(([id]) => espScores[id] != null);
      const estado = f.estado || "all";
      if (estado === "pendientes" && (hasLlama && hasPrec && hasCam && has16 && has10)) return false;
      if (estado === "sin_nada" && (hasLlama || hasPrec || hasCam || has16 || has10)) return false;
      if (estado === "sin_barrido" && hasLlama) return false;
      if (estado === "sin_precision" && hasPrec) return false;
      if (estado === "sin_cam" && hasCam) return false;
      if (estado === "sin_16esp" && has16) return false;
      if (estado === "sin_10creat" && has10) return false;
      if (estado === "completo" && !(hasLlama && hasPrec && hasCam && has16 && has10)) return false;
      if (f.metrica && f.val != null && !Number.isNaN(f.val)) {
        const mv = extraerMetricaGen(m, f.metrica);
        if (mv == null) return false;
        if (f.op === "gte" && !(mv >= f.val)) return false;
        if (f.op === "lte" && !(mv <= f.val)) return false;
        if (f.op === "gt" && !(mv > f.val)) return false;
      }
      return true;
    });
    const sortKey = f.sort || "score";
    const dir = f.dir === "asc" ? 1 : -1;
    out.sort((a, b) => {
      const va = extraerMetricaGen(a, sortKey);
      const vb = extraerMetricaGen(b, sortKey);
      if (va == null && vb == null) return String(a.id).localeCompare(String(b.id));
      if (va == null) return 1;
      if (vb == null) return -1;
      if (typeof va === "string" || typeof vb === "string") return String(va).localeCompare(String(vb)) * dir;
      return (va - vb) * dir;
    });
    return out;
  }

  function formatearValorCategoria(desg, camPerf, val, catKey, dec = 1) {
    if (val == null) return "--";
    const st = (desg.por_categoria || {})[catKey];
    const partes = [`${dec === 0 ? Math.round(Number(val)) : Number(val).toFixed(dec)}%`];
    if (st?.tok_s_p50 != null) partes.push(`${Number(st.tok_s_p50).toFixed(1)} t/s`);
    const camKey = catKey === "codigo" ? "codigo_refactor" : "precision";
    const tVal = camPerf[camKey]?.temperature;
    if (tVal != null) partes.push(`T=${Number(tVal).toFixed(1)}`);
    return partes.join(" · ");
  }

  function renderTarjetaModeloGenerativo(ctx, m, genWinners) {
    const {
      ESP_TILES, classifyGenerativeSpeed, classifyScoreGeneral,
      classifySecurityPct, classifyTtftMs, esc, formatTuningDateTime, renderMetricTileHtml, state,
    } = ctx;
    const expandedSet = state.expandedGenCards || (state.expandedGenCards = new Set());
    const isExpanded = expandedSet.has(m.id);
    const selSet = state.selectedTestModels || (state.selectedTestModels = new Set());
    const isChecked = selSet.has(m.id);
    const chkHtml = `<input type="checkbox" class="phase2-model-chk" data-select-model="${esc(m.id)}" ${isChecked ? "checked" : ""} title="Seleccionar modelo para el lanzador de pruebas" aria-label="Seleccionar ${esc(m.id)}" style="margin-right:6px;cursor:pointer;transform:scale(1.1);" />`;
    const af = m.afinamiento || {};
    const job = state.calibrationJobs[m.id];
    const testing = job && job.estado === "probando";
    const queued = job && job.estado === "en_cola";
    const errMsg = job && job.estado === "error" ? job.error : null;
    const prec = af.precision_pct;
    const scoreGen = af.score_general;
    const desg = af.precision_desglose || {};
    const hasLlama = Boolean(af.tok_s_medido && Number(af.tok_s_medido) > 0);
    const allThreeDone = hasLlama && prec != null && Boolean(m.cam_ficha);
    const nothingDone = !hasLlama && prec == null && !m.cam_ficha;
    const cardStatusCls = allThreeDone ? "phase4-card-complete" : nothingDone ? "phase4-card-untouched" : "";
    const speedTier = hasLlama ? classifyGenerativeSpeed(af.tok_s_medido) : null;
    const scoreTier = classifyScoreGeneral(scoreGen);
    const segPct = m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct;
    const secTier = classifySecurityPct(segPct);
    const ttftTier = classifyTtftMs(desg.ttft_p95_ms);
    const selectedCls = state.selectedDetailModelId === m.id ? "phase4-card-selected" : "";

    const ttftMsVal = desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
    const ttftFmt = ttftMsVal != null ? (ttftMsVal >= 1000 ? `${(ttftMsVal / 1000).toFixed(1)} s` : `${Math.round(ttftMsVal)} ms`) : "";
    const tokSVal = hasLlama ? Number(af.tok_s_medido) : null;
    const paramPillsHtml = (secTier || ttftTier || tokSVal != null)
      ? `<div class="phase4-param-pills">
           ${secTier ? `<span class="param-chip ${secTier.cls}">Seguridad ${Number(segPct).toFixed(0)}%</span>` : ""}
           ${ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}${ttftFmt ? ` (${ttftFmt})` : ""}</span>` : ""}
           ${tokSVal != null ? `<span class="param-chip ${speedTier ? speedTier.cls : "badge-muted"}">Vel. Media ${tokSVal.toFixed(1)} tok/s</span>` : ""}
         </div>`
      : `<div class="muted-text" style="font-size:11.5px;">Sin métricas de seguridad/velocidad aún</div>`;

    const espResPre = m.especialidades_resumen;
    const espScoresPre = espResPre?.especialidades_scores || {};
    const creatTilesPre = ctx.ESP_CREATIVAS_TILES || window.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
    const tecCount = ESP_TILES.filter(([id]) => espScoresPre[id] != null).length;
    const creatCount = creatTilesPre.filter(([id]) => espScoresPre[id] != null).length;
    const totalEspMed = tecCount + creatCount;
    const espTotal = ESP_TILES.length + creatTilesPre.length;
    const mkStageBadge = (label, ok, partialText = null) => ok
      ? `<span class="param-chip badge-emerald" title="${esc(label)}: calculado">${esc(label)} ✓</span>`
      : partialText
        ? `<span class="param-chip badge-amber" title="${esc(label)}: parcial">${esc(label)} ${esc(partialText)}</span>`
        : `<span class="param-chip badge-muted" title="${esc(label)}: sin calcular todavía">${esc(label)}: Sin calcular</span>`;
    const stageBadgesHtml = `<div class="phase4-param-pills" style="margin-top:4px;">
      ${mkStageBadge("HW", hasLlama)}
      ${mkStageBadge("Precisión", prec != null)}
      ${mkStageBadge("CAM", Boolean(m.cam_ficha))}
      ${mkStageBadge("26 Esp", espTotal > 0 && totalEspMed >= espTotal, totalEspMed > 0 ? `${totalEspMed}/${espTotal}` : null)}
    </div>`;

    const scoreLineHtml = scoreGen != null && scoreTier
      ? `<div class="phase4-compact-score"><strong>Score: ${Number(scoreGen).toFixed(1)}/100</strong> <span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span></div>${stageBadgesHtml}`
      : `<div class="phase4-compact-score muted-text">Score: Sin calcular <span class="badge badge-muted">Sin evaluar</span></div>${stageBadgesHtml}`;

    const precBadge = testing
      ? `<span class="badge badge-indigo">Probando ${job.paso}/${job.total_pasos}</span>`
      : queued
        ? `<span class="badge badge-cyan">En cola</span>`
        : errMsg
          ? `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>`
          : "";

    const liveProgress = testing
      ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(8, job.pct || 0))}%"></div></div>
         <div class="muted-text">${esc(job.paso_texto || "Ejecutando tests...")}</div>`
      : errMsg
        ? `<div class="muted-text" style="color:#fda4af;">${esc(errMsg)}</div>`
        : "";

    if (!isExpanded) {
      return `
        <div class="card phase4-card phase4-card-collapsed ${cardStatusCls} ${selectedCls}" data-card-toggle="${esc(m.id)}" title="Clic para expandir métricas">
          <div class="row-between" style="align-items:flex-start;">
            <div style="display:flex;align-items:flex-start;">
              ${chkHtml}
              <div>
                <strong style="font-size:14.5px;">${esc(m.id)}</strong>
                <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(1)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
              </div>
            </div>
            <div style="display:flex;gap:4px;align-items:center;">${precBadge}<span class="muted-text" style="font-size:11px;">&#9662;</span></div>
          </div>
          ${scoreLineHtml}
          ${paramPillsHtml}
          ${liveProgress}
        </div>
      `;
    }

    const heroScoreHtml = scoreGen != null && scoreTier
      ? `<div class="phase4-hero-score">
           <div class="phase4-hero-score-top">
             <span class="phase4-hero-score-val">Score: ${Number(scoreGen).toFixed(1)}/100</span>
             <span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>
           </div>
           <div class="muted-text" style="font-size:10.5px;margin-top:2px;">Batería precisión: <code>T=0.0/0.1</code> · Fórmula: <code>0.65×Prec + 0.25×Vel + 0.10×Lat</code></div>
           <div class="phase4-score-track"><div class="phase4-score-fill" style="width:${Math.min(100, Math.max(3, Number(scoreGen)))}%;background:${scoreTier.color};"></div></div>
         </div>`
      : `<div class="phase4-hero-score"><div class="phase4-hero-score-top"><span class="muted-text">Score General: Sin calcular</span><span class="badge badge-muted">Sin evaluar</span></div><div class="muted-text" style="font-size:10.5px;margin-top:2px;">Batería precisión: <code>T=0.0/0.1</code> · Fórmula: <code>0.65×Prec + 0.25×Vel + 0.10×Lat</code></div></div>`;

    const isClinico = m.categoria === "clinico" || (desg.clinico_pct != null && desg.codigo_pct == null);
    const codeLabel = isClinico ? "Razonamiento clínico" : "Código AST";
    const codeVal = isClinico ? desg.clinico_pct : desg.codigo_pct;
    const espRes = m.especialidades_resumen;
    const espScores = espRes?.especialidades_scores || {};
    const espTokS = espRes?.especialidades_tok_s || {};
    const espTemps = espRes?.especialidades_temps || {};
    const creatTiles = ctx.ESP_CREATIVAS_TILES || window.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
    const renderEspTile = ([espId, espLabel]) => {
      const val = espScores[espId] != null ? Number(espScores[espId]) : null;
      const tps = espTokS[espId] != null ? Number(espTokS[espId]) : null;
      const temp = espTemps[espId] != null ? Number(espTemps[espId]) : null;
      const partes = [];
      if (val != null) partes.push(`${Math.round(val)}%`);
      if (tps != null) partes.push(`${tps.toFixed(1)} t/s`);
      if (temp != null) partes.push(`T=${temp.toFixed(1)}`);
      return renderMetricTileHtml(espLabel, val, partes.length ? partes.join(" · ") : "--", "pct", genWinners, `esp_${espId}`);
    };
    const espTilesHtml = ESP_TILES.map(renderEspTile).join("");
    const creatTilesHtml = creatTiles.map(renderEspTile).join("");
    const hasTec = ESP_TILES.some(([id]) => espScores[id] != null);
    const hasCreat = creatTiles.some(([id]) => espScores[id] != null);
    const camPerf = m.cam_ficha?.perfiles_descubiertos || {};

    const affCache = (state.affinityResults || {})[m.id] || null;
    const affRowsHtml = affCache && Array.isArray(affCache.resultados) && affCache.resultados.length
      ? `<div class="table-wrap" style="margin-top:6px;"><table class="catalog-table deep-temp-table" style="font-size:11px;"><thead><tr><th>Embedding usado</th><th>Score RAG</th><th>Recup.</th><th>Rel. Ctx</th><th>Exactitud</th><th>Fidelidad</th><th>Apto</th></tr></thead><tbody>${affCache.resultados.map((r) => {
          const mt = r.metricas || {};
          return `<tr><td><code>${esc(r.embedding_id || "--")}</code></td><td><strong>${r.score != null ? `${Number(r.score).toFixed(1)}%` : "--"}</strong></td><td>${mt.recuperacion_pct != null ? `${Number(mt.recuperacion_pct).toFixed(0)}%` : "--"}</td><td>${mt.relevancia_ctx_pct != null ? `${Number(mt.relevancia_ctx_pct).toFixed(0)}%` : "--"}</td><td>${mt.exactitud_pct != null ? `${Number(mt.exactitud_pct).toFixed(0)}%` : "--"}</td><td>${mt.fidelidad_fuentes_pct != null ? `${Number(mt.fidelidad_fuentes_pct).toFixed(0)}%` : "--"}</td><td>${r.apto ? "✓" : "⚠"}</td></tr>`;
        }).join("")}</tbody></table></div>`
      : `<div class="muted-text" style="font-size:11px;margin-top:4px;">Afinidad IA × Embeddings: <strong>Sin medir</strong> (pulsa «Medir afinidad (Embeddings)»).</div>`;

    return `
      <div class="card phase4-card ${cardStatusCls} ${selectedCls}" data-model-detail="${esc(m.id)}">
        <div class="row-between" style="align-items:flex-start;">
          <div style="display:flex;align-items:flex-start;">
            ${chkHtml}
            <div>
              <strong style="font-size:14.5px;">${esc(m.id)}</strong>
              <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(1)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
            </div>
          </div>
          <div style="display:flex;gap:4px;align-items:center;">
            ${precBadge}
            <button type="button" class="btn btn-ghost btn-xs" data-action="gen-collapse" data-model="${esc(m.id)}" title="Comprimir ficha">&#9652; Comprimir</button>
          </div>
        </div>
        ${heroScoreHtml}
        ${stageBadgesHtml}
        ${paramPillsHtml}
        ${liveProgress}
        <div class="phase4-scores">
          ${renderMetricTileHtml("Precisión", prec, prec != null ? `${Number(prec).toFixed(1)}%` : "--", "pct", genWinners, "prec")}
          ${renderMetricTileHtml("Formato JSON", desg.json_pct, formatearValorCategoria(desg, camPerf, desg.json_pct, "json", 0), "pct", genWinners, "json")}
          ${renderMetricTileHtml(codeLabel, codeVal, formatearValorCategoria(desg, camPerf, codeVal, isClinico ? "clinico" : "codigo", 1), "pct", genWinners, "code")}
          ${renderMetricTileHtml("Fidelidad", desg.factual_pct, formatearValorCategoria(desg, camPerf, desg.factual_pct, "factual", 0), "pct", genWinners, "factual")}
        </div>
        <div class="phase4-scores" style="margin-top:4px;">${espTilesHtml}</div>
        ${creatTilesHtml ? `<div class="muted-text" style="font-size:10.5px;font-weight:700;margin-top:6px;letter-spacing:0.03em;text-transform:uppercase;">10 Creativas / Humanas</div><div class="phase4-scores" style="margin-top:4px;">${creatTilesHtml}</div>` : ""}
        <div class="muted-text" style="font-size:11px;margin-top:6px;">Selecciona este modelo con su checkbox superior y elige las pruebas en el <strong>Lanzador de pruebas por selección</strong>.</div>
        ${affRowsHtml}
        <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-open-detail" data-action="gen-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Abrir ficha maestra y gráficas DEEP &rarr;</button>
      </div>
    `;
  }

  function crearAccionesGenerativas(ctx, modelosApi, bus, openModelDetailInspector, reRender) {
    const { $, showToast, state } = ctx;
    return {
      "gen-collapse": (btn) => {
        const mid = btn.getAttribute("data-model");
        if (mid && state.expandedGenCards) state.expandedGenCards.delete(mid);
        reRender();
      },
      "gen-detail": (btn) => {
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      },
      "gen-auto": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando Auto 4-en-1 para '${mid}' (progreso en Consola / calibración activa)...`, "info");
        await modelosApi.autoCalibrate(mid, {
          nivel: $("phase4-benchmark-level")?.value || "quick",
          modo_evaluacion: $("phase4-eval-profile")?.value || "auto",
          modo_cam: "rapido",
        });
        bus.emit("calibration:poll");
      },
      "gen-cam": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando calibración adaptativa CAM para '${mid}'...`, "info");
        await modelosApi.calibrateCam(mid, "rapido");
        bus.emit("calibration:poll");
      },
      "gen-specialties-all": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando test de 26 Especialidades (16+10) para '${mid}' con escala canónica sin pérdidas...`, "info");
        await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "auto" });
        bus.emit("calibration:poll");
      },
      "gen-specialties": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando test de 16 Especialidades técnicas para '${mid}' con escala canónica sin pérdidas...`, "info");
        await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "tecnicas" });
        bus.emit("calibration:poll");
      },
      "gen-creative": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando test de 10 Creativas para '${mid}' con escala canónica sin pérdidas...`, "info");
        await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "creativas" });
        bus.emit("calibration:poll");
      },
      "gen-sweep": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando barrido real llama.cpp para '${mid}'...`, "info");
        await modelosApi.sweepModel(mid);
        bus.emit("calibration:poll");
      },
      "gen-affinity": async (btn) => {
        const mid = btn.getAttribute("data-model");
        if (!mid) return;
        const origText = btn.textContent;
        btn.disabled = true;
        btn.textContent = "Midiendo afinidad...";
        showToast(`Evaluando afinidad de '${mid}' con todos los embeddings disponibles...`, "info");
        try {
          const res = await modelosApi.evaluateAffinityMatrix({ generativos_ids: [mid] });
          state.affinityResults = state.affinityResults || {};
          state.affinityResults[mid] = res || { resultados: [] };
          const n = Array.isArray(res?.resultados) ? res.resultados.length : 0;
          showToast(`Afinidad completada para '${mid}': ${n} pareja(s) IA × Embedding medida(s).`, "ok");
        } catch (err) {
          showToast(`Error midiendo afinidad de '${mid}': ${err?.message || err}`, "error");
        } finally {
          btn.disabled = false;
          btn.textContent = origText;
          reRender();
        }
      },
      "gen-calibrate": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando tests de '${mid}'...`, "info");
        await modelosApi.calibratePrecision([mid], {
          nivel: $("phase4-benchmark-level")?.value || "quick",
          modo_evaluacion: $("phase4-eval-profile")?.value || "auto",
        });
        bus.emit("calibration:poll");
      },
    };
  }

  function wireGenFilterControls(ctx, reRender) {
    const { $, state } = ctx;
    if (state._genFiltersWired) return;
    if (!$("btn-gen-apply-filter")) return;
    state._genFiltersWired = true;
    const readFilters = () => {
      const valRaw = $("gen-filter-val")?.value;
      state.genFilters = {
        estado: $("gen-filter-estado")?.value || "all",
        metrica: $("gen-filter-metrica")?.value || "",
        op: $("gen-filter-op")?.value || "gte",
        val: valRaw !== "" && valRaw != null ? Number(valRaw) : null,
        sort: $("gen-sort-metrica")?.value || "score",
        dir: $("gen-sort-dir")?.value || "desc",
      };
    };
    $("btn-gen-apply-filter")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("btn-gen-apply-sort")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("gen-filter-estado")?.addEventListener("change", () => { readFilters(); reRender(); });
    $("btn-gen-clear-filters")?.addEventListener("click", () => {
      if ($("gen-filter-estado")) $("gen-filter-estado").value = "all";
      if ($("gen-filter-metrica")) $("gen-filter-metrica").value = "";
      if ($("gen-filter-val")) $("gen-filter-val").value = "";
      if ($("gen-sort-metrica")) $("gen-sort-metrica").value = "score";
      if ($("gen-sort-dir")) $("gen-sort-dir").value = "desc";
      state.genFilters = { estado: "all", metrica: "", op: "gte", val: null, sort: "score", dir: "desc" };
      reRender();
    });
  }

  function renderAffinityMatrixGlobal($, esc, resultados) {
    const cont = $("affinity-matrix-container");
    if (!cont) return;
    if (!Array.isArray(resultados) || !resultados.length) {
      cont.innerHTML = `<span class="muted-text" style="font-size:12px;">Sin medir todavía. Pulsa «Evaluar TODOS (IA × Embeddings)» para generar la matriz real.</span>`;
      return;
    }
    const rows = resultados.map((r) => {
      const mt = r.metricas || {};
      const fmtP = (v) => (v != null ? `${Number(v).toFixed(0)}%` : "--");
      return `<tr><td><code>${esc(r.generativo_id || "--")}</code></td><td><code>${esc(r.embedding_id || "--")}</code></td><td><strong>${r.score != null ? `${Number(r.score).toFixed(1)}%` : "--"}</strong></td><td>${fmtP(mt.recuperacion_pct)}</td><td>${fmtP(mt.relevancia_ctx_pct)}</td><td>${fmtP(mt.exactitud_pct)}</td><td>${fmtP(mt.fidelidad_fuentes_pct)}</td><td>${r.apto ? "✓" : "⚠"}</td></tr>`;
    }).join("");
    cont.innerHTML = `<table class="catalog-table deep-temp-table" style="font-size:11.5px;"><thead><tr><th>Modelo IA</th><th>Embedding usado</th><th>Score RAG</th><th>Recuperación</th><th>Relevancia Ctx</th><th>Exactitud</th><th>Fidelidad</th><th>Apto</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function wireAffinityMatrixControls(ctx, modelosApi) {
    const { $, esc, showToast, state } = ctx;
    if (state._affinityWired) return;
    const btnAll = $("btn-run-affinity-all");
    const btnRef = $("btn-refresh-affinity-table");
    if (!btnAll && !btnRef) return;
    state._affinityWired = true;
    const setStatus = (msg) => { const el = $("affinity-status"); if (el) el.textContent = msg; };
    const cargarGuardados = async () => {
      try {
        const res = await modelosApi.getAffinityMatrix();
        const rows = Array.isArray(res?.resultados) ? res.resultados : [];
        state.affinityAll = rows;
        renderAffinityMatrixGlobal($, esc, rows);
        if (rows.length) setStatus(`${rows.length} pareja(s) IA × Embedding cargada(s) desde SQLite.`);
      } catch (err) {
        setStatus(`No se pudieron cargar resultados previos: ${err?.message || err}`);
      }
    };
    btnRef?.addEventListener("click", cargarGuardados);
    btnAll?.addEventListener("click", async () => {
      const isNoLlama = global.GuarIdAAfinamientoReglas?.esModeloNoLlama || (() => false);
      const gens = state.models.filter((m) => m.en_disco && m.categoria !== "embedding" && !isNoLlama(m)).map((m) => m.id);
      const embs = state.models.filter((m) => m.en_disco && m.categoria === "embedding").map((m) => m.id);
      if (!gens.length || !embs.length) {
        showToast("Necesitas al menos 1 modelo generativo y 1 embedding descargados en disco.", "info");
        return;
      }
      btnAll.disabled = true;
      setStatus(`Evaluando ${gens.length} modelo(s) × ${embs.length} embedding(s)...`);
      try {
        const res = await modelosApi.evaluateAffinityMatrix({ generativos_ids: gens, embeddings_ids: embs });
        const rows = Array.isArray(res?.resultados) ? res.resultados : [];
        state.affinityAll = rows;
        renderAffinityMatrixGlobal($, esc, rows);
        setStatus(`Completado: ${rows.length} pareja(s) IA × Embedding guardada(s) en SQLite.`);
        showToast(`Matriz de afinidad lista (${rows.length} parejas).`, "ok");
      } catch (err) {
        setStatus(`Error en matriz de afinidad: ${err?.message || err}`);
        showToast(err?.message || String(err), "err");
      } finally {
        btnAll.disabled = false;
      }
    });
    cargarGuardados();
  }

  function wireExportButtons(ctx) {
    const { $, showToast, state } = ctx;
    if (state._exportButtonsWired) return;
    const btnGen = $("btn-gen-export");
    const btnEmb = $("btn-emb-export");
    if (!btnGen && !btnEmb) return;
    state._exportButtonsWired = true;
    const isNoLlama = global.GuarIdAAfinamientoReglas?.esModeloNoLlama || (() => false);
    btnGen?.addEventListener("click", () => {
      const fmt = $("gen-export-format")?.value || "csv";
      const modelos = (state.models || []).filter((m) => m.en_disco && m.categoria !== "embedding" && !isNoLlama(m));
      if (!modelos.length) {
        showToast("No hay modelos generativos en disco para exportar.", "info");
        return;
      }
      const res = global.GuarIdAExport?.exportarMetricas("generativo", fmt, modelos);
      if (res) showToast(`Exportado ${res.filas} modelo(s) generativo(s) · ${res.columnas} columnas (${res.formato.toUpperCase()}).`, "ok");
    });
    btnEmb?.addEventListener("click", () => {
      const fmt = $("emb-export-format")?.value || "csv";
      const modelos = (state.models || []).filter((m) => m.en_disco && m.categoria === "embedding");
      if (!modelos.length) {
        showToast("No hay modelos de embeddings en disco para exportar.", "info");
        return;
      }
      const res = global.GuarIdAExport?.exportarMetricas("embedding", fmt, modelos);
      if (res) showToast(`Exportado ${res.filas} embedding(s) · ${res.columnas} columnas (${res.formato.toUpperCase()}).`, "ok");
    });
  }

  function renderPhase4TestsGrid(ctx, modelosApi, bus, openModelDetailInspector) {
    const { $, ESP_TILES, computeMetricWinners, esc, showToast, state } = ctx;
    wireAffinityMatrixControls(ctx, modelosApi);
    wireExportButtons(ctx);
    const grid = $("phase4-models-grid");
    if (!grid) return;
    const reRender = () => renderPhase4TestsGrid(ctx, modelosApi, bus, openModelDetailInspector);
    wireGenFilterControls(ctx, reRender);
    const isNoLlama = global.GuarIdAAfinamientoReglas?.esModeloNoLlama || (() => false);
    const todosLocales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding" && !isNoLlama(m));
    global.GuarIdALanzador?.wireLanzadorSeleccion?.(ctx, modelosApi, bus, reRender);
    global.GuarIdAAfinamientoMetricas?.renderEstudioMetricas?.({ ...ctx, modelosApi, bus });
    global.GuarIdAAfinamientoMetricas?.renderEspecializadosNoLlama?.(ctx);
    if (!todosLocales.length) {
      grid.innerHTML = `<div class="card analytics-card"><p class="muted-text">No hay modelos generativos en disco. Vuelve a la Fase 1 para descargar uno.</p></div>`;
      return;
    }
    const creatTiles = ctx.ESP_CREATIVAS_TILES || window.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
    const locales = filtrarYOrdenarGenerativos(todosLocales, state, ESP_TILES, creatTiles);
    if (!locales.length) {
      grid.innerHTML = `<div class="muted-text">Ningún modelo cumple los filtros actuales. Pulsa «Limpiar» para ver los ${todosLocales.length} modelos en disco.</div>`;
      return;
    }
    const genWinners = computeMetricWinners(todosLocales, construirWinnerSelectors(ESP_TILES.concat(creatTiles)));
    grid.innerHTML = locales
      .map((m) => {
        try {
          return renderTarjetaModeloGenerativo(ctx, m, genWinners);
        } catch (errCard) {
          console.error("Error renderizando tarjeta de modelo:", m?.id, errCard);
          return `<div class="card phase4-card"><strong>${esc(m?.id || "modelo")}</strong><div class="muted-text" style="color:var(--accent-rose);">Error visual aislado: ${esc(errCard?.message || errCard)}</div></div>`;
        }
      })
      .join("");

    global.GuarIdAActions.delegateActions(grid, crearAccionesGenerativas(ctx, modelosApi, bus, openModelDetailInspector, reRender), {
      key: "phase4-models-grid",
      showToast,
    });
    grid.querySelectorAll(".phase2-model-chk").forEach((chk) => {
      chk.addEventListener("click", (ev) => ev.stopPropagation());
      chk.addEventListener("change", (ev) => {
        ev.stopPropagation();
        const mid = chk.getAttribute("data-select-model");
        const sel = state.selectedTestModels || (state.selectedTestModels = new Set());
        if (chk.checked && mid) sel.add(mid);
        else if (mid) sel.delete(mid);
        global.GuarIdALanzador?.actualizarContadorSeleccion?.(ctx);
      });
    });

    global.GuarIdAActions.delegateActions(grid, {}, {
      key: "phase4-models-toggle",
      attr: "data-card-toggle",
      autoDisable: false,
      defaultHandler: (card, ev) => {
        if (ev?.target?.closest?.("input, button")) return;
        if (String(window.getSelection?.()?.toString?.() || "").trim()) return;
        const mid = card.getAttribute("data-card-toggle");
        if (!mid) return;
        const set = state.expandedGenCards || (state.expandedGenCards = new Set());
        set.add(mid);
        reRender();
      },
    });
    global.GuarIdAActions.delegateActions(grid, {}, {
      key: "phase4-models-cards",
      attr: "data-model-detail",
      autoDisable: false,
      defaultHandler: (card, ev) => {
        if (ev.target && ev.target.closest && ev.target.closest("button, input")) return;
        if (String(window.getSelection?.()?.toString?.() || "").trim()) return;
        const mid = card.getAttribute("data-model-detail");
        if (mid) openModelDetailInspector(mid);
      },
    });
  }

  function crear(ctx) {
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(ctx.api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;
    const { openModelDetailInspector } = global.GuarIdAAfinamientoInspector.crear(ctx);
    const { renderPhase4EmbeddingsGrid } = global.GuarIdAAfinamientoEmbeddings.crear({
      ...ctx,
      openModelDetailInspector,
    });
    return {
      openModelDetailInspector,
      renderPhase4TestsGrid: () => renderPhase4TestsGrid(ctx, modelosApi, bus, openModelDetailInspector),
      renderPhase4EmbeddingsGrid,
    };
  }

  global.GuarIdAAfinamiento = { crear };
})(window);
