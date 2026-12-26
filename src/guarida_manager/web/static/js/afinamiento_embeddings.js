/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de la rejilla de tests RAG de Embeddings (Fase 2). */
(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      state,
      api,
      buildEvalSummaryText,
      classifyMetric5Tier,
      computeMetricWinners,
      esc,
      formatTuningDateTime,
      getMetricWinnerState,
      openModelDetailInspector,
      renderMetricTileHtml,
      setRightActivityVisible,
      showToast,
    } = ctx;
    const modelosApi = ctx.modelosApi || global.GuarIdAModelosApi.createModelosApi(api);
    const bus = ctx.bus || global.GuarIdAEvents.bus;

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
          const conservarList = Object.values(winners.conservar_ids || {});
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
          if (consEntry?.calidad_wins?.length && hasScores) winnerReasons.push(`★ Mejor Calidad en: ${consEntry.calidad_wins.join(", ")}`);
          if (consEntry?.rapido_wins?.length && hasScores) winnerReasons.push(`⚡ Mejor Rápido+Bueno en: ${consEntry.rapido_wins.join(", ")}`);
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
                <button type="button" class="btn btn-primary btn-sm btn-phase4-auto-emb" data-action="emb-auto" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} style="flex:1;" title="Ejecuta en orden óptimo: 1) Barrido llama.cpp -> 2) Tests de Embedding (RAG)">
                  ${testing ? `Probando (${job.paso}/${job.total_pasos})...` : queued ? "En cola..." : "⚡ Auto (2 en 1)"}
                </button>
                <button type="button" class="btn btn-outline btn-sm btn-phase4-calibrate-emb" data-action="emb-calibrate" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""}>
                  ${hasScores ? "Repetir Tests de Embedding" : "Tests de Embedding"}
                </button>
                <button type="button" class="btn btn-outline btn-sm btn-phase4-sweep-emb" data-action="emb-sweep" data-model="${esc(m.id)}" ${testing || queued ? "disabled" : ""} title="Ejecuta barrido empírico real de llama.cpp (ngl, batch, KV, ctx) en este equipo">
                  Barrido llama.cpp
                </button>
              </div>
              <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-detail-emb" data-action="emb-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Ver guía y detalle completo &rarr;</button>
            </div>
          `;
        })
        .join("");

      window.GuarIdAActions.delegateActions(
        grid,
        {
          "emb-detail": (btn) => {
            const mid = btn.getAttribute("data-model");
            if (mid) openModelDetailInspector(mid);
          },
          "emb-auto": async (btn) => {
            const mid = btn.getAttribute("data-model");
            showToast(`Iniciando Auto 2-en-1 para '${mid}' (Barrido -> Tests Embedding)...`, "info");
            setRightActivityVisible(true, false);
            await modelosApi.autoCalibrate(mid, { nivel: $("phase4-benchmark-level")?.value || "quick" });
            bus.emit("calibration:poll");
          },
          "emb-calibrate": async (btn) => {
            const mid = btn.getAttribute("data-model");
            showToast(`Iniciando tests RAG de '${mid}'...`, "info");
            await modelosApi.calibrateEmbeddings([mid], { nivel: $("phase4-benchmark-level")?.value || "quick" });
            bus.emit("calibration:poll");
          },
          "emb-sweep": async (btn) => {
            const mid = btn.getAttribute("data-model");
            showToast(`Iniciando barrido llama-bench (-embd 1) de '${mid}'...`, "info");
            await modelosApi.sweepModel(mid);
            bus.emit("calibration:poll");
          },
        },
        { key: "phase4-embeddings-grid", showToast }
      );
      window.GuarIdAActions.delegateActions(
        grid,
        {},
        {
          key: "phase4-embeddings-cards",
          attr: "data-model-detail",
          autoDisable: false,
          defaultHandler: (card, ev) => {
            if (ev.target && ev.target.closest && ev.target.closest("button")) return;
            const mid = card.getAttribute("data-model-detail");
            if (mid) openModelDetailInspector(mid);
          },
        }
      );
    }

    return { renderPhase4EmbeddingsGrid };
  }

  global.GuarIdAAfinamientoEmbeddings = { crear };
})(window);
