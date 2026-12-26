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

  const { openModelDetailInspector } = window.GuarIdAAfinamientoInspector.crear(ctx);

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

  const { renderPhase4EmbeddingsGrid } = window.GuarIdAAfinamientoEmbeddings.crear({
    ...ctx,
    openModelDetailInspector,
  });

    return {
      openModelDetailInspector,
      renderPhase4TestsGrid,
      renderPhase4EmbeddingsGrid,
    };
  }

  global.GuarIdAAfinamiento = { crear };
})(window);
