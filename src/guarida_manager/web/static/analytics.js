/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

(() => {
  "use strict";

  const PALETTE = ["#38bdf8", "#10b981", "#a855f7", "#f59e0b", "#6366f1", "#f43f5e"];

  const PIPELINE_STEPS = [
    {
      id: "pregunta",
      titulo: "1. Pregunta y Filtro",
      sub: "RGPD + Intención",
      resumen: "Tu consulta entra 100% en local. Si activas /rgpd on, se redactan claves, emails o rutas sensibles antes de construir el contexto.",
      detalle: "Además, el enrutador detecta si estás pidiendo un comando (/ficheros, /recall), mencionando un archivo concreto o haciendo una pregunta de arquitectura.",
      beneficio: "Cero fuga de datos y contexto limpio desde el primer milisegundo.",
    },
    {
      id: "ast",
      titulo: "2. Árbol AST + RRF",
      sub: "Solo nodos útiles",
      resumen: "En lugar de volcar ficheros enteros de cientos de líneas, GuarIdA extrae el árbol sintáctico (clases, funciones, llamadas) y combina búsqueda vectorial + BM25 (RRF).",
      detalle: "Cada archivo Python se descompone en nodos con firma, docstring y relaciones. Con WITH RECURSIVE en SQLite expande 2 saltos de dependencias reales.",
      beneficio: "Reduce el tamaño del prompt entre un 45% y un 80% manteniendo el código exacto.",
    },
    {
      id: "memoria",
      titulo: "3. Memoria L1 + P0–P4",
      sub: "Hechos inmutables",
      resumen: "Las decisiones clave (/remember) viven en una ficha L1 compacta y estable. Una cola de prioridad P0–P4 ajusta el presupuesto de tokens según tu ventana de contexto.",
      detalle: "Lo estable va al principio (P0–P1) y los detalles variables al final (P2–P4), evitando recortes arbitrarios y protegiendo la caché KV.",
      beneficio: "El modelo recuerda decisiones de sesiones anteriores sin reenviar todo el historial.",
    },
    {
      id: "kv",
      titulo: "4. Caché KV RAM/Disco",
      sub: "Prefijo reutilizable",
      resumen: "GuarIdA guarda el estado KV en RAM (--cache-ram) y en disco por sesión (/slots). Al volver a un proyecto o seguir un chat, no vuelve a leer todo desde cero.",
      detalle: "En nuestras pruebas reales sobre i5-1135G7, cambiar de proyecto A -> B -> A reutilizó 1.574 tokens y bajó el prefill de 25,85 s a 0,56 s.",
      beneficio: "Respuestas casi instantáneas en turnos sucesivos y cambios de proyecto.",
    },
    {
      id: "motor",
      titulo: "5. Motor Afinado + SSE",
      sub: "Silicio al máximo",
      resumen: "llama-server arranca con los parámetros medidos empíricamente para tu hardware (capas GPU, batch, poll, flash-attn, KV y spec n-gram) y emite tokens en streaming.",
      detalle: "El afinador valida que la configuración no solo sea rápida, sino que supere pruebas de precisión JSON, código AST y fidelidad factual.",
      beneficio: "Máxima fluidez en tu PC doméstico con precisión verificada.",
    },
  ];

  const DEMO_ADR0016 = {
    configs: [
      {
        config_id: "demo_base",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:00:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_0_baseline",
        estado: "ok",
        args: { n_gpu_layers: 0, threads: 4, ctx_size: 2048, batch_size: 512, ubatch_size: 512, kv_cache_tipo: "f16", kv_cache_tipo_v: "f16", kv_etiqueta: "f16", flash_attn: false, spec_type: "none", poll: 50, cache_ram_mib: 0, reasoning_mode: "auto" },
        tg_mediana: 5.5,
        tg_p95: 5.8,
        pp_mediana: 9.9,
        ttft_ms: 11440,
        latencia_total_ms: 14200,
        tokens_prompt: 512,
        tokens_generados: 64,
        tokens_totales: 576,
        mem_pico_mb: 3120,
        mem_gb: 3.05,
        precision_pct: 84.0,
        precision_desglose: { json_pct: 85, codigo_pct: 80, factual_pct: 87, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.12,
        cache_hit_ratio: 0.0,
        score: 3.15,
        desglose_score: { tg_aporte: 2.48, pp_aporte: 0.25, ttft_aporte: 0.44, precision_pct: 84.0, factor_memoria: 0.99, factor_calidad: 0.84, score_final: 3.15 },
        es_ganadora_sesion: false,
        es_pareto_vel_prec: false,
        es_pareto_vel_mem: true,
      },
      {
        config_id: "demo_ngl99",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:03:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_1_ngl",
        estado: "ok",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 2048, batch_size: 512, ubatch_size: 512, kv_cache_tipo: "f16", kv_cache_tipo_v: "f16", kv_etiqueta: "f16", flash_attn: false, spec_type: "none", poll: 50, cache_ram_mib: 0, reasoning_mode: "auto" },
        tg_mediana: 8.1,
        tg_p95: 8.4,
        pp_mediana: 28.4,
        ttft_ms: 4920,
        latencia_total_ms: 7100,
        tokens_prompt: 512,
        tokens_generados: 64,
        tokens_totales: 576,
        mem_pico_mb: 3256,
        mem_gb: 3.18,
        precision_pct: 91.5,
        precision_desglose: { json_pct: 95, codigo_pct: 90, factual_pct: 90, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.05,
        cache_hit_ratio: 0.25,
        score: 5.18,
        desglose_score: { tg_aporte: 3.65, pp_aporte: 0.71, ttft_aporte: 1.02, precision_pct: 91.5, factor_memoria: 0.99, factor_calidad: 0.92, score_final: 5.18 },
        es_ganadora_sesion: false,
        es_pareto_vel_prec: false,
        es_pareto_vel_mem: false,
      },
      {
        config_id: "demo_batch_poll",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:06:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_3_poll",
        estado: "ok",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 2048, batch_size: 2048, ubatch_size: 512, kv_cache_tipo: "f16", kv_cache_tipo_v: "f16", kv_etiqueta: "f16", flash_attn: false, spec_type: "none", poll: 0, cache_ram_mib: 0, reasoning_mode: "off" },
        tg_mediana: 8.9,
        tg_p95: 9.2,
        pp_mediana: 41.2,
        ttft_ms: 3120,
        latencia_total_ms: 5300,
        tokens_prompt: 512,
        tokens_generados: 64,
        tokens_totales: 576,
        mem_pico_mb: 3256,
        mem_gb: 3.18,
        precision_pct: 95.0,
        precision_desglose: { json_pct: 100, codigo_pct: 90, factual_pct: 95, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.0,
        cache_hit_ratio: 0.42,
        score: 6.45,
        desglose_score: { tg_aporte: 4.01, pp_aporte: 1.03, ttft_aporte: 1.60, precision_pct: 95.0, factor_memoria: 0.99, factor_calidad: 0.95, score_final: 6.45 },
        es_ganadora_sesion: false,
        es_pareto_vel_prec: false,
        es_pareto_vel_mem: false,
      },
      {
        config_id: "demo_kv_q8",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:08:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_4_kv_fa",
        estado: "ok",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 4096, batch_size: 2048, ubatch_size: 512, kv_cache_tipo: "q8_0", kv_cache_tipo_v: "q8_0", kv_etiqueta: "q8_0", flash_attn: true, spec_type: "none", poll: 0, cache_ram_mib: 1024, reasoning_mode: "off" },
        tg_mediana: 8.6,
        tg_p95: 8.9,
        pp_mediana: 39.8,
        ttft_ms: 3280,
        latencia_total_ms: 5600,
        tokens_prompt: 512,
        tokens_generados: 64,
        tokens_totales: 576,
        mem_pico_mb: 2980,
        mem_gb: 2.91,
        precision_pct: 94.5,
        precision_desglose: { json_pct: 100, codigo_pct: 90, factual_pct: 93, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.0,
        cache_hit_ratio: 0.54,
        score: 6.19,
        desglose_score: { tg_aporte: 3.87, pp_aporte: 1.00, ttft_aporte: 1.52, precision_pct: 94.5, factor_memoria: 0.99, factor_calidad: 0.95, score_final: 6.19 },
        es_ganadora_sesion: false,
        es_pareto_vel_prec: false,
        es_pareto_vel_mem: true,
      },
      {
        config_id: "demo_winner",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:11:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_5_spec",
        estado: "ok",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 4096, batch_size: 2048, ubatch_size: 512, kv_cache_tipo: "f16", kv_cache_tipo_v: "f16", kv_etiqueta: "f16", flash_attn: false, spec_type: "ngram-simple", poll: 0, cache_ram_mib: 1024, reasoning_mode: "off" },
        tg_mediana: 9.9,
        tg_p95: 10.4,
        pp_mediana: 43.1,
        ttft_ms: 2850,
        latencia_total_ms: 4650,
        tokens_prompt: 512,
        tokens_generados: 64,
        tokens_totales: 576,
        mem_pico_mb: 3256,
        mem_gb: 3.18,
        precision_pct: 97.5,
        precision_desglose: { json_pct: 100, codigo_pct: 95, factual_pct: 97.5, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.0,
        cache_hit_ratio: 0.54,
        score: 7.27,
        desglose_score: { tg_aporte: 4.46, pp_aporte: 1.08, ttft_aporte: 1.75, precision_pct: 97.5, factor_memoria: 0.99, factor_calidad: 0.98, score_final: 7.27 },
        es_ganadora_sesion: true,
        es_pareto_vel_prec: true,
        es_pareto_vel_mem: true,
      },
      {
        config_id: "demo_qwen25_coder",
        sesion_id: "demo_qwen25",
        fecha: "2026-11-29T10:25:00Z",
        modelo_id: "qwen2.5-coder-3b-q4",
        modelo_nombre: "qwen2.5-coder-3b-q4",
        objetivo: "coder_ast",
        etapa: "etapa_5_spec",
        estado: "ok",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 4096, batch_size: 2048, ubatch_size: 512, kv_cache_tipo: "f16", kv_cache_tipo_v: "f16", kv_etiqueta: "f16", flash_attn: false, spec_type: "ngram-simple", poll: 0, cache_ram_mib: 1024, reasoning_mode: "off" },
        tg_mediana: 13.8,
        tg_p95: 14.3,
        pp_mediana: 54.0,
        ttft_ms: 2150,
        latencia_total_ms: 3420,
        tokens_prompt: 420,
        tokens_generados: 64,
        tokens_totales: 484,
        mem_pico_mb: 2540,
        mem_gb: 2.48,
        precision_pct: 93.0,
        precision_desglose: { json_pct: 95, codigo_pct: 95, factual_pct: 89, ast_pct: null, muestras: 3 },
        exito_ratio: 1.0,
        ratio_think_medio: 0.0,
        cache_hit_ratio: 0.58,
        score: 8.12,
        desglose_score: { tg_aporte: 6.90, pp_aporte: 0.81, ttft_aporte: 1.63, precision_pct: 93.0, factor_memoria: 0.99, factor_calidad: 0.93, score_final: 8.12 },
        es_ganadora_sesion: true,
        es_pareto_vel_prec: true,
        es_pareto_vel_mem: true,
      },
      {
        config_id: "demo_kv_f8_crash",
        sesion_id: "demo_adr0016",
        fecha: "2026-11-29T10:09:00Z",
        modelo_id: "Qwen3-4B-Q4_K_M.gguf",
        modelo_nombre: "Qwen3-4B-Q4_K_M.gguf",
        objetivo: "equilibrado",
        etapa: "etapa_4_kv_fa",
        estado: "error_crash",
        error_resumen: "Vulkan Iris Xe incompatible con KV f8_e4m3 (código 3221226505)",
        args: { n_gpu_layers: 99, threads: 4, ctx_size: 4096, batch_size: 2048, ubatch_size: 512, kv_cache_tipo: "f8_e4m3", kv_cache_tipo_v: "f8_e4m3", kv_etiqueta: "f8_e4m3", flash_attn: true, spec_type: "none", poll: 0, cache_ram_mib: 0, reasoning_mode: "off" },
        tg_mediana: 0,
        tg_p95: 0,
        pp_mediana: 0,
        ttft_ms: 0,
        latencia_total_ms: 0,
        tokens_prompt: 0,
        tokens_generados: 0,
        tokens_totales: 0,
        mem_pico_mb: 0,
        mem_gb: 0,
        precision_pct: 0,
        precision_desglose: {},
        exito_ratio: 0,
        ratio_think_medio: 0,
        cache_hit_ratio: null,
        score: 0,
        desglose_score: {},
        es_ganadora_sesion: false,
        es_pareto_vel_prec: false,
        es_pareto_vel_mem: false,
      },
    ],
    filtros_disponibles: {
      modelos: ["Qwen3-4B-Q4_K_M.gguf", "qwen2.5-coder-3b-q4"],
      sesiones: [
        { id: "demo_adr0016", modelo_id: "Qwen3-4B-Q4_K_M.gguf", inicio: "2026-11-29", objetivo: "equilibrado" },
        { id: "demo_qwen25", modelo_id: "qwen2.5-coder-3b-q4", inicio: "2026-11-29", objetivo: "coder_ast" },
      ],
      etapas: ["etapa_0_baseline", "etapa_1_ngl", "etapa_3_poll", "etapa_4_kv_fa", "etapa_5_spec"],
      kv_etiquetas: ["f16", "f8_e4m3", "q8_0"],
      spec_tipos: ["ngram-simple", "none"],
      ctx_valores: [2048, 4096],
    },
    explicacion_reciente: {
      sesion_id: "demo_adr0016",
      modelo_id: "Qwen3-4B-Q4_K_M.gguf",
      equipo: "Intel Core i5-1135G7 · 31.6 GB RAM · gráfica Intel Iris Xe Graphics",
      probadas: 6,
      exitosas: 5,
      descartadas: 1,
      tg_ganador: 9.9,
      tg_base: 5.5,
      mejora_tg: " (+80%)",
      pp_ganador: 43.1,
      pp_base: 9.9,
      mejora_pp: " (+335%)",
      ttft_ganador_s: 2.85,
      ttft_base_s: 11.44,
      precision_ganador: 97.5,
      precision_base: 84.0,
      score_ganador: 7.27,
      score_base: 3.15,
      mem_gb: 3.18,
      motivos: [
        "Uso de la tarjeta gráfica (99 capas): acelera tanto lectura (+335%) como escritura (+80%).",
        "Acelerador inteligente ngram-simple y poll=0: evita bloqueos entre CPU e iGPU.",
        "Precisión verificada del 97.5%: supera JSON estricto, código Python AST y fidelidad factual.",
      ],
    },
  };

  let deps = {
    api: null,
    showToast: () => {},
    switchWorkspaceTab: () => {},
  };

  const state = {
    rawOverview: null,
    demoMode: false,
    subtab: "guide",
    activeStepIdx: 1,
    astData: null,
    selectedIds: [],
    activeConfigId: null,
    scatterMode: "prec_tg",
    barMetric: "score",
    lineMetric: "score",
    filters: {
      model: "all",
      session: "all",
      stage: "all",
      kv: "all",
      spec: "all",
      ctx: "all",
      precMin: 0,
      sort: "score_desc",
      showFailed: false,
    },
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showTooltip(ev, htmlContent) {
    const tip = $("analytics-tooltip");
    if (!tip) return;
    tip.innerHTML = htmlContent;
    tip.classList.remove("hidden");
    const x = Math.min(window.innerWidth - 260, ev.clientX + 14);
    const y = Math.min(window.innerHeight - 140, ev.clientY + 14);
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, y)}px`;
  }

  function hideTooltip() {
    $("analytics-tooltip")?.classList.add("hidden");
  }

  function wireTooltipTriggers(root) {
    if (!root) return;
    root.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("mouseenter", (ev) => showTooltip(ev, el.getAttribute("data-tip") || ""));
      el.addEventListener("mousemove", (ev) => showTooltip(ev, el.getAttribute("data-tip") || ""));
      el.addEventListener("mouseleave", hideTooltip);
    });
  }

  function getActiveSource() {
    if (state.demoMode) {
      return {
        ...DEMO_ADR0016,
        estado_bunker: state.rawOverview?.estado_bunker || {
          cpu: "Equipo de demostración",
          ram_gb: 31.6,
          gpu: "Intel Iris Xe Graphics",
          gtt_gb: 15.8,
          proyectos: 1,
          documentos: 7,
          nodos_ast: 42,
          hechos_memoria: 4,
        },
        comparativa_ast_efectiva: state.astData || state.rawOverview?.comparativa_ast_efectiva,
      };
    }
    return state.rawOverview || {
      configs: [],
      modelos_resumen: [],
      filtros_disponibles: { modelos: [], sesiones: [], etapas: [], kv_etiquetas: [], spec_tipos: [], ctx_valores: [] },
      estado_bunker: {},
      comparativa_ast_efectiva: state.astData || null,
      explicacion_reciente: null,
    };
  }

  function renderGuidePipeline() {
    const cont = $("guide-pipeline-svg");
    const detail = $("guide-step-detail");
    const badge = $("guide-bunker-badge");
    if (!cont || !detail) return;

    const src = getActiveSource();
    const b = src.estado_bunker || {};
    if (badge) {
      badge.textContent = b.cpu
        ? `${b.cpu} · ${b.ram_gb || 0} GB RAM · ${b.nodos_ast || 0} nodos AST`
        : "Búnker 100% offline";
    }

    const w = 900;
    const h = 114;
    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="114" class="pipeline-svg">`;
    PIPELINE_STEPS.forEach((st, idx) => {
      const x = 12 + idx * 176;
      const act = idx === state.activeStepIdx;
      const fill = act ? "rgba(99, 102, 241, 0.24)" : "rgba(22, 27, 40, 0.9)";
      const stroke = act ? "#38bdf8" : "rgba(255,255,255,0.16)";
      const sw = act ? 2.2 : 1.2;
      svg += `
        <g class="pipe-node" data-step-idx="${idx}" style="cursor:pointer">
          <rect x="${x}" y="16" width="154" height="76" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>
          <text x="${x + 77}" y="44" text-anchor="middle" fill="#eef2ff" font-size="12.5" font-weight="700">${esc(st.titulo)}</text>
          <text x="${x + 77}" y="66" text-anchor="middle" fill="#9aa5be" font-size="10.5">${esc(st.sub)}</text>
        </g>
      `;
      if (idx < PIPELINE_STEPS.length - 1) {
        const ax = x + 156;
        svg += `
          <line x1="${ax}" y1="54" x2="${ax + 16}" y2="54" stroke="#38bdf8" stroke-width="1.8"/>
          <polygon points="${ax + 16},54 ${ax + 9},49 ${ax + 9},59" fill="#38bdf8"/>
        `;
      }
    });
    svg += `</svg>`;
    cont.innerHTML = svg;

    cont.querySelectorAll(".pipe-node").forEach((node) => {
      node.addEventListener("click", () => {
        state.activeStepIdx = Number(node.getAttribute("data-step-idx") || 0);
        renderGuidePipeline();
      });
    });

    const step = PIPELINE_STEPS[state.activeStepIdx] || PIPELINE_STEPS[0];
    detail.innerHTML = `
      <div class="guide-step-title">${esc(step.titulo)} — <span>${esc(step.sub)}</span></div>
      <p>${esc(step.resumen)}</p>
      <p class="muted-text">${esc(step.detalle)}</p>
      <div class="guide-step-pill"><strong>Beneficio directo:</strong> ${esc(step.beneficio)}</div>
    `;
  }

  function renderAstComparison() {
    const cont = $("guide-ast-compare-svg");
    const sum = $("guide-ast-summary");
    const badge = $("ast-origin-badge");
    if (!cont || !sum) return;

    const src = getActiveSource();
    const c = state.astData || src.comparativa_ast_efectiva || {
      prompt_tokens_baseline: 8285,
      prompt_tokens_arbol: 4444,
      ahorro_tokens_pct: 46.4,
      latencia_baseline_ms: 126260,
      latencia_arbol_ms: 79850,
      calidad_baseline_pct: 82,
      calidad_arbol_pct: 94,
      origen: "referencia_adr0015",
    };

    if (badge) {
      const labels = {
        medido_equipo: "Medido en tu equipo",
        demo_en_vivo: "Demo en vivo (llama-server)",
        simulacion_ast_offline: "Simulación AST local",
        referencia_adr0015: "Referencia ADR 0015",
      };
      badge.textContent = labels[c.origen] || "Comparativa AST";
    }

    const tokB = Number(c.prompt_tokens_baseline || 0);
    const tokA = Number(c.prompt_tokens_arbol || 0);
    const latB = Number(c.latencia_baseline_ms || 0) / 1000.0;
    const latA = Number(c.latencia_arbol_ms || 0) / 1000.0;
    const calB = Number(c.calidad_baseline_pct || 0);
    const calA = Number(c.calidad_arbol_pct || 0);

    const rows = [
      { label: "Tokens leídos (menos es mejor)", a: tokB, b: tokA, unit: "tok", max: Math.max(tokB, tokA, 1) },
      { label: "Tiempo total (menos es mejor)", a: latB, b: latA, unit: "s", max: Math.max(latB, latA, 1) },
      { label: "Precisión acierto (más es mejor)", a: calB, b: calA, unit: "%", max: 100 },
    ].filter((r) => r.a > 0 || r.b > 0);

    const w = 520;
    const h = 44 + rows.length * 62;
    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
    svg += `
      <g font-size="11" fill="#9aa5be">
        <rect x="14" y="8" width="12" height="10" rx="2" fill="#64748b"/>
        <text x="32" y="17">Sin AST (archivo completo)</text>
        <rect x="200" y="8" width="12" height="10" rx="2" fill="#10b981"/>
        <text x="218" y="17">Con GuarIdA (AST + KV)</text>
      </g>
    `;
    rows.forEach((r, idx) => {
      const y0 = 36 + idx * 62;
      const bwMax = 300;
      const wA = Math.max(6, (r.a / r.max) * bwMax);
      const wB = Math.max(6, (r.b / r.max) * bwMax);
      svg += `
        <text x="14" y="${y0 + 12}" fill="#eef2ff" font-size="11.5" font-weight="600">${esc(r.label)}</text>
        <rect x="14" y="${y0 + 18}" width="${wA.toFixed(1)}" height="12" rx="4" fill="#64748b"/>
        <text x="${(20 + wA).toFixed(1)}" y="${y0 + 28}" fill="#cbd5e1" font-size="10.5">${r.a.toFixed(r.unit === "s" ? 1 : 0)} ${r.unit}</text>
        <rect x="14" y="${y0 + 34}" width="${wB.toFixed(1)}" height="12" rx="4" fill="#10b981"/>
        <text x="${(20 + wB).toFixed(1)}" y="${y0 + 44}" fill="#6ee7b7" font-size="10.5" font-weight="700">${r.b.toFixed(r.unit === "s" ? 1 : 0)} ${r.unit}</text>
      `;
    });
    svg += `</svg>`;
    cont.innerHTML = svg;

    const ahorro = Number(c.ahorro_tokens_pct || 0);
    const nodoTxt = c.nodo_recuperado ? ` · Nodo elegido: <code>${esc(c.nodo_recuperado)}</code>` : "";
    sum.innerHTML = `
      <span class="pill pill-active">Ahorro de contexto: <strong>-${ahorro.toFixed(1)}%</strong></span>
      <span class="muted-text">Precisión AST: <strong>${calA.toFixed(0)}%</strong> vs ${calB.toFixed(0)}% sin AST${nodoTxt}</span>
    `;
  }

  function renderScoringGuide() {
    const box = $("guide-scoring-breakdown");
    if (!box) return;
    const src = getActiveSource();
    const okList = (src.configs || []).filter((c) => c.estado === "ok");
    const sample = okList.find((c) => c.es_ganadora_sesion) || okList[0] || DEMO_ADR0016.configs[4];
    const d = sample.desglose_score || {};
    const pd = sample.precision_desglose || {};

    const dims = [
      { label: "Escritura sostenida (TG)", val: `${sample.tg_mediana.toFixed(1)} tok/s`, sub: `Aporte al score: +${(d.tg_aporte ?? 0).toFixed(2)}`, pct: Math.min(100, (sample.tg_mediana / 25) * 100), color: "fill-cyan" },
      { label: "Lectura de contexto (PP)", val: `${sample.pp_mediana.toFixed(1)} tok/s`, sub: `Aporte al score: +${(d.pp_aporte ?? 0).toFixed(2)}`, pct: Math.min(100, (sample.pp_mediana / 100) * 100), color: "fill-indigo" },
      { label: "Rapidez primer token (TTFT)", val: `${(sample.ttft_ms / 1000).toFixed(2)} s`, sub: `Aporte al score: +${(d.ttft_aporte ?? 0).toFixed(2)}`, pct: sample.ttft_ms > 0 ? Math.min(100, (3000 / Math.max(400, sample.ttft_ms)) * 60) : 50, color: "fill-violet" },
      { label: "Precisión verificada", val: `${sample.precision_pct.toFixed(1)}%`, sub: `JSON ${pd.json_pct ?? "--"}% · Código AST ${pd.codigo_pct ?? "--"}% · Factual ${pd.factual_pct ?? "--"}%`, pct: Math.min(100, sample.precision_pct), color: "fill-emerald" },
    ];

    box.innerHTML = `
      <div class="muted-text" style="margin-bottom:10px">
        Ejemplo con <strong>${esc(sample.modelo_nombre)}</strong> (<code>${esc(sample.etapa)}</code> · Score <strong>${sample.score.toFixed(2)}</strong>):
      </div>
      <div class="meter-group">
        ${dims.map((m) => `
          <div class="meter-row">
            <span>${esc(m.label)} <small class="muted-text">(${esc(m.sub)})</small></span>
            <strong>${esc(m.val)}</strong>
          </div>
          <div class="meter-bar"><div class="meter-fill ${m.color}" style="width:${m.pct.toFixed(0)}%"></div></div>
        `).join("")}
      </div>
    `;
  }

  function populateFilterOptions() {
    const src = getActiveSource();
    const f = src.filtros_disponibles || {};

    const fillSelect = (id, items, labelAll, fmt) => {
      const sel = $(id);
      if (!sel) return;
      const prev = sel.value;
      const opts = [`<option value="all">${esc(labelAll)}</option>`];
      (items || []).forEach((it) => {
        const val = typeof it === "object" ? it.id : String(it);
        const lbl = fmt ? fmt(it) : val;
        opts.push(`<option value="${esc(val)}">${esc(lbl)}</option>`);
      });
      sel.innerHTML = opts.join("");
      if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
    };

    fillSelect("flt-model", f.modelos || [], "Todos los modelos");
    fillSelect("flt-session", f.sesiones || [], "Todas las sesiones", (s) => `${s.id.slice(0, 8)} · ${String(s.modelo_id).split(/[\\/]/).pop()} (${s.objetivo})`);
    fillSelect("flt-stage", f.etapas || [], "Todas las etapas");
    fillSelect("flt-kv", f.kv_etiquetas || [], "Todos los KV");
    fillSelect("flt-spec", f.spec_tipos || [], "Todos");
    fillSelect("flt-ctx", f.ctx_valores || [], "Todos", (v) => `${v} tokens`);
  }

  function getFilteredConfigs() {
    const src = getActiveSource();
    const flt = state.filters;
    let rows = (src.configs || []).filter((c) => {
      if (!flt.showFailed && c.estado !== "ok") return false;
      if (flt.model !== "all" && c.modelo_id !== flt.model) return false;
      if (flt.session !== "all" && c.sesion_id !== flt.session) return false;
      if (flt.stage !== "all" && c.etapa !== flt.stage) return false;
      if (flt.kv !== "all" && c.args.kv_etiqueta !== flt.kv) return false;
      if (flt.spec !== "all" && c.args.spec_type !== flt.spec) return false;
      if (flt.ctx !== "all" && String(c.args.ctx_size) !== String(flt.ctx)) return false;
      if (c.estado === "ok" && c.precision_pct < flt.precMin) return false;
      return true;
    });

    const sorters = {
      score_desc: (a, b) => b.score - a.score,
      precision_desc: (a, b) => b.precision_pct - a.precision_pct || b.score - a.score,
      tg_desc: (a, b) => b.tg_mediana - a.tg_mediana,
      pp_desc: (a, b) => b.pp_mediana - a.pp_mediana,
      ttft_asc: (a, b) => (a.ttft_ms || 9e9) - (b.ttft_ms || 9e9),
      mem_asc: (a, b) => (a.mem_gb || 9e9) - (b.mem_gb || 9e9),
    };
    rows.sort(sorters[flt.sort] || sorters.score_desc);
    return rows;
  }

  function renderKpis(rows) {
    const box = $("analytics-kpis");
    if (!box) return;
    const okRows = rows.filter((r) => r.estado === "ok");
    const bestScore = okRows.length ? Math.max(...okRows.map((r) => r.score)) : 0;
    const avgPrec = okRows.length ? okRows.reduce((s, r) => s + r.precision_pct, 0) / okRows.length : 0;
    const maxPrec = okRows.length ? Math.max(...okRows.map((r) => r.precision_pct)) : 0;
    const bestTg = okRows.length ? Math.max(...okRows.map((r) => r.tg_mediana)) : 0;
    const bestPp = okRows.length ? Math.max(...okRows.map((r) => r.pp_mediana)) : 0;
    const ttfts = okRows.map((r) => r.ttft_ms).filter((v) => v > 0);
    const minTtft = ttfts.length ? Math.min(...ttfts) : 0;

    const cards = [
      { lbl: "Mejor Score", val: bestScore.toFixed(2), sub: `${okRows.length} configs estables` },
      { lbl: "Precisión Máx / Media", val: `${maxPrec.toFixed(1)}%`, sub: `Media: ${avgPrec.toFixed(1)}%` },
      { lbl: "Escritura Máx (TG)", val: `${bestTg.toFixed(1)} t/s`, sub: `~${(bestTg * 0.75).toFixed(1)} palabras/s` },
      { lbl: "Lectura Máx (PP)", val: `${bestPp.toFixed(1)} t/s`, sub: "Velocidad al leer contexto" },
      { lbl: "Menor Espera (TTFT)", val: minTtft > 0 ? `${(minTtft / 1000).toFixed(2)} s` : "--", sub: "Hasta el 1er token" },
      { lbl: "Pruebas Filtradas", val: `${rows.length}`, sub: `${rows.length - okRows.length} descartadas` },
    ];
    box.innerHTML = cards.map((c) => `
      <div class="kpi-card">
        <div class="kpi-lbl">${esc(c.lbl)}</div>
        <div class="kpi-val">${esc(c.val)}</div>
        <div class="kpi-sub">${esc(c.sub)}</div>
      </div>
    `).join("");
  }

  function renderScatterChart(rows) {
    const cont = $("chart-pareto-svg");
    if (!cont) return;
    const ok = rows.filter((r) => r.estado === "ok");
    if (!ok.length) {
      cont.innerHTML = `<div class="chart-empty">No hay configuraciones estables para este filtro.</div>`;
      return;
    }

    const modes = {
      prec_tg: { xKey: "precision_pct", yKey: "tg_mediana", xLbl: "Precisión (%)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_prec" },
      mem_tg: { xKey: "mem_gb", yKey: "tg_mediana", xLbl: "Memoria Pico (GB)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_mem" },
      ttft_prec: { xKey: "ttft_ms", yKey: "precision_pct", xLbl: "Espera TTFT (ms)", yLbl: "Precisión (%)", paretoKey: "es_pareto_vel_prec" },
      pp_tg: { xKey: "pp_mediana", yKey: "tg_mediana", xLbl: "Lectura PP (tok/s)", yLbl: "Escritura TG (tok/s)", paretoKey: "es_pareto_vel_prec" },
    };
    const m = modes[state.scatterMode] || modes.prec_tg;

    const w = 520, h = 250, pl = 54, pr = 22, pt = 18, pb = 40;
    const cw = w - pl - pr, ch = h - pt - pb;
    const xs = ok.map((r) => Number(r[m.xKey] || 0));
    const ys = ok.map((r) => Number(r[m.yKey] || 0));
    const minX = Math.min(...xs) * 0.94;
    const maxX = Math.max(...xs, minX + 1) * 1.04;
    const minY = Math.min(...ys) * 0.85;
    const maxY = Math.max(...ys, minY + 1) * 1.08;

    const sx = (v) => pl + ((v - minX) / Math.max(0.001, maxX - minX)) * cw;
    const sy = (v) => pt + ch - ((v - minY) / Math.max(0.001, maxY - minY)) * ch;

    const modelosUnicos = [...new Set(ok.map((r) => r.modelo_nombre))];
    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
    for (let i = 0; i <= 4; i++) {
      const gy = pt + (ch * i) / 4;
      const valY = maxY - ((maxY - minY) * i) / 4;
      svg += `<line x1="${pl}" y1="${gy.toFixed(1)}" x2="${w - pr}" y2="${gy.toFixed(1)}" stroke="rgba(255,255,255,0.07)"/>`;
      svg += `<text x="${pl - 8}" y="${gy + 4}" text-anchor="end" fill="#68738c" font-size="10">${valY.toFixed(1)}</text>`;
    }
    svg += `<line x1="${pl}" y1="${pt + ch}" x2="${w - pr}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
    svg += `<line x1="${pl}" y1="${pt}" x2="${pl}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
    svg += `<text x="${pl + cw / 2}" y="${h - 8}" text-anchor="middle" fill="#9aa5be" font-size="11">${esc(m.xLbl)}</text>`;
    svg += `<text x="14" y="${pt + ch / 2}" text-anchor="middle" fill="#9aa5be" font-size="11" transform="rotate(-90 14 ${pt + ch / 2})">${esc(m.yLbl)}</text>`;

    ok.forEach((r) => {
      const cx = sx(Number(r[m.xKey] || 0));
      const cy = sy(Number(r[m.yKey] || 0));
      const color = PALETTE[modelosUnicos.indexOf(r.modelo_nombre) % PALETTE.length];
      const pareto = Boolean(r[m.paretoKey]);
      const sel = state.activeConfigId === r.config_id;
      const tip = `<strong>${esc(r.modelo_nombre)}</strong><br/>${esc(r.etapa)} · KV ${esc(r.args.kv_etiqueta)}<br/>Precisión: <b>${r.precision_pct.toFixed(1)}%</b> · TG: <b>${r.tg_mediana.toFixed(1)} t/s</b><br/>PP: ${r.pp_mediana.toFixed(1)} t/s · Mem: ${r.mem_gb.toFixed(2)} GB · Score: <b>${r.score.toFixed(2)}</b>`;
      svg += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${sel ? 8 : (pareto ? 7 : 5.5)}" fill="${color}" fill-opacity="0.88" stroke="${pareto ? "#fbbf24" : "#090b10"}" stroke-width="${pareto ? 2.2 : 1.2}" data-cfg-id="${esc(r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer"/>`;
    });
    svg += `</svg>`;
    cont.innerHTML = svg;
    wireTooltipTriggers(cont);
    cont.querySelectorAll("[data-cfg-id]").forEach((el) => {
      el.addEventListener("click", () => selectConfigForExplain(el.getAttribute("data-cfg-id")));
    });
  }

  function renderBarsChart(rows) {
    const cont = $("chart-bars-svg");
    if (!cont) return;
    const ok = rows.filter((r) => r.estado === "ok").slice(0, 8);
    if (!ok.length) {
      cont.innerHTML = `<div class="chart-empty">No hay configuraciones estables para comparar.</div>`;
      return;
    }

    const metric = state.barMetric;
    const maxVal = Math.max(...ok.map((r) => Number(r[metric] || 0)), 1);
    const w = 520, rowH = 29, h = 24 + ok.length * rowH;
    const lx = 158, bwMax = 285;
    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
    ok.forEach((r, idx) => {
      const y = 12 + idx * rowH;
      const val = Number(r[metric] || 0);
      const bw = Math.max(4, (val / maxVal) * bwMax);
      const color = r.es_ganadora_sesion ? "#10b981" : PALETTE[idx % PALETTE.length];
      const lbl = `${r.modelo_nombre.slice(0, 12)} · ${r.etapa.replace("etapa_", "E")}`;
      const tip = `<strong>${esc(r.modelo_nombre)}</strong> (${esc(r.etapa)})<br/>Score: <b>${r.score.toFixed(2)}</b> · Precisión: <b>${r.precision_pct.toFixed(1)}%</b><br/>TG: ${r.tg_mediana.toFixed(1)} · PP: ${r.pp_mediana.toFixed(1)} · TTFT: ${r.ttft_ms.toFixed(0)} ms`;
      svg += `
        <g data-cfg-id="${esc(r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer">
          <text x="${lx - 8}" y="${y + 15}" text-anchor="end" fill="#eef2ff" font-size="10.5">${esc(lbl)}</text>
          <rect x="${lx}" y="${y + 3}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${color}" fill-opacity="0.9"/>
          <text x="${(lx + bw + 6).toFixed(1)}" y="${y + 15}" fill="#cbd5e1" font-size="10.5" font-weight="600">${val.toFixed(metric === "ttft_ms" ? 0 : 1)}</text>
        </g>
      `;
    });
    svg += `</svg>`;
    cont.innerHTML = svg;
    wireTooltipTriggers(cont);
    cont.querySelectorAll("[data-cfg-id]").forEach((el) => {
      el.addEventListener("click", () => selectConfigForExplain(el.getAttribute("data-cfg-id")));
    });
  }

  function renderEvolutionChart(rows) {
    const cont = $("chart-evolution-svg");
    if (!cont) return;
    const ok = rows.filter((r) => r.estado === "ok");
    if (!ok.length) {
      cont.innerHTML = `<div class="chart-empty">Sin datos de evolución disponibles.</div>`;
      return;
    }

    const stagesOrder = ["etapa_0_baseline", "etapa_0_universal", "etapa_1_ngl", "etapa_2_threads", "etapa_3_batch", "etapa_3_poll", "etapa_4_kv_fa", "etapa_5_spec", "etapa_5_cache_ram", "etapa_5_reasoning", "etapa_6_ctx"];
    const ordered = [...ok].sort((a, b) => {
      const ia = stagesOrder.indexOf(a.etapa);
      const ib = stagesOrder.indexOf(b.etapa);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    }).slice(0, 12);

    const metric = state.lineMetric;
    const vals = ordered.map((r) => Number(r[metric] || 0));
    const maxV = Math.max(...vals, 1) * 1.1;
    const minV = Math.min(...vals, 0) * 0.9;

    const w = 520, h = 230, pl = 48, pr = 22, pt = 20, pb = 42;
    const cw = w - pl - pr, ch = h - pt - pb;
    const pts = ordered.map((r, i) => {
      const x = pl + (ordered.length === 1 ? cw / 2 : (i / (ordered.length - 1)) * cw);
      const y = pt + ch - ((Number(r[metric] || 0) - minV) / Math.max(0.001, maxV - minV)) * ch;
      return { x, y, r };
    });

    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
    svg += `<line x1="${pl}" y1="${pt + ch}" x2="${w - pr}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
    svg += `<line x1="${pl}" y1="${pt}" x2="${pl}" y2="${pt + ch}" stroke="rgba(255,255,255,0.2)"/>`;
    if (pts.length >= 2) {
      const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
      svg += `<path d="${dPath}" fill="none" stroke="#38bdf8" stroke-width="2.4"/>`;
    }
    pts.forEach((p, idx) => {
      const lbl = p.r.etapa.replace("etapa_", "E").slice(0, 8);
      const tip = `<strong>${esc(p.r.etapa)}</strong><br/>${esc(metric)}: <b>${Number(p.r[metric] || 0).toFixed(2)}</b><br/>Precisión: ${p.r.precision_pct.toFixed(1)}% · TG: ${p.r.tg_mediana.toFixed(1)} t/s`;
      svg += `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="5" fill="${p.r.es_ganadora_sesion ? "#10b981" : "#38bdf8"}" stroke="#090b10" stroke-width="1.5" data-cfg-id="${esc(p.r.config_id)}" data-tip="${esc(tip)}" style="cursor:pointer"/>`;
      if (ordered.length <= 8 || idx % 2 === 0) {
        svg += `<text x="${p.x.toFixed(1)}" y="${pt + ch + 16}" text-anchor="middle" fill="#9aa5be" font-size="9.5">${esc(lbl)}</text>`;
      }
    });
    svg += `</svg>`;
    cont.innerHTML = svg;
    wireTooltipTriggers(cont);
    cont.querySelectorAll("[data-cfg-id]").forEach((el) => {
      el.addEventListener("click", () => selectConfigForExplain(el.getAttribute("data-cfg-id")));
    });
  }

  function renderRadarChart(rows) {
    const cont = $("chart-radar-svg");
    const deltasWrap = $("radar-deltas-wrap");
    const badge = $("radar-count-badge");
    if (!cont || !deltasWrap) return;

    const ok = rows.filter((r) => r.estado === "ok");
    let chosen = ok.filter((r) => state.selectedIds.includes(r.config_id));
    if (chosen.length < 2 && ok.length >= 2) {
      chosen = [ok[0], ok[ok.length - 1]];
      state.selectedIds = chosen.map((c) => c.config_id);
    }
    if (badge) badge.textContent = `${chosen.length} selec.`;

    if (chosen.length < 2) {
      cont.innerHTML = `<div class="chart-empty">Se necesitan al menos 2 configuraciones estables para el radar comparativo.</div>`;
      deltasWrap.innerHTML = "";
      return;
    }

    const maxTg = Math.max(...chosen.map((c) => c.tg_mediana), 1);
    const maxPp = Math.max(...chosen.map((c) => c.pp_mediana), 1);
    const maxCtx = Math.max(...chosen.map((c) => c.args.ctx_size || 2048), 2048);
    const minTtft = Math.min(...chosen.map((c) => c.ttft_ms || 3000).filter((v) => v > 0), 3000);
    const minMem = Math.min(...chosen.map((c) => c.mem_gb || 2).filter((v) => v > 0), 2);

    const axes = [
      { name: "Precisión", norm: (c) => c.precision_pct / 100 },
      { name: "TG (Escritura)", norm: (c) => c.tg_mediana / maxTg },
      { name: "PP (Lectura)", norm: (c) => c.pp_mediana / maxPp },
      { name: "Rapidez TTFT", norm: (c) => (c.ttft_ms > 0 ? Math.min(1, minTtft / c.ttft_ms) : 0.4) },
      { name: "Ahorro Mem", norm: (c) => (c.mem_gb > 0 ? Math.min(1, minMem / c.mem_gb) : 0.5) },
      { name: "Contexto", norm: (c) => (c.args.ctx_size || 2048) / maxCtx },
    ];

    const w = 440, h = 230, cx = 155, cy = 115, rMax = 82;
    let svg = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">`;
    [0.33, 0.66, 1.0].forEach((lvl) => {
      const ring = axes.map((_, i) => {
        const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
        return `${(cx + rMax * lvl * Math.cos(ang)).toFixed(1)},${(cy + rMax * lvl * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      svg += `<polygon points="${ring}" fill="none" stroke="rgba(255,255,255,0.1)"/>`;
    });

    axes.forEach((ax, i) => {
      const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
      const x2 = cx + rMax * Math.cos(ang);
      const y2 = cy + rMax * Math.sin(ang);
      const lx = cx + (rMax + 20) * Math.cos(ang);
      const ly = cy + (rMax + 16) * Math.sin(ang);
      svg += `<line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(255,255,255,0.14)"/>`;
      svg += `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle" fill="#9aa5be" font-size="10">${esc(ax.name)}</text>`;
    });

    chosen.slice(0, 4).forEach((c, idx) => {
      const color = PALETTE[idx % PALETTE.length];
      const poly = axes.map((ax, i) => {
        const ang = -Math.PI / 2 + (2 * Math.PI * i) / axes.length;
        const val = Math.max(0.08, Math.min(1.0, ax.norm(c)));
        return `${(cx + rMax * val * Math.cos(ang)).toFixed(1)},${(cy + rMax * val * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      svg += `<polygon points="${poly}" fill="${color}" fill-opacity="0.18" stroke="${color}" stroke-width="2"/>`;
      svg += `<rect x="288" y="${26 + idx * 24}" width="10" height="10" rx="2" fill="${color}"/>`;
      svg += `<text x="304" y="${35 + idx * 24}" fill="#eef2ff" font-size="10">${esc(c.modelo_nombre.slice(0, 14))} (${esc(c.etapa.replace("etapa_", "E"))})</text>`;
    });
    svg += `</svg>`;
    cont.innerHTML = svg;

    const base = chosen[0];
    const cmp = chosen[1];
    const deltaPct = (a, b) => (a > 0 ? `${(((b - a) / a) * 100 >= 0 ? "+" : "")}${(((b - a) / a) * 100).toFixed(1)}%` : "--");
    deltasWrap.innerHTML = `
      <div class="delta-strip">
        <span><strong>${esc(base.etapa)}</strong> vs <strong>${esc(cmp.etapa)}</strong>:</span>
        <span>Precisión: <b>${(cmp.precision_pct - base.precision_pct >= 0 ? "+" : "")}${(cmp.precision_pct - base.precision_pct).toFixed(1)} pts</b></span>
        <span>TG: <b>${deltaPct(base.tg_mediana, cmp.tg_mediana)}</b></span>
        <span>PP: <b>${deltaPct(base.pp_mediana, cmp.pp_mediana)}</b></span>
        <span>TTFT: <b>${deltaPct(base.ttft_ms, cmp.ttft_ms)}</b></span>
      </div>
    `;
  }

  function precisionBadgeClass(p) {
    if (p >= 90) return "prec-high";
    if (p >= 70) return "prec-mid";
    return "prec-low";
  }

  function selectConfigForExplain(cfgId) {
    state.activeConfigId = cfgId;
    const src = getActiveSource();
    const row = (src.configs || []).find((c) => c.config_id === cfgId);
    const panel = $("analytics-selected-explain");
    if (!panel || !row) return;

    const d = row.desglose_score || {};
    const pd = row.precision_desglose || {};
    panel.classList.remove("hidden");
    panel.innerHTML = `
      <div class="card-header row-between">
        <div>
          <h3>Detalle y Explicación: ${esc(row.modelo_nombre)} (${esc(row.etapa)})</h3>
          <p class="muted-text">Sesión ${esc(row.sesion_id)} · Objetivo: ${esc(row.objetivo)} · Estado: ${esc(row.estado)}</p>
        </div>
        <button id="btn-close-selected-explain" class="btn btn-ghost btn-xs" type="button">Cerrar</button>
      </div>
      <div class="explain-grid">
        <div>
          <strong>Parámetros clave:</strong>
          <p class="muted-text">GPU layers: ${row.args.n_gpu_layers} · Ctx: ${row.args.ctx_size} · Batch: ${row.args.batch_size}/${row.args.ubatch_size} · KV: ${esc(row.args.kv_etiqueta)} · FA: ${row.args.flash_attn ? "ON" : "OFF"} · Spec: ${esc(row.args.spec_type)} · Poll: ${row.args.poll ?? "def"}</p>
        </div>
        <div>
          <strong>Desglose de Precisión (${row.precision_pct.toFixed(1)}%):</strong>
          <p class="muted-text">JSON: ${pd.json_pct ?? "--"}% · Código AST: ${pd.codigo_pct ?? "--"}% · Factual: ${pd.factual_pct ?? "--"}% · AST RAG: ${pd.ast_pct ?? "--"}%</p>
        </div>
        <div>
          <strong>Contribución al Score (${row.score.toFixed(2)}):</strong>
          <p class="muted-text">TG (+${(d.tg_aporte ?? 0).toFixed(2)}) · PP (+${(d.pp_aporte ?? 0).toFixed(2)}) · TTFT (+${(d.ttft_aporte ?? 0).toFixed(2)}) · Calidad x${(d.factor_calidad ?? 1).toFixed(2)}</p>
        </div>
      </div>
    `;
    $("btn-close-selected-explain")?.addEventListener("click", () => {
      panel.classList.add("hidden");
      state.activeConfigId = null;
    });
  }

  function renderTable(rows) {
    const tbody = $("analytics-tbody");
    const cnt = $("analytics-table-count");
    if (cnt) cnt.textContent = String(rows.length);
    if (!tbody) return;

    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="12" class="muted-text">No hay filas que coincidan con los filtros actuales.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows.map((r) => {
      const checked = state.selectedIds.includes(r.config_id) ? "checked" : "";
      const params = `ngl=${r.args.n_gpu_layers} · ctx=${r.args.ctx_size} · KV=${r.args.kv_etiqueta} · ${r.args.spec_type}`;
      const badgeCls = precisionBadgeClass(r.precision_pct);
      return `
        <tr class="${r.es_ganadora_sesion ? "row-winner" : ""}">
          <td><input type="checkbox" class="chk-radar-row" data-cfg-id="${esc(r.config_id)}" ${checked} ${r.estado !== "ok" ? "disabled" : ""}/></td>
          <td><strong>${esc(r.modelo_nombre)}</strong></td>
          <td>${esc(r.etapa)} <span class="badge ${r.estado === "ok" ? "badge-cyan" : "badge-muted"}">${esc(r.estado)}</span></td>
          <td><small class="muted-text">${esc(params)}</small></td>
          <td><span class="prec-pill ${badgeCls}">${r.precision_pct.toFixed(1)}%</span></td>
          <td><strong>${r.tg_mediana.toFixed(1)}</strong></td>
          <td>${r.pp_mediana.toFixed(1)}</td>
          <td>${r.ttft_ms > 0 ? `${r.ttft_ms.toFixed(0)} ms` : "--"}</td>
          <td>${r.tokens_prompt}/${r.tokens_generados}</td>
          <td>${r.mem_gb.toFixed(2)} GB</td>
          <td><strong>${r.score.toFixed(2)}</strong></td>
          <td><button class="btn btn-ghost btn-xs btn-explain-row" data-cfg-id="${esc(r.config_id)}" type="button">Explicar</button></td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll(".chk-radar-row").forEach((chk) => {
      chk.addEventListener("change", () => {
        const id = chk.getAttribute("data-cfg-id");
        if (chk.checked) {
          if (!state.selectedIds.includes(id)) {
            if (state.selectedIds.length >= 4) state.selectedIds.shift();
            state.selectedIds.push(id);
          }
        } else {
          state.selectedIds = state.selectedIds.filter((x) => x !== id);
        }
        renderRadarChart(getFilteredConfigs());
      });
    });

    tbody.querySelectorAll(".btn-explain-row").forEach((btn) => {
      btn.addEventListener("click", () => selectConfigForExplain(btn.getAttribute("data-cfg-id")));
    });
  }

  function renderAll() {
    const src = getActiveSource();
    const sinDatos = !state.demoMode && (!src.configs || src.configs.length === 0);
    $("analytics-empty-banner")?.classList.toggle("hidden", !sinDatos);
    $("analytics-demo-banner")?.classList.toggle("hidden", !state.demoMode);

    renderGuidePipeline();
    renderAstComparison();
    renderScoringGuide();
    populateFilterOptions();

    const rows = getFilteredConfigs();
    renderKpis(rows);
    renderScatterChart(rows);
    renderBarsChart(rows);
    renderEvolutionChart(rows);
    renderRadarChart(rows);
    renderTable(rows);
  }

  function switchSubtab(subtab) {
    state.subtab = subtab;
    $("analytics-subtabs")?.querySelectorAll(".filter-btn").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-subtab") === subtab);
    });
    $("analytics-pane-guide")?.classList.toggle("active", subtab === "guide");
    $("analytics-pane-compare")?.classList.toggle("active", subtab === "compare");
  }

  async function load(subtabOverride = null) {
    if (subtabOverride) switchSubtab(subtabOverride);
    if (!deps.api) return;
    try {
      state.rawOverview = await deps.api("/api/analytics/overview");
      renderAll();
    } catch (err) {
      deps.showToast(err.message || "Error cargando analítica", "err");
    }
  }

  function wireEvents() {
    $("analytics-subtabs")?.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchSubtab(btn.getAttribute("data-subtab")));
    });

    $("btn-analytics-refresh")?.addEventListener("click", () => load());
    $("btn-analytics-export-html")?.addEventListener("click", () => {
      const sid = state.filters.session !== "all" ? `?sesion_id=${encodeURIComponent(state.filters.session)}` : "";
      window.open(`/api/analytics/report${sid}`, "_blank", "noopener");
    });

    $("btn-run-demo-ast")?.addEventListener("click", async () => {
      if (!deps.api) return;
      const btn = $("btn-run-demo-ast");
      btn.disabled = true;
      try {
        state.astData = await deps.api("/api/analytics/demo-ast", { method: "POST", body: "{}" });
        renderAstComparison();
        deps.showToast("Comparación AST ejecutada", "ok");
      } catch (err) {
        deps.showToast(err.message || "Error en demo AST", "err");
      } finally {
        btn.disabled = false;
      }
    });

    $("btn-go-tune-models")?.addEventListener("click", () => deps.switchWorkspaceTab("catalog"));
    $("btn-load-demo-data")?.addEventListener("click", () => {
      state.demoMode = true;
      state.selectedIds = [];
      renderAll();
    });
    $("btn-exit-demo-data")?.addEventListener("click", () => {
      state.demoMode = false;
      state.selectedIds = [];
      renderAll();
    });

    const bindFilter = (id, key, isNum = false) => {
      $(id)?.addEventListener("change", (ev) => {
        state.filters[key] = isNum ? Number(ev.target.value) : ev.target.value;
        renderAll();
      });
    };
    bindFilter("flt-model", "model");
    bindFilter("flt-session", "session");
    bindFilter("flt-stage", "stage");
    bindFilter("flt-kv", "kv");
    bindFilter("flt-spec", "spec");
    bindFilter("flt-ctx", "ctx");
    bindFilter("flt-sort", "sort");

    $("flt-prec-min")?.addEventListener("input", (ev) => {
      const val = Number(ev.target.value || 0);
      state.filters.precMin = val;
      if ($("flt-prec-val")) $("flt-prec-val").textContent = `${val}%`;
      renderAll();
    });

    $("flt-show-failed")?.addEventListener("change", (ev) => {
      state.filters.showFailed = Boolean(ev.target.checked);
      renderAll();
    });

    $("btn-flt-reset")?.addEventListener("click", () => {
      state.filters = { model: "all", session: "all", stage: "all", kv: "all", spec: "all", ctx: "all", precMin: 0, sort: "score_desc", showFailed: false };
      if ($("flt-prec-min")) $("flt-prec-min").value = "0";
      if ($("flt-prec-val")) $("flt-prec-val").textContent = "0%";
      if ($("flt-show-failed")) $("flt-show-failed").checked = false;
      if ($("flt-sort")) $("flt-sort").value = "score_desc";
      renderAll();
    });

    $("chart-scatter-mode")?.addEventListener("change", (ev) => {
      state.scatterMode = ev.target.value;
      renderScatterChart(getFilteredConfigs());
    });
    $("chart-bar-metric")?.addEventListener("change", (ev) => {
      state.barMetric = ev.target.value;
      renderBarsChart(getFilteredConfigs());
    });
    $("chart-line-metric")?.addEventListener("change", (ev) => {
      state.lineMetric = ev.target.value;
      renderEvolutionChart(getFilteredConfigs());
    });
  }

  function init(injectedDeps) {
    deps = { ...deps, ...(injectedDeps || {}) };
    wireEvents();
    renderAll();
  }

  window.GuaridaAnalytics = { init, load, switchSubtab };
})();
