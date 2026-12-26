/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de Afinamiento (Fase 2): tarjetas generativas, embeddings y guia lateral. */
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
      ESP_TILES, classifyGenerativeSpeed, classifyPrecisionPct, classifyScoreGeneral,
      classifySecurityPct, classifyTtftMs, esc, formatTuningDateTime, renderMetricTileHtml, state,
    } = ctx;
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
    const ttftFmt = ttftMsVal != null ? (ttftMsVal >= 1000 ? `${(ttftMsVal / 1000).toFixed(1)} s` : `${Math.round(ttftMsVal)} ms`) : "";
    const tokSVal = hasLlama ? Number(af.tok_s_medido) : null;
    const paramPillsHtml = (secTier || ttftTier || tokSVal != null)
      ? `<div class="phase4-param-pills">
           ${secTier ? `<span class="param-chip ${secTier.cls}">Seguridad ${Number(segPct).toFixed(0)}%</span>` : ""}
           ${ttftTier ? `<span class="param-chip ${ttftTier.cls}">${esc(ttftTier.label)}${ttftFmt ? ` (${ttftFmt})` : ""}</span>` : ""}
           ${tokSVal != null ? `<span class="param-chip ${speedTier ? speedTier.cls : "badge-muted"}">Vel. Media ${tokSVal.toFixed(1)} tok/s</span>` : ""}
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
    const espRes = m.especialidades_resumen;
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
    const camPerf = m.cam_ficha?.perfiles_descubiertos || {};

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
          ${renderMetricTileHtml("Formato JSON", desg.json_pct, formatearValorCategoria(desg, camPerf, desg.json_pct, "json", 0), "pct", genWinners, "json")}
          ${renderMetricTileHtml(codeLabel, codeVal, formatearValorCategoria(desg, camPerf, codeVal, isClinico ? "clinico" : "codigo", 1), "pct", genWinners, "code")}
          ${renderMetricTileHtml("Fidelidad", desg.factual_pct, formatearValorCategoria(desg, camPerf, desg.factual_pct, "factual", 0), "pct", genWinners, "factual")}
        </div>
        <div class="phase4-scores" style="margin-top:4px;">${espTilesHtml}</div>
        <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:6px;">
          <button type="button" class="btn btn-primary btn-sm btn-phase4-auto" data-action="gen-auto" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Precisión -> 3) Calibrar CAM -> 4) 16 Especialidades">
            ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (4 en 1)"}
          </button>
          <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate" data-action="gen-calibrate" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
            ${prec != null ? "Repetir Tests" : "Tests Precisión"}
          </button>
          <button type="button" class="btn btn-outline btn-sm btn-phase4-cam" data-action="gen-cam" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Calibración Adaptativa CAM: descubre temperatura, sampling, prompt P0-P4, límites y perfiles">
            Calibrar CAM
          </button>
          <button type="button" class="btn btn-outline btn-sm btn-phase4-specialties" data-action="gen-specialties" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Evalúa las especialidades y guarda todo en SQLite">
            ${espRes ? "Repetir 16 Esp." : "16 Especialidades"}
          </button>
          <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep" data-action="gen-sweep" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
            Barrido llama.cpp
          </button>
        </div>
        <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-open-detail" data-action="gen-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
      </div>
    `;
  }

  function crearAccionesGenerativas(ctx, modelosApi, bus, openModelDetailInspector) {
    const { $, setRightActivityVisible, showToast } = ctx;
    return {
      "gen-detail": (btn) => {
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      },
      "gen-auto": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando Auto 4-en-1 para '${mid}' (Barrido -> Tests -> CAM -> 16 Especialidades)...`, "info");
        setRightActivityVisible(true, false);
        await modelosApi.autoCalibrate(mid, {
          nivel: $("phase4-benchmark-level")?.value || "quick",
          modo_evaluacion: $("phase4-eval-profile")?.value || "auto",
          modo_cam: "rapido",
        });
        bus.emit("calibration:poll");
      },
      "gen-cam": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando calibración adaptativa CAM para '${mid}' (progreso en columna derecha)...`, "info");
        setRightActivityVisible(true, false);
        await modelosApi.calibrateCam(mid, "rapido");
        bus.emit("calibration:poll");
      },
      "gen-specialties": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando test de 16 Especialidades para '${mid}' (progreso en columna derecha)...`, "info");
        setRightActivityVisible(true, false);
        const nivel = $("phase4-benchmark-level")?.value || "quick";
        const capa = nivel === "deep" ? "profunda" : "rapida";
        const temperaturas = nivel === "standard" || nivel === "deep" ? [0.0, 0.1, 0.25, 0.4] : [0.1];
        await modelosApi.evaluateSpecialties(mid, { capa, temperaturas });
        bus.emit("calibration:poll");
      },
      "gen-sweep": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando barrido real llama.cpp para '${mid}' (progreso en columna derecha)...`, "info");
        setRightActivityVisible(true, false);
        await modelosApi.sweepModel(mid);
        bus.emit("calibration:poll");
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

  function renderPhase4TestsGrid(ctx, modelosApi, bus, openModelDetailInspector) {
    const { $, ESP_TILES, computeMetricWinners, esc, showToast, state } = ctx;
    const grid = $("phase4-models-grid");
    if (!grid) return;
    const locales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding");
    if (!locales.length) {
      grid.innerHTML = `<div class="card analytics-card"><p class="muted-text">No hay modelos generativos en disco. Vuelve a la Fase 1 para descargar uno.</p></div>`;
      return;
    }
    const genWinners = computeMetricWinners(locales, construirWinnerSelectors(ESP_TILES));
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

    global.GuarIdAActions.delegateActions(grid, crearAccionesGenerativas(ctx, modelosApi, bus, openModelDetailInspector), {
      key: "phase4-models-grid",
      showToast,
    });
    global.GuarIdAActions.delegateActions(grid, {}, {
      key: "phase4-models-cards",
      attr: "data-model-detail",
      autoDisable: false,
      defaultHandler: (card, ev) => {
        if (ev.target && ev.target.closest && ev.target.closest("button")) return;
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
