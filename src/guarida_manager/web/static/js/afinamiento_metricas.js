/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de Estudio de Metricas y Rankings + Seccion ASR / Difusion / OCR (Fase 2). */
(function (global) {
  "use strict";

  const TIPO_LABELS = {
    asr: "ASR / Audio",
    difusion: "Difusión / Imagen",
    ocr: "OCR especializado",
  };

  function _reglas() {
    return global.GuarIdAAfinamientoReglas || {};
  }

  function _velGen(m) {
    const af = m?.afinamiento || {};
    const v = af.tok_s_medido;
    return v != null && Number(v) > 0 ? Number(v) : null;
  }

  function _velEmbV2(m) {
    const e = m?.evaluacion_v2?.embedding;
    if (e && e.frag_por_s != null && Number(e.frag_por_s) > 0) return Number(e.frag_por_s);
    return null;
  }

  function _definirMetricasGenerativos(ESP_TILES, creatTiles) {
    const base = [
      { id: "score_v2", label: "Score v2 (75% Téc · 25% Creat)", desc: "Nota global ponderada (tres cuartos pruebas técnicas y un cuarto creativas/humanas).", unidad: "%", getValor: (m) => m.evaluacion_v2?.score_global_v2, getVelocidad: _velGen, admiteRapidos80: true },
      { id: "score_tec_v2", label: "Capacidad Técnica v2 (16 esp.)", desc: "Media de las 16 pruebas prácticas (código, JSON, RAG, seguridad, obediencia y precisión).", unidad: "%", getValor: (m) => m.evaluacion_v2?.score_tecnicas_v2, getVelocidad: _velGen, admiteRapidos80: true },
      { id: "score_cre_v2", label: "Creativa / Humana v2 (10 esp.)", desc: "Media de las 10 pruebas de redacción creativa, poesía, música, dilemas y empatía.", unidad: "%", getValor: (m) => m.evaluacion_v2?.score_creativas_v2, getVelocidad: _velGen, admiteRapidos80: true },
      { id: "techo_v2", label: "Nivel techo continuo (L1–L10)", desc: "Dificultad máxima (de 1 a 10) que alcanza de forma seguida antes de fallar dos niveles consecutivos.", unidad: "L", getValor: (m) => m.evaluacion_v2?.nivel_techo_medio, getVelocidad: _velGen, admiteRapidos80: false },
      { id: "cam_v2", label: "CAM v2 · Examen sorpresa (Hold-out)", desc: "Nota con preguntas nuevas no vistas durante la búsqueda de temperatura; por debajo de 50 % se usan valores base seguros.", unidad: "%", getValor: (m) => m.evaluacion_v2?.cam?.holdout_score_fiable, getVelocidad: _velGen, admiteRapidos80: true },
      { id: "cam_passk", label: "CAM v2 · Consistencia en variantes", desc: "Estabilidad del ajuste de temperatura repitiendo varias variantes distintas del examen sorpresa.", unidad: "%", getValor: (m) => m.evaluacion_v2?.cam?.holdout_pass_k, getVelocidad: _velGen, admiteRapidos80: true },
    ];
    const seen = new Set(base.map((x) => x.id));
    for (const [espId, espLabel] of [...(ESP_TILES || []), ...(creatTiles || [])]) {
      const key = `esp_${espId}`;
      if (seen.has(key)) continue;
      seen.add(key);
      base.push({
        id: key,
        label: `${espLabel} (v2)`,
        unidad: "%",
        getValor: (m) => m.evaluacion_v2?.especialidades_scores?.[espId],
        getVelocidad: (m) => {
          const sp = m.evaluacion_v2?.especialidades_tok_s?.[espId];
          return sp != null && Number(sp) > 0 ? Number(sp) : _velGen(m);
        },
        admiteRapidos80: true,
      });
    }
    return base;
  }

  function _definirMetricasEmbeddings() {
    const getE = (m) => m.evaluacion_v2?.embedding || null;
    return [
      { id: "score", label: "Calidad Pura v2", unidad: "%", getValor: (m) => getE(m)?.score_calidad_puro, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "top1", label: "Top-1 (v2)", unidad: "%", getValor: (m) => getE(m)?.top1_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "recall3", label: "Recall@3 (v2)", unidad: "%", getValor: (m) => getE(m)?.recall3_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "recall5", label: "Recall@5 (v2)", unidad: "%", getValor: (m) => getE(m)?.recall5_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "mrr", label: "MRR (v2)", unidad: "%", getValor: (m) => getE(m)?.mrr_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "ndcg5", label: "nDCG@5 (v2)", unidad: "%", getValor: (m) => getE(m)?.ndcg5_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "hard_negatives", label: "Hard Negatives léxicos", unidad: "%", getValor: (m) => getE(m)?.hard_negatives_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "negacion", label: "Sensibilidad a negación", unidad: "%", getValor: (m) => getE(m)?.negacion_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "contexto_largo", label: "Contexto largo sin truncar", unidad: "%", getValor: (m) => getE(m)?.contexto_largo_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "idioma", label: "Idioma / Cross-lingual", unidad: "%", getValor: (m) => getE(m)?.idioma_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "codigo", label: "Código AST", unidad: "%", getValor: (m) => getE(m)?.codigo_pct, getVelocidad: _velEmbV2, admiteRapidos80: true },
      { id: "p95", label: "Latencia P95", unidad: "ms", menorEsMejor: true, getValor: (m) => getE(m)?.latencia_p95_ms, getVelocidad: _velEmbV2, admiteRapidos80: false },
    ];
  }

  function _renderBarrasYTabla(esc, filas, metrica, vista, unidadVel) {
    if (!filas.length) {
      if (vista === "rapidos80") {
        return `<div class="muted-text" style="font-size:12px;padding:6px 0;">Ningún modelo cumple nota entre <strong>80% y 100%</strong> con velocidad medida en esta métrica.</div>`;
      }
      return `<div class="muted-text" style="font-size:12px;padding:6px 0;">Sin mediciones todavía para esta métrica.</div>`;
    }

    const maxBarra = vista === "rapidos80"
      ? Math.max(...filas.map((r) => r.velocidad || 0), 1)
      : metrica.menorEsMejor
        ? Math.max(...filas.map((r) => r.valor || 0), 1)
        : 100;

    const badgePuesto = (p, empate) => {
      const cls = p === 1 ? "badge-emerald" : p === 2 ? "badge-indigo" : p === 3 ? "badge-cyan" : "badge-muted";
      return `<span class="badge ${cls}">#${p}${empate ? " =" : ""}</span>`;
    };

    const rowsHtml = filas.map((r) => {
      const pctBar = vista === "rapidos80"
        ? Math.max(4, Math.min(100, ((r.velocidad || 0) / maxBarra) * 100))
        : metrica.menorEsMejor
          ? Math.max(4, Math.min(100, (1 - (r.valor || 0) / (maxBarra * 1.15)) * 100))
          : Math.max(4, Math.min(100, ((r.valor || 0) / maxBarra) * 100));
      const valTxt = metrica.unidad === "ms"
        ? `${Math.round(r.valor)} ms`
        : `${Number(r.valor).toFixed(1)}${metrica.unidad === "%" ? "%" : ` ${metrica.unidad}`}`;
      const velTxt = r.velocidad != null && r.velocidad > 0 ? `${r.velocidad.toFixed(1)} ${unidadVel}` : "--";
      const barColor = vista === "rapidos80" ? "var(--accent-cyan, #06b6d4)" : r.puesto === 1 ? "var(--accent-emerald, #10b981)" : "var(--accent-indigo, #6366f1)";
      const modoEvRow = r.item?.evaluacion_v2?.modo_evidencia;
      const evPill = modoEvRow === "certificacion_completa"
        ? ` <span class="badge badge-emerald" style="font-size:9.5px;" title="Certificación completa: 10 niveles con 3 variantes por nivel (k=3)">k=3</span>`
        : modoEvRow === "escalera_adaptativa"
          ? ` <span class="badge badge-cyan" style="font-size:9.5px;" title="Cribado rápido: 2 variantes por nivel con parada temprana (k=2)">k=2</span>`
          : modoEvRow === "mixto"
            ? ` <span class="badge badge-amber" style="font-size:9.5px;" title="Mezcla pruebas de certificación (k=3) y de cribado rápido (k=2)">mix</span>`
            : "";
      return `<tr>
        <td style="white-space:nowrap;">${badgePuesto(r.puesto, r.empate)}</td>
        <td><code>${esc(r.item?.id || "--")}</code>${evPill}</td>
        <td style="min-width:140px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <div style="flex:1;height:8px;border-radius:999px;background:rgba(148,163,184,0.2);overflow:hidden;">
              <div style="width:${pctBar.toFixed(1)}%;height:100%;border-radius:999px;background:${barColor};"></div>
            </div>
            <strong style="white-space:nowrap;">${valTxt}</strong>
          </div>
        </td>
        <td style="white-space:nowrap;">${velTxt}</td>
      </tr>`;
    }).join("");

    return `<div class="table-wrap"><table class="catalog-table deep-temp-table" style="font-size:11.5px;">
      <thead><tr><th>Puesto</th><th>Modelo</th><th>${esc(metrica.label)}</th><th>Velocidad (${esc(unidadVel)})</th></tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table></div>`;
  }

  function renderEstudioMetricas(ctx) {
    const { $, ESP_TILES, esc, state } = ctx;
    const cont = $("phase2-metrics-study-body");
    if (!cont) return;

    const rules = _reglas();
    const isNoLlama = rules.esModeloNoLlama || (() => false);
    const ui = state.metricsStudy || (state.metricsStudy = { tipo: "generativo", vista: "top3_empates", metrica: "" });

    const btnTipos = document.querySelectorAll("[data-study-tipo]");
    btnTipos.forEach((b) => {
      b.classList.toggle("btn-primary", b.getAttribute("data-study-tipo") === ui.tipo);
      b.classList.toggle("btn-outline", b.getAttribute("data-study-tipo") !== ui.tipo);
    });
    const btnVistas = document.querySelectorAll("[data-study-vista]");
    btnVistas.forEach((b) => {
      b.classList.toggle("btn-primary", b.getAttribute("data-study-vista") === ui.vista);
      b.classList.toggle("btn-outline", b.getAttribute("data-study-vista") !== ui.vista);
    });

    if (!state._metricsStudyWired) {
      state._metricsStudyWired = true;
      btnTipos.forEach((b) => b.addEventListener("click", () => {
        state._metricsStudyLoaded = true;
        ui.tipo = b.getAttribute("data-study-tipo") || "generativo";
        ui.metrica = "";
        renderEstudioMetricas(ctx);
      }));
      btnVistas.forEach((b) => b.addEventListener("click", () => {
        state._metricsStudyLoaded = true;
        ui.vista = b.getAttribute("data-study-vista") || "top3_empates";
        renderEstudioMetricas(ctx);
      }));
      $("phase2-metrics-study-section")?.addEventListener("guarida:section-expanded", () => {
        if (!state._metricsStudyLoaded) {
          state._metricsStudyLoaded = true;
          renderEstudioMetricas(ctx);
        }
      });
    }

    const todos = (state.models || []).filter((m) => m.en_disco);
    const chkCompletosPre = $("study-only-complete");
    if (chkCompletosPre && !chkCompletosPre._wired) {
      chkCompletosPre._wired = true;
      chkCompletosPre.addEventListener("change", () => {
        state._metricsStudyLoaded = true;
        ui.soloCompletos = Boolean(chkCompletosPre.checked);
        renderEstudioMetricas(ctx);
      });
    }
    const selectPre = $("study-metric-filter");
    if (selectPre && !state._metricsStudyLoaded) {
      const creatPre = ctx.ESP_CREATIVAS_TILES || global.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
      const metsPre = ui.tipo === "embedding"
        ? _definirMetricasEmbeddings()
        : _definirMetricasGenerativos(ESP_TILES, creatPre);
      selectPre.innerHTML = `<option value="">Todas las métricas (${metsPre.length})</option>` +
        metsPre.map((mt) => `<option value="${esc(mt.id)}">${esc(mt.label)}</option>`).join("");
      selectPre.onchange = () => {
        state._metricsStudyLoaded = true;
        ui.metrica = selectPre.value || "";
        renderEstudioMetricas(ctx);
      };
    }

    if (!state._metricsStudyLoaded) {
      const nGen = todos.filter((m) => m.categoria !== "embedding" && !isNoLlama(m)).length;
      const nEmb = todos.filter((m) => m.categoria === "embedding").length;
      const nEsp = todos.filter((m) => isNoLlama(m)).length;
      cont.innerHTML = `<div class="row-between" style="flex-wrap:wrap;gap:8px;padding:6px 0;">
        <span class="muted-text" style="font-size:12px;">Carga diferida activa (${nGen} generativos · ${nEmb} embeddings · ${nEsp} especializados en disco). Las 30 tablas de ranking se construyen solo cuando lo pidas.</span>
        <button type="button" class="btn btn-primary btn-xs" id="btn-load-metrics-study">📊 Cargar Estudio de Métricas y Rankings</button>
      </div>`;
      $("btn-load-metrics-study")?.addEventListener("click", () => {
        state._metricsStudyLoaded = true;
        renderEstudioMetricas(ctx);
      });
      return;
    }
    if (ui.tipo === "especializados") {
      const espNoLlama = todos.filter((m) => isNoLlama(m));
      const selectEl = $("study-metric-filter");
      if (selectEl) selectEl.innerHTML = `<option value="">Todas las métricas especializadas</option>`;
      if (!espNoLlama.length) {
        cont.innerHTML = `<div class="muted-text" style="font-size:12px;">No hay modelos ASR, difusión u OCR descargados en disco.</div>`;
        return;
      }
      cont.innerHTML = `<div class="table-wrap"><table class="catalog-table deep-temp-table" style="font-size:11.5px;">
        <thead><tr><th>Modelo</th><th>Tipo</th><th>Tamaño</th><th>Estado de métricas</th><th>Motivo</th></tr></thead>
        <tbody>${espNoLlama.map((m) => {
          const t = rules.detectarTipoNoLlama(m);
          return `<tr>
            <td><code>${esc(m.id)}</code></td>
            <td><span class="badge badge-amber">${esc(TIPO_LABELS[t] || t)}</span></td>
            <td>${Number(m.tamano_gb || 0).toFixed(2)} GB</td>
            <td><span class="badge badge-muted">Sin runner dedicado aún</span></td>
            <td class="muted-text">${esc(rules.motivoBloqueoNoLlama(t))}</td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>`;
      return;
    }

    const creatTiles = ctx.ESP_CREATIVAS_TILES || global.GuarIdARolesGuia?.ESP_CREATIVAS_TILES || [];
    const chkCompletos = $("study-only-complete");
    if (chkCompletos && !chkCompletos._wired) {
      chkCompletos._wired = true;
      chkCompletos.addEventListener("change", () => {
        ui.soloCompletos = Boolean(chkCompletos.checked);
        renderEstudioMetricas(ctx);
      });
    }
    const selEvidencia = $("study-evidence-filter");
    if (selEvidencia && !selEvidencia._wired) {
      selEvidencia._wired = true;
      selEvidencia.addEventListener("change", () => {
        ui.evidencia = selEvidencia.value || "todos";
        renderEstudioMetricas(ctx);
      });
    }
    const filtroEv = ui.evidencia || (selEvidencia ? selEvidencia.value : "todos") || "todos";
    const soloCompletos = ui.soloCompletos !== undefined ? ui.soloCompletos : (chkCompletos ? chkCompletos.checked : true);
    const totalEspReq = (ESP_TILES || []).length + creatTiles.length;
    const estaCompletoGen = (m) => {
      const v2 = m.evaluacion_v2;
      if (!v2) return false;
      const hasCam = Boolean(v2.cam);
      const espHechas = Number(v2.total_especialidades_v2 || 0);
      return hasCam && (totalEspReq === 0 || espHechas >= 16);
    };
    const cumpleEvidenciaGen = (m) => {
      if (filtroEv === "todos") return true;
      return (m.evaluacion_v2?.modo_evidencia || "") === filtroEv;
    };
    const estaCompletoEmb = (m) => Boolean(m.evaluacion_v2?.embedding);

    const pool = ui.tipo === "embedding"
      ? todos.filter((m) => m.categoria === "embedding" && (!soloCompletos || estaCompletoEmb(m)))
      : todos.filter((m) => m.categoria !== "embedding" && !isNoLlama(m) && (!soloCompletos || estaCompletoGen(m)) && cumpleEvidenciaGen(m));
    const metricas = ui.tipo === "embedding"
      ? _definirMetricasEmbeddings()
      : _definirMetricasGenerativos(ESP_TILES, creatTiles);
    const unidadVel = ui.tipo === "embedding" ? "frag/s" : "t/s";

    const selectEl = $("study-metric-filter");
    if (selectEl) {
      const prev = ui.metrica || "";
      selectEl.innerHTML = `<option value="">Todas las métricas (${metricas.length})</option>` +
        metricas.map((mt) => `<option value="${esc(mt.id)}" ${mt.id === prev ? "selected" : ""}>${esc(mt.label)}</option>`).join("");
      selectEl.onchange = () => {
        ui.metrica = selectEl.value || "";
        renderEstudioMetricas(ctx);
      };
    }

    if (!pool.length) {
      const filtrosActivos = [];
      if (soloCompletos) filtrosActivos.push("<em>Solo completos</em>");
      if (ui.tipo === "generativo" && filtroEv === "certificacion_completa") filtrosActivos.push("<em>Solo Certificados (k=3)</em>");
      if (ui.tipo === "generativo" && filtroEv === "escalera_adaptativa") filtrosActivos.push("<em>Solo Cribado (k=2)</em>");
      const filtrosTxt = filtrosActivos.length ? ` con los filtros ${filtrosActivos.join(" y ")}` : "";
      cont.innerHTML = `<div class="muted-text" style="font-size:12px;padding:8px 0;">
        <span class="badge badge-emerald" style="margin-right:6px;">v2_estricta</span>
        No hay modelos de tipo <strong>${esc(ui.tipo)}</strong> que coincidan${filtrosTxt}. Prueba a cambiar el filtro de <strong>Evidencia</strong> a <em>Todos</em>, desmarcar <em>Solo completos</em> o lanzar pruebas desde el <strong>Lanzador</strong>.
      </div>`;
      return;
    }

    const metricasActivas = ui.metrica ? metricas.filter((x) => x.id === ui.metrica) : metricas;
    const tarjetas = metricasActivas.map((mt) => {
      if (ui.vista === "rapidos80" && !mt.admiteRapidos80) return "";
      let filas = [];
      if (ui.vista === "top3_empates") {
        filas = rules.calcularTop3ConEmpates(pool, { getValor: mt.getValor, getVelocidad: mt.getVelocidad, menorEsMejor: mt.menorEsMejor });
      } else if (ui.vista === "top10_vel") {
        filas = rules.calcularTop10DesempateVelocidad(pool, { getValor: mt.getValor, getVelocidad: mt.getVelocidad, menorEsMejor: mt.menorEsMejor, limite: 10 });
      } else if (ui.vista === "rapidos80") {
        filas = rules.calcularTop3RapidosCalificados(pool, { getValor: mt.getValor, getVelocidad: mt.getVelocidad, minNota: 80, maxNota: 100, limite: 3 });
      }
      const subVista = ui.vista === "top3_empates"
        ? "Top 3 (todos los empatados)"
        : ui.vista === "top10_vel"
          ? "Top 10 (desempate t/s)"
          : "Top 3 más rápidos (80%–100%)";
      const puedeMedirSolo =
        (ui.tipo === "generativo" && (mt.id.startsWith("esp_") || mt.id === "score_v2" || mt.id === "techo_v2" || mt.id === "cam_v2" || mt.id === "cam_passk")) ||
        ui.tipo === "embedding";
      const btnMedirHtml = puedeMedirSolo
        ? `<button type="button" class="btn btn-outline btn-xs" data-run-single-metric="${esc(mt.id)}" title="Mide solo esta métrica v2 sobre los modelos marcados con checkbox">▶ Medir esta métrica v2</button>`
        : "";
      return `<div class="mini-card" style="margin-bottom:10px;">
        <div class="row-between" style="flex-wrap:wrap;gap:6px;margin-bottom:4px;">
          <strong>${esc(mt.label)}</strong>
          <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <span class="badge badge-emerald">v2_estricta</span>
            <span class="badge badge-indigo">${esc(subVista)}</span>
            ${btnMedirHtml}
          </span>
        </div>
        ${mt.desc ? `<div class="muted-text" style="font-size:11px;margin-bottom:6px;">${esc(mt.desc)}</div>` : ""}
        ${_renderBarrasYTabla(esc, filas, mt, ui.vista, unidadVel)}
      </div>`;
    }).filter(Boolean);

    cont.innerHTML = tarjetas.length
      ? tarjetas.join("")
      : `<div class="muted-text" style="font-size:12px;">No hay datos aplicables para la vista seleccionada.</div>`;

    cont.querySelectorAll("[data-run-single-metric]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.getAttribute("data-run-single-metric") || "";
        const ids = Array.from(state.selectedTestModels || []);
        const lanzador = global.GuarIdALanzador;
        const mApi = ctx.modelosApi || global.GuarIdAModelosApi?.createModelosApi?.(ctx.api);
        const busObj = ctx.bus || global.GuarIdAEvents?.bus;
        if (!lanzador || !mApi || !busObj) return;
        const plan = key.startsWith("esp_")
          ? { especialidades: [key.slice(4)] }
          : (key === "cam_v2" || key === "cam_passk")
            ? { cam: true }
            : { score: true };
        await lanzador.ejecutarPlanParaModelos(ctx, mApi, busObj, ids, plan);
      });
    });
  }

  function _motorIdPorTipo(tipo, modelId) {
    if (tipo === "difusion") return "stable-diffusion-cpp";
    if (tipo === "asr") return "asr-dedicado";
    if (tipo === "ocr") return "ocr-dedicado";
    if (String(modelId || "").toLowerCase().includes("llama3.2-vision")) return "llama-mllama";
    return "llama-server";
  }

  async function _cargarEstadoMotores(ctx) {
    const { api, state } = ctx;
    if (typeof api !== "function") return;
    try {
      const res = await api("/api/motores");
      if (Array.isArray(res?.motores)) {
        state.motoresEstado = Object.fromEntries(res.motores.map((m) => [m.id, m]));
      }
    } catch (_) {
      // Silencioso en modo sin backend
    }
  }

  function renderEspecializadosNoLlama(ctx) {
    const { $, api, esc, showToast, state } = ctx;
    const cont = $("phase2-specialized-grid");
    if (!cont) return;
    const rules = _reglas();
    const isNoLlama = rules.esModeloNoLlama || (() => false);
    const isVL = rules.esModeloVL || (() => false);
    const modelos = (state.models || []).filter((m) => m.en_disco && (isNoLlama(m) || isVL(m)));
    if (!state._specializedSectionWired) {
      state._specializedSectionWired = true;
      $("phase2-specialized-section")?.addEventListener("guarida:section-expanded", () => {
        if (!state._specializedLoaded) {
          state._specializedLoaded = true;
          renderEspecializadosNoLlama(ctx);
        }
      });
    }
    if (!modelos.length) {
      cont.innerHTML = `<div class="muted-text" style="font-size:12px;">No hay modelos ASR, difusión, OCR o VL descargados en disco.</div>`;
      return;
    }
    if (!state._specializedLoaded) {
      cont.innerHTML = `<div class="row-between" style="grid-column:1/-1;flex-wrap:wrap;gap:8px;padding:6px 0;">
        <span class="muted-text" style="font-size:12px;">Carga diferida activa · <strong>${modelos.length}</strong> modelo(s) especializado(s) (ASR / Difusión / OCR / VL) en disco.</span>
        <button type="button" class="btn btn-outline btn-xs" id="btn-load-specialized-grid">🧩 Cargar modelos especializados (${modelos.length})</button>
      </div>`;
      $("btn-load-specialized-grid")?.addEventListener("click", () => {
        state._specializedLoaded = true;
        renderEspecializadosNoLlama(ctx);
      });
      return;
    }
    if (!state._motoresEstadoSolicitado && typeof api === "function") {
      state._motoresEstadoSolicitado = true;
      _cargarEstadoMotores(ctx).then(() => renderEspecializadosNoLlama(ctx));
    }
    const motoresMap = state.motoresEstado || {};
    cont.innerHTML = modelos.map((m) => {
      const noLlama = isNoLlama(m);
      const vl = isVL(m);
      const tipo = noLlama ? rules.detectarTipoNoLlama(m) : "vl";
      const motivo = noLlama
        ? rules.motivoBloqueoNoLlama(tipo)
        : "Modelo VL híbrido: compatible con pruebas de texto/especialidades en llama-server y preparado para tests de visión/imagen.";
      const motorId = noLlama ? _motorIdPorTipo(tipo, m.id) : _motorIdPorTipo("vl", m.id);
      const motorInfo = motoresMap[motorId];
      const instalado = Boolean(motorInfo?.instalado);
      const badgeMotor = instalado
        ? `<span class="badge badge-emerald">Motor ${esc(motorId)} listo</span>`
        : `<span class="badge badge-muted">Motor ${esc(motorId)} no instalado</span>`;
      const tipoBadge = vl && !noLlama
        ? `<span class="badge badge-indigo">Visión / VL</span>`
        : `<span class="badge badge-amber">${esc(TIPO_LABELS[tipo] || tipo)}</span>`;
      const tax = m.taxonomia_hf || null;
      const tagsHtml = Array.isArray(tax?.pipeline_tags) && tax.pipeline_tags.length
        ? `<div class="phase4-param-pills" style="margin-top:4px;">${tax.pipeline_tags.slice(0, 6).map((t) => `<span class="param-chip ${t.estado_tests === "activo" ? "badge-emerald" : "badge-amber"}" title="${esc(t.familia || "")} · ${esc(t.estado_tests || "")}">${esc(t.pipeline_tag)}</span>`).join("")}</div>`
        : "";
      const avisoTestHtml = tax?.tiene_tests_faltantes && Array.isArray(tax.avisos_sin_tests) && tax.avisos_sin_tests.length
        ? `<div class="muted-text" style="font-size:11px;margin-top:6px;padding:6px 8px;border-radius:6px;background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.35);">
             ⚠ ${esc(tax.avisos_sin_tests[0].mensaje)}
             ${tax.avisos_sin_tests[0].url_github ? ` · <a href="${esc(tax.avisos_sin_tests[0].url_github)}" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">Solicitar test en GitHub</a>` : ""}
           </div>`
        : "";
      const mmV2 = m.evaluacion_v2?.multimodal && typeof m.evaluacion_v2.multimodal === "object"
        ? Object.values(m.evaluacion_v2.multimodal)
        : [];
      const badgeMmV2 = mmV2.length
        ? mmV2.map((rm) => `<span class="badge badge-emerald" title="Evaluación multimodal v2_estricta (${esc(rm.modalidad)})">v2 ${esc(rm.modalidad)}: ${Number(rm.score_fiable || 0).toFixed(1)}% · L${Number(rm.nivel_techo || 0)}</span>`).join(" ")
        : "";
      return `<div class="card phase4-card phase4-card-untouched">
        <div class="row-between" style="align-items:flex-start;gap:8px;">
          <div>
            <strong style="font-size:14px;">${esc(m.id)}</strong>
            <div class="muted-text" style="font-size:11.5px;">${Number(m.tamano_gb || 0).toFixed(2)} GB · ${esc(m.filename || "")}</div>
          </div>
          ${tipoBadge}
        </div>
        <div class="phase4-param-pills" style="margin-top:6px;">${badgeMotor} ${badgeMmV2}</div>
        ${tagsHtml}
        ${avisoTestHtml}
        <div class="muted-text" style="font-size:11.5px;margin-top:6px;">${esc(motivo)}</div>
        <div class="row-actions" style="gap:6px;flex-wrap:wrap;margin-top:8px;">
          ${noLlama
            ? `<button type="button" class="btn btn-outline btn-sm" disabled title="${esc(motivo)}" style="opacity:0.55;cursor:not-allowed;">Auto (4 en 1) deshabilitado</button>`
            : `<button type="button" class="btn btn-primary btn-sm" data-action="gen-specialties-all" data-model="${esc(m.id)}" title="Ejecuta las 26 especialidades de texto en llama-server sobre este modelo VL">Probar 26 Esp. (texto)</button>`
          }
          ${!instalado
            ? (motorInfo?.descargable_auto === false
              ? `<button type="button" class="btn btn-outline btn-sm" disabled title="${esc(motorInfo.motivo_no_descargable || "Sin binario C++ oficial")}">Sin binario oficial (Python)</button>`
              : `<button type="button" class="btn btn-primary btn-sm" data-motor-download="${esc(motorId)}" title="Descarga la última release oficial compatible desde GitHub">Descargar motor</button>`)
            : `<button type="button" class="btn btn-primary btn-sm" data-motor-run-sweep="${esc(motorId)}" data-motor-model="${esc(m.id)}" title="Ejecuta barrido de hardware y guarda la mejor configuración">Optimizar HW</button>
               <button type="button" class="btn btn-outline btn-sm" data-motor-run-test="${esc(motorId)}" data-motor-model="${esc(m.id)}" title="Ejecuta batería multimodal v2_estricta con 2 seeds">Test multimodal v2</button>`
          }
          <button type="button" class="btn btn-outline btn-sm" data-motor-plan="${esc(motorId)}" data-motor-model="${esc(m.id)}" data-motor-gb="${Number(m.tamano_gb || 0).toFixed(2)}">Ver plan HW/tests</button>
        </div>
      </div>`;
    }).join("");

    cont.querySelectorAll('[data-action="gen-specialties-all"]').forEach((btn) => {
      btn.addEventListener("click", async () => {
        const modelId = btn.getAttribute("data-model");
        if (!modelId || typeof api !== "function") return;
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "Lanzando v2...";
        try {
          await api("/api/v2/run-specialties", {
            method: "POST",
            body: JSON.stringify({ modelo_id: modelId, grupo: "todas", async: true }),
          });
          showToast?.(`Tests v2 de texto lanzados para '${modelId}'.`, "ok");
          if (global.GuarIdAEvents?.emit) {
            global.GuarIdAEvents.emit("calibration:poll", { modelo_id: modelId });
          }
        } catch (err) {
          showToast?.(`Error lanzando tests v2 para '${modelId}': ${err?.message || err}`, "err");
        } finally {
          btn.disabled = false;
          btn.textContent = orig;
        }
      });
    });

    cont.querySelectorAll("[data-motor-download]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const mid = btn.getAttribute("data-motor-download");
        if (!mid || typeof api !== "function") return;
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "Descargando...";
        try {
          const res = await api("/api/motores/descargar", { method: "POST", body: JSON.stringify({ motor_id: mid }) });
          showToast?.(`Motor '${mid}' instalado (${res?.tag_name || "latest"}).`, "ok");
          await _cargarEstadoMotores(ctx);
          renderEspecializadosNoLlama(ctx);
        } catch (err) {
          showToast?.(`Error descargando '${mid}': ${err?.message || err}`, "err");
          btn.disabled = false;
          btn.textContent = orig;
        }
      });
    });

    cont.querySelectorAll("[data-motor-run-sweep]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const motorId = btn.getAttribute("data-motor-run-sweep");
        const modelId = btn.getAttribute("data-motor-model");
        if (!motorId || !modelId || typeof api !== "function") return;
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "Optimizando...";
        try {
          const res = await api("/api/motores/ejecutar-barrido", {
            method: "POST",
            body: JSON.stringify({ motor_id: motorId, modelo_id: modelId }),
          });
          showToast?.(
            `Barrido HW '${motorId}' OK (${res?.metricas?.latencia_s ?? "--"}s · etapa ${res?.config_optima?.etapa || "optima"}).`,
            "ok"
          );
        } catch (err) {
          showToast?.(`Error en barrido HW '${motorId}': ${err?.message || err}`, "err");
        } finally {
          btn.disabled = false;
          btn.textContent = orig;
        }
      });
    });

    cont.querySelectorAll("[data-motor-run-test]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const motorId = btn.getAttribute("data-motor-run-test");
        const modelId = btn.getAttribute("data-motor-model");
        if (!motorId || !modelId || typeof api !== "function") return;
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "Evaluando v2...";
        try {
          const res = await api("/api/motores/ejecutar-test", {
            method: "POST",
            body: JSON.stringify({ motor_id: motorId, modelo_id: modelId }),
          });
          showToast?.(
            `Test multimodal v2 '${modelId}': ${Number(res?.score_fiable || 0).toFixed(1)}% (L${res?.nivel_techo ?? 0}).`,
            "ok"
          );
          if (typeof ctx.loadCatalog === "function") await ctx.loadCatalog();
          else if (typeof ctx.loadModels === "function") await ctx.loadModels();
        } catch (err) {
          showToast?.(`Error en test multimodal '${modelId}': ${err?.message || err}`, "err");
        } finally {
          btn.disabled = false;
          btn.textContent = orig;
        }
      });
    });

    cont.querySelectorAll("[data-motor-plan]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const motorId = btn.getAttribute("data-motor-plan");
        const modelId = btn.getAttribute("data-motor-model");
        const gb = Number(btn.getAttribute("data-motor-gb") || 0);
        if (!motorId || typeof api !== "function") return;
        try {
          const res = await api("/api/motores/plan-barrido", {
            method: "POST",
            body: JSON.stringify({ motor_id: motorId, modelo_id: modelId, tamano_gb: gb }),
          });
          const etapas = (res?.plan_barrido || []).map((p) => p.etapa).join(", ");
          const tests = (res?.bateria_tests || []).map((t) => t.nombre).join(" · ");
          showToast?.(`Plan ${motorId}: [${etapas}] | Tests: ${tests}`, "info");
        } catch (err) {
          showToast?.(`Error consultando plan HW: ${err?.message || err}`, "err");
        }
      });
    });
  }

  global.GuarIdAAfinamientoMetricas = {
    renderEstudioMetricas,
    renderEspecializadosNoLlama,
  };
})(window);
