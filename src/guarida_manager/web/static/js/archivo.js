/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Tabla interactiva de comparativa, filtros y descarte/archivo de modelos (Fase 5/6) */

(function (global) {
  "use strict";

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

  function loadDiscardColsOrder() {
    try {
      const raw = localStorage.getItem("guarida_discard_col_order");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length === DISCARD_COLS_DEFAULT.length && DISCARD_COLS_DEFAULT.every((k) => parsed.includes(k))) {
          return parsed;
        }
      }
    } catch (_) {}
    return [...DISCARD_COLS_DEFAULT];
  }

  function saveDiscardColsOrder(order) {
    try { localStorage.setItem("guarida_discard_col_order", JSON.stringify(order)); } catch (_) {}
  }

  function evaluarRecomendacionModelo(esc, m, winners, refs) {
    if (!m.en_disco) return { esConservar: false, prioridad: 3, html: `<span class="badge badge-muted">Ya archivado</span>` };
    if (m.categoria === "embedding") {
      const winTags = [];
      if (winners.global?.modelo_id === m.id) winTags.push("Global");
      if (winners.idioma?.modelo_id === m.id) winTags.push("Idioma");
      if (winners.codigo?.modelo_id === m.id) winTags.push("Código");
      const cons = (winners.conservar_ids || {})[m.id];
      if (cons?.calidad_wins?.length) winTags.push(`★ Calidad (${cons.calidad_wins.join(", ")})`);
      if (cons?.rapido_wins?.length) winTags.push(`⚡ Rápido+Bueno (${cons.rapido_wins.join(", ")})`);
      if (winTags.length) {
        return { esConservar: true, prioridad: 2, html: `<span class="badge badge-emerald">🏆 Conservar</span><div class="muted-text" style="font-size:11px;">${esc(winTags.join(" · "))}</div>` };
      }
      if (winners.global?.modelo_id) {
        return { esConservar: false, prioridad: 0, html: `<span class="badge badge-amber">🗑 Candidato a descartar</span><div class="muted-text" style="font-size:11px;">Superado por ${esc(winners.global.modelo_id)}</div>` };
      }
      return { esConservar: false, prioridad: 1, html: `<span class="badge badge-muted">Sin benchmark RAG</span>` };
    }
    const { bestScoreMod, bestPrecMod, bestCodeMod, bestFastMod } = refs;
    const razones = [];
    if (bestScoreMod?.id === m.id) razones.push("Mejor Score General");
    if (bestPrecMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Mayor precisión");
    if (bestCodeMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Mejor Código (Tests)");
    if (bestFastMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Más rápido sin timeouts");
    if (razones.length) {
      return { esConservar: true, prioridad: 2, html: `<span class="badge badge-emerald">★ Conservar</span><div class="muted-text" style="font-size:11px;">${esc(razones.join(" · "))}</div>` };
    }
    const af = m.afinamiento || {};
    if (af.score_general == null && af.precision_pct == null) {
      return { esConservar: false, prioridad: 1, html: `<span class="badge badge-muted">Sin evaluar en Fase 2</span><div class="muted-text" style="font-size:11px;">Ejecuta Auto v2 antes de decidir</div>` };
    }
    const myTok = Number(af.tok_s_medido || 0);
    const notaVel = myTok > 0 && myTok < 5 ? "Lento (riesgo timeout)" : myTok >= 15 ? "Rápido, menor calidad" : "Rendimiento intermedio";
    return { esConservar: false, prioridad: 0, html: `<span class="badge badge-amber">🗑 Candidato a descartar</span><div class="muted-text" style="font-size:11px;">${esc(notaVel)} · Superado por ${esc(bestScoreMod?.nombre_legible || bestScoreMod?.id || "otro modelo")}</div>` };
  }

  function filtrarCandidatos(classifyGenerativeSpeed, candidatos, filters, evalRec) {
    const getRecBucket = (m, rec) => (!m.en_disco ? "archivado" : rec.esConservar ? "conservar" : rec.prioridad === 0 ? "descartar" : "sin_evaluar");
    return candidatos.filter((m) => {
      const af = m.afinamiento || {}, desg = af.precision_desglose || {}, cam = m.cam_ficha || null;
      const rec = evalRec(m);
      if (filters.modelo && !`${m.nombre_legible || ""} ${m.id || ""} ${m.categoria || ""}`.toLowerCase().includes(filters.modelo.trim().toLowerCase())) return false;
      if (filters.calidad) {
        const q = filters.calidad.trim().toLowerCase(), numMin = Number(q.replace(",", "."));
        if (Number.isFinite(numMin) && q !== "" && !/[a-z]/i.test(q)) {
          if (Number(af.score_general ?? -1) < numMin) return false;
        } else if (!`${af.score_general ?? ""} ${af.precision_pct ?? ""} ${desg.json_pct ?? ""} ${desg.codigo_pct ?? ""} ${desg.factual_pct ?? ""}`.toLowerCase().includes(q)) return false;
      }
      if (filters.velocidad) {
        const q = filters.velocidad.trim().toLowerCase(), tokVal = Number(af.tok_s_medido || desg.emb_por_s || 0), numMin = Number(q.replace(",", "."));
        if (Number.isFinite(numMin) && q !== "" && !/[a-z]/i.test(q)) {
          if (tokVal < numMin) return false;
        } else {
          const tierLbl = tokVal > 0 ? (classifyGenerativeSpeed(tokVal)?.label || "") : "sin medir";
          if (!`${tokVal} ${tierLbl} ${desg.ttft_p95_ms || ""}`.toLowerCase().includes(q)) return false;
        }
      }
      if (filters.config && !`${m.tamano_gb ?? ""} gb ngl=${af.n_gpu_layers ?? ""} ctx=${af.ctx_size ?? ""} kv=${af.kv_cache_tipo ?? ""} t=${cam?.limites_detectados?.punto_dulce ?? ""}`.toLowerCase().includes(filters.config.trim().toLowerCase())) return false;
      if (filters.recomendacion && getRecBucket(m, rec) !== filters.recomendacion) return false;
      if (filters.estado === "disco" && !m.en_disco) return false;
      if (filters.estado === "archivado" && m.en_disco) return false;
      return true;
    });
  }

  function ordenarCandidatos(filtrados, colSort, sortMode, evalRec) {
    return [...filtrados].sort((a, b) => {
      if (colSort.key) {
        const mult = colSort.dir === "asc" ? 1 : -1;
        if (colSort.key === "modelo") return mult * String(a.nombre_legible || a.id).localeCompare(String(b.nombre_legible || b.id), "es");
        if (colSort.key === "calidad") return mult * (Number(a.afinamiento?.score_general ?? -1) - Number(b.afinamiento?.score_general ?? -1));
        if (colSort.key === "velocidad") return mult * (Number(a.afinamiento?.tok_s_medido || a.afinamiento?.precision_desglose?.emb_por_s || -1) - Number(b.afinamiento?.tok_s_medido || b.afinamiento?.precision_desglose?.emb_por_s || -1));
        if (colSort.key === "config") return mult * (Number(a.tamano_gb || 0) - Number(b.tamano_gb || 0));
        if (colSort.key === "recomendacion") return mult * (evalRec(a).prioridad - evalRec(b).prioridad);
        if (colSort.key === "estado") return mult * ((a.en_disco ? 1 : 0) - (b.en_disco ? 1 : 0));
      }
      if (sortMode === "score_desc") return Number(b.afinamiento?.score_general ?? -1) - Number(a.afinamiento?.score_general ?? -1);
      if (sortMode === "speed_desc") return Number(b.afinamiento?.tok_s_medido ?? -1) - Number(a.afinamiento?.tok_s_medido ?? -1);
      if (sortMode === "size_desc") return Number(b.tamano_gb || 0) - Number(a.tamano_gb || 0);
      const ra = evalRec(a), rb = evalRec(b);
      return ra.prioridad !== rb.prioridad ? ra.prioridad - rb.prioridad : Number(b.tamano_gb || 0) - Number(a.tamano_gb || 0);
    });
  }

  function renderFilaModeloArchivo(ctx, m, genEnDiscoCount, colOrder, evalRec) {
    const { classifyGenerativeSpeed, esc, formatTuningDateTime } = ctx;
    const af = m.afinamiento || {}, desg = af.precision_desglose || {}, cam = m.cam_ficha || null;
    const tokVal = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
    const speedTier = tokVal != null ? classifyGenerativeSpeed(tokVal) : null;
    const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
    const desgloseParts = [
      desg.json_pct != null ? `JSON ${Math.round(Number(desg.json_pct))}%` : null,
      desg.codigo_pct != null ? `Cód ${Number(desg.codigo_pct).toFixed(0)}%` : null,
      desg.factual_pct != null ? `Fid ${Math.round(Number(desg.factual_pct))}%` : null,
      desg.herramientas_pct != null ? `Tools ${Math.round(Number(desg.herramientas_pct))}%` : null,
      (desg.seguridad_pct ?? cam?.seguridad_fiabilidad?.seguridad_score_pct) != null ? `Seg ${Math.round(Number(desg.seguridad_pct ?? cam?.seguridad_fiabilidad?.seguridad_score_pct))}%` : null,
    ].filter(Boolean);
    const modoEv = desg.modo_evidencia || m.evaluacion_v2?.modo_evidencia || null;
    const evBadgeHtml = modoEv === "certificacion_completa"
      ? ` <span class="badge badge-emerald" style="font-size:10px;" title="Examen completo: 10 niveles con 3 variantes (k=3)">Certificado k=3</span>`
      : modoEv === "escalera_adaptativa"
        ? ` <span class="badge badge-cyan" style="font-size:10px;" title="Cribado rápido de descarte (k=2)">Cribado k=2</span>`
        : modoEv === "mixto"
          ? ` <span class="badge badge-amber" style="font-size:10px;" title="Mezcla pruebas k=3 y k=2">Evidencia mixta</span>`
          : "";
    const ramMbVal = desg.ram_pico_mb != null && Number(desg.ram_pico_mb) > 0 ? Number(desg.ram_pico_mb) : null;
    const ctxUtil = desg.contexto_efectivo_tokens != null && Number(desg.contexto_efectivo_tokens) > 0 ? Number(desg.contexto_efectivo_tokens) : null;
    const cfgParts = [
      af.n_gpu_layers != null ? `ngl=${af.n_gpu_layers}` : null,
      af.ctx_size != null ? `ctx=${af.ctx_size}${ctxUtil ? ` (útil ~${ctxUtil})` : ""}` : null,
      ramMbVal != null ? `RAM ${(ramMbVal / 1024).toFixed(1)} GB` : null,
      af.kv_cache_tipo ? `KV=${af.kv_cache_tipo}` : null,
      cam?.limites_detectados?.punto_dulce != null ? `T=${cam.limites_detectados.punto_dulce}` : null,
    ].filter(Boolean);
    const aptitud = tokVal != null ? (tokVal >= 10 && (!ttftMs || ttftMs <= 4000) ? "Apto sin esperas largas" : tokVal < 5 ? "Solo tareas sin prisa" : "Uso moderado") : "Sin medir";
    const esUltimoGen = m.en_disco && m.categoria !== "embedding" && genEnDiscoCount <= 1;
    const consistTxt = desg.consistencia_media_pct != null ? `Consist: <strong>${Math.round(Number(desg.consistencia_media_pct))}%</strong>` : (af.precision_pct != null ? `Media: <strong>${Number(af.precision_pct).toFixed(1)}%</strong>` : `Media: <strong>--</strong>`);
    const cellsMap = {
      modelo: `<td><button type="button" class="btn btn-ghost btn-xs btn-phase6-detail" data-model="${esc(m.id)}" style="padding:0;font-weight:700;text-align:left;">${esc(m.nombre_legible)}</button><div>${m.categoria === "embedding" ? `<span class="badge badge-cyan">Embedding</span>` : `<span class="badge badge-indigo">${esc(m.categoria || "Generativo")}</span>`}${evBadgeHtml}</div><div class="muted-text" style="font-size:11px;">${esc(m.id)}</div></td>`,
      calidad: `<td><div title="Score v2 ponderado (75 % Técnicas + 25 % Creativas) y estabilidad en variantes">Score v2: <strong>${af.score_general != null ? `${Number(af.score_general).toFixed(1)}/100` : "--"}</strong> · ${consistTxt}</div>${desgloseParts.length ? `<div class="muted-text" style="font-size:11px;">${esc(desgloseParts.join(" · "))}</div>` : ""}</td>`,
      velocidad: `<td>${tokVal != null ? `<div><strong>${tokVal.toFixed(1)} tok/s</strong> ${speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : ""}</div><div class="muted-text" style="font-size:11px;" title="Tiempo hasta la primera palabra (TTFT P95 real)">Inicio: ${ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s` : "--"} · ${esc(aptitud)}</div>` : `<div class="muted-text">Sin medir</div>`}</td>`,
      config: `<td><div><strong>${Number(m.tamano_gb || 0).toFixed(2)} GB</strong></div>${cfgParts.length ? `<div class="muted-text" style="font-size:11px;">${esc(cfgParts.join(" · "))}</div>` : ""}<div class="muted-text" style="font-size:10.5px;">Afinado: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime ? formatTuningDateTime(af.fecha_afinamiento) : af.fecha_afinamiento) : "sin afinar"}</strong></div></td>`,
      recomendacion: `<td>${evalRec(m).html}</td>`,
      estado: `<td><div>${m.en_disco ? `<span class="badge badge-emerald">En disco (${m.tamano_mb || "?"} MB)</span>${esUltimoGen ? ' <span class="badge badge-amber">Último generativo</span>' : ""}` : `<span class="badge badge-indigo">Archivado en SQLite</span>`}</div><div>${m.en_disco ? `<button type="button" class="btn btn-outline btn-xs btn-archive-model" data-model="${esc(m.id)}" data-last-gen="${esUltimoGen ? "1" : "0"}" style="margin-top:4px;">Descartar y liberar</button>` : `<span class="muted-text" style="font-size:11px;">Datos conservados</span>`}</div></td>`,
    };
    return `<tr>${colOrder.map((k) => cellsMap[k] || "").join("")}</tr>`;
  }

  function renderPhase6ArchiveThead(ctx, onRedraw) {
    const { $, esc, state } = ctx;
    const thead = $("phase6-models-thead");
    if (!thead) return;
    const order = state.discardColsOrder || DISCARD_COLS_DEFAULT;
    const sortState = state.discardColSort || { key: null, dir: "desc" };
    const filters = state.discardColFilters || {};
    const titleCells = order.map((colKey, idx) => {
      const meta = DISCARD_COLS_META[colKey] || { label: colKey };
      const sortIcon = sortState.key === colKey ? (sortState.dir === "asc" ? "&#9650;" : "&#9660;") : "&#8597;";
      return `<th class="discard-th" draggable="true" data-col-key="${colKey}"><div class="discard-th-bar"><button type="button" class="discard-sort-btn" data-sort-col="${colKey}" title="Ordenar por ${esc(meta.label)}"><span>${esc(meta.label)}</span><span>${sortIcon}</span></button><span class="discard-move-btns"><button type="button" class="discard-move-btn" data-move-col="${colKey}" data-move-dir="-1" ${idx === 0 ? "disabled" : ""} title="Mover columna a la izquierda">&#9664;</button><button type="button" class="discard-move-btn" data-move-col="${colKey}" data-move-dir="1" ${idx === order.length - 1 ? "disabled" : ""} title="Mover columna a la derecha">&#9654;</button></span></div></th>`;
    }).join("");
    const filterCells = order.map((colKey) => {
      const meta = DISCARD_COLS_META[colKey] || {}, curVal = String(filters[colKey] || "");
      if (meta.filterType === "select") {
        return `<th><select class="discard-col-filter" data-filter-col="${colKey}" aria-label="Filtrar ${esc(meta.label)}">${(meta.options || []).map((o) => `<option value="${esc(o.value)}"${curVal === o.value ? " selected" : ""}>${esc(o.label)}</option>`).join("")}</select></th>`;
      }
      return `<th><input type="search" class="discard-col-filter" data-filter-col="${colKey}" value="${esc(curVal)}" placeholder="${esc(meta.placeholder || "Filtrar...")}" aria-label="Filtrar ${esc(meta.label)}" /></th>`;
    }).join("");
    thead.innerHTML = `<tr>${titleCells}</tr><tr class="discard-filter-row">${filterCells}</tr>`;

    thead.querySelectorAll("[data-sort-col]").forEach((btn) => btn.addEventListener("click", () => {
      const colKey = btn.getAttribute("data-sort-col");
      if (!colKey) return;
      state.discardColSort = state.discardColSort.key === colKey
        ? { key: colKey, dir: state.discardColSort.dir === "asc" ? "desc" : "asc" }
        : { key: colKey, dir: colKey === "modelo" ? "asc" : "desc" };
      onRedraw(true);
    }));
    thead.querySelectorAll("[data-move-col]").forEach((btn) => btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const colKey = btn.getAttribute("data-move-col"), delta = Number(btn.getAttribute("data-move-dir") || 0);
      const cur = [...state.discardColsOrder], i = cur.indexOf(colKey), j = i + delta;
      if (i < 0 || j < 0 || j >= cur.length) return;
      [cur[i], cur[j]] = [cur[j], cur[i]];
      state.discardColsOrder = cur;
      saveDiscardColsOrder(cur);
      onRedraw(true);
    }));
    let dragSrcCol = null;
    thead.querySelectorAll(".discard-th[data-col-key]").forEach((th) => {
      th.addEventListener("dragstart", (ev) => {
        dragSrcCol = th.getAttribute("data-col-key");
        if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", dragSrcCol || ""); }
      });
      th.addEventListener("dragover", (ev) => { ev.preventDefault(); th.classList.add("drag-over"); });
      th.addEventListener("dragleave", () => th.classList.remove("drag-over"));
      th.addEventListener("drop", (ev) => {
        ev.preventDefault(); th.classList.remove("drag-over");
        const targetCol = th.getAttribute("data-col-key"), srcCol = dragSrcCol || ev.dataTransfer?.getData("text/plain");
        const cur = [...state.discardColsOrder], fromIdx = cur.indexOf(srcCol), toIdx = cur.indexOf(targetCol);
        if (!srcCol || !targetCol || srcCol === targetCol || fromIdx < 0 || toIdx < 0) return;
        cur.splice(fromIdx, 1); cur.splice(toIdx, 0, srcCol);
        state.discardColsOrder = cur; saveDiscardColsOrder(cur); onRedraw(true);
      });
    });
    thead.querySelectorAll("[data-filter-col]").forEach((inp) => inp.addEventListener(inp.tagName === "SELECT" ? "change" : "input", () => {
      const colKey = inp.getAttribute("data-filter-col");
      if (!colKey) return;
      state.discardColFilters[colKey] = inp.value || "";
      onRedraw(false);
    }));
  }

  function crear(ctx) {
    const { $, api, classifyGenerativeSpeed, esc, loadBook, loadCatalog, refreshStatus, showToast, state } = ctx;
    if (!state.discardColsOrder) state.discardColsOrder = loadDiscardColsOrder();
    if (!state.discardColSort) state.discardColSort = { key: null, dir: "desc" };
    if (!state.discardColFilters) state.discardColFilters = { modelo: "", calidad: "", velocidad: "", config: "", recomendacion: "", estado: "" };

    function renderPhase6ArchiveTable(rebuildThead = true) {
      const tbody = $("phase6-models-tbody"), summaryEl = $("phase6-disk-summary");
      if (!tbody) return;
      if (rebuildThead || !$("phase6-models-thead")?.querySelector(".discard-th")) {
        renderPhase6ArchiveThead(ctx, renderPhase6ArchiveTable);
      }
      const candidatos = state.models.filter((m) => m.en_disco || m.afinamiento);
      const enDisco = state.models.filter((m) => m.en_disco);
      const genEnDisco = enDisco.filter((m) => m.categoria !== "embedding");
      const embEnDisco = enDisco.filter((m) => m.categoria === "embedding");
      if (summaryEl) {
        const totalGb = enDisco.reduce((acc, m) => acc + Number(m.tamano_gb || 0), 0);
        summaryEl.innerHTML = enDisco.length
          ? `<strong>Uso actual en disco:</strong> ${totalGb.toFixed(2)} GB · <strong>${genEnDisco.length}</strong> modelo(s) generativo(s) y <strong>${embEnDisco.length}</strong> de embeddings en disco. Pulsa en el nombre de cualquier modelo para abrir su ficha completa.`
          : `<strong>Sin modelos en disco.</strong> Conserva o descarga al menos 1 modelo generativo en Fase 1 para poder chatear.`;
      }
      if (!candidatos.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="muted-text">No hay modelos descargados o afinados todavía.</td></tr>`;
        return;
      }
      const genEval = genEnDisco.filter((m) => (m.afinamiento || {}).score_general != null);
      const refs = {
        bestScoreMod: [...genEval].sort((a, b) => Number(b.afinamiento.score_general || 0) - Number(a.afinamiento.score_general || 0))[0] || null,
        bestPrecMod: [...genEval].sort((a, b) => Number(b.afinamiento.precision_pct || 0) - Number(a.afinamiento.precision_pct || 0))[0] || null,
        bestCodeMod: [...genEval].filter((m) => m.afinamiento?.precision_desglose?.codigo_pct != null).sort((a, b) => Number(b.afinamiento.precision_desglose.codigo_pct || 0) - Number(a.afinamiento.precision_desglose.codigo_pct || 0))[0] || null,
        bestFastMod: [...genEnDisco].filter((m) => Number(m.afinamiento?.tok_s_medido || 0) > 0 && (m.afinamiento?.precision_pct == null || Number(m.afinamiento.precision_pct) >= 50)).sort((a, b) => Number(b.afinamiento.tok_s_medido || 0) - Number(a.afinamiento.tok_s_medido || 0))[0] || null,
      };
      const evalRec = (m) => evaluarRecomendacionModelo(esc, m, state.embWinners || {}, refs);
      const filtrados = filtrarCandidatos(classifyGenerativeSpeed, candidatos, state.discardColFilters || {}, evalRec);
      const ordenados = ordenarCandidatos(filtrados, state.discardColSort || { key: null, dir: "desc" }, $("phase6-sort-select")?.value || "discard_first", evalRec);
      const colOrder = state.discardColsOrder || DISCARD_COLS_DEFAULT;
      if (!ordenados.length) {
        tbody.innerHTML = `<tr><td colspan="${colOrder.length}" class="muted-text">Ningún modelo coincide con los filtros de columna actuales.</td></tr>`;
        return;
      }
      tbody.innerHTML = ordenados.map((m) => renderFilaModeloArchivo(ctx, m, genEnDisco.length, colOrder, evalRec)).join("");
      tbody.querySelectorAll(".btn-phase6-detail").forEach((btn) => btn.addEventListener("click", () => {
        const mid = btn.getAttribute("data-model");
        if (mid && typeof ctx.openModelDetailInspector === "function") ctx.openModelDetailInspector(mid);
      }));
      tbody.querySelectorAll(".btn-archive-model").forEach((btn) => btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        if (btn.getAttribute("data-last-gen") === "1" && !window.confirm(`Estás a punto de descartar '${mid}', que es el último modelo generativo en disco. Sin al menos 1 modelo generativo no podrás avanzar a Chat. ¿Continuar?`)) return;
        btn.disabled = true;
        try {
          const res = await api("/api/models/archive", { method: "POST", body: JSON.stringify({ modelo_id: mid, motivo: "Descartado desde Fase 5" }) });
          showToast(`'${mid}' archivado en SQLite (${res.mb_liberados || 0} MB liberados del disco)`, "ok");
          await Promise.all([loadCatalog(), loadBook(false), refreshStatus()]);
        } catch (err) { showToast(err.message, "err"); }
        finally { btn.disabled = false; }
      }));
    }

    return {
      DISCARD_COLS_DEFAULT,
      DISCARD_COLS_META,
      loadDiscardColsOrder,
      saveDiscardColsOrder,
      renderPhase6ArchiveThead: () => renderPhase6ArchiveThead(ctx, renderPhase6ArchiveTable),
      renderPhase6ArchiveTable,
    };
  }

  global.GuarIdAArchivo = { crear };
})(window);
