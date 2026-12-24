/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Tabla interactiva de comparativa, filtros y descarte/archivo de modelos (Fase 5/6) */

(function (global) {
  "use strict";

  function crear(ctx) {
    const {
      $,
      api,
      classifyGenerativeSpeed,
      esc,
      loadBook,
      loadCatalog,
      refreshStatus,
      showToast,
      state,
    } = ctx;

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
        if (
          Array.isArray(parsed) &&
          parsed.length === DISCARD_COLS_DEFAULT.length &&
          DISCARD_COLS_DEFAULT.every((k) => parsed.includes(k))
        ) {
          return parsed;
        }
      }
    } catch (_) {}
    return [...DISCARD_COLS_DEFAULT];
  }

  function saveDiscardColsOrder(order) {
    try {
      localStorage.setItem("guarida_discard_col_order", JSON.stringify(order));
    } catch (_) {}
  }

  if (!state.discardColsOrder) state.discardColsOrder = loadDiscardColsOrder();
  if (!state.discardColSort) state.discardColSort = { key: null, dir: "desc" };
  if (!state.discardColFilters) {
    state.discardColFilters = { modelo: "", calidad: "", velocidad: "", config: "", recomendacion: "", estado: "" };
  }

  function renderPhase6ArchiveThead() {
    const thead = $("phase6-models-thead");
    if (!thead) return;
    const order = state.discardColsOrder || DISCARD_COLS_DEFAULT;
    const sortState = state.discardColSort || { key: null, dir: "desc" };
    const filters = state.discardColFilters || {};

    const titleCells = order
      .map((colKey, idx) => {
        const meta = DISCARD_COLS_META[colKey] || { label: colKey };
        const isSorted = sortState.key === colKey;
        const sortIcon = isSorted ? (sortState.dir === "asc" ? "&#9650;" : "&#9660;") : "&#8597;";
        return `
          <th class="discard-th" draggable="true" data-col-key="${colKey}">
            <div class="discard-th-bar">
              <button type="button" class="discard-sort-btn" data-sort-col="${colKey}" title="Ordenar por ${esc(meta.label)}">
                <span>${esc(meta.label)}</span>
                <span>${sortIcon}</span>
              </button>
              <span class="discard-move-btns">
                <button type="button" class="discard-move-btn" data-move-col="${colKey}" data-move-dir="-1" ${idx === 0 ? "disabled" : ""} title="Mover columna a la izquierda">&#9664;</button>
                <button type="button" class="discard-move-btn" data-move-col="${colKey}" data-move-dir="1" ${idx === order.length - 1 ? "disabled" : ""} title="Mover columna a la derecha">&#9654;</button>
              </span>
            </div>
          </th>
        `;
      })
      .join("");

    const filterCells = order
      .map((colKey) => {
        const meta = DISCARD_COLS_META[colKey] || {};
        const curVal = String(filters[colKey] || "");
        if (meta.filterType === "select") {
          const opts = (meta.options || [])
            .map((o) => `<option value="${esc(o.value)}"${curVal === o.value ? " selected" : ""}>${esc(o.label)}</option>`)
            .join("");
          return `<th><select class="discard-col-filter" data-filter-col="${colKey}" aria-label="Filtrar ${esc(meta.label)}">${opts}</select></th>`;
        }
        return `<th><input type="search" class="discard-col-filter" data-filter-col="${colKey}" value="${esc(curVal)}" placeholder="${esc(meta.placeholder || "Filtrar...")}" aria-label="Filtrar ${esc(meta.label)}" /></th>`;
      })
      .join("");

    thead.innerHTML = `<tr>${titleCells}</tr><tr class="discard-filter-row">${filterCells}</tr>`;

    thead.querySelectorAll("[data-sort-col]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const colKey = btn.getAttribute("data-sort-col");
        if (!colKey) return;
        if (state.discardColSort.key === colKey) {
          state.discardColSort.dir = state.discardColSort.dir === "asc" ? "desc" : "asc";
        } else {
          state.discardColSort = { key: colKey, dir: colKey === "modelo" ? "asc" : "desc" };
        }
        renderPhase6ArchiveTable(true);
      });
    });

    thead.querySelectorAll("[data-move-col]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const colKey = btn.getAttribute("data-move-col");
        const delta = Number(btn.getAttribute("data-move-dir") || 0);
        const cur = [...state.discardColsOrder];
        const i = cur.indexOf(colKey);
        const j = i + delta;
        if (i < 0 || j < 0 || j >= cur.length) return;
        [cur[i], cur[j]] = [cur[j], cur[i]];
        state.discardColsOrder = cur;
        saveDiscardColsOrder(cur);
        renderPhase6ArchiveTable(true);
      });
    });

    let dragSrcCol = null;
    thead.querySelectorAll(".discard-th[data-col-key]").forEach((th) => {
      th.addEventListener("dragstart", (ev) => {
        dragSrcCol = th.getAttribute("data-col-key");
        if (ev.dataTransfer) {
          ev.dataTransfer.effectAllowed = "move";
          ev.dataTransfer.setData("text/plain", dragSrcCol || "");
        }
      });
      th.addEventListener("dragover", (ev) => {
        ev.preventDefault();
        th.classList.add("drag-over");
      });
      th.addEventListener("dragleave", () => {
        th.classList.remove("drag-over");
      });
      th.addEventListener("drop", (ev) => {
        ev.preventDefault();
        th.classList.remove("drag-over");
        const targetCol = th.getAttribute("data-col-key");
        const srcCol = dragSrcCol || ev.dataTransfer?.getData("text/plain");
        if (!srcCol || !targetCol || srcCol === targetCol) return;
        const cur = [...state.discardColsOrder];
        const fromIdx = cur.indexOf(srcCol);
        const toIdx = cur.indexOf(targetCol);
        if (fromIdx < 0 || toIdx < 0) return;
        cur.splice(fromIdx, 1);
        cur.splice(toIdx, 0, srcCol);
        state.discardColsOrder = cur;
        saveDiscardColsOrder(cur);
        renderPhase6ArchiveTable(true);
      });
    });

    thead.querySelectorAll("[data-filter-col]").forEach((inp) => {
      const evtName = inp.tagName === "SELECT" ? "change" : "input";
      inp.addEventListener(evtName, () => {
        const colKey = inp.getAttribute("data-filter-col");
        if (!colKey) return;
        state.discardColFilters[colKey] = inp.value || "";
        renderPhase6ArchiveTable(false);
      });
    });
  }

  function renderPhase6ArchiveTable(rebuildThead = true) {
    const tbody = $("phase6-models-tbody");
    const summaryEl = $("phase6-disk-summary");
    if (!tbody) return;
    if (rebuildThead || !$("phase6-models-thead")?.querySelector(".discard-th")) {
      renderPhase6ArchiveThead();
    }
    const candidatos = state.models.filter((m) => m.en_disco || m.afinamiento);
    const enDisco = state.models.filter((m) => m.en_disco);
    const genEnDisco = enDisco.filter((m) => m.categoria !== "embedding");
    const embEnDisco = enDisco.filter((m) => m.categoria === "embedding");
    const totalGbDisco = enDisco.reduce((acc, m) => acc + Number(m.tamano_gb || 0), 0);

    if (summaryEl) {
      summaryEl.innerHTML = enDisco.length
        ? `<strong>Uso actual en disco:</strong> ${totalGbDisco.toFixed(2)} GB · <strong>${genEnDisco.length}</strong> modelo(s) generativo(s) y <strong>${embEnDisco.length}</strong> de embeddings en disco. Pulsa en el nombre de cualquier modelo para abrir su ficha completa.`
        : `<strong>Sin modelos en disco.</strong> Conserva o descarga al menos 1 modelo generativo en Fase 1 para poder chatear.`;
    }

    if (!candidatos.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="muted-text">No hay modelos descargados o afinados todavía.</td></tr>`;
      return;
    }

    const winners = state.embWinners || {};
    const genEval = genEnDisco.filter((m) => (m.afinamiento || {}).score_general != null);
    const bestScoreMod = [...genEval].sort((a, b) => Number(b.afinamiento.score_general || 0) - Number(a.afinamiento.score_general || 0))[0] || null;
    const bestPrecMod = [...genEval].sort((a, b) => Number(b.afinamiento.precision_pct || 0) - Number(a.afinamiento.precision_pct || 0))[0] || null;
    const bestCodeMod = [...genEval]
      .filter((m) => m.afinamiento?.precision_desglose?.codigo_pct != null)
      .sort((a, b) => Number(b.afinamiento.precision_desglose.codigo_pct || 0) - Number(a.afinamiento.precision_desglose.codigo_pct || 0))[0] || null;
    const bestFastMod = [...genEnDisco]
      .filter((m) => Number(m.afinamiento?.tok_s_medido || 0) > 0 && (m.afinamiento?.precision_pct == null || Number(m.afinamiento.precision_pct) >= 50))
      .sort((a, b) => Number(b.afinamiento.tok_s_medido || 0) - Number(a.afinamiento.tok_s_medido || 0))[0] || null;

    const evaluarRecomendacion = (m) => {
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
          return {
            esConservar: true,
            prioridad: 2,
            html: `<span class="badge badge-emerald">🏆 Conservar</span><div class="muted-text" style="font-size:11px;">${esc(winTags.join(" · "))}</div>`,
          };
        }
        if (winners.global?.modelo_id) {
          return {
            esConservar: false,
            prioridad: 0,
            html: `<span class="badge badge-amber">🗑 Candidato a descartar</span><div class="muted-text" style="font-size:11px;">Superado por ${esc(winners.global.modelo_id)}</div>`,
          };
        }
        return { esConservar: false, prioridad: 1, html: `<span class="badge badge-muted">Sin benchmark RAG</span>` };
      }

      const razones = [];
      if (bestScoreMod?.id === m.id) razones.push("Mejor Score General");
      if (bestPrecMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Mayor precisión");
      if (bestCodeMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Mejor Código AST");
      if (bestFastMod?.id === m.id && bestScoreMod?.id !== m.id) razones.push("Más rápido sin timeouts");
      if (razones.length) {
        return {
          esConservar: true,
          prioridad: 2,
          html: `<span class="badge badge-emerald">★ Conservar</span><div class="muted-text" style="font-size:11px;">${esc(razones.join(" · "))}</div>`,
        };
      }
      const af = m.afinamiento || {};
      if (af.score_general == null && af.precision_pct == null) {
        return {
          esConservar: false,
          prioridad: 1,
          html: `<span class="badge badge-muted">Sin evaluar en Fase 4</span><div class="muted-text" style="font-size:11px;">Ejecuta Auto 3-en-1 antes de decidir</div>`,
        };
      }
      const refNombre = bestScoreMod?.nombre_legible || bestScoreMod?.id || "otro modelo";
      const myTok = Number(af.tok_s_medido || 0);
      const notaVel = myTok > 0 && myTok < 5 ? "Lento (riesgo timeout)" : myTok >= 15 ? "Rápido, menor calidad" : "Rendimiento intermedio";
      return {
        esConservar: false,
        prioridad: 0,
        html: `<span class="badge badge-amber">🗑 Candidato a descartar</span><div class="muted-text" style="font-size:11px;">${esc(notaVel)} · Superado por ${esc(refNombre)}</div>`,
      };
    };

    const sortMode = $("phase6-sort-select")?.value || "discard_first";
    const colSort = state.discardColSort || { key: null, dir: "desc" };
    const filters = state.discardColFilters || {};

    const getRecBucket = (m, rec) => {
      if (!m.en_disco) return "archivado";
      if (rec.esConservar) return "conservar";
      if (rec.prioridad === 0) return "descartar";
      return "sin_evaluar";
    };

    const filtrados = candidatos.filter((m) => {
      const af = m.afinamiento || {};
      const desg = af.precision_desglose || {};
      const cam = m.cam_ficha || null;
      const rec = evaluarRecomendacion(m);
      if (filters.modelo) {
        const q = filters.modelo.trim().toLowerCase();
        const txt = `${m.nombre_legible || ""} ${m.id || ""} ${m.categoria || ""}`.toLowerCase();
        if (!txt.includes(q)) return false;
      }
      if (filters.calidad) {
        const q = filters.calidad.trim().toLowerCase();
        const numMin = Number(q.replace(",", "."));
        if (Number.isFinite(numMin) && q !== "" && !/[a-z]/i.test(q)) {
          if (Number(af.score_general ?? -1) < numMin) return false;
        } else {
          const txt = `${af.score_general ?? ""} ${af.precision_pct ?? ""} ${desg.json_pct ?? ""} ${desg.codigo_pct ?? ""} ${desg.factual_pct ?? ""}`.toLowerCase();
          if (!txt.includes(q)) return false;
        }
      }
      if (filters.velocidad) {
        const q = filters.velocidad.trim().toLowerCase();
        const tokVal = Number(af.tok_s_medido || desg.emb_por_s || 0);
        const numMin = Number(q.replace(",", "."));
        if (Number.isFinite(numMin) && q !== "" && !/[a-z]/i.test(q)) {
          if (tokVal < numMin) return false;
        } else {
          const tierLbl = tokVal > 0 ? (classifyGenerativeSpeed(tokVal)?.label || "") : "sin medir";
          const txt = `${tokVal} ${tierLbl} ${desg.ttft_p95_ms || ""}`.toLowerCase();
          if (!txt.includes(q)) return false;
        }
      }
      if (filters.config) {
        const q = filters.config.trim().toLowerCase();
        const txt = `${m.tamano_gb ?? ""} gb ngl=${af.n_gpu_layers ?? ""} ctx=${af.ctx_size ?? ""} kv=${af.kv_cache_tipo ?? ""} t=${cam?.limites_detectados?.punto_dulce ?? ""}`.toLowerCase();
        if (!txt.includes(q)) return false;
      }
      if (filters.recomendacion) {
        if (getRecBucket(m, rec) !== filters.recomendacion) return false;
      }
      if (filters.estado) {
        if (filters.estado === "disco" && !m.en_disco) return false;
        if (filters.estado === "archivado" && m.en_disco) return false;
      }
      return true;
    });

    const ordenados = [...filtrados].sort((a, b) => {
      if (colSort.key) {
        const mult = colSort.dir === "asc" ? 1 : -1;
        if (colSort.key === "modelo") {
          return mult * String(a.nombre_legible || a.id).localeCompare(String(b.nombre_legible || b.id), "es");
        }
        if (colSort.key === "calidad") {
          return mult * (Number(a.afinamiento?.score_general ?? -1) - Number(b.afinamiento?.score_general ?? -1));
        }
        if (colSort.key === "velocidad") {
          const va = Number(a.afinamiento?.tok_s_medido || a.afinamiento?.precision_desglose?.emb_por_s || -1);
          const vb = Number(b.afinamiento?.tok_s_medido || b.afinamiento?.precision_desglose?.emb_por_s || -1);
          return mult * (va - vb);
        }
        if (colSort.key === "config") {
          return mult * (Number(a.tamano_gb || 0) - Number(b.tamano_gb || 0));
        }
        if (colSort.key === "recomendacion") {
          return mult * (evaluarRecomendacion(a).prioridad - evaluarRecomendacion(b).prioridad);
        }
        if (colSort.key === "estado") {
          return mult * ((a.en_disco ? 1 : 0) - (b.en_disco ? 1 : 0));
        }
      }
      if (sortMode === "score_desc") {
        return Number(b.afinamiento?.score_general ?? -1) - Number(a.afinamiento?.score_general ?? -1);
      }
      if (sortMode === "speed_desc") {
        return Number(b.afinamiento?.tok_s_medido ?? -1) - Number(a.afinamiento?.tok_s_medido ?? -1);
      }
      if (sortMode === "size_desc") {
        return Number(b.tamano_gb || 0) - Number(a.tamano_gb || 0);
      }
      const ra = evaluarRecomendacion(a);
      const rb = evaluarRecomendacion(b);
      if (ra.prioridad !== rb.prioridad) return ra.prioridad - rb.prioridad;
      return Number(b.tamano_gb || 0) - Number(a.tamano_gb || 0);
    });

    const colOrder = state.discardColsOrder || DISCARD_COLS_DEFAULT;
    if (!ordenados.length) {
      tbody.innerHTML = `<tr><td colspan="${colOrder.length}" class="muted-text">Ningún modelo coincide con los filtros de columna actuales.</td></tr>`;
      return;
    }

    tbody.innerHTML = ordenados
      .map((m) => {
        const af = m.afinamiento || {};
        const desg = af.precision_desglose || {};
        const cam = m.cam_ficha || null;
        const precTxt = af.precision_pct != null ? `${Number(af.precision_pct).toFixed(1)}%` : "--";
        const scoreTxt = af.score_general != null ? `${Number(af.score_general).toFixed(1)}/100` : "--";
        const tokVal = af.tok_s_medido && Number(af.tok_s_medido) > 0 ? Number(af.tok_s_medido) : null;
        const speedTier = tokVal != null ? classifyGenerativeSpeed(tokVal) : null;
        const ttftMs = desg.ttft_p95_ms ? Number(desg.ttft_p95_ms) : null;
        const segPct = cam?.seguridad_fiabilidad?.seguridad_score_pct;

        const catBadge = m.categoria === "embedding"
          ? `<span class="badge badge-cyan">Embedding</span>`
          : `<span class="badge badge-indigo">${esc(m.categoria || "Generativo")}</span>`;
        const desgloseParts = [
          desg.json_pct != null ? `JSON ${desg.json_pct}%` : null,
          desg.codigo_pct != null ? `Cód ${desg.codigo_pct}%` : null,
          desg.factual_pct != null ? `Fact ${desg.factual_pct}%` : null,
          desg.herramientas_pct != null ? `Tools ${desg.herramientas_pct}%` : null,
          segPct != null ? `Seg ${segPct}%` : null,
        ].filter(Boolean);
        const calidadHtml = `
          <div>Score: <strong>${scoreTxt}</strong> · Prec: <strong>${precTxt}</strong></div>
          ${desgloseParts.length ? `<div class="muted-text" style="font-size:11px;">${esc(desgloseParts.join(" · "))}</div>` : ""}
        `;

        const aptitudTimeout = tokVal != null
          ? (tokVal >= 10 && (!ttftMs || ttftMs <= 4000) ? "Apto sin timeouts" : tokVal < 5 ? "Solo tareas sin prisa" : "Uso moderado")
          : "Sin medir";
        const velHtml = tokVal != null
          ? `<div><strong>${tokVal.toFixed(1)} tok/s</strong> ${speedTier ? `<span class="speed-tier-badge speed-tier-badge-sm ${speedTier.cls}">${esc(speedTier.label)}</span>` : ""}</div>
             <div class="muted-text" style="font-size:11px;">TTFT: ${ttftMs != null ? `${(ttftMs / 1000).toFixed(2)}s` : "--"} · ${esc(aptitudTimeout)}</div>`
          : `<div class="muted-text">Sin medir</div>`;

        const cfgParts = [
          af.n_gpu_layers != null ? `ngl=${af.n_gpu_layers}` : null,
          af.ctx_size != null ? `ctx=${af.ctx_size}` : null,
          af.kv_cache_tipo ? `KV=${af.kv_cache_tipo}` : null,
          cam?.limites_detectados?.punto_dulce != null ? `T=${cam.limites_detectados.punto_dulce}` : null,
        ].filter(Boolean);
        const cfgHtml = `
          <div><strong>${Number(m.tamano_gb || 0).toFixed(2)} GB</strong></div>
          ${cfgParts.length ? `<div class="muted-text" style="font-size:11px;">${esc(cfgParts.join(" · "))}</div>` : ""}
          <div class="muted-text" style="font-size:10.5px;">Afinado: <strong>${af.fecha_afinamiento ? esc(formatTuningDateTime(af.fecha_afinamiento)) : "sin afinar"}</strong></div>
        `;

        const rec = evaluarRecomendacion(m);
        const esUltimoGen = m.en_disco && m.categoria !== "embedding" && genEnDisco.length <= 1;
        const estado = m.en_disco
          ? `<span class="badge badge-emerald">En disco (${m.tamano_mb || "?"} MB)</span>${esUltimoGen ? ' <span class="badge badge-amber">Último generativo</span>' : ""}`
          : `<span class="badge badge-indigo">Archivado en SQLite</span>`;
        const accion = m.en_disco
          ? `<button type="button" class="btn btn-outline btn-xs btn-archive-model" data-model="${esc(m.id)}" data-last-gen="${esUltimoGen ? "1" : "0"}" style="margin-top:4px;">Descartar y liberar</button>`
          : `<span class="muted-text" style="font-size:11px;">Datos conservados</span>`;

        const cellsMap = {
          modelo: `<td>
              <button type="button" class="btn btn-ghost btn-xs btn-phase6-detail" data-model="${esc(m.id)}" style="padding:0;font-weight:700;text-align:left;">${esc(m.nombre_legible)}</button>
              <div>${catBadge}</div>
              <div class="muted-text" style="font-size:11px;">${esc(m.id)}</div>
            </td>`,
          calidad: `<td>${calidadHtml}</td>`,
          velocidad: `<td>${velHtml}</td>`,
          config: `<td>${cfgHtml}</td>`,
          recomendacion: `<td>${rec.html}</td>`,
          estado: `<td><div>${estado}</div><div>${accion}</div></td>`,
        };

        return `<tr>${colOrder.map((k) => cellsMap[k] || "").join("")}</tr>`;
      })
      .join("");

    tbody.querySelectorAll(".btn-phase6-detail").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mid = btn.getAttribute("data-model");
        if (mid) openModelDetailInspector(mid);
      });
    });

    tbody.querySelectorAll(".btn-archive-model").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-model");
        if (btn.getAttribute("data-last-gen") === "1") {
          const ok = window.confirm(
            `Estás a punto de descartar '${mid}', que es el último modelo generativo en disco. Sin al menos 1 modelo generativo no podrás avanzar a Chat. ¿Continuar?`
          );
          if (!ok) return;
        }
        btn.disabled = true;
        try {
          const res = await api("/api/models/archive", {
            method: "POST",
            body: JSON.stringify({ modelo_id: mid, motivo: "Descartado desde Fase 5" }),
          });
          showToast(
            `'${mid}' archivado en SQLite (${res.mb_liberados || 0} MB liberados del disco)`,
            "ok"
          );
          await Promise.all([loadCatalog(), loadBook(false), refreshStatus()]);
        } catch (err) {
          showToast(err.message, "err");
        } finally {
          btn.disabled = false;
        }
      });
    });
  }

    return {
      DISCARD_COLS_DEFAULT,
      DISCARD_COLS_META,
      loadDiscardColsOrder,
      saveDiscardColsOrder,
      renderPhase6ArchiveThead,
      renderPhase6ArchiveTable,
    };
  }

  global.GuarIdAArchivo = { crear };
})(window);
