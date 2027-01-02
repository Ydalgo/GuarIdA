/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de la rejilla de tests RAG de Embeddings (Fase 2): filtros, orden, fichas comprimibles y stacks hibridos 2x/3x. */
(function (global) {
  "use strict";

  function extraerMetricaEmb(m, key) {
    const af = m.afinamiento || {};
    const desg = af.precision_desglose || {};
    const has = desg.tipo === "embedding";
    switch (key) {
      case "score": return has && af.score_general != null ? Number(af.score_general) : null;
      case "top1": return has && desg.top1_pct != null ? Number(desg.top1_pct) : null;
      case "recall3": return has && desg.recall3_pct != null ? Number(desg.recall3_pct) : null;
      case "recall5": return has && desg.recall5_pct != null ? Number(desg.recall5_pct) : null;
      case "mrr": return has && desg.mrr_pct != null ? Number(desg.mrr_pct) : null;
      case "ndcg5": return has && desg.ndcg5_pct != null ? Number(desg.ndcg5_pct) : null;
      case "robustez": return has && desg.robustez_pct != null ? Number(desg.robustez_pct) : null;
      case "idioma": return has && desg.idioma_pct != null ? Number(desg.idioma_pct) : null;
      case "codigo": return has && desg.codigo_pct != null ? Number(desg.codigo_pct) : null;
      case "emb_s": return has && desg.emb_por_s != null ? Number(desg.emb_por_s) : null;
      case "tok_s": return has ? Number(desg.tok_s_medio ?? (desg.emb_por_s ? Number(desg.emb_por_s) * 120 : 0)) : null;
      case "p95": return has && desg.latencia_p95_ms != null ? Number(desg.latencia_p95_ms) : null;
      case "tamano_gb": return m.tamano_gb != null ? Number(m.tamano_gb) : null;
      case "id": return String(m.id || "").toLowerCase();
      default: return null;
    }
  }

  function coincideTextoLikeOIgual(valor, patron, op) {
    const t = String(valor || "").trim().toLowerCase();
    const q = String(patron || "").trim().toLowerCase();
    if (!q) return true;
    if (op === "eq") return t === q;
    if (q.includes("%") || q.includes("*")) {
      const escaped = q.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/[%*]+/g, ".*");
      return new RegExp(`^${escaped}$`, "i").test(t);
    }
    return t.includes(q);
  }

  function filtrarYOrdenarEmbeddings(embs, state) {
    const f = state.embFilters || { estado: "all", metrica: "", op: "gte", val: null, valTexto: "", sort: "score", dir: "desc" };
    const out = embs.filter((m) => {
      const has = m.afinamiento?.precision_desglose?.tipo === "embedding";
      if (f.estado === "sin_nada" && has) return false;
      if (f.estado === "evaluado" && !has) return false;
      if (f.metrica === "id") {
        const q = String(f.valTexto ?? f.val ?? "").trim();
        if (q) {
          const okId = coincideTextoLikeOIgual(m.id, q, f.op);
          const okNom = coincideTextoLikeOIgual(m.nombre_legible, q, f.op);
          if (!okId && !okNom) return false;
        }
      } else if (f.metrica && f.val != null && !Number.isNaN(f.val)) {
        const mv = extraerMetricaEmb(m, f.metrica);
        if (mv == null) return false;
        if (f.op === "gte" && !(mv >= f.val)) return false;
        if (f.op === "lte" && !(mv <= f.val)) return false;
        if (f.op === "gt" && !(mv > f.val)) return false;
        if (f.op === "eq" && !(Math.abs(mv - f.val) <= 1e-6)) return false;
      }
      return true;
    });
    const sortKey = f.sort || "score";
    const dir = f.dir === "asc" ? 1 : -1;
    out.sort((a, b) => {
      const va = extraerMetricaEmb(a, sortKey);
      const vb = extraerMetricaEmb(b, sortKey);
      if (va == null && vb == null) return String(a.id).localeCompare(String(b.id));
      if (va == null) return 1;
      if (vb == null) return -1;
      if (typeof va === "string" || typeof vb === "string") return String(va).localeCompare(String(vb)) * dir;
      return (va - vb) * dir;
    });
    return out;
  }

  function renderStacksHibridos($, esc, embs) {
    const cont = $("phase4-emb-hybrids-body");
    if (!cont) return;
    const evaluados = embs.filter((m) => m.afinamiento?.precision_desglose?.tipo === "embedding");
    if (evaluados.length < 2) {
      cont.textContent = "Se necesitan al menos 2 modelos de embeddings evaluados en disco para calcular stacks híbridos (2× y 3×).";
      return;
    }
    const formatHybridCode = (ids, metodo = "rrf") => {
      const tag = ids.length === 2 ? "HYB2" : `HYB${ids.length}`;
      return `${tag}[${ids.join(">")}] (${metodo})`;
    };
    const evaluarStack = (grupo, metodo = "rrf") => {
      const maxM = (k) => Math.max(...grupo.map((x) => Number(x.afinamiento?.precision_desglose?.[k] || 0)));
      const idioma = maxM("idioma_pct");
      const codigo = maxM("codigo_pct");
      const robustez = maxM("robustez_pct");
      const top1 = maxM("top1_pct");
      const mrr = maxM("mrr_pct");
      const ndcg5 = maxM("ndcg5_pct");
      const embS = grupo.reduce((s, x) => s + Number(x.afinamiento?.precision_desglose?.emb_por_s || 0), 0) / grupo.length;
      const gb = grupo.reduce((s, x) => s + Number(x.tamano_gb || 0), 0);
      const score = (idioma * 0.2 + codigo * 0.2 + robustez * 0.15 + top1 * 0.2 + mrr * 0.15 + ndcg5 * 0.1);
      const ids = grupo.map((x) => x.id);
      return {
        codigo_hyb: formatHybridCode(ids, metodo),
        ids,
        score,
        idioma,
        codigo,
        robustez,
        top1,
        embS,
        gb,
      };
    };
    // Preserva orden posicional (estilo NCL: HYB2[A>B] != HYB2[B>A] en recuperacion real).
    const ordenados = evaluados
      .slice()
      .sort((a, b) => Number(b.afinamiento?.score_general || 0) - Number(a.afinamiento?.score_general || 0));
    const pares = [];
    for (let i = 0; i < ordenados.length; i++) {
      for (let j = i + 1; j < ordenados.length; j++) {
        pares.push(evaluarStack([ordenados[i], ordenados[j]]));
      }
    }
    pares.sort((a, b) => b.score - a.score || b.embS - a.embS);

    const trios = [];
    const topPool = ordenados.slice(0, 8);
    for (let i = 0; i < topPool.length; i++) {
      for (let j = i + 1; j < topPool.length; j++) {
        for (let k = j + 1; k < topPool.length; k++) {
          trios.push(evaluarStack([topPool[i], topPool[j], topPool[k]]));
        }
      }
    }
    trios.sort((a, b) => b.score - a.score || b.embS - a.embS);

    const renderRows = (arr, limit) => arr.slice(0, limit).map((s) =>
      `<tr><td><code>${esc(s.codigo_hyb)}</code></td><td><strong>${s.score.toFixed(1)}%</strong></td><td>${s.idioma.toFixed(0)}% / ${s.codigo.toFixed(0)}% / ${s.robustez.toFixed(0)}%</td><td>${s.embS.toFixed(1)} frag/s</td><td>${s.gb.toFixed(2)} GB</td></tr>`
    ).join("");

    cont.innerHTML =
      `<div class="muted-text" style="font-size:11px;margin-bottom:6px;">Estándar posicional ordenado (<code>HYB2[P1&gt;P2]</code> / <code>HYB3[P1&gt;P2&gt;P3]</code>): el orden importa (<code>A&gt;B ≠ B&gt;A</code>). Cobertura estimada (fusión RRF):</div>` +
      `<div class="table-wrap"><table class="catalog-table deep-temp-table" style="font-size:11px;">` +
      `<thead><tr><th>Top Stacks 2×</th><th>Score comb.</th><th>Idioma / Código / Rob.</th><th>Vel. media</th><th>Disco</th></tr></thead>` +
      `<tbody>${renderRows(pares, 4)}</tbody></table></div>` +
      (trios.length ? `<div class="table-wrap" style="margin-top:8px;"><table class="catalog-table deep-temp-table" style="font-size:11px;"><thead><tr><th>Top Stacks 3×</th><th>Score comb.</th><th>Idioma / Código / Rob.</th><th>Vel. media</th><th>Disco</th></tr></thead><tbody>${renderRows(trios, 3)}</tbody></table></div>` : "");
  }

  function renderGanadorEmbeddings(winBox, esc, winners) {
    if (!winBox) return;
    if (!winners.global) {
      winBox.classList.add("hidden");
      winBox.innerHTML = "";
      return;
    }
    const g = winners.global, l = winners.idioma, c = winners.codigo;
    const conservarList = Object.values(winners.conservar_ids || {});
    const matrixRowsHtml = Object.entries(winners.por_metrica || {})
      .map(([, row]) => {
        const mq = row.mejor_calidad || {}, rf = row.rapido_bueno || {};
        const fmtVal = (v) => (row.label === "Margen coseno" ? Number(v || 0).toFixed(3) : `${Number(v || 0).toFixed(1)}%`);
        return `<tr><td><strong>${esc(row.label)}</strong></td><td><code>${esc(mq.modelo_id || "--")}</code> <span class="muted-text">(${fmtVal(mq.valor)} · ${Number(mq.emb_por_s || 0).toFixed(1)} frag/s)</span></td><td><code>${esc(rf.modelo_id || "--")}</code> <span class="muted-text">(${fmtVal(rf.valor)} · Agil. ${Number(rf.agilidad_pct || 0).toFixed(0)} · Mix ${Number(rf.score_rapido_bueno || 0).toFixed(1)})</span></td></tr>`;
      })
      .join("");
    const conservarSummaryHtml = conservarList.length
      ? `<div style="margin-top:8px;font-size:12px;"><strong>Conjunto X-Motor RAG recomendado a conservar (${conservarList.length}):</strong> ${conservarList.map((item) => {
          const tags = [];
          if (item.calidad_wins?.length) tags.push(`★ Calidad: ${item.calidad_wins.join(", ")}`);
          if (item.rapido_wins?.length) tags.push(`⚡ Rápido+Bueno: ${item.rapido_wins.join(", ")}`);
          return `<span class="badge badge-emerald" style="margin:2px 4px 2px 0;" title="${esc(tags.join(" | "))}">${esc(item.modelo_id)}</span>`;
        }).join("")}</div>`
      : "";
    winBox.innerHTML =
      `<div><strong>★ Ganador global RAG:</strong> <code>${esc(g.modelo_id)}</code> (Precisión ${Number(g.precision_pct || 0).toFixed(1)}% · Score ${Number(g.score_general || 0).toFixed(1)}/100 · Agil. ${Number(g.agilidad_pct || 0).toFixed(0)})` +
      (l ? ` · <strong>Mejor Idioma:</strong> <code>${esc(l.modelo_id)}</code> (${Number(l.idioma_pct || 0).toFixed(0)}%)` : "") +
      (c ? ` · <strong>Mejor Código/AST:</strong> <code>${esc(c.modelo_id)}</code> (${Number(c.codigo_pct || 0).toFixed(0)}%)` : "") +
      `</div>` + conservarSummaryHtml +
      (matrixRowsHtml ? `<details style="margin-top:8px;"><summary style="cursor:pointer;font-size:12px;font-weight:600;">Ver Matriz 9×2 (Mejor Calidad Pura vs. Mejor Rápido y Bueno por cada métrica)</summary><div class="table-wrap" style="margin-top:8px;"><table class="catalog-table" style="font-size:11.5px;"><thead><tr><th>Métrica</th><th>★ Mejor Calidad Pura</th><th>⚡ Mejor Rápido y Bueno</th></tr></thead><tbody>${matrixRowsHtml}</tbody></table></div></details>` : "");
    winBox.classList.remove("hidden");
  }

  function fmtEmbBlk(pct, latMs, fragS, tokS) {
    if (pct == null) return "--";
    const partes = [`${pct}%`];
    if (fragS != null) partes.push(`${Number(fragS).toFixed(1)} frag/s`);
    if (tokS != null) partes.push(`${Number(tokS).toFixed(0)} t/s`);
    else if (latMs != null) partes.push(`${Math.round(Number(latMs))} ms`);
    return partes.join(" · ");
  }

  function renderTarjetaEmbedding(ctx, m, winners, embWinners) {
    const { esc, formatTuningDateTime, renderMetricTileHtml, state } = ctx;
    const expandedSet = state.expandedEmbCards || (state.expandedEmbCards = new Set());
    const isExpanded = expandedSet.has(m.id);
    const af = m.afinamiento || {}, desg = af.precision_desglose || {};
    const job = state.calibrationJobs[m.id];
    const testing = job && job.estado === "probando", queued = job && job.estado === "en_cola";
    const errMsg = job && job.estado === "error" ? job.error : null;
    const hasScores = desg.tipo === "embedding", scoreGen = af.score_general;
    const isGlobal = winners.global?.modelo_id === m.id;
    const isLang = winners.idioma?.modelo_id === m.id && !isGlobal;
    const isCode = winners.codigo?.modelo_id === m.id && !isGlobal;
    const consEntry = (winners.conservar_ids || {})[m.id] || null;
    const badgesList = [];
    if (isGlobal) badgesList.push(`<span class="badge badge-emerald">★ Ganador RAG</span>`);
    if (isLang) badgesList.push(`<span class="badge badge-cyan">Mejor Idioma</span>`);
    if (isCode) badgesList.push(`<span class="badge badge-indigo">Mejor Código</span>`);
    if (consEntry?.rapido_wins?.length) badgesList.push(`<span class="badge badge-emerald">⚡ Rápido+Bueno (${consEntry.rapido_wins.length})</span>`);
    if (consEntry?.calidad_wins?.length && !isGlobal) badgesList.push(`<span class="badge badge-indigo">★ Calidad (${consEntry.calidad_wins.length})</span>`);
    const statusBadge = testing ? `<span class="badge badge-indigo">Probando ${job.paso}/${job.total_pasos}</span>` : queued ? `<span class="badge badge-cyan">En cola</span>` : errMsg ? `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>` : badgesList.length ? `<div style="display:flex;gap:4px;flex-wrap:wrap;justify-content:flex-end;">${badgesList.join("")}</div>` : `<span class="badge badge-muted">${hasScores ? "Evaluado" : "Sin tests aún"}</span>`;
    const liveProgress = testing ? `<div class="dl-progress-track"><div class="dl-progress-fill" style="width:${Math.min(100, Math.max(8, job.pct || 0))}%"></div></div><div class="muted-text">${esc(job.paso_texto || "Evaluando...")}</div>` : errMsg ? `<div class="muted-text" style="color:#fda4af;">${esc(errMsg)}</div>` : "";
    const tokSEst = hasScores && desg.emb_por_s ? Number(desg.tok_s_medio ?? (Number(desg.emb_por_s) * 120)) : null;
    const velMediaEmb = hasScores && desg.emb_por_s ? `${Number(desg.emb_por_s).toFixed(1)} frag/s${tokSEst != null ? ` (~${Math.round(tokSEst)} tok/s)` : ""}` : "--";
    const v2Emb = m.evaluacion_v2?.embedding || null;
    const v2Badge = v2Emb
      ? `<span class="badge badge-emerald" title="Calidad Pura v2_estricta (evaluacion_v2.db)">v2: ${Number(v2Emb.score_calidad_puro).toFixed(1)}%</span>`
      : "";
    const selSet = state.selectedTestModels || (state.selectedTestModels = new Set());
    const chkEmbHtml = `<input type="checkbox" class="phase2-model-chk" data-select-model="${esc(m.id)}" ${selSet.has(m.id) ? "checked" : ""} aria-label="Seleccionar ${esc(m.id)} para lanzar pruebas v2" style="margin-right:8px;margin-top:3px;cursor:pointer;" />`;

    if (!isExpanded) {
      return `<div class="card phase4-card phase4-card-collapsed ${v2Emb || hasScores ? "phase4-card-complete" : "phase4-card-untouched"} ${state.selectedDetailModelId === m.id ? "phase4-card-selected" : ""}" data-emb-toggle="${esc(m.id)}" title="Clic para expandir métricas">
        <div class="row-between" style="align-items:flex-start;">
          <div style="display:flex;align-items:flex-start;">
            ${chkEmbHtml}
            <div>
              <strong style="font-size:14.5px;">${esc(m.id)}</strong>
              <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(2)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
            </div>
          </div>
          <div style="display:flex;gap:4px;align-items:center;">${v2Badge}${statusBadge}<span class="muted-text" style="font-size:11px;">&#9662;</span></div>
        </div>
        <div class="phase4-compact-score">${v2Emb ? `<strong>Calidad v2: ${Number(v2Emb.score_calidad_puro).toFixed(1)}/100</strong>` : hasScores && scoreGen != null ? `<span class="muted-text">Archivo v1: ${Number(scoreGen).toFixed(1)}/100</span>` : `<span class="muted-text">Calidad v2: --/100</span>`} <span class="badge badge-muted">Temp: N/A (determinista)</span></div>
        <div class="phase4-param-pills">
          <span class="param-chip badge-muted">Top-1 ${v2Emb ? `${v2Emb.top1_pct}%` : (hasScores && desg.top1_pct != null ? `${desg.top1_pct}%` : "--")}</span>
          <span class="param-chip badge-muted">HN ${v2Emb ? `${v2Emb.hard_negatives_pct}%` : "--"}</span>
          <span class="param-chip badge-muted">P95 ${v2Emb ? `${Math.round(Number(v2Emb.latencia_p95_ms))} ms` : (hasScores && desg.latencia_p95_ms ? `${Math.round(Number(desg.latencia_p95_ms))} ms` : "--")}</span>
          <span class="param-chip badge-muted">Vel. Media ${v2Emb ? `${Number(v2Emb.frag_por_s).toFixed(1)} frag/s` : esc(velMediaEmb)}</span>
        </div>
        ${liveProgress}
      </div>`;
    }

    return `<div class="card phase4-card ${v2Emb || hasScores ? "phase4-card-complete" : "phase4-card-untouched"} ${state.selectedDetailModelId === m.id ? "phase4-card-selected" : ""}" data-model-detail="${esc(m.id)}">
      <div class="row-between" style="align-items:flex-start;">
        <div style="display:flex;align-items:flex-start;">
          ${chkEmbHtml}
          <div><strong style="font-size:14.5px;">${esc(m.id)}</strong><div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb).toFixed(2)} GB · Afinamiento: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div></div>
        </div>
        <div style="display:flex;gap:4px;align-items:center;">${v2Badge}${statusBadge}<button type="button" class="btn btn-ghost btn-xs" data-action="emb-collapse" data-model="${esc(m.id)}">&#9652; Comprimir</button></div>
      </div>
      ${liveProgress}
      <div class="phase4-scores">
        ${renderMetricTileHtml("Top-1", hasScores ? desg.top1_pct : null, hasScores && desg.top1_pct != null ? `${desg.top1_pct}%` : "--", "pct", embWinners, "top1")}
        ${renderMetricTileHtml("Recall@3", hasScores ? desg.recall3_pct : null, hasScores && desg.recall3_pct != null ? `${desg.recall3_pct}%` : "--", "pct", embWinners, "recall3")}
        ${renderMetricTileHtml("Recall@5", hasScores ? desg.recall5_pct : null, hasScores && desg.recall5_pct != null ? `${desg.recall5_pct}%` : "--", "pct", embWinners, "recall5")}
        ${renderMetricTileHtml("MRR", hasScores ? desg.mrr_pct : null, hasScores && desg.mrr_pct != null ? `${desg.mrr_pct}%` : "--", "pct", embWinners, "mrr")}
        ${renderMetricTileHtml("nDCG@5", hasScores ? desg.ndcg5_pct : null, hasScores && desg.ndcg5_pct != null ? `${desg.ndcg5_pct}%` : "--", "pct", embWinners, "ndcg5")}
        ${renderMetricTileHtml("Robustez", hasScores ? desg.robustez_pct : null, hasScores && desg.robustez_pct != null ? fmtEmbBlk(desg.robustez_pct, desg.robustez_lat_ms, desg.robustez_frag_s, desg.robustez_tok_s) : "--", "pct", embWinners, "robustez")}
        ${renderMetricTileHtml("Score General", hasScores ? scoreGen : null, hasScores && scoreGen != null ? `${Number(scoreGen).toFixed(1)}/100` : "--", "pct", embWinners, "score")}
        ${renderMetricTileHtml("Idioma", hasScores ? desg.idioma_pct : null, hasScores && desg.idioma_pct != null ? fmtEmbBlk(desg.idioma_pct, desg.idioma_lat_ms, desg.idioma_frag_s, desg.idioma_tok_s) : "--", "pct", embWinners, "idioma")}
        ${renderMetricTileHtml("Código AST", hasScores ? desg.codigo_pct : null, hasScores && desg.codigo_pct != null ? fmtEmbBlk(desg.codigo_pct, desg.codigo_lat_ms, desg.codigo_frag_s, desg.codigo_tok_s) : "--", "pct", embWinners, "codigo")}
        ${renderMetricTileHtml("Vel. Media", hasScores ? desg.emb_por_s : null, velMediaEmb, "emb_s", embWinners, "emb_s")}
        ${renderMetricTileHtml("Dimensiones", null, hasScores && desg.dimensiones ? `${desg.dimensiones}d` : "Sin calcular", "pct", null, "dim")}
        ${renderMetricTileHtml("Margen coseno", null, hasScores && desg.margen_coseno != null ? Number(desg.margen_coseno).toFixed(3) : "Sin calcular", "pct", null, "margen")}
        ${renderMetricTileHtml("Latencia P50", null, hasScores && desg.latencia_p50_ms ? `${Math.round(Number(desg.latencia_p50_ms))} ms` : "Sin calcular", "pct", null, "p50")}
        ${renderMetricTileHtml("Latencia P95", null, hasScores && desg.latencia_p95_ms ? `${Math.round(Number(desg.latencia_p95_ms))} ms` : "Sin calcular", "pct", null, "p95")}
      </div>
      <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:6px;">
        <button type="button" class="btn btn-primary btn-sm btn-phase4-auto-emb" data-action="emb-auto" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;">${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (2 en 1)"}</button>
        <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate-emb" data-action="emb-calibrate" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>${hasScores ? "Repetir Tests de Embedding" : "Tests de Embedding"}</button>
        <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep-emb" data-action="emb-sweep" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>Barrido llama.cpp</button>
      </div>
      <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-detail-emb" data-action="emb-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Abrir ficha maestra y detalle completo &rarr;</button>
    </div>`;
  }

  function wireEmbFilterControls(ctx, reRender, allEmbsFn) {
    const { $, esc, state } = ctx;
    if (state._embFiltersWired) return;
    if (!$("btn-emb-apply-filter")) return;
    state._embFiltersWired = true;
    const readFilters = () => {
      const metrica = $("emb-filter-metrica")?.value || "";
      const valRaw = String($("emb-filter-val")?.value ?? "").trim();
      const valNum = metrica !== "id" && valRaw !== "" ? Number(valRaw) : null;
      state.embFilters = {
        estado: $("emb-filter-estado")?.value || "all",
        metrica,
        op: $("emb-filter-op")?.value || "gte",
        val: valNum != null && !Number.isNaN(valNum) ? valNum : null,
        valTexto: valRaw,
        sort: $("emb-sort-metrica")?.value || "score",
        dir: $("emb-sort-dir")?.value || "desc",
      };
    };
    $("emb-filter-metrica")?.addEventListener("change", () => {
      const met = $("emb-filter-metrica")?.value || "";
      const opEl = $("emb-filter-op");
      const valEl = $("emb-filter-val");
      if (met === "id") {
        if (opEl && opEl.value !== "eq" && opEl.value !== "like" && opEl.value !== "contains") opEl.value = "like";
        if (valEl) valEl.placeholder = "Nombre o ID (admite %)";
      } else {
        if (opEl && (opEl.value === "like" || opEl.value === "contains")) opEl.value = "gte";
        if (valEl) valEl.placeholder = "Valor o nombre (% comodín)";
      }
    });
    $("emb-filter-val")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        readFilters();
        reRender();
      }
    });
    $("btn-emb-apply-filter")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("btn-emb-apply-sort")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("emb-filter-estado")?.addEventListener("change", () => { readFilters(); reRender(); });
    $("btn-emb-clear-filters")?.addEventListener("click", () => {
      if ($("emb-filter-estado")) $("emb-filter-estado").value = "all";
      if ($("emb-filter-metrica")) $("emb-filter-metrica").value = "";
      if ($("emb-filter-op")) $("emb-filter-op").value = "gte";
      if ($("emb-filter-val")) {
        $("emb-filter-val").value = "";
        $("emb-filter-val").placeholder = "Valor o nombre (% comodín)";
      }
      if ($("emb-sort-metrica")) $("emb-sort-metrica").value = "score";
      if ($("emb-sort-dir")) $("emb-sort-dir").value = "desc";
      state.embFilters = { estado: "all", metrica: "", op: "gte", val: null, valTexto: "", sort: "score", dir: "desc" };
      reRender();
    });
    $("btn-emb-compute-hybrids")?.addEventListener("click", () => {
      state._embHybridsLoaded = true;
      renderStacksHibridos($, esc, allEmbsFn());
    });
  }

  function renderPhase4EmbeddingsGrid(ctx, modelosApi, bus) {
    const { $, computeMetricWinners, esc, openModelDetailInspector, showToast, state } = ctx;
    const grid = $("phase4-embeddings-grid");
    if (!grid) return;
    const allEmbsFn = () => state.models.filter((m) => m.en_disco && m.categoria === "embedding");
    const reRender = () => renderPhase4EmbeddingsGrid(ctx, modelosApi, bus);
    wireEmbFilterControls(ctx, reRender, allEmbsFn);

    const allEmbs = allEmbsFn();
    const dlEmb = $("emb-model-names-datalist");
    if (dlEmb) {
      const opts = [];
      const vistos = new Set();
      for (const m of allEmbs) {
        if (m.id && !vistos.has(m.id)) {
          vistos.add(m.id);
          opts.push(`<option value="${esc(m.id)}"></option>`);
        }
        if (m.nombre_legible && !vistos.has(m.nombre_legible)) {
          vistos.add(m.nombre_legible);
          opts.push(`<option value="${esc(m.nombre_legible)}"></option>`);
        }
      }
      dlEmb.innerHTML = opts.join("");
    }
    const winners = state.embWinners || {};
    renderGanadorEmbeddings($("phase4-emb-winner"), esc, winners);
    // Carga diferida: solo calcula combinaciones 2x/3x cuando el usuario pulse "Recalcular stacks 2x y 3x"
    if (state._embHybridsLoaded) {
      renderStacksHibridos($, esc, allEmbs);
    }
    if (!allEmbs.length) {
      grid.innerHTML = `<div class="muted-text">No hay motores de embeddings en disco. Descárgalos en la Fase 1 para probarlos.</div>`;
      return;
    }
    const embs = filtrarYOrdenarEmbeddings(allEmbs, state);
    if (!embs.length) {
      grid.innerHTML = `<div class="muted-text">Ningún embedding cumple los filtros actuales. Pulsa «Limpiar» para ver los ${allEmbs.length} disponibles.</div>`;
      return;
    }
    const isEmb = (x) => x.afinamiento?.precision_desglose?.tipo === "embedding";
    const embWinners = computeMetricWinners(allEmbs, {
      top1: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.top1_pct : null),
      recall3: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.recall3_pct : null),
      mrr: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.mrr_pct : null),
      score: (x) => (isEmb(x) ? x.afinamiento.score_general : null),
      idioma: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.idioma_pct : null),
      codigo: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.codigo_pct : null),
      emb_s: (x) => (isEmb(x) ? x.afinamiento.precision_desglose.emb_por_s : null),
    });
    grid.innerHTML = embs.map((m) => renderTarjetaEmbedding(ctx, m, winners, embWinners)).join("");
    global.GuarIdAActions.delegateActions(grid, {
      "emb-collapse": (btn) => {
        const mid = btn.getAttribute("data-model");
        if (mid && state.expandedEmbCards) state.expandedEmbCards.delete(mid);
        reRender();
      },
      "emb-detail": (btn) => { const mid = btn.getAttribute("data-model"); if (mid) openModelDetailInspector(mid); },
      "emb-auto": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando Embeddings v2 (v2_estricta) para '${mid}'...`, "info");
        await modelosApi.runV2Embedding(mid, { async: true });
        bus.emit("calibration:poll");
      },
      "emb-calibrate": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando batería Embeddings v2 (Hard Negatives + código) de '${mid}'...`, "info");
        await modelosApi.runV2Embedding(mid, { async: true });
        bus.emit("calibration:poll");
      },
      "emb-sweep": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando barrido llama-bench (-embd 1) de '${mid}'...`, "info");
        await modelosApi.sweepModel(mid);
        bus.emit("calibration:poll");
      },
    }, { key: "phase4-embeddings-grid", showToast });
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
      key: "phase4-embeddings-toggle",
      attr: "data-emb-toggle",
      autoDisable: false,
      defaultHandler: (card, ev) => {
        if (ev?.target?.closest?.("input, button")) return;
        if (String(window.getSelection?.()?.toString?.() || "").trim()) return;
        const mid = card.getAttribute("data-emb-toggle");
        if (!mid) return;
        const set = state.expandedEmbCards || (state.expandedEmbCards = new Set());
        set.add(mid);
        reRender();
      },
    });
    global.GuarIdAActions.delegateActions(grid, {}, {
      key: "phase4-embeddings-cards",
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
    return {
      renderPhase4EmbeddingsGrid: () => renderPhase4EmbeddingsGrid(ctx, modelosApi, bus),
    };
  }

  global.GuarIdAAfinamientoEmbeddings = { crear, filtrarYOrdenarEmbeddings };
})(window);
