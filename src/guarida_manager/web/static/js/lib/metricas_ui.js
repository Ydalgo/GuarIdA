/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Clasificacion, estrellas de ganador y renderizado de tiles de metricas. */
(function (global) {
  "use strict";

  const _esc = (s) => (global.GuarIdAFormato ? global.GuarIdAFormato.esc(s) : String(s ?? ""));

  function classifyMetric5Tier(val, metricType = "pct") {
    if (val == null || !Number.isFinite(Number(val))) return null;
    const v = Number(val);
    if (metricType === "tok_s") {
      if (v <= 0) return null;
      if (v >= 40) return { cls: "metric-tier-very-good", label: "Muy buena", explain: "Velocidad muy fluida (≥40 tok/s)." };
      if (v >= 20) return { cls: "metric-tier-good", label: "Buena", explain: "Velocidad cómoda para chat y código (20–39 tok/s)." };
      if (v >= 10) return { cls: "metric-tier-acceptable", label: "Aceptable", explain: "Ritmo utilizable (10–19 tok/s)." };
      if (v >= 5) return { cls: "metric-tier-bad", label: "Mala", explain: "Generación lenta (5–9 tok/s)." };
      return { cls: "metric-tier-unacceptable", label: "Inaceptable", explain: "Espera excesiva (<5 tok/s)." };
    }
    if (metricType === "emb_s") {
      if (v <= 0) return null;
      if (v >= 500) return { cls: "metric-tier-very-good", label: "Muy buena", explain: "Indexación ultrarrápida (≥500 frag/s)." };
      if (v >= 150) return { cls: "metric-tier-good", label: "Buena", explain: "Indexación ágil (150–499 frag/s)." };
      if (v >= 50) return { cls: "metric-tier-acceptable", label: "Aceptable", explain: "Velocidad moderada (50–149 frag/s)." };
      if (v >= 15) return { cls: "metric-tier-bad", label: "Mala", explain: "Indexación lenta (15–49 frag/s)." };
      return { cls: "metric-tier-unacceptable", label: "Inaceptable", explain: "Indexación muy lenta (<15 frag/s)." };
    }
    if (v >= 85) return { cls: "metric-tier-very-good", label: "Muy buena", explain: "Puntuación sobresaliente (≥85%)." };
    if (v >= 70) return { cls: "metric-tier-good", label: "Buena", explain: "Buen nivel de fiabilidad (70–84%)." };
    if (v >= 50) return { cls: "metric-tier-acceptable", label: "Aceptable", explain: "Nivel funcional moderado (50–69%)." };
    if (v >= 30) return { cls: "metric-tier-bad", label: "Mala", explain: "Rendimiento bajo (30–49%); propenso a fallos." };
    return { cls: "metric-tier-unacceptable", label: "Inaceptable", explain: "Nivel crítico (<30%); no recomendable." };
  }

  function computeMetricWinners(items, extractors) {
    const maxByKey = {};
    const countByKey = {};
    const measuredByKey = {};
    Object.keys(extractors || {}).forEach((k) => {
      const vals = (items || [])
        .map((it) => extractors[k](it))
        .filter((v) => v != null && Number.isFinite(Number(v)))
        .map((v) => Math.round(Number(v) * 1000) / 1000);
      measuredByKey[k] = vals.length;
      if (!vals.length) return;
      const mx = Math.max(...vals);
      if (mx <= 0) return;
      maxByKey[k] = mx;
      countByKey[k] = vals.filter((v) => v === mx).length;
    });
    return { maxByKey, countByKey, measuredByKey };
  }

  function getMetricWinnerState(winners, key, val) {
    if (!winners || !winners.maxByKey || val == null || !Number.isFinite(Number(val))) {
      return { isWinner: false, isTie: false, count: 0 };
    }
    const mx = winners.maxByKey[key];
    if (mx == null) return { isWinner: false, isTie: false, count: 0 };
    const norm = Math.round(Number(val) * 1000) / 1000;
    const isWinner = norm === mx;
    const count = winners.countByKey[key] || 0;
    return { isWinner, isTie: isWinner && count > 1, count };
  }

  function renderMetricTileHtml(label, val, formattedVal, metricType, winners, key) {
    const tier = classifyMetric5Tier(val, metricType);
    const win = getMetricWinnerState(winners, key, val);
    const starHtml = win.isWinner
      ? `<span class="metric-winner-star" title="${win.isTie ? `Empate en 1.er puesto (${win.count} modelos)` : "Ganadora entre todos los modelos medidos"}">&#9733;</span>`
      : "";
    const parts = [];
    if (tier) parts.push(`${tier.label}: ${tier.explain}`);
    if (win.isWinner) {
      parts.push(win.isTie ? `Empate en 1.er puesto (${win.count} modelos medidos).` : "Mejor marca entre todos los modelos medidos.");
    }
    const titleAttr = parts.length ? ` title="${_esc(parts.join(" "))}"` : "";
    return `<div class="metric-tile ${tier ? tier.cls : ""}"${titleAttr}><span>${_esc(label)}</span><span class="metric-tile-val">${formattedVal}${starHtml}</span></div>`;
  }

  global.GuarIdAMetricasUI = {
    classifyMetric5Tier,
    computeMetricWinners,
    getMetricWinnerState,
    renderMetricTileHtml,
  };
})(window);
