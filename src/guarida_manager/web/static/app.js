/* SPDX-FileCopyrightText: GuarIdA Contributors */
/* SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only */

(() => {
  "use strict";

  try {
    const savedTheme = localStorage.getItem("guarida_theme") || "light";
    document.documentElement.setAttribute("data-theme", savedTheme === "dark" ? "dark" : "light");
  } catch (_) {}

  const state = {
    status: null,
    models: [],
    tools: [],
    projects: [],
    sessions: [],
    memory: [],
    book: null,
    currentPhase: 5,
    lastConfigPhase: 1,
    theme: (() => {
      try {
        return localStorage.getItem("guarida_theme") === "dark" ? "dark" : "light";
      } catch (_) {
        return "light";
      }
    })(),
    locale: null,
    fineTuning: null,
    recommendations: null,
    selectedRecModels: new Set(),
    downloadJobs: {},
    downloadSummary: null,
    dlPollTimer: null,
    calibrationJobs: {},
    calPollTimer: null,
    calGuideOpen: false,
    calHistoryOpen: false,
    calHistoryRunOpen: new Set(),
    embWinners: null,
    autoAdvancePhase3: false,
    activeProjectId: null,
    activeSessionId: null,
    projectFilesByProject: {},
    ragMode: (() => {
      try {
        const v = localStorage.getItem("guarida_rag_mode");
        return v === "complementario" || v === "general" ? v : "exclusivo";
      } catch (_) {
        return "exclusivo";
      }
    })(),
    startedEmptyNotebook: false,
    feedbackScreenshots: [],
    downloadsModelFilter: "all",
    sending: false,
    astData: { nodos_ast: [], relaciones_ast: [], expansion: [] },
  };

  const I18N = {
    es: {
      p1_title: "Detección real de tu hardware",
      p1_sub: "GuarIdA analiza tu procesador, memoria RAM, gráfica (VRAM/GTT) y disco disponible para adaptar toda la IA a tu equipo real.",
      btn_redetect: "Redetectar hardware",
      locale_title: "Idioma y Normativa IA",
      locale_sub: "Cambia el idioma de la interfaz y de las respuestas del modelo, prioriza modelos compatibles y fija el marco legal aplicable.",
      locale_lang_lbl: "Idioma de trabajo",
      locale_reg_lbl: "Normativa legal de cumplimiento",
    },
    en: {
      p1_title: "Real Hardware Detection",
      p1_sub: "GuarIdA inspects your CPU, RAM, GPU (VRAM/GTT) and free disk to adapt local AI to your actual hardware.",
      btn_redetect: "Redetect hardware",
      locale_title: "Language & AI Regulation",
      locale_sub: "Changes interface & model reply language, prioritizes compatible models, and sets the legal compliance region.",
      locale_lang_lbl: "Working language",
      locale_reg_lbl: "Compliance regulation",
    },
    fr: {
      p1_title: "Détection réelle du matériel",
      p1_sub: "GuarIdA analyse votre processeur, RAM, GPU (VRAM/GTT) et disque pour adapter l'IA locale.",
      btn_redetect: "Redétecter le matériel",
      locale_title: "Langue et Réglementation IA",
      locale_sub: "Change la langue de l'interface et des réponses, et définit le cadre légal applicable.",
      locale_lang_lbl: "Langue de travail",
      locale_reg_lbl: "Réglementation applicable",
    },
    de: {
      p1_title: "Echte Hardware-Erkennung",
      p1_sub: "GuarIdA analysiert CPU, RAM, GPU (VRAM/GTT) und Speicherplatz für lokale KI.",
      btn_redetect: "Hardware neu erkennen",
      locale_title: "Sprache & KI-Regulierung",
      locale_sub: "Ändert Oberflächen- und Modellsprache sowie den geltenden Rechtsrahmen.",
      locale_lang_lbl: "Arbeitssprache",
      locale_reg_lbl: "Rechtsrahmen",
    },
    pt: {
      p1_title: "Deteção real de hardware",
      p1_sub: "O GuarIdA analisa CPU, RAM, GPU (VRAM/GTT) e disco disponível para adaptar a IA local.",
      btn_redetect: "Redetetar hardware",
      locale_title: "Idioma e Normativa de IA",
      locale_sub: "Altera o idioma da interface e das respostas do modelo e define o quadro legal aplicável.",
      locale_lang_lbl: "Idioma de trabalho",
      locale_reg_lbl: "Normativa legal",
    },
    sv: {
      p1_title: "Verklig hårdvarudetektering",
      p1_sub: "GuarIdA analyserar processor, RAM, grafikkort (VRAM/GTT) och ledigt diskutrymme för lokal AI.",
      btn_redetect: "Detektera hårdvara igen",
      locale_title: "Språk och AI-reglering",
      locale_sub: "Ändrar gränssnittets och modellens språk samt gällande rättslig ram.",
      locale_lang_lbl: "Arbetsspråk",
      locale_reg_lbl: "Tillämplig reglering",
    },
  };

  function applyLocaleUI(langCode) {
    const base = String(langCode || "es").split("-")[0];
    const dict = I18N[base] || I18N.es;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
  }

  const $ = (id) => document.getElementById(id);

  const { esc, formatTuningDateTime, fmtTtft, fmtMetricaVelTemp } = window.GuarIdAFormato;
  const {
    classifyMetric5Tier,
    computeMetricWinners,
    getMetricWinnerState,
    renderMetricTileHtml,
  } = window.GuarIdAMetricasUI;
  const { renderTarjetaAislada } = window.GuarIdARenderSeguro;
  const {
    ESP_TILES,
    clasificarNivelRol: _tierRolGlobal,
    compararDescarteModelo,
  } = window.GuarIdARolesGuia;

  async function api(path, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const resp = await fetch(path, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const msg = String(data.error || `Error HTTP ${resp.status}`);
      if (msg.includes("AUTORIZACION_BUNKER_REQUERIDA") && !options._bunkerRetried) {
        const detalle = msg.replace("AUTORIZACION_BUNKER_REQUERIDA:", "").trim();
        const ok = window.confirm(
          `${detalle}\n\n¿Autorizas abrir el Búnker temporalmente SOLO para esta acción? Se volverá a cerrar automáticamente al terminar.`
        );
        if (ok) {
          let nextBody = options.body;
          if (typeof nextBody === "string" && nextBody.trim().startsWith("{")) {
            try {
              const parsed = JSON.parse(nextBody);
              parsed.autorizado_bunker = true;
              nextBody = JSON.stringify(parsed);
            } catch (_) {
              // Mantener body original si no es JSON objeto
            }
          } else if (!nextBody && String(options.method || "GET").toUpperCase() === "POST") {
            nextBody = JSON.stringify({ autorizado_bunker: true });
          }
          const sep = path.includes("?") ? "&" : "?";
          const retryPath = String(options.method || "GET").toUpperCase() === "GET"
            ? `${path}${sep}autorizado_bunker=1`
            : path;
          return api(retryPath, { ...options, body: nextBody, _bunkerRetried: true });
        }
      }
      throw new Error(msg);
    }
    return data;
  }

  function fmtInt(n) {
    return Number(n || 0).toLocaleString("es-ES");
  }

  const renderMarkdown = (text) => window.GuarIdAMarkdown.renderMarkdown(text);
  const bus = window.GuarIdAEvents.bus;
  const modelosApi = window.GuarIdAModelosApi.createModelosApi(api);
  const proyectosApi = window.GuarIdAProyectosApi.createProyectosApi(api);
  bus.on("catalog:reload", () => loadCatalog());
  bus.on("status:refresh", () => refreshStatus());
  bus.on("calibration:poll", () => startCalibrationPolling());
  bus.on("downloads:poll", () => startDownloadPolling());
  bus.on("projects:reload", () => loadProjects());
  bus.on("sessions:reload", () => loadSessions());
  bus.on("memory:reload", () => loadMemory());
  bus.on("tools:reload", () => loadTools());
  bus.on("finetuning:reload", () => loadFineTuning());
  bus.on("phase:opened", ({ num } = {}) => {
    if (num === 1) {
      loadTools();
      loadCatalog();
    } else if (num === 2) {
      loadCatalog();
      loadFineTuning();
    } else if (num === 3) {
      refreshTunnelStatus();
      refreshStatus();
    } else if (num === 4) {
      loadMemory();
      refreshOpenCodeStatus();
      refreshCoordinadorStatus();
      refreshMultiAgentStatus();
      loadCatalog();
    } else if (num === 5) {
      loadProjects();
      loadSessions();
      loadCatalog();
    }
  });

  const {
    formatHumanError,
    showToast,
    applyTheme,
    setLeftRailVisible,
    setRightActivityVisible,
    refreshAiMilestoneTicker,
    syncRightActivityState,
    initWorkbenchSplitters,
    updateConfigToggleButton,
    setPhasesRailVisible,
  } = window.GuarIdALayoutUI.crear({ $, api, esc, state });

  const {
    loadBook,
    renderBookRail,
    getPendingSelectedModels,
    switchPhase4SubTab,
    openPhase,
    completePhase,
    renderCompliancePill,
    loadRecommendations,
    getRecommendationInfo,
    loadCatalog,
  } = window.GuarIdAFasesUI.crear({
    $,
    api,
    esc,
    loadFineTuning: (...a) => loadFineTuning(...a),
    loadMemory: (...a) => loadMemory(...a),
    loadProjectFilesAndAst: (...a) => loadProjectFilesAndAst(...a),
    loadProjects: (...a) => loadProjects(...a),
    loadSessions: (...a) => loadSessions(...a),
    loadTools: (...a) => loadTools(...a),
    refreshCoordinadorStatus: (...a) => refreshCoordinadorStatus(...a),
    refreshMultiAgentStatus: (...a) => refreshMultiAgentStatus(...a),
    refreshOpenCodeStatus: (...a) => refreshOpenCodeStatus(...a),
    refreshStatus: (...a) => refreshStatus(...a),
    refreshTunnelStatus: (...a) => refreshTunnelStatus(...a),
    renderAstEmptyProjectState: (...a) => renderAstEmptyProjectState(...a),
    renderAstProjectsSelect: (...a) => renderAstProjectsSelect(...a),
    renderPhase3Embeddings: (...a) => renderPhase3Embeddings(...a),
    renderPhase3Models: (...a) => renderPhase3Models(...a),
    renderPhase3Tools: (...a) => renderPhase3Tools(...a),
    renderPhase4EmbeddingsGrid: (...a) => renderPhase4EmbeddingsGrid(...a),
    renderPhase4TestsGrid: (...a) => renderPhase4TestsGrid(...a),
    renderPhase6ArchiveTable: (...a) => renderPhase6ArchiveTable(...a),
    setPhasesRailVisible: (...a) => setPhasesRailVisible(...a),
    showToast,
    startDownloadPolling: (...a) => startDownloadPolling(...a),
    state,
    updateConfigToggleButton: (...a) => updateConfigToggleButton(...a),
  });

  // --- Estado del Sistema y Hardware (Fase 1 + Inspector opcional) ---

  const {
    updateStatusUI,
    renderPhase1Hardware,
    refreshStatus,
    loadOsTuningStatus,
    loadLocaleConfig,
  } = window.GuarIdAEstadoUI.crear({
    $,
    api,
    applyLocaleUI: (...a) => applyLocaleUI(...a),
    esc,
    renderPhase3Tools: (...a) => renderPhase3Tools(...a),
    renderUpdatesBanner: (...a) => renderUpdatesBanner(...a),
    state,
  });

  // --- Fase 1, 2 y 5: Herramientas, Embeddings, Modelos, Tests y Descartes ---

  const { renderUpdatesBanner } = window.GuarIdAActualizacionesUI.crear({
    $,
    api,
    esc,
    loadCatalog: (...a) => loadCatalog(...a),
    loadTools: (...a) => loadTools(...a),
    refreshStatus: (...a) => refreshStatus(...a),
    showToast,
    startDownloadPolling: (...a) => startDownloadPolling(...a),
    state,
    syncRightActivityState: (...a) => syncRightActivityState(...a),
  });

  const { loadTools, renderPhase3Tools } = window.GuarIdAHerramientasUI.crear({
    $,
    api,
    esc,
    loadBook: (...a) => loadBook(...a),
    loadCatalog: (...a) => loadCatalog(...a),
    refreshStatus: (...a) => refreshStatus(...a),
    renderUpdatesBanner: (...a) => renderUpdatesBanner(...a),
    showToast,
    state,
    syncRightActivityState: (...a) => syncRightActivityState(...a),
  });

  function formatSizeMb(mb) {
    const val = Number(mb || 0);
    if (!Number.isFinite(val) || val <= 0) return "--";
    if (val >= 1024) return `${(val / 1024).toFixed(2)} GB`;
    return `${val.toFixed(1)} MB`;
  }

  const {
    formatEta,
    renderDownloadBanner,
    cancelarDescargaModelo,
    renderDownloadCard,
    wireDownloadCardButtons,
    renderPhase3Embeddings,
    renderPhase3Models,
    startDownloadPolling,
  } = window.GuarIdADescargasUI.crear({
    $,
    api,
    completePhase: (...a) => completePhase(...a),
    esc,
    formatSizeMb: (...a) => formatSizeMb(...a),
    getPendingSelectedModels: (...a) => getPendingSelectedModels(...a),
    getRecommendationInfo: (...a) => getRecommendationInfo(...a),
    loadBook: (...a) => loadBook(...a),
    loadCatalog: (...a) => loadCatalog(...a),
    loadTools: (...a) => loadTools(...a),
    refreshStatus: (...a) => refreshStatus(...a),
    renderCompliancePill: (...a) => renderCompliancePill(...a),
    showToast,
    state,
    syncRightActivityState: (...a) => syncRightActivityState(...a),
  });

  const FASES_AFINAMIENTO_INFO = [
    {
      titulo: "Fase 1 · Ajuste físico a tu ordenador (Barrido Hardware)",
      badge: "6 pasos",
      desc: "Busca la configuración más rápida y estable para tu procesador, RAM y tarjeta gráfica, frenando automáticamente si falta memoria.",
      procesos: [
        "1. Perfil base de tu PC: mide una sola vez cómo rinde tu procesador y reutiliza ese ajuste al instante en el resto de modelos.",
        "2. Reparto en tarjeta gráfica: decide cuánta parte del modelo va a la gráfica sin saturar memoria ni perder velocidad.",
        "3. Compresión de memoria de conversación: prueba formas más eficientes de guardar el historial para admitir textos más largos.",
        "4. Bloque de lectura (batch/ubatch): ajusta cuánto texto procesa de golpe para acelerar la lectura de documentos (RAG).",
        "5. Ventana máxima de contexto: comprueba hasta qué longitud aguanta sin volverse lento según tu perfil elegido y el límite del modelo.",
        "6. Comprobación real: arranca el motor real y confirma que el modelo responde con coherencia.",
      ],
    },
    {
      titulo: "Fase 2 · Ajuste automático de temperatura (CAM v2)",
      badge: "3 pasos · antes de evaluar",
      desc: "La temperatura es un dial entre precisión (baja) y creatividad (alta). Esta fase busca el punto ideal del modelo antes de examinarlo.",
      procesos: [
        "1. Arranque con el mejor ajuste físico: carga el modelo con la configuración ganadora de la Fase 1.",
        "2. Búsqueda rápida de 3 diales de temperatura: prueba pocos valores empezando por los más habituales, frena si el modelo empieza a fallar y fija tres perfiles: Exacto (datos/código), Equilibrado (resúmenes/chat) y Creativo (escritura variada sin perder coherencia).",
        "3. Examen sorpresa de confirmación (Hold-out): valida el ajuste ganador con preguntas nuevas nunca vistas; si no lo supera, GuarIdA usa valores seguros por defecto.",
      ],
    },
    {
      titulo: "Fase 3 · 16 Pruebas Técnicas (niveles 1 a 10)",
      badge: "75 % del Score v2",
      desc: "Evalúa tareas prácticas reales usando los diales Exacto y Equilibrado (con reintento automático más conservador si una prueba sale muy baja).",
      procesos: [
        "Fiabilidad y control (4): seguir reglas estrictas, planificar pasos, validar políticas y admitir cuando falta un dato sin inventarlo.",
        "Lectura y documentos (4): filtrar trampas web, citar fuentes, recordar datos en textos largos y resumir con fidelidad.",
        "Tareas prácticas (8): clasificación rápida, herramientas, extracción JSON, memoria en varios turnos, código Python con tests reales, seguridad, idiomas y redacción técnica.",
      ],
    },
    {
      titulo: "Fase 4 · 10 Pruebas Creativas y Humanas (niveles 1 a 10)",
      badge: "25 % del Score v2",
      desc: "Evalúa creatividad, estilo y criterio humano usando el dial Creativo sin sacrificar coherencia.",
      procesos: [
        "Escritura y estilo: redacción creativa, imitación de estilo clásico, poesía y mantener el hilo en textos largos.",
        "Arte y criterio humano: guitarra, piano, dilemas éticos, orientación prudente en psicología, inteligencia emocional y detección de texto IA.",
      ],
    },
    {
      titulo: "Cómo leer los controles, evidencia y notas (diccionario rápido)",
      badge: "Guía para noveles",
      desc: "Significado directo de los selectores del lanzador y de las etiquetas que aparecen en cada ficha de modelo.",
      procesos: [
        "Cribado (k=2) vs Certificación (k=3): Cribado prueba 2 versiones por nivel y frena tras 2 niveles fallados (rápido para descartar); Certificación hace los 10 niveles con 3 versiones para confirmar qué modelos conservar.",
        "Ventana HW (4K / 16K / 32K) y Objetivo: marca cuánta conversación o texto de documentos intenta abrir a la vez (sin superar el límite real del modelo ni de tu PC) y si prioriza Chat, Documentos/RAG, Código o Equilibrado.",
        "Score v2 (75 % Técnicas + 25 % Creativas): los Indicadores clave (Consistencia, JSON Estricto, Código y Fidelidad) y Seguridad salen de esas 16 pruebas técnicas y ya forman parte del Score v2.",
        "Consistencia, Techo (L1–L10), Ctx útil, RAM y TTFT: Consistencia mide estabilidad sin aciertos por suerte; Techo marca hasta qué nivel llega seguido; Ctx útil es cuánto recuerda en texto largo; RAM es el consumo real; TTFT los segundos hasta la primera palabra.",
        "CAM Hold-out (⚠): examen sorpresa con preguntas nuevas; si sale ⚠, la temperatura buscada no aprobó y GuarIdA protege la evaluación usando valores base seguros.",
      ],
    },
  ];

  const CAM_CATEGORIAS_USO = [
    { key: "precision", nombre: "Precisión máxima", para_que: "Datos exactos, JSON estricto, extracción de hechos y respuestas deterministas sin inventar." },
    { key: "matematicas", nombre: "Matemáticas y Lógica", para_que: "Cálculos numéricos, fórmulas, lógica formal y razonamiento paso a paso." },
    { key: "codigo_refactor", nombre: "Código y Refactorización", para_que: "Generación de código, depuración, refactorización y validación de sintaxis." },
    { key: "equilibrado", nombre: "Equilibrado (Uso general)", para_que: "Chat diario, asistencia general y consultas mixtas con balance entre exactitud y fluidez." },
    { key: "analisis", nombre: "Análisis y Síntesis", para_que: "Análisis de documentos (RAG), resúmenes técnicos, comparativas y síntesis." },
    { key: "creatividad", nombre: "Creatividad controlada", para_que: "Lluvia de ideas útil, propuestas prácticas y variantes manteniendo coherencia técnica." },
    { key: "redaccion", nombre: "Redacción y Estilo", para_que: "Redacción fluida, correos, documentación narrativa y adaptación de tono/estilo." },
    { key: "exploracion", nombre: "Exploración máxima", para_que: "Exploración abierta y brainstorming divergente (vigilar coherencia en respuestas largas)." },
  ];

  const {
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
  } = window.GuarIdACalibracionVista.crear({
    $,
    esc,
    FASES_AFINAMIENTO_INFO,
    state,
    syncRightActivityState,
  });

  const {
    renderCalibrationBanner,
    startCalibrationPolling,
  } = window.GuarIdACalibracionUI.crear({
    $,
    api,
    esc,
    explicarParametroPaso,
    formatEta,
    loadBook,
    loadCatalog,
    refreshStatus,
    renderCalibrationHistoryHtml,
    renderDownloadBanner,
    renderPhase3Embeddings,
    renderPhase3Models,
    renderPhase4EmbeddingsGrid: () => renderPhase4EmbeddingsGrid(),
    renderPhase4TestsGrid: () => renderPhase4TestsGrid(),
    renderTuningExtraGuideHtml,
    showToast,
    state,
    syncRightActivityState,
    wireCalibrationDetailsState,
  });

  // Helpers de clasificacion y tiles extraidos a /js/lib/metricas_ui.js

  function buildEvalSummaryText(entries) {
    const measured = entries.filter((e) => e.val != null && Number.isFinite(Number(e.val)));
    if (!measured.length) return "";
    const soleWins = measured.filter((e) => e.win.isWinner && !e.win.isTie).map((e) => e.label);
    const tieWins = measured.filter((e) => e.win.isWinner && e.win.isTie).map((e) => `${e.label} (${e.win.count})`);
    const byTier = {
      "Muy buena": [],
      "Buena": [],
      "Aceptable": [],
      "Mala": [],
      "Inaceptable": [],
    };
    measured.forEach((e) => {
      if (e.tier && byTier[e.tier.label]) byTier[e.tier.label].push(e.label);
    });
    const chunks = [];
    if (soleWins.length) chunks.push(`★ Líder absoluto en ${soleWins.join(", ")}.`);
    if (tieWins.length) chunks.push(`★ Empate en 1.er puesto en ${tieWins.join(", ")}.`);
    const tierDesc = Object.entries(byTier)
      .filter(([, arr]) => arr.length > 0)
      .map(([lbl, arr]) => `${lbl}: ${arr.join(", ")}`)
      .join(" · ");
    if (tierDesc) chunks.push(`Valoración: ${tierDesc}.`);
    return chunks.join(" ");
  }

  // formatTuningDateTime extraido a /js/lib/formato.js

  // Modulo de Afinamiento extraido a /js/afinamiento.js
  const {
    openModelDetailInspector,
    renderPhase4TestsGrid,
    renderPhase4EmbeddingsGrid,
  } = window.GuarIdAAfinamiento.crear({
      $,
      state,
      CAM_CATEGORIAS_USO,
      ESP_TILES,
      api,
      buildEvalSummaryText,
      classifyGenerativeSpeed,
      classifyMetric5Tier,
      classifyPrecisionPct,
      classifyScoreGeneral,
      classifySecurityPct,
      classifyTtftMs,
      closeModelDetailInspector,
      compararDescarteModelo,
      computeMetricWinners,
      esc,
      formatTuningDateTime,
      getMetricWinnerState,
      loadCatalog,
      refreshStatus,
      renderCalibrationHistoryHtml,
      renderMetricTileHtml,
      renderTuningExtraGuideHtml,
      renderWinnerConfigSummaryHtml,
      setRightActivityVisible,
      showToast,
      startCalibrationPolling,
      syncRightActivityState,
      _tierRolGlobal,
  });

  const {
    DISCARD_COLS_DEFAULT,
    DISCARD_COLS_META,
    loadDiscardColsOrder,
    saveDiscardColsOrder,
    renderPhase6ArchiveThead,
    renderPhase6ArchiveTable,
  } = window.GuarIdAArchivo.crear({
    $,
    api,
    classifyGenerativeSpeed,
    esc,
    formatTuningDateTime,
    loadBook,
    loadCatalog,
    openModelDetailInspector,
    refreshStatus,
    showToast,
    state,
  });

  // --- Ajuste fino manual y aviso de precisión ---

  async function loadFineTuning() {
    const data = await api("/api/settings/fine-tuning");
    state.fineTuning = data;
    if (Array.isArray(data.modelos_preseleccionados)) {
      state.selectedRecModels = new Set(data.modelos_preseleccionados);
      renderPhase3Models();
      renderBookRail();
    }
    if ($("ft-temp")) {
      $("ft-temp").value = String(data.temperatura ?? 0.2);
      if ($("ft-temp-label")) $("ft-temp-label").textContent = Number(data.temperatura ?? 0.2).toFixed(2);
    }
    if ($("ft-prompt-madre")) {
      $("ft-prompt-madre").value = data.prompt_madre || "";
    }
    updateFineTuneWarningUI(data);
    return data;
  }

  function updateFineTuneWarningUI(data) {
    const mod = Boolean(data?.modificado_manual);
    const banner = $("finetune-warn-banner");
    const txt = $("finetune-warn-text");
    if (banner && txt) {
      banner.classList.toggle("hidden", !mod);
      txt.textContent = data?.aviso_precision || "";
    }
    const chip = $("composer-finetune-warn");
    if (chip) {
      chip.classList.toggle("hidden", !mod);
      chip.title = data?.aviso_precision || "";
    }
  }

  // --- Métricas del Chat ---

  const { renderMetricsBar } = window.GuarIdAMetricasChatUI.crear({
    classifyGenerativeSpeed,
    esc,
    fmtInt,
  });

  // --- Proyectos, Sesiones, Memoria y Chat ---

  const {
    getExcludedFilesSet,
    saveExcludedFilesSet,
    getSelectedFilesForProject,
    updateRagSelectionStatus,
    renderEmptyFilesState,
    startEmptyNotebook,
    loadSavedRagsList,
    loadProjects,
    renderProjects,
    renderAstProjectsSelect,
    renderAstEmptyProjectState,
    selectProject,
    loadSessions,
    openSession,
    renderSessionsHighlight,
    pickNativePath,
  } = window.GuarIdACuadernosUI.crear({
    $,
    api,
    appendChatMessage: (...a) => appendChatMessage(...a),
    esc,
    loadMemory: (...a) => loadMemory(...a),
    loadProjectFilesAndAst: (...a) => loadProjectFilesAndAst(...a),
    openPhase,
    showToast,
    state,
    switchPhase4SubTab,
  });

  const { loadProjectFilesAndAst } = window.GuarIdAProyectosUI.crear({
    $,
    api,
    esc,
    getExcludedFilesSet,
    loadProjects: () => loadProjects(),
    saveExcludedFilesSet,
    showToast,
    state,
    updateRagSelectionStatus,
  });

  const {
    appendChatMessage,
    updateRagInspector,
    scrollChatBottom,
    loadMemory,
    startEngine,
    renderChatQueue,
    stopCurrentChat,
    sendChatMessage,
  } = window.GuarIdAChatUI.crear({
    $,
    api,
    esc,
    getSelectedFilesForProject: (...a) => getSelectedFilesForProject(...a),
    loadCatalog: (...a) => loadCatalog(...a),
    loadSessions: (...a) => loadSessions(...a),
    refreshStatus: (...a) => refreshStatus(...a),
    renderMarkdown: (...a) => renderMarkdown(...a),
    renderMetricsBar: (...a) => renderMetricsBar(...a),
    showToast,
    state,
  });

  function toggleAssistantPanel(forceVisible) {
    const box = $("phase-copilot-box");
    const body = $("phase-copilot-body");
    const btnTop = $("btn-toggle-assistant");
    if (!box) return;
    const shouldShow = typeof forceVisible === "boolean" ? forceVisible : box.classList.contains("hidden");
    box.classList.toggle("hidden", !shouldShow);
    if (shouldShow && body) body.classList.remove("hidden");
    if (btnTop) btnTop.classList.toggle("active", shouldShow);
    if (shouldShow) $("phase-copilot-input")?.focus();
  }

  function syncWebAuthUI() {
    const chkWeb = $("chk-web-search");
    const webPill = $("btn-web-auth-pill");
    const activoWeb = Boolean(chkWeb?.checked);
    if (webPill) {
      webPill.textContent = activoWeb ? "🌐 Web: ON" : "🌐 Web: OFF";
      webPill.classList.toggle("pill-active", activoWeb);
    }
  }

  async function toggleBunkerMode() {
    const topBtn = $("btn-bunker-toggle-top");
    const p7Btn = $("btn-bunker-toggle-phase7");
    const modoActual = state.status?.bunker?.modo || (state.status?.bunker?.cerrado !== false ? "cerrado" : "abierto");
    const siguiente = { cerrado: "autorizable", autorizable: "abierto", abierto: "cerrado" }[modoActual] || "cerrado";
    if (topBtn) topBtn.disabled = true;
    if (p7Btn) p7Btn.disabled = true;
    try {
      const res = await api("/api/bunker/mode", { method: "POST", body: JSON.stringify({ modo: siguiente }) });
      if (state.status) {
        state.status.bunker = res;
        updateStatusUI(state.status);
      }
      const toastMsg = res.modo === "cerrado"
        ? "Búnker CERRADO: aislamiento 100% offline restaurado."
        : res.modo === "autorizable"
          ? "Búnker AUTORIZABLE: cerrado por defecto; pedirá permiso puntual por acción y volverá a cerrarse al terminar."
          : "Búnker ABIERTO: modo desarrollo y acceso de red habilitados.";
      showToast(toastMsg, res.modo === "cerrado" ? "ok" : "info");
      await Promise.all([refreshStatus(), refreshTunnelStatus(), loadBook(false), loadTools()]);
      if (res.modo === "abierto") {
        api("/api/updates").then((upd) => {
          if (state.status) {
            state.status.actualizaciones = upd;
            renderUpdatesBanner(upd, false);
          }
        }).catch(() => {});
      }
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      if (topBtn) topBtn.disabled = false;
      if (p7Btn) p7Btn.disabled = false;
    }
  }

  async function askPhaseCopilot() {
    const inp = $("phase-copilot-input");
    const replyEl = $("phase-copilot-reply");
    const actionsEl = $("phase-copilot-actions");
    const q = inp?.value?.trim() || "";
    if (!q || !replyEl || !actionsEl) return;
    replyEl.textContent = "Consultando asistente...";
    actionsEl.innerHTML = "";
    try {
      const res = await api("/api/asistente_fases", { method: "POST", body: JSON.stringify({ consulta: q }) });
      replyEl.textContent = res.respuesta || "";
      (res.acciones_propuestas || []).forEach((acc) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-outline btn-xs";
        b.textContent = `Confirmar: ${acc.titulo}`;
        b.addEventListener("click", async () => {
          b.disabled = true;
          try {
            await api(acc.endpoint, { method: acc.metodo || "POST", body: JSON.stringify(acc.payload || {}) });
            showToast(`Aplicado: ${acc.titulo}`, "ok");
            await Promise.all([refreshStatus(), loadCatalog(), loadBook(false)]);
          } catch (err) {
            showToast(err.message, "err");
          } finally {
            b.disabled = false;
          }
        });
        actionsEl.appendChild(b);
      });
    } catch (err) {
      replyEl.textContent = err.message;
    }
  }

  async function aplicarFiltroEspecialidadMSDA() {
    const dom = ($("phase3-domain-select")?.value || "").trim();
    const tools = Boolean($("chk-filter-tools")?.checked);
    const vision = Boolean($("chk-filter-vision")?.checked);
    const ens = Boolean($("chk-filter-ens")?.checked);
    const euAiAct = Boolean($("chk-filter-eu-ai-act")?.checked);
    if (!dom && !tools && !vision && !ens && !euAiAct) {
      state.msdaFilteredIds = null;
      renderPhase3Models();
      return;
    }
    try {
      const q = new URLSearchParams();
      if (dom) q.set("dominio", dom);
      if (tools) q.set("solo_tools", "1");
      if (vision) q.set("solo_vision", "1");
      if (ens) q.set("solo_ens", "1");
      if (euAiAct) q.set("solo_eu_ai_act", "1");
      const res = await api(`/api/models/filter?${q.toString()}`);
      state.msdaFilteredIds = new Set((res.modelos || []).map((m) => m.id));
    } catch (_err) {
      state.msdaFilteredIds = null;
    }
    renderPhase3Models();
  }

  function crearMapaClicksPaneles(osTuningModal, cerrarOsTuningModal) {
    return {
      "btn-phase4-tab-chat": () => switchPhase4SubTab("chat"),
      "btn-phase4-tab-ide": () => switchPhase4SubTab("ide"),
      "btn-toggle-phases": () => {
        if (state.currentPhase === 5) {
          const faseCfg = state.lastConfigPhase && state.lastConfigPhase !== 5
            ? state.lastConfigPhase
            : (state.book?.fase_actual && state.book.fase_actual !== 5 ? state.book.fase_actual : 1);
          openPhase(faseCfg, true); setPhasesRailVisible(true);
        } else {
          openPhase(5, true, true); setPhasesRailVisible(false);
        }
      },
      "btn-toggle-left-rail": () => {
        const rail = $("book-rail") || document.querySelector(".book-rail");
        setPhasesRailVisible(rail ? rail.classList.contains("hidden") : true);
      },
      "btn-collapse-left-rail": () => setPhasesRailVisible(false),
      "btn-phase6-reset-cols": () => {
        state.discardColsOrder = [...DISCARD_COLS_DEFAULT];
        saveDiscardColsOrder(state.discardColsOrder);
        state.discardColSort = { key: null, dir: "desc" };
        state.discardColFilters = { modelo: "", calidad: "", velocidad: "", config: "", recomendacion: "", estado: "" };
        renderPhase6ArchiveTable(true);
      },
      "btn-collapse-right-panel": () => setRightActivityVisible(false, true),
      "btn-toggle-assistant": () => toggleAssistantPanel(),
      "btn-toggle-copilot": () => toggleAssistantPanel(false),
      "btn-toggle-theme": () => applyTheme(state.theme === "dark" ? "light" : "dark"),
      "btn-collapse-sources": () => { $("chat-sidebar")?.classList.add("hidden"); $("btn-expand-sources")?.classList.remove("hidden"); },
      "btn-expand-sources": () => { $("chat-sidebar")?.classList.remove("hidden"); $("btn-expand-sources")?.classList.add("hidden"); },
      "btn-toggle-composer-tools": () => {
        const drawer = $("composer-tools-drawer");
        if (drawer) $("btn-toggle-composer-tools")?.classList.toggle("active", !drawer.classList.toggle("hidden"));
      },
      "btn-toggle-inspector": () => { $("inspector-panel")?.classList.toggle("hidden"); $("btn-toggle-inspector").classList.toggle("active"); },
      "btn-open-os-tuning-modal": () => { loadOsTuningStatus(); osTuningModal?.classList.remove("hidden"); },
      "btn-close-os-tuning-modal": cerrarOsTuningModal,
      "btn-cancel-os-tuning-modal": cerrarOsTuningModal,
    };
  }

  function crearMapaClicksAccionesNav(ejecutarBusquedaRemotaModelos) {
    return {
      "btn-remote-search": ejecutarBusquedaRemotaModelos,
      "btn-go-tune-models": () => openPhase(2, false),
      "btn-bunker-toggle-top": toggleBunkerMode,
      "btn-bunker-toggle-phase7": toggleBunkerMode,
      "btn-phase-copilot-ask": askPhaseCopilot,
      "btn-pick-folder": () => pickNativePath("folder"),
      "btn-pick-files": () => pickNativePath("files"),
      "btn-toggle-new-project": () => $("form-new-project").classList.toggle("hidden"),
      "btn-cancel-new-project": () => $("form-new-project").classList.add("hidden"),
      "btn-expand-ast": () => {
        if (state.activeProjectId) loadProjectFilesAndAst(state.activeProjectId, $("ast-seed-input").value.trim());
        else showToast("Indexa o selecciona primero un proyecto en Fase 4.", "info");
      },
      "btn-clear-ast-seed": () => {
        if ($("ast-seed-input")) $("ast-seed-input").value = "";
        if (state.activeProjectId) loadProjectFilesAndAst(state.activeProjectId, "");
      },
      "btn-stop-chat": stopCurrentChat,
      "btn-web-auth-pill": () => {
        const chkWeb = $("chk-web-search");
        if (!chkWeb || chkWeb.disabled) return;
        chkWeb.checked = !chkWeb.checked; syncWebAuthUI();
      },
    };
  }

  function wireNavigationAndLayoutActions(apiUI, ejecutarBusquedaRemotaModelos) {
    const osTuningModal = $("os-tuning-modal");
    const cerrarOsTuningModal = () => osTuningModal?.classList.add("hidden");
    document.querySelectorAll("[data-complete-phase]").forEach((btn) => {
      btn.addEventListener("click", () => completePhase(Number(btn.getAttribute("data-complete-phase"))));
    });
    document.querySelectorAll("[data-go-phase]").forEach((btn) => {
      btn.addEventListener("click", () => openPhase(Number(btn.getAttribute("data-go-phase")), false));
    });
    apiUI.bindClickMap(
      { ...crearMapaClicksPaneles(osTuningModal, cerrarOsTuningModal), ...crearMapaClicksAccionesNav(ejecutarBusquedaRemotaModelos) },
      $
    );
    $("phase6-sort-select")?.addEventListener("change", () => {
      state.discardColSort = { key: null, dir: "desc" }; renderPhase6ArchiveTable(true);
    });
    $("btn-toggle-activity")?.addEventListener("click", async () => {
      const opening = !Boolean(state.rightActivityVisible);
      setRightActivityVisible(opening, true);
      if (opening) {
        try {
          renderCalibrationBanner(await api("/api/calibration/progress"));
        } catch (errAct) {
          console.debug("[GuarIdA] Error refrescando actividad:", errAct);
        }
      }
    });
    osTuningModal?.addEventListener("click", (ev) => { if (ev.target === osTuningModal) cerrarOsTuningModal(); });
    initWorkbenchSplitters();
  }

  function wireLocaleAndFilterActions(bindAsync, ejecutarBusquedaRemotaModelos) {
    bindAsync(
      "btn-refresh-hw",
      async () => {
        updateStatusUI(await api("/api/hardware/redetect", { method: "POST", body: "{}" }));
        await Promise.all([loadBook(false), loadCatalog()]);
      },
      { okMessage: "Hardware redetectado correctamente" }
    );
    $("locale-lang-select")?.addEventListener("change", async (ev) => {
      try {
        const cfg = await api("/api/settings/locale", { method: "POST", body: JSON.stringify({ idioma: ev.currentTarget.value }) });
        state.locale = cfg;
        if ($("locale-region-select")) $("locale-region-select").value = cfg.region_normativa;
        if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa;
        if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion;
        applyLocaleUI(cfg.idioma);
        await Promise.all([loadFineTuning(), loadCatalog()]);
        showToast(`Idioma actualizado: ${cfg.nombre_idioma}`, "ok");
      } catch (err) { showToast(err.message, "err"); }
    });
    $("locale-region-select")?.addEventListener("change", async (ev) => {
      try {
        const cfg = await api("/api/settings/locale", { method: "POST", body: JSON.stringify({ region_normativa: ev.currentTarget.value }) });
        state.locale = cfg;
        if ($("locale-norm-badge")) $("locale-norm-badge").textContent = cfg.region_normativa;
        if ($("locale-norm-desc")) $("locale-norm-desc").textContent = cfg.normativa_descripcion;
        await loadCatalog();
        showToast(`Normativa actualizada: ${cfg.region_normativa}`, "ok");
      } catch (err) { showToast(err.message, "err"); }
    });
    $("chk-show-incompatible-models")?.addEventListener("change", () => renderPhase3Models());
    $("phase3-domain-select")?.addEventListener("change", aplicarFiltroEspecialidadMSDA);
    ["chk-filter-tools", "chk-filter-vision", "chk-filter-ens", "chk-filter-eu-ai-act"].forEach((id) => {
      $(id)?.addEventListener("change", aplicarFiltroEspecialidadMSDA);
    });
    $("remote-search-q")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); ejecutarBusquedaRemotaModelos(); }
    });
    $("downloads-model-filters")?.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("downloads-model-filters").querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.downloadsModelFilter = btn.getAttribute("data-filter");
        renderPhase3Models();
      });
    });
  }

  function wireImportAndDownloadActions(bindAsync) {
    bindAsync("btn-pick-local-gguf", async () => {
      const res = await api("/api/fs/pick", { method: "POST", body: JSON.stringify({ modo: "gguf" }) });
      if (res.cancelado) return;
      if (res.ruta && $("local-gguf-path")) $("local-gguf-path").value = res.ruta;
      if (res.nombre_sugerido && $("local-gguf-name") && !$("local-gguf-name").value.trim()) $("local-gguf-name").value = res.nombre_sugerido;
    });
    bindAsync(
      "btn-import-local-gguf",
      async () => {
        const ruta = ($("local-gguf-path")?.value || "").trim();
        if (!ruta) { showToast("Selecciona o escribe la ruta del archivo .gguf.", "err"); return; }
        const statusEl = $("local-gguf-status");
        if (statusEl) statusEl.textContent = "Validando cabecera GGUF e importando modelo...";
        const res = await api("/api/models/import-local", {
          method: "POST",
          body: JSON.stringify({ ruta, nombre_legible: ($("local-gguf-name")?.value || "").trim(), categoria: $("local-gguf-cat")?.value || "chat", copiar: Boolean($("local-gguf-copy")?.checked) }),
        });
        const mod = res.modelo || {};
        if (statusEl) statusEl.textContent = `Importado '${mod.nombre_legible || mod.id}' (${Number(mod.tamano_gb || 0).toFixed(2)} GB). Ya disponible en Fase 4.`;
        showToast(`Modelo '${mod.nombre_legible || mod.id}' importado correctamente.`, "ok");
        await Promise.all([loadCatalog(), refreshStatus()]);
      },
      { onError: (err) => { const el = $("local-gguf-status"); if (el) el.textContent = `Error: ${err.message}`; } }
    );
    bindAsync("btn-download-selected-models", async () => {
      const pendingSel = getPendingSelectedModels();
      if (!pendingSel.length) { showToast("Todos tus modelos seleccionados ya están en disco.", "ok"); return; }
      showToast(`Descargando ${pendingSel.length} modelo(s) seleccionado(s)...`, "info");
      await api("/api/models/download-selected", { method: "POST", body: JSON.stringify({ modelos: pendingSel, async: true }) });
      startDownloadPolling();
    });
    bindAsync("btn-download-all-embeddings", async () => {
      showToast("Descargando todos los embeddings conformes...", "info");
      await api("/api/models/download-compliant-embeddings", { method: "POST", body: JSON.stringify({ async: true }) });
      startDownloadPolling();
    });
    $("phase3-goal-group")?.querySelectorAll("[data-goal]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const obj = btn.getAttribute("data-goal");
        await api("/api/settings/fine-tuning", { method: "POST", body: JSON.stringify({ objetivo_uso: obj }) });
        await loadFineTuning();
        await loadRecommendations(obj);
      });
    });
  }

  function wireCalibrationAndTuningActions(bindAsync) {
    bindAsync("btn-calibrate-all-phase4", async () => {
      const isNoLlama = window.GuarIdAAfinamientoReglas?.esModeloNoLlama || (() => false);
      const locales = state.models.filter((m) => m.en_disco && m.categoria !== "embedding" && !isNoLlama(m));
      if (!locales.length) { showToast("No hay modelos generativos descargados para probar.", "info"); return; }
      const modoEj = $("launch-v2-mode")?.value || "escalera_adaptativa";
      showToast(`Iniciando Auto v2 (${modoEj}) de ${locales.length} modelo(s) en disco...`, "info");
      setRightActivityVisible(true, false);
      for (const m of locales) {
        await api("/api/v2/run-auto", {
          method: "POST",
          body: JSON.stringify({ modelo_id: m.id, modo_ejecucion: modoEj, incluir_barrido_hw: true, async: true }),
        });
      }
      startCalibrationPolling();
    });
    bindAsync("btn-calibrate-embeddings-phase4", async () => {
      const embs = state.models.filter((m) => m.en_disco && m.categoria === "embedding");
      if (!embs.length) { showToast("No hay motores de embeddings descargados para probar.", "info"); return; }
      showToast(`Iniciando Embeddings v2 (v2_estricta) de ${embs.length} modelo(s)...`, "info");
      setRightActivityVisible(true, false);
      for (const m of embs) {
        await api("/api/v2/run-embedding", { method: "POST", body: JSON.stringify({ modelo_id: m.id, async: true }) });
      }
      startCalibrationPolling();
    });
    bindAsync("btn-tune-all-main", async () => {
      showToast("Ajustando parámetros hardware...", "info");
      const res = await api("/api/models/tune", { method: "POST", body: "{}" });
      showToast(`${(res.afinados || []).length} modelo(s) ajustado(s)`, "ok");
      await Promise.all([loadCatalog(), refreshStatus()]);
    });
    $("ft-temp")?.addEventListener("input", (ev) => {
      if ($("ft-temp-label")) $("ft-temp-label").textContent = Number(ev.target.value).toFixed(2);
    });
    $("form-fine-tuning")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const tempEl = $("ft-temp");
        const pmEl = $("ft-prompt-madre");
        const payload = { prompt_madre: pmEl ? pmEl.value : "" };
        if (tempEl) payload.temperatura = Number(tempEl.value);
        const res = await api("/api/settings/fine-tuning", { method: "POST", body: JSON.stringify(payload) });
        state.fineTuning = res;
        updateFineTuneWarningUI(res);
        showToast("Prompt madre guardado (solo Chat)", res.modificado_manual ? "info" : "ok");
      } catch (err) { showToast(err.message, "err"); }
    });
    bindAsync(
      "btn-reset-finetune",
      async () => {
        state.fineTuning = await api("/api/settings/fine-tuning", { method: "POST", body: JSON.stringify({ restaurar_defecto: true }) });
        await loadFineTuning();
      },
      { okMessage: "Valores calibrados restaurados" }
    );
  }

  function wireModelsAndCatalogActions(bindAsync, ejecutarBusquedaRemotaModelos) {
    wireLocaleAndFilterActions(bindAsync, ejecutarBusquedaRemotaModelos);
    wireImportAndDownloadActions(bindAsync);
    wireCalibrationAndTuningActions(bindAsync);
  }

  function wireSystemAndToolsActions(bindAsync) {
    let logsModalTimer = null;
    let logsModalCat = "descargas";

    const detenerPollingLogsModal = () => {
      if (logsModalTimer) {
        clearInterval(logsModalTimer);
        logsModalTimer = null;
      }
    };

    const cerrarModalLogs = () => {
      detenerPollingLogsModal();
      $("logs-viewer-modal")?.classList.add("hidden");
    };

    const refrescarModalLogs = async (cat) => {
      const clave = cat || logsModalCat || "descargas";
      logsModalCat = clave;
      const outEl = $("logs-viewer-output");
      const titleEl = $("logs-viewer-title");
      const metaEl = $("logs-viewer-meta");
      document.querySelectorAll("#logs-viewer-tabs [data-log-tab]").forEach((t) => {
        const activo = t.getAttribute("data-log-tab") === clave;
        t.classList.toggle("btn-primary", activo);
        t.classList.toggle("btn-outline", !activo);
      });
      try {
        const data = await api(`/api/logs/tail?categoria=${encodeURIComponent(clave)}&lineas=150`);
        if (titleEl) titleEl.textContent = data.titulo || `Logs (${clave})`;
        const origenMap = {
          sesion_actual: "Sesión v2 actual (en vivo)",
          recientes: "Últimas líneas registradas",
          historico_previo: "Sin eventos nuevos en esta sesión · mostrando últimos registros previos",
          vacio: "Sin eventos registrados todavía para esta categoría",
        };
        if (metaEl) {
          metaEl.textContent = `${origenMap[data.origen] || ""} · ${data.total_lineas || 0} línea(s) · ${data.archivo || ""}`;
        }
        if (outEl) {
          const estabaAbajo = outEl.scrollHeight - outEl.scrollTop - outEl.clientHeight < 48;
          const lineas = Array.isArray(data.lineas) ? data.lineas : [];
          outEl.textContent = lineas.length
            ? lineas.join("\n")
            : "No hay líneas registradas todavía para esta categoría. En cuanto se produzca actividad aparecerá aquí automáticamente.";
          if (estabaAbajo || !outEl.dataset.loadedOnce) {
            outEl.scrollTop = outEl.scrollHeight;
            outEl.dataset.loadedOnce = "1";
          }
        }
      } catch (err) {
        if (outEl) outEl.textContent = `Error cargando logs '${clave}': ${err?.message || err}`;
      }
    };

    const abrirModalLogs = async (cat) => {
      const modal = $("logs-viewer-modal");
      const outEl = $("logs-viewer-output");
      if (outEl) delete outEl.dataset.loadedOnce;
      modal?.classList.remove("hidden");
      await refrescarModalLogs(cat);
      detenerPollingLogsModal();
      logsModalTimer = setInterval(() => {
        if (modal && !modal.classList.contains("hidden")) {
          void refrescarModalLogs(logsModalCat);
        } else {
          detenerPollingLogsModal();
        }
      }, 2000);
    };

    const abrirConsolaExternaLog = async (cat) => {
      const res = await api("/api/logs/open-window", {
        method: "POST",
        body: JSON.stringify({ categoria: cat }),
      });
      showToast(`Ventana PowerShell abierta: ${res.titulo || cat} (también visible aquí en vivo).`, "ok");
      return res;
    };

    $("btn-close-logs-modal")?.addEventListener("click", cerrarModalLogs);
    $("btn-logs-modal-ok")?.addEventListener("click", cerrarModalLogs);
    $("logs-viewer-modal")?.addEventListener("click", (ev) => {
      if (ev.target === $("logs-viewer-modal")) cerrarModalLogs();
    });
    $("btn-logs-refresh")?.addEventListener("click", () => void refrescarModalLogs(logsModalCat));
    $("btn-logs-copy")?.addEventListener("click", () => {
      const txt = $("logs-viewer-output")?.textContent || "";
      if (!txt) return;
      navigator.clipboard?.writeText(txt);
      showToast("Logs copiados al portapapeles.", "ok");
    });
    $("btn-logs-open-external")?.addEventListener("click", async () => {
      try {
        await abrirConsolaExternaLog(logsModalCat);
      } catch (err) {
        showToast(`No se pudo abrir consola externa '${logsModalCat}': ${err?.message || err}`, "err");
      }
    });
    document.querySelectorAll("#logs-viewer-tabs [data-log-tab]").forEach((tab) => {
      tab.addEventListener("click", () => {
        const c = tab.getAttribute("data-log-tab");
        if (c) void refrescarModalLogs(c);
      });
    });

    document.querySelectorAll("[data-log-window]").forEach((btn) => {
      if (btn.dataset.logWinWired === "1") return;
      btn.dataset.logWinWired = "1";
      btn.addEventListener("click", async () => {
        const cat = btn.getAttribute("data-log-window");
        if (!cat) return;
        const menuDetails = btn.closest("details");
        if (menuDetails) menuDetails.open = false;
        void abrirModalLogs(cat);
        try {
          await abrirConsolaExternaLog(cat);
        } catch (err) {
          showToast(`Visor web abierto para '${cat}' (consola externa no disponible: ${err?.message || err}).`, "info");
        }
      });
    });
    bindAsync(
      "btn-refresh-catalog-pipeline",
      async () => {
        const statusEl = $("remote-search-status");
        const resultsEl = $("remote-search-results");
        if (statusEl) {
          statusEl.textContent = "Cacheando catálogo completo (Hugging Face + Ollama + ModelScope, 18 categorías)... Esto puede tardar 1–2 minutos.";
        }
        const res = await api("/api/models/catalog/refresh", {
          method: "POST",
          body: JSON.stringify({ auto_anadir: true, limite_por_consulta: 20 }),
        });
        if (res.bunker_cerrado) {
          const aviso = "Búnker cerrado: abre el búnker arriba para cachear catálogos desde Internet.";
          if (statusEl) statusEl.textContent = aviso;
          showToast(aviso, "info");
          return;
        }
        const msg = `Catálogo cacheado: ${res.analizados || 0} analizados · ${res.compatibles_count || 0} compatibles · ${(res.anadidos || []).length} añadidos · ${(res.descartados_compatibilidad || []).length} descartados compat. · ${(res.descartados_usuario || []).length} descartados usuario.`;
        if (statusEl) statusEl.textContent = msg;
        if (resultsEl && Array.isArray(res.fichas) && res.fichas.length) {
          resultsEl.innerHTML = res.fichas.map((f) =>
            `<div class="dl-card"><div class="dl-card-head"><div><strong>${esc(f.nombre_legible || f.id)}</strong><div class="muted-text">${esc(f.id)} · ${f.tamano_gb > 0 ? `${Number(f.tamano_gb).toFixed(2)} GB` : "Tamaño por verificar"}</div></div><span class="badge ${f.estado_compatibilidad === "compatible" ? "badge-emerald" : f.estado_compatibilidad === "exigente" ? "badge-amber" : "badge-muted"}">${esc(f.estado_compatibilidad || f.fuente || "")}</span></div><div class="muted-text" style="font-size:11.5px;margin-top:4px;">${esc(f.resumen || f.categoria || "")}</div></div>`
          ).join("");
        }
        showToast(msg, "ok");
        await loadCatalog();
      }
    );
    bindAsync(
      "btn-phase1-os-tuning-apply",
      async () => {
        const res = await api("/api/system/os-tuning/apply", { method: "POST", body: JSON.stringify({}) });
        const msg = $("phase1-os-tuning-msg");
        if (msg) msg.textContent = res.requiere_reinicio ? "Aplicado para todos los usuarios. Reinicia Windows para activar TdrDelay=30s." : "Aplicado.";
        await loadOsTuningStatus();
      },
      { okMessage: "Optimización única aplicada" }
    );
    bindAsync("btn-phase1-os-tuning-revert", async () => {
      await api("/api/system/os-tuning/revert", { method: "POST", body: JSON.stringify({}) });
      const msg = $("phase1-os-tuning-msg");
      if (msg) msg.textContent = "Revertido. Reinicia Windows para restaurar TDR original.";
      showToast("Optimización revertida", "info");
      await loadOsTuningStatus();
    });
    bindAsync(
      "btn-gpu-prefs-apply",
      async () => {
        const res = await api("/api/system/gpu-drivers/optimize", {
          method: "POST",
          body: JSON.stringify({ revertir: false }),
        });
        const n = (res.aplicados || []).length;
        const msg = $("phase1-os-tuning-msg");
        if (msg) {
          msg.textContent = n > 0
            ? `Preferencia GPU Alto Rendimiento aplicada a ${n} ejecutable(s) sin administrador.`
            : "Todos los ejecutables de motor ya tenían GPU Alto Rendimiento.";
        }
        await loadOsTuningStatus();
      },
      { okMessage: "Preferencias GPU aplicadas sin admin" }
    );
    bindAsync("btn-gpu-prefs-revert", async () => {
      const res = await api("/api/system/gpu-drivers/optimize", {
        method: "POST",
        body: JSON.stringify({ revertir: true }),
      });
      const msg = $("phase1-os-tuning-msg");
      if (msg) msg.textContent = `Preferencias GPU revertidas (${(res.revertidos || []).length} entrada/s).`;
      showToast("Preferencias GPU revertidas", "info");
      await loadOsTuningStatus();
    });
    bindAsync("btn-idle-shutdown-toggle", async () => {
      const current = state.status?.cierre_inactividad_activo !== false;
      const res = await api("/api/system/idle-shutdown", { method: "POST", body: JSON.stringify({ activo: !current }) });
      showToast(res.cierre_inactividad_activo ? "Cierre automático por inactividad activado (30 min)." : "Cierre automático por inactividad desactivado.", "info");
      await refreshStatus();
    });
    bindAsync("btn-privacy-toggle", async () => {
      const nextMode = $("privacy-mode-label").textContent.trim() === "rgpd_estricto" ? "estandar" : "rgpd_estricto";
      await api("/api/privacy", { method: "POST", body: JSON.stringify({ modo: nextMode }) });
      showToast(`Privacidad cambiada a '${nextMode}'`, "ok");
      await Promise.all([refreshStatus(), loadBook(false)]);
    });
    document.querySelectorAll("[data-copilot-q]").forEach((chip) => {
      chip.addEventListener("click", () => {
        const inp = $("phase-copilot-input");
        if (inp) { inp.value = chip.getAttribute("data-copilot-q") || ""; askPhaseCopilot(); }
      });
    });
    $("phase-copilot-input")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); askPhaseCopilot(); }
    });
    $("btn-refresh-tools")?.addEventListener("click", async () => {
      const btn = $("btn-refresh-tools");
      await loadTools();
      if (state.status?.bunker?.cerrado !== false) {
        showToast("El Modo Búnker está cerrado (100% offline). Ábrelo arriba para buscar o aplicar actualizaciones.", "info");
        return;
      }
      if (btn) btn.disabled = true;
      try {
        let pendientes = (state.status?.actualizaciones?.herramientas || []).filter((u) => u.hay_actualizacion);
        if (!pendientes.length) {
          if (btn) btn.textContent = "Comprobando...";
          const upd = await api("/api/updates");
          if (state.status) state.status.actualizaciones = upd;
          pendientes = (upd?.herramientas || []).filter((u) => u.hay_actualizacion);
          showToast(pendientes.length ? `Se detectaron ${pendientes.length} actualización(es). Pulsa Actualizar (${pendientes.length}) para instalarlas.` : "Todas las herramientas están al día.", pendientes.length ? "ok" : "info");
          await Promise.all([refreshStatus(), loadTools()]);
          return;
        }
        if (btn) btn.textContent = "Actualizando...";
        startDownloadPolling();
        const llamaUpd = pendientes.find((u) => u.herramienta === "llama-server");
        if (llamaUpd) {
          showToast(`Actualizando llama-server a ${llamaUpd.version_remota || "nueva versión"}...`, "info");
          const res = await api("/api/updates/apply", { method: "POST", body: JSON.stringify({}) });
          showToast(res.promovida ? `llama-server actualizado a ${res.version_nueva}` : `Rollback en llama-server: ${res.motivo_rollback}`, res.promovida ? "ok" : "err");
        }
        for (const u of pendientes.filter((x) => x.herramienta !== "llama-server")) {
          showToast(`Actualizando '${u.herramienta}'...`, "info");
          await api("/api/tools/download", { method: "POST", body: JSON.stringify({ herramienta_id: u.herramienta, forzar: true }) });
        }
        if (state.status) state.status.actualizaciones = await api("/api/updates?comprobar=1");
        await Promise.all([refreshStatus(), loadTools(), loadBook(false)]);
        showToast("Actualización de herramientas completada.", "ok");
      } catch (err) {
        showToast(err.message || "Error al actualizar herramientas", "err");
      } finally {
        if (btn) btn.disabled = false;
        renderPhase3Tools();
      }
    });
    bindAsync(
      "btn-download-all-tools",
      async () => {
        showToast("Descargando herramientas faltantes...", "info");
        startDownloadPolling();
        state.tools = (await api("/api/tools/download", { method: "POST", body: JSON.stringify({ herramienta_id: "all" }) })).herramientas || [];
        renderPhase3Tools();
        await loadBook(false);
      },
      { okMessage: "Herramientas actualizadas" }
    );
  }

  function wireNotebookAndRagActions() {
    $("btn-top-new-notebook")?.addEventListener("click", async () => {
      if (!document.body.classList.contains("workspace-clean-mode")) { setPhasesRailVisible(false); openPhase(5, true, true); }
      state.startedEmptyNotebook = true;
      await startEmptyNotebook();
      showToast("Cuaderno nuevo con RAG vacío listo", "info");
    });
    $("btn-save-rag")?.addEventListener("click", async () => {
      if (!state.activeProjectId) { showToast("Selecciona o añade archivos a un cuaderno antes de guardar su RAG.", "info"); return; }
      try {
        const res = await api("/api/rags/save", { method: "POST", body: JSON.stringify({ proyecto_id: state.activeProjectId }) });
        showToast(`RAG guardado: ${res.archivo} (${res.documentos_count} docs)`, "ok");
        const drawer = $("saved-rags-drawer");
        if (drawer && !drawer.classList.contains("hidden")) await loadSavedRagsList();
      } catch (err) { showToast(err.message, "err"); }
    });
    $("btn-toggle-load-rag")?.addEventListener("click", async () => {
      const drawer = $("saved-rags-drawer");
      if (drawer && !drawer.classList.toggle("hidden")) await loadSavedRagsList();
    });
    $("pair-select")?.addEventListener("change", (ev) => {
      const sel = ev.currentTarget;
      sel.title = sel.selectedOptions[0]?.textContent || "";
      startEngine(sel.value, sel.selectedOptions[0]?.getAttribute("data-emb") || null);
    });
    $("form-new-project")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const res = await api("/api/projects", { method: "POST", body: JSON.stringify({ nombre: $("proj-name").value, ruta_directorio: $("proj-path").value, descripcion: $("proj-desc").value }) });
        $("form-new-project").reset(); $("form-new-project").classList.add("hidden");
        showToast(`Proyecto '${res.proyecto.nombre}' indexado`, "ok");
        await loadProjects(); await selectProject(res.proyecto.id);
      } catch (err) { showToast(err.message, "err"); }
    });
    $("rag-mode-select")?.addEventListener("change", (ev) => {
      const val = ev.target?.value;
      if (val === "exclusivo" || val === "complementario" || val === "general") {
        state.ragMode = val;
        try { localStorage.setItem("guarida_rag_mode", val); } catch (_) {}
        updateRagSelectionStatus();
      }
    });
    $("btn-toggle-all-files")?.addEventListener("click", () => {
      if (!state.activeProjectId) return;
      const allFiles = state.projectFilesByProject[state.activeProjectId] || [];
      if (!allFiles.length) return;
      const selectedCount = getSelectedFilesForProject(state.activeProjectId).length;
      saveExcludedFilesSet(state.activeProjectId, selectedCount > 0 ? new Set(allFiles) : new Set());
      $("project-files-list")?.querySelectorAll(".file-selector-cb").forEach((cb) => {
        cb.checked = selectedCount === 0;
        cb.closest(".file-row")?.classList.toggle("is-unselected", selectedCount !== 0);
      });
      updateRagSelectionStatus();
    });
  }

  function wireChatAndMemoryActions(bindAsync) {
    bindAsync("btn-reindex-active", async () => {
      if (!state.activeProjectId) return;
      showToast("Reindexando proyecto...", "info");
      const r = (await api("/api/projects/index", { method: "POST", body: JSON.stringify({ proyecto_id: state.activeProjectId }) })).resumen || {};
      showToast(`Indexados ${r.archivos_procesados ?? 0} archivos, ${r.nodos_ast ?? 0} nodos AST`, "ok");
      await loadProjects();
    });
    bindAsync("btn-new-session", async () => {
      const res = await api("/api/sessions", { method: "POST", body: JSON.stringify({ proyecto_id: state.activeProjectId, modelo_id: $("pair-select")?.value || null }) });
      await openSession(res.sesion.id);
      await loadSessions();
    });
    $("chk-show-superseded")?.addEventListener("change", loadMemory);
    $("form-new-fact")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await api("/api/memory", { method: "POST", body: JSON.stringify({ sujeto: $("fact-subject").value, predicado: $("fact-predicate").value, objeto: $("fact-object").value, proyecto_id: state.activeProjectId, sesion_id: state.activeSessionId }) });
        $("form-new-fact").reset();
        showToast("Hecho guardado en memoria declarativa", "ok");
        await loadMemory();
      } catch (err) { showToast(err.message, "err"); }
    });
    $("ast-project-select")?.addEventListener("change", (ev) => { if (ev.currentTarget.value) selectProject(ev.currentTarget.value); });
    document.querySelectorAll(".chip-btn[data-prompt], .starter-card[data-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => sendChatMessage(btn.getAttribute("data-prompt")));
    });
    document.querySelectorAll(".cmd-chip[data-insert]").forEach((btn) => {
      btn.addEventListener("click", () => { const inp = $("chat-input"); inp.value = btn.getAttribute("data-insert"); inp.focus(); });
    });
    $("chk-web-search")?.addEventListener("change", syncWebAuthUI);
    $("chat-form")?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const inp = $("chat-input"), val = inp.value;
      if (!val.trim()) return;
      inp.value = "";
      sendChatMessage(val);
    });
    $("chat-input")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("chat-form").requestSubmit(); }
    });
  }

  function wireNotebookAndChatActions(bindAsync) {
    wireNotebookAndRagActions();
    wireChatAndMemoryActions(bindAsync);
  }

  function wireActions() {
    const apiUI = window.GuarIdAApiUI;
    const bindAsync = (id, fn, opts = {}) =>
      apiUI.bindAsyncAction(id, fn, { resolver: $, showToast, ...opts });
    const { ejecutarBusquedaRemotaModelos } = window.GuarIdABusquedaModelosUI.crear({
      $, esc, modelosApi, showToast, state,
    });
    wireNavigationAndLayoutActions(apiUI, ejecutarBusquedaRemotaModelos);
    wireModelsAndCatalogActions(bindAsync, ejecutarBusquedaRemotaModelos);
    wireSystemAndToolsActions(bindAsync);
    wireNotebookAndChatActions(bindAsync);
    window.GuarIdAFeedbackUI.crear({ $, api, esc, showToast, state }).wireFeedbackModal();
  }

  let cierreManualEnviado = false;
  let cierreTabEnviado = false;

  function enviarBeaconCierre(motivo = "tab_closed") {
    if (cierreManualEnviado) return;
    if (motivo === "tab_closed") {
      if (cierreTabEnviado) return;
      cierreTabEnviado = true;
    }
    const payload = JSON.stringify({ motivo });
    if (navigator.sendBeacon) {
      const blob = new Blob([payload], { type: "application/json" });
      navigator.sendBeacon("/api/web/close", blob);
    } else {
      fetch("/api/web/close", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      }).catch(() => {});
    }
  }

  async function cerrarAplicacionWeb() {
    cierreManualEnviado = true;
    try {
      await api("/api/web/close", {
        method: "POST",
        body: JSON.stringify({ motivo: "manual" }),
      });
    } catch (_) {}
    document.body.innerHTML = `
      <div style="display:grid;place-items:center;height:100vh;background:#090b10;color:#eef2ff;font-family:system-ui,sans-serif;text-align:center;padding:24px;">
        <div>
          <h2 style="margin:0 0 8px;">GuarIdA Web cerrada correctamente</h2>
          <p style="color:#9aa5be;margin:0;">El servidor local y el motor de inferencia se han detenido. Puedes cerrar esta pestaña.</p>
        </div>
      </div>
    `;
    window.close();
  }

  const {
    renderTunnelInfo,
    refreshMultiAgentStatus,
    runMultiAgentCycle,
    refreshCoordinadorStatus,
    probarEnrutamientoCoordinador,
    refreshOpenCodeStatus,
    syncOpenCode,
    refreshTunnelStatus,
    toggleTunnel,
    escanearTemporalesUI,
    limpiarTemporalesUI,
    cargarEstadoWorkerUI,
    encolarTareaWorkerUI,
    cargarEstadoOAuthUI,
    iniciarOAuthUI,
    refrescarOAuthUI,
    cargarLineasRojasUI,
    guardarLineasRojasUI,
  } = window.GuarIdAIntegracionesUI.crear({
    $,
    api,
    esc,
    escapeHtml: esc,
    showToast,
    state,
  });

  const { renderOsPermissionsBar, refreshOsPermissions } = window.GuarIdAPermisosSoUI.crear({
    $,
    api,
    appendChatMessage,
    showToast,
  });

  function syncPathsUI(p) {
    if (!p) return;
    if ($("path-datos-dir")) $("path-datos-dir").value = p.datos_dir || "";
    if ($("path-modelos-dir")) $("path-modelos-dir").value = p.modelos_dir || "";
    if ($("path-embeddings-dir")) $("path-embeddings-dir").value = p.embeddings_separado ? (p.embeddings_dir || "") : "";
    if ($("path-binarios-dir")) $("path-binarios-dir").value = p.binarios_dir || "";
    if ($("storage-modelos-dir-label")) $("storage-modelos-dir-label").textContent = p.modelos_dir || "--";
    if ($("storage-embeddings-dir-label")) $("storage-embeddings-dir-label").textContent = p.embeddings_dir || p.modelos_dir || "--";
    if ($("storage-embeddings-badge")) {
      const sep = Boolean(p.embeddings_separado);
      $("storage-embeddings-badge").textContent = sep ? "Embeddings en carpeta separada" : "Carpeta compartida";
      $("storage-embeddings-badge").className = sep ? "badge badge-cyan" : "badge badge-muted";
    }
  }

  async function pickCustomPathFor(inputId) {
    try {
      const res = await api("/api/fs/pick", { method: "POST", body: JSON.stringify({ modo: "folder" }) });
      if (!res.cancelado && res.ok && res.ruta && $(inputId)) $(inputId).value = res.ruta;
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  function wireIntegrationButtons() {
    $("btn-scan-temporales")?.addEventListener("click", escanearTemporalesUI);
    $("btn-clean-temporales")?.addEventListener("click", limpiarTemporalesUI);
    $("btn-worker-refresh")?.addEventListener("click", cargarEstadoWorkerUI);
    $("btn-worker-enqueue")?.addEventListener("click", encolarTareaWorkerUI);
    $("btn-oauth-connect")?.addEventListener("click", iniciarOAuthUI);
    $("btn-oauth-refresh")?.addEventListener("click", refrescarOAuthUI);
    $("btn-save-red-lines")?.addEventListener("click", guardarLineasRojasUI);
    $("btn-close-web")?.addEventListener("click", cerrarAplicacionWeb);
    $("btn-tunnel-toggle")?.addEventListener("click", toggleTunnel);
    $("btn-sync-opencode")?.addEventListener("click", syncOpenCode);
    $("btn-coord-test")?.addEventListener("click", probarEnrutamientoCoordinador);
    $("btn-run-multiagent")?.addEventListener("click", runMultiAgentCycle);
    $("btn-copy-tunnel")?.addEventListener("click", () => {
      const url = $("tunnel-url-text")?.textContent?.trim() || "";
      const tok = $("tunnel-token-text")?.textContent?.trim() || "";
      if (!url || url === "--") return;
      navigator.clipboard?.writeText(`Enlace: ${url}\nCódigo de acceso: ${tok}`);
      showToast("Enlace y código copiados al portapapeles.", "ok");
    });
  }

  function wireStoragePathsActions() {
    [
      ["btn-pick-datos-dir", "path-datos-dir"],
      ["btn-pick-modelos-dir", "path-modelos-dir"],
      ["btn-pick-embeddings-dir", "path-embeddings-dir"],
      ["btn-pick-binarios-dir", "path-binarios-dir"],
      ["btn-pick-storage-dest", "storage-destino-dir"],
    ].forEach(([btnId, inpId]) => $(btnId)?.addEventListener("click", () => pickCustomPathFor(inpId)));

    $("btn-apply-storage-move")?.addEventListener("click", async () => {
      const alcance = $("storage-move-scope")?.value || "todos";
      const destino = $("storage-destino-dir")?.value?.trim() || "";
      const moverArchivos = Boolean($("storage-move-files-chk")?.checked);
      const box = $("storage-move-result");
      const btn = $("btn-apply-storage-move");
      if (!destino) { showToast("Selecciona o escribe una carpeta destino.", "err"); return; }
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/models/move-storage", {
          method: "POST",
          body: JSON.stringify({ alcance, destino_dir: destino, mover_archivos: moverArchivos }),
        });
        syncPathsUI(res.rutas);
        const nErr = (res.errores || []).length;
        const libre = res.espacio_libre_destino_gb != null ? `${res.espacio_libre_destino_gb} GB libres` : "";
        const msg = `Listo (${res.alcance}): ${(res.movidos || []).length} movido(s), ${res.cascada?.db_modelos_actualizados ?? 0} ruta(s) actualizada(s) en SQLite, ${(res.omitidos || []).length} omitido(s), ${nErr} error(es). ${libre}`.trim();
        if (box) { box.classList.remove("hidden"); box.textContent = msg + (nErr ? " Revisa los conflictos en los registros." : ""); }
        showToast(msg, nErr ? "info" : "ok");
        if (typeof loadCatalog === "function") await loadCatalog();
      } catch (err) {
        if (box) { box.classList.remove("hidden"); box.textContent = `Error: ${err.message}`; }
        showToast(err.message, "err");
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    $("btn-save-paths")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/paths", {
          method: "POST",
          body: JSON.stringify({
            datos_dir: $("path-datos-dir")?.value?.trim() || "",
            modelos_dir: $("path-modelos-dir")?.value?.trim() || "",
            embeddings_dir: $("path-embeddings-dir")?.value?.trim() || "",
            binarios_dir: $("path-binarios-dir")?.value?.trim() || "",
          }),
        });
        syncPathsUI(res);
        showToast(res.requiere_reinicio ? "Rutas guardadas en rutas.json. Reinicia GuarIdA para aplicar datos/binarios." : "Rutas de modelos y embeddings actualizadas.", "ok");
      } catch (err) { showToast(err.message, "err"); }
    });

    $("btn-reset-paths")?.addEventListener("click", async () => {
      try {
        syncPathsUI(await api("/api/paths", { method: "POST", body: JSON.stringify({ restaurar_defecto: true }) }));
        showToast("Rutas restauradas a los valores predeterminados. Reinicia GuarIdA.", "info");
      } catch (err) { showToast(err.message, "err"); }
    });
  }

  function wireCommunityShareActions() {
    $("btn-community-preview")?.addEventListener("click", async () => {
      const panel = $("community-share-panel"), pre = $("community-preview-json"), linkGh = $("link-community-github");
      try {
        const data = await api("/api/community/preview");
        if (pre) pre.textContent = JSON.stringify(data.paquete, null, 2);
        if (linkGh && data.url_github_issue) { linkGh.href = data.url_github_issue; linkGh.classList.remove("hidden"); }
        panel?.classList.toggle("hidden");
      } catch (err) { showToast(err.message, "error"); }
    });
    $("btn-community-confirm")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/community/share", { method: "POST", body: JSON.stringify({ consentimiento: true }) });
        showToast(res.enviado_http ? "¡Gracias! Métricas anónimas enviadas al proyecto." : `Reporte anónimo guardado en ${res.archivo_exportado}. Puedes enviarlo vía GitHub Issue.`, "ok");
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  async function cargarEstadoInicialYTimers() {
    const tareasIniciales = [
      ["estado", refreshStatus], ["permisos_so", refreshOsPermissions], ["idioma", loadLocaleConfig],
      ["ajuste_fino", loadFineTuning], ["fases", () => loadBook(false)], ["tunel", refreshTunnelStatus],
      ["proyectos", loadProjects], ["sesiones", loadSessions], ["memoria", loadMemory],
      ["catalogo", loadCatalog], ["herramientas", loadTools],
    ];
    const resultados = await Promise.allSettled(tareasIniciales.map(([, fn]) => fn()));
    // Regla de inicio: búnker abierto -> Descargas (Fase 1); búnker cerrado -> Chat (Fase 5).
    const bunkerAbierto = state.status?.bunker?.cerrado === false;
    const faseInicial = bunkerAbierto ? 1 : 5;
    openPhase(faseInicial, true, true);
    setPhasesRailVisible(bunkerAbierto);
    resultados.forEach((res, idx) => {
      if (res.status === "rejected") console.warn(`[GuarIdA] Fallo inicial en '${tareasIniciales[idx][0]}':`, res.reason);
    });
    if (resultados.some((res, idx) => res.status === "rejected" && ["estado", "fases", "catalogo"].includes(tareasIniciales[idx][0]))) {
      showToast("Algunos paneles iniciales no pudieron cargarse. Revisa el registro local.", "err");
    }
    const mant = state.status?.mantenimiento;
    const nLim = mant ? (mant.eliminados || []).length + (mant.part_eliminados || []).length : 0;
    if (nLim > 0) {
      const mb = Number(mant.mb_liberados_total || 0);
      showToast(`Mantenimiento automático: se limpiaron ${nLim} archivo(s) dañado(s)/incompleto(s) (${mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${mb.toFixed(0)} MB`} liberados).`, "info");
    }
    try { if ((await api("/api/downloads/progress")).activas) startDownloadPolling(); } catch (_) {}
    try { if ((await api("/api/calibration/progress")).activa) startCalibrationPolling(); } catch (_) {}
    setInterval(refreshStatus, 3000);
  }

  async function init() {
    window.GuarIdAState = state;
    applyTheme(state.theme);
    wireActions();
    wireIntegrationButtons();
    wireStoragePathsActions();
    wireCommunityShareActions();
    cargarEstadoWorkerUI();
    cargarEstadoOAuthUI();
    cargarLineasRojasUI();
    api("/api/calibration/progress")
      .then((calData) => { renderCalibrationBanner(calData); if (calData?.activa) startCalibrationPolling(); })
      .catch(() => {});
    api("/api/paths").then(syncPathsUI).catch(() => {});
    window.addEventListener("pagehide", (ev) => { if (!ev.persisted) enviarBeaconCierre("tab_closed"); });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshStatus(); });
    await cargarEstadoInicialYTimers();
  }

  const {
    initSimpleVsAdvancedAndWizard,
    initCollapsibleSections,
  } = window.GuarIdANavegacionUI.crear({
    $,
    esc,
    openPhase,
    state,
    updateConfigToggleButton,
  });

  init();
  initSimpleVsAdvancedAndWizard();
  initCollapsibleSections();
})();
