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
      case "seguridad": {
        const s = desg.seguridad_pct ?? esp.especialidades_scores?.seguridad_revisor ?? m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct;
        return s != null ? Number(s) : null;
      }
      case "ttft_ms": return desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
      case "tamano_gb": return m.tamano_gb != null ? Number(m.tamano_gb) : null;
      case "esp_global": return esp.score_global != null ? Number(esp.score_global) : null;
      case "fecha": return af.fecha_afinamiento ? new Date(af.fecha_afinamiento).getTime() : null;
      case "id": return String(m.id || "").toLowerCase();
      default: return null;
    }
  }

  function coincideTextoLikeOIgual(valor, patron, op) {
    const t = String(valor || "").trim().toLowerCase();
    const q = String(patron || "").trim().toLowerCase();
    if (!q) return true;
    if (op === "eq") return t === q;
    // LIKE (contiene): admite comodines SQL '%' y '*' ademas de subcadena directa
    if (q.includes("%") || q.includes("*")) {
      const escaped = q.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/[%*]+/g, ".*");
      return new RegExp(`^${escaped}$`, "i").test(t);
    }
    return t.includes(q);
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
      if (f.metrica === "id") {
        const q = String(f.valTexto ?? f.val ?? "").trim();
        if (q) {
          const okId = coincideTextoLikeOIgual(m.id, q, f.op);
          const okNom = coincideTextoLikeOIgual(m.nombre_legible, q, f.op);
          if (!okId && !okNom) return false;
        }
      } else if (f.metrica && f.val != null && !Number.isNaN(f.val)) {
        const mv = extraerMetricaGen(m, f.metrica);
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
    const hasCam = Boolean(m.evaluacion_v2?.cam || m.cam_ficha?.temperatura_precision != null);
    const espResPre = m.especialidades_resumen;
    const espScoresPre = espResPre?.especialidades_scores || {};
    const creatTilesPre = ctx.ESP_CREATIVAS_TILES || window.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
    const tecCount = ESP_TILES.filter(([id]) => espScoresPre[id] != null).length;
    const creatCount = creatTilesPre.filter(([id]) => espScoresPre[id] != null).length;
    const allThreeDone = hasLlama && hasCam && tecCount >= ESP_TILES.length && creatCount >= creatTilesPre.length;
    const nothingDone = !hasLlama && prec == null && !hasCam && tecCount === 0 && creatCount === 0;
    const cardStatusCls = allThreeDone ? "phase4-card-complete" : nothingDone ? "phase4-card-untouched" : "";
    const speedTier = hasLlama ? classifyGenerativeSpeed(af.tok_s_medido) : null;
    const scoreTier = classifyScoreGeneral(scoreGen);
    const segPct = desg.seguridad_pct ?? espScoresPre.seguridad_revisor ?? m.cam_ficha?.seguridad_fiabilidad?.seguridad_score_pct;
    const secTier = classifySecurityPct(segPct);
    const camHoldoutPct = m.evaluacion_v2?.cam?.holdout_score_fiable ?? m.cam_ficha?.cam_holdout_pct ?? desg.cam_holdout_pct;
    const ttftTier = classifyTtftMs(desg.ttft_p95_ms);
    const selectedCls = state.selectedDetailModelId === m.id ? "phase4-card-selected" : "";

    const ttftMsVal = desg.ttft_p95_ms != null && Number(desg.ttft_p95_ms) > 0 ? Number(desg.ttft_p95_ms) : null;
    const ttftFmt = ttftMsVal != null ? (ttftMsVal >= 1000 ? `${(ttftMsVal / 1000).toFixed(1)} s` : `${Math.round(ttftMsVal)} ms`) : "";
    const tokSVal = hasLlama ? Number(af.tok_s_medido) : null;
    const camValidado = m.evaluacion_v2?.cam?.es_valido_ranking ?? m.cam_ficha?.cam_validado ?? desg.cam_validado;
    const ramMbVal = desg.ram_pico_mb != null && Number(desg.ram_pico_mb) > 0 ? Number(desg.ram_pico_mb) : null;
    const ctxFisico = af.ctx_size != null && Number(af.ctx_size) > 0 ? Number(af.ctx_size) : null;
    const ctxUtil = desg.contexto_efectivo_tokens != null && Number(desg.contexto_efectivo_tokens) > 0 ? Number(desg.contexto_efectivo_tokens) : null;
    const modoEv = desg.modo_evidencia || m.evaluacion_v2?.modo_evidencia || null;
    const evidenciaBadgeHtml = modoEv === "certificacion_completa"
      ? `<span class="param-chip badge-emerald" title="Examen completo: evaluado en los 10 niveles con 3 preguntas distintas por nivel (k=3). Fiable para decidir si conservar este modelo.">Certificado k=3</span>`
      : modoEv === "mixto"
        ? `<span class="param-chip badge-amber" title="Algunas especialidades pasaron examen completo (k=3) y otras solo cribado rápido (k=2).">Evidencia mixta</span>`
        : modoEv === "escalera_adaptativa"
          ? `<span class="param-chip badge-cyan" title="Prueba rápida de descarte (k=2): 2 preguntas por nivel y frena tras 2 niveles fallados seguidos.">Cribado k=2</span>`
          : "";
    const paramPillsHtml = (secTier || camHoldoutPct != null || ttftTier || tokSVal != null || ctxFisico != null || ramMbVal != null)
      ? `<div class="phase4-param-pills">
           ${secTier ? `<span class="param-chip ${secTier.cls}" title="Capacidad para detectar vulnerabilidades, fugas y trampas de seguridad (prueba Revisor de las 16 Técnicas)">Seguridad ${Number(segPct).toFixed(0)}%</span>` : ""}
           ${camHoldoutPct != null ? `<span class="param-chip ${camValidado === false ? "badge-amber" : "badge-indigo"}" title="${camValidado === false ? "Aviso: el examen sorpresa (Hold-out) no alcanzó el 50 %; GuarIdA protege tus resultados usando temperaturas base seguras" : "Nota del examen sorpresa (Hold-out) con preguntas nuevas para confirmar que la temperatura elegida funciona de verdad"}">CAM Hold-out ${Number(camHoldoutPct).toFixed(0)}%${camValidado === false ? " ⚠" : ""}</span>` : ""}
           ${ttftTier ? `<span class="param-chip ${ttftTier.cls}" title="Espera inicial real (TTFT P95): cuánto tarda el modelo en empezar a escribir la primera palabra">${esc(ttftTier.label)}${ttftFmt ? ` (${ttftFmt})` : ""}</span>` : ""}
           ${tokSVal != null ? `<span class="param-chip ${speedTier ? speedTier.cls : "badge-muted"}" title="Velocidad media escribiendo respuestas (tokens por segundo; ~15–20 tok/s equivale a lectura cómoda en tiempo real)">Vel. Media ${tokSVal.toFixed(1)} tok/s</span>` : ""}
           ${ctxFisico != null ? `<span class="param-chip badge-muted" title="Memoria de texto configurada en tu PC: ${ctxFisico} tokens (~${Math.round(ctxFisico * 0.75)} palabras)${ctxUtil ? ` · Contexto útil verificado sin despistarse en texto largo: ~${ctxUtil} tokens` : ""}">Ctx ${ctxFisico}${ctxUtil ? ` (útil ~${ctxUtil})` : ""}</span>` : ""}
           ${ramMbVal != null ? `<span class="param-chip badge-muted" title="Memoria RAM real máxima que usó tu ordenador para ejecutar este modelo durante las pruebas">RAM ${(ramMbVal / 1024).toFixed(1)} GB</span>` : ""}
         </div>`
      : `<div class="muted-text" style="font-size:11.5px;">Sin métricas de seguridad/velocidad aún</div>`;

    const mkStageBadge = (label, ok, partialText = null, helpTxt = "") => ok
      ? `<span class="param-chip badge-emerald" title="${esc(helpTxt || `${label}: completado`)}">${esc(label)} ✓</span>`
      : partialText
        ? `<span class="param-chip badge-amber" title="${esc(helpTxt || `${label}: parcial`)}">${esc(label)} ${esc(partialText)}</span>`
        : `<span class="param-chip badge-muted" title="${esc(helpTxt || `${label}: pendiente`)}">${esc(label)}: Pendiente</span>`;
    const stageBadgesHtml = `<div class="phase4-param-pills" style="margin-top:4px;">
      ${mkStageBadge("HW", hasLlama, null, "Fase 1 · Ajuste físico de velocidad y memoria a tu ordenador")}
      ${mkStageBadge("CAM v2", hasCam && camValidado !== false, hasCam && camValidado === false ? "⚠ Hold-out" : null, hasCam && camValidado === false ? "Fase 2 · El examen sorpresa no se superó; se usan temperaturas base seguras" : "Fase 2 · Ajuste automático de temperatura confirmado en examen sorpresa")}
      ${mkStageBadge("16 Téc", ESP_TILES.length > 0 && tecCount >= ESP_TILES.length, tecCount > 0 ? `${tecCount}/${ESP_TILES.length}` : null, "Fase 3 · 16 pruebas técnicas prácticas (pesan el 75 % del Score v2)")}
      ${mkStageBadge("10 Creat", creatTilesPre.length > 0 && creatCount >= creatTilesPre.length, creatCount > 0 ? `${creatCount}/${creatTilesPre.length}` : null, "Fase 4 · 10 pruebas creativas y de criterio humano (pesan el 25 % del Score v2)")}
      ${evidenciaBadgeHtml}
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

    const tecMediaTxt = desg.score_tecnicas_pct != null ? `16 Téc: ${Number(desg.score_tecnicas_pct).toFixed(1)}%` : "";
    const creMediaTxt = desg.score_creativas_pct != null ? `10 Creat: ${Number(desg.score_creativas_pct).toFixed(1)}%` : "";
    const gruposTxt = [tecMediaTxt, creMediaTxt].filter(Boolean).join(" · ");
    const formulaSub = desg.formula_score_v2 || "0.75×Téc + 0.25×Creat";
    const heroScoreHtml = scoreGen != null && scoreTier
      ? `<div class="phase4-hero-score" title="Nota global ponderada: 75 % pruebas técnicas + 25 % pruebas creativas/humanas. Los 4 indicadores clave ya están incluidos dentro de las 16 técnicas.">
           <div class="phase4-hero-score-top">
             <span class="phase4-hero-score-val">Score v2: ${Number(scoreGen).toFixed(1)}/100</span>
             <span class="param-chip ${scoreTier.cls}">${esc(scoreTier.label)}</span>
           </div>
           <div class="muted-text" style="font-size:10.5px;margin-top:2px;">Ponderado (${esc(formulaSub)})${gruposTxt ? ` · ${esc(gruposTxt)}` : ""}</div>
           <div class="phase4-score-track"><div class="phase4-score-fill" style="width:${Math.min(100, Math.max(3, Number(scoreGen)))}%;background:${scoreTier.color};"></div></div>
         </div>`
      : `<div class="phase4-hero-score"><div class="phase4-hero-score-top"><span class="muted-text">Score v2: Sin calcular</span><span class="badge badge-muted">Sin evaluar</span></div><div class="muted-text" style="font-size:10.5px;margin-top:2px;">Evaluación <code>v2_estricta</code> (75 % Pruebas Técnicas · 25 % Creativas)</div></div>`;

    const isClinico = m.categoria === "clinico" || (desg.clinico_pct != null && desg.codigo_pct == null);
    const codeLabel = isClinico ? "Razonamiento clínico" : "Código (Tests)";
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
        <div class="muted-text" style="font-size:10.5px;font-weight:700;margin-top:6px;letter-spacing:0.03em;text-transform:uppercase;" title="Resumen rápido de 4 aspectos clave extraídos de las 16 Pruebas Técnicas; ya forman parte del Score v2 (no se suman aparte)">Indicadores clave (resumen de 16 Técnicas · ya cuentan en Score v2)</div>
        <div class="phase4-scores" style="margin-top:4px;">
          ${renderMetricTileHtml("Consistencia", desg.consistencia_media_pct, desg.consistencia_media_pct != null ? `${Math.round(Number(desg.consistencia_media_pct))}%${desg.nivel_techo_medio != null ? ` · L${Number(desg.nivel_techo_medio).toFixed(1)}` : ""}` : "--", "pct", genWinners, "prec")}
          ${renderMetricTileHtml("JSON Estricto", desg.json_pct, desg.json_pct != null ? `${Math.round(Number(desg.json_pct))}%` : "--", "pct", genWinners, "json")}
          ${renderMetricTileHtml(codeLabel, codeVal, codeVal != null ? `${Number(codeVal).toFixed(1)}%` : "--", "pct", genWinners, "code")}
          ${renderMetricTileHtml("Fidelidad", desg.factual_pct, desg.factual_pct != null ? `${Math.round(Number(desg.factual_pct))}%` : "--", "pct", genWinners, "factual")}
        </div>
        <div class="muted-text" style="font-size:10.5px;font-weight:700;margin-top:6px;letter-spacing:0.03em;text-transform:uppercase;">16 Técnicas (75 % del Score v2)</div>
        <div class="phase4-scores" style="margin-top:4px;">${espTilesHtml}</div>
        ${creatTilesHtml ? `<div class="muted-text" style="font-size:10.5px;font-weight:700;margin-top:6px;letter-spacing:0.03em;text-transform:uppercase;">10 Creativas / Humanas (25 % del Score v2)</div><div class="phase4-scores" style="margin-top:4px;">${creatTilesHtml}</div>` : ""}
        <div class="muted-text" style="font-size:11px;margin-top:6px;">Selecciona este modelo con su casilla superior y elige las pruebas en el <strong>Lanzador de pruebas por selección</strong>.</div>
        ${affRowsHtml}
        <button type="button" class="btn btn-ghost btn-xs phase4-card-hint btn-phase4-open-detail" data-action="gen-detail" data-model="${esc(m.id)}" style="width:100%;justify-content:flex-end;margin-top:4px;">Abrir ficha detallada, consejos y fallos &rarr;</button>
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
        const modo = $("launch-v2-mode")?.value || "escalera_adaptativa";
        const perfilHw = $("launch-hw-profile")?.value || "estandar";
        const objetivoHw = $("launch-hw-objective")?.value || "equilibrado";
        showToast(`Iniciando Auto v2 (${modo} · HW ${perfilHw}) para '${mid}'...`, "info");
        if (typeof modelosApi.runV2Auto === "function") {
          await modelosApi.runV2Auto(mid, { modo_ejecucion: modo, incluir_barrido_hw: true, perfil_barrido: perfilHw, objetivo_scoring: objetivoHw, async: true });
        } else {
          await modelosApi.autoCalibrate(mid, { modo_cam: "rapido" });
        }
        bus.emit("calibration:poll");
      },
      "gen-cam": async (btn) => {
        const mid = btn.getAttribute("data-model");
        showToast(`Iniciando calibración CAM v2 (3 regímenes) para '${mid}'...`, "info");
        if (typeof modelosApi.runV2Cam === "function") {
          await modelosApi.runV2Cam(mid, { async: true });
        } else {
          await modelosApi.calibrateCam(mid, "rapido");
        }
        bus.emit("calibration:poll");
      },
      "gen-specialties-all": async (btn) => {
        const mid = btn.getAttribute("data-model");
        const modo = $("launch-v2-mode")?.value || "escalera_adaptativa";
        showToast(`Iniciando 26 Especialidades v2 (${modo}) para '${mid}'...`, "info");
        if (typeof modelosApi.runV2Specialties === "function") {
          await modelosApi.runV2Specialties(mid, { grupo: "todas", modo_ejecucion: modo, async: true });
        } else {
          await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "auto" });
        }
        bus.emit("calibration:poll");
      },
      "gen-specialties": async (btn) => {
        const mid = btn.getAttribute("data-model");
        const modo = $("launch-v2-mode")?.value || "escalera_adaptativa";
        showToast(`Iniciando 16 Técnicas v2 (${modo}) para '${mid}'...`, "info");
        if (typeof modelosApi.runV2Specialties === "function") {
          await modelosApi.runV2Specialties(mid, { grupo: "tecnicas", modo_ejecucion: modo, async: true });
        } else {
          await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "tecnicas" });
        }
        bus.emit("calibration:poll");
      },
      "gen-creative": async (btn) => {
        const mid = btn.getAttribute("data-model");
        const modo = $("launch-v2-mode")?.value || "escalera_adaptativa";
        showToast(`Iniciando 10 Creativas v2 (${modo}) para '${mid}'...`, "info");
        if (typeof modelosApi.runV2Specialties === "function") {
          await modelosApi.runV2Specialties(mid, { grupo: "creativas", modo_ejecucion: modo, async: true });
        } else {
          await modelosApi.evaluateSpecialties(mid, { capa: "standard", modo: "creativas" });
        }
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
      const metrica = $("gen-filter-metrica")?.value || "";
      const valRaw = String($("gen-filter-val")?.value ?? "").trim();
      const valNum = metrica !== "id" && valRaw !== "" ? Number(valRaw) : null;
      state.genFilters = {
        estado: $("gen-filter-estado")?.value || "all",
        metrica,
        op: $("gen-filter-op")?.value || "gte",
        val: valNum != null && !Number.isNaN(valNum) ? valNum : null,
        valTexto: valRaw,
        sort: $("gen-sort-metrica")?.value || "score",
        dir: $("gen-sort-dir")?.value || "desc",
      };
    };
    $("gen-filter-metrica")?.addEventListener("change", () => {
      const met = $("gen-filter-metrica")?.value || "";
      const opEl = $("gen-filter-op");
      const valEl = $("gen-filter-val");
      if (met === "id") {
        if (opEl && opEl.value !== "eq" && opEl.value !== "like" && opEl.value !== "contains") opEl.value = "like";
        if (valEl) valEl.placeholder = "Nombre o ID (admite %)";
      } else {
        if (opEl && (opEl.value === "like" || opEl.value === "contains")) opEl.value = "gte";
        if (valEl) valEl.placeholder = "Valor o nombre (% comodín)";
      }
    });
    $("gen-filter-val")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        readFilters();
        reRender();
      }
    });
    $("btn-gen-apply-filter")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("btn-gen-apply-sort")?.addEventListener("click", () => { readFilters(); reRender(); });
    $("gen-filter-estado")?.addEventListener("change", () => { readFilters(); reRender(); });
    $("btn-gen-clear-filters")?.addEventListener("click", () => {
      if ($("gen-filter-estado")) $("gen-filter-estado").value = "all";
      if ($("gen-filter-metrica")) $("gen-filter-metrica").value = "";
      if ($("gen-filter-op")) $("gen-filter-op").value = "gte";
      if ($("gen-filter-val")) {
        $("gen-filter-val").value = "";
        $("gen-filter-val").placeholder = "Valor o nombre";
      }
      if ($("gen-sort-metrica")) $("gen-sort-metrica").value = "score";
      if ($("gen-sort-dir")) $("gen-sort-dir").value = "desc";
      state.genFilters = { estado: "all", metrica: "", op: "gte", val: null, valTexto: "", sort: "score", dir: "desc" };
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
      state._affinityLoadedOnce = true;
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
    $("phase2-affinity-card")?.addEventListener("guarida:section-expanded", () => {
      if (!state._affinityLoadedOnce) {
        state._affinityLoadedOnce = true;
        void cargarGuardados();
      }
    });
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
        state._affinityLoadedOnce = true;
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
    // Carga diferida: no consulta /api/evaluation/b2-matrix hasta que el usuario pulse Cargar guardados o Evaluar TODOS.
    if (Array.isArray(state.affinityAll) && state.affinityAll.length) {
      renderAffinityMatrixGlobal($, esc, state.affinityAll);
    }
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
    const dlNames = $("gen-model-names-datalist");
    if (dlNames) {
      const opts = [];
      const vistos = new Set();
      for (const m of todosLocales) {
        if (m.id && !vistos.has(m.id)) {
          vistos.add(m.id);
          opts.push(`<option value="${esc(m.id)}"></option>`);
        }
        if (m.nombre_legible && !vistos.has(m.nombre_legible)) {
          vistos.add(m.nombre_legible);
          opts.push(`<option value="${esc(m.nombre_legible)}"></option>`);
        }
      }
      dlNames.innerHTML = opts.join("");
    }
    try { global.GuarIdALanzador?.wireLanzadorSeleccion?.(ctx, modelosApi, bus, reRender); } catch (err) { console.error("[GuarIdA] Error en lanzador de selección:", err); }
    try { global.GuarIdAAfinamientoMetricas?.renderEstudioMetricas?.({ ...ctx, modelosApi, bus }); } catch (err) { console.error("[GuarIdA] Error en estudio de métricas:", err); }
    try { global.GuarIdAAfinamientoMetricas?.renderEspecializadosNoLlama?.(ctx); } catch (err) { console.error("[GuarIdA] Error en motores especializados:", err); }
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

  global.GuarIdAAfinamiento = { crear, filtrarYOrdenarGenerativos };
})(window);
