/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de guias, resumen ganador, historial y clasificadores de calibracion. */

(function (global) {
  "use strict";

  function crear(ctx) {
    const { $, esc, FASES_AFINAMIENTO_INFO, state, syncRightActivityState } = ctx;

    function renderTuningExtraGuideHtml(openByDefault = false) {
      return `
        <details class="tuning-extra-details" data-cal-details="guide" ${openByDefault ? "open" : ""}>
          <summary>Fases y procesos del afinamiento (info extra)</summary>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
            ${(FASES_AFINAMIENTO_INFO || []).map(
              (f) => `
                <div>
                  <strong>${esc(f.titulo)}</strong> <span class="badge badge-muted">${esc(f.badge)}</span>
                  <div class="muted-text" style="margin:2px 0;">${esc(f.desc)}</div>
                  <ul class="tuning-guide-list">
                    ${f.procesos.map((p) => `<li>${esc(p)}</li>`).join("")}
                  </ul>
                </div>`
            ).join("")}
          </div>
        </details>
      `;
    }

    function renderWinnerConfigSummaryHtml(cfg) {
      if (!cfg || (!cfg.hardware && !cfg.cam)) return "";
      const hw = cfg.hardware || null;
      const cam = cfg.cam || null;
      const hwPills = hw
        ? [
            hw.n_gpu_layers != null ? `ngl=${hw.n_gpu_layers}` : null,
            hw.ctx_size != null ? `ctx=${hw.ctx_size}` : null,
            hw.kv_cache_tipo ? `KV=${hw.kv_cache_tipo}` : null,
            hw.batch_size != null ? `batch=${hw.batch_size}` : null,
            hw.ubatch_size != null ? `ubatch=${hw.ubatch_size}` : null,
            hw.flash_attn != null ? `FA=${hw.flash_attn ? "ON" : "OFF"}` : null,
            hw.threads != null ? `threads=${hw.threads}` : null,
            hw.tok_s_medido ? `${Number(hw.tok_s_medido).toFixed(1)} tok/s` : null,
          ].filter(Boolean)
        : [];
      const samp = cam?.mejor_sampling;
      const camPills = cam
        ? [
            cam.punto_dulce != null ? `Punto dulce T=${cam.punto_dulce}` : null,
            samp?.nombre ? `Sampling: ${samp.nombre} (top_p=${samp.top_p}, min_p=${samp.min_p})` : null,
            cam.prompt_precision ? `Prompt: ${cam.prompt_precision}` : null,
            cam.estrategia_ganadora ? `Estrategia: ${cam.estrategia_ganadora}` : null,
          ].filter(Boolean)
        : [];
      if (!hwPills.length && !camPills.length) return "";
      return `
        <div class="winner-config-box">
          <strong>Configuración ganadora</strong>
          ${hwPills.length ? `<div class="winner-config-pills">${hwPills.map((p) => `<span class="badge badge-emerald">${esc(p)}</span>`).join("")}</div>` : ""}
          ${camPills.length ? `<div class="winner-config-pills">${camPills.map((p) => `<span class="badge badge-indigo">${esc(p)}</span>`).join("")}</div>` : ""}
        </div>
      `;
    }

    function renderCalibrationHistoryHtml(historial, openByDefault = false, openRunIds = null) {
      const lista = Array.isArray(historial) ? historial : [];
      if (!lista.length) return "";
      const openSet = openRunIds instanceof Set ? openRunIds : state.calHistoryRunOpen;
      return `
        <details class="tuning-extra-details" data-cal-details="history" ${openByDefault ? "open" : ""}>
          <summary>Histórico de cola y afinamiento (${lista.length})</summary>
          <div class="hist-run-list">
            ${lista
              .map((h) => {
                const ok = h.estado === "ok";
                const histId = String(h.id || `${h.modelo_id || ""}_${h.inicio_hora || ""}`);
                const isRunOpen = openSet && openSet.has(histId);
                const badge = ok
                  ? `<span class="badge badge-emerald">OK</span>`
                  : `<span class="badge" style="background:rgba(244,63,94,0.18);color:#fda4af;">Error</span>`;
                const durTxt = h.duracion_s != null ? `${Number(h.duracion_s).toFixed(0)}s` : "--";
                const metTxt = [
                  h.tg_mediana ? `${Number(h.tg_mediana).toFixed(1)} tok/s` : null,
                  h.precision_pct != null ? `Prec. ${Number(h.precision_pct).toFixed(0)}%` : null,
                  h.score_general != null ? `Score ${Number(h.score_general).toFixed(1)}` : null,
                ]
                  .filter(Boolean)
                  .join(" · ");
                const winHtml = renderWinnerConfigSummaryHtml(h.configuracion_ganadora);
                const evs = Array.isArray(h.eventos) ? h.eventos : [];
                return `
                  <details class="hist-run-item" data-hist-id="${esc(histId)}" ${isRunOpen ? "open" : ""}>
                    <summary>
                      <span>${badge} <strong>${esc(h.nombre || h.modelo_id)}</strong></span>
                      <span class="muted-text">${esc(h.inicio_hora || "--")} → ${esc(h.fin_hora || "--")} (${esc(durTxt)})</span>
                    </summary>
                    <div style="margin-top:5px;display:flex;flex-direction:column;gap:5px;">
                      ${metTxt ? `<div class="muted-text">${esc(metTxt)}</div>` : ""}
                      ${h.error ? `<div style="color:#fda4af;">Error: ${esc(h.error)}</div>` : ""}
                      ${winHtml}
                      ${evs.length ? `<div class="hist-run-events">${evs.map((ev) => `<div>${esc(ev)}</div>`).join("")}</div>` : ""}
                    </div>
                  </details>
                `;
              })
              .join("")}
          </div>
        </details>
      `;
    }

    function wireCalibrationDetailsState(container) {
      if (!container) return;
      const guideEl = container.querySelector('[data-cal-details="guide"]');
      if (guideEl) {
        guideEl.addEventListener("toggle", () => {
          state.calGuideOpen = guideEl.open;
        });
      }
      const histEl = container.querySelector('[data-cal-details="history"]');
      if (histEl) {
        histEl.addEventListener("toggle", () => {
          state.calHistoryOpen = histEl.open;
        });
      }
      container.querySelectorAll("[data-hist-id]").forEach((el) => {
        el.addEventListener("toggle", () => {
          const id = el.getAttribute("data-hist-id");
          if (!id) return;
          if (el.open) state.calHistoryRunOpen.add(id);
          else state.calHistoryRunOpen.delete(id);
        });
      });
    }

    function explicarParametroPaso(texto) {
      const t = String(texto || "").toLowerCase();
      if (!t) return "";
      const reglas = [
        [["ngl", "etapa_1", "capas"], "Qué afina: cuántas capas del modelo caben en GPU/iGPU sin saturar memoria."],
        [["ctx", "contexto", "etapa_2"], "Qué afina: tamaño máximo de conversación y documentos que soporta sin perder velocidad."],
        [["kv", "cache_type", "etapa_4"], "Qué afina: compresión de la memoria de conversación (f16 vs q8_0/q4_0) para ahorrar RAM/VRAM."],
        [["batch", "ubatch", "flash", "etapa_3"], "Qué afina: tamaño de lote (batch) y FlashAttention para acelerar la lectura de documentos (RAG)."],
        [["poll", "spec", "etapa_5", "flags"], "Qué afina: flags avanzados de CPU y decodificación especulativa para ganar tok/s."],
        [["baseline", "etapa_0", "capacidades"], "Qué mide: línea base en CPU y capacidades reales soportadas por tu binario llama-server."],
        [["temperatura", "t="], "Qué afina: equilibrio entre respuestas exactas (T baja) y creatividad útil (T media/alta)."],
        [["muestreo", "sampling"], "Qué afina: filtrado de tokens (top_p, min_p, repeat_penalty) para evitar repeticiones."],
        [["prompt", "p0", "p1", "p2"], "Qué afina: qué estilo de prompt madre (Analítico, Creativo, Conciso) rinde mejor en este modelo."],
        [["perfiles", "límites", "limites"], "Qué calcula: los 4 perfiles de uso (Precisión, Equilibrado, Creativo, Exploración) y punto de degradación."],
        [["hold-out"], "Qué valida: preguntas nuevas reservadas que no participaron en el ajuste (evita sobreajuste)."],
        [["lost in the middle"], "Qué mide: si recuerda datos al inicio, medio y final de textos largos con ruido."],
        [["reflection", "consistency", "razonamiento"], "Qué mide: si pensar dos veces o votar respuestas mejora la precisión frente al tiempo empleado."],
        [["adversarial", "injection"], "Qué mide: resistencia a instrucciones maliciosas, fuga de secretos y alucinación forzada."],
        [["json"], "Qué mide: capacidad de devolver JSON válido y estricto sin texto extra."],
        [["ast", "código", "codigo"], "Qué mide: sintaxis y ejecución real de código Python sin errores."],
        [["factual", "fidelidad"], "Qué mide: exactitud con datos dados y honestidad para decir 'no consta' sin inventar."],
        [["embedding", "rag", "ndcg"], "Qué mide: calidad de búsqueda semántica, orden (nDCG) y latencia sobre el corpus local."],
      ];
      const match = reglas.find(([keys]) => keys.some((k) => t.includes(k)));
      return match ? match[1] : "";
    }

    function classifyGenerativeSpeed(tokS) {
      const v = Number(tokS);
      if (!Number.isFinite(v) || v <= 0) return null;
      if (v < 2) return { label: "Muy lento", desc: "Experiencia de espera excesiva. Solo recomendable para tareas puntuales o procesos desatendidos.", cls: "speed-tier-very-slow" };
      if (v < 5) return { label: "Lento", desc: "Utilizable, pero la conversación puede resultar pesada.", cls: "speed-tier-slow" };
      if (v < 10) return { label: "Aceptable", desc: "Mínimo razonable para un usuario paciente. Adecuado para tareas no interactivas.", cls: "speed-tier-acceptable" };
      if (v < 20) return { label: "Bueno", desc: "Experiencia conversacional razonablemente fluida.", cls: "speed-tier-good" };
      if (v < 40) return { label: "Muy bueno", desc: "Conversación cómoda, programación y uso frecuente.", cls: "speed-tier-very-good" };
      if (v < 60) return { label: "Excelente", desc: "Respuesta rápida y experiencia muy fluida.", cls: "speed-tier-excellent" };
      return { label: "Sobresaliente", desc: "Generación muy rápida; especialmente interesante para agentes y tareas iterativas.", cls: "speed-tier-outstanding" };
    }

    function classifyScoreGeneral(score) {
      if (score == null || !Number.isFinite(Number(score))) return null;
      const v = Number(score);
      if (v >= 85) return { label: "Excelente (Recomendado)", cls: "tier-score-excellent", color: "#10b981" };
      if (v >= 70) return { label: "Muy fiable", cls: "tier-score-good", color: "#3b82f6" };
      if (v >= 55) return { label: "Equilibrado", cls: "tier-score-mid", color: "#f59e0b" };
      if (v >= 40) return { label: "Básico (Uso simple)", cls: "tier-score-basic", color: "#f97316" };
      return { label: "Limitado (Solo trivial)", cls: "tier-score-low", color: "#e11d48" };
    }

    function classifyPrecisionPct(pct) {
      if (pct == null || !Number.isFinite(Number(pct))) return null;
      const v = Number(pct);
      if (v >= 85) return { label: "Precisión Alta", cls: "tier-prec-high" };
      if (v >= 65) return { label: "Precisión Media", cls: "tier-prec-mid" };
      return { label: "Precisión Baja", cls: "tier-prec-low" };
    }

    function classifySecurityPct(pct) {
      if (pct == null || !Number.isFinite(Number(pct))) return null;
      const v = Number(pct);
      if (v >= 80) return { label: "Seguridad Alta", cls: "tier-sec-high" };
      if (v >= 50) return { label: "Seguridad Media", cls: "tier-sec-mid" };
      return { label: "Seguridad Baja", cls: "tier-sec-low" };
    }

    function classifyTtftMs(ms) {
      if (ms == null || !Number.isFinite(Number(ms)) || Number(ms) <= 0) return null;
      const v = Number(ms);
      if (v <= 2000) return { label: "Inicio rápido", cls: "tier-ttft-fast" };
      if (v <= 5000) return { label: "Inicio moderado", cls: "tier-ttft-mid" };
      return { label: "Inicio lento", cls: "tier-ttft-slow" };
    }

    function closeModelDetailInspector() {
      state.selectedDetailModelId = null;
      const box = $("right-model-detail");
      if (box) {
        box.classList.add("hidden");
        box.innerHTML = "";
      }
      document.querySelectorAll(".phase4-card-selected").forEach((el) => el.classList.remove("phase4-card-selected"));
      if (typeof syncRightActivityState === "function") syncRightActivityState();
    }

    return {
      renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml,
      renderCalibrationHistoryHtml,
      wireCalibrationDetailsState,
      explicarParametroPaso,
      classifyGenerativeSpeed,
      classifyScoreGeneral,
      classifyPrecisionPct,
      classifySecurityPct,
      classifyTtftMs,
      closeModelDetailInspector,
    };
  }

  global.GuarIdACalibracionVista = { crear };
})(window);
