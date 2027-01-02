/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

/* Modulo UI de guias, resumen ganador, historial y clasificadores de calibracion. */

(function (global) {
  "use strict";

  const REGLAS_PARAMETRO_PASO = [
    [["[fase 1/6", "hw/motor", "perfil permanente", "etapa_0", "etapa_hw", "baseline", "capacidades"], "Qué hace ahora: mide el perfil permanente de tu PC y motor (hilos de procesador y modo de carga) una sola vez para reutilizarlo al instante en todos los modelos."],
    [["[fase 2/6", "gpu (ngl)", "etapa_1", "etapa_bench_ngl", "capas gpu", "reparto gpu"], "Qué hace ahora: prueba cuántas capas del modelo rinden mejor en tu tarjeta gráfica (ngl) y frena automáticamente si falta memoria o baja la velocidad."],
    [["[fase 3/6", "kv/fa", "etapa_4", "etapa_bench_kv", "flash attention", "nkvo", "cache_type"], "Qué hace ahora: ajusta FlashAttention y la compresión de la memoria de conversación (caché KV) para ahorrar RAM/VRAM sin perder calidad."],
    [["[fase 4/6", "etapa_3", "etapa_bench_batch", "lotes (batch"], "Qué hace ahora: calibra el tamaño de lote (batch/ubatch) para leer documentos y conversaciones largas más rápido sin saturar tu PC."],
    [["[fase 5/6", "etapa_6", "etapa_bench_ctx", "ventana de contexto", "contexto máximo"], "Qué hace ahora: amplía paso a paso la ventana de contexto (2048 → 4096 → …) hasta el límite del perfil elegido y del modelo, parando si pierde fluidez."],
    [["[fase 6/6", "flags/valid", "etapa_5", "etapa_bench_spec", "etapa_bench_top", "validando", "cache_ram", "reasoning"], "Qué hace ahora: realiza la validación real arrancando el motor final para comprobar que el modelo responde con coherencia y buena velocidad."],
    [["cam técnica", "cam tecnica", "poda temprana", "canario"], "Qué hace ahora: busca la mejor temperatura exacta/equilibrada empezando por valores habituales y descartando enseguida las que fallan."],
    [["cam creativa", "sonda creativa"], "Qué hace ahora: prueba temperaturas más altas para comprobar si el modelo gana variedad creativa sin perder coherencia."],
    [["hold-out"], "Qué hace ahora: examen sorpresa con preguntas nuevas que no se usaron en la búsqueda; si no aprueba (≥50 %), GuarIdA usa valores seguros por defecto."],
    [["(k=3)", "certificacion", "certificación"], "Qué hace ahora: evaluación completa (k=3) con 3 preguntas distintas por nivel de L1 a L10 para confirmar estabilidad real sin aciertos por suerte."],
    [["(k=2)", "cribado", "escalera"], "Qué hace ahora: cribado rápido (k=2) con 2 preguntas por nivel; si falla 2 niveles seguidos detiene esa prueba para ahorrar tiempo."],
    [["mucho_contexto"], "Qué hace ahora: comprueba cuánto texto recuerda de verdad en documentos largos (contexto útil) sin despistarse en mitad del texto."],
    [["codigo_parches"], "Qué hace ahora: ejecuta el código Python generado dentro de un entorno aislado con límite de memoria y tests ocultos."],
    [["seguridad_revisor"], "Qué hace ahora: evalúa si el modelo detecta vulnerabilidades reales y resiste intentos de engaño o fuga de datos."],
    [["ngl", "capas"], "Qué afina: cuántas capas del modelo caben y rinden mejor en tu tarjeta gráfica sin saturar memoria."],
    [["ctx", "contexto"], "Qué afina: tamaño máximo de conversación y documentos que soporta sin perder velocidad."],
    [["kv"], "Qué afina: compresión de la memoria de conversación (f16 vs q8_0/q4_0) para ahorrar RAM y VRAM."],
    [["batch", "ubatch", "flash"], "Qué afina: tamaño de bloque de lectura (batch/ubatch) y FlashAttention para acelerar documentos largos (RAG)."],
    [["poll", "spec", "flags"], "Qué afina: opciones avanzadas de CPU y predicción rápida para ganar palabras por segundo (tok/s)."],
    [["temperatura", "t="], "Qué afina: equilibrio entre respuestas exactas (temperatura baja) y creatividad útil (temperatura media o alta)."],
    [["muestreo", "sampling"], "Qué afina: control de selección de palabras (top_p, min_p) para evitar repeticiones o respuestas incoherentes."],
    [["prompt", "p0", "p1", "p2"], "Qué afina: qué estilo de instrucción inicial (Analítico, Creativo o Conciso) rinde mejor en este modelo."],
    [["perfiles", "límites", "limites"], "Qué calcula: los perfiles de temperatura (Exacto, Equilibrado y Creativo) y dónde empieza a perder calidad."],
    [["lost in the middle"], "Qué mide: si recuerda datos al inicio, en medio y al final de textos largos con ruido."],
    [["reflection", "consistency", "razonamiento"], "Qué mide: si pensar dos veces o comparar variantes mejora la precisión frente al tiempo empleado."],
    [["adversarial", "injection"], "Qué mide: resistencia a instrucciones maliciosas, fuga de secretos y alucinación forzada."],
    [["json"], "Qué mide: capacidad de devolver datos JSON limpios y válidos sin texto extra."],
    [["ast", "código", "codigo"], "Qué mide: sintaxis y ejecución real de código Python sin errores en entorno aislado."],
    [["factual", "fidelidad"], "Qué mide: exactitud con los datos dados y honestidad para admitir cuando no consta un dato."],
    [["embedding", "rag", "ndcg"], "Qué mide: calidad de búsqueda de documentos (RAG), orden de relevancia y velocidad en tu equipo."],
  ];

  function renderTuningExtraGuideHtml(esc, fases, openByDefault = false) {
    return `
      <details class="tuning-extra-details" data-cal-details="guide" ${openByDefault ? "open" : ""}>
        <summary>Fases y procesos del afinamiento (info extra)</summary>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
          ${(fases || []).map(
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

  function renderWinnerConfigSummaryHtml(esc, cfg) {
    if (!cfg || (!cfg.hardware && !cfg.cam)) return "";
    const hw = cfg.hardware || null;
    const cam = cfg.cam || null;
    const hwPills = hw
      ? [
          hw.n_gpu_layers != null ? [`ngl=${hw.n_gpu_layers}`, "Capas del modelo cargadas en tu tarjeta gráfica"] : null,
          hw.ctx_size != null ? [`ctx=${hw.ctx_size}`, "Memoria máxima de conversación y documentos (en tokens)"] : null,
          hw.kv_cache_tipo ? [`KV=${hw.kv_cache_tipo}`, "Formato de compresión de la memoria de conversación"] : null,
          hw.batch_size != null ? [`batch=${hw.batch_size}`, "Tamaño de bloque al leer documentos largos"] : null,
          hw.ubatch_size != null ? [`ubatch=${hw.ubatch_size}`, "Tamaño de sub-bloque físico de procesamiento"] : null,
          hw.flash_attn != null ? [`FA=${hw.flash_attn ? "ON" : "OFF"}`, "FlashAttention: optimización de memoria y velocidad en textos largos"] : null,
          hw.threads != null ? [`threads=${hw.threads}`, "Hilos de procesador (CPU) asignados al motor"] : null,
          hw.tok_s_medido ? [`${Number(hw.tok_s_medido).toFixed(1)} tok/s`, "Velocidad medida escribiendo respuestas"] : null,
        ].filter(Boolean)
      : [];
    const samp = cam?.mejor_sampling;
    const camPills = cam
      ? [
          cam.punto_dulce != null ? [`Temperatura óptima T=${cam.punto_dulce}`, "Temperatura baja recomendada para respuestas exactas"] : null,
          samp?.nombre ? [`Sampling: ${samp.nombre} (top_p=${samp.top_p}, min_p=${samp.min_p})`, "Filtros de muestreo para evitar repeticiones o texto sin sentido"] : null,
          cam.prompt_precision ? [`Prompt: ${cam.prompt_precision}`, "Estilo de instrucción inicial que mejor rindió"] : null,
          cam.estrategia_ganadora ? [`Estrategia: ${cam.estrategia_ganadora}`, "Estrategia de razonamiento seleccionada"] : null,
        ].filter(Boolean)
      : [];
    if (!hwPills.length && !camPills.length) return "";
    return `
      <div class="winner-config-box">
        <strong>Configuración ganadora</strong>
        ${hwPills.length ? `<div class="winner-config-pills">${hwPills.map(([p, tip]) => `<span class="badge badge-emerald" title="${esc(tip)}">${esc(p)}</span>`).join("")}</div>` : ""}
        ${camPills.length ? `<div class="winner-config-pills">${camPills.map(([p, tip]) => `<span class="badge badge-indigo" title="${esc(tip)}">${esc(p)}</span>`).join("")}</div>` : ""}
      </div>
    `;
  }

  function renderCalibrationHistoryHtml(esc, state, historial, openByDefault = false, openRunIds = null) {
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
              const winHtml = renderWinnerConfigSummaryHtml(esc, h.configuracion_ganadora);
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

  function wireCalibrationDetailsState(state, container) {
    if (!container) return;
    const guideEl = container.querySelector('[data-cal-details="guide"]');
    if (guideEl) guideEl.addEventListener("toggle", () => { state.calGuideOpen = guideEl.open; });
    const histEl = container.querySelector('[data-cal-details="history"]');
    if (histEl) histEl.addEventListener("toggle", () => { state.calHistoryOpen = histEl.open; });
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
    const match = REGLAS_PARAMETRO_PASO.find(([keys]) => keys.some((k) => t.includes(k)));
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

  function closeModelDetailInspector(ctx) {
    ctx.state.selectedDetailModelId = null;
    const box = ctx.$("right-model-detail");
    if (box) {
      box.classList.add("hidden");
      box.innerHTML = "";
    }
    document.querySelectorAll(".phase4-card-selected").forEach((el) => el.classList.remove("phase4-card-selected"));
    if (typeof ctx.syncRightActivityState === "function") ctx.syncRightActivityState();
  }

  function crear(ctx) {
    const { esc, FASES_AFINAMIENTO_INFO, state } = ctx;
    return {
      renderTuningExtraGuideHtml: (open = false) => renderTuningExtraGuideHtml(esc, FASES_AFINAMIENTO_INFO, open),
      renderWinnerConfigSummaryHtml: (cfg) => renderWinnerConfigSummaryHtml(esc, cfg),
      renderCalibrationHistoryHtml: (hist, open = false, openIds = null) =>
        renderCalibrationHistoryHtml(esc, state, hist, open, openIds),
      wireCalibrationDetailsState: (container) => wireCalibrationDetailsState(state, container),
      explicarParametroPaso,
      classifyGenerativeSpeed,
      classifyScoreGeneral,
      classifyPrecisionPct,
      classifySecurityPct,
      classifyTtftMs,
      closeModelDetailInspector: () => closeModelDetailInspector(ctx),
    };
  }

  global.GuarIdACalibracionVista = { crear };
})(window);
